use gitterburg_core::tpms_tile::{self, Ownership, Threshold, ThresholdLevels};
use ndarray::{Array2, Ix3};
use numpy::{
    IntoPyArray, PyArray2, PyArray3, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3,
    PyReadonlyArrayDyn, PyUntypedArrayMethods,
};
use pyo3::prelude::*;

use crate::{field_array, field_merge::aligned_view, read_shape3, value_error};

type Contour<'py> = (
    PyReadonlyArray2<'py, f64>,
    PyReadonlyArray2<'py, i32>,
    ([f64; 3], [f64; 3], [bool; 3], [bool; 3]),
);
pub(crate) type Tile<'py> = (
    Bound<'py, PyArray3<f32>>,
    Bound<'py, PyArray2<f64>>,
    Bound<'py, PyArray2<i32>>,
);

#[derive(FromPyObject)]
pub enum TileLevels<'py> {
    PerVoxel(PyReadonlyArray3<'py, f32>),
    Constant(f32),
}

/// Contour a sealed, C-order scalar block for the partition cleanup pipeline.
#[pyfunction]
pub fn extract_tpms_contour<'py>(
    py: Python<'py>,
    field: PyReadonlyArray3<'py, f32>,
    origin: [f64; 3],
    spacing: [f64; 3],
) -> PyResult<(Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<i32>>)> {
    if !field.is_c_contiguous() {
        return Err(value_error("TPMS contour field must be in C order."));
    }
    let (nx, ny, nz) = read_shape3(field.shape())?;
    let shape = [nx, ny, nz];
    let values = field.as_slice()?;
    let (vertices, faces) = py
        .allow_threads(|| {
            let [xs, ys, zs] = std::array::from_fn(|axis| {
                (0..shape[axis])
                    .map(|index| (origin[axis] + index as f64 * spacing[axis]) as f32)
                    .collect::<Vec<_>>()
            });
            let (vertices, mut faces) =
                gitterburg_core::marching_cubes::extract_triangle_grid(&xs, &ys, &zs, values, 0.0)?;
            // The partition pipeline expects the same winding as VTK's raw contour.
            for triangle in faces.chunks_exact_mut(3) {
                triangle.swap(0, 2);
            }
            let vertices = vertices.into_iter().map(f64::from).collect::<Vec<_>>();
            Ok::<_, String>((vertices, faces))
        })
        .map_err(|error| value_error(&error))?;
    let vertices = Array2::from_shape_vec((vertices.len() / 3, 3), vertices)
        .map_err(|_| value_error("Invalid TPMS contour vertices."))?;
    let faces = Array2::from_shape_vec((faces.len() / 3, 3), faces)
        .map_err(|_| value_error("Invalid TPMS contour faces."))?;
    Ok((
        vertices.into_pyarray_bound(py),
        faces.into_pyarray_bound(py),
    ))
}

/// Evaluate, threshold and clean a tile around the selected contour callback.
#[pyfunction]
pub fn generate_tpms_tile<'py>(
    py: Python<'py>,
    name: &str,
    axes: [PyReadonlyArray1<'py, f32>; 3],
    boundary: PyReadonlyArray3<'py, f32>,
    level: TileLevels<'py>,
    kind: &str,
    contour: &Bound<'py, PyAny>,
) -> PyResult<Option<Tile<'py>>> {
    let [x, y, z] = axes;
    let axes = [x.as_slice()?, y.as_slice()?, z.as_slice()?];
    let expected = axes.map(|axis| axis.len());
    if boundary.shape() != expected || expected.contains(&0) {
        return Err(value_error("TPMS tile field does not match its boundary."));
    }
    let threshold = match kind {
        "Sheet" => Threshold::Sheet,
        "Phase A" => Threshold::Lower,
        "Phase B" => Threshold::Upper,
        _ => return Err(value_error("Unknown TPMS tile threshold.")),
    };
    let levels = match &level {
        TileLevels::Constant(level) => ThresholdLevels::Constant(*level),
        TileLevels::PerVoxel(values) => {
            if values.shape() != expected {
                return Err(value_error(
                    "TPMS tile thresholds do not match its boundary.",
                ));
            }
            ThresholdLevels::PerVoxel(values.as_slice()?)
        }
    };
    let shape = read_shape3(boundary.shape())?;
    let boundary = boundary.as_slice()?;
    let Some(signed) =
        py.allow_threads(|| tpms_tile::signed_field(name, axes, boundary, threshold, levels))
    else {
        return Ok(None);
    };
    let signed = field_array(shape, signed, "TPMS signed")?.into_pyarray_bound(py);
    contour_and_clean(py, signed, contour).map(Some)
}

#[pyfunction]
pub fn finish_fusion_tile<'py>(
    py: Python<'py>,
    signed: PyReadonlyArrayDyn<'py, f32>,
    boundary: PyReadonlyArrayDyn<'py, f32>,
    contour: &Bound<'py, PyAny>,
) -> PyResult<Tile<'py>> {
    let signed_field = aligned_view(&signed)?;
    let boundary = aligned_view(&boundary)?;
    let signed = py
        .allow_threads(|| gitterburg_core::fusion_tile::clip_boundary(signed_field, boundary))
        .map_err(value_error)?
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Invalid Fusion tile field."))?
        .into_pyarray_bound(py);
    contour_and_clean(py, signed, contour)
}

pub(crate) fn contour_and_clean<'py>(
    py: Python<'py>,
    signed: Bound<'py, PyArray3<f32>>,
    contour: &Bound<'py, PyAny>,
) -> PyResult<Tile<'py>> {
    let geometry = contour.call1((&signed,))?;
    let (vertices, faces, (lower, upper, lower_active, upper_active)): Contour<'_> =
        geometry.extract()?;
    if vertices.shape()[1] != 3 || faces.shape()[1] != 3 {
        return Err(value_error("Invalid TPMS tile geometry."));
    }
    let (vertices, _) = vertices.as_slice()?.as_chunks::<3>();
    let (faces, _) = faces.as_slice()?.as_chunks::<3>();
    let ownership = Ownership {
        lower,
        upper,
        lower_active,
        upper_active,
    };
    let mesh = py
        .allow_threads(|| tpms_tile::clean_mesh(vertices, faces, ownership))
        .map_err(value_error)?;
    let vertices = Array2::from_shape_vec((mesh.vertices.len() / 3, 3), mesh.vertices)
        .map_err(|_| value_error("Invalid cleaned TPMS tile vertices."))?;
    let faces = Array2::from_shape_vec((mesh.faces.len() / 3, 3), mesh.faces)
        .map_err(|_| value_error("Invalid cleaned TPMS tile faces."))?;
    Ok((
        signed,
        vertices.into_pyarray_bound(py),
        faces.into_pyarray_bound(py),
    ))
}

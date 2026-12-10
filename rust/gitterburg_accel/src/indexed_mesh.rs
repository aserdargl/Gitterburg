use std::io;

use gitterburg_core::indexed_mesh::{IndexedMeshEncoder, MeshFormat};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;

use crate::value_error;

#[pyclass(module = "gitterburg_accel", name = "IndexedMeshEncoder")]
pub struct PyIndexedMeshEncoder {
    encoder: IndexedMeshEncoder,
}

#[pymethods]
impl PyIndexedMeshEncoder {
    #[new]
    #[pyo3(signature = (format, vertex_count, face_count, object_name=None))]
    fn new(
        format: &str,
        vertex_count: u64,
        face_count: u64,
        object_name: Option<String>,
    ) -> PyResult<Self> {
        let format = MeshFormat::from_name(format)
            .ok_or_else(|| value_error(&format!("Unsupported mesh export format: {format}")))?;
        Ok(Self {
            encoder: IndexedMeshEncoder::new(format, vertex_count, face_count, object_name),
        })
    }

    fn header<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyArray1<u8>>> {
        encode(py, |output| self.encoder.write_header(output))
    }

    fn vertices<'py>(
        &self,
        py: Python<'py>,
        rows: PyReadonlyArray2<'py, f64>,
    ) -> PyResult<Bound<'py, PyArray1<u8>>> {
        if rows.shape()[1] != 3 {
            return Err(value_error("Mesh vertices must have three coordinates."));
        }
        let (rows, _) = rows.as_slice()?.as_chunks::<3>();
        encode(py, |output| self.encoder.write_vertices(output, rows))
    }

    fn faces_header<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyArray1<u8>>> {
        encode(py, |output| self.encoder.write_faces_header(output))
    }

    fn faces<'py>(
        &self,
        py: Python<'py>,
        rows: PyReadonlyArray2<'py, i64>,
    ) -> PyResult<Bound<'py, PyArray1<u8>>> {
        if rows.shape()[1] != 3 {
            return Err(value_error("Mesh faces must have three indices."));
        }
        let (rows, _) = rows.as_slice()?.as_chunks::<3>();
        encode(py, |output| self.encoder.write_faces(output, rows))
    }

    #[getter]
    fn offsets_required(&self) -> bool {
        self.encoder.offsets_required()
    }

    fn offsets_header<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyArray1<u8>>> {
        encode(py, |output| self.encoder.write_offsets_header(output))
    }

    fn offsets<'py>(
        &self,
        py: Python<'py>,
        start: u64,
        stop: u64,
    ) -> PyResult<Bound<'py, PyArray1<u8>>> {
        encode(py, |output| self.encoder.write_offsets(output, start, stop))
    }

    fn footer<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyArray1<u8>>> {
        encode(py, |output| self.encoder.write_footer(output))
    }
}

fn encode<'py>(
    py: Python<'py>,
    write: impl FnOnce(&mut Vec<u8>) -> io::Result<()> + Send,
) -> PyResult<Bound<'py, PyArray1<u8>>> {
    let bytes = py.allow_threads(|| {
        let mut bytes = Vec::new();
        write(&mut bytes)?;
        Ok::<_, io::Error>(bytes)
    })?;
    Ok(bytes.into_pyarray_bound(py))
}

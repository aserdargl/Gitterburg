use std::fs::File;
use std::io::BufWriter;
use std::path::PathBuf;

use gitterburg_core::binary_stl::{encode_triangles, BinaryStlWriter};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyIndexError;
use pyo3::prelude::*;

use crate::value_error;

#[pyclass(module = "gitterburg_accel", name = "BinaryStlWriter")]
pub struct PyBinaryStlWriter {
    writer: BinaryStlWriter<BufWriter<File>>,
}

#[pymethods]
impl PyBinaryStlWriter {
    #[new]
    fn new(py: Python<'_>, path: PathBuf, solid_name: &str) -> PyResult<Self> {
        let writer = py.allow_threads(|| {
            let output = BufWriter::with_capacity(4 * 1024 * 1024, File::create(path)?);
            BinaryStlWriter::new(output, solid_name)
        })?;
        Ok(Self { writer })
    }

    #[getter]
    fn face_count(&self) -> u32 {
        self.writer.face_count()
    }

    #[staticmethod]
    fn encode<'py>(
        py: Python<'py>,
        vertices: PyReadonlyArray2<'py, f32>,
        faces: PyReadonlyArray2<'py, i32>,
    ) -> PyResult<&'py PyArray1<u8>> {
        if vertices.shape()[1] != 3 || faces.shape()[1] != 3 {
            return Err(value_error(
                "STL vertices and faces must have three columns.",
            ));
        }
        let (vertices, _) = vertices.as_slice()?.as_chunks::<3>();
        let (faces, _) = faces.as_slice()?.as_chunks::<3>();
        let records = py
            .allow_threads(|| encode_triangles(vertices, faces))
            .ok_or_else(|| PyIndexError::new_err("STL face index is outside the vertex array."))?;
        Ok(records.into_pyarray(py))
    }

    fn append_records(
        &mut self,
        py: Python<'_>,
        records: PyReadonlyArray1<'_, u8>,
    ) -> PyResult<()> {
        let records = records.as_slice()?;
        Ok(py.allow_threads(|| self.writer.append_records(records))?)
    }

    fn finish(&mut self, py: Python<'_>) -> PyResult<()> {
        Ok(py.allow_threads(|| self.writer.finish())?)
    }

    fn close(&mut self, py: Python<'_>) -> PyResult<()> {
        Ok(py.allow_threads(|| self.writer.close())?)
    }
}

//! Mesh file exporters (Binary STL, Wavefront OBJ, Binary PLY) for native frontends.

use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

use crate::binary_stl::{encode_triangles, BinaryStlWriter};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ExportFormat {
    BinaryStl,
    Obj,
    BinaryPly,
}

impl ExportFormat {
    pub fn from_extension(path: &Path) -> Option<Self> {
        let ext = path.extension()?.to_str()?.to_ascii_lowercase();
        match ext.as_str() {
            "stl" => Some(Self::BinaryStl),
            "obj" => Some(Self::Obj),
            "ply" => Some(Self::BinaryPly),
            _ => None,
        }
    }
}

pub fn export_mesh(
    path: &Path,
    format: ExportFormat,
    vertices: &[f32],
    normals: &[f32],
    faces: &[i32],
) -> Result<(), String> {
    if vertices.len() % 3 != 0 || faces.len() % 3 != 0 {
        return Err("Invalid vertex or face buffer length.".to_string());
    }
    if faces.is_empty() {
        return Err("Cannot export an empty mesh.".to_string());
    }

    match format {
        ExportFormat::BinaryStl => write_binary_stl(path, vertices, faces),
        ExportFormat::Obj => write_obj(path, vertices, normals, faces),
        ExportFormat::BinaryPly => write_binary_ply(path, vertices, normals, faces),
    }
}

fn write_binary_stl(path: &Path, vertices: &[f32], faces: &[i32]) -> Result<(), String> {
    let vert_triples: Vec<[f32; 3]> = vertices
        .chunks_exact(3)
        .map(|v| [v[0], v[1], v[2]])
        .collect();
    let face_triples: Vec<[i32; 3]> = faces
        .chunks_exact(3)
        .map(|f| [f[0], f[1], f[2]])
        .collect();

    let records = encode_triangles(&vert_triples, &face_triples)
        .ok_or_else(|| "Mesh face index out of range during STL export.".to_string())?;
    let file = File::create(path).map_err(|e| format!("Failed to create STL file: {e}"))?;
    let mut writer = BinaryStlWriter::new(BufWriter::new(file), "Gitterburg Native")
        .map_err(|e| format!("Failed to write STL header: {e}"))?;
    writer
        .append_records(&records)
        .map_err(|e| format!("Failed to write STL triangles: {e}"))?;
    writer
        .finish()
        .map_err(|e| format!("Failed to finalize STL file: {e}"))
}

fn write_obj(path: &Path, vertices: &[f32], normals: &[f32], faces: &[i32]) -> Result<(), String> {
    let file = File::create(path).map_err(|e| format!("Failed to create OBJ file: {e}"))?;
    let mut out = BufWriter::new(file);
    writeln!(out, "# Gitterburg Native OBJ Export").map_err(|e| e.to_string())?;
    let has_normals = normals.len() == vertices.len();

    for v in vertices.chunks_exact(3) {
        writeln!(out, "v {:.6} {:.6} {:.6}", v[0], v[1], v[2]).map_err(|e| e.to_string())?;
    }
    if has_normals {
        for n in normals.chunks_exact(3) {
            writeln!(out, "vn {:.6} {:.6} {:.6}", n[0], n[1], n[2]).map_err(|e| e.to_string())?;
        }
        for f in faces.chunks_exact(3) {
            let (a, b, c) = (f[0] + 1, f[1] + 1, f[2] + 1);
            writeln!(out, "f {a}//{a} {b}//{b} {c}//{c}").map_err(|e| e.to_string())?;
        }
    } else {
        for f in faces.chunks_exact(3) {
            writeln!(out, "f {} {} {}", f[0] + 1, f[1] + 1, f[2] + 1).map_err(|e| e.to_string())?;
        }
    }
    out.flush().map_err(|e| e.to_string())
}

fn write_binary_ply(
    path: &Path,
    vertices: &[f32],
    normals: &[f32],
    faces: &[i32],
) -> Result<(), String> {
    let file = File::create(path).map_err(|e| format!("Failed to create PLY file: {e}"))?;
    let mut out = BufWriter::new(file);
    let vertex_count = vertices.len() / 3;
    let face_count = faces.len() / 3;
    let has_normals = normals.len() == vertices.len();

    writeln!(out, "ply").map_err(|e| e.to_string())?;
    writeln!(out, "format binary_little_endian 1.0").map_err(|e| e.to_string())?;
    writeln!(out, "comment Gitterburg Native PLY Export").map_err(|e| e.to_string())?;
    writeln!(out, "element vertex {vertex_count}").map_err(|e| e.to_string())?;
    writeln!(out, "property float x").map_err(|e| e.to_string())?;
    writeln!(out, "property float y").map_err(|e| e.to_string())?;
    writeln!(out, "property float z").map_err(|e| e.to_string())?;
    if has_normals {
        writeln!(out, "property float nx").map_err(|e| e.to_string())?;
        writeln!(out, "property float ny").map_err(|e| e.to_string())?;
        writeln!(out, "property float nz").map_err(|e| e.to_string())?;
    }
    writeln!(out, "element face {face_count}").map_err(|e| e.to_string())?;
    writeln!(out, "property list uchar int vertex_indices").map_err(|e| e.to_string())?;
    writeln!(out, "end_header").map_err(|e| e.to_string())?;

    for idx in 0..vertex_count {
        let base = idx * 3;
        for c in 0..3 {
            out.write_all(&vertices[base + c].to_le_bytes())
                .map_err(|e| e.to_string())?;
        }
        if has_normals {
            for c in 0..3 {
                out.write_all(&normals[base + c].to_le_bytes())
                    .map_err(|e| e.to_string())?;
            }
        }
    }
    for f in faces.chunks_exact(3) {
        out.write_all(&[3_u8]).map_err(|e| e.to_string())?;
        for &v in f {
            out.write_all(&v.to_le_bytes()).map_err(|e| e.to_string())?;
        }
    }
    out.flush().map_err(|e| e.to_string())
}

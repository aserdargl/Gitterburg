//! Bounded, ordered record encoders for indexed surface-mesh exports.

use std::fmt::{self, Write as _};
use std::io::{self, Write};

use crate::number_format::SignificantDigits;

const THREE_MF_NAMESPACE: &str = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02";
const XML_DECLARATION: &str = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>";

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum MeshFormat {
    ThreeMf,
    Obj,
    Ply,
    Vtp,
}

impl MeshFormat {
    pub fn from_name(name: &str) -> Option<Self> {
        match name {
            "3MF" => Some(Self::ThreeMf),
            "OBJ" => Some(Self::Obj),
            "PLY" => Some(Self::Ply),
            "VTP" => Some(Self::Vtp),
            _ => None,
        }
    }
}

pub struct IndexedMeshEncoder {
    format: MeshFormat,
    vertex_count: u64,
    face_count: u64,
    object_name: Option<String>,
}

impl IndexedMeshEncoder {
    pub fn new(
        format: MeshFormat,
        vertex_count: u64,
        face_count: u64,
        object_name: Option<String>,
    ) -> Self {
        Self {
            format,
            vertex_count,
            face_count,
            object_name,
        }
    }

    pub fn write_header(&self, output: &mut impl Write) -> io::Result<()> {
        match self.format {
            MeshFormat::ThreeMf => self.write_3mf_header(output),
            MeshFormat::Obj => Ok(()),
            MeshFormat::Ply => {
                let index = if self.wide_ply_indices() { "int64" } else { "int" };
                write!(output, "ply\nformat binary_little_endian 1.0\nelement vertex {}\n\
                    property double x\nproperty double y\nproperty double z\n\
                    element face {}\nproperty list uchar {index} vertex_indices\nend_header\n",
                    self.vertex_count, self.face_count)
            }
            MeshFormat::Vtp => write!(output,
                "{XML_DECLARATION}<VTKFile type=\"PolyData\" version=\"0.1\" byte_order=\"LittleEndian\">\
                <PolyData><Piece NumberOfPoints=\"{}\" NumberOfPolys=\"{}\">\
                <Points><DataArray type=\"Float64\" NumberOfComponents=\"3\" format=\"ascii\">",
                self.vertex_count, self.face_count),
        }
    }

    pub fn write_vertices(&self, output: &mut impl Write, vertices: &[[f64; 3]]) -> io::Result<()> {
        let digits = if self.format == MeshFormat::ThreeMf && self.object_name.is_some() {
            9
        } else {
            17
        };
        for &point in vertices {
            let [x, y, z] = point.map(|value| SignificantDigits(value, digits));
            match self.format {
                MeshFormat::ThreeMf => write!(output, "<vertex x=\"{x}\" y=\"{y}\" z=\"{z}\"/>")?,
                MeshFormat::Obj => writeln!(output, "v {x} {y} {z}")?,
                MeshFormat::Vtp => writeln!(output, "{x} {y} {z}")?,
                MeshFormat::Ply => {
                    for value in point {
                        output.write_all(&value.to_le_bytes())?;
                    }
                }
            }
        }
        Ok(())
    }

    pub fn write_faces_header(&self, output: &mut impl Write) -> io::Result<()> {
        match self.format {
            MeshFormat::ThreeMf => output.write_all(b"</vertices><triangles>"),
            MeshFormat::Vtp => output.write_all(
                b"</DataArray></Points><Polys><DataArray type=\"Int64\" Name=\"connectivity\" format=\"ascii\">",
            ),
            _ => Ok(()),
        }
    }

    pub fn write_faces(&self, output: &mut impl Write, faces: &[[i64; 3]]) -> io::Result<()> {
        for &[a, b, c] in faces {
            match self.format {
                MeshFormat::ThreeMf => {
                    write!(output, "<triangle v1=\"{a}\" v2=\"{b}\" v3=\"{c}\"/>")?
                }
                MeshFormat::Obj => writeln!(
                    output,
                    "f {} {} {}",
                    a.wrapping_add(1),
                    b.wrapping_add(1),
                    c.wrapping_add(1)
                )?,
                MeshFormat::Vtp => writeln!(output, "{a} {b} {c}")?,
                MeshFormat::Ply => {
                    output.write_all(&[3])?;
                    for index in [a, b, c] {
                        if self.wide_ply_indices() {
                            output.write_all(&index.to_le_bytes())?;
                        } else {
                            output.write_all(&(index as i32).to_le_bytes())?;
                        }
                    }
                }
            }
        }
        Ok(())
    }

    pub fn offsets_required(&self) -> bool {
        self.format == MeshFormat::Vtp
    }

    pub fn write_offsets_header(&self, output: &mut impl Write) -> io::Result<()> {
        if self.offsets_required() {
            output.write_all(
                b"</DataArray><DataArray type=\"Int64\" Name=\"offsets\" format=\"ascii\">",
            )?;
        }
        Ok(())
    }

    pub fn write_offsets(&self, output: &mut impl Write, start: u64, stop: u64) -> io::Result<()> {
        if start > stop || stop > self.face_count || stop > i64::MAX as u64 / 3 {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "Invalid VTP face offset range.",
            ));
        }
        for face in start..stop {
            write!(output, "{} ", 3 * (face + 1))?;
        }
        Ok(())
    }

    pub fn write_footer(&self, output: &mut impl Write) -> io::Result<()> {
        match self.format {
            MeshFormat::ThreeMf => output.write_all(
                b"</triangles></mesh></object></resources><build><item objectid=\"1\"/></build></model>",
            ),
            MeshFormat::Vtp => output.write_all(b"</DataArray></Polys></Piece></PolyData></VTKFile>"),
            _ => Ok(()),
        }
    }

    fn wide_ply_indices(&self) -> bool {
        self.vertex_count > i32::MAX as u64
    }

    fn write_3mf_header(&self, output: &mut impl Write) -> io::Result<()> {
        if let Some(name) = &self.object_name {
            let name = XmlEscaped(name);
            write!(output, "{XML_DECLARATION}<model unit=\"millimeter\" xml:lang=\"en-US\" xmlns=\"{THREE_MF_NAMESPACE}\">\
                <metadata name=\"Title\">{name}</metadata><metadata name=\"Application\">Gitterburg</metadata>\
                <resources><object id=\"1\" type=\"model\" name=\"{name}\"><mesh><vertices>")
        } else {
            write!(
                output,
                "{XML_DECLARATION}<model unit=\"millimeter\" xmlns=\"{THREE_MF_NAMESPACE}\">\
                <resources><object id=\"1\" type=\"model\"><mesh><vertices>"
            )
        }
    }
}

struct XmlEscaped<'a>(&'a str);

impl fmt::Display for XmlEscaped<'_> {
    fn fmt(&self, output: &mut fmt::Formatter<'_>) -> fmt::Result {
        for character in self.0.chars() {
            match character {
                '&' => output.write_str("&amp;")?,
                '<' => output.write_str("&lt;")?,
                '>' => output.write_str("&gt;")?,
                '"' => output.write_str("&quot;")?,
                other => output.write_char(other)?,
            }
        }
        Ok(())
    }
}

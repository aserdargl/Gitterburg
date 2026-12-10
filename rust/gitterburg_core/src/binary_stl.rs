//! Incremental binary STL encoding shared by Gitterburg frontends.

use std::io::{self, Seek, SeekFrom, Write};

const HEADER_BYTES: usize = 80;
const COUNT_BYTES: usize = 4;
const RECORD_BYTES: usize = 50;

pub struct BinaryStlWriter<W> {
    output: Option<W>,
    face_count: u32,
}

impl<W: Write + Seek> BinaryStlWriter<W> {
    pub fn new(mut output: W, solid_name: &str) -> io::Result<Self> {
        let mut header = [0; HEADER_BYTES + COUNT_BYTES];
        let ascii = solid_name.bytes().filter(u8::is_ascii);
        for (byte, target) in ascii.zip(&mut header[..HEADER_BYTES]) {
            *target = byte;
        }
        output.write_all(&header)?;
        Ok(Self {
            output: Some(output),
            face_count: 0,
        })
    }

    pub fn face_count(&self) -> u32 {
        self.face_count
    }

    /// Append records produced by `encode_triangles` in mesh order.
    pub fn append_records(&mut self, records: &[u8]) -> io::Result<()> {
        if records.len() % RECORD_BYTES != 0 {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "Incomplete STL triangle record.",
            ));
        }
        let count = u32::try_from(records.len() / RECORD_BYTES)
            .ok()
            .and_then(|count| self.face_count.checked_add(count))
            .ok_or_else(|| {
                io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "Binary STL triangle count exceeds 32 bits.",
                )
            })?;
        self.output
            .as_mut()
            .ok_or_else(closed_writer)?
            .write_all(records)?;
        self.face_count = count;
        Ok(())
    }

    /// Patch the header count, flush, and release the output.
    pub fn finish(&mut self) -> io::Result<()> {
        let mut output = self.output.take().ok_or_else(closed_writer)?;
        output.seek(SeekFrom::Start(HEADER_BYTES as u64))?;
        output.write_all(&self.face_count.to_le_bytes())?;
        output.flush()
    }

    /// Close incomplete output so the caller can remove or replace it.
    pub fn close(&mut self) -> io::Result<()> {
        match self.output.take() {
            Some(mut output) => output.flush(),
            None => Ok(()),
        }
    }
}

fn closed_writer() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, "STL output is closed.")
}

/// Encode non-degenerate triangles with float32 normals, matching the desktop export.
pub fn encode_triangles(vertices: &[[f32; 3]], faces: &[[i32; 3]]) -> Option<Vec<u8>> {
    let mut records = Vec::with_capacity(faces.len() * RECORD_BYTES);
    for &[a, b, c] in faces {
        let first = vertex(vertices, a)?;
        let second = vertex(vertices, b)?;
        let third = vertex(vertices, c)?;
        let [x, y, z] = normal(first, second, third);
        let length = (x * x + y * y + z * z).sqrt();
        if length > 0.0 {
            for value in [x / length, y / length, z / length]
                .into_iter()
                .chain(first)
                .chain(second)
                .chain(third)
            {
                records.extend(value.to_le_bytes());
            }
            records.extend([0, 0]);
        }
    }
    Some(records)
}

fn vertex(vertices: &[[f32; 3]], index: i32) -> Option<[f32; 3]> {
    let index = if index < 0 {
        vertices.len().checked_sub(index.unsigned_abs() as usize)?
    } else {
        index as usize
    };
    vertices.get(index).copied()
}

fn normal(a: [f32; 3], b: [f32; 3], c: [f32; 3]) -> [f32; 3] {
    let ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    let ac = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    [
        ab[1] * ac[2] - ab[2] * ac[1],
        ab[2] * ac[0] - ab[0] * ac[2],
        ab[0] * ac[1] - ab[1] * ac[0],
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn writes_ordered_chunks_and_patches_the_count() {
        let vertices = [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]];
        let records = encode_triangles(&vertices, &[[0, 0, 0], [0, 1, -1]]).unwrap();
        assert_eq!(records.len(), RECORD_BYTES);
        assert_eq!(&records[8..12], &1.0f32.to_le_bytes());
        assert_eq!(&records[48..], &[0, 0]);
        let mut output = Cursor::new(Vec::new());
        let mut writer = BinaryStlWriter::new(&mut output, "mesh").unwrap();
        writer.append_records(&records).unwrap();
        writer.append_records(&records).unwrap();
        writer.finish().unwrap();
        assert_eq!(writer.face_count(), 2);
        let bytes = output.into_inner();
        assert_eq!(&bytes[..4], b"mesh");
        assert_eq!(&bytes[80..84], &2u32.to_le_bytes());
        assert_eq!(&bytes[84..134], &bytes[134..]);
    }
}

//! Write the finite-element mesh decks used by Gitterburg.

use std::fmt::{self, Write as _};
use std::io::{self, Write};

use crate::number_format::{ScientificBuffer, SignificantDigits};

const EOL: &str = if cfg!(windows) { "\r\n" } else { "\n" };
const ABAQUS_FIRST_LINE_NODES: usize = 15;
const ANSYS_FIELDS_PER_LINE: usize = 19;

#[derive(Clone, Copy)]
pub enum Solver {
    Abaqus,
    Ansys,
}

#[derive(Clone, Copy)]
pub enum Element {
    Triangle,
    Tet4,
    Tet10,
    Hex8,
    Hex20,
}

impl Element {
    pub fn from_width(width: usize) -> Option<Self> {
        match width {
            3 => Some(Self::Triangle),
            4 => Some(Self::Tet4),
            8 => Some(Self::Hex8),
            10 => Some(Self::Tet10),
            20 => Some(Self::Hex20),
            _ => None,
        }
    }

    fn parameters(self) -> (usize, &'static str, u16) {
        match self {
            Self::Triangle => (3, "S3", 181),
            Self::Tet4 => (4, "C3D4", 285),
            Self::Hex8 => (8, "C3D8", 185),
            Self::Tet10 => (10, "C3D10", 187),
            Self::Hex20 => (20, "C3D20", 186),
        }
    }
}

pub fn write_deck(
    output: &mut impl Write,
    solver: Solver,
    element: Element,
    heading: &str,
    points: &[[f64; 3]],
    connectivity: &[i64],
) -> io::Result<()> {
    let (width, abaqus_type, ansys_type) = element.parameters();
    if connectivity.len() % width != 0 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "Incomplete FEA element.",
        ));
    }
    let elements = connectivity.chunks_exact(width);
    match solver {
        Solver::Abaqus => write_abaqus(output, element, abaqus_type, heading, points, elements),
        Solver::Ansys => write_ansys(output, ansys_type, points, elements),
    }
}

fn write_abaqus(
    output: &mut impl Write,
    element: Element,
    element_type: &str,
    heading: &str,
    points: &[[f64; 3]],
    elements: std::slice::ChunksExact<'_, i64>,
) -> io::Result<()> {
    if !heading.is_ascii() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "Abaqus headings must be ASCII.",
        ));
    }
    write!(output, "*HEADING{EOL}{heading}{EOL}*NODE{EOL}")?;
    for (index, &point) in points.iter().enumerate() {
        let [x, y, z] = point.map(|coordinate| SignificantDigits(coordinate, 9));
        write!(output, "{}, {x}, {y}, {z}{EOL}", index + 1)?;
    }
    let set = if matches!(element, Element::Triangle) {
        "Surface"
    } else {
        "Solid"
    };
    write!(output, "*ELEMENT, TYPE={element_type}, ELSET={set}{EOL}")?;
    for (index, nodes) in elements.enumerate() {
        let (first, continued) = nodes.split_at(nodes.len().min(ABAQUS_FIRST_LINE_NODES));
        write!(output, "{}, ", index + 1)?;
        write_node_csv(output, first)?;
        if !continued.is_empty() {
            write!(output, ",{EOL}")?;
            write_node_csv(output, continued)?;
        }
        output.write_all(EOL.as_bytes())?;
    }
    Ok(())
}

fn write_node_csv(output: &mut impl Write, nodes: &[i64]) -> io::Result<()> {
    let (first, rest) = nodes.split_first().expect("FEA element must contain nodes");
    write!(output, "{}", i128::from(*first) + 1)?;
    for &node in rest {
        write!(output, ", {}", i128::from(node) + 1)?;
    }
    Ok(())
}

fn write_ansys(
    output: &mut impl Write,
    element_type: u16,
    points: &[[f64; 3]],
    elements: std::slice::ChunksExact<'_, i64>,
) -> io::Result<()> {
    let nodes = points.len();
    write!(
        output,
        "/PREP7{EOL}/NOPR{EOL}ET,1,{element_type}{EOL}\
        NBLOCK,6,SOLID,{nodes},{nodes}{EOL}(3i9,6e21.13e3){EOL}"
    )?;
    for (index, &point) in points.iter().enumerate() {
        let [x, y, z] = point.map(AnsysCoordinate);
        write!(output, "{:9}{:9}{:9}{x}{y}{z}{EOL}", index + 1, 0, 0)?;
    }
    let count = elements.len();
    write!(
        output,
        "N,R5.3,LOC,-1,{EOL}EBLOCK,19,SOLID,{count},{count}{EOL}(19i9){EOL}"
    )?;
    for (index, nodes) in elements.enumerate() {
        let header = [
            1,
            1,
            1,
            1,
            0,
            0,
            0,
            0,
            nodes.len() as i128,
            0,
            index as i128 + 1,
        ];
        let fields = header
            .into_iter()
            .chain(nodes.iter().map(|&node| i128::from(node) + 1));
        for (column, field) in fields.enumerate() {
            if column > 0 && column % ANSYS_FIELDS_PER_LINE == 0 {
                output.write_all(EOL.as_bytes())?;
            }
            write!(output, "{field:9}")?;
        }
        output.write_all(EOL.as_bytes())?;
    }
    write!(output, "       -1{EOL}/GO{EOL}")
}

struct AnsysCoordinate(f64);

impl fmt::Display for AnsysCoordinate {
    fn fmt(&self, output: &mut fmt::Formatter<'_>) -> fmt::Result {
        let value = self.0;
        if value.is_nan() {
            return write!(output, "{:>21}", "nan");
        }
        if !value.is_finite() {
            return write!(
                output,
                "{:>21}",
                if value.is_sign_negative() {
                    "-inf"
                } else {
                    "inf"
                }
            );
        }
        let mut scientific = ScientificBuffer::default();
        write!(&mut scientific, "{value:.13e}")?;
        let (mantissa, exponent) = scientific.as_str()?.split_once('e').ok_or(fmt::Error)?;
        let exponent: i32 = exponent.parse().map_err(|_| fmt::Error)?;
        let exponent_width = if exponent.abs() >= 100 { 4 } else { 3 };
        let width = 21 - 1 - exponent_width;
        write!(output, "{mantissa:>width$}e{exponent:+03}")
    }
}

/// Select connectivity of one element type from the legacy length-prefixed VTK array.
pub fn select_packed_cells(
    cell_types: &[i64],
    mut packed: &[i64],
    target: i64,
    width: usize,
) -> Result<Vec<i64>, &'static str> {
    let mut selected = Vec::new();
    for &cell_type in cell_types {
        let (&length, rest) = packed
            .split_first()
            .ok_or("Missing VTK cell connectivity.")?;
        let length = usize::try_from(length).map_err(|_| "Invalid VTK cell size.")?;
        let (nodes, remaining) = rest
            .split_at_checked(length)
            .ok_or("Incomplete VTK cell connectivity.")?;
        if cell_type == target && length == width {
            selected.extend_from_slice(nodes);
        }
        packed = remaining;
    }
    Ok(selected)
}

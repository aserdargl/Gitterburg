use rayon::prelude::*;

const BCC_Z: &str = "BCC-Z";
const FCC_Z: &str = "FCC-Z";
const DIAMOND_TRUSS: &str = "Diamond Truss";
const KELVIN_CELL: &str = "Kelvin Cell";
const RHOMBIC_DODECAHEDRON: &str = "Rhombic Dodecahedron";
const TETRAHEDRAL_TRUSS: &str = "Tetrahedral Truss";
const X_BRACED_CUBIC: &str = "X-Braced Cubic";
const PYRAMIDAL_LATTICE: &str = "Pyramidal Lattice";
const KAGOME_TYPE_LATTICE: &str = "Kagome-type Lattice";
const PERIOD: f32 = std::f32::consts::PI * 2.0;
const HALF: f32 = 0.5;
const QUARTER: f32 = 0.25;
const RHOMBIC_EDGE_LIMIT: f32 = 0.44;
const DISTANCE_TOLERANCE: f32 = 1.0e-6;
const AXIS_COUNT: usize = 3;

type Node = [f32; AXIS_COUNT];
type Edge = (Node, Node);

const CORNERS: [Node; 8] = [
    [0.0, 0.0, 0.0],
    [0.0, 0.0, 1.0],
    [0.0, 1.0, 0.0],
    [0.0, 1.0, 1.0],
    [1.0, 0.0, 0.0],
    [1.0, 0.0, 1.0],
    [1.0, 1.0, 0.0],
    [1.0, 1.0, 1.0],
];

const FACE_CENTERS: [Node; 6] = [
    [0.0, HALF, HALF],
    [1.0, HALF, HALF],
    [HALF, 0.0, HALF],
    [HALF, 1.0, HALF],
    [HALF, HALF, 0.0],
    [HALF, HALF, 1.0],
];

pub const SUPPORTED_RESEARCH_LATTICES: &[&str] = &[
    BCC_Z,
    FCC_Z,
    DIAMOND_TRUSS,
    KELVIN_CELL,
    RHOMBIC_DODECAHEDRON,
    TETRAHEDRAL_TRUSS,
    X_BRACED_CUBIC,
    PYRAMIDAL_LATTICE,
    KAGOME_TYPE_LATTICE,
];

/// Evaluate a supported research-lattice graph distance field.
pub fn evaluate_field(name: &str, x: &[f32], y: &[f32], z: &[f32]) -> Option<Vec<f32>> {
    let edges = graph_for(name)?;
    Some(
        x.par_iter()
            .zip(y)
            .zip(z)
            .map(|((x, y), z)| graph_distance([*x, *y, *z], &edges))
            .collect(),
    )
}

fn graph_for(name: &str) -> Option<Vec<Edge>> {
    match name {
        BCC_Z => Some(bcc_z_edges()),
        FCC_Z => Some(fcc_z_edges()),
        DIAMOND_TRUSS => Some(diamond_edges()),
        KELVIN_CELL => Some(kelvin_edges()),
        RHOMBIC_DODECAHEDRON => Some(rhombic_dodecahedron_edges()),
        TETRAHEDRAL_TRUSS => Some(face_corner_edges()),
        X_BRACED_CUBIC => Some(x_braced_cubic_edges()),
        PYRAMIDAL_LATTICE => Some(pyramidal_edges()),
        KAGOME_TYPE_LATTICE => Some(kagome_edges()),
        _ => None,
    }
}

fn graph_distance(point: Node, edges: &[Edge]) -> f32 {
    let normalized = point.map(|value| value.rem_euclid(PERIOD) / PERIOD);
    edges
        .iter()
        .map(|edge| edge_distance_squared(normalized, edge))
        .fold(f32::INFINITY, f32::min)
        .sqrt()
        * PERIOD
}

fn edge_distance_squared(point: Node, edge: &Edge) -> f32 {
    let start = shifted_start(point, edge);
    let direction = subtract(edge.1, edge.0);
    let offset = subtract(point, start);
    let parameter = (dot(offset, direction) / dot(direction, direction)).clamp(0.0, 1.0);
    let residual = subtract(offset, direction.map(|value| value * parameter));
    dot(residual, residual)
}

fn shifted_start(point: Node, edge: &Edge) -> Node {
    std::array::from_fn(|axis| {
        let midpoint = (edge.0[axis] + edge.1[axis]) * HALF;
        let shift = (point[axis] - midpoint).round_ties_even();
        edge.0[axis] + shift
    })
}

fn subtract(left: Node, right: Node) -> Node {
    std::array::from_fn(|axis| left[axis] - right[axis])
}

fn dot(left: Node, right: Node) -> f32 {
    left.iter().zip(right).map(|(a, b)| a * b).sum()
}

fn bcc_z_edges() -> Vec<Edge> {
    let mut edges = center_corner_edges();
    edges.extend(vertical_cube_edges());
    edges
}

fn fcc_z_edges() -> Vec<Edge> {
    let mut edges = face_corner_edges();
    edges.extend(vertical_cube_edges());
    edges
}

fn diamond_edges() -> Vec<Edge> {
    let nodes = vec![
        [0.0, 0.0, 0.0],
        [0.0, HALF, HALF],
        [HALF, 0.0, HALF],
        [HALF, HALF, 0.0],
        [QUARTER, QUARTER, QUARTER],
        [QUARTER, 0.75, 0.75],
        [0.75, QUARTER, 0.75],
        [0.75, 0.75, QUARTER],
    ];
    periodic_nearest_edges(&nodes, 3.0_f32.sqrt() / 4.0)
}

fn kelvin_edges() -> Vec<Edge> {
    let permutations = [
        [0.0, 1.0, 2.0],
        [0.0, 2.0, 1.0],
        [1.0, 0.0, 2.0],
        [1.0, 2.0, 0.0],
        [2.0, 0.0, 1.0],
        [2.0, 1.0, 0.0],
    ];
    let nodes = signed_permutation_nodes(&permutations);
    periodic_nearest_edges(&nodes, 2.0_f32.sqrt() / 4.0)
}

fn signed_permutation_nodes(permutations: &[Node]) -> Vec<Node> {
    let mut nodes = Vec::new();
    for values in permutations {
        append_signed_nodes(&mut nodes, *values);
    }
    nodes
}

fn append_signed_nodes(nodes: &mut Vec<Node>, values: Node) {
    for bits in 0..8 {
        let node = std::array::from_fn(|axis| HALF + sign(bits, axis) * values[axis] / 4.0);
        if !nodes.contains(&node) {
            nodes.push(node);
        }
    }
}

fn sign(bits: usize, axis: usize) -> f32 {
    if bits & (1 << axis) == 0 {
        -1.0
    } else {
        1.0
    }
}

fn rhombic_dodecahedron_edges() -> Vec<Edge> {
    let inner = inner_nodes();
    pair_edges(&inner, &FACE_CENTERS, |a, b| {
        euclidean_distance(*a, *b) < RHOMBIC_EDGE_LIMIT
    })
}

fn inner_nodes() -> Vec<Node> {
    (0..8)
        .map(|bits| {
            std::array::from_fn(|axis| {
                if bits & (1 << axis) == 0 {
                    QUARTER
                } else {
                    0.75
                }
            })
        })
        .collect()
}

fn x_braced_cubic_edges() -> Vec<Edge> {
    pair_edges(&CORNERS, &CORNERS, |a, b| node_order(a, b))
}

fn pyramidal_edges() -> Vec<Edge> {
    let mut edges = center_corner_edges();
    edges.extend(cube_edges());
    edges
}

fn kagome_edges() -> Vec<Edge> {
    let layer = [[0.0, 0.0], [1.0, 0.0], [HALF, HALF], [0.0, 1.0], [1.0, 1.0]];
    let lower = layer.map(|point| [point[0], point[1], 0.0]);
    let upper = layer.map(|point| [point[0], point[1], 1.0]);
    let mut edges = periodic_nearest_edges(&lower, HALF.sqrt());
    edges.extend(periodic_nearest_edges(&upper, HALF.sqrt()));
    edges.extend(lower.into_iter().zip(upper));
    edges
}

fn center_corner_edges() -> Vec<Edge> {
    CORNERS
        .iter()
        .map(|corner| ([HALF; AXIS_COUNT], *corner))
        .collect()
}

fn face_corner_edges() -> Vec<Edge> {
    pair_edges(&FACE_CENTERS, &CORNERS, |center, corner| {
        shared_face(*center, *corner)
    })
}

fn vertical_cube_edges() -> Vec<Edge> {
    cube_edges()
        .into_iter()
        .filter(|(start, end)| start[0] == end[0] && start[1] == end[1])
        .collect()
}

fn cube_edges() -> Vec<Edge> {
    pair_edges(&CORNERS, &CORNERS, |a, b| {
        node_order(a, b) && difference_count(*a, *b) == 1
    })
}

fn pair_edges(
    left: &[Node],
    right: &[Node],
    predicate: impl Fn(&Node, &Node) -> bool,
) -> Vec<Edge> {
    left.iter()
        .flat_map(|a| {
            right
                .iter()
                .filter_map(|b| predicate(a, b).then_some((*a, *b)))
        })
        .collect()
}

fn periodic_nearest_edges(nodes: &[Node], target: f32) -> Vec<Edge> {
    pair_edges(nodes, nodes, |a, b| {
        node_order(a, b) && (periodic_distance(*a, *b) - target).abs() <= DISTANCE_TOLERANCE
    })
}

fn node_order(left: &Node, right: &Node) -> bool {
    left < right
}

fn difference_count(left: Node, right: Node) -> usize {
    left.iter().zip(right).filter(|(a, b)| **a != *b).count()
}

fn shared_face(center: Node, corner: Node) -> bool {
    (0..AXIS_COUNT).any(|axis| matches!(center[axis], 0.0 | 1.0) && corner[axis] == center[axis])
}

fn periodic_distance(left: Node, right: Node) -> f32 {
    let delta = std::array::from_fn(|axis| {
        let absolute = (left[axis] - right[axis]).abs();
        absolute.min(1.0 - absolute)
    });
    dot(delta, delta).sqrt()
}

fn euclidean_distance(left: Node, right: Node) -> f32 {
    let delta = subtract(left, right);
    dot(delta, delta).sqrt()
}

#[cfg(test)]
mod tests {
    use super::{evaluate_field, BCC_Z, DIAMOND_TRUSS, FCC_Z, KAGOME_TYPE_LATTICE};

    #[test]
    fn evaluates_research_lattice_fields() {
        for name in [BCC_Z, FCC_Z, DIAMOND_TRUSS, KAGOME_TYPE_LATTICE] {
            let values = evaluate_field(name, &[0.0], &[0.0], &[0.0]).unwrap();
            assert!(values[0].is_finite());
        }
    }
}

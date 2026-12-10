//! Bounded welding and topology for one block of a partitioned surface.

use crate::mesh::{root, union};
use crate::surface_stats::triangle_normal;

pub struct VertexGroups {
    pub first: Vec<usize>,
    pub inverse: Vec<i32>,
}

/// Group the rounded keys in NumPy's byte order, retaining the first coordinate.
pub fn group_vertices(keys: &[u8]) -> Result<VertexGroups, &'static str> {
    const KEY_BYTES: usize = 3 * size_of::<f64>();
    let (keys, remainder) = keys.as_chunks::<KEY_BYTES>();
    if !remainder.is_empty() || keys.len() > i32::MAX as usize {
        return Err("Invalid mesh block keys.");
    }
    let mut order: Vec<_> = (0..keys.len()).collect();
    order.sort_unstable_by_key(|&index| (&keys[index], index));

    let mut first = Vec::with_capacity(keys.len());
    let mut inverse = vec![0; keys.len()];
    for group in order.chunk_by(|&left, &right| keys[left] == keys[right]) {
        let index = first.len() as i32;
        first.push(group[0]);
        for &source in group {
            inverse[source] = index;
        }
    }
    Ok(VertexGroups { first, inverse })
}

pub struct CompactedBlock {
    pub used: Vec<usize>,
    pub faces: Vec<i32>,
}

/// Apply the weld map to faces using the canonical coordinates of shared vertices.
pub fn compact_welded_block(
    vertices: &[[f64; 3]],
    faces: &[[i32; 3]],
    inverse: &[i32],
) -> Result<CompactedBlock, &'static str> {
    if vertices.len() > i32::MAX as usize
        || inverse
            .iter()
            .any(|&index| index < 0 || index as usize >= vertices.len())
    {
        return Err("Invalid mesh block weld map.");
    }

    let mut compact = vec![-1; vertices.len()];
    let mut kept = Vec::with_capacity(3 * faces.len());
    for &face in faces {
        if face
            .iter()
            .any(|&index| index < 0 || index as usize >= inverse.len())
        {
            return Err("Invalid mesh block face indices.");
        }
        let welded = face.map(|index| inverse[index as usize] as usize);
        let [a, b, c] = welded.map(|index| vertices[index]);
        if triangle_normal(a, b, c) != [0.0; 3] {
            kept.extend(welded.map(|index| index as i32));
            for index in welded {
                compact[index] = 0;
            }
        }
    }
    let mut used = Vec::with_capacity(vertices.len());
    for (source, index) in compact.iter_mut().enumerate() {
        if *index == 0 {
            *index = used.len() as i32;
            used.push(source);
        }
    }
    for index in &mut kept {
        *index = compact[*index as usize];
    }
    Ok(CompactedBlock { used, faces: kept })
}

pub struct FaceTopology {
    pub edges: Vec<i32>,
    pub counts: Vec<i32>,
    pub balances: Vec<i32>,
    pub components: Vec<i32>,
    pub component_count: usize,
}

/// Classify edges whose two rounded endpoints can recur in one other block.
pub fn seam_edge_routes(
    vertices: &[[f64; 3]],
    edges: &[[i32; 2]],
    can_match_previous: &[bool],
    previous_bounds: &[[[f64; 3]; 2]],
    future_bounds: &[[[f64; 3]; 2]],
) -> Result<(Vec<bool>, Vec<bool>), &'static str> {
    if edges.len() != can_match_previous.len() {
        return Err("Each seam edge must have a previous-match flag.");
    }
    let mut previous = Vec::with_capacity(edges.len());
    let mut future = Vec::with_capacity(edges.len());
    for (&[left, right], &can_match) in edges.iter().zip(can_match_previous) {
        let a = vertices
            .get(left as usize)
            .ok_or("Invalid seam edge index.")?;
        let b = vertices
            .get(right as usize)
            .ok_or("Invalid seam edge index.")?;
        let contains_edge = |bounds: &[[f64; 3]; 2]| {
            (0..3).all(|axis| {
                let low = bounds[0][axis];
                let high = bounds[1][axis];
                low <= a[axis] && a[axis] <= high && low <= b[axis] && b[axis] <= high
            })
        };
        let seen = can_match && previous_bounds.iter().any(contains_edge);
        previous.push(seen);
        future.push(!seen && future_bounds.iter().any(contains_edge));
    }
    Ok((previous, future))
}

/// Group directed edge uses and join every face incident on an undirected edge.
pub fn face_topology(faces: &[i32]) -> Result<FaceTopology, &'static str> {
    let (triangles, remainder) = faces.as_chunks::<3>();
    if !remainder.is_empty() || faces.len() > i32::MAX as usize {
        return Err("Invalid mesh block faces.");
    }
    if faces.iter().any(|&index| index < 0) {
        return Err("Invalid mesh block face indices.");
    }
    let max_vertex = faces.iter().copied().max().unwrap_or(0) as u32;
    let vertex_bits = u32::BITS - max_vertex.leading_zeros();
    let face_bits = usize::BITS - triangles.len().saturating_sub(1).leading_zeros();
    let edge_shift = face_bits + 1;
    let edge_key = |from: i32, to: i32| (from.min(to) as u64) << vertex_bits | to.max(from) as u64;
    let face_use = |index: usize, from: i32, to: i32| (index as u64) << 1 | u64::from(from < to);

    if 2 * vertex_bits + edge_shift <= u64::BITS {
        // One word per directed edge: endpoints, face index, then direction.
        let face_mask = (1_u64 << face_bits) - 1;
        let mut uses = Vec::with_capacity(faces.len());
        for (index, &[a, b, c]) in triangles.iter().enumerate() {
            for (from, to) in [(a, b), (b, c), (c, a)] {
                uses.push((edge_key(from, to) << edge_shift) | face_use(index, from, to));
            }
        }
        uses.sort_unstable();
        Ok(group_edge_uses(
            &uses,
            triangles.len(),
            vertex_bits,
            |edge| edge >> edge_shift,
            |edge| ((edge >> 1) & face_mask) as usize,
        ))
    } else {
        // Large blocks (about 2.5M faces and up) do not fit one word: keep the
        // edge key and the face/direction in two words with the same order.
        let mut uses = Vec::with_capacity(faces.len());
        for (index, &[a, b, c]) in triangles.iter().enumerate() {
            for (from, to) in [(a, b), (b, c), (c, a)] {
                uses.push((edge_key(from, to), face_use(index, from, to)));
            }
        }
        uses.sort_unstable();
        Ok(group_edge_uses(
            &uses,
            triangles.len(),
            vertex_bits,
            |edge| edge.0,
            |edge| (edge.1 >> 1) as usize,
        ))
    }
}

trait EdgeUse: Copy {
    fn forward(self) -> i64;
}

impl EdgeUse for u64 {
    fn forward(self) -> i64 {
        (self & 1) as i64
    }
}

impl EdgeUse for (u64, u64) {
    fn forward(self) -> i64 {
        (self.1 & 1) as i64
    }
}

fn group_edge_uses<T: EdgeUse>(
    uses: &[T],
    face_count: usize,
    vertex_bits: u32,
    key_of: impl Fn(T) -> u64,
    face_of: impl Fn(T) -> usize,
) -> FaceTopology {
    let vertex_mask = (1_u64 << vertex_bits) - 1;
    let edge_groups = || uses.chunk_by(|&left, &right| key_of(left) == key_of(right));
    let edge_count = edge_groups().count();

    let mut parents: Vec<_> = (0..face_count).collect();
    let mut topology = FaceTopology {
        edges: Vec::with_capacity(2 * edge_count),
        counts: Vec::with_capacity(edge_count),
        balances: Vec::with_capacity(edge_count),
        components: Vec::with_capacity(edge_count),
        component_count: 0,
    };
    for group in edge_groups() {
        let key = key_of(group[0]);
        let face = face_of(group[0]);
        let mut forward = group[0].forward();
        for &edge in &group[1..] {
            union(&mut parents, face, face_of(edge));
            forward += edge.forward();
        }
        topology
            .edges
            .extend([(key >> vertex_bits) as i32, (key & vertex_mask) as i32]);
        topology.counts.push(group.len() as i32);
        topology
            .balances
            .push((2 * forward - group.len() as i64) as i32);
        topology.components.push(face as i32);
    }

    // Number components by their first face, as scipy does for the fallback.
    let mut labels = vec![-1; face_count];
    for face in 0..face_count {
        let representative = root(&mut parents, face);
        if labels[representative] < 0 {
            labels[representative] = topology.component_count as i32;
            topology.component_count += 1;
        }
    }
    for face in &mut topology.components {
        *face = labels[root(&mut parents, *face as usize)];
    }
    topology
}

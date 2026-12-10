use std::collections::hash_map::Entry;
use std::collections::{HashMap, HashSet, VecDeque};

use rayon::prelude::*;

use crate::surface_stats::triangle_normal;

pub mod precise;

const AXIS_COUNT: usize = 3;
const SIX: f64 = 6.0;
const TOPOLOGY_WELD_DECIMALS: u32 = 7;

/// Physical validity measurements for one triangle mesh.
pub struct MeshTopology {
    pub is_watertight: bool,
    pub is_manifold: bool,
    pub has_volume: bool,
    pub body_count: usize,
}

/// Exact generated-mesh cleanup output and contour-recovery decision.
pub struct GeneratedMeshCleanup {
    pub vertices: Vec<f32>,
    pub faces: Vec<i32>,
    pub requires_precise_contour: bool,
}

/// Remove coordinate-degenerate faces and weld exactly equal float32 vertices.
pub fn clean_generated_mesh(
    vertices: &[f32],
    faces: &[i32],
) -> Result<Option<GeneratedMeshCleanup>, String> {
    validate_mesh(vertices, faces)?;
    if !faces
        .par_chunks_exact(AXIS_COUNT)
        .any(|face| face_has_zero_area(vertices, face))
    {
        return Ok(None);
    }
    let (cleaned_vertices, cleaned_faces) = clean_degenerate_faces(vertices, faces);
    let requires_precise_contour = has_non_manifold_edge(&cleaned_faces);
    Ok(Some(GeneratedMeshCleanup {
        vertices: cleaned_vertices,
        faces: cleaned_faces,
        requires_precise_contour,
    }))
}

fn clean_degenerate_faces(vertices: &[f32], faces: &[i32]) -> (Vec<f32>, Vec<i32>) {
    let remap = exact_vertex_representatives(vertices);
    let valid_faces = faces
        .par_chunks_exact(AXIS_COUNT)
        .filter(|face| !face_has_zero_area(vertices, face))
        .flat_map_iter(|face| face.iter().map(|index| remap[*index as usize]))
        .collect::<Vec<_>>();
    compact_mesh(vertices, &valid_faces)
}

fn exact_vertex_representatives(vertices: &[f32]) -> Vec<i32> {
    // Sort exact coordinate bits with the original index as a tie breaker.
    // This retains the first vertex (including signed zero) and original order
    // after compaction, without a serial hash table or an intermediate mesh.
    let mut keys: Vec<u128> = vertices
        .par_chunks_exact(AXIS_COUNT)
        .enumerate()
        .map(|(index, point)| {
            point.iter().fold(0_u128, |key, value| {
                (key << u32::BITS) | u128::from(normalized_float_bits(*value))
            }) << u32::BITS
                | index as u128
        })
        .collect();
    keys.par_sort_unstable();
    let mut remap = vec![0; keys.len()];
    let mut previous = None;
    let mut representative = 0;
    for key in keys {
        let coordinate = key >> u32::BITS;
        let index = key as u32 as usize;
        if previous != Some(coordinate) {
            representative = index as i32;
            previous = Some(coordinate);
        }
        remap[index] = representative;
    }
    remap
}

fn normalized_float_bits(value: f32) -> u32 {
    if value == 0.0 {
        0
    } else {
        value.to_bits()
    }
}

fn face_has_zero_area(vertices: &[f32], face: &[i32]) -> bool {
    let a = point(vertices, face[0]);
    let b = point(vertices, face[1]);
    let c = point(vertices, face[2]);
    triangle_normal(a, b, c) == [0.0; AXIS_COUNT]
}

fn has_non_manifold_edge(faces: &[i32]) -> bool {
    let mut edges = packed_edges(faces);
    edges.par_sort_unstable();
    edge_run_has_non_pair(&edges)
}

fn packed_edges(faces: &[i32]) -> Vec<u64> {
    let mut edges = Vec::with_capacity(faces.len());
    for face in faces.chunks_exact(AXIS_COUNT) {
        edges.extend(triangle_edge_keys(face).map(pack_edge));
    }
    edges
}

fn pack_edge(edge: (i32, i32)) -> u64 {
    ((edge.0 as u32 as u64) << 32) | edge.1 as u32 as u64
}

fn edge_run_has_non_pair(edges: &[u64]) -> bool {
    let mut start = 0;
    while start < edges.len() {
        let mut stop = start + 1;
        while stop < edges.len() && edges[stop] == edges[start] {
            stop += 1;
        }
        if stop - start != 2 {
            return true;
        }
        start = stop;
    }
    false
}

/// Crop triangle centers to owned partition bounds and compact the mesh.
pub fn crop_partition_surface(
    vertices: &[f32],
    faces: &[i32],
    lower: [f32; AXIS_COUNT],
    upper: [f32; AXIS_COUNT],
    lower_active: [bool; AXIS_COUNT],
    upper_active: [bool; AXIS_COUNT],
) -> Result<(Vec<f32>, Vec<i32>), String> {
    validate_mesh(vertices, faces)?;
    let kept = kept_partition_faces(vertices, faces, lower, upper, lower_active, upper_active);
    Ok(compact_mesh(vertices, &kept))
}

fn kept_partition_faces(
    vertices: &[f32],
    faces: &[i32],
    lower: [f32; AXIS_COUNT],
    upper: [f32; AXIS_COUNT],
    lower_active: [bool; AXIS_COUNT],
    upper_active: [bool; AXIS_COUNT],
) -> Vec<i32> {
    faces
        .chunks_exact(AXIS_COUNT)
        .filter(|face| face_is_owned(vertices, face, lower, upper, lower_active, upper_active))
        .flatten()
        .copied()
        .collect()
}

fn face_is_owned(
    vertices: &[f32],
    face: &[i32],
    lower: [f32; AXIS_COUNT],
    upper: [f32; AXIS_COUNT],
    lower_active: [bool; AXIS_COUNT],
    upper_active: [bool; AXIS_COUNT],
) -> bool {
    (0..AXIS_COUNT).all(|axis| {
        axis_is_owned(
            face_center(vertices, face, axis),
            axis,
            lower,
            upper,
            lower_active,
            upper_active,
        )
    })
}

fn face_center(vertices: &[f32], face: &[i32], axis: usize) -> f32 {
    face.iter()
        .map(|index| vertices[*index as usize * AXIS_COUNT + axis])
        .sum::<f32>()
        / AXIS_COUNT as f32
}

fn axis_is_owned(
    center: f32,
    axis: usize,
    lower: [f32; AXIS_COUNT],
    upper: [f32; AXIS_COUNT],
    lower_active: [bool; AXIS_COUNT],
    upper_active: [bool; AXIS_COUNT],
) -> bool {
    (!lower_active[axis] || center >= lower[axis]) && (!upper_active[axis] || center < upper[axis])
}

fn compact_mesh<T: Copy>(vertices: &[T], faces: &[i32]) -> (Vec<T>, Vec<i32>) {
    let mut used = vec![false; vertices.len() / AXIS_COUNT];
    faces.iter().for_each(|index| used[*index as usize] = true);
    let remap = compact_vertex_map(&used);
    let output_vertices = compact_vertices(vertices, &used);
    let output_faces = faces.iter().map(|index| remap[*index as usize]).collect();
    (output_vertices, output_faces)
}

fn compact_vertex_map(used: &[bool]) -> Vec<i32> {
    let mut next = 0_i32;
    used.iter()
        .map(|is_used| {
            if !is_used {
                return -1;
            }
            let mapped = next;
            next += 1;
            mapped
        })
        .collect()
}

fn compact_vertices<T: Copy>(vertices: &[T], used: &[bool]) -> Vec<T> {
    vertices
        .chunks_exact(AXIS_COUNT)
        .zip(used)
        .filter_map(|(point, is_used)| is_used.then_some(point))
        .flatten()
        .copied()
        .collect()
}

/// Split selected triangle faces into four midpoint-connected triangles.
pub fn subdivide_triangles(
    vertices: &[f32],
    faces: &[i32],
    selected_faces: &[i64],
) -> Result<(Vec<f32>, Vec<i32>, Vec<i64>), String> {
    validate_mesh(vertices, faces)?;
    let selected: HashSet<usize> = selected_faces.iter().filter_map(valid_face_index).collect();
    let mut output = SubdivisionOutput::new(vertices, faces.len(), selected.len());
    for (face_index, face) in faces.chunks_exact(AXIS_COUNT).enumerate() {
        output.append(face_index, face, &selected);
    }
    Ok(output.finish())
}

fn valid_face_index(index: &i64) -> Option<usize> {
    (*index >= 0).then_some(*index as usize)
}

struct SubdivisionOutput {
    vertices: Vec<f32>,
    faces: Vec<i32>,
    selected_faces: Vec<i64>,
    midpoints: HashMap<(i32, i32), i32>,
}

impl SubdivisionOutput {
    fn new(vertices: &[f32], face_values: usize, selected_count: usize) -> Self {
        Self {
            vertices: vertices.to_vec(),
            faces: Vec::with_capacity(face_values + selected_count * 9),
            selected_faces: Vec::with_capacity(selected_count * 4),
            midpoints: HashMap::new(),
        }
    }

    fn append(&mut self, face_index: usize, face: &[i32], selected: &HashSet<usize>) {
        if !selected.contains(&face_index) {
            self.faces.extend_from_slice(face);
            return;
        }
        let mids = triangle_midpoints(face, &mut self.vertices, &mut self.midpoints);
        append_child_faces(face, mids, &mut self.faces, &mut self.selected_faces);
    }

    fn finish(self) -> (Vec<f32>, Vec<i32>, Vec<i64>) {
        (self.vertices, self.faces, self.selected_faces)
    }
}

/// Traverse edge-connected faces without crossing the supplied normal threshold.
pub fn select_smooth_faces(
    faces: &[i32],
    normals: &[f64],
    seed: i64,
    minimum_dot: f64,
) -> Result<Vec<i64>, String> {
    validate_smooth_selection(faces, normals, seed)?;
    let neighbors = face_neighbors(faces);
    let mut selected = vec![false; faces.len() / AXIS_COUNT];
    let mut pending = VecDeque::from([seed as usize]);
    selected[seed as usize] = true;
    traverse_smooth_faces(
        normals,
        minimum_dot,
        &neighbors,
        &mut selected,
        &mut pending,
    );
    Ok(selected_indices(&selected))
}

fn validate_smooth_selection(faces: &[i32], normals: &[f64], seed: i64) -> Result<(), String> {
    let face_count = faces.len() / AXIS_COUNT;
    if faces.len() % AXIS_COUNT != 0 || normals.len() != faces.len() {
        return Err("Faces and normals must contain matching XYZ rows.".to_string());
    }
    if seed < 0 || seed as usize >= face_count {
        return Err("Seed face index is outside the face array.".to_string());
    }
    Ok(())
}

fn face_neighbors(faces: &[i32]) -> Vec<HashSet<usize>> {
    let mut edge_faces: HashMap<(i32, i32), Vec<usize>> = HashMap::new();
    for (face_id, face) in faces.chunks_exact(AXIS_COUNT).enumerate() {
        for edge in triangle_edge_keys(face) {
            edge_faces.entry(edge).or_default().push(face_id);
        }
    }
    neighbor_sets(faces.len() / AXIS_COUNT, edge_faces.values())
}

fn triangle_edge_keys(face: &[i32]) -> [(i32, i32); AXIS_COUNT] {
    [
        edge_key(face[0], face[1]),
        edge_key(face[1], face[2]),
        edge_key(face[2], face[0]),
    ]
}

fn edge_key(left: i32, right: i32) -> (i32, i32) {
    (left.min(right), left.max(right))
}

fn neighbor_sets<'a>(
    face_count: usize,
    groups: impl Iterator<Item = &'a Vec<usize>>,
) -> Vec<HashSet<usize>> {
    let mut neighbors = vec![HashSet::new(); face_count];
    for group in groups {
        for face in group {
            neighbors[*face].extend(group.iter().copied().filter(|other| other != face));
        }
    }
    neighbors
}

fn traverse_smooth_faces(
    normals: &[f64],
    minimum_dot: f64,
    neighbors: &[HashSet<usize>],
    selected: &mut [bool],
    pending: &mut VecDeque<usize>,
) {
    while let Some(current) = pending.pop_front() {
        for neighbor in neighbors[current].iter().copied() {
            select_smooth_neighbor(current, neighbor, normals, minimum_dot, selected, pending);
        }
    }
}

fn select_smooth_neighbor(
    current: usize,
    neighbor: usize,
    normals: &[f64],
    minimum_dot: f64,
    selected: &mut [bool],
    pending: &mut VecDeque<usize>,
) {
    if selected[neighbor] || normal_dot(normals, current, neighbor) < minimum_dot {
        return;
    }
    selected[neighbor] = true;
    pending.push_back(neighbor);
}

fn normal_dot(normals: &[f64], left: usize, right: usize) -> f64 {
    let left_start = left * AXIS_COUNT;
    let right_start = right * AXIS_COUNT;
    (0..AXIS_COUNT)
        .map(|axis| normals[left_start + axis] * normals[right_start + axis])
        .sum()
}

fn selected_indices(selected: &[bool]) -> Vec<i64> {
    selected
        .iter()
        .enumerate()
        .filter_map(|(index, value)| value.then_some(index as i64))
        .collect()
}

fn triangle_midpoints(
    face: &[i32],
    vertices: &mut Vec<f32>,
    midpoints: &mut HashMap<(i32, i32), i32>,
) -> [i32; AXIS_COUNT] {
    [
        midpoint_index(face[0], face[1], vertices, midpoints),
        midpoint_index(face[1], face[2], vertices, midpoints),
        midpoint_index(face[2], face[0], vertices, midpoints),
    ]
}

fn midpoint_index(
    left: i32,
    right: i32,
    vertices: &mut Vec<f32>,
    midpoints: &mut HashMap<(i32, i32), i32>,
) -> i32 {
    let key = (left.min(right), left.max(right));
    if let Some(index) = midpoints.get(&key) {
        return *index;
    }
    let index = (vertices.len() / AXIS_COUNT) as i32;
    append_midpoint(left as usize, right as usize, vertices);
    midpoints.insert(key, index);
    index
}

fn append_midpoint(left: usize, right: usize, vertices: &mut Vec<f32>) {
    let left_start = left * AXIS_COUNT;
    let right_start = right * AXIS_COUNT;
    for axis in 0..AXIS_COUNT {
        vertices.push((vertices[left_start + axis] + vertices[right_start + axis]) * 0.5);
    }
}

fn append_child_faces(
    face: &[i32],
    midpoints: [i32; AXIS_COUNT],
    faces: &mut Vec<i32>,
    selected: &mut Vec<i64>,
) {
    let start = faces.len() / AXIS_COUNT;
    let children = [
        [face[0], midpoints[0], midpoints[2]],
        [face[1], midpoints[1], midpoints[0]],
        [face[2], midpoints[2], midpoints[1]],
        [midpoints[0], midpoints[1], midpoints[2]],
    ];
    faces.extend(children.into_iter().flatten());
    selected.extend((start..start + 4).map(|index| index as i64));
}

/// Merge vertices after decimal quantization and reindex all faces.
pub fn weld_vertices(
    vertices: &[f32],
    faces: &[i32],
    decimals: u32,
) -> Result<(Vec<f32>, Vec<i32>), String> {
    validate_mesh(vertices, faces)?;
    let keys = vertex_keys(vertices, decimals);
    let (unique, remap) = unique_vertices(&keys);
    let welded = unique_coordinates(vertices, &unique);
    let remapped = remap_faces(faces, &remap);
    Ok((welded, remapped))
}

/// Merge vertices by Euclidean tolerance and return a clean compact mesh.
pub fn weld_vertices_by_tolerance(
    vertices: &[f32],
    faces: &[i32],
    tolerance: f32,
) -> Result<(Vec<f32>, Vec<i32>), String> {
    validate_mesh(vertices, faces)?;
    if !tolerance.is_finite() || tolerance <= 0.0 {
        return Err("Vertex weld tolerance must be positive.".to_string());
    }
    let mut parents: Vec<usize> = (0..vertices.len() / AXIS_COUNT).collect();
    spatial_union(vertices, tolerance, &mut parents);
    let rooted_faces = rooted_unique_faces(&mut parents, faces);
    Ok(compact_rooted_mesh(vertices, &rooted_faces))
}

fn spatial_union(vertices: &[f32], tolerance: f32, parents: &mut [usize]) {
    let mut buckets: HashMap<[i64; AXIS_COUNT], Vec<usize>> = HashMap::new();
    for (index, point) in vertices.chunks_exact(AXIS_COUNT).enumerate() {
        let cell = spatial_cell(point, tolerance);
        union_neighboring_points(vertices, point, cell, tolerance, index, &buckets, parents);
        buckets.entry(cell).or_default().push(index);
    }
}

fn union_neighboring_points(
    vertices: &[f32],
    point: &[f32],
    cell: [i64; AXIS_COUNT],
    tolerance: f32,
    index: usize,
    buckets: &HashMap<[i64; AXIS_COUNT], Vec<usize>>,
    parents: &mut [usize],
) {
    for x in -1..=1 {
        for y in -1..=1 {
            union_cell(
                vertices,
                point,
                [cell[0] + x, cell[1] + y, cell[2] - 1],
                tolerance,
                index,
                buckets,
                parents,
            );
            union_cell(
                vertices,
                point,
                [cell[0] + x, cell[1] + y, cell[2]],
                tolerance,
                index,
                buckets,
                parents,
            );
            union_cell(
                vertices,
                point,
                [cell[0] + x, cell[1] + y, cell[2] + 1],
                tolerance,
                index,
                buckets,
                parents,
            );
        }
    }
}

fn union_cell(
    vertices: &[f32],
    point: &[f32],
    cell: [i64; AXIS_COUNT],
    tolerance: f32,
    index: usize,
    buckets: &HashMap<[i64; AXIS_COUNT], Vec<usize>>,
    parents: &mut [usize],
) {
    for candidate in buckets.get(&cell).into_iter().flatten() {
        if squared_distance(vertices, point, *candidate) <= tolerance * tolerance {
            union(parents, index, *candidate);
        }
    }
}

fn spatial_cell(point: &[f32], tolerance: f32) -> [i64; AXIS_COUNT] {
    std::array::from_fn(|axis| (point[axis] / tolerance).floor() as i64)
}

fn squared_distance(vertices: &[f32], point: &[f32], index: usize) -> f32 {
    let offset = index * AXIS_COUNT;
    (0..AXIS_COUNT)
        .map(|axis| (point[axis] - vertices[offset + axis]).powi(2))
        .sum()
}

fn rooted_unique_faces(parents: &mut [usize], faces: &[i32]) -> Vec<[usize; 3]> {
    let mut seen = HashSet::new();
    let mut rooted = Vec::new();
    for face in faces.chunks_exact(AXIS_COUNT) {
        let roots = std::array::from_fn(|axis| root(parents, face[axis] as usize));
        let mut canonical = roots;
        canonical.sort_unstable();
        if canonical[0] != canonical[1] && canonical[1] != canonical[2] && seen.insert(canonical) {
            rooted.push(roots);
        }
    }
    rooted
}

fn compact_rooted_mesh(vertices: &[f32], faces: &[[usize; 3]]) -> (Vec<f32>, Vec<i32>) {
    let mut lookup = HashMap::new();
    let mut unique = Vec::new();
    let remapped = faces
        .iter()
        .flat_map(|face| face.map(|root| compact_index(root, &mut lookup, &mut unique)))
        .collect();
    (unique_coordinates(vertices, &unique), remapped)
}

fn compact_index(root: usize, lookup: &mut HashMap<usize, i32>, unique: &mut Vec<usize>) -> i32 {
    *lookup.entry(root).or_insert_with(|| {
        unique.push(root);
        unique.len() as i32 - 1
    })
}

/// Analyze edge closure, winding, volume, and connected bodies.
pub fn analyze_topology(
    vertices: &[f32],
    faces: &[i32],
    minimum_volume: f64,
    relative_tolerance: f64,
) -> Result<MeshTopology, String> {
    validate_mesh(vertices, faces)?;
    let (vertices, faces) = weld_vertices(vertices, faces, TOPOLOGY_WELD_DECIMALS)?;
    let faces = remove_degenerate_faces(&faces);
    let edges = edge_usage(&faces);
    let watertight = !faces.is_empty() && edges.values().all(|usage| usage.count == 2);
    let manifold = watertight && edges.values().all(|usage| usage.direction == 0);
    let tolerance = volume_tolerance(&vertices, minimum_volume, relative_tolerance);
    let has_volume = manifold && signed_volume(&vertices, &faces).abs() > tolerance;
    Ok(MeshTopology {
        is_watertight: watertight,
        is_manifold: manifold,
        has_volume,
        body_count: body_count(vertices.len() / AXIS_COUNT, &faces),
    })
}

fn remove_degenerate_faces(faces: &[i32]) -> Vec<i32> {
    faces
        .chunks_exact(AXIS_COUNT)
        .filter(|face| face[0] != face[1] && face[1] != face[2] && face[2] != face[0])
        .flatten()
        .copied()
        .collect()
}

/// Return outward triangle indices without mutating the input arrays.
pub fn outward_faces(vertices: &[f32], faces: &[i32]) -> Result<Vec<i32>, String> {
    validate_mesh(vertices, faces)?;
    if signed_six_volume(vertices, faces) >= 0.0 {
        return Ok(faces.to_vec());
    }
    Ok(faces
        .chunks_exact(AXIS_COUNT)
        .flat_map(|face| [face[0], face[2], face[1]])
        .collect())
}

fn validate_mesh<T>(vertices: &[T], faces: &[i32]) -> Result<(), String> {
    if vertices.len() % AXIS_COUNT != 0 || faces.len() % AXIS_COUNT != 0 {
        return Err("Mesh arrays must contain XYZ rows.".to_string());
    }
    let count = vertices.len() / AXIS_COUNT;
    if faces
        .iter()
        .any(|index| *index < 0 || *index as usize >= count)
    {
        return Err("Mesh face index is outside the vertex array.".to_string());
    }
    Ok(())
}

fn vertex_keys(vertices: &[f32], decimals: u32) -> Vec<[i64; AXIS_COUNT]> {
    let scale = 10_f64.powi(decimals as i32);
    vertices
        .chunks_exact(AXIS_COUNT)
        .map(|point| std::array::from_fn(|axis| (point[axis] as f64 * scale).round() as i64))
        .collect()
}

fn unique_vertices(keys: &[[i64; AXIS_COUNT]]) -> (Vec<usize>, Vec<i32>) {
    let mut lookup = HashMap::with_capacity(keys.len());
    let mut unique = Vec::with_capacity(keys.len());
    let mut remap = Vec::with_capacity(keys.len());
    for (index, key) in keys.iter().enumerate() {
        let mapped = match lookup.entry(*key) {
            Entry::Occupied(entry) => *entry.get(),
            Entry::Vacant(entry) => {
                let mapped = unique.len() as i32;
                unique.push(index);
                entry.insert(mapped);
                mapped
            }
        };
        remap.push(mapped);
    }
    (unique, remap)
}

fn unique_coordinates(vertices: &[f32], unique: &[usize]) -> Vec<f32> {
    unique
        .iter()
        .flat_map(|index| {
            let start = index * AXIS_COUNT;
            vertices[start..start + AXIS_COUNT].iter().copied()
        })
        .collect()
}

fn remap_faces(faces: &[i32], remap: &[i32]) -> Vec<i32> {
    faces.iter().map(|index| remap[*index as usize]).collect()
}

#[derive(Default)]
struct EdgeUsage {
    count: usize,
    direction: i32,
}

fn edge_usage(faces: &[i32]) -> HashMap<(i32, i32), EdgeUsage> {
    let mut edges = HashMap::new();
    for face in faces.chunks_exact(AXIS_COUNT) {
        add_face_edges(&mut edges, face);
    }
    edges
}

fn add_face_edges(edges: &mut HashMap<(i32, i32), EdgeUsage>, face: &[i32]) {
    for (start, end) in [(face[0], face[1]), (face[1], face[2]), (face[2], face[0])] {
        let key = (start.min(end), start.max(end));
        let usage = edges.entry(key).or_default();
        usage.count += 1;
        usage.direction += if start < end { 1 } else { -1 };
    }
}

pub(crate) fn retain_primary_shell(vertices: &[f32], faces: &[i32]) -> (Vec<f32>, Vec<i32>) {
    let count = faces.len() / 3;
    let mut parents: Vec<usize> = (0..count).collect();
    let mut owner = HashMap::new();
    for (i, face) in faces.chunks_exact(3).enumerate() {
        for (a, b) in [(face[0], face[1]), (face[1], face[2]), (face[2], face[0])] {
            if let Some(other) = owner.insert((a.min(b), a.max(b)), i) {
                union(&mut parents, i, other);
            }
        }
    }
    let labels: Vec<_> = (0..count).map(|i| root(&mut parents, i)).collect();
    let mut volumes = vec![0.0; count];
    for (face, &id) in faces.chunks_exact(3).zip(&labels) {
        volumes[id] += triangle_six_volume(vertices, face);
    }
    let largest = labels
        .iter()
        .copied()
        .max_by(|a, b| volumes[*a].abs().total_cmp(&volumes[*b].abs()));
    let mut selected: Vec<i32> = faces
        .chunks_exact(3)
        .zip(labels)
        .filter(|(_, i)| Some(*i) == largest)
        .flat_map(|(face, _)| face.iter().copied())
        .collect();
    if largest.is_some_and(|i| volumes[i] < 0.0) {
        for f in selected.chunks_exact_mut(3) {
            f.swap(1, 2);
        }
    }
    compact_mesh(vertices, &selected)
}

pub(crate) fn signed_volume(vertices: &[f32], faces: &[i32]) -> f64 {
    signed_six_volume(vertices, faces) / SIX
}

fn signed_six_volume(vertices: &[f32], faces: &[i32]) -> f64 {
    faces
        .chunks_exact(AXIS_COUNT)
        .map(|face| triangle_six_volume(vertices, face))
        .sum()
}

fn triangle_six_volume(vertices: &[f32], face: &[i32]) -> f64 {
    let a = point(vertices, face[0]);
    let b = point(vertices, face[1]);
    let c = point(vertices, face[2]);
    a[0] * (b[1] * c[2] - b[2] * c[1])
        + a[1] * (b[2] * c[0] - b[0] * c[2])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
}

fn point(vertices: &[f32], index: i32) -> [f64; AXIS_COUNT] {
    let offset = index as usize * AXIS_COUNT;
    [
        vertices[offset] as f64,
        vertices[offset + 1] as f64,
        vertices[offset + 2] as f64,
    ]
}

fn volume_tolerance(vertices: &[f32], minimum: f64, relative: f64) -> f64 {
    let extents = mesh_extents(vertices);
    minimum.max(extents.iter().product::<f64>().abs() * relative)
}

fn mesh_extents(vertices: &[f32]) -> [f64; AXIS_COUNT] {
    let mut minimum = [f64::INFINITY; AXIS_COUNT];
    let mut maximum = [f64::NEG_INFINITY; AXIS_COUNT];
    for point in vertices.chunks_exact(AXIS_COUNT) {
        update_extents(point, &mut minimum, &mut maximum);
    }
    std::array::from_fn(|axis| (maximum[axis] - minimum[axis]).max(0.0))
}

fn update_extents(point: &[f32], minimum: &mut [f64; 3], maximum: &mut [f64; 3]) {
    for axis in 0..AXIS_COUNT {
        minimum[axis] = minimum[axis].min(point[axis] as f64);
        maximum[axis] = maximum[axis].max(point[axis] as f64);
    }
}

fn body_count(vertex_count: usize, faces: &[i32]) -> usize {
    let mut parents: Vec<usize> = (0..vertex_count).collect();
    let mut referenced = HashSet::new();
    for face in faces.chunks_exact(AXIS_COUNT) {
        connect_face(&mut parents, &mut referenced, face);
    }
    referenced
        .into_iter()
        .map(|index| root(&mut parents, index))
        .collect::<HashSet<_>>()
        .len()
}

fn connect_face(parents: &mut [usize], referenced: &mut HashSet<usize>, face: &[i32]) {
    let indices = [face[0] as usize, face[1] as usize, face[2] as usize];
    referenced.extend(indices);
    union(parents, indices[0], indices[1]);
    union(parents, indices[0], indices[2]);
}

pub(crate) fn union(parents: &mut [usize], left: usize, right: usize) {
    let left_root = root(parents, left);
    let right_root = root(parents, right);
    parents[right_root] = left_root;
}

pub(crate) fn root(parents: &mut [usize], mut index: usize) -> usize {
    while parents[index] != index {
        parents[index] = parents[parents[index]];
        index = parents[index];
    }
    index
}

#[cfg(test)]
mod tests {
    use super::{
        analyze_topology, clean_generated_mesh, outward_faces, weld_vertices,
        weld_vertices_by_tolerance,
    };

    const VERTICES: [f32; 12] = [0., 0., 0., 1., 0., 0., 0., 1., 0., 0., 0., 1.];
    const FACES: [i32; 12] = [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3];

    #[test]
    fn tolerance_weld_crosses_quantization_bins() {
        let vertices = [0.000004, 0., 0., 1., 0., 0., 0., 1., 0., 0.000006, 0., 0.];
        let faces = [0, 1, 2, 3, 1, 2];
        let result = weld_vertices_by_tolerance(&vertices, &faces, 0.00001).unwrap();
        assert_eq!(result.0.len(), 9);
        assert_eq!(result.1.len(), 3);
    }

    #[test]
    fn tetrahedron_is_one_solid_body() {
        let topology = analyze_topology(&VERTICES, &FACES, 1e-12, 1e-9).unwrap();
        assert!(topology.is_watertight && topology.is_manifold && topology.has_volume);
        assert_eq!(1, topology.body_count);
    }

    #[test]
    fn duplicate_vertices_are_welded() {
        let vertices = [0., 0., 0., 0.00001, 0., 0.];
        let (welded, _) = weld_vertices(&vertices, &[], 4).unwrap();
        assert_eq!(3, welded.len());
    }

    #[test]
    fn inward_faces_are_reversed() {
        let inward: Vec<i32> = FACES
            .chunks_exact(3)
            .flat_map(|face| [face[0], face[2], face[1]])
            .collect();
        assert_eq!(FACES, outward_faces(&VERTICES, &inward).unwrap().as_slice());
    }

    #[test]
    fn collapsed_face_does_not_break_solid_topology() {
        let mut faces = FACES.to_vec();
        faces.extend([0, 0, 1]);
        let topology = analyze_topology(&VERTICES, &faces, 1e-12, 1e-9).unwrap();
        assert!(topology.is_watertight && topology.is_manifold && topology.has_volume);
    }

    #[test]
    fn generated_cleanup_removes_zero_area_face_without_changing_tetrahedron() {
        let mut faces = vec![0, 1, 1];
        faces.extend(FACES);
        let cleaned = clean_generated_mesh(&VERTICES, &faces).unwrap().unwrap();
        let actual = indexed_coordinates(&cleaned.vertices, &cleaned.faces);
        let expected = indexed_coordinates(&VERTICES, &FACES);
        assert_eq!(expected, actual);
        assert!(!cleaned.requires_precise_contour);
    }

    fn indexed_coordinates(vertices: &[f32], faces: &[i32]) -> Vec<f32> {
        faces
            .iter()
            .flat_map(|index| {
                let start = *index as usize * 3;
                vertices[start..start + 3].iter().copied()
            })
            .collect()
    }
}

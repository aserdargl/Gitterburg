//! Close an axis-aligned cut through a triangle surface, including STL triangle soup.

use std::collections::{HashMap, HashSet};

use lyon_tessellation::geometry_builder::{BuffersBuilder, VertexBuffers};
use lyon_tessellation::math::{point, Point};
use lyon_tessellation::{FillOptions, FillTessellator, FillVertex};

type Point2 = [f64; 2];

pub(super) struct SectionCap {
    pub(super) points: Vec<[f64; 3]>,
    pub(super) faces: Vec<u32>,
    pub(super) complete: bool,
}

#[derive(Default)]
struct Contours {
    points: Vec<Point2>,
    indices: HashMap<[u64; 2], usize>,
    edges: HashSet<[usize; 2]>,
    plane_edges: HashSet<[usize; 2]>,
}

impl Contours {
    fn index(&mut self, point: Point2) -> usize {
        let key = point.map(|coordinate| (coordinate + 0.0).to_bits());
        *self.indices.entry(key).or_insert_with(|| {
            let index = self.points.len();
            self.points.push(point);
            index
        })
    }

    fn add_triangle(
        &mut self,
        triangle: [[f64; 3]; 3],
        axis: usize,
        cut: f64,
    ) -> Result<(), &'static str> {
        let positive = triangle.map(|p| p[axis] > cut);
        if positive[0] == positive[1] && positive[1] == positive[2] {
            return Ok(());
        }
        let mut ends = [(0, false); 2];
        let mut crossings = 0;
        for (a, b) in [(0, 1), (1, 2), (2, 0)] {
            if positive[a] == positive[b] {
                continue;
            }
            // Start at the lower endpoint so adjacent facets produce identical
            // intersections even if their vertex order is reversed.
            let (low, high) = if positive[a] {
                (triangle[b], triangle[a])
            } else {
                (triangle[a], triangle[b])
            };
            let on_plane = low[axis] == cut;
            let t = (cut - low[axis]) / (high[axis] - low[axis]);
            let project = |i| low[i] + t * (high[i] - low[i]);
            let point = [project((axis + 1) % 3), project((axis + 2) % 3)];
            if !point.iter().all(|coordinate| coordinate.is_finite()) {
                return Err("Invalid section contour coordinates.");
            }
            ends[crossings] = (self.index(point), on_plane);
            crossings += 1;
        }
        let [(a, a_on_plane), (b, b_on_plane)] = ends;
        if a == b {
            return Ok(());
        }
        let edge = [a.min(b), a.max(b)];
        if a_on_plane && b_on_plane {
            // Two kept facets sharing an edge on the plane only touch it.
            if !self.plane_edges.insert(edge) {
                self.plane_edges.remove(&edge);
            }
        } else {
            self.edges.insert(edge);
        }
        Ok(())
    }

    fn loops(&self) -> (Vec<Vec<usize>>, bool) {
        let mut neighbors = vec![Vec::new(); self.points.len()];
        for &[a, b] in self.edges.union(&self.plane_edges) {
            neighbors[a].push(b);
            neighbors[b].push(a);
        }
        let mut visited = vec![false; self.points.len()];
        let mut stack = Vec::new();
        let mut component = Vec::new();
        let mut loops = Vec::new();
        let mut complete = true;
        for start in 0..self.points.len() {
            if visited[start] || neighbors[start].is_empty() {
                continue;
            }
            let mut closed = true;
            component.clear();
            visited[start] = true;
            stack.push(start);
            while let Some(vertex) = stack.pop() {
                closed &= neighbors[vertex].len() % 2 == 0;
                component.push(vertex);
                for &next in &neighbors[vertex] {
                    if !visited[next] {
                        visited[next] = true;
                        stack.push(next);
                    }
                }
            }
            if !closed {
                complete = false;
                continue;
            }
            // A vertex may belong to several contours that meet on the plane.
            // With even degree, consuming edges makes closed walks that Lyon
            // can fill together without having to choose which branches pair.
            for &start in &component {
                while !neighbors[start].is_empty() {
                    let mut ring = Vec::new();
                    let mut vertex = start;
                    loop {
                        ring.push(vertex);
                        let next = neighbors[vertex].pop().unwrap();
                        let reverse = neighbors[next]
                            .iter()
                            .position(|&other| other == vertex)
                            .unwrap();
                        neighbors[next].swap_remove(reverse);
                        vertex = next;
                        if vertex == start {
                            break;
                        }
                    }
                    loops.push(ring);
                }
            }
        }
        (loops, complete)
    }
}

pub(super) fn section_cap(
    meshes: &[(&[f64], &[i64])],
    axis: usize,
    cut: f64,
) -> Result<SectionCap, &'static str> {
    if axis >= 3 || !cut.is_finite() {
        return Err("Invalid section plane.");
    }
    let mut contours = Contours::default();
    for &(points, faces) in meshes {
        let (points, point_tail) = points.as_chunks::<3>();
        let (faces, face_tail) = faces.as_chunks::<3>();
        if !point_tail.is_empty() || !face_tail.is_empty() {
            return Err("Expected 3D points and triangle indices.");
        }
        for &face in faces {
            let [Some(a), Some(b), Some(c)] = face.map(|index| points.get(index as usize)) else {
                return Err("Section mesh contains an invalid face index.");
            };
            contours.add_triangle([*a, *b, *c], axis, cut)?;
        }
    }
    let (rings, complete) = contours.loops();
    let mut cap = SectionCap {
        points: Vec::new(),
        faces: Vec::new(),
        complete,
    };
    if rings.is_empty() {
        return Ok(cap);
    }

    // Translate and scale before converting to the tessellator's f32 coordinates.
    let mut min = [f64::INFINITY; 2];
    let mut max = [f64::NEG_INFINITY; 2];
    for index in rings.iter().flatten() {
        let [u, v] = contours.points[*index];
        min = [min[0].min(u), min[1].min(v)];
        max = [max[0].max(u), max[1].max(v)];
    }
    let scale = (max[0] - min[0]).max(max[1] - min[1]);
    if !scale.is_finite() || scale == 0.0 {
        return Err("Invalid section contour coordinates.");
    }
    let project = |index: usize| {
        let [u, v] = contours.points[index];
        point(((u - min[0]) / scale) as f32, ((v - min[1]) / scale) as f32)
    };
    let mut triangles = VertexBuffers::<Point, u32>::new();
    let mut tessellator = FillTessellator::new();
    let options = FillOptions::even_odd();
    let mut output = BuffersBuilder::new(&mut triangles, |vertex: FillVertex| vertex.position());
    let mut builder = tessellator.builder(&options, &mut output);
    for ring in rings {
        builder.begin(project(ring[0]));
        for index in ring.into_iter().skip(1) {
            builder.line_to(project(index));
        }
        builder.end(true);
    }
    builder
        .build()
        .map_err(|_| "Could not triangulate the section contours.")?;
    cap.points = triangles
        .vertices
        .into_iter()
        .map(|point| {
            let mut vertex = [cut; 3];
            vertex[(axis + 1) % 3] = min[0] + f64::from(point.x) * scale;
            vertex[(axis + 2) % 3] = min[1] + f64::from(point.y) * scale;
            vertex
        })
        .collect();
    cap.faces = triangles.indices;
    Ok(cap)
}

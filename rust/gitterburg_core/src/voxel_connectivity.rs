//! Bounded face-connected voxel labeling and bridge operations.

use std::collections::BTreeMap;

use ndarray::{Array3, ArrayView2, ArrayView3};

pub struct Component {
    pub size: i64,
    pub on_plate: bool,
    pub first_voxel: i64,
}

pub struct LabeledTile {
    pub labels: Array3<i64>,
    pub components: Vec<Component>,
}

/// Give each component an ID in the order of its first voxel in the tile.
pub fn label_tile(
    solid: ArrayView3<'_, bool>,
    origin: [usize; 3],
    volume_shape: [usize; 3],
    first_id: i64,
    plate_axis: usize,
    plate: usize,
) -> Result<LabeledTile, &'static str> {
    let placement = TilePlacement::new(solid.shape(), origin, volume_shape)?;
    if first_id <= 0 || plate_axis >= 3 {
        return Err("Invalid voxel component ID or build plate axis.");
    }
    let mut labels = Array3::<i64>::zeros(solid.raw_dim());
    let mut forest = LabelForest::new();
    for ((x, y, z), &active) in solid.indexed_iter() {
        if !active {
            continue;
        }
        let neighbors = [
            x.checked_sub(1).map_or(0, |x| labels[[x, y, z]]),
            y.checked_sub(1).map_or(0, |y| labels[[x, y, z]]),
            z.checked_sub(1).map_or(0, |z| labels[[x, y, z]]),
        ];
        let mut roots = neighbors.into_iter().filter(|&label| label != 0);
        let local = match roots.next() {
            Some(first) => roots.fold(forest.root(first as usize), |first, label| {
                forest.union(first, label as usize)
            }),
            None => forest.add(),
        };
        labels[[x, y, z]] = local as i64;
    }

    let mut components: Vec<Component> = Vec::new();
    let mut compact = vec![0; forest.parents.len()];
    for ((x, y, z), label) in labels.indexed_iter_mut() {
        if *label == 0 {
            continue;
        }
        let root = forest.root(*label as usize);
        let voxel = [x, y, z];
        let on_plate = origin[plate_axis] + voxel[plate_axis] == plate;
        if compact[root] == 0 {
            let id = first_id
                .checked_add(components.len() as i64)
                .ok_or("Voxel component IDs exceed the supported range.")?;
            compact[root] = id;
            components.push(Component {
                size: 0,
                on_plate: false,
                first_voxel: placement.flat_index(voxel),
            });
        }
        let id = compact[root];
        let component = &mut components[(id - first_id) as usize];
        component.size += 1;
        component.on_plate |= on_plate;
        *label = id;
    }
    Ok(LabeledTile { labels, components })
}

struct LabelForest {
    parents: Vec<usize>,
    ranks: Vec<u8>,
}

impl LabelForest {
    fn new() -> Self {
        Self {
            parents: vec![0],
            ranks: vec![0],
        }
    }

    fn add(&mut self) -> usize {
        let label = self.parents.len();
        self.parents.push(label);
        self.ranks.push(0);
        label
    }

    fn root(&mut self, mut label: usize) -> usize {
        while self.parents[label] != label {
            let parent = self.parents[label];
            self.parents[label] = self.parents[parent];
            label = self.parents[label];
        }
        label
    }

    fn union(&mut self, first: usize, second: usize) -> usize {
        let mut first = self.root(first);
        let mut second = self.root(second);
        if first == second {
            return first;
        }
        if self.ranks[first] < self.ranks[second] {
            std::mem::swap(&mut first, &mut second);
        }
        self.parents[second] = first;
        if self.ranks[first] == self.ranks[second] {
            self.ranks[first] += 1;
        }
        first
    }
}

/// Report adjacent non-background component IDs in lexicographic order.
pub fn seam_pairs(
    previous: ArrayView2<'_, i64>,
    current: ArrayView2<'_, i64>,
) -> Result<Vec<[i64; 2]>, &'static str> {
    if previous.dim() != current.dim() {
        return Err("Adjacent voxel label planes have different shapes.");
    }
    let mut pairs: Vec<_> = previous
        .iter()
        .zip(current.iter())
        .filter_map(|(&a, &b)| (a > 0 && b > 0).then_some([a, b]))
        .collect();
    pairs.sort_unstable();
    pairs.dedup();
    Ok(pairs)
}

#[derive(Clone, Copy)]
pub struct BridgeCandidate {
    pub component: i64,
    pub distance: f64,
    pub start: i64,
    pub end: i64,
}

pub fn bridge_candidates(
    labels: ArrayView3<'_, i64>,
    distances: ArrayView3<'_, f64>,
    destinations: ArrayView3<'_, i64>,
    origin: [usize; 3],
    volume_shape: [usize; 3],
    anchor: i64,
) -> Result<Vec<BridgeCandidate>, &'static str> {
    if labels.dim() != distances.dim() || labels.dim() != destinations.dim() {
        return Err("Voxel bridge input tiles must share one shape.");
    }
    let placement = TilePlacement::new(labels.shape(), origin, volume_shape)?;
    let mut best = BTreeMap::<i64, BridgeCandidate>::new();
    for ((x, y, z), &component) in labels.indexed_iter() {
        if component == 0 || component == anchor {
            continue;
        }
        let index = [x, y, z];
        let candidate = BridgeCandidate {
            component,
            distance: distances[index],
            start: placement.flat_index(index),
            end: destinations[index],
        };
        best.entry(component)
            .and_modify(|current| {
                if precedes(&candidate, current) {
                    *current = candidate;
                }
            })
            .or_insert(candidate);
    }
    Ok(best.into_values().collect())
}

fn precedes(candidate: &BridgeCandidate, current: &BridgeCandidate) -> bool {
    let a = candidate.distance;
    let b = current.distance;
    a < b
        || (!a.is_nan() && b.is_nan())
        || ((a == b || (a.is_nan() && b.is_nan())) && candidate.start < current.start)
}

/// Add the center and six face neighbors of each bridge voxel to the solid.
pub fn add_bridge_halo(
    solid: ArrayView3<'_, bool>,
    halo: ArrayView3<'_, bool>,
) -> Result<(Array3<bool>, usize), &'static str> {
    let (nx, ny, nz) = solid.dim();
    if halo.dim() != (nx + 2, ny + 2, nz + 2) {
        return Err("Bridge halo must extend one voxel past each face of the tile.");
    }
    let mut added = 0;
    let result = Array3::from_shape_fn(solid.raw_dim(), |(x, y, z)| {
        if solid[[x, y, z]] {
            return true;
        }
        let (x, y, z) = (x + 1, y + 1, z + 1);
        let bridge = halo[[x, y, z]]
            || halo[[x - 1, y, z]]
            || halo[[x + 1, y, z]]
            || halo[[x, y - 1, z]]
            || halo[[x, y + 1, z]]
            || halo[[x, y, z - 1]]
            || halo[[x, y, z + 1]];
        added += usize::from(bridge);
        bridge
    });
    Ok((result, added))
}

struct TilePlacement {
    origin_index: usize,
    x_stride: usize,
    y_stride: usize,
}

impl TilePlacement {
    fn new(shape: &[usize], origin: [usize; 3], total: [usize; 3]) -> Result<Self, &'static str> {
        const BOUNDS_ERROR: &str = "Voxel tile exceeds the source volume bounds.";
        const SIZE_ERROR: &str = "Voxel indices exceed the supported range.";
        for axis in 0..3 {
            if origin[axis] > total[axis] || shape[axis] > total[axis] - origin[axis] {
                return Err(BOUNDS_ERROR);
            }
        }
        let x_stride = total[1].checked_mul(total[2]).ok_or(SIZE_ERROR)?;
        let size = x_stride.checked_mul(total[0]).ok_or(SIZE_ERROR)?;
        i64::try_from(size).map_err(|_| SIZE_ERROR)?;
        // Empty tiles never request an index.
        let origin_index = if shape.contains(&0) {
            0
        } else {
            origin[0] * x_stride + origin[1] * total[2] + origin[2]
        };
        Ok(Self {
            origin_index,
            x_stride,
            y_stride: total[2],
        })
    }

    fn flat_index(&self, [x, y, z]: [usize; 3]) -> i64 {
        (self.origin_index + x * self.x_stride + y * self.y_stride + z) as i64
    }
}

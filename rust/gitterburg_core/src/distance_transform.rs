//! One axis of the separable squared Euclidean distance transform.

use ndarray::{Array3, ArrayView1, ArrayView3, ArrayViewMut1, Axis};

pub type DistanceBatch = (Array3<f64>, Option<Array3<i64>>);

/// Propagate distances and optional source IDs across complete lines.
/// A batch may contain any subset of lines perpendicular to the chosen axis.
pub fn transform_axis(
    cost: ArrayView3<'_, f64>,
    source_ids: Option<ArrayView3<'_, i64>>,
    axis: usize,
    weight: f64,
) -> Result<Option<DistanceBatch>, &'static str> {
    let length = *cost
        .shape()
        .get(axis)
        .ok_or("Invalid distance transform axis.")?;
    if !weight.is_finite() || weight <= 0.0 {
        return Ok(None);
    }
    if source_ids
        .as_ref()
        .is_some_and(|ids| ids.shape() != cost.shape())
    {
        return Err("Distance and source ID volumes have different shapes.");
    }
    let axis = Axis(axis);
    let mut distances = Array3::zeros(cost.raw_dim());
    let mut envelope = Envelope::new(length, weight);
    let lines = cost.lanes(axis).into_iter();
    let output = distances.lanes_mut(axis).into_iter();
    let nearest = if let Some(source_ids) = source_ids {
        let mut nearest = Array3::zeros(cost.raw_dim());
        let sources = source_ids.lanes(axis).into_iter();
        let owners = nearest.lanes_mut(axis).into_iter();
        for (((line, distance), source), mut owners) in lines.zip(output).zip(sources).zip(owners) {
            if !envelope.transform(line, distance, |index, site| owners[index] = source[site]) {
                return Ok(None);
            }
        }
        Some(nearest)
    } else {
        for (line, distance) in lines.zip(output) {
            if !envelope.transform(line, distance, |_, _| {}) {
                return Ok(None);
            }
        }
        None
    };
    Ok(Some((distances, nearest)))
}

struct Envelope {
    weight: f64,
    sites: Vec<usize>,
    starts: Vec<f64>,
}

impl Envelope {
    fn new(length: usize, weight: f64) -> Self {
        Self {
            weight,
            sites: Vec::with_capacity(length),
            starts: Vec::with_capacity(length),
        }
    }

    fn transform(
        &mut self,
        line: ArrayView1<'_, f64>,
        mut output: ArrayViewMut1<'_, f64>,
        mut save_site: impl FnMut(usize, usize),
    ) -> bool {
        if !self.build(line.view()) {
            return false;
        }
        if self.sites.is_empty() {
            output.fill(f64::INFINITY);
            for index in 0..output.len() {
                save_site(index, 0);
            }
            return true;
        }
        let mut level = 0;
        for (index, distance) in output.iter_mut().enumerate() {
            // At an exact crossing, keep the earlier site on this axis.
            while level + 1 < self.starts.len() && self.starts[level + 1] < index as f64 {
                level += 1;
            }
            let site = self.sites[level];
            let offset = index.abs_diff(site) as f64;
            *distance = self.weight * (offset * offset) + line[site];
            save_site(index, site);
        }
        true
    }

    fn build(&mut self, line: ArrayView1<'_, f64>) -> bool {
        self.sites.clear();
        self.starts.clear();
        for (site, &cost) in line.iter().enumerate() {
            if !cost.is_finite() {
                continue;
            }
            let point = site as f64;
            let height = cost + self.weight * point * point;
            let mut start = f64::NEG_INFINITY;
            while let Some(&previous) = self.sites.last() {
                let previous_point = previous as f64;
                let previous_height =
                    line[previous] + self.weight * previous_point * previous_point;
                let denominator = 2.0 * self.weight * (point - previous_point);
                start = (height - previous_height) / denominator;
                if !start.is_finite() || !denominator.is_finite() {
                    return false;
                }
                if start > self.starts[self.starts.len() - 1] {
                    break;
                }
                self.sites.pop();
                self.starts.pop();
            }
            self.sites.push(site);
            self.starts.push(start);
        }
        true
    }
}

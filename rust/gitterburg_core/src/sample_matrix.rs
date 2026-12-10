//! Ordered Cartesian experiment matrices indexed without storing their rows.

pub struct CartesianSampleMatrix {
    level_counts: Vec<usize>,
    row_count: usize,
}

impl CartesianSampleMatrix {
    pub fn new(level_counts: Vec<usize>, max_rows: usize) -> Result<Self, String> {
        let row_count = level_counts.iter().try_fold(1usize, |count, &levels| {
            count.checked_mul(levels).filter(|&next| next <= max_rows)
        });
        let row_count = row_count
            .filter(|&count| count > 0 && count <= max_rows)
            .ok_or_else(|| format!("Combination count must be between 1 and {max_rows}."))?;
        Ok(Self {
            level_counts,
            row_count,
        })
    }

    pub fn row_count(&self) -> usize {
        self.row_count
    }

    /// Return one level index per axis, with the last axis varying fastest.
    pub fn levels(&self, mut row: usize) -> Option<Vec<usize>> {
        if row >= self.row_count {
            return None;
        }
        let mut offsets = vec![0; self.level_counts.len()];
        for (offset, &level_count) in offsets.iter_mut().zip(&self.level_counts).rev() {
            *offset = row % level_count;
            row /= level_count;
        }
        Some(offsets)
    }
}

//! Exact quantiles from bounded batches of disk-backed scalar values.

const RADIX: usize = 256;
const BYTE_BITS: u32 = 8;
type Histogram = [usize; RADIX];

#[derive(Clone, Copy)]
pub enum QuantileMethod {
    Linear,
    InvertedCdf,
}

pub type BatchVisitor<'a, T> =
    dyn FnMut(&[T], Option<&[bool]>) -> Result<bool, &'static str> + Send + 'a;

pub enum ScanError<E> {
    Read(E),
    InvalidInput(&'static str),
}

pub trait RadixFloat: Copy {
    const BITS: u32;

    fn raw_bits(self) -> u64;
    fn is_nan(self) -> bool;
    fn from_raw_bits(bits: u64) -> f64;
}

impl RadixFloat for f32 {
    const BITS: u32 = 32;

    fn raw_bits(self) -> u64 {
        u64::from(self.to_bits())
    }

    fn is_nan(self) -> bool {
        f32::is_nan(self)
    }

    fn from_raw_bits(bits: u64) -> f64 {
        f64::from(f32::from_bits(bits as u32))
    }
}

impl RadixFloat for f64 {
    const BITS: u32 = 64;

    fn raw_bits(self) -> u64 {
        self.to_bits()
    }

    fn is_nan(self) -> bool {
        f64::is_nan(self)
    }

    fn from_raw_bits(bits: u64) -> f64 {
        f64::from_bits(bits)
    }
}

/// Rescan the source one radix byte at a time, selecting both adjacent
/// order statistics together. The reader supplies the working-set limit.
pub fn quantile<T: RadixFloat, E>(
    fraction: f64,
    method: QuantileMethod,
    mut scan: impl FnMut(&mut BatchVisitor<'_, T>) -> Result<(), ScanError<E>>,
) -> Result<f64, ScanError<E>> {
    if !(0.0..=1.0).contains(&fraction) {
        return Err(ScanError::InvalidInput(
            "Quantile must be between zero and one.",
        ));
    }

    let mut first = [0; RADIX];
    let mut count = 0;
    let mut has_nan = false;
    let first_shift = T::BITS - BYTE_BITS;
    scan(&mut |values, mask| {
        visit_selected(values, mask, |value: T| {
            if value.is_nan() {
                has_nan = true;
                return false;
            }
            first[digit(ordered_bits(value), first_shift)] += 1;
            count += 1;
            true
        })
    })?;
    if has_nan {
        return Ok(f64::NAN);
    }
    if count == 0 {
        return Err(ScanError::InvalidInput(
            "Boundary mask contains no valid voxels.",
        ));
    }

    let position = match method {
        QuantileMethod::Linear => fraction * (count - 1) as f64,
        QuantileMethod::InvertedCdf => {
            ((fraction * count as f64).ceil() - 1.0).clamp(0.0, (count - 1) as f64)
        }
    };
    let low_index = position.floor() as usize;
    let high_index = position.ceil() as usize;
    let mut low = Rank::new(low_index);
    let mut high = Rank::new(high_index);
    low.advance(&first).map_err(ScanError::InvalidInput)?;
    high.advance(&first).map_err(ScanError::InvalidInput)?;

    for shift in (0..first_shift).step_by(BYTE_BITS as usize).rev() {
        let mut low_counts = [0; RADIX];
        let mut high_counts = [0; RADIX];
        let shared_prefix = low.prefix == high.prefix;
        let prefix_shift = shift + BYTE_BITS;
        scan(&mut |values, mask| {
            visit_selected(values, mask, |value: T| {
                let ordered = ordered_bits(value);
                let prefix = ordered >> prefix_shift;
                if prefix == low.prefix {
                    low_counts[digit(ordered, shift)] += 1;
                } else if !shared_prefix && prefix == high.prefix {
                    high_counts[digit(ordered, shift)] += 1;
                }
                true
            })
        })?;
        low.advance(&low_counts).map_err(ScanError::InvalidInput)?;
        high.advance(if shared_prefix {
            &low_counts
        } else {
            &high_counts
        })
        .map_err(ScanError::InvalidInput)?;
    }

    let low = from_ordered_bits::<T>(low.prefix);
    if low_index == high_index {
        return Ok(low);
    }
    let high = from_ordered_bits::<T>(high.prefix);
    Ok(low + (high - low) * (position - low_index as f64))
}

fn visit_selected<T: Copy>(
    values: &[T],
    mask: Option<&[bool]>,
    mut visit: impl FnMut(T) -> bool,
) -> Result<bool, &'static str> {
    match mask {
        Some(mask) if mask.len() != values.len() => {
            Err("Quantile value and mask batches differ in length.")
        }
        Some(mask) => Ok(values
            .iter()
            .zip(mask)
            .all(|(&value, &active)| !active || visit(value))),
        None => Ok(values.iter().copied().all(visit)),
    }
}

struct Rank {
    remaining: usize,
    prefix: u64,
}

impl Rank {
    fn new(remaining: usize) -> Self {
        Self {
            remaining,
            prefix: 0,
        }
    }

    fn advance(&mut self, counts: &Histogram) -> Result<(), &'static str> {
        for (next, &count) in counts.iter().enumerate() {
            if self.remaining < count {
                self.prefix = (self.prefix << BYTE_BITS) | next as u64;
                return Ok(());
            }
            self.remaining -= count;
        }
        Err("Quantile rank is missing from the disk volume.")
    }
}

fn digit(ordered: u64, shift: u32) -> usize {
    ((ordered >> shift) & 0xff) as usize
}

fn ordered_bits<T: RadixFloat>(value: T) -> u64 {
    let raw = value.raw_bits();
    let sign = 1 << (T::BITS - 1);
    if raw & sign != 0 {
        !raw & word_mask::<T>()
    } else {
        raw ^ sign
    }
}

fn from_ordered_bits<T: RadixFloat>(bits: u64) -> f64 {
    let sign = 1 << (T::BITS - 1);
    let raw = if bits & sign != 0 {
        bits ^ sign
    } else {
        !bits & word_mask::<T>()
    };
    T::from_raw_bits(raw)
}

fn word_mask<T: RadixFloat>() -> u64 {
    u64::MAX >> (u64::BITS - T::BITS)
}

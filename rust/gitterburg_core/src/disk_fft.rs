//! Planned one-axis FFTs for bounded batches of disk-backed volumes.

use std::sync::Arc;

use ndarray::{Array3, ArrayView3, Axis};
use rustfft::{num_complex::Complex, Fft, FftDirection, FftNum, FftPlanner};

pub struct AxisFft<T: FftNum> {
    fft: Arc<dyn Fft<T>>,
    scale: Option<T>,
}

impl<T: FftNum> AxisFft<T> {
    pub fn new(length: usize, inverse: bool) -> Result<Self, &'static str> {
        if length == 0 {
            return Err("An FFT axis must have at least one sample.");
        }
        let direction = if inverse {
            FftDirection::Inverse
        } else {
            FftDirection::Forward
        };
        let fft = FftPlanner::<T>::new().plan_fft(length, direction);
        let scale = inverse.then(|| T::one() / T::from_usize(length).unwrap());
        Ok(Self { fft, scale })
    }

    pub fn transform_real(
        &self,
        values: ArrayView3<'_, T>,
        axis: usize,
    ) -> Result<Array3<Complex<T>>, &'static str> {
        self.transform(values, axis, |value| Complex::new(value, T::zero()))
    }

    pub fn transform_complex(
        &self,
        values: ArrayView3<'_, Complex<T>>,
        axis: usize,
    ) -> Result<Array3<Complex<T>>, &'static str> {
        self.transform(values, axis, |value| value)
    }

    fn transform<S: Copy>(
        &self,
        values: ArrayView3<'_, S>,
        axis: usize,
        as_complex: impl Fn(S) -> Complex<T>,
    ) -> Result<Array3<Complex<T>>, &'static str> {
        let order = match axis {
            0 => [1, 2, 0],
            1 => [0, 2, 1],
            2 => [0, 1, 2],
            _ => return Err("Invalid FFT axis."),
        };
        let length = self.fft.len();
        if values.shape()[axis] != length {
            return Err("FFT batch axis length does not match the plan.");
        }
        // Keep the transforming axis contiguous in the output so each FFT
        // runs directly on its destination buffer.
        let oriented = values.permuted_axes(order);
        let mut result = Array3::zeros(oriented.raw_dim());
        let mut scratch =
            vec![Complex::new(T::zero(), T::zero()); self.fft.get_inplace_scratch_len()];
        let target = result.as_slice_mut().expect("new FFT output is contiguous");
        for (source, dest) in oriented
            .lanes(Axis(2))
            .into_iter()
            .zip(target.chunks_exact_mut(length))
        {
            for (value, &input) in dest.iter_mut().zip(source.iter()) {
                *value = as_complex(input);
            }
            self.fft.process_with_scratch(dest, &mut scratch);
            if let Some(scale) = self.scale {
                for value in dest {
                    *value = *value * scale;
                }
            }
        }
        let mut original_order = [0; 3];
        for (position, dimension) in order.into_iter().enumerate() {
            original_order[dimension] = position;
        }
        Ok(result.permuted_axes(original_order))
    }
}

use std::fmt::{self, Write as _};

/// Format finite values like the existing Python general-format exports.
pub(crate) struct SignificantDigits(pub(crate) f64, pub(crate) usize);

impl fmt::Display for SignificantDigits {
    fn fmt(&self, output: &mut fmt::Formatter<'_>) -> fmt::Result {
        let Self(value, digits) = *self;
        if value.is_nan() {
            return output.write_str("nan");
        }
        if value.is_infinite() {
            return output.write_str(if value.is_sign_negative() {
                "-inf"
            } else {
                "inf"
            });
        }

        let mut scientific = ScientificBuffer::default();
        write!(&mut scientific, "{:.*e}", digits - 1, value.abs())?;
        let (mantissa, exponent) = scientific.as_str()?.split_once('e').ok_or(fmt::Error)?;
        let exponent: i32 = exponent.parse().map_err(|_| fmt::Error)?;
        let (first, fraction) = mantissa.split_once('.').ok_or(fmt::Error)?;
        let fraction = fraction.trim_end_matches('0');
        if value.is_sign_negative() {
            output.write_char('-')?;
        }
        if exponent < -4 || exponent >= digits as i32 {
            output.write_str(first)?;
            if !fraction.is_empty() {
                write!(output, ".{fraction}")?;
            }
            return write!(output, "e{exponent:+03}");
        }
        if exponent < 0 {
            output.write_str("0.")?;
            write_zeros(output, (-exponent - 1) as usize)?;
            return write!(output, "{first}{fraction}");
        }
        let before_point = exponent as usize;
        let (whole, rest) = fraction.split_at(before_point.min(fraction.len()));
        write!(output, "{first}{whole}")?;
        write_zeros(output, before_point - whole.len())?;
        if !rest.is_empty() {
            write!(output, ".{rest}")?;
        }
        Ok(())
    }
}

fn write_zeros(output: &mut fmt::Formatter<'_>, count: usize) -> fmt::Result {
    for _ in 0..count {
        output.write_char('0')?;
    }
    Ok(())
}

#[derive(Default)]
pub(crate) struct ScientificBuffer {
    bytes: [u8; 32],
    len: usize,
}

impl ScientificBuffer {
    pub(crate) fn as_str(&self) -> Result<&str, fmt::Error> {
        std::str::from_utf8(&self.bytes[..self.len]).map_err(|_| fmt::Error)
    }
}

impl fmt::Write for ScientificBuffer {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        let end = self.len + text.len();
        self.bytes
            .get_mut(self.len..end)
            .ok_or(fmt::Error)?
            .copy_from_slice(text.as_bytes());
        self.len = end;
        Ok(())
    }
}

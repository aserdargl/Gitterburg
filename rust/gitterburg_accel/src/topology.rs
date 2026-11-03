//! Linear elastic HEX8 analysis and filtered SIMP optimality updates.
use numpy::{IntoPyArray, PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const ELEMENT_DOFS: usize = 24;
const MIN_STIFFNESS: f64 = 1e-6;
const PENALTY: i32 = 3;
const MOVE_LIMIT: f64 = 0.15;
const MIN_DENSITY: f64 = 0.001;
const CG_TOLERANCE: f64 = 1e-7;
const CG_ITERATIONS: usize = 2500;

fn invalid(message: &str) -> PyErr {
    PyValueError::new_err(message.to_owned())
}

/// Full integration of an isotropic, cubic eight-node element (E = 1).
#[pyfunction]
pub fn topology_hex_stiffness<'py>(
    py: Python<'py>,
    size: f64,
    poisson: f64,
) -> PyResult<&'py PyArray2<f64>> {
    if !size.is_finite() || size <= 0.0 || !poisson.is_finite() || !(-0.99..0.49).contains(&poisson)
    {
        return Err(invalid("Invalid cell size or Poisson ratio."));
    }
    let k = hex_stiffness(size, poisson);
    Ok(ndarray::Array2::from_shape_vec((24, 24), k)
        .unwrap()
        .into_pyarray(py))
}

fn hex_stiffness(size: f64, nu: f64) -> Vec<f64> {
    let corners = [
        [-1., -1., -1.],
        [1., -1., -1.],
        [1., 1., -1.],
        [-1., 1., -1.],
        [-1., -1., 1.],
        [1., -1., 1.],
        [1., 1., 1.],
        [-1., 1., 1.],
    ];
    let mut d = [[0.; 6]; 6];
    let scale = 1. / ((1. + nu) * (1. - 2. * nu));
    for i in 0..3 {
        for j in 0..3 {
            d[i][j] = scale * if i == j { 1. - nu } else { nu };
        }
    }
    for i in 3..6 {
        d[i][i] = scale * (1. - 2. * nu) / 2.;
    }
    let g = 1. / 3.0_f64.sqrt();
    let mut k = vec![0.; 576];
    for x in [-g, g] {
        for y in [-g, g] {
            for z in [-g, g] {
                let mut b = [[0.; 24]; 6];
                for (n, s) in corners.iter().enumerate() {
                    let dx = s[0] * (1. + s[1] * y) * (1. + s[2] * z) / (4. * size);
                    let dy = s[1] * (1. + s[0] * x) * (1. + s[2] * z) / (4. * size);
                    let dz = s[2] * (1. + s[0] * x) * (1. + s[1] * y) / (4. * size);
                    let a = n * 3;
                    b[0][a] = dx;
                    b[1][a + 1] = dy;
                    b[2][a + 2] = dz;
                    b[3][a] = dy;
                    b[3][a + 1] = dx;
                    b[4][a + 1] = dz;
                    b[4][a + 2] = dy;
                    b[5][a] = dz;
                    b[5][a + 2] = dx;
                }
                let mut db = [[0.; 24]; 6];
                for i in 0..6 {
                    for j in 0..24 {
                        for a in 0..6 {
                            db[i][j] += d[i][a] * b[a][j];
                        }
                    }
                }
                for i in 0..24 {
                    for j in 0..24 {
                        for a in 0..6 {
                            k[i * 24 + j] += b[a][i] * db[a][j] * size.powi(3) / 8.;
                        }
                    }
                }
            }
        }
    }
    k
}

struct SparseMatrix {
    rows: Vec<Vec<(usize, f64)>>,
    diagonal: Vec<f64>,
    fixed: Vec<bool>,
}

impl SparseMatrix {
    fn assemble(dofs: &[i64], k: &[f64], rho: &[f64], fixed: &[bool], young: f64) -> Self {
        let mut rows = vec![Vec::new(); fixed.len()];
        for (e, edofs) in dofs.chunks_exact(24).enumerate() {
            let modulus = young * (MIN_STIFFNESS + (1. - MIN_STIFFNESS) * rho[e].powi(PENALTY));
            for i in 0..24 {
                let row = edofs[i] as usize;
                if fixed[row] {
                    continue;
                }
                for j in 0..24 {
                    let column = edofs[j] as usize;
                    if !fixed[column] {
                        rows[row].push((column, modulus * k[i * 24 + j]));
                    }
                }
            }
        }
        let mut diagonal = vec![1.; fixed.len()];
        for (i, row) in rows.iter_mut().enumerate() {
            row.sort_unstable_by_key(|entry| entry.0);
            let mut merged: Vec<(usize, f64)> = Vec::with_capacity(row.len());
            for &(column, value) in row.iter() {
                if let Some(last) = merged.last_mut() {
                    if last.0 == column {
                        last.1 += value;
                        continue;
                    }
                }
                merged.push((column, value));
            }
            if fixed[i] {
                merged.push((i, 1.));
            }
            diagonal[i] = merged
                .iter()
                .find(|entry| entry.0 == i)
                .map_or(0., |entry| entry.1);
            *row = merged;
        }
        Self {
            rows,
            diagonal,
            fixed: fixed.to_vec(),
        }
    }

    fn multiply(&self, x: &[f64]) -> Vec<f64> {
        self.rows
            .iter()
            .map(|row| row.iter().map(|&(j, v)| v * x[j]).sum())
            .collect()
    }

    fn solve(
        &self,
        force: &[f64],
        cancelled: Option<&PyObject>,
    ) -> Result<(Vec<f64>, f64), String> {
        if self.diagonal.iter().any(|v| !v.is_finite() || *v <= 0.) {
            return Err("Unconstrained or empty degrees of freedom.".into());
        }
        let mut r: Vec<f64> = force
            .iter()
            .enumerate()
            .map(|(i, &v)| if self.fixed[i] { 0. } else { v })
            .collect();
        let norm = dot(&r, &r).sqrt();
        if norm <= 0. {
            return Err("No nonzero load on free nodes.".into());
        }
        let mut x = vec![0.; force.len()];
        let mut z: Vec<f64> = r.iter().zip(&self.diagonal).map(|(r, d)| r / d).collect();
        let mut p = z.clone();
        let mut rz = dot(&r, &z);
        for iteration in 0..CG_ITERATIONS {
            if iteration % 16 == 0 && is_cancelled(cancelled) {
                return Err("Topology operation cancelled.".into());
            }
            let ap = self.multiply(&p);
            let pap = dot(&p, &ap);
            if !pap.is_finite() || pap <= 0. {
                return Err("Elastic system is singular; check supports and connectivity.".into());
            }
            let alpha = rz / pap;
            for i in 0..x.len() {
                x[i] += alpha * p[i];
                r[i] -= alpha * ap[i];
            }
            let residual = dot(&r, &r).sqrt() / norm;
            if residual < CG_TOLERANCE {
                return Ok((x, residual));
            }
            for i in 0..z.len() {
                z[i] = r[i] / self.diagonal[i];
            }
            let next = dot(&r, &z);
            let beta = next / rz;
            for i in 0..p.len() {
                p[i] = z[i] + beta * p[i];
            }
            rz = next;
        }
        Err(
            "Elastic solver did not converge; increase the retained volume or reduce resolution."
                .into(),
        )
    }
}

fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(a, b)| a * b).sum()
}

fn is_cancelled(callback: Option<&PyObject>) -> bool {
    callback.map_or(false, |callback| {
        Python::with_gil(|py| {
            callback
                .call0(py)
                .and_then(|value| value.extract::<bool>(py))
                .unwrap_or(true)
        })
    })
}

type AnalysisOutput<'py> = (&'py PyArray1<f64>, &'py PyArray1<f64>, f64, f64);

/// Solve constrained elasticity and return displacement, unit-E energies and compliance.
#[pyfunction]
#[pyo3(signature = (dofs, stiffness, density, fixed, force, young, cancelled=None))]
pub fn topology_analyze<'py>(
    py: Python<'py>,
    dofs: PyReadonlyArray2<'py, i64>,
    stiffness: PyReadonlyArray2<'py, f64>,
    density: PyReadonlyArray1<'py, f64>,
    fixed: PyReadonlyArray1<'py, i64>,
    force: PyReadonlyArray1<'py, f64>,
    young: f64,
    cancelled: Option<PyObject>,
) -> PyResult<AnalysisOutput<'py>> {
    let (dofs, k, rho, indices, f) = (
        dofs.as_slice()?,
        stiffness.as_slice()?,
        density.as_slice()?,
        fixed.as_slice()?,
        force.as_slice()?,
    );
    if rho.is_empty()
        || dofs.len() != rho.len() * ELEMENT_DOFS
        || k.len() != 576
        || f.is_empty()
        || f.len() % 3 != 0
        || f.len() > 200_000
        || rho.len() > 32_768
        || !young.is_finite()
        || young <= 0.
        || dofs
            .iter()
            .chain(indices)
            .any(|&i| i < 0 || i as usize >= f.len())
        || rho.iter().any(|v| !v.is_finite() || *v < 0. || *v > 1.)
        || f.iter().chain(k).any(|v| !v.is_finite())
    {
        return Err(invalid("Invalid topology analysis arrays or material."));
    }
    let mut constrained = vec![false; f.len()];
    for &i in indices {
        constrained[i as usize] = true;
    }
    let solved = py
        .allow_threads(|| {
            let matrix = SparseMatrix::assemble(dofs, k, rho, &constrained, young);
            let (u, residual) = matrix.solve(f, cancelled.as_ref())?;
            let energies: Vec<f64> = dofs
                .chunks_exact(24)
                .map(|ed| {
                    let mut value = 0.;
                    for i in 0..24 {
                        for j in 0..24 {
                            value += u[ed[i] as usize] * k[i * 24 + j] * u[ed[j] as usize];
                        }
                    }
                    value.max(0.)
                })
                .collect();
            let compliance = dot(f, &u);
            Ok::<_, String>((u, energies, compliance, residual))
        })
        .map_err(|error| invalid(&error))?;
    Ok((
        solved.0.into_pyarray(py),
        solved.1.into_pyarray(py),
        solved.2,
        solved.3,
    ))
}

/// Sensitivity filtering followed by a volume-constrained OC density update.
#[pyfunction]
pub fn topology_update<'py>(
    py: Python<'py>,
    density: PyReadonlyArray1<'py, f64>,
    energies: PyReadonlyArray1<'py, f64>,
    offsets: PyReadonlyArray1<'py, i64>,
    neighbors: PyReadonlyArray1<'py, i64>,
    weights: PyReadonlyArray1<'py, f64>,
    passive: PyReadonlyArray1<'py, i64>,
    target: f64,
) -> PyResult<&'py PyArray1<f64>> {
    let (rho, ce, ptr, cols, w, mask) = (
        density.as_slice()?,
        energies.as_slice()?,
        offsets.as_slice()?,
        neighbors.as_slice()?,
        weights.as_slice()?,
        passive.as_slice()?,
    );
    let n = rho.len();
    if n == 0
        || ce.len() != n
        || mask.len() != n
        || ptr.len() != n + 1
        || cols.len() != w.len()
        || ptr[0] != 0
        || ptr[n] != cols.len() as i64
        || ptr.windows(2).any(|p| p[0] < 0 || p[1] < p[0])
        || cols.iter().any(|&i| i < 0 || i as usize >= n)
        || w.iter().any(|v| !v.is_finite() || *v <= 0.)
        || rho.iter().any(|v| !v.is_finite() || *v < 0. || *v > 1.)
        || ce.iter().any(|v| !v.is_finite() || *v < 0.)
        || mask.iter().any(|&v| !(-1..=1).contains(&v))
        || !target.is_finite()
        || target <= 0.
        || target >= 1.
    {
        return Err(invalid("Invalid SIMP update arrays or volume fraction."));
    }
    let minimum: f64 = mask
        .iter()
        .map(|&m| {
            if m == 1 {
                1.
            } else if m == 0 {
                MIN_DENSITY
            } else {
                0.
            }
        })
        .sum();
    let maximum = mask.iter().filter(|&&m| m != -1).count() as f64;
    if target * (n as f64) < minimum || target * (n as f64) > maximum {
        return Err(invalid(
            "Target volume conflicts with protected or excluded regions.",
        ));
    }
    let result = py.allow_threads(|| {
        let sensitivity: Vec<f64> = rho
            .iter()
            .zip(ce)
            .map(|(r, e)| -3. * r.powi(2) * e)
            .collect();
        let mut filtered = vec![0.; n];
        for i in 0..n {
            let mut sum = 0.;
            for a in ptr[i] as usize..ptr[i + 1] as usize {
                let j = cols[a] as usize;
                if mask[j] != -1 {
                    filtered[i] += w[a] * rho[j] * sensitivity[j];
                    sum += w[a];
                }
            }
            filtered[i] /= rho[i].max(0.01) * sum.max(1e-30);
        }
        let mut lower = 0.;
        let mut upper = filtered.iter().map(|v| -v).fold(1e-30, f64::max) * 1e6;
        let mut candidate = rho.to_vec();
        for _ in 0..100 {
            let lambda = (lower + upper) / 2.;
            for i in 0..n {
                candidate[i] = match mask[i] {
                    1 => 1.,
                    -1 => 0.,
                    _ => (rho[i] * (-filtered[i] / lambda).max(0.).sqrt()).clamp(
                        (rho[i] - MOVE_LIMIT).max(MIN_DENSITY),
                        (rho[i] + MOVE_LIMIT).min(1.),
                    ),
                };
            }
            if candidate.iter().sum::<f64>() > target * n as f64 {
                lower = lambda;
            } else {
                upper = lambda;
            }
            if (upper - lower) / (upper + lower + 1e-30) < 1e-8 {
                break;
            }
        }
        candidate
    });
    Ok(result.into_pyarray(py))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn hex_element_has_rigid_translations_and_is_symmetric() {
        let k = hex_stiffness(2., 0.3);
        for i in 0..24 {
            for j in 0..24 {
                assert!((k[i * 24 + j] - k[j * 24 + i]).abs() < 1e-12);
            }
            for axis in 0..3 {
                assert!((0..8).map(|n| k[i * 24 + n * 3 + axis]).sum::<f64>().abs() < 1e-12);
            }
        }
    }
}

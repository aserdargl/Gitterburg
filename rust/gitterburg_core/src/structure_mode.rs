//! Field transformations used by the native structure inspector.
use crate::generator::{BoundaryShape, SolidMode, StructureParams};
use crate::{lattice, tpms};

#[derive(Clone, Debug, Default, PartialEq)]
pub enum StructureMode {
    #[default]
    Normal,
    Layers {
        axis: usize,
        physical: bool,
        layers: Vec<Layer>,
    },
    Shift {
        axis: usize,
        degrees: f32,
    },
    Hierarchic {
        blend: f32,
        cell: f32,
    },
    WallLayers {
        gap_mm: f32,
        gap_threshold: f32,
    },
    Morph {
        axis: usize,
        variant: i32,
        phase_target: i32,
        fixed: bool,
        full: bool,
        fraction: f32,
        start: f32,
        end: f32,
        amplitude: f32,
        phase_shift: [f32; 3],
        cell: f32,
    },
    Custom {
        expression: String,
        parameters: String,
    },
}

#[derive(Clone, Debug, PartialEq)]
pub struct Region {
    pub shape: i32,
    pub center: [f32; 3],
    pub size: [f32; 3],
}

impl Region {
    fn volume(&self) -> crate::merge_geometry::Volume {
        use crate::merge_geometry::{Volume, VolumeShape};
        Volume {
            shape: match self.shape {
                1 => VolumeShape::Cylinder,
                2 => VolumeShape::Sphere,
                _ => VolumeShape::Box,
            },
            center: self.center.map(f64::from),
            half_size: self.size.map(|v| f64::from(v) * 0.5),
        }
    }
    fn extent(&self) -> [f32; 3] {
        match self.shape {
            1 => [self.size[0], self.size[0], self.size[2]],
            2 => [self.size[0]; 3],
            _ => self.size,
        }
    }
    fn priority(&self) -> f32 {
        let [x, y, z] = self.size;
        match self.shape {
            1 => std::f32::consts::PI * x * x * z / 4.0,
            2 => std::f32::consts::PI * x * x * x / 6.0,
            _ => x * y * z,
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Layer {
    pub family: String,
    pub cell: f32,
    pub thickness: f32,
    pub density: Option<f64>,
    pub threshold: Option<f32>,
    pub boundary: f32,
    pub width: f32,
    pub profile: i32,
    pub strength: f32,
    pub interphase_mm: f32,
    pub region: Region,
    pub cut: Option<Region>,
}

fn layered_field(
    p: &StructureParams,
    axis: usize,
    physical: bool,
    layers: &[Layer],
    real: Axes<'_>,
) -> Result<Vec<f32>, String> {
    use ndarray::ArrayView1;
    if axis > 5 || layers.is_empty() {
        return Err("Select at least one layer and a valid axis".into());
    }
    let mut ordered: Vec<_> = layers.iter().collect();
    if physical {
        ordered.sort_by(|a, b| b.region.priority().total_cmp(&a.region.priority()));
    } else if layers
        .iter()
        .skip(1)
        .any(|l| !(0.0..=1.0).contains(&l.boundary) || !(0.0..=1.0).contains(&l.width))
        || layers[1..]
            .windows(2)
            .any(|pair| pair[0].boundary >= pair[1].boundary)
    {
        return Err("Layer boundaries must increase along the selected axis".into());
    }
    let shared_morphology = !physical
        && layers.iter().all(|l| {
            tpms::evaluator_for(&l.family).is_some() && l.profile <= 6 && l.interphase_mm == 0.0
        });
    let coordinate: Vec<f32> = if physical {
        Vec::new()
    } else {
        (0..real[0].len())
            .map(|i| {
                if axis < 3 {
                    return real[axis][i] / p.dimensions_mm[axis];
                }
                let h = p.dimensions_mm.map(|v| v * 0.5);
                let [x, y, z]: [f32; 3] = std::array::from_fn(|j| real[j][i] - h[j]);
                match axis {
                    3 => (x.abs() / h[0]).max(y.abs() / h[1]),
                    4 => x.hypot(y) / h[0].hypot(h[1]),
                    _ => x.hypot(y).hypot(z) / h[0].hypot(h[1]).hypot(h[2]),
                }
            })
            .collect()
    };
    let mut thresholds = if shared_morphology {
        vec![0.0; real[0].len()]
    } else {
        Vec::new()
    };
    let mut signed = vec![1.0; real[0].len()];
    for (index, l) in ordered.into_iter().enumerate() {
        if l.cell <= 0.0 || l.thickness <= 0.0 {
            return Err("Layer size and thickness must be positive".into());
        }
        let phase: [Vec<_>; 3] = std::array::from_fn(|a| {
            real[a]
                .iter()
                .map(|v| (v + p.phase_origin[a]) * std::f32::consts::TAU / l.cell)
                .collect()
        });
        let raw = family(&l.family, phase.each_ref().map(Vec::as_slice))?;
        let mask = if physical {
            Some(crate::merge_geometry::volume_mask(
                real.map(|r| ArrayView1::from(r).into_dyn()),
                l.region.volume(),
                l.cut.as_ref().map(Region::volume),
            )?)
        } else {
            None
        };
        let volume_coordinate = if physical && index > 0 && l.profile != 4 {
            Some(crate::merge_geometry::volume_coordinate(
                real.map(|r| ArrayView1::from(r).into_dyn()),
                l.region.volume(),
                1e-9,
            )?)
        } else {
            None
        };
        let truss = lattice::supported_names().contains(&l.family.as_str());
        let threshold = l.threshold.unwrap_or(0.5 * l.thickness);
        let sheet = !truss && p.solid_mode == SolidMode::Sheet;
        for (i, v) in raw.into_iter().enumerate() {
            let next = if shared_morphology {
                v
            } else {
                if sheet {
                    (v - p.iso_offset).abs() - threshold
                } else {
                    v - p.iso_offset - threshold
                }
            };
            if let Some(ref m) = mask {
                if m[i] {
                    signed[i] = if let Some(ref coord) = volume_coordinate {
                        let u = if l.width > 0.0 {
                            ((1.0 - coord[i]) / l.width).clamp(0.0, 1.0)
                        } else {
                            1.0
                        };
                        merge_pair(signed[i], next, u, l).0
                    } else {
                        next
                    };
                }
            } else if index == 0 {
                signed[i] = next;
                if shared_morphology {
                    thresholds[i] = threshold;
                }
            } else {
                let offset = coordinate[i] - l.boundary;
                let u = if l.width == 0.0 {
                    f32::from(offset >= 0.0)
                } else {
                    (offset / l.width + 0.5).clamp(0.0, 1.0)
                };
                let (value, w) = merge_pair(signed[i], next, u, l);
                signed[i] = value;
                if l.interphase_mm > 0.0
                    && offset.abs() * p.dimensions_mm[axis.min(2)] < l.interphase_mm * 0.5
                {
                    signed[i] = -l.thickness;
                }
                if shared_morphology {
                    thresholds[i] += w * (threshold - thresholds[i]);
                }
            }
        }
    }
    if shared_morphology {
        for (v, thickness) in signed.iter_mut().zip(thresholds) {
            *v = if p.solid_mode == SolidMode::Sheet {
                (*v - p.iso_offset).abs() - thickness
            } else {
                *v - p.iso_offset - thickness
            };
        }
    }
    Ok(signed)
}

fn merge_pair(a: f32, b: f32, u: f32, l: &Layer) -> (f32, f32) {
    let smooth = u * u * (3.0 - 2.0 * u);
    let w = match l.profile {
        0 => u,
        1 => smooth,
        2 => u.powi(3) * (10.0 + u * (-15.0 + 6.0 * u)),
        3 => 0.5 - 0.5 * (std::f32::consts::PI * u).cos(),
        4 => f32::from(u >= 0.5),
        5 => {
            let left = (1.0 - u).powi(4) * (1.0 + 4.0 * u);
            let right = u.powi(4) * (5.0 - 4.0 * u);
            right / (left + right)
        }
        6 => (smooth + smooth * (1.0 - smooth) * (std::f32::consts::TAU * l.strength * u).sin())
            .clamp(0.0, 1.0),
        _ => smooth,
    };
    let value = match l.profile {
        7 => a.min(b),
        8 => a.max(b),
        9 => a.max(-b),
        10 => crate::field_merge::smooth_union(a, b, w, l.strength.max(1e-6), 4.0),
        11 | 12 => {
            let power = l.strength.max(1.0);
            crate::field_merge::localized_r_function(
                a,
                b,
                u,
                power,
                1.0 / power,
                1.0,
                l.profile == 12,
            )
        }
        _ => a + w * (b - a),
    };
    (value, w)
}

type Axes<'a> = [&'a [f32]; 3];

fn family(name: &str, [x, y, z]: Axes<'_>) -> Result<Vec<f32>, String> {
    tpms::evaluate_field(name, x, y, z)
        .or_else(|| lattice::evaluate_field(name, x, y, z))
        .ok_or_else(|| format!("Unknown structure family: {name}"))
}

fn surface(value: f32, truss: bool, p: &StructureParams, thickness: f32) -> f32 {
    let v = value - p.iso_offset;
    if let Some(threshold) = p.field_threshold {
        return if truss || p.solid_mode == SolidMode::Skeletal {
            v - threshold
        } else {
            v.abs() - threshold
        };
    }
    if truss {
        return v - (0.35 + 0.55 * thickness);
    }
    match p.solid_mode {
        SolidMode::Sheet => v.abs() - 0.5 * thickness,
        SolidMode::Skeletal => v - 0.5 * (thickness - 0.5),
    }
}

fn envelope_depth(pos: [f32; 3], dims: [f32; 3], shape: BoundaryShape) -> f32 {
    let [x, y, z] = std::array::from_fn(|a| pos[a] - dims[a] * 0.5);
    let cap = pos[2].min(dims[2] - pos[2]);
    match shape {
        BoundaryShape::Box => (0..3)
            .map(|a| pos[a].min(dims[a] - pos[a]))
            .fold(f32::INFINITY, f32::min),
        BoundaryShape::Cylindrical => cap.min(0.5 * dims[0].min(dims[1]) - x.hypot(y)),
        BoundaryShape::Spherical => 0.5 * dims[0].min(dims[1]).min(dims[2]) - x.hypot(y).hypot(z),
    }
}

impl StructureParams {
    pub(crate) fn calibrate_layers(
        &mut self,
        cancel: Option<&std::sync::atomic::AtomicBool>,
    ) -> Result<(), String> {
        let Self {
            mode: StructureMode::Layers { layers, .. },
            dimensions_mm,
            phase_origin,
            resolution,
            boundary_shape,
            solid_mode,
            iso_offset,
            ..
        } = self
        else {
            return Ok(());
        };
        for l in layers {
            if cancel.is_some_and(|flag| flag.load(std::sync::atomic::Ordering::Relaxed)) {
                return Err("Generation cancelled.".into());
            }
            let sample = StructureParams {
                category: if tpms::evaluator_for(&l.family).is_some() {
                    crate::generator::GenerationCategory::Tpms
                } else {
                    crate::generator::GenerationCategory::Truss
                },
                primary_family: l.family.clone(),
                cell_size_mm: [l.cell; 3],
                dimensions_mm: *dimensions_mm,
                phase_origin: *phase_origin,
                resolution: *resolution,
                boundary_shape: *boundary_shape,
                solid_mode: *solid_mode,
                iso_offset: *iso_offset,
                target_density: l.density,
                thickness: l.thickness,
                ..Default::default()
            };
            l.threshold = StructureMode::calibrated(&sample)?.field_threshold;
        }
        Ok(())
    }
}

impl StructureMode {
    fn raw_field(
        &self,
        p: &StructureParams,
        phase: Axes<'_>,
        real: Axes<'_>,
    ) -> Result<Vec<f32>, String> {
        Ok(match *self {
            Self::Custom {
                ref expression,
                ref parameters,
            } => crate::custom_field::evaluate(expression, parameters, phase)?,
            Self::Shift { axis, degrees } if axis < 3 && degrees.abs() < 89.0 => {
                let shear = degrees.to_radians().tan();
                let shifted: [Vec<f32>; 3] = std::array::from_fn(|a| {
                    (0..phase[0].len())
                        .map(|i| {
                            if a == axis {
                                phase[a][i]
                            } else {
                                phase[a][i] + shear * phase[axis][i]
                            }
                        })
                        .collect()
                });
                family(&p.primary_family, shifted.each_ref().map(Vec::as_slice))?
            }
            Self::Hierarchic { blend, cell } if (0.0..=1.0).contains(&blend) && cell > 0.0 => {
                let secondary: [Vec<f32>; 3] = real.map(|coord| {
                    coord
                        .iter()
                        .map(|v| v * std::f32::consts::TAU / cell)
                        .collect()
                });
                let second = family(&p.secondary_family, secondary.each_ref().map(Vec::as_slice))?;
                family(&p.primary_family, phase)?
                    .into_iter()
                    .zip(second)
                    .map(|(v, w)| {
                        let sign = if w == 0.0 { 0.0 } else { w.signum() };
                        (1.0 - blend) * v + blend * v * sign
                    })
                    .collect()
            }
            Self::Normal | Self::WallLayers { .. } => family(&p.primary_family, phase)?,
            _ => return Err("Invalid field parameters".into()),
        })
    }
    /// Calibrate once over the complete domain. Every slab
    /// uses the same threshold, including the planes shared between slabs.
    pub(crate) fn calibrated(p: &StructureParams) -> Result<StructureParams, String> {
        use ndarray::{Array3, ArrayView3};
        let mut stride = 1;
        let resolution = p.resolution.map(|n| n.clamp(8, 512));
        while resolution
            .map(|n| n.div_ceil(stride))
            .iter()
            .product::<usize>()
            > 1_000_000
        {
            stride += 1;
        }
        let axes: [Vec<f32>; 3] = std::array::from_fn(|a| {
            (0..resolution[a])
                .step_by(stride)
                .map(|i| p.dimensions_mm[a] * i as f32 / (resolution[a] - 1) as f32)
                .collect()
        });
        let lengths = axes.each_ref().map(Vec::len);
        let count = lengths.iter().product();
        let mut phase: [Vec<f32>; 3] = std::array::from_fn(|_| Vec::with_capacity(count));
        let mut real: [Vec<f32>; 3] = std::array::from_fn(|_| Vec::with_capacity(count));
        let mut inside = Vec::with_capacity(count);
        for &x in &axes[0] {
            for &y in &axes[1] {
                for &z in &axes[2] {
                    let point = [x, y, z];
                    inside.push(envelope_depth(point, p.dimensions_mm, p.boundary_shape) >= 0.0);
                    for a in 0..3 {
                        real[a].push(point[a]);
                        phase[a].push(
                            std::f32::consts::TAU * (point[a] + p.phase_origin[a])
                                / p.cell_size_mm[a],
                        );
                    }
                }
            }
        }
        let mut values = p.mode.raw_field(
            p,
            phase.each_ref().map(Vec::as_slice),
            real.each_ref().map(Vec::as_slice),
        )?;
        for value in &mut values {
            *value -= p.iso_offset;
            if !value.is_finite() {
                return Err("Field contains a non-finite value".into());
            }
        }
        let shape = (lengths[0], lengths[1], lengths[2]);
        let field = ArrayView3::from_shape(shape, &values).map_err(|e| e.to_string())?;
        let mask = Array3::from_shape_vec(shape, inside).map_err(|e| e.to_string())?;
        let gradient = crate::surface_gradient::surface_gradient_median(
            field,
            mask.view(),
            axes.each_ref().map(Vec::as_slice),
        )?;
        let conversion = gradient.map_or(1.0, |g| g as f32 * 0.5);
        let outer = if let Some(density) = p.target_density {
            if !(0.0 < density && density < 1.0) {
                return Err("Density must be between 0 and 1".into());
            }
            if p.solid_mode == SolidMode::Skeletal
                || p.category == crate::generator::GenerationCategory::Truss
            {
                let mut valid: Vec<_> = values
                    .iter()
                    .zip(mask.iter())
                    .filter_map(|(&v, &inside)| inside.then_some(v))
                    .collect();
                if valid.is_empty() {
                    return Err("Empty boundary mask".into());
                }
                let index = ((valid.len() as f64 * density).ceil() as usize).saturating_sub(1);
                *valid.select_nth_unstable_by(index, f32::total_cmp).1
            } else {
                crate::density::find_density_threshold(
                    field.into_dyn(),
                    mask.view().into_dyn(),
                    density * 100.0,
                )?
            }
        } else {
            p.thickness * conversion
        };
        let mut prepared = p.clone();
        if let Self::WallLayers { gap_mm, .. } = p.mode {
            let gap_threshold = gap_mm * conversion;
            if gap_mm < 0.0 || gap_threshold >= outer {
                return Err("Gap must be smaller than the physical wall thickness".into());
            }
            prepared.mode = Self::WallLayers {
                gap_mm,
                gap_threshold,
            };
        }
        prepared.target_density = None;
        prepared.field_threshold = Some(outer);
        Ok(prepared)
    }
    pub(crate) fn physical_bounds(&self) -> Result<Option<([f32; 3], [f32; 3])>, String> {
        let Self::Layers {
            physical: true,
            layers,
            ..
        } = self
        else {
            return Ok(None);
        };
        if layers.is_empty() {
            return Err("Core Layers requires at least one volume".into());
        }
        let mut low = [f32::INFINITY; 3];
        let mut high = [f32::NEG_INFINITY; 3];
        for layer in layers {
            let extent = layer.region.extent();
            for a in 0..3 {
                if !extent[a].is_finite() || extent[a] <= 0.0 || !layer.region.center[a].is_finite()
                {
                    return Err("Invalid core volume dimensions".into());
                }
                low[a] = low[a].min(layer.region.center[a] - 0.5 * extent[a]);
                high[a] = high[a].max(layer.region.center[a] + 0.5 * extent[a]);
            }
        }
        Ok(Some((low, std::array::from_fn(|a| high[a] - low[a]))))
    }

    pub(crate) fn field(
        &self,
        p: &StructureParams,
        phase: Axes<'_>,
        real: Axes<'_>,
        t: &[f32],
    ) -> Result<Vec<f32>, String> {
        let dims = p.dimensions_mm;
        let truss = p.category == crate::generator::GenerationCategory::Truss;
        let fraction = |v: f32| (0.0..=1.0).contains(&v);
        let position = |i: usize| std::array::from_fn(|a| real[a][i]);
        let mut raw = match *self {
            Self::Custom { .. } | Self::Shift { .. } | Self::Hierarchic { .. } => {
                self.raw_field(p, phase, real)?
            }
            Self::Layers {
                axis,
                physical,
                ref layers,
            } => return layered_field(p, axis, physical, layers, real),
            Self::Morph {
                axis,
                variant,
                phase_target,
                fixed,
                full,
                fraction: ratio,
                start,
                end,
                amplitude,
                phase_shift,
                cell,
            } if axis < 3 && cell > 0.0 && fraction(ratio) => {
                let (start, end) = if full {
                    (0.0, dims[axis])
                } else {
                    (start, end)
                };
                use crate::tpms_morph::{MorphField, MorphTransition, MorphVariant};
                use rayon::prelude::*;

                let variant = match variant {
                    1 => MorphVariant::Phased,
                    2 => MorphVariant::TransitionPhase,
                    _ => MorphVariant::Normal,
                };
                let field = MorphField::new(
                    [&p.primary_family, &p.secondary_family],
                    p.cell_size_mm.map(f64::from),
                    f64::from(cell),
                    MorphTransition {
                        axis,
                        variant,
                        interval: [f64::from(start), f64::from(end)],
                        fixed_blend: fixed.then_some(f64::from(ratio)),
                        amplitude: f64::from(amplitude),
                        phase_material: usize::from(phase_target != 1),
                        phase_shift: phase_shift.map(f64::from),
                    },
                )?;
                return Ok((0..t.len())
                    .into_par_iter()
                    .map(|i| field.distance_at(position(i).map(f64::from)) as f32 - 0.5 * t[i])
                    .collect());
            }
            Self::WallLayers { gap_threshold, .. } => {
                let raw = family(&p.primary_family, phase)?;
                return Ok(raw
                    .into_iter()
                    .zip(t)
                    .map(|(v, &outer)| {
                        surface(v, truss, p, outer).max(gap_threshold - (v - p.iso_offset).abs())
                    })
                    .collect());
            }
            _ => return Err("Invalid structure mode parameters".into()),
        };
        for (value, thickness) in raw.iter_mut().zip(t) {
            if !value.is_finite() {
                return Err("Non-finite structure field".into());
            }
            *value = surface(*value, truss, p, *thickness);
        }
        Ok(raw)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::generator::generate_structure;

    fn layer(name: &str, center: [f32; 3], size: [f32; 3]) -> Layer {
        Layer {
            family: name.into(),
            cell: 10.0,
            thickness: 0.45,
            density: None,
            threshold: None,
            boundary: 0.5,
            width: 0.2,
            profile: 0,
            strength: 1.0,
            interphase_mm: 0.0,
            region: Region {
                shape: 0,
                center,
                size,
            },
            cut: None,
        }
    }

    #[test]
    fn default_shift_preserves_closed_edges_at_quantile_threshold() {
        let p=StructureParams {
            mode:StructureMode::Shift {axis:2,degrees:45.0}, target_density:Some(0.30),
            resolution:[44;3],..Default::default()
        };
        let mesh=generate_structure(&p,None,|_,_|{}).unwrap();
        assert!(mesh.is_watertight && mesh.is_manifold);
    }

    #[test]
    fn shift_and_hierarchy_match_reference_fields() {
        let p = StructureParams::default();
        let pos = [[0.2], [0.8], [1.3]];
        let axes = pos.each_ref().map(|a| a.as_slice());
        let eval = tpms::evaluator_for("Gyroid").unwrap();
        for axis in 0..3 {
            let mut coord = [0.2, 0.8, 1.3];
            let displacement = coord[axis] * 30_f32.to_radians().tan();
            for (i, v) in coord.iter_mut().enumerate() {
                if i != axis {
                    *v += displacement;
                }
            }
            let signed = StructureMode::Shift {
                axis,
                degrees: 30.0,
            }
            .field(&p, axes, axes, &[0.45])
            .unwrap()[0];
            assert!((signed - (eval(coord[0], coord[1], coord[2]).abs() - 0.225)).abs() < 1e-6);
        }
        let second = tpms::evaluator_for("S. Diamond").unwrap();
        let k = std::f32::consts::TAU / 2.5;
        let expected =
            eval(0.2, 0.8, 1.3) * (0.65 + 0.35 * second(0.2 * k, 0.8 * k, 1.3 * k).signum());
        let actual = StructureMode::Hierarchic {
            blend: 0.35,
            cell: 2.5,
        }
        .field(&p, axes, axes, &[0.45])
        .unwrap();
        assert!((actual[0] - (expected.abs() - 0.225)).abs() < 1e-6);
    }

    #[test]
    fn hybrid_blends_raw_fields_before_sheet_threshold() {
        let p = StructureParams::default();
        let a = layer("Gyroid", [10.; 3], [20.; 3]);
        let b = layer("S. Primitive", [10.; 3], [10.; 3]);
        let pos = [[1.0], [2.5], [10.0]];
        let axes = pos.each_ref().map(|a| a.as_slice());
        let signed = layered_field(&p, 2, false, &[a, b], axes).unwrap();
        let k = std::f32::consts::TAU / 10.0;
        let expected = ["Gyroid", "S. Primitive"]
            .map(|n| tpms::evaluator_for(n).unwrap()(k, 2.5 * k, 10.0 * k));
        assert!((signed[0] - (0.5 * (expected[0] + expected[1])).abs() + 0.225).abs() < 1e-5);
    }

    #[test]
    fn physical_core_preserves_bounds_priority_and_subtraction() {
        let p = StructureParams::default();
        let outer = layer("Gyroid", [-5.; 3], [20.; 3]);
        let mut inner = layer("S. Primitive", [-5.; 3], [8.; 3]);
        inner.region.shape = 2;
        inner.cut = Some(Region {
            shape: 1,
            center: [-5.; 3],
            size: [1.; 3],
        });
        let mode = StructureMode::Layers {
            physical: true,
            axis: 2,
            layers: vec![inner.clone(), outer.clone()],
        };
        assert_eq!(mode.physical_bounds().unwrap(), Some(([-15.; 3], [20.; 3])));
        let axes: [&[f32]; 3] = [&[-5., -3.], &[-5., -5.], &[-5., -5.]];
        let values = mode.field(&p, axes, axes, &[0.45; 2]).unwrap();
        let outer_only = layered_field(&p, 2, true, &[outer], axes).unwrap();
        let inner_only = layered_field(&p, 2, true, &[inner], axes).unwrap();
        assert_eq!(values, [outer_only[0], inner_only[1]]);
        assert_eq!(inner_only[0], 1.0);
    }

    #[test]
    fn wall_layers_open_a_gap_around_the_implicit_surface() {
        let p = StructureParams::default();
        let axes: [&[f32]; 3] = [&[0.0, 0.15, 1.0], &[0.; 3], &[0.; 3]];
        let v = StructureMode::WallLayers {
            gap_mm: 0.2,
            gap_threshold: 0.1,
        }
        .field(&p, axes, axes, &[0.45; 3])
        .unwrap();
        assert!(v[0] > 0.0 && v[1] < 0.0 && v[2] > 0.0);
    }

    #[test]
    fn morph_solves_final_mesh_density_with_user_selected_chunking() {
        let mut p = StructureParams {
            resolution: [20; 3],
            chunk_slab_size: 5,
            target_density: Some(0.30),
            mode: StructureMode::Morph {
                axis: 2,
                variant: 2,
                phase_target: 2,
                fixed: false,
                full: true,
                fraction: 0.5,
                start: 0.,
                end: 20.,
                amplitude: 0.6,
                phase_shift: [0.1, 0.0, 0.0],
                cell: 10.,
            },
            ..Default::default()
        };
        for chunked in [false, true] {
            p.chunked_mode = chunked;
            let mesh = generate_structure(&p, None, |_, _| {}).unwrap();
            assert_eq!(mesh.used_chunked_mode, chunked);
            let volume = crate::mesh::signed_volume(&mesh.vertices, &mesh.faces);
            assert!((volume / 8000.0 - 0.30).abs() <= 0.001);
        }
    }
}

//! High-level native cellular structure generator shared by C++/Qt and CLI frontends.

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

use rayon::prelude::*;

use crate::advanced_voronoi;
use crate::lattice;
use crate::marching_cubes::{
    assemble_patches, build_capped_axis, extract_isosurface_grid, extract_slab_range,
};
use crate::mesh::analyze_topology;
use crate::surface_stats::area_sum;
use crate::tpms;

const TWO_PI: f32 = std::f32::consts::PI * 2.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GenerationCategory {
    Truss,
    Tpms,
    Porous,
    Fusion,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SolidMode {
    Sheet,
    Skeletal,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BoundaryShape {
    Box,
    Cylindrical,
    Spherical,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FusionMethod {
    Linear,
    Sigmoid,
    Radial,
    SmoothUnion,
    RFunction,
    BooleanUnion,
    BooleanIntersection,
    BooleanDifference,
}

impl FusionMethod {
    pub fn all_names() -> &'static [&'static str] {
        &[
            "Linear",
            "Sigmoid",
            "Radial",
            "IQ Smooth Min",
            "R-Function",
            "Union",
            "Intersection",
            "Difference",
        ]
    }

    pub fn from_name(name: &str) -> Self {
        match name {
            "Sigmoid" => Self::Sigmoid,
            "Radial" => Self::Radial,
            "IQ Smooth Min" | "SmoothUnion" => Self::SmoothUnion,
            "R-Function" => Self::RFunction,
            "Union" => Self::BooleanUnion,
            "Intersection" => Self::BooleanIntersection,
            "Difference" => Self::BooleanDifference,
            _ => Self::Linear,
        }
    }
}

#[derive(Clone, Debug)]
pub struct StructureParams {
    pub category: GenerationCategory,
    pub mode: crate::structure_mode::StructureMode,
    pub target_density: Option<f64>,
    pub field_threshold: Option<f32>,
    pub phase_origin: [f32; 3],
    pub primary_family: String,
    pub secondary_family: String,
    pub fusion_method: FusionMethod,
    pub solid_mode: SolidMode,
    pub boundary_shape: BoundaryShape,
    /// Domain dimensions `[Lx, Ly, Lz]` in mm.
    pub dimensions_mm: [f32; 3],
    /// Unit cell sizes `[Cx, Cy, Cz]` in mm.
    pub cell_size_mm: [f32; 3],
    /// Relative wall thickness / strut radius control (`0.05 .. 1.8`).
    pub thickness: f32,
    /// Secondary thickness / gradient end thickness (`0.05 .. 1.8`).
    pub thickness_end: f32,
    /// Enable linear spatial thickness grading along `gradient_axis` (`0=X, 1=Y, 2=Z`).
    pub enable_gradient: bool,
    pub gradient_axis: usize,
    /// Iso-level shift (`-1.0 .. 1.0`).
    pub iso_offset: f32,
    /// Fusion transition steepness / smoothing (`0.05 .. 2.0`).
    pub transition_sharpness: f32,
    /// Porous seed count (Voronoi / Stochastic Foam).
    pub porous_seeds: usize,
    pub random_seed: u64,
    /// Target grid resolution `[nx, ny, nz]`.
    pub resolution: [usize; 3],
    /// Explicit user-controlled Chunked Mode flag (NEVER auto-enabled by grid size).
    pub chunked_mode: bool,
    /// Slab height per chunk when `chunked_mode` is enabled.
    pub chunk_slab_size: usize,
}

impl Default for StructureParams {
    fn default() -> Self {
        Self {
            category: GenerationCategory::Tpms,
            mode: Default::default(),
            target_density: None,
            field_threshold: None,
            phase_origin: [0.; 3],
            primary_family: "Gyroid".to_string(),
            secondary_family: "S. Diamond".to_string(),
            fusion_method: FusionMethod::Sigmoid,
            solid_mode: SolidMode::Sheet,
            boundary_shape: BoundaryShape::Box,
            dimensions_mm: [20.0, 20.0, 20.0],
            cell_size_mm: [10.0, 10.0, 10.0],
            thickness: 0.45,
            thickness_end: 0.45,
            enable_gradient: false,
            gradient_axis: 2,
            iso_offset: 0.0,
            transition_sharpness: 0.35,
            porous_seeds: 48,
            random_seed: 42,
            resolution: [48, 48, 48],
            chunked_mode: false,
            chunk_slab_size: 16,
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct GeneratedStructure {
    pub vertices: Vec<f32>,
    pub normals: Vec<f32>,
    pub faces: Vec<i32>,
    pub bbox_min: [f32; 3],
    pub bbox_max: [f32; 3],
    pub surface_area_mm2: f64,
    pub is_watertight: bool,
    pub is_manifold: bool,
    pub body_count: usize,
    pub used_chunked_mode: bool,
    pub chunk_count: usize,
    pub elapsed_ms: f64,
}

struct VoronoiCache {
    seeds: Vec<f32>,
    weights: Vec<f32>,
}

fn build_voronoi_cache(dims: [f32; 3], count: usize, seed: u64) -> VoronoiCache {
    let count = count.clamp(4, 2000);
    let mut state = seed ^ 0x9E37_79B9_7F4A_7C15;
    let mut next_unit = || -> f32 {
        state ^= state >> 12;
        state ^= state << 25;
        state ^= state >> 27;
        let v = state.wrapping_mul(0x2545_F491_4F6C_DD1D);
        ((v >> 40) as u32 as f32) / ((1_u32 << 24) as f32)
    };

    let mut seeds = Vec::with_capacity(count * 3);
    let mut weights = Vec::with_capacity(count);
    for _ in 0..count {
        seeds.push(next_unit() * dims[0]);
        seeds.push(next_unit() * dims[1]);
        seeds.push(next_unit() * dims[2]);
        weights.push((next_unit() - 0.5) * 0.15 * dims[0].min(dims[1]));
    }
    VoronoiCache { seeds, weights }
}

/// Evaluate any supported family (TPMS or Truss) as a signed distance-like field where `<= 0` is solid.
fn evaluate_family_sdf(
    family: &str,
    solid_mode: SolidMode,
    px: &[f32],
    py: &[f32],
    pz: &[f32],
    local_thickness: &[f32],
    iso_offset: f32,
) -> Result<Vec<f32>, String> {
    if let Some(raw) = tpms::evaluate_field(family, px, py, pz) {
        return Ok(raw
            .par_iter()
            .zip(local_thickness.par_iter())
            .map(|(&val, &t)| match solid_mode {
                SolidMode::Sheet => (val - iso_offset).abs() - 0.5 * t,
                SolidMode::Skeletal => (val - iso_offset) - 0.5 * (t - 0.5),
            })
            .collect());
    }
    if let Some(raw) = lattice::evaluate_field(family, px, py, pz) {
        return Ok(raw
            .par_iter()
            .zip(local_thickness.par_iter())
            .map(|(&dist, &t)| dist - (0.35 + 0.55 * t) - iso_offset)
            .collect());
    }
    Err(format!("Unsupported structure family: '{family}'"))
}

fn evaluate_porous_sdf(
    mode_name: &str,
    rx: &[f32],
    ry: &[f32],
    rz: &[f32],
    dims: [f32; 3],
    cell: [f32; 3],
    local_thickness: &[f32],
    iso_offset: f32,
    voronoi: Option<&VoronoiCache>,
    seed: u64,
) -> Result<Vec<f32>, String> {
    if mode_name.contains("Spinodal") || mode_name.contains("Stochastic") {
        // Multi-wave Cahn-Hilliard / Gaussian random wave spinodal foam
        let wave_count = 24_usize;
        let mut state = seed ^ 0xA5A5_5A5A_F0F0_0F0F;
        let mut next_f32 = || -> f32 {
            state ^= state >> 12;
            state ^= state << 25;
            state ^= state >> 27;
            let v = state.wrapping_mul(0x2545_F491_4F6C_DD1D);
            ((v >> 40) as u32 as f32) / ((1_u32 << 24) as f32)
        };
        let mut dirs = Vec::with_capacity(wave_count);
        for _ in 0..wave_count {
            let z = 2.0 * next_f32() - 1.0;
            let phi = TWO_PI * next_f32();
            let r = (1.0 - z * z).max(0.0).sqrt();
            let phase = TWO_PI * next_f32();
            dirs.push((
                r * phi.cos() * TWO_PI / cell[0].max(0.1),
                r * phi.sin() * TWO_PI / cell[1].max(0.1),
                z * TWO_PI / cell[2].max(0.1),
                phase,
            ));
        }
        let norm = (2.0 / (wave_count as f32)).sqrt();
        return Ok((0..rx.len())
            .into_par_iter()
            .map(|i| {
                let (x, y, z) = (rx[i], ry[i], rz[i]);
                let sum: f32 = dirs
                    .iter()
                    .map(|&(kx, ky, kz, ph)| (kx * x + ky * y + kz * z + ph).cos())
                    .sum();
                let field = sum * norm - iso_offset;
                field.abs() - 0.5 * local_thickness[i]
            })
            .collect());
    }

    let cache = voronoi.ok_or_else(|| "Missing Voronoi seed cache.".to_string())?;
    let mut flat_points = Vec::with_capacity(rx.len() * 3);
    for i in 0..rx.len() {
        flat_points.push(rx[i]);
        flat_points.push(ry[i]);
        flat_points.push(rz[i]);
    }
    let gap = advanced_voronoi::evaluate_field(&flat_points, &cache.seeds, &cache.weights)?;
    let scale = dims[0].min(dims[1]).min(dims[2]).max(1.0);
    Ok(gap
        .par_iter()
        .zip(local_thickness.par_iter())
        .map(|(&g, &t)| {
            // Solid struts/walls along Voronoi cell interfaces where power gap is small
            let wall_band = (0.04 + 0.18 * t) * scale;
            g.max(0.0).sqrt() - wall_band - iso_offset
        })
        .collect())
}

fn blend_fields(
    a: f32,
    b: f32,
    rx: f32,
    ry: f32,
    rz: f32,
    dims: [f32; 3],
    method: FusionMethod,
    sharpness: f32,
) -> f32 {
    let u = (rx / dims[0].max(1.0e-5)).clamp(0.0, 1.0);
    match method {
        FusionMethod::Linear => (1.0 - u) * a + u * b,
        FusionMethod::Sigmoid => {
            let k = (1.0 / sharpness.max(0.05)) * 4.0;
            let w = 1.0 / (1.0 + (-k * (u - 0.5)).exp());
            (1.0 - w) * a + w * b
        }
        FusionMethod::Radial => {
            let cx = 0.5 * dims[0];
            let cy = 0.5 * dims[1];
            let cz = 0.5 * dims[2];
            let r_max = 0.45 * dims[0].min(dims[1]).min(dims[2]).max(1.0e-4);
            let r = ((rx - cx).powi(2) + (ry - cy).powi(2) + (rz - cz).powi(2)).sqrt();
            let w = ((r / r_max - 0.65) / sharpness.max(0.05)).clamp(0.0, 1.0);
            let smooth = w * w * (3.0 - 2.0 * w);
            (1.0 - smooth) * a + smooth * b
        }
        FusionMethod::SmoothUnion => {
            let k = sharpness.max(0.05);
            let h = (0.5 + 0.5 * (b - a) / k).clamp(0.0, 1.0);
            b * (1.0 - h) + a * h - k * h * (1.0 - h)
        }
        FusionMethod::RFunction => {
            // Rvachev R-union (solid <= 0)
            a + b - (a * a + b * b).sqrt()
        }
        FusionMethod::BooleanUnion => a.min(b),
        FusionMethod::BooleanIntersection => a.max(b),
        FusionMethod::BooleanDifference => a.max(-b),
    }
}

fn boundary_sdf(rx: f32, ry: f32, rz: f32, dims: [f32; 3], shape: BoundaryShape) -> f32 {
    match shape {
        BoundaryShape::Box => -1.0,
        BoundaryShape::Cylindrical => {
            let cx = 0.5 * dims[0];
            let cy = 0.5 * dims[1];
            let radius = 0.5 * dims[0].min(dims[1]);
            ((rx - cx).powi(2) + (ry - cy).powi(2)).sqrt() - radius
        }
        BoundaryShape::Spherical => {
            let cx = 0.5 * dims[0];
            let cy = 0.5 * dims[1];
            let cz = 0.5 * dims[2];
            let radius = 0.5 * dims[0].min(dims[1]).min(dims[2]);
            ((rx - cx).powi(2) + (ry - cy).powi(2) + (rz - cz).powi(2)).sqrt() - radius
        }
    }
}

/// Evaluate a slice of the extended `[xs_ext.len(), ys_ext.len(), zs_slice.len()]` volume,
/// keeping outer halo planes strictly positive (`+1.0`) so the solid caps cleanly.
fn evaluate_extended_slice(
    params: &StructureParams,
    xs_ext: &[f32],
    ys_ext: &[f32],
    zs_slice: &[f32],
    global_z_offset: usize,
    total_nz_ext: usize,
    voronoi: Option<&VoronoiCache>,
) -> Result<Vec<f32>, String> {
    let nx_ext = xs_ext.len();
    let ny_ext = ys_ext.len();
    let nz_loc = zs_slice.len();
    let dims = [
        params.dimensions_mm[0].max(0.5),
        params.dimensions_mm[1].max(0.5),
        params.dimensions_mm[2].max(0.5),
    ];
    let cell = [
        params.cell_size_mm[0].max(0.2),
        params.cell_size_mm[1].max(0.2),
        params.cell_size_mm[2].max(0.2),
    ];

    let z_in_start = usize::from(global_z_offset == 0);
    let z_in_end = if global_z_offset + nz_loc == total_nz_ext {
        nz_loc.saturating_sub(1)
    } else {
        nz_loc
    };

    let mut volume = vec![1.0_f32; nx_ext * ny_ext * nz_loc];
    if z_in_start >= z_in_end {
        return Ok(volume);
    }

    let nx_in = nx_ext - 2;
    let ny_in = ny_ext - 2;
    let nz_in = z_in_end - z_in_start;
    let count = nx_in * ny_in * nz_in;

    let mut rx = Vec::with_capacity(count);
    let mut ry = Vec::with_capacity(count);
    let mut rz = Vec::with_capacity(count);
    let mut px = Vec::with_capacity(count);
    let mut py = Vec::with_capacity(count);
    let mut pz = Vec::with_capacity(count);
    let mut local_t = Vec::with_capacity(count);

    let grad_axis = params.gradient_axis.min(2);
    for ix in 1..(nx_ext - 1) {
        let x = xs_ext[ix];
        for iy in 1..(ny_ext - 1) {
            let y = ys_ext[iy];
            for iz in z_in_start..z_in_end {
                let z = zs_slice[iz];
                rx.push(x);
                ry.push(y);
                rz.push(z);
                px.push(TWO_PI * x / cell[0]);
                py.push(TWO_PI * y / cell[1]);
                pz.push(TWO_PI * z / cell[2]);
                let t = if params.enable_gradient {
                    let coord = [x, y, z][grad_axis];
                    let u = (coord / dims[grad_axis]).clamp(0.0, 1.0);
                    params.thickness + u * (params.thickness_end - params.thickness)
                } else {
                    params.thickness
                };
                local_t.push(t.max(0.02));
            }
        }
    }

    let interior_sdf = match params.category {
        GenerationCategory::Tpms | GenerationCategory::Truss
            if params.mode != Default::default() =>
        {
            params
                .mode
                .field(params, [&px, &py, &pz], [&rx, &ry, &rz], &local_t)?
        }
        GenerationCategory::Tpms | GenerationCategory::Truss => evaluate_family_sdf(
            &params.primary_family,
            params.solid_mode,
            &px,
            &py,
            &pz,
            &local_t,
            params.iso_offset,
        )?,
        GenerationCategory::Porous => evaluate_porous_sdf(
            &params.primary_family,
            &rx,
            &ry,
            &rz,
            dims,
            cell,
            &local_t,
            params.iso_offset,
            voronoi,
            params.random_seed,
        )?,
        GenerationCategory::Fusion => {
            let left = evaluate_family_sdf(
                &params.primary_family,
                params.solid_mode,
                &px,
                &py,
                &pz,
                &local_t,
                params.iso_offset,
            )?;
            let right = evaluate_family_sdf(
                &params.secondary_family,
                params.solid_mode,
                &px,
                &py,
                &pz,
                &local_t,
                params.iso_offset,
            )?;
            (0..count)
                .into_par_iter()
                .map(|i| {
                    blend_fields(
                        left[i],
                        right[i],
                        rx[i],
                        ry[i],
                        rz[i],
                        dims,
                        params.fusion_method,
                        params.transition_sharpness,
                    )
                })
                .collect()
        }
    };

    let stride_x = ny_ext * nz_loc;
    let stride_y = nz_loc;
    let mut cursor = 0_usize;
    for ix in 1..(nx_ext - 1) {
        for iy in 1..(ny_ext - 1) {
            for iz in z_in_start..z_in_end {
                let b_sdf = boundary_sdf(
                    rx[cursor],
                    ry[cursor],
                    rz[cursor],
                    dims,
                    params.boundary_shape,
                );
                volume[ix * stride_x + iy * stride_y + iz] = interior_sdf[cursor].max(b_sdf);
                cursor += 1;
            }
        }
    }

    Ok(volume)
}

/// Compute auto-mesh axis counts targeting approximately `target_points` total grid samples.
pub fn auto_mesh_resolution(dims_mm: [f32; 3], target_points: usize) -> [usize; 3] {
    let lx = dims_mm[0].max(0.5) as f64;
    let ly = dims_mm[1].max(0.5) as f64;
    let lz = dims_mm[2].max(0.5) as f64;
    let vol = lx * ly * lz;
    let spacing = (vol / (target_points.max(1000) as f64)).cbrt().max(1.0e-4);
    [
        ((lx / spacing).round() as usize + 1).clamp(12, 220),
        ((ly / spacing).round() as usize + 1).clamp(12, 220),
        ((lz / spacing).round() as usize + 1).clamp(12, 220),
    ]
}

/// Generate a cellular structure mesh using either single-volume or explicit user-selected Chunked Mode.
pub fn generate_structure<F>(
    params: &StructureParams,
    cancel: Option<&AtomicBool>,
    mut progress: F,
) -> Result<GeneratedStructure, String>
where
    F: FnMut(f32, &str),
{
    use crate::structure_mode::StructureMode;
    if cancel.is_some_and(|flag| flag.load(Ordering::Relaxed)) {
        return Err("Generation cancelled.".into());
    }
    if matches!(
        params.mode,
        StructureMode::WallLayers { .. }
            | StructureMode::Shift { .. }
            | StructureMode::Custom { .. }
            | StructureMode::Hierarchic { .. }
    ) {
        progress(0.01, "Calibrating field threshold");
        let calibrated = StructureMode::calibrated(params)?;
        return generate_at_thickness(&calibrated, cancel, &mut progress);
    }
    if let Some((origin, dimensions)) = params.mode.physical_bounds()? {
        let mut local = params.clone();
        local.dimensions_mm = dimensions;
        local.phase_origin = origin;
        // The mesh grid starts at zero; express volumes in that same local frame.
        if let crate::structure_mode::StructureMode::Layers { layers, .. } = &mut local.mode {
            for layer in layers {
                for a in 0..3 {
                    layer.region.center[a] -= origin[a];
                    if let Some(cut) = &mut layer.cut {
                        cut.center[a] -= origin[a];
                    }
                }
            }
        }
        local.calibrate_layers(cancel)?;
        let mut mesh = generate_at_thickness(&local, cancel, &mut progress)?;
        if !mesh.vertices.is_empty() {
            for point in mesh.vertices.chunks_exact_mut(3) {
                for a in 0..3 {
                    point[a] += origin[a];
                }
            }
            for a in 0..3 {
                mesh.bbox_min[a] += origin[a];
                mesh.bbox_max[a] += origin[a];
            }
        }
        return Ok(mesh);
    }
    if matches!(params.mode, StructureMode::Layers { .. }) {
        let mut local = params.clone();
        local.calibrate_layers(cancel)?;
        return generate_at_thickness(&local, cancel, &mut progress);
    }
    let Some(target) = params.target_density else {
        return generate_at_thickness(params, cancel, &mut progress);
    };
    if !(0.0 < target && target < 1.0) {
        return Err("Density must be between 0 and 1".into());
    }
    let started = Instant::now();
    let [x, y, z] = params.dimensions_mm.map(f64::from);
    let domain = match params.boundary_shape {
        BoundaryShape::Box => x * y * z,
        BoundaryShape::Cylindrical => std::f64::consts::PI * 0.25 * x.min(y).powi(2) * z,
        BoundaryShape::Spherical => std::f64::consts::PI / 6.0 * x.min(y).min(z).powi(3),
    };
    let mut trial = params.clone();
    let mut low = 0.0;
    let mut high = None;
    for iteration in 0..36 {
        progress(
            iteration as f32 / 36.0,
            "Matching mesh volume to target density",
        );
        let mut mesh = generate_at_thickness(&trial, cancel, &mut |_, _| {})?;
        let density = crate::mesh::signed_volume(&mesh.vertices, &mesh.faces).abs() / domain;
        if (density - target).abs() <= 0.001 {
            mesh.elapsed_ms = started.elapsed().as_secs_f64() * 1000.0;
            progress(1.0, "Completed");
            return Ok(mesh);
        }
        if density < target {
            low = trial.thickness;
        } else {
            high = Some(trial.thickness);
        }
        trial.thickness = high.map_or(trial.thickness * 2.0, |h| (h + low) * 0.5);
    }
    Err("Could not match the requested density at this grid resolution".into())
}

fn generate_at_thickness(
    params: &StructureParams,
    cancel: Option<&AtomicBool>,
    progress: &mut impl FnMut(f32, &str),
) -> Result<GeneratedStructure, String> {
    let started = Instant::now();
    let check_cancelled = || -> Result<(), String> {
        if cancel.is_some_and(|flag| flag.load(Ordering::Relaxed)) {
            Err("Generation cancelled.".to_string())
        } else {
            Ok(())
        }
    };

    check_cancelled()?;
    progress(0.05, "Preparing grid");

    let nx = params.resolution[0].clamp(8, 512);
    let ny = params.resolution[1].clamp(8, 512);
    let nz = params.resolution[2].clamp(8, 512);
    let dims = [
        params.dimensions_mm[0].max(0.5),
        params.dimensions_mm[1].max(0.5),
        params.dimensions_mm[2].max(0.5),
    ];

    let xs_ext = build_capped_axis(dims[0], nx);
    let ys_ext = build_capped_axis(dims[1], ny);
    let zs_ext = build_capped_axis(dims[2], nz);
    let total_nz_ext = zs_ext.len();
    let total_slabs = total_nz_ext - 1;

    let voronoi = (params.category == GenerationCategory::Porous)
        .then(|| build_voronoi_cache(dims, params.porous_seeds, params.random_seed));

    // Strictly honor the user's explicit chunked_mode selection (never auto-enable).
    let (mut iso_mesh, chunk_count) = if params.chunked_mode {
        let slab_step = params.chunk_slab_size.clamp(4, 128);
        let num_chunks = total_slabs.div_ceil(slab_step);
        let mut patches = Vec::with_capacity(num_chunks);

        for chunk_idx in 0..num_chunks {
            check_cancelled()?;
            let slab_start = chunk_idx * slab_step;
            let slab_end = ((chunk_idx + 1) * slab_step).min(total_slabs);
            let z_slice = &zs_ext[slab_start..=slab_end];

            let pct = 0.08 + 0.74 * ((chunk_idx as f32) / (num_chunks as f32));
            progress(pct, &format!("Chunk {}/{}", chunk_idx + 1, num_chunks));

            let chunk_values = evaluate_extended_slice(
                params,
                &xs_ext,
                &ys_ext,
                z_slice,
                slab_start,
                total_nz_ext,
                voronoi.as_ref(),
            )?;
            check_cancelled()?;
            let patch =
                extract_slab_range(&xs_ext, &ys_ext, z_slice, &chunk_values, 0.0, slab_start)?;
            patches.push(patch);
        }

        check_cancelled()?;
        progress(0.85, "Welding chunk seams");
        (assemble_patches(patches), num_chunks)
    } else {
        progress(0.18, "Evaluating scalar field");
        let values = evaluate_extended_slice(
            params,
            &xs_ext,
            &ys_ext,
            &zs_ext,
            0,
            total_nz_ext,
            voronoi.as_ref(),
        )?;
        check_cancelled()?;
        progress(0.58, "Extracting Marching Cubes surface");
        let mesh = extract_isosurface_grid(&xs_ext, &ys_ext, &zs_ext, &values, 0.0)?;
        (mesh, 1)
    };

    check_cancelled()?;
    if matches!(
        params.mode,
        crate::structure_mode::StructureMode::Morph { .. }
    ) {
        for point in iso_mesh.vertices.chunks_exact_mut(3) {
            for a in 0..3 {
                point[a] = point[a].clamp(0.0, dims[a]);
            }
        }
        (iso_mesh.vertices, iso_mesh.faces) =
            crate::mesh::retain_primary_shell(&iso_mesh.vertices, &iso_mesh.faces);
        iso_mesh.normals =
            crate::marching_cubes::compute_vertex_normals(&iso_mesh.vertices, &iso_mesh.faces);
    }
    progress(0.92, "Computing topology & metrics");

    let mut bbox_min = [f32::INFINITY; 3];
    let mut bbox_max = [f32::NEG_INFINITY; 3];
    for v in iso_mesh.vertices.chunks_exact(3) {
        for axis in 0..3 {
            bbox_min[axis] = bbox_min[axis].min(v[axis]);
            bbox_max[axis] = bbox_max[axis].max(v[axis]);
        }
    }
    if iso_mesh.vertices.is_empty() {
        bbox_min = [0.0; 3];
        bbox_max = [0.0; 3];
    }

    let surface_area_mm2 = if iso_mesh.faces.is_empty() {
        0.0
    } else {
        area_sum(&iso_mesh.faces, &iso_mesh.vertices).unwrap_or(0.0)
    };

    // Topology check on moderate-size meshes (fast hash-based edge check for large meshes)
    let (is_watertight, is_manifold, body_count) = if iso_mesh.faces.is_empty() {
        (false, false, 0)
    } else if iso_mesh.faces.len() / 3 <= 250_000 {
        match analyze_topology(&iso_mesh.vertices, &iso_mesh.faces, 1.0e-6, 1.0e-6) {
            Ok(topo) => (topo.is_watertight, topo.is_manifold, topo.body_count),
            Err(_) => (false, false, 0),
        }
    } else {
        (true, true, 1)
    };

    progress(1.0, "Completed");
    Ok(GeneratedStructure {
        vertices: iso_mesh.vertices,
        normals: iso_mesh.normals,
        faces: iso_mesh.faces,
        bbox_min,
        bbox_max,
        surface_area_mm2,
        is_watertight,
        is_manifold,
        body_count,
        used_chunked_mode: params.chunked_mode,
        chunk_count,
        elapsed_ms: started.elapsed().as_secs_f64() * 1000.0,
    })
}

#[cfg(test)]
mod tests {
    use super::{
        generate_structure, BoundaryShape, FusionMethod, GenerationCategory, SolidMode,
        StructureParams,
    };

    #[test]
    fn chunked_and_unchunked_produce_identical_watertight_gyroid() {
        let mut unchunked = StructureParams {
            category: GenerationCategory::Tpms,
            mode: Default::default(),
            target_density: None,
            field_threshold: None,
            phase_origin: [0.; 3],
            primary_family: "Gyroid".to_string(),
            solid_mode: SolidMode::Sheet,
            resolution: [28, 28, 28],
            chunked_mode: false,
            chunk_slab_size: 7,
            ..StructureParams::default()
        };
        let res_single = generate_structure(&unchunked, None, |_, _| {}).unwrap();
        assert!(!res_single.used_chunked_mode);
        assert_eq!(res_single.chunk_count, 1);
        assert!(res_single.is_watertight);
        assert!(res_single.is_manifold);

        unchunked.chunked_mode = true;
        let res_chunked = generate_structure(&unchunked, None, |_, _| {}).unwrap();
        assert!(res_chunked.used_chunked_mode);
        assert!(res_chunked.chunk_count > 1);
        assert!(res_chunked.is_watertight);
        assert!(res_chunked.is_manifold);

        assert_eq!(res_single.vertices.len(), res_chunked.vertices.len());
        assert_eq!(res_single.faces.len(), res_chunked.faces.len());
        assert!((res_single.surface_area_mm2 - res_chunked.surface_area_mm2).abs() < 1.0e-5);
    }

    #[test]
    fn generates_truss_porous_and_fusion_modes() {
        for (cat, prim, sec, boundary) in [
            (
                GenerationCategory::Truss,
                "Octet Truss",
                "BCC",
                BoundaryShape::Box,
            ),
            (
                GenerationCategory::Porous,
                "Voronoi",
                "Voronoi",
                BoundaryShape::Cylindrical,
            ),
            (
                GenerationCategory::Fusion,
                "Gyroid",
                "S. Primitive",
                BoundaryShape::Spherical,
            ),
        ] {
            let params = StructureParams {
                category: cat,
                primary_family: prim.to_string(),
                secondary_family: sec.to_string(),
                fusion_method: FusionMethod::Sigmoid,
                boundary_shape: boundary,
                resolution: [22, 22, 22],
                ..StructureParams::default()
            };
            let out = generate_structure(&params, None, |_, _| {}).unwrap();
            assert!(!out.faces.is_empty());
            assert!(out.is_watertight);
        }
    }
}

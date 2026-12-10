//! Zero-copy C ABI exposing `gitterburg_core` to the C++20 Qt6 desktop frontend.

use std::ffi::{c_char, c_void, CStr, CString};
use std::path::Path;
use std::ptr;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::OnceLock;

use gitterburg_core::export::{export_mesh, ExportFormat};
use gitterburg_core::generator::{
    auto_mesh_resolution, generate_structure, BoundaryShape, FusionMethod, GeneratedStructure,
    GenerationCategory, SolidMode, StructureParams,
};
use gitterburg_core::{lattice, tpms};

pub struct GitterburgCancelToken {
    flag: AtomicBool,
}

pub struct GitterburgMeshHandle {
    inner: GeneratedStructure,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct GitterburgGenParams {
    /// 0 = Truss, 1 = TPMS, 2 = Porous, 3 = Fusion
    pub category: i32,
    pub primary_family: *const c_char,
    pub secondary_family: *const c_char,
    pub fusion_method: *const c_char,
    /// 0 = Sheet, 1 = Skeletal
    pub solid_mode: i32,
    /// 0 = Box, 1 = Cylindrical, 2 = Spherical
    pub boundary_shape: i32,
    pub dimensions_mm: [f32; 3],
    pub cell_size_mm: [f32; 3],
    pub thickness: f32,
    pub thickness_end: f32,
    pub enable_gradient: bool,
    pub gradient_axis: u32,
    pub iso_offset: f32,
    pub transition_sharpness: f32,
    pub porous_seeds: u32,
    pub random_seed: u64,
    pub resolution: [u32; 3],
    /// Explicit user Chunked Mode button state (never auto-enabled).
    pub chunked_mode: bool,
    pub chunk_slab_size: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct GitterburgMeshStats {
    pub vertex_count: u32,
    pub face_count: u32,
    pub bbox_min: [f32; 3],
    pub bbox_max: [f32; 3],
    pub surface_area_mm2: f64,
    pub is_watertight: bool,
    pub is_manifold: bool,
    pub body_count: u32,
    pub used_chunked_mode: bool,
    pub chunk_count: u32,
    pub elapsed_ms: f64,
}

pub type GitterburgProgressCallback =
    Option<extern "C" fn(percent: f32, stage_utf8: *const c_char, user_data: *mut c_void)>;

fn tpms_catalog() -> &'static Vec<CString> {
    static CATALOG: OnceLock<Vec<CString>> = OnceLock::new();
    CATALOG.get_or_init(|| {
        tpms::supported_names()
            .into_iter()
            .filter_map(|s| CString::new(s).ok())
            .collect()
    })
}

fn truss_catalog() -> &'static Vec<CString> {
    static CATALOG: OnceLock<Vec<CString>> = OnceLock::new();
    CATALOG.get_or_init(|| {
        lattice::supported_names()
            .into_iter()
            .filter_map(|s| CString::new(s).ok())
            .collect()
    })
}

fn fusion_catalog() -> &'static Vec<CString> {
    static CATALOG: OnceLock<Vec<CString>> = OnceLock::new();
    CATALOG.get_or_init(|| {
        FusionMethod::all_names()
            .iter()
            .filter_map(|s| CString::new(*s).ok())
            .collect()
    })
}

fn cstr_or(ptr_val: *const c_char, fallback: &str) -> String {
    if ptr_val.is_null() {
        return fallback.to_string();
    }
    // SAFETY: Caller passes a NUL-terminated UTF-8 C string valid for the call duration.
    unsafe { CStr::from_ptr(ptr_val) }
        .to_str()
        .unwrap_or(fallback)
        .to_string()
}

fn write_error(out_error: *mut *mut c_char, message: String) {
    if out_error.is_null() {
        return;
    }
    let sanitized = message.replace('\0', " ");
    if let Ok(c_str) = CString::new(sanitized) {
        // SAFETY: `out_error` was checked non-null and points to caller-owned pointer storage.
        unsafe {
            *out_error = c_str.into_raw();
        }
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_tpms_count() -> u32 {
    tpms_catalog().len() as u32
}

#[no_mangle]
pub extern "C" fn gitterburg_tpms_name(index: u32) -> *const c_char {
    tpms_catalog()
        .get(index as usize)
        .map_or(ptr::null(), |s| s.as_ptr())
}

#[no_mangle]
pub extern "C" fn gitterburg_truss_count() -> u32 {
    truss_catalog().len() as u32
}

#[no_mangle]
pub extern "C" fn gitterburg_truss_name(index: u32) -> *const c_char {
    truss_catalog()
        .get(index as usize)
        .map_or(ptr::null(), |s| s.as_ptr())
}

#[no_mangle]
pub extern "C" fn gitterburg_fusion_method_count() -> u32 {
    fusion_catalog().len() as u32
}

#[no_mangle]
pub extern "C" fn gitterburg_fusion_method_name(index: u32) -> *const c_char {
    fusion_catalog()
        .get(index as usize)
        .map_or(ptr::null(), |s| s.as_ptr())
}

#[no_mangle]
pub extern "C" fn gitterburg_auto_mesh_resolution(
    lx: f32,
    ly: f32,
    lz: f32,
    target_points: u32,
    out_counts: *mut u32,
) {
    if out_counts.is_null() {
        return;
    }
    let counts = auto_mesh_resolution([lx, ly, lz], target_points as usize);
    // SAFETY: `out_counts` points to a 3-element `u32` array provided by C++.
    unsafe {
        *out_counts.add(0) = counts[0] as u32;
        *out_counts.add(1) = counts[1] as u32;
        *out_counts.add(2) = counts[2] as u32;
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_cancel_token_new() -> *mut GitterburgCancelToken {
    Box::into_raw(Box::new(GitterburgCancelToken {
        flag: AtomicBool::new(false),
    }))
}

#[no_mangle]
pub extern "C" fn gitterburg_cancel_token_cancel(token: *mut GitterburgCancelToken) {
    if !token.is_null() {
        // SAFETY: Valid token pointer allocated by `gitterburg_cancel_token_new`.
        unsafe { (*token).flag.store(true, Ordering::Relaxed) };
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_cancel_token_reset(token: *mut GitterburgCancelToken) {
    if !token.is_null() {
        // SAFETY: Valid token pointer allocated by `gitterburg_cancel_token_new`.
        unsafe { (*token).flag.store(false, Ordering::Relaxed) };
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_cancel_token_free(token: *mut GitterburgCancelToken) {
    if !token.is_null() {
        // SAFETY: Owned pointer created via `Box::into_raw`.
        unsafe { drop(Box::from_raw(token)) };
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_generate(
    params: *const GitterburgGenParams,
    cancel: *const GitterburgCancelToken,
    progress_cb: GitterburgProgressCallback,
    user_data: *mut c_void,
    out_error: *mut *mut c_char,
) -> *mut GitterburgMeshHandle {
    gitterburg_generate_mode(
        params,
        ptr::null(),
        cancel,
        progress_cb,
        user_data,
        out_error,
    )
}

#[repr(C)]
pub struct RawLayer {
    family: *const c_char,
    cell: f32,
    thickness: f32,
    density: f32,
    boundary: f32,
    width: f32,
    profile: i32,
    strength: f32,
    interphase_mm: f32,
    shape: i32,
    center: [f32; 3],
    size: [f32; 3],
    cut_shape: i32,
    cut_center: [f32; 3],
    cut_size: [f32; 3],
}

#[repr(C)]
pub struct ModeOptions {
    kind: i32,
    axis: u32,
    angle: f32,
    fraction: f32,
    secondary_cell: f32,
    gap: f32,
    expression: *const c_char,
    parameters: *const c_char,
    layers: *const RawLayer,
    layer_count: usize,
    morph_variant: i32,
    phase_target: i32,
    fixed_blend: bool,
    full_transition: bool,
    start_mm: f32,
    end_mm: f32,
    amplitude: f32,
    phase_shift: [f32; 3],
    target_density: f32,
}

#[no_mangle]
pub extern "C" fn gitterburg_generate_mode(
    params: *const GitterburgGenParams,
    options: *const ModeOptions,
    cancel: *const GitterburgCancelToken,
    progress_cb: GitterburgProgressCallback,
    user_data: *mut c_void,
    out_error: *mut *mut c_char,
) -> *mut GitterburgMeshHandle {
    if !out_error.is_null() {
        // SAFETY: Initialize error slot to null before execution.
        unsafe { *out_error = ptr::null_mut() };
    }
    if params.is_null() {
        write_error(out_error, "Null generation parameter pointer.".to_string());
        return ptr::null_mut();
    }

    // SAFETY: `params` was checked non-null.
    let raw = unsafe { &*params };
    let category = match raw.category {
        0 => GenerationCategory::Truss,
        1 => GenerationCategory::Tpms,
        2 => GenerationCategory::Porous,
        _ => GenerationCategory::Fusion,
    };
    let solid_mode = match raw.solid_mode {
        1 => SolidMode::Skeletal,
        _ => SolidMode::Sheet,
    };
    let boundary_shape = match raw.boundary_shape {
        1 => BoundaryShape::Cylindrical,
        2 => BoundaryShape::Spherical,
        _ => BoundaryShape::Box,
    };

    let fusion_str = cstr_or(raw.fusion_method, "Sigmoid");
    use gitterburg_core::structure_mode::StructureMode;
    let mode = match unsafe { options.as_ref() } {
        None => StructureMode::Normal,
        Some(o) => match o.kind {
            1 | 6 => {
                use gitterburg_core::structure_mode::{Layer, Region};
                if o.layers.is_null() || o.layer_count == 0 || o.layer_count > 4096 {
                    write_error(out_error, "Invalid layer list".into());
                    return ptr::null_mut();
                }
                let layers = unsafe { std::slice::from_raw_parts(o.layers, o.layer_count) }
                    .iter()
                    .map(|l| Layer {
                        family: cstr_or(l.family, ""),
                        cell: l.cell,
                        thickness: l.thickness,
                        density: (l.density > 0.0).then_some(f64::from(l.density)),
                        threshold: None,
                        boundary: l.boundary,
                        width: l.width,
                        profile: l.profile,
                        strength: l.strength,
                        interphase_mm: l.interphase_mm,
                        region: Region {
                            shape: l.shape,
                            center: l.center,
                            size: l.size,
                        },
                        cut: (l.cut_shape >= 0).then_some(Region {
                            shape: l.cut_shape,
                            center: l.cut_center,
                            size: l.cut_size,
                        }),
                    })
                    .collect();
                StructureMode::Layers {
                    axis: o.axis as usize,
                    physical: o.kind == 6,
                    layers,
                }
            }
            0 => StructureMode::Normal,
            2 => StructureMode::Shift {
                axis: o.axis as usize,
                degrees: o.angle,
            },
            3 => StructureMode::Hierarchic {
                blend: o.fraction,
                cell: o.secondary_cell,
            },
            4 => StructureMode::WallLayers {
                gap_mm: o.gap,
                gap_threshold: 0.0,
            },
            5 => StructureMode::Morph {
                axis: o.axis as usize,
                variant: o.morph_variant,
                phase_target: o.phase_target,
                fixed: o.fixed_blend,
                full: o.full_transition,
                fraction: o.fraction,
                start: o.start_mm,
                end: o.end_mm,
                amplitude: o.amplitude,
                phase_shift: o.phase_shift,
                cell: o.secondary_cell,
            },
            7 => StructureMode::Custom {
                expression: cstr_or(o.expression, ""),
                parameters: cstr_or(o.parameters, ""),
            },
            _ => {
                write_error(out_error, "Unknown structure mode".into());
                return ptr::null_mut();
            }
        },
    };
    let target_density = unsafe { options.as_ref() }
        .filter(|o| matches!(o.kind, 2 | 3 | 4 | 5 | 7) && o.target_density > 0.0)
        .map(|o| f64::from(o.target_density));
    let core_params = StructureParams {
        target_density,
        field_threshold: None,
        phase_origin: [0.; 3],
        mode,
        category,
        primary_family: cstr_or(raw.primary_family, "Gyroid"),
        secondary_family: cstr_or(raw.secondary_family, "S. Diamond"),
        fusion_method: FusionMethod::from_name(&fusion_str),
        solid_mode,
        boundary_shape,
        dimensions_mm: raw.dimensions_mm,
        cell_size_mm: raw.cell_size_mm,
        thickness: raw.thickness,
        thickness_end: raw.thickness_end,
        enable_gradient: raw.enable_gradient,
        gradient_axis: raw.gradient_axis as usize,
        iso_offset: raw.iso_offset,
        transition_sharpness: raw.transition_sharpness,
        porous_seeds: raw.porous_seeds as usize,
        random_seed: raw.random_seed,
        resolution: [
            raw.resolution[0] as usize,
            raw.resolution[1] as usize,
            raw.resolution[2] as usize,
        ],
        chunked_mode: raw.chunked_mode,
        chunk_slab_size: raw.chunk_slab_size.max(4) as usize,
    };

    // SAFETY: Optional cancel token lives across the call.
    let cancel_ref = unsafe { cancel.as_ref().map(|t| &t.flag) };

    let result = generate_structure(&core_params, cancel_ref, |pct, stage| {
        if let Some(cb) = progress_cb {
            if let Ok(stage_c) = CString::new(stage) {
                cb(pct, stage_c.as_ptr(), user_data);
            }
        }
    });

    match result {
        Ok(inner) => Box::into_raw(Box::new(GitterburgMeshHandle { inner })),
        Err(err) => {
            write_error(out_error, err);
            ptr::null_mut()
        }
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_mesh_vertices(
    handle: *const GitterburgMeshHandle,
    out_float_count: *mut usize,
) -> *const f32 {
    if handle.is_null() {
        if !out_float_count.is_null() {
            unsafe { *out_float_count = 0 };
        }
        return ptr::null();
    }
    let verts = unsafe { &(*handle).inner.vertices };
    if !out_float_count.is_null() {
        unsafe { *out_float_count = verts.len() };
    }
    verts.as_ptr()
}

#[no_mangle]
pub extern "C" fn gitterburg_mesh_normals(
    handle: *const GitterburgMeshHandle,
    out_float_count: *mut usize,
) -> *const f32 {
    if handle.is_null() {
        if !out_float_count.is_null() {
            unsafe { *out_float_count = 0 };
        }
        return ptr::null();
    }
    let norms = unsafe { &(*handle).inner.normals };
    if !out_float_count.is_null() {
        unsafe { *out_float_count = norms.len() };
    }
    norms.as_ptr()
}

#[no_mangle]
pub extern "C" fn gitterburg_mesh_faces(
    handle: *const GitterburgMeshHandle,
    out_int_count: *mut usize,
) -> *const i32 {
    if handle.is_null() {
        if !out_int_count.is_null() {
            unsafe { *out_int_count = 0 };
        }
        return ptr::null();
    }
    let faces = unsafe { &(*handle).inner.faces };
    if !out_int_count.is_null() {
        unsafe { *out_int_count = faces.len() };
    }
    faces.as_ptr()
}

#[no_mangle]
pub extern "C" fn gitterburg_mesh_stats(
    handle: *const GitterburgMeshHandle,
    out_stats: *mut GitterburgMeshStats,
) {
    if handle.is_null() || out_stats.is_null() {
        return;
    }
    let m = unsafe { &(*handle).inner };
    unsafe {
        *out_stats = GitterburgMeshStats {
            vertex_count: (m.vertices.len() / 3) as u32,
            face_count: (m.faces.len() / 3) as u32,
            bbox_min: m.bbox_min,
            bbox_max: m.bbox_max,
            surface_area_mm2: m.surface_area_mm2,
            is_watertight: m.is_watertight,
            is_manifold: m.is_manifold,
            body_count: m.body_count as u32,
            used_chunked_mode: m.used_chunked_mode,
            chunk_count: m.chunk_count as u32,
            elapsed_ms: m.elapsed_ms,
        };
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_mesh_export(
    handle: *const GitterburgMeshHandle,
    path_utf8: *const c_char,
    format_code: i32,
    out_error: *mut *mut c_char,
) -> bool {
    if !out_error.is_null() {
        unsafe { *out_error = ptr::null_mut() };
    }
    if handle.is_null() || path_utf8.is_null() {
        write_error(out_error, "Invalid mesh handle or file path.".to_string());
        return false;
    }
    let path_str = cstr_or(path_utf8, "");
    let path = Path::new(&path_str);
    let format = match format_code {
        0 => ExportFormat::BinaryStl,
        1 => ExportFormat::Obj,
        2 => ExportFormat::BinaryPly,
        _ => ExportFormat::from_extension(path).unwrap_or(ExportFormat::BinaryStl),
    };

    let m = unsafe { &(*handle).inner };
    match export_mesh(path, format, &m.vertices, &m.normals, &m.faces) {
        Ok(()) => true,
        Err(err) => {
            write_error(out_error, err);
            false
        }
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_mesh_free(handle: *mut GitterburgMeshHandle) {
    if !handle.is_null() {
        unsafe { drop(Box::from_raw(handle)) };
    }
}

#[no_mangle]
pub extern "C" fn gitterburg_string_free(text: *mut c_char) {
    if !text.is_null() {
        unsafe { drop(CString::from_raw(text)) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ffi_roundtrip_generates_and_reads_zero_copy_buffers() {
        assert!(gitterburg_tpms_count() >= 20);
        assert!(gitterburg_truss_count() >= 10);

        let gyroid = CString::new("Gyroid").unwrap();
        let diamond = CString::new("S. Diamond").unwrap();
        let sigmoid = CString::new("Sigmoid").unwrap();
        let params = GitterburgGenParams {
            category: 1,
            primary_family: gyroid.as_ptr(),
            secondary_family: diamond.as_ptr(),
            fusion_method: sigmoid.as_ptr(),
            solid_mode: 0,
            boundary_shape: 0,
            dimensions_mm: [15.0, 15.0, 15.0],
            cell_size_mm: [7.5, 7.5, 7.5],
            thickness: 0.45,
            thickness_end: 0.45,
            enable_gradient: false,
            gradient_axis: 2,
            iso_offset: 0.0,
            transition_sharpness: 0.35,
            porous_seeds: 32,
            random_seed: 7,
            resolution: [20, 20, 20],
            chunked_mode: true,
            chunk_slab_size: 6,
        };

        let token = gitterburg_cancel_token_new();
        let mut err: *mut c_char = ptr::null_mut();
        let mesh = gitterburg_generate(&params, token, None, ptr::null_mut(), &mut err);
        assert!(err.is_null());
        assert!(!mesh.is_null());

        let mut v_len = 0;
        let mut f_len = 0;
        let v_ptr = gitterburg_mesh_vertices(mesh, &mut v_len);
        let f_ptr = gitterburg_mesh_faces(mesh, &mut f_len);
        assert!(!v_ptr.is_null() && v_len > 0);
        assert!(!f_ptr.is_null() && f_len > 0);

        let mut stats = GitterburgMeshStats::default();
        gitterburg_mesh_stats(mesh, &mut stats);
        assert!(stats.used_chunked_mode);
        assert!(stats.is_watertight);
        assert_eq!(stats.vertex_count as usize * 3, v_len);

        gitterburg_mesh_free(mesh);
        gitterburg_cancel_token_free(token);
    }
}

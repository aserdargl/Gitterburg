"""Versioned virtual-test profiles and their specimen/fixture geometry.

Profiles describe nominal geometry, not certification of a physical test. A
porous gauge section is explicitly reported as an architected research coupon.
Coordinates and loads are mm/N/MPa; tension is +Z, flexure/compression are -Z.
"""
from dataclasses import dataclass, replace
import math
import numpy as np
import pyvista as pv


@dataclass(frozen=True)
class TestProfile:
    label: str
    standard: str
    kind: str
    dimensions: tuple[float, float, float]
    gauge_length: float = 0.
    gauge_width: float = 0.
    span: float = 0.
    support_radius: float = 0.
    nose_radius: float = 0.
    source: str = ''


PROFILES = {
    'iso13314_cube': TestProfile('ISO 13314:2011 · Cellular metal compression',
        'ISO 13314:2011', 'compression', (30., 30., 30.),
        source='https://www.iso.org/standard/53669.html'),
    'astm_e8_subsize': TestProfile('ASTM E8/E8M-25 · Flat subsize tension',
        'ASTM E8/E8M-25', 'tension', (10., 3., 102.), 25., 6.,
        source='https://store.astm.org/standards/e8_e8m'),
    'iso178_preferred': TestProfile('ISO 178:2019 · Three-point flexure',
        'ISO 178:2019', 'flexure', (80., 10., 4.), span=64.,
        support_radius=5., nose_radius=5.,
        source='https://www.iso.org/standard/70513.html'),
}
ARCHITECTURES = {'solid': 'Solid specimen', 'porous_centre': 'Porous centre / solid ends',
                 'porous_all': 'Porous throughout'}


def profile(settings):
    return PROFILES.get(settings.test_profile)


def apply_profile(settings, identifier):
    """Apply defaults once on selection; subsequent analysis edits are retained."""
    if identifier == 'custom':
        return replace(settings, test_profile='custom')
    p = PROFILES[identifier]
    return replace(settings, test_profile=identifier, size=p.dimensions[2],
                   imported_geometry_path='', imported_geometry_name='',
                   specimen_architecture='porous_all' if p.kind == 'compression' else 'solid',
                   core_fraction=100., mesh_resolution=.5, local_mesh_size=.25,
                   cell_size=3., solid_fraction=30., tetra_strategy='auto')


def nominal_volume(settings):
    p = profile(settings)
    return float(np.prod(p.dimensions)) if p else settings.size**3


def validate_profile(settings, *, include_mesh=True):
    if settings.test_profile == 'custom':
        return []
    p = profile(settings)
    if not p:
        return ['Unknown standard test profile.']
    errors = []
    if settings.imported_geometry_path:
        errors.append('Standard profiles generate their own specimen. Use Özel deney for imported geometry.')
    if settings.specimen_architecture not in ARCHITECTURES:
        errors.append('Select a supported specimen architecture.')
    if p.kind != 'compression' and settings.specimen_architecture == 'porous_all':
        errors.append('Tension and flexure profiles preserve solid fixture regions; select a porous centre.')
    if isinstance(settings.core_fraction, bool) or not isinstance(settings.core_fraction, (float, int)) or not np.isfinite(settings.core_fraction) or not 10 <= settings.core_fraction <= 100:
        errors.append('Porous centre length must be between 10 and 100% of the available centre region.')
    if settings.size != p.dimensions[2]:
        errors.append('The standard profile fixes specimen height; reselect the profile.')
    if include_mesh and settings.tetra_strategy == 'periodic':
        errors.append('Standard specimens require Auto or Netgen meshing.')
    if p.kind == 'compression' and (settings.specimen_architecture != 'porous_all' or settings.solid_fraction > 50):
        errors.append('ISO 13314 profile requires a porous specimen throughout with solid fraction ≤50%.')
    return errors


def sample_shape(settings, axes):
    """Sample a fixed envelope with pores restricted to the selected centre."""
    from .mesh_engine import geometry_threshold
    from .structure_library import evaluate_priority_field
    p = profile(settings)
    dims = np.array(p.dimensions)
    result = np.empty(tuple(map(len, axes)), np.float32)
    # Procedural pore generators require coordinates inside their reference
    # domain. A flexural coupon is longer in X than in Z, unlike a cube.
    field_settings=replace(settings,size=float(dims.max())) if settings.structure_family=='porous' else settings
    threshold = geometry_threshold(field_settings) if settings.specimen_architecture != 'solid' else 0.
    y, z = axes[1][None, :, None], axes[2][None, None, :]
    # Bounded slabs keep large pore fields below the native sampler limit.
    slab = max(1, 1_000_000 // (len(axes[1])*len(axes[2])))
    for start in range(0, len(axes[0]), slab):
        x = axes[0][start:start+slab, None, None]
        envelope = np.maximum(np.maximum(np.maximum(-x, x-dims[0]),
            np.maximum(-y, y-dims[1])), np.maximum(-z, z-dims[2])) / dims.min()
        if p.kind == 'tension':
            # 32 mm parallel section, R6 shoulders, 6 mm gauge / 10 mm grips.
            s = np.maximum(np.abs(z-dims[2]/2)-16., 0.)
            half_width = np.where(s < np.sqrt(20.), 3.+6.-np.sqrt(np.maximum(36.-s*s, 0.)), 5.)
            envelope = np.maximum(envelope, (np.abs(x-5.)-half_width)/dims.min())
        field = envelope
        if settings.specimen_architecture != 'solid':
            pore = evaluate_priority_field(field_settings, x, y, z)-threshold
            if settings.specimen_architecture == 'porous_centre':
                axis = z if p.kind == 'tension' else x
                centre = dims[2]/2 if p.kind == 'tension' else dims[0]/2
                available = p.gauge_length if p.kind == 'tension' else p.span*.75
                in_core = np.abs(axis-centre) < available*settings.core_fraction/200.
                # Retain a solid contact band beneath the loading nose.
                if p.kind == 'flexure':
                    in_core = in_core & (np.abs(x-centre) > p.nose_radius)
                pore = np.where(in_core, pore, -1.)
            field = np.maximum(envelope, pore)
        result[start:start+slab] = field
    return result


def make_standard_surface(settings):
    from skimage.measure import marching_cubes
    from .mesh_engine import surface_from_marching_cubes
    dims = np.array(profile(settings).dimensions)
    step = settings.surface_resolution
    divisions = np.ceil(dims/step).astype(int)
    from .mesh_resources import require_memory
    require_memory(math.prod(int(n) + 3 for n in divisions) * 12,
                   "Standard specimen surface sampling")
    spacing = dims/divisions
    axes = [np.arange(-1, n+2)*h for n, h in zip(divisions, spacing)]
    field = sample_shape(settings, axes)
    # Clip at exact bounds after closing the ghost layer, as for custom cubes.
    field[[0, -1], :, :] = 1
    field[:, [0, -1], :] = 1
    field[:, :, [0, -1]] = 1
    vertices, faces, _, _ = marching_cubes(field, 0., spacing=tuple(spacing), allow_degenerate=False)
    vertices -= spacing
    vertices = np.clip(vertices, 0., dims)
    a,b,c = np.asarray(vertices[faces], dtype=np.float64).transpose(1,0,2)
    # Clipping can create zero-area faces. Keep every positive-area triangle:
    # an absolute area cutoff removes valid small caps and opens the solid.
    faces = faces[np.any(np.cross(b-a,c-a) != 0, axis=1)]
    return surface_from_marching_cubes(vertices, faces)


def make_standard_mesh(settings, surface=None, on_progress=None):
    from .model import FEMesh
    from .mesh_resources import require_memory
    from .rust_mesh import select_voxels
    p = profile(settings)
    if settings.mesh_type.startswith('TET'):
        from .tetrahedral_mesh import generate_tetrahedral_mesh
        return generate_tetrahedral_mesh(settings, surface if surface is not None else make_standard_surface(settings), on_progress=on_progress)
    dims = np.array(p.dimensions)
    divisions = np.ceil(dims/settings.mesh_resolution).astype(int)
    edges=[np.linspace(0.,length,n+1) for length,n in zip(dims,divisions)]
    if p.kind=='flexure':
        # Keep all three tangent lines on mesh nodes at every refinement size.
        stations=[0.,(dims[0]-p.span)/2,dims[0]/2,(dims[0]+p.span)/2,dims[0]]
        edges[0]=np.concatenate([np.linspace(a,b,int(np.ceil((b-a)/settings.mesh_resolution))+1)[:-1]
                                 for a,b in zip(stations[:-1],stations[1:])]+[np.array([dims[0]])])
        divisions[0]=len(edges[0])-1
    require_memory(math.prod(map(int, divisions)) * 24, "Standard specimen FE sampling")
    spacing = np.array([np.diff(edge).max() for edge in edges])
    axes = [(edge[:-1]+edge[1:])/2 for edge in edges]
    values = sample_shape(settings, axes).astype(float)
    count = int(np.count_nonzero(values<0))
    if count < 1:
        raise ValueError('Standard specimen has no solid cells.')
    retained, removed, components = select_voxels(values, count)
    del values
    grid = rectangular_hex_grid(retained, settings.mesh_type=='HEX20')
    excluded = rectangular_hex_grid(removed, settings.mesh_type=='HEX20')
    for dimension,edge in enumerate(edges):
        grid.points[:,dimension]=np.interp(grid.points[:,dimension],np.arange(len(edge)),edge)
        if excluded.n_points:
            excluded.points[:,dimension]=np.interp(excluded.points[:,dimension],np.arange(len(edge)),edge)
    ids = grid.point_data['ansys_node_num']
    z = grid.points[:,2]
    bottom = ids[np.isclose(z,0)]
    top = ids[np.isclose(z,dims[2])]
    return FEMesh(grid, float(spacing.max()), None, 100*grid.volume/nominal_volume(settings),
        1, bottom, top, excluded, int(components), count)


def rectangular_hex_grid(mask, quadratic=False):
    """Assemble rectangular coupon elements in the same Rust HEX kernel."""
    from .rust_mesh import build_hex_grid
    return build_hex_grid(mask, 1., quadratic=quadratic)


def fixture_surfaces(settings, displacement=0.):
    """Return fixed and moving fixture surfaces, also used for STL exports."""
    p = profile(settings)
    if not p or p.kind == 'compression':
        from .mesh_quality import make_compression_platens
        return make_compression_platens(settings.size, displacement)
    w,t,length = p.dimensions
    if p.kind == 'tension':
        fixed = pv.Box(bounds=(-1,w+1,-1,t+1,-5,20))
        moving = pv.Box(bounds=(-1,w+1,-1,t+1,length-20+displacement,length+5+displacement))
        return fixed, moving
    fixed = pv.Cylinder(center=((w-p.span)/2,t/2,-p.support_radius),direction=(0,1,0),
        radius=p.support_radius,height=t+4,resolution=96).triangulate()
    other = fixed.copy()
    other.translate((p.span,0,0),inplace=True)
    moving = pv.Cylinder(center=(w/2,t/2,length+p.nose_radius+displacement),direction=(0,1,0),
        radius=p.nose_radius,height=t+4,resolution=96).triangulate()
    return fixed.merge(other), moving

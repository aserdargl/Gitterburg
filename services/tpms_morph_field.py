"""TPMS gradient morphing and weighted TPMS/truss distance fields."""

from dataclasses import dataclass, replace
import math

import numpy as np

from constants import SCHWARZ_DIAMOND_NAME, SCHWARZ_PRIMITIVE_NAME
from core.libraries import LATTICE_FUNCTIONS, TPMS_FUNCTIONS
from core.rust_backend import RustGridBackend
from services.morph_porous import POROUS_MORPH, porous_distance

MORPH_MODE = "Gyroid-Diamond Morphing"
VARIANTS = ("Normal", "Phased", "TransitionPhase")
REFERENCE_VARIANTS = ("Gyroid", "Diamond")
_RUST_BACKEND = RustGridBackend()


@dataclass(frozen=True)
class MorphParameters:
    dimensions: tuple[float, float, float] = (30., 30., 30.)
    cell: float = 10.
    start: float = 10.
    end: float = 20.
    amplitude: float = .60
    variant: str = "Normal"
    axis: str = "Z"
    spacing: float = .20
    target: float = .30
    match_density: bool = True
    thickness: float = 1.
    material_1: str = "Gyroid"
    material_2: str = SCHWARZ_DIAMOND_NAME
    cell_2: float | None = None
    full_transition: bool = False
    fixed_blend: bool = False
    blend_ratio: float = .5
    phase_target: int = 2
    phase_shift: tuple[float, float, float] = (0., 0., 0.)

    periods: tuple[float, float, float] | None = None
    angle: float = 25.
    inclined: float = 5.
    vertical: float = 8.
    diameter: float = 1.
    material_3: str = ""
    third_ratio: float = 0.
    porous_seed: int = 42

    @property
    def materials(self):
        pair = (self.material_1, self.material_2)
        return (*pair, self.material_3) if self.third_ratio else pair

    @property
    def distance_blend(self):
        return self.hybrid or bool(self.third_ratio) or any(n in POROUS_MORPH for n in self.materials)

    @property
    def hybrid(self):
        return any(name in LATTICE_FUNCTIONS or name == "Re-Entrant" for name in self.materials)

    def __post_init__(self):
        if self.periods is not None and (len(self.periods) != 3 or
                not all(math.isfinite(v) and v > 0 for v in self.periods)):
            raise ValueError("Material 2 periods must be positive and finite.")
        if self.hybrid and (not math.isfinite(self.diameter) or self.diameter <= 0):
            raise ValueError("Strut diameter must be positive and finite.")
        if self.material_1 == "Re-Entrant":
            object.__setattr__(self, "phase_target", 2)
            if not all(math.isfinite(v) and v > 0 for v in
                       (self.angle, self.inclined, self.vertical, self.diameter)):
                raise ValueError("Re-Entrant dimensions and angle must be positive and finite.")
            if self.angle >= 90 or self.vertical <= 2*self.inclined*math.sin(math.radians(self.angle)):
                raise ValueError("Use angle < 90 degrees and vertical length > 2 L sin(angle).")
        if self.phase_target not in (1, 2) or len(self.phase_shift) != 3:
            raise ValueError("Choose a phase material and three phase shift ratios.")
        numbers = (*self.phase_shift, *self.dimensions, self.cell, self.blend_ratio,
                   self.amplitude, self.spacing, self.target, self.thickness)
        if len(self.dimensions) != 3 or not all(math.isfinite(x) for x in numbers):
            raise ValueError("Morph parameters must be finite, with three dimensions.")
        if not 0 <= self.porous_seed <= 2**32 - 1 or int(self.porous_seed) != self.porous_seed:
            raise ValueError("Porous seed must be a nonnegative 32-bit integer.")
        catalog = TPMS_FUNCTIONS.keys() | LATTICE_FUNCTIONS.keys() | set(POROUS_MORPH)
        if (self.material_1 not in catalog | {"Re-Entrant"} or self.material_2 not in catalog
                or (self.material_3 and self.material_3 not in catalog)):
            raise ValueError("Unknown TPMS, truss or porous material.")
        if not 0 <= self.third_ratio <= 1 or (self.third_ratio and not self.material_3):
            raise ValueError("Choose a third material and a weight from 0 to 100%.")
        if self.cell_2 is not None and (not math.isfinite(self.cell_2) or self.cell_2 <= 0):
            raise ValueError("Material 2 cell size must be positive and finite.")
        if self.axis not in ("X", "Y", "Z") or self.variant not in (*VARIANTS, *REFERENCE_VARIANTS):
            raise ValueError("Unknown morph mode or transition axis.")
        if min(*self.dimensions, self.cell, self.spacing, self.thickness) <= 0:
            raise ValueError("Dimensions, cell size, spacing and thickness must be positive.")
        if not 0 <= self.blend_ratio <= 1:
            raise ValueError("Blend ratio must be between 0 and 1.")
        if self.full_transition and not self.fixed_blend:
            object.__setattr__(self, "start", 0.)
            object.__setattr__(self, "end", self.dimensions["XYZ".index(self.axis)])
        if not self.fixed_blend and (not self.start < self.end or not math.isfinite(self.end - self.start)):
            raise ValueError(f"Transition start ({self.start:g} mm) must be less than end ({self.end:g} mm). "
                             "The interval may extend outside the specimen.")
        if (self.match_density and not 0 < self.target < 1) or not 0 <= self.target <= 1:
            raise ValueError("Target relative density must be between 0 and 1.")

    @classmethod
    def from_values(cls, values):
        fixed_blend = bool(values.get("morph_fixed_blend", False))
        return cls(
            fixed_blend=fixed_blend, blend_ratio=float(values.get("morph_blend_ratio", 50.)) / 100,
            dimensions=(float(values["length"]), float(values["width"]), float(values["height"])),
            cell=float(values["cell"]), start=0. if fixed_blend else float(values["morph_start"]),
            end=1. if fixed_blend else float(values["morph_end"]), amplitude=float(values["morph_amplitude"])
            if values.get("morph_phase_enabled", True) else 0.,
            variant=values["morph_variant"], axis=values.get("morph_axis", "Z"),
            spacing=float(values["mesh"]), target=float(values["density"]) / 100,
            match_density=bool(values.get("morph_match_density", True)),
            thickness=float(values.get("morph_thickness", 1.)),
            periods=tuple(float(values[f"morph_period_{a}"]) for a in "xyz")
            if values.get("morph_independent_periods", False) else None,
            angle=float(values.get("morph_angle", 25.)),
            inclined=float(values.get("morph_inclined", 5.)),
            vertical=float(values.get("morph_vertical", 8.)),
            diameter=float(values.get("morph_diameter", 1.)),
            porous_seed=float(values.get("morph_porous_seed", 42)),
            material_3=values.get("morph_material_3", ""),
            third_ratio=float(values.get("morph_third_ratio", 0.)) / 100,
            material_1=values.get("morph_material_1", "Gyroid"),
            material_2=values.get("morph_material_2", SCHWARZ_DIAMOND_NAME),
            cell_2=float(values["morph_cell_2"]) if "morph_cell_2" in values else None,
            full_transition=bool(values.get("morph_full_transition", False)),
            phase_target=int(values.get("morph_phase_target", 2)),
            phase_shift=tuple(float(values.get(f"morph_phase_{axis}", 0.)) / 100 for axis in "xyz"),
        )


def sample_morph_grid(axes, p: MorphParameters):
    """Return wall distance, blend, and phase on a rectilinear grid."""
    if p.third_ratio or any(name in LATTICE_FUNCTIONS or name in POROUS_MORPH for name in p.materials):
        coords = np.meshgrid(*axes, indexing="ij", sparse=True)
        return _evaluate_fields(*coords, p, with_gradient=True, distances=True)
    native = _RUST_BACKEND.tpms_morph_sampler()
    extra = {}
    if p.hybrid or p.periods is not None:
        if native is None or "periods" not in (getattr(native, "__text_signature__", "") or ""):
            raise ValueError("Install the current Gitterburg Rust extension for Re-Entrant or XYZ periods.")
        extra["periods"] = p.periods
        if p.hybrid:
            # Density mode scales the entered diameter relative to a 1 mm reference sheet.
            extra["geometry"] = ((p.angle, p.inclined, p.vertical, p.diameter,
                                 1. if p.match_density else p.thickness), p.match_density)
    if native is not None:
        return native(
            tuple(np.ascontiguousarray(axis, dtype=np.float64) for axis in axes),
            (p.material_1, p.material_2), (p.cell, p.cell if p.cell_2 is None else p.cell_2),
            p.variant, "XYZ".index(p.axis), (p.start, p.end),
            p.amplitude, p.phase_target, p.phase_shift, p.blend_ratio if p.fixed_blend else None, **extra,
        )
    coordinates = np.meshgrid(*axes, indexing="ij", sparse=True)
    field, gradient, eta, phi = evaluate_morph(*coordinates, p)
    norm = np.sqrt(sum(item * item for item in gradient))
    distance = np.abs(field) / np.maximum(norm, (2 * np.pi / p.cell) * 1e-6)
    return distance, eta, phi


def sample_morph_wall_distances(p: MorphParameters):
    """Sample nominal full wall thickness at equal-volume points for form estimates."""
    random = np.random.default_rng(0)
    axes = []
    cell = min(p.cell, p.cell_2 or p.cell)
    for length in p.dimensions:
        count = math.ceil(32 * min(2., length / cell))
        count = max(24, count)
        # Stagger the positions within each stratum to avoid sampling the
        # same phases repeatedly when many cells fit in the specimen.
        axes.append((np.arange(count) + random.random(count)) * (length / count))
    distance, _, _ = sample_morph_grid(axes, p)
    return 2 * distance


def smootherstep(t):
    t = np.clip(t, 0., 1.)
    return t**3 * (10. + t * (-15. + 6. * t))


def evaluate_morph(x, y, z, p: MorphParameters, *, with_gradient=True):
    """Return F, dF/d(x,y,z), eta, phi; coordinates and gradient use mm.

    Chain rule includes both the transition envelope and spatial phase.
    Canonical equations for both selected materials come from the TPMS catalog.
    """
    return _evaluate_fields(x, y, z, p, with_gradient=with_gradient, distances=False)


def _evaluate_fields(x, y, z, p, *, with_gradient, distances):
    coords = (x, y, z)
    k = 2 * np.pi / p.cell
    axis = "XYZ".index(p.axis)
    if p.fixed_blend:
        eta = np.full_like(coords[axis], p.blend_ratio, dtype=float)
        de = np.zeros_like(eta)
    else:
        t = np.clip((coords[axis] - p.start) / (p.end - p.start), 0., 1.)
        eta = smootherstep(t)
        de = 30 * t**2 * (1 - t)**2 / (p.end - p.start)
    envelope, derivative = np.zeros_like(eta), np.zeros_like(eta)
    if p.fixed_blend and p.variant in ("Phased", "TransitionPhase"):
        envelope = np.ones_like(eta)
    elif p.variant == "Phased":
        envelope, derivative = (eta, de) if p.phase_target == 2 else (1 - eta, -de)
    elif p.variant == "TransitionPhase":
        envelope = 16 * eta**2 * (1 - eta)**2
        derivative = 32 * eta * (1 - eta) * (1 - 2 * eta) * de
    if p.amplitude and p.variant in ("Phased", "TransitionPhase"):
        X, Y, Z = (k * c for c in coords)
        sx, sy, sz = np.sin(X), np.sin(Y), np.sin(Z)
        cx, cy, cz = np.cos(X), np.cos(Y), np.cos(Z)
        product = sx * sy * sz
        phi = p.amplitude * envelope * product
        dp = [k * cx * sy * sz, k * sx * cy * sz, k * sx * sy * cz]
        dphi = [p.amplitude * envelope * item for item in dp]
        dphi[axis] = dphi[axis] + p.amplitude * derivative * product
    else:
        phi = np.zeros_like(eta)
        dphi = [phi, phi, phi]
    k2 = 2 * np.pi / (p.cell_2 if p.cell_2 is not None else p.cell)
    def material_field(name, scale, target):
        frequencies = [2 * np.pi / v for v in p.periods] if target == 2 and p.periods else [scale]*3
        shifted = [freq * c for freq, c in zip(frequencies, coords)]
        if p.phase_target == target:
            shifted = [c + 2 * np.pi * ratio for c, ratio in zip(shifted, p.phase_shift)]
            shifted[2] = shifted[2] + phi
        if name in POROUS_MORPH:
            cell = 2*np.pi / math.prod(frequencies)**(1/3)
            return cell * porous_distance(name, shifted, int(p.porous_seed)), None
        if name in LATTICE_FUNCTIONS:
            # Catalog distances use radians. Convert to the nominal physical
            # scale of the cell (geometric mean for stretched cells).
            return LATTICE_FUNCTIONS[name](*shifted) / math.prod(frequencies)**(1/3), None
        if not with_gradient:
            return TPMS_FUNCTIONS[name](*shifted), None
        value, partials = _field_gradient(name, shifted)
        gradient = [freq * item for freq, item in zip(frequencies, partials)]
        if p.phase_target == target:
            gradient = [gradient[i] + partials[2] * dphi[i] for i in range(3)]
        return value, gradient

    if distances:
        if p.variant in REFERENCE_VARIANTS:
            eta = np.full_like(eta, REFERENCE_VARIANTS.index(p.variant))
            p = replace(p, third_ratio=0.)
        weights = ((1 - eta) * (1 - p.third_ratio), eta * (1 - p.third_ratio), p.third_ratio)
        total, scale = 0., 0.
        for index, (name, weight) in enumerate(zip(p.materials, weights), 1):
            if not np.any(weight):
                continue
            if name == "Re-Entrant":
                # Sample the existing native truss alone with unit diameter
                # and no wall offset so it returns centerline distance.
                truss = replace(p, material_2="Gyroid", material_3="", third_ratio=0.,
                                fixed_blend=True, blend_ratio=0., diameter=1., match_density=True,
                                variant="Normal", target=.3)
                value = sample_morph_grid([c.ravel() for c in coords], truss)[0]
                gradient = None
            else:
                value, gradient = material_field(name, k2 if index == 2 else k, index)
            if name in POROUS_MORPH:
                scale = scale + weight
            elif gradient is None:
                # The solver subtracts half the trial thickness after blending.
                if not p.match_density:
                    value = value + (p.thickness - p.diameter) / 2
                scale = scale + weight * (p.diameter if p.match_density else 1.)
            else:
                norm = np.sqrt(sum(item * item for item in gradient))
                value = np.abs(value) / np.maximum(norm, k * 1e-6)
                scale = scale + weight
            total = total + weight * value
        return total / scale, eta, phi

    g, dg = material_field(p.material_1, k, 1)
    d, dd = material_field(p.material_2, k2, 2)
    if p.variant == "Gyroid":
        return g, dg, np.zeros_like(eta), np.zeros_like(phi)
    if p.variant == "Diamond":
        return d, dd, np.ones_like(eta), np.zeros_like(phi)
    field = (1 - eta) * g + eta * d
    if not with_gradient:
        return field, None, eta, phi
    gradient = [(1 - eta) * dg[i] + eta * dd[i] for i in range(3)]
    gradient[axis] = gradient[axis] + de * (d - g)
    return field, gradient, eta, phi


def _field_gradient(name, coordinates):
    """Differentiate the catalog's analytic trigonometric fields by complex step."""
    # Common fields have exact real-valued derivatives, avoiding three complex
    # evaluations of the full grid per structure.
    if name in ("Gyroid", SCHWARZ_DIAMOND_NAME, SCHWARZ_PRIMITIVE_NAME):
        x, y, z = coordinates
        sx, sy, sz = np.sin(x), np.sin(y), np.sin(z)
        cx, cy, cz = np.cos(x), np.cos(y), np.cos(z)
        if name == "Gyroid":
            return sx * cy + sy * cz + sz * cx, [cx * cy - sz * sx,
                    -sx * sy + cy * cz, -sy * sz + cz * cx]
        if name == SCHWARZ_PRIMITIVE_NAME:
            return cx + cy + cz, [-sx, -sy, -sz]
        return sx * sy * sz + sx * cy * cz + cx * sy * cz + cx * cy * sz, [
            cx * sy * sz + cx * cy * cz - sx * sy * cz - sx * cy * sz,
            sx * cy * sz - sx * sy * cz + cx * cy * cz - cx * sy * sz,
            sx * sy * cz - sx * cy * sz - cx * sy * sz + cx * cy * cz]
    function = TPMS_FUNCTIONS[name]
    value = function(*coordinates)
    gradient = []
    for axis in range(3):
        shifted = list(coordinates)
        shifted[axis] = np.asarray(shifted[axis], dtype=np.complex128) + 1e-20j
        gradient.append(np.imag(function(*shifted)) / 1e-20)
    return value, gradient

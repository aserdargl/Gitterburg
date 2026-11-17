from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from services.advanced_porous_boundary import (
    boundary_layer_mask as _boundary_layer_mask,
    boundary_layer_pad_voxels as _boundary_layer_pad_voxels,
    boundary_mask as _boundary_mask,
)
from services.advanced_porous_domain import AdvancedPorousModel
from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_gaussian_random_field import (
    GaussianRandomFieldDependencies,
    generate_gaussian_random_field,
)
from services.advanced_porous_gaussian_random_field_constants import (
    RESOLUTION as GAUSSIAN_RANDOM_FIELD_RESOLUTION,
)
from services.advanced_porous_model_builder import (
    BinaryModelBuildDependencies,
    BinaryModelBuildInput,
    build_advanced_porous_model_from_binary,
)
from services.advanced_porous_mode_constants import (
    ADVANCED_POROUS_MODES as ADVANCED_POROUS_MODE_NAMES,
    GAUSSIAN_RANDOM_FIELD_MODE,
    REACTION_DIFFUSION_MODE,
    SPINODAL_CAHN_HILLIARD_MODE,
    STOCHASTIC_RECONSTRUCTION_MODE,
    WANG_TILE_MODE,
)
from services.advanced_porous_connectivity_constants import (
    BUILD_DIRECTIONS,
    BUILD_DIRECTION_KEY,
    CONNECTIVITY_METHOD_KEY,
    CONNECTIVITY_METHODS,
    COMPONENT_COUNT_PROFILE_KEY,
    DEFAULT_BUILD_DIRECTION,
    DEFAULT_CONNECTIVITY_METHOD,
    REMOVED_VOXELS_PROFILE_KEY,
    BRIDGE_VOXELS_PROFILE_KEY,
)
from services.advanced_porous_print_connectivity import enforce_print_connectivity
from services.advanced_porous_reaction_diffusion import (
    ReactionDiffusionDependencies,
    generate_reaction_diffusion_field,
)
from services.advanced_porous_reaction_diffusion_constants import (
    FULL_RESOLUTION as REACTION_DIFFUSION_FULL_RESOLUTION,
    PREVIEW_RESOLUTION as REACTION_DIFFUSION_PREVIEW_RESOLUTION,
)
from services.advanced_porous_resolution_profile import (
    build_advanced_porous_resolution_profile as _resolution_profile,
)
from services.advanced_porous_stochastic_reconstruction import (
    StochasticReconstructionDependencies,
    generate_stochastic_reconstruction_field,
)
from services.advanced_porous_stochastic_reconstruction_constants import (
    FULL_RESOLUTION as STOCHASTIC_RECONSTRUCTION_FULL_RESOLUTION,
    PREVIEW_RESOLUTION as STOCHASTIC_RECONSTRUCTION_PREVIEW_RESOLUTION,
)
from services.advanced_porous_spinodal import (
    SpinodalDependencies,
    generate_spinodal_cahn_hilliard_field,
)
from services.advanced_porous_spinodal_constants import (
    CH_PROGRESS_STAGE_TEMPLATE,
    CONNECTIVITY_STAGE,
    FULL_RESOLUTION as SPINODAL_FULL_RESOLUTION,
    PREVIEW_RESOLUTION as SPINODAL_PREVIEW_RESOLUTION,
)
from services.advanced_porous_wang_tile import (
    WangTileDependencies,
    generate_wang_tile_field,
)
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_fields import GenerationCancelledError
from services.worker_messages import GENERATION_CANCELLED_MESSAGE

CancelCheck = Callable[[], bool] | None
StageReporter = Callable[[str], None] | None


@dataclass(frozen=True)
class AdvancedPorousParameter:
    key: str
    label: str
    default: float | str
    unit: str = ""
    choices: tuple[str, ...] = ()


def _normalize_field(field: np.ndarray) -> np.ndarray:
    field = np.asarray(field, dtype=np.float32)
    field -= float(np.mean(field))
    std = float(np.std(field))
    if std > 1e-8:
        field /= std
    return field


def _int3(values: Any) -> tuple[int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (int(array[0]), int(array[1]), int(array[2]))


def _int6(values: Any) -> tuple[int, int, int, int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (
        int(array[0]),
        int(array[1]),
        int(array[2]),
        int(array[3]),
        int(array[4]),
        int(array[5]),
    )


def _scaled_shape(lengths: tuple[float, float, float], base_resolution: int) -> tuple[int, int, int]:
    longest = max(max(lengths), 1e-6)
    scale = max(int(base_resolution), 8) / longest
    return _int3([max(8, int(round(length * scale))) for length in lengths])


def _real_coordinate_grids(shape: tuple[int, int, int], lengths: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.linspace(0.0, lengths[0], shape[0], dtype=np.float32)
    y = np.linspace(0.0, lengths[1], shape[1], dtype=np.float32)
    z = np.linspace(0.0, lengths[2], shape[2], dtype=np.float32)
    return np.meshgrid(x, y, z, indexing="ij")


def _mesh_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if len(vertices) == 0 or len(faces) == 0:
        return 0.0
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(edge_a, edge_b)
    return float(np.sum(0.5 * np.sqrt(np.sum(cross * cross, axis=1))))


def _force_mixed_binary(binary: np.ndarray, mask: np.ndarray) -> np.ndarray:
    inside = binary[mask]
    if inside.size == 0:
        return binary
    if np.all(inside):
        coords = np.argwhere(mask)
        center = coords.mean(axis=0)
        distances = np.sum((coords - center) ** 2, axis=1)
        binary[tuple(coords[np.argmax(distances)])] = False
    elif not np.any(inside):
        coords = np.argwhere(mask)
        center = coords.mean(axis=0)
        distances = np.sum((coords - center) ** 2, axis=1)
        binary[tuple(coords[np.argmin(distances)])] = True
    return binary


def _binary_from_threshold(field: np.ndarray, mask: np.ndarray, threshold: float) -> np.ndarray:
    binary = field >= float(threshold)
    binary &= mask
    return _force_mixed_binary(binary, mask)


def _binary_from_volume_fraction(field: np.ndarray, mask: np.ndarray, volume_fraction: float) -> tuple[np.ndarray, float]:
    target = float(np.clip(volume_fraction, 0.01, 0.99))
    active = field[mask]
    threshold = float(np.quantile(active, 1.0 - target))
    return _binary_from_threshold(field, mask, threshold), threshold


def _build_model_from_binary(
    binary: np.ndarray,
    values: dict[str, Any],
    title: str,
    description: str,
    visualization_field: np.ndarray | None,
    visualization_label: str,
    profile: dict[str, float],
) -> AdvancedPorousModel:
    return build_advanced_porous_model_from_binary(
        _binary_model_input(binary, values, title, description, visualization_field, visualization_label, profile),
        _binary_model_dependencies(),
    )


def _binary_model_input(
    binary: np.ndarray,
    values: dict[str, Any],
    title: str,
    description: str,
    visualization_field: np.ndarray | None,
    visualization_label: str,
    profile: dict[str, float],
) -> BinaryModelBuildInput:
    return BinaryModelBuildInput(binary, values, title, description, visualization_field, visualization_label, profile)


def _binary_model_dependencies() -> BinaryModelBuildDependencies:
    return BinaryModelBuildDependencies(
        boundary_layer_pad_voxels=_boundary_layer_pad_voxels,
        boundary_layer_mask=_boundary_layer_mask,
        boundary_mask=_boundary_mask,
        force_mixed_binary=_force_mixed_binary,
        int3=_int3,
        mesh_area=_mesh_area,
        real_coordinate_grids=_real_coordinate_grids,
        resolution_profile=_resolution_profile,
    )


class AdvancedPorousGenerator(ABC):
    key: str = ""
    display_name: str = ""
    summary: str = ""
    preview_hint: str = ""

    @abstractmethod
    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        raise NotImplementedError

    @abstractmethod
    def generate(
        self,
        values: dict[str, Any],
        cancel_check: CancelCheck = None,
        stage_reporter: StageReporter = None,
    ) -> AdvancedPorousModel:
        raise NotImplementedError

    def build_placeholder_model(self, values: dict[str, Any], description: str) -> AdvancedPorousModel:
        lengths = (
            max(float(values.get("length", 10.0)), 1e-3),
            max(float(values.get("width", 10.0)), 1e-3),
            max(float(values.get("height", 10.0)), 1e-3),
        )
        shape = _scaled_shape(lengths, 18)
        field = np.ones(shape, dtype=np.float32)
        binary, _ = _binary_from_volume_fraction(field, np.ones(shape, dtype=bool), float(values.get("density", 30.0)) / 100.0)
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            description,
            visualization_field=field,
            visualization_label="Placeholder Field",
            profile={"field": 0.0, "total": 0.0},
        )

    def _preview_mode(self, values: dict[str, Any]) -> bool:
        return bool(values.get("_preview", False))

    def _base_resolution(self, values: dict[str, Any], default_value: int) -> int:
        if "grid_size" in values:
            return max(int(round(values["grid_size"])), 8)
        spacing = normalized_mesh_spacing(values.get("mesh", 1.0 / default_value))
        length = max(float(values.get("length", 1.0)), float(values.get("width", 1.0)), float(values.get("height", 1.0)))
        return max(default_value, int(round(length / max(spacing, 1e-9))))


class GaussianRandomFieldGenerator(AdvancedPorousGenerator):
    key = GAUSSIAN_RANDOM_FIELD_MODE
    display_name = "Gaussian Random Field"
    summary = "Correlated random-field porous generator scaffold."
    preview_hint = "Preview uses a placeholder block until the GRF solver is implemented."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 28, "vox"),
            AdvancedPorousParameter("correlation_length", "Correlation Length", 1.5, "vox"),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("threshold", "Threshold", 0.0, ""),
        )

    def generate(
        self, values: dict[str, Any], _cancel_check: CancelCheck = None,
        _stage_reporter: StageReporter = None,
    ) -> AdvancedPorousModel:
        from services.bounded_porous_generation import maybe_generate_bounded_porous

        bounded = maybe_generate_bounded_porous(self, values, _cancel_check, _stage_reporter)
        if bounded is not None:
            return bounded
        base_resolution = self._base_resolution(values, GAUSSIAN_RANDOM_FIELD_RESOLUTION)
        field = generate_gaussian_random_field(values, base_resolution, _gaussian_random_field_dependencies())
        return _build_model_from_binary(
            field.binary,
            values,
            self.display_name,
            field.description,
            visualization_field=field.visualization_field,
            visualization_label=field.visualization_label,
            profile=field.profile,
        )


def _gaussian_random_field_dependencies() -> GaussianRandomFieldDependencies:
    return GaussianRandomFieldDependencies(
        scaled_shape=_scaled_shape,
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_boundary_mask,
        normalize_field=_normalize_field,
        binary_from_threshold=_binary_from_threshold,
        smooth_field=_smooth_field,
    )


class ReactionDiffusionGenerator(AdvancedPorousGenerator):
    key = REACTION_DIFFUSION_MODE
    display_name = "Reaction-Diffusion"
    summary = "Gray-Scott style 3D reaction-diffusion porous generator."
    preview_hint = "Preview colors the mesh with an intermediate V-field snapshot."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 28, "vox"),
            AdvancedPorousParameter("du", "Diffusion U", 0.16, ""),
            AdvancedPorousParameter("dv", "Diffusion V", 0.08, ""),
            AdvancedPorousParameter("feed_rate", "Feed", 0.0367, ""),
            AdvancedPorousParameter("kill_rate", "Kill", 0.0649, ""),
            AdvancedPorousParameter("time_step", "Time Step", 1.0, ""),
            AdvancedPorousParameter("iteration_count", "Iterations", 90, ""),
            AdvancedPorousParameter("initial_noise", "Initial Noise", 0.03, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("threshold", "Threshold", 0.0, ""),
        )

    def generate(
        self, values: dict[str, Any], _cancel_check: CancelCheck = None,
        _stage_reporter: StageReporter = None,
    ) -> AdvancedPorousModel:
        from services.bounded_porous_generation import maybe_generate_bounded_porous

        bounded = maybe_generate_bounded_porous(self, values, _cancel_check, _stage_reporter)
        if bounded is not None:
            return bounded
        preview = self._preview_mode(values)
        default_resolution = _reaction_diffusion_default_resolution(preview)
        base_resolution = self._base_resolution(values, default_resolution)
        field = _reaction_diffusion_field(values, preview, base_resolution)
        return _reaction_diffusion_model(field, values, self.display_name)


def _reaction_diffusion_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
) -> AdvancedPorousBinaryField:
    return generate_reaction_diffusion_field(values, preview, base_resolution, _reaction_diffusion_dependencies())


def _reaction_diffusion_model(
    field: AdvancedPorousBinaryField,
    values: dict[str, Any],
    display_name: str,
) -> AdvancedPorousModel:
    return _build_model_from_binary(
        field.binary,
        values,
        display_name,
        field.description,
        visualization_field=field.visualization_field,
        visualization_label=field.visualization_label,
        profile=field.profile,
    )


def _reaction_diffusion_default_resolution(preview: bool) -> int:
    return REACTION_DIFFUSION_PREVIEW_RESOLUTION if preview else REACTION_DIFFUSION_FULL_RESOLUTION


def _reaction_diffusion_dependencies() -> ReactionDiffusionDependencies:
    return ReactionDiffusionDependencies(
        scaled_shape=_scaled_shape,
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_boundary_mask,
        normalize_field=_normalize_field,
        binary_from_threshold=_binary_from_threshold,
    )


class WangTileGenerator(AdvancedPorousGenerator):
    key = WANG_TILE_MODE
    display_name = "Wang Tile"
    summary = "Stochastic tile-assembly based porous generator."
    preview_hint = "Preview colors the mesh with the assembled tile occupancy field."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("tile_size", "Tile Size", 6, "vox"),
            AdvancedPorousParameter("grid_tile_count", "Grid Tile Count", 4, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("porosity_bias", "Porosity Bias", 0.0, ""),
        )

    def generate(
        self, values: dict[str, Any], _cancel_check: CancelCheck = None,
        _stage_reporter: StageReporter = None,
    ) -> AdvancedPorousModel:
        from services.bounded_porous_generation import maybe_generate_bounded_porous

        bounded = maybe_generate_bounded_porous(self, values, _cancel_check, _stage_reporter)
        if bounded is not None:
            return bounded
        preview = self._preview_mode(values)
        field = generate_wang_tile_field(values, preview, _wang_tile_dependencies())
        return _build_model_from_binary(
            field.binary,
            values,
            self.display_name,
            field.description,
            visualization_field=field.visualization_field,
            visualization_label=field.visualization_label,
            profile=field.profile,
        )


def _wang_tile_dependencies() -> WangTileDependencies:
    return WangTileDependencies(
        int6=_int6,
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_boundary_mask,
        normalize_field=_normalize_field,
        binary_from_volume_fraction=_binary_from_volume_fraction,
        smooth_field=_smooth_field,
    )


def _smooth_field(field: np.ndarray, sigma: float, mode: str) -> np.ndarray:
    from scipy.ndimage import gaussian_filter

    return gaussian_filter(field, sigma=sigma, mode="nearest" if mode == "nearest" else "wrap")


class StochasticReconstructionGenerator(AdvancedPorousGenerator):
    key = STOCHASTIC_RECONSTRUCTION_MODE
    display_name = "Stochastic Reconstruction"
    summary = "Iterative stochastic binary-volume reconstruction prototype."
    preview_hint = "Preview colors the mesh with a smoothed reconstruction field."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 24, "vox"),
            AdvancedPorousParameter("target_porosity", "Target Porosity", 70, "%"),
            AdvancedPorousParameter("target_pore_size", "Target Pore Size", 3.0, "vox"),
            AdvancedPorousParameter("iteration_count", "Iterations", 60, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
        )

    def generate(
        self, values: dict[str, Any], _cancel_check: CancelCheck = None,
        _stage_reporter: StageReporter = None,
    ) -> AdvancedPorousModel:
        from services.bounded_porous_generation import maybe_generate_bounded_porous

        bounded = maybe_generate_bounded_porous(self, values, _cancel_check, _stage_reporter)
        if bounded is not None:
            return bounded
        preview = self._preview_mode(values)
        default_resolution = _stochastic_reconstruction_default_resolution(preview)
        base_resolution = self._base_resolution(values, default_resolution)
        field = _stochastic_reconstruction_field(values, preview, base_resolution)
        return _build_model_from_binary(
            field.binary,
            values,
            self.display_name,
            field.description,
            visualization_field=field.visualization_field,
            visualization_label=field.visualization_label,
            profile=field.profile,
        )


def _stochastic_reconstruction_default_resolution(preview: bool) -> int:
    return STOCHASTIC_RECONSTRUCTION_PREVIEW_RESOLUTION if preview else STOCHASTIC_RECONSTRUCTION_FULL_RESOLUTION


def _stochastic_reconstruction_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
) -> AdvancedPorousBinaryField:
    return generate_stochastic_reconstruction_field(
        values,
        preview,
        base_resolution,
        _stochastic_reconstruction_dependencies(),
    )


def _stochastic_reconstruction_dependencies() -> StochasticReconstructionDependencies:
    return StochasticReconstructionDependencies(
        scaled_shape=_scaled_shape,
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_boundary_mask,
        force_mixed_binary=_force_mixed_binary,
        smooth_field=_smooth_field,
    )


class SpinodalCahnHilliardGenerator(AdvancedPorousGenerator):
    key = SPINODAL_CAHN_HILLIARD_MODE
    display_name = "Spinodal / Cahn-Hilliard"
    summary = "Mass-conserving periodic 3D phase-field separation for bicontinuous porous geometry."
    preview_hint = "The periodic bulk field is cropped by the selected sample boundary."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 26, "vox"),
            AdvancedPorousParameter("mobility", "Mobility", 1.0, ""),
            AdvancedPorousParameter("epsilon", "Epsilon", 0.5, "vox"),
            AdvancedPorousParameter("time_step", "dt", 1.0, ""),
            AdvancedPorousParameter("iteration_count", "Iterations", 200, ""),
            AdvancedPorousParameter("initial_noise", "Initial Noise", 0.05, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter(
                CONNECTIVITY_METHOD_KEY,
                "Connectivity",
                DEFAULT_CONNECTIVITY_METHOD,
                choices=CONNECTIVITY_METHODS,
            ),
            AdvancedPorousParameter(
                BUILD_DIRECTION_KEY,
                "Build Direction",
                DEFAULT_BUILD_DIRECTION,
                choices=BUILD_DIRECTIONS,
            ),
        )

    def generate(
        self, values: dict[str, Any], cancel_check: CancelCheck = None,
        stage_reporter: StageReporter = None,
    ) -> AdvancedPorousModel:
        """Generate a connected Spinodal model with cancellable progress."""
        from services.bounded_porous_generation import maybe_generate_bounded_porous

        bounded = maybe_generate_bounded_porous(self, values, cancel_check, stage_reporter)
        if bounded is not None:
            return bounded
        preview = self._preview_mode(values)
        base_resolution = self._spinodal_resolution(values, preview)
        progress = _spinodal_progress_callback(stage_reporter)
        cancellation = _spinodal_cancellation_probe(cancel_check)
        field = _spinodal_field(values, preview, base_resolution, progress, cancellation)
        if stage_reporter is not None:
            stage_reporter(CONNECTIVITY_STAGE)
        field = _printable_spinodal_field(field, values)
        return _spinodal_model(field, values, self.display_name)

    def _spinodal_resolution(self, values: dict[str, Any], preview: bool) -> int:
        default_resolution = _spinodal_default_resolution(preview)
        requested = self._base_resolution(values, default_resolution)
        return min(requested, SPINODAL_PREVIEW_RESOLUTION) if preview else requested


def _spinodal_default_resolution(preview: bool) -> int:
    return SPINODAL_PREVIEW_RESOLUTION if preview else SPINODAL_FULL_RESOLUTION


def _spinodal_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
    progress_callback: Callable[[int, int], None] | None,
    cancellation_probe: Callable[[], None] | None,
) -> AdvancedPorousBinaryField:
    return generate_spinodal_cahn_hilliard_field(
        values, preview, base_resolution, _spinodal_dependencies(),
        progress_callback, cancellation_probe,
    )


def _spinodal_model(
    field: AdvancedPorousBinaryField,
    values: dict[str, Any],
    display_name: str,
) -> AdvancedPorousModel:
    return _build_model_from_binary(
        field.binary, values, display_name, field.description,
        visualization_field=field.visualization_field,
        visualization_label=field.visualization_label,
        profile=field.profile,
    )


def _spinodal_progress_callback(stage_reporter: StageReporter):
    if stage_reporter is None:
        return None
    return lambda step, total: stage_reporter(CH_PROGRESS_STAGE_TEMPLATE.format(step=step, total=total))


def _spinodal_cancellation_probe(cancel_check: CancelCheck):
    if cancel_check is None:
        return None

    def probe() -> None:
        if cancel_check():
            raise GenerationCancelledError(GENERATION_CANCELLED_MESSAGE)

    return probe


def _printable_spinodal_field(
    field: AdvancedPorousBinaryField,
    values: dict[str, Any],
) -> AdvancedPorousBinaryField:
    method = str(values.get(CONNECTIVITY_METHOD_KEY, DEFAULT_CONNECTIVITY_METHOD))
    direction = str(values.get(BUILD_DIRECTION_KEY, DEFAULT_BUILD_DIRECTION))
    result = enforce_print_connectivity(field.binary, method, direction)
    description = f"{field.description} | {method} | Build={direction}"
    profile = {
        **field.profile,
        COMPONENT_COUNT_PROFILE_KEY: float(result.component_count),
        REMOVED_VOXELS_PROFILE_KEY: float(result.removed_voxels),
        BRIDGE_VOXELS_PROFILE_KEY: float(result.bridge_voxels),
    }
    return AdvancedPorousBinaryField(result.binary, field.visualization_field, field.visualization_label, description, profile)


def _spinodal_dependencies() -> SpinodalDependencies:
    return SpinodalDependencies(
        scaled_shape=_scaled_shape,
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_boundary_mask,
        binary_from_volume_fraction=_binary_from_volume_fraction,
    )


ADVANCED_POROUS_GENERATORS: dict[str, AdvancedPorousGenerator] = {
    generator.key: generator
    for generator in (
        GaussianRandomFieldGenerator(),
        ReactionDiffusionGenerator(),
        WangTileGenerator(),
        StochasticReconstructionGenerator(),
        SpinodalCahnHilliardGenerator(),
    )
}
ADVANCED_POROUS_MODES = ADVANCED_POROUS_MODE_NAMES

def get_advanced_porous_generator(mode: str) -> AdvancedPorousGenerator:
    try:
        return ADVANCED_POROUS_GENERATORS[mode]
    except KeyError as exc:
        raise ValueError(f"Unknown advanced porous generator: {mode}") from exc

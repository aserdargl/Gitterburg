from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from services.merge_methods import BaseMergeMethod, merge_method_by_display_name
from services.model_entities import GeneratedModel
from services.region_project_domain import RegionProject, TransitionRecipe
from services.region_project_fields import (
    _contact_axis,
    _penetrate_model_vertices,
    _penetrating_region_selection,
)
from services.region_project_repository import normalize_merge_method_name


@dataclass(frozen=True)
class _ContactModels:
    left: GeneratedModel
    right: GeneratedModel


@dataclass(frozen=True)
class _PenetrationPlan:
    axis: np.ndarray
    method_key: str
    params: dict
    selection: str
    tolerance: float


def apply_contact_penetrations(project: RegionProject, region_models: dict[str, GeneratedModel]) -> None:
    """Apply contact-side penetration offsets for every configured transition."""
    for transition in project.transitions:
        _apply_transition_penetration(transition, region_models)


def _apply_transition_penetration(transition: TransitionRecipe, region_models: dict[str, GeneratedModel]) -> None:
    tolerance = _positive_contact_tolerance(transition)
    models = _contact_models(transition, region_models)
    if tolerance <= 0.0 or models is None:
        return
    plan = _penetration_plan(transition, models, tolerance)
    if plan is not None:
        _apply_penetration_plan(models, plan)


def _positive_contact_tolerance(transition: TransitionRecipe) -> float:
    return max(float(getattr(transition, "contact_tolerance", 0.0) or 0.0), 0.0)


def _contact_models(
    transition: TransitionRecipe,
    region_models: dict[str, GeneratedModel],
) -> _ContactModels | None:
    left_model = region_models.get(transition.left)
    right_model = region_models.get(transition.right)
    if left_model is None or right_model is None:
        return None
    return _ContactModels(left_model, right_model)


def _penetration_plan(
    transition: TransitionRecipe,
    models: _ContactModels,
    tolerance: float,
) -> _PenetrationPlan | None:
    axis = _contact_axis(models.left, models.right)
    if axis is None:
        return None
    method = merge_method_by_display_name(normalize_merge_method_name(transition.method))
    return _PenetrationPlan(axis, method.key, _merged_method_params(method, transition), _selection(transition, models), tolerance)


def _merged_method_params(method: BaseMergeMethod, transition: TransitionRecipe) -> dict:
    params = method.default_parameters()
    params.update(getattr(transition, "parameters", {}) or {})
    return params


def _selection(transition: TransitionRecipe, models: _ContactModels) -> str:
    return _penetrating_region_selection(transition, models.left, models.right)


def _apply_penetration_plan(models: _ContactModels, plan: _PenetrationPlan) -> None:
    if plan.selection in {"left", "both"}:
        _penetrate_contact_side(models.left, plan, positive_side=True)
    if plan.selection in {"right", "both"}:
        _penetrate_contact_side(models.right, plan, positive_side=False)


def _penetrate_contact_side(model: GeneratedModel, plan: _PenetrationPlan, *, positive_side: bool) -> None:
    _penetrate_model_vertices(
        model,
        plan.axis,
        plan.tolerance,
        plan.method_key,
        plan.params,
        positive_side=positive_side,
    )

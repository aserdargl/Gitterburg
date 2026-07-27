from __future__ import annotations

from services.merge_methods.base_merge_method import MergeMethodParameter


COMPACT_PARAMETER_LABELS = {
    "blend_width": "Blend W.",
    "center_shift": "T.Center S.",
    "profile_power": "S.Profile",
    "smoothness": "Smooth",
    "blend_strength": "Strength",
    "grading_width": "Grade W.",
    "start_scale": "Start Th.",
    "end_scale": "End Th.",
    "center_x": "Center X",
    "center_y": "Center Y",
    "center_z": "Center Z",
    "sigma": "Sigma",
    "strength": "Strength",
    "smoothing_k": "S. Fact.",
    "gradient_floor": "Grad Floor",
    "operator_type": "Operator",
    "sharpness": "Sharp.",
    "boundary_emphasis": "B.Emph.",
    "partition_center": "Part C.",
    "transition_width": "Trans W.",
    "invert_mask": "Invert",
    "frequency": "Freq.",
    "phase": "Phase",
    "amplitude": "Amp.",
    "anisotropy_x": "Aniso X",
    "anisotropy_y": "Aniso Y",
    "anisotropy_z": "Aniso Z",
}

EQUATION_SYMBOLS = {
    "blend_width": "W -> w",
    "center_shift": "s",
    "profile_power": "p",
    "smoothness": "k",
    "blend_strength": "alpha",
    "grading_width": "Wg -> w",
    "start_scale": "T1",
    "end_scale": "T2",
    "center_x": "cx",
    "center_y": "cy",
    "center_z": "cz",
    "sigma": "sigma",
    "strength": "A",
    "smoothing_k": "k",
    "gradient_floor": "eps",
    "operator_type": "op",
    "sharpness": "p",
    "boundary_emphasis": "lambda",
    "partition_center": "c",
    "transition_width": "Wm",
    "invert_mask": "inv",
    "frequency": "f",
    "phase": "phi",
    "amplitude": "A",
    "anisotropy_x": "ax",
    "anisotropy_y": "ay",
    "anisotropy_z": "az",
}

PARAMETER_DETAILS = {
    "blend_width": "W is the normalized transition-band width; it does not equal the instantaneous blend weight w. The solver computes w from position t inside this band.",
    "center_shift": "s shifts the transition center along the selected merge axis. Negative values move the blend toward F1; positive values move it toward F2.",
    "profile_power": "p reshapes the smoothstep coordinate before weighting. Higher values bias where the smooth transition changes fastest.",
    "smoothness": "k controls the softness of a Boolean-style interface; larger values make the contact blend less sharp.",
    "blend_strength": "alpha scales the total blend influence before clamping the final weight.",
    "grading_width": "Wg is the normalized corridor over which the threshold scale changes and the shared weight w is computed.",
    "start_scale": "T1 scales the left-side threshold at the start of a threshold-grading transition.",
    "end_scale": "T2 scales the right-side threshold at the end of a threshold-grading transition.",
    "center_x": "cx is the normalized X coordinate of a local Gaussian transition center.",
    "center_y": "cy is the normalized Y coordinate of a local Gaussian transition center.",
    "center_z": "cz is the normalized Z coordinate of a local Gaussian transition center.",
    "sigma": "sigma sets Gaussian spread; larger values make the local transition affect a wider neighborhood.",
    "strength": "A scales how strongly Gaussian influence widens the local transition corridor.",
    "smoothing_k": "k is the smooth-min radius that softens the signed-field Boolean union.",
    "gradient_floor": "eps prevents division by near-zero field gradients during pseudo-distance normalization.",
    "operator_type": "op selects which R-function operator is evaluated, such as union or intersection.",
    "sharpness": "p controls the R-function norm exponent; larger values preserve a sharper implicit boundary.",
    "boundary_emphasis": "lambda blends from the exact min/max operator at 0 to the smooth R-function at 1.",
    "partition_center": "c sets the normalized spatial partition center used to switch between S1 and S2.",
    "transition_width": "Wm controls the mask width around the partition center.",
    "invert_mask": "inv flips which side of the partition receives the second field.",
    "frequency": "f sets the number of oscillations inside the periodic merge corridor.",
    "phase": "phi offsets the periodic oscillation phase.",
    "amplitude": "A controls how strongly the periodic oscillation modulates the base envelope.",
    "anisotropy_x": "ax scales Gaussian falloff along X; larger values stretch the local influence in X.",
    "anisotropy_y": "ay scales Gaussian falloff along Y; larger values stretch the local influence in Y.",
    "anisotropy_z": "az scales Gaussian falloff along Z; larger values stretch the local influence in Z.",
}

PARAMETER_EQUATIONS = {
    "blend_width": "t = clamp((x - (x0 + s - W/2)) / W, 0, 1); w is computed from t.",
    "center_shift": "x_center = x0 + s.",
    "profile_power": "w = smootherstep(t^(1/p)).",
    "smoothness": "soft Boolean radius = k.",
    "blend_strength": "w = clamp(alpha * w_base, 0, 1).",
    "grading_width": "w = smoothstep(clamp((x - (x0 - Wg/2)) / Wg, 0, 1)).",
    "start_scale": "T_start = T1 * T_left.",
    "end_scale": "T_end = T2 * T_right.",
    "center_x": "c = (cx, cy, cz).",
    "center_y": "c = (cx, cy, cz).",
    "center_z": "c = (cx, cy, cz).",
    "sigma": "G(x) = exp(-||x-c||^2 / (2*sigma^2)).",
    "strength": "W(x) = W_min + clamp(A*G(x), 0, 1)*(W-W_min).",
    "smoothing_k": "h = clamp(0.5 + 0.5*(b-a)/k, 0, 1).",
    "gradient_floor": "d_i = s_i / max(|grad s_i|, eps).",
    "operator_type": "R_op is selected by op.",
    "sharpness": "R(a,b) uses (|a|^p + |b|^p)^(1/p).",
    "boundary_emphasis": "R_lambda = (1-lambda)*B_exact + lambda*R_smooth.",
    "partition_center": "mask center = c.",
    "transition_width": "w = smoothstep(clamp((x - (c - Wm/2)) / Wm, 0, 1)).",
    "invert_mask": "if inv then w' = 1 - w.",
    "frequency": "oscillation = sin(2*pi*f*t + phi).",
    "phase": "oscillation = sin(2*pi*f*t + phi).",
    "amplitude": "w = clamp(e + A*e*(1-e)*oscillation, 0, 1).",
    "anisotropy_x": "dx = (x-cx)/ax.",
    "anisotropy_y": "dy = (y-cy)/ay.",
    "anisotropy_z": "dz = (z-cz)/az.",
}


def compact_merge_parameter_label(key: str, fallback: str) -> str:
    """Return the shared compact label for merge parameter controls."""
    return COMPACT_PARAMETER_LABELS.get(key, fallback)


def merge_parameter_equation_symbol(parameter: MergeMethodParameter) -> str:
    """Return the equation symbol shown below a merge parameter input."""
    return EQUATION_SYMBOLS.get(parameter.key, parameter.unit)


def merge_parameter_detail(parameter: MergeMethodParameter) -> str:
    """Return the shared explanatory text for a merge parameter."""
    return PARAMETER_DETAILS.get(parameter.key, parameter.tooltip)


def merge_parameter_equation(parameter: MergeMethodParameter) -> str:
    """Return the parameter-level equation used in Definitions and Equations."""
    return PARAMETER_EQUATIONS.get(parameter.key, "")


def merge_parameter_symbol_caption(parameter: MergeMethodParameter) -> str:
    """Return a compact symbol caption for academic method definitions."""
    symbol = merge_parameter_equation_symbol(parameter)
    return f"{symbol}: " if symbol else ""


def merge_parameter_definition_line(parameter: MergeMethodParameter, value: object) -> str:
    """Return one detailed parameter line for Definitions and Equations."""
    unit = f" {parameter.unit}" if parameter.unit else ""
    caption = merge_parameter_symbol_caption(parameter)
    detail = merge_parameter_detail(parameter)
    equation = merge_parameter_equation(parameter)
    suffix = f"{caption}{detail}".strip()
    if equation:
        suffix = f"{suffix} Equation: {equation}".strip()
    return f"- {parameter.label} ({parameter.key}) = {value}{unit}. {suffix}".rstrip()

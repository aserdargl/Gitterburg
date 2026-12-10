"""Stable navigation identifiers for printing."""

FDM_MAIN_TAB = ("fdm", "FDM")
SLA_MAIN_TAB = ("sla", "SLA")
FDM_MODEL_WORKFLOW = "fdm-model"
FDM_GCODE_WORKFLOW = "fdm-gcode"
TAB_BY_MODE = {mode: tab for tab, mode in (FDM_MAIN_TAB, SLA_MAIN_TAB)}

NON_GENERATIVE_MODES = frozenset(TAB_BY_MODE)
PLACEHOLDER_MODES = frozenset({'FDM'})

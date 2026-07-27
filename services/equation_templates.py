from __future__ import annotations

from dataclasses import dataclass

IMPLICIT_EQUATION_TYPE = "Implicit"
RBF_EQUATION_TYPE = "RBF"
PARAMETRIC_EQUATION_TYPE = "Parametric"
DISCRETE_EQUATION_TYPE = "Discrete"


@dataclass(frozen=True)
class EquationTemplate:
    """Ready-to-use example for an Equation representation type."""

    name: str
    body: str


EQUATION_TEMPLATES: dict[str, tuple[EquationTemplate, ...]] = {
    IMPLICIT_EQUATION_TYPE: (
        EquationTemplate("Gyroid", "sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X)"),
        EquationTemplate("S. Primitive", "cos(X) + cos(Y) + cos(Z)"),
        EquationTemplate("S. Diamond Surface", "cos(X)*cos(Y)*cos(Z) - sin(X)*sin(Y)*sin(Z)"),
        EquationTemplate("S. Diamond", "sin(X)*sin(Y)*sin(Z) + sin(X)*cos(Y)*cos(Z) + cos(X)*sin(Y)*cos(Z) + cos(X)*cos(Y)*sin(Z)"),
    ),
    RBF_EQUATION_TYPE: (
        EquationTemplate("Symmetric Gaussian RBF", "Gaussian RBF centers: +/-X, +/-Y, +/-Z, center negative weight"),
        EquationTemplate("Soft Blob RBF", "Increase sigma for softer connected lobes; lower level for larger surface"),
    ),
    PARAMETRIC_EQUATION_TYPE: (
        EquationTemplate("Enneper Patch", "X=u-u^3/3+u*v^2; Y=v-v^3/3+v*u^2; Z=u^2-v^2"),
        EquationTemplate("Weierstrass Enneper", "X=u-u^3/3+u*v^2; Y=v-v^3/3+v*u^2; Z=u^2-v^2"),
    ),
    DISCRETE_EQUATION_TYPE: (
        EquationTemplate("Imported Mesh", "Use STL/OBJ/PLY mesh or point cloud as the surface representation"),
        EquationTemplate("Marching Cubes Mesh", "Use a precomputed triangle mesh generated from a scalar field"),
    ),
}


def templates_for_equation_type(equation_type: str) -> tuple[EquationTemplate, ...]:
    """Return templates registered for an Equation representation type."""
    return EQUATION_TEMPLATES.get(equation_type, EQUATION_TEMPLATES[IMPLICIT_EQUATION_TYPE])


def template_body(equation_type: str, name: str) -> str:
    """Return a template body by representation type and template name."""
    for template in templates_for_equation_type(equation_type):
        if template.name == name:
            return template.body
    return templates_for_equation_type(equation_type)[0].body

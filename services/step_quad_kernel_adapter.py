"""Convert native CAD failures into Result at the geometry-kernel boundary."""

from OCP.Standard import Standard_Failure

from services.result import Result
from services.step_quad_shell import build_quad_step_shell
from services.step_quad_validation import validated_quad_shape


def try_quad_shape(mesh, plan, progress, solid_builder) -> Result[object]:
    """Contain native CAD exceptions; cancellation remains with the isolated worker."""
    try:
        shell = build_quad_step_shell(mesh.vertices, plan, progress)
        shape = solid_builder(shell) if mesh.is_watertight else shell
        return validated_quad_shape(shape, mesh)
    except (Standard_Failure, ValueError, RuntimeError) as error:
        return Result.fail(f"Quad CAD construction failed: {error}")


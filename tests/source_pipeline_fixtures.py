"""Small real generation pipelines for testing orchestration boundaries."""

from unittest.mock import patch


def model_values():
    """Use a bounded grid with a nonempty TPMS surface."""
    return dict(length=4.0, width=4.0, height=4.0, cell=2.0,
                density=30.0, mesh=9, tpms="Gyroid", boundary="Cuboid")


def model_stage_call(stage, module="services.model_service"):
    """Spy on a real stage while generating a small complete model."""
    from importlib import import_module
    from services.model_service import generate_model

    owner = import_module(module)
    original = getattr(owner, stage)
    with patch.object(owner, stage, wraps=original) as spy:
        model = generate_model("Normal", model_values(), mesh_pts_override=9)
    spy.assert_called_once()
    assert model.faces.size > 0
    return model, spy.call_args


def region_assembly_call(stage, project, models):
    """Drive orchestration without file imports or contact remeshing."""
    from services import region_project_generation as generation

    interphases = []
    expected = object()
    with (
        patch.object(generation, "generate_contact_interphases", return_value=interphases) as contacts,
        patch.object(generation, "merge_contact_region_models", return_value=None),
        patch.object(generation, "apply_contact_penetrations") as penetrate,
        patch.object(generation, "assemble_region_project_model", return_value=expected) as assemble,
    ):
        actual = generation._assemble_region_project_model(project, next(iter(models.values())), models, preview=True)
    contacts.assert_called_once_with(project, models, preview=True)
    penetrate.assert_called_once_with(project, models)
    assemble.assert_called_once_with(project, models, interphases)
    assert actual is expected
    return {"generate_contact_interphases": contacts, "apply_contact_penetrations": penetrate,
            "assemble_region_project_model": assemble}[stage].call_args

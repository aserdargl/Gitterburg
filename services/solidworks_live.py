from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


SW_DOC_PART = 1
SW_OPEN_DOC_OPTIONS_SILENT = 1
SW_SAVE_AS_CURRENT_VERSION = 0
SW_SAVE_AS_OPTIONS_SILENT = 1
SW_REBUILD_ACTIVE_DOC = 1
SW_IMPORT_STL_SURFACE = 1
SW_IMPORT_STL_SOLID = 2
SW_IMPORT_STL_MODEL_TYPE_PREF = 208
SW_IMPORT_SOLID_SURFACE_PREF = 161
SW_INSERT_PART_IMPORT_SOLIDS = 1
SW_INSERT_PART_IMPORT_SURFACES = 2


@dataclass(frozen=True)
class SolidWorksLiveContext:
    doc_path: str
    doc_title: str
    body_ids: tuple[str, ...]
    selected_box: tuple[float, ...] = ()
    temp_dir: str = ""


def context_from_project_data(data: dict[str, Any] | None) -> SolidWorksLiveContext | None:
    if not isinstance(data, dict):
        return None
    doc_path = str(data.get("doc_path") or "")
    doc_title = str(data.get("doc_title") or "")
    if not doc_path and not doc_title:
        return None
    return SolidWorksLiveContext(
        doc_path=doc_path,
        doc_title=doc_title,
        body_ids=tuple(str(value) for value in data.get("body_ids", []) if str(value).strip()),
        selected_box=tuple(float(value) for value in data.get("selected_box", []) if str(value).strip()),
        temp_dir=str(data.get("temp_dir") or ""),
    )


def insert_preview(stl_path: str, context: SolidWorksLiveContext) -> None:
    _log(f"insert_preview START stl={stl_path}")
    try:
        _insert_stl(
            stl_path=stl_path,
            context=context,
            feature_name="ALD_PREVIEW",
            delete_original=False,
            clear_preview=True,
        )
        _log("insert_preview OK")
    except Exception as exc:
        _log(f"insert_preview FAILED: {exc}")
        raise


def insert_final(stl_path: str, context: SolidWorksLiveContext) -> None:
    _log(f"insert_final START stl={stl_path}")
    try:
        _insert_stl(
            stl_path=stl_path,
            context=context,
            feature_name="ALD_FINAL",
            delete_original=True,
            clear_preview=True,
        )
        _log("insert_final OK")
    except Exception as exc:
        _log(f"insert_final FAILED: {exc}")
        raise


def clear_preview(context: SolidWorksLiveContext) -> None:
    _log("clear_preview START")
    try:
        sw_app, model = _activate_document(context)
        _delete_features_by_prefix(model, "ALD_PREVIEW")
        try:
            model.GraphicsRedraw2()
        except Exception:
            pass
        _log("clear_preview OK")
    except Exception as exc:
        _log(f"clear_preview FAILED: {exc}")
        raise


def _insert_stl(
    stl_path: str,
    context: SolidWorksLiveContext,
    feature_name: str,
    delete_original: bool,
    clear_preview: bool,
) -> None:
    stl = Path(stl_path)
    if not stl.exists() or stl.stat().st_size <= 84:
        raise RuntimeError(f"SolidWorks import STL is missing or empty: {stl}")

    sw_app, model = _activate_document(context)
    if clear_preview:
        _log("_insert_stl delete preview")
        _delete_features_by_prefix(model, "ALD_PREVIEW")

    temp_dir = Path(context.temp_dir or stl.parent)
    temp_dir.mkdir(parents=True, exist_ok=True)
    sldprt_path = temp_dir / f"{feature_name.lower()}.sldprt"
    _log(f"_insert_stl convert stl to part: {sldprt_path}")
    _stl_to_sldprt(sw_app, str(stl), str(sldprt_path))

    sw_app, model = _activate_document(context)
    part = model
    if delete_original:
        _log("_insert_stl delete originals")
        _delete_original_bodies(model, context.body_ids)

    body_ids_before = _body_ids(model)
    opts = SW_INSERT_PART_IMPORT_SOLIDS | SW_INSERT_PART_IMPORT_SURFACES
    _log("_insert_stl InsertPart3 START")
    feature = part.InsertPart3(str(sldprt_path), opts, "Default")
    if feature is None:
        raise RuntimeError("SolidWorks InsertPart3 returned no feature.")
    try:
        feature.Name = feature_name
    except Exception:
        pass
    _log(f"_insert_stl feature={feature_name} sldprt={sldprt_path}")
    inserted_bodies = _new_bodies(model, body_ids_before)
    _log(f"_insert_stl new bodies={len(inserted_bodies)}")
    _align_inserted_bodies(sw_app, model, inserted_bodies, context.selected_box)
    try:
        model.GraphicsRedraw2()
    except Exception:
        pass


def _stl_to_sldprt(sw_app, stl_path: str, sldprt_path: str) -> None:
    import pythoncom
    import win32com.client

    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    sw_app.SetUserPreferenceToggle(SW_IMPORT_SOLID_SURFACE_PREF, True)
    sw_app.SetUserPreferenceIntegerValue(SW_IMPORT_STL_MODEL_TYPE_PREF, SW_IMPORT_STL_SURFACE)
    import_data = _get_import_file_data(sw_app, stl_path)
    _log("_stl_to_sldprt surface START")
    lattice_doc = _open_stl_as_part(sw_app, stl_path, import_data, errors, warnings)
    if lattice_doc is None:
        sw_app.SetUserPreferenceIntegerValue(SW_IMPORT_STL_MODEL_TYPE_PREF, SW_IMPORT_STL_SOLID)
        import_data = _get_import_file_data(sw_app, stl_path)
        _log("_stl_to_sldprt solid START")
        lattice_doc = _open_stl_as_part(sw_app, stl_path, import_data, errors, warnings)
    if lattice_doc is None:
        raise RuntimeError("SolidWorks could not open the generated STL.")
    try:
        saved = lattice_doc.Extension.SaveAs2(
            sldprt_path,
            SW_SAVE_AS_CURRENT_VERSION,
            SW_SAVE_AS_OPTIONS_SILENT,
            None,
            None,
            False,
            errors,
            warnings,
        )
        if not saved:
            raise RuntimeError("SolidWorks could not save generated STL as SLDPRT.")
        _log(f"_stl_to_sldprt saved={sldprt_path}")
    finally:
        try:
            sw_app.CloseDoc(lattice_doc.GetTitle())
        except Exception:
            pass


def _open_stl_as_part(sw_app, stl_path: str, import_data, errors, warnings):
    import pythoncom
    import win32com.client

    try:
        open_errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        open_warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        _log("_open_stl_as_part OpenDoc6 START")
        doc = sw_app.OpenDoc6(
            stl_path,
            SW_DOC_PART,
            SW_OPEN_DOC_OPTIONS_SILENT,
            "",
            open_errors,
            open_warnings,
        )
        if doc is not None:
            _log("_open_stl_as_part OpenDoc6 OK")
            return doc
        _log(
            "_open_stl_as_part OpenDoc6 returned NULL "
            f"errors={_variant_value(open_errors)} warnings={_variant_value(open_warnings)}"
        )
    except Exception as exc:
        _log(f"_open_stl_as_part OpenDoc6 FAILED: {exc}")

    attempts = []
    if import_data is not None:
        attempts.append(("LoadFile4 import_data", import_data))
    attempts.extend(
        [
            ("LoadFile4 None", None),
            ("LoadFile4 Empty", pythoncom.Empty),
        ]
    )
    for label, data in attempts:
        try:
            _log(f"_open_stl_as_part {label} START")
            doc = sw_app.LoadFile4(stl_path, "", data, errors)
            if doc is not None:
                _log(f"_open_stl_as_part {label} OK")
                return doc
            _log(f"_open_stl_as_part {label} returned NULL errors={_variant_value(errors)}")
        except Exception as exc:
            _log(f"_open_stl_as_part {label} FAILED: {exc}")

    return None


def _get_import_file_data(sw_app, stl_path: str):
    try:
        return sw_app.GetImportFileData(stl_path)
    except Exception as exc:
        _log(f"GetImportFileData unavailable, continuing without import data: {exc}")
        return None


def _activate_document(context: SolidWorksLiveContext):
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        sw_app = win32com.client.GetActiveObject("SldWorks.Application")
    except Exception:
        sw_app = win32com.client.Dispatch("SldWorks.Application")
    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    if context.doc_title:
        sw_app.ActivateDoc3(context.doc_title, True, SW_REBUILD_ACTIVE_DOC, errors)
    model = sw_app.ActiveDoc
    if model is None and context.doc_path:
        model = sw_app.OpenDoc6(context.doc_path, SW_DOC_PART, 0, "", errors, warnings)
    if model is None:
        raise RuntimeError("SolidWorks active part document was not found.")
    return sw_app, model


def _delete_features_by_prefix(model, prefix: str) -> None:
    try:
        feature = model.FirstFeature()
    except Exception as exc:
        _log(f"_delete_features_by_prefix FirstFeature unavailable: {exc}")
        return
    while feature is not None:
        current = feature
        try:
            feature = feature.GetNextFeature()
        except Exception:
            feature = None
        try:
            name = str(current.Name)
            if name.startswith(prefix):
                model.ClearSelection2(True)
                if current.Select2(False, 0):
                    model.Extension.DeleteSelection2(0)
        except Exception:
            continue
    model.ClearSelection2(True)


def _delete_original_bodies(model, body_ids: tuple[str, ...]) -> None:
    if not body_ids:
        return
    replace_ids = {str(value).strip().lower() for value in body_ids if str(value).strip()}
    if not replace_ids:
        return
    try:
        bodies = model.GetBodies2(0, True)
    except Exception:
        bodies = None
    if not bodies:
        return
    model.ClearSelection2(True)
    selected = 0
    for body in bodies:
        body_id = _body_id(body).lower()
        if body_id not in replace_ids:
            continue
        try:
            if body.Select2(True, 0):
                selected += 1
        except Exception:
            try:
                if body.Select(True, 0):
                    selected += 1
            except Exception:
                pass
    if selected:
        model.Extension.DeleteSelection2(0)
        _log(f"_delete_original_bodies selected={selected}")
    model.ClearSelection2(True)


def _body_ids(model) -> set[str]:
    ids: set[str] = set()
    for body in _part_bodies(model):
        body_id = _body_id(body).strip().lower()
        if body_id:
            ids.add(body_id)
    return ids


def _new_bodies(model, previous_ids: set[str]) -> list:
    bodies = []
    for body in _part_bodies(model):
        body_id = _body_id(body).strip().lower()
        if body_id and body_id not in previous_ids:
            bodies.append(body)
    return bodies


def _part_bodies(model) -> list:
    try:
        bodies = model.GetBodies2(0, True)
    except Exception:
        bodies = None
    if not bodies:
        return []
    return list(bodies)


def _body_box(body) -> tuple[float, ...] | None:
    try:
        raw = body.GetBodyBox()
    except Exception:
        return None
    if raw is None or len(raw) < 6:
        return None
    try:
        return tuple(float(raw[i]) for i in range(6))
    except Exception:
        return None


def _merge_boxes(boxes: list[tuple[float, ...]]) -> tuple[float, ...] | None:
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        min(box[2] for box in boxes),
        max(box[3] for box in boxes),
        max(box[4] for box in boxes),
        max(box[5] for box in boxes),
    )


def _bodies_box(bodies: list) -> tuple[float, ...] | None:
    return _merge_boxes([box for body in bodies if (box := _body_box(body)) is not None])


def _usable_box(box: tuple[float, ...] | None) -> bool:
    if box is None or len(box) < 6:
        return False
    extents = _box_extents(box)
    return all(value > 1e-12 for value in extents)


def _box_center(box: tuple[float, ...]) -> tuple[float, float, float]:
    return (
        (box[0] + box[3]) * 0.5,
        (box[1] + box[4]) * 0.5,
        (box[2] + box[5]) * 0.5,
    )


def _box_extents(box: tuple[float, ...]) -> tuple[float, float, float]:
    return (
        abs(box[3] - box[0]),
        abs(box[4] - box[1]),
        abs(box[5] - box[2]),
    )


def _estimate_uniform_scale(target_box: tuple[float, ...], source_box: tuple[float, ...]) -> float:
    target = _box_extents(target_box)
    source = _box_extents(source_box)
    ratios = sorted(
        target_value / source_value
        for target_value, source_value in zip(target, source)
        if source_value > 1e-12
    )
    if not ratios:
        return 1.0
    median = ratios[len(ratios) // 2]
    spread = ratios[-1] / max(ratios[0], 1e-12)
    _log(f"_align ratios={ratios} spread={spread}")
    if abs(median - 1.0) < 1e-6:
        return 1.0
    if spread <= 1.08 or median > 100.0 or median < 0.01:
        return float(median)
    _log("_align non-uniform extent mismatch; translation only")
    return 1.0


def _select_bodies(model, bodies: list) -> int:
    try:
        model.ClearSelection2(True)
    except Exception:
        pass
    selected = 0
    for body in bodies:
        try:
            if body.Select2(True, None):
                selected += 1
                continue
        except Exception:
            pass
        try:
            if body.Select(True, 0):
                selected += 1
        except Exception:
            pass
    return selected


def _align_inserted_bodies(sw_app, model, bodies: list, selected_box: tuple[float, ...]) -> None:
    if not bodies:
        _log("_align skipped: no inserted bodies")
        return
    if not _usable_box(selected_box):
        _log(f"_align skipped: invalid selected_box={selected_box}")
        return
    inserted_box = _bodies_box(bodies)
    if not _usable_box(inserted_box):
        _log("_align skipped: inserted body box unavailable")
        return
    assert inserted_box is not None
    target_center = _box_center(selected_box)
    inserted_center = _box_center(inserted_box)
    scale = _estimate_uniform_scale(selected_box, inserted_box)
    dx = target_center[0] - inserted_center[0] * scale
    dy = target_center[1] - inserted_center[1] * scale
    dz = target_center[2] - inserted_center[2] * scale
    _log(f"_align selected_box={selected_box} inserted_box={inserted_box} scale={scale} delta={(dx, dy, dz)}")

    if abs(scale - 1.0) < 1e-9:
        selected = _select_bodies(model, bodies)
        if selected:
            try:
                feature = model.FeatureManager.InsertMoveCopyBody2(
                    dx, dy, dz,
                    0.0,
                    0.0, 0.0, 0.0,
                    0.0, 0.0, 0.0,
                    False,
                    0,
                )
                _log(f"_align InsertMoveCopyBody2 selected={selected} result={feature is not None}")
                model.ClearSelection2(True)
                model.ForceRebuild3(False)
                return
            except Exception as exc:
                _log(f"_align InsertMoveCopyBody2 failed: {exc}")
                try:
                    model.ClearSelection2(True)
                except Exception:
                    pass

    try:
        math_util = sw_app.GetMathUtility()
        transform = math_util.CreateTransform(
            (
                1.0, 0.0, 0.0,
                0.0, 1.0, 0.0,
                0.0, 0.0, 1.0,
                dx, dy, dz,
                scale,
                0.0, 0.0, 0.0,
            )
        )
    except Exception as exc:
        _log(f"_align MathTransform unavailable: {exc}")
        return
    moved = 0
    for body in bodies:
        try:
            if body.ApplyTransform(transform):
                moved += 1
        except Exception as exc:
            _log(f"_align ApplyTransform body failed: {exc}")
    try:
        model.ForceRebuild3(False)
    except Exception:
        pass
    _log(f"_align ApplyTransform moved={moved}/{len(bodies)} after_box={_bodies_box(bodies)}")


def _body_id(body) -> str:
    try:
        value = body.GetSelectionId()
        if value:
            return str(value)
    except Exception:
        pass
    try:
        return str(body.Name)
    except Exception:
        return ""


def _log(message: str) -> None:
    try:
        from datetime import datetime

        log_dir = Path("C:/ALD")
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "python_live_log.txt").open("a", encoding="utf-8") as handle:
            handle.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}\n")
    except Exception:
        pass


def _variant_value(value) -> object:
    try:
        return value.value
    except Exception:
        return value

"""Keep the shared property pages independent across periodic feature trees."""

from .gui_slices import drain_slices


def capture_page(app, mode, keys):
    state = {"inputs": {k: app._serialize_widget_value(app.inputs[k])
                        for k in sorted(keys) if k in app.inputs}}
    if mode in app.twist_controls:
        state["twist_group"] = app.twist_controls[mode]["group"].isChecked()
    if mode in app.coordinate_system_selectors:
        state["system"] = app.page_builder._coordinate_system_for_mode(mode)
    if mode == "Gradient":
        state["gradient_mode"] = getattr(app, "_gradient_mode", "density")
    if mode in app.sequential_pages and app.sequential_pages[mode].structures:
        state["regions"] = app._capture_sequential_project_state(mode)
    return state


def capture_pages(tree):
    app = tree.app
    if app.current_main_tab == tree.main_tab[0]:
        for mode in tree.features:
            if mode in app.family_defaults:
                tree.pages[mode] = capture_page(app, mode, app.family_defaults[mode]["inputs"])
    return {k: v for k, v in tree.pages.items() if k in tree.features}


def apply_pages(tree):
    app = tree.app
    if tree.main_tab[0] == "porous":
        return  # Porous pages belong exclusively to this tab.
    tree.busy = True
    try:
        for mode, default in tuple(app.family_defaults.items()):
            saved = tree.pages.get(mode)
            if not saved and not any(mode in t.pages for t in app.family_trees.values()):
                continue
            page = saved or default
            if saved:
                getattr(app, "_tpms_default_pending_modes", set()).discard(mode)
            if mode in app.coordinate_system_selectors and "system" in page:
                app.coordinate_system_selectors[mode].set_current_system(page["system"])
            if mode == "Gradient":
                app._set_gradient_mode(page.get("gradient_mode", "density"))
            if mode + "_type" in app.inputs:
                app.page_builder._replace_mode_structure_items(mode)
            for key, value in page["inputs"].items():
                if key in default["inputs"] and key in app.inputs:
                    widget = app.inputs[key]
                    if value != app._serialize_widget_value(widget):
                        app._apply_widget_value(widget, value)
            if "twist_group" in page and mode in app.twist_controls:
                app.twist_controls[mode]["group"].setChecked(page["twist_group"])
            if "regions" in page and mode in app.sequential_pages:
                prefix = "S" if mode == "Hybrid" else "Structure "
                drain_slices(app._restore_sequential_steps(mode, page["regions"], prefix))
    finally:
        tree.busy = False
    for mode in tree.features:
        tree._refresh(mode)

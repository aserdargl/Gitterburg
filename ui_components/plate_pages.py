from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy

from constants import C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from localization import PAGE_TITLES, UI_LABELS


def plate_equation_text(builder, mode: str) -> str:
    if mode == "Waffle Slabs":
        return (
            "Waffle slab\n"
            "solid = top slab union orthogonal ribs\n"
            "top slab: z >= H - t_top\n"
            "ribs: periodic box ribs along X and Y\n"
            "pattern: repeat_x, repeat_y tile the slab module"
        )
    if mode == "Folded Plate Structures":
        return (
            "Folded plate\n"
            "mid-surface: z = zigzag(local x)\n"
            "pattern: local x repeats by repeat_x\n"
            "solid = |z - mid(x)| <= t / 2"
        )
    return (
        "Shell structure\n"
        "mid-surface: z = f(local x, local y)\n"
        "pattern: repeat_x, repeat_y tile the shell module\n"
        "solid = |z - f(x, y)| <= t / 2\n"
        "types: Dome, Barrel Vault, Hypar"
    )


def create_plate_page(builder, mode):
    scroll, _, layout = builder._make_scroll_page()
    title = QLabel(builder.app.mode_titles[mode])
    title.setProperty("role", "heading")
    subtitle = QLabel(builder._subtitle_for_mode(mode))
    subtitle.setProperty("role", "subtle")
    layout.addWidget(title)
    layout.addWidget(subtitle)

    parameters = builder._make_group(PAGE_TITLES["EN"]["parameters"])
    parameters_layout = parameters.layout()
    if mode == "Waffle Slabs":
        builder.add_input(parameters_layout, "waffle_top_thickness", "Top Slab Thickness", 10, "mm")
        builder.add_input(parameters_layout, "waffle_rib_width", "Rib Width", 24, "mm")
        builder.add_input(parameters_layout, "waffle_rib_depth", "Rib Depth", 40, "mm")
        builder.add_input(parameters_layout, "waffle_spacing_x", "Rib Spacing X", 80, "mm")
        builder.add_input(parameters_layout, "waffle_spacing_y", "Rib Spacing Y", 80, "mm")
        builder.add_input(parameters_layout, "waffle_edge_margin", "Edge Margin", 20, "mm")
    elif mode == "Folded Plate Structures":
        builder.add_input(parameters_layout, "folded_thickness", "Plate Thickness", 12, "mm")
        builder.add_input(parameters_layout, "folded_count", "Fold Count", 6, "")
        builder.add_input(parameters_layout, "folded_amplitude", "Fold Amplitude", 60, "mm")
    else:
        builder.add_input(parameters_layout, "shell_type", "Shell Type", is_dropdown=True, combo_items=["Dome", "Barrel Vault", "Hypar"], wide=196)
        builder.add_input(parameters_layout, "shell_thickness", "Plate Thickness", 12, "mm")
        builder.add_input(parameters_layout, "shell_rise", "Shell Rise", 60, "mm")
    layout.addWidget(parameters)

    sample = builder._make_group(PAGE_TITLES["EN"]["dimensions"])
    sample_layout = sample.layout()
    builder.add_input(sample_layout, f"{mode}_lx", "Sample Length (X)", 600, "mm")
    builder.add_input(sample_layout, f"{mode}_ly", "Sample Width (Y)", 600, "mm")
    builder.add_input(sample_layout, f"{mode}_lz", "Sample Height (Z)", 120, "mm")
    builder.add_input(sample_layout, f"{mode}_mesh", "Mesh Density Points", 24, "")
    sample_layout.addWidget(builder._create_sandwich_row(mode, default_thickness=8.0))
    layout.addWidget(sample)

    pattern = builder._make_group("Pattern")
    pattern_layout = pattern.layout()
    builder.add_input(pattern_layout, f"{mode}_pattern_repeat_x", "Pattern Repeat X", 1, "")
    builder.add_input(pattern_layout, f"{mode}_pattern_repeat_y", "Pattern Repeat Y", 1, "")
    layout.addWidget(pattern)
    preview_group = builder._make_group("Preview")
    preview_label = QLabel(
        "3D Live updates the active plate geometry directly in the viewport.\n\n"
        "Pattern Repeat values let shell and folded modules tile across the sample."
    )
    preview_label.setWordWrap(True)
    preview_label.setMinimumWidth(0)
    preview_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    preview_label.setStyleSheet("color: #43566A;")
    preview_group.layout().addWidget(preview_label)
    layout.addWidget(preview_group)

    live_keys = [
        f"{mode}_lx",
        f"{mode}_ly",
        f"{mode}_lz",
        f"{mode}_mesh",
        f"{mode}_pattern_repeat_x",
        f"{mode}_pattern_repeat_y",
    ]
    live_widgets = [
        builder.app.inputs[f"{mode}_lx"],
        builder.app.inputs[f"{mode}_ly"],
        builder.app.inputs[f"{mode}_lz"],
        builder.app.inputs[f"{mode}_mesh"],
        builder.app.inputs[f"{mode}_sandwich_en"],
        builder.app.inputs[f"{mode}_sandwich_thk"],
        builder.app.inputs[f"{mode}_pattern_repeat_x"],
        builder.app.inputs[f"{mode}_pattern_repeat_y"],
    ]
    if mode == "Waffle Slabs":
        live_keys.extend([
            "waffle_top_thickness",
            "waffle_rib_width",
            "waffle_rib_depth",
            "waffle_spacing_x",
            "waffle_spacing_y",
            "waffle_edge_margin",
        ])
        live_widgets.extend([
            builder.app.inputs["waffle_top_thickness"],
            builder.app.inputs["waffle_rib_width"],
            builder.app.inputs["waffle_rib_depth"],
            builder.app.inputs["waffle_spacing_x"],
            builder.app.inputs["waffle_spacing_y"],
            builder.app.inputs["waffle_edge_margin"],
        ])
    elif mode == "Folded Plate Structures":
        live_keys.extend([
            "folded_thickness",
            "folded_count",
            "folded_amplitude",
        ])
        live_widgets.extend([
            builder.app.inputs["folded_thickness"],
            builder.app.inputs["folded_count"],
            builder.app.inputs["folded_amplitude"],
        ])
    else:
        live_keys.extend([
            "shell_thickness",
            "shell_rise",
        ])
        live_widgets.extend([
            builder.app.inputs["shell_type"],
            builder.app.inputs["shell_thickness"],
            builder.app.inputs["shell_rise"],
        ])
    live_group, live_toggle, _live_controls_layout = builder._add_live_slider_panel(layout, mode, live_keys, live_widgets)
    layout.addWidget(live_group)

    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    actions_grid = QGridLayout()
    actions_grid.setHorizontalSpacing(6)
    actions_grid.setVerticalSpacing(6)
    actions.layout().addLayout(actions_grid)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    preview_btn = builder._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
    save_btn = builder._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
    stop_btn = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    generate_btn.clicked.connect(lambda _, m=mode: builder.app.run_generator(m))
    preview_btn.clicked.connect(lambda _, m=mode: builder.app.run_generator(m, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    actions_grid.addWidget(generate_btn, 0, 0)
    actions_grid.addWidget(preview_btn, 0, 1)
    actions_grid.addWidget(save_btn, 0, 2)
    actions_grid.addWidget(stop_btn, 0, 3)
    layout.addWidget(actions)

    equation_group, equation_box = builder._create_equation_group()
    equation_box.setPlainText(plate_equation_text(builder, mode))
    layout.addWidget(equation_group)

    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {
            "parameters": parameters,
            "pattern": pattern,
            "sample": sample,
            "preview": preview_group,
            "live": live_group,
            "actions": actions,
            "equation": equation_group,
        },
        "groups": [parameters, sample, pattern, preview_group, live_group, actions, equation_group],
        "equation_group": equation_group,
        "equation_box": equation_box,
        "live_toggle": live_toggle,
    }
    layout.addStretch()
    return scroll

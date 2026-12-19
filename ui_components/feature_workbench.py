"""Feature Tree navigation for the shared application viewport."""

from __future__ import annotations

from .command_bar import CommandBar, retain_command_slot

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHeaderView, QHBoxLayout, QMenu, QPushButton, QStyle,
    QSizePolicy, QTreeWidget, QTreeWidgetItem,
)

from constants import MODEL_COLOR
from modules.printing.catalog import TAB_BY_MODE as PRINTING_TAB_BY_MODE

from .feature_catalog import FeatureRoute, build_feature_routes
from .feature_history_dialog import FeatureHistoryDialog
from .feature_workbench_constants import (
    FEATURE_ADD_LABEL, FEATURE_FROM_CURRENT_MODEL_LABEL,
    FEATURE_REMOVE_FEATURE_LABEL, FEATURE_REMOVE_FOLDER_LABEL,
    FEATURE_REMOVE_LABEL, FEATURE_ROOT_LABEL, FEATURE_TREE_LABEL,
    PROPERTIES_LABEL, PROPERTIES_MIN_WIDTH, FEATURE_STATE_COLUMN_WIDTH,
    SEQUENTIAL_FEATURE_MODES, SOLID_GROUP_LABEL,
)
from .sticky_actions_bar import build_command_bar_controls
from .solid_primitive_icons import solid_primitive_icon
from .solid_properties_panel import SolidPropertiesPanel
from .render_camera_constants import ISO_CAMERA_VIEW
from .workbench_styles import workbench_stylesheet
from .command_button import configure_command_button
from .command_bar_constants import (
    COMMAND_BAR_HORIZONTAL_MARGIN, COMMAND_BAR_MARGIN, COMMAND_BAR_SPACING,
    COMMAND_BUTTON_PRIMARY_WIDTH, COMMAND_DESTRUCTIVE,
)
from services.existing_hybrid_source import ExistingHybridSource
from services.solid_primitive_constants import (
    SOLID_KINDS, SOLID_SURFACE_LABELS, SOLID_SURFACE_REQUIRED_MESSAGE,
    SOLID_SURFACE_SELECTED, SOLID_SURFACE_XY,
)
from services.solid_primitive_model import build_solid_primitive_mesh, build_solid_primitive_model
from services.solid_primitive_spec import SolidPrimitiveSpec
from services.solid_surface_reference import plane_surface_reference, solid_with_surface_reference
from ui_components.render_mesh_factory import create_render_mesh


class FeatureWorkbench:
    """Coordinate feature routes and their shared viewport state."""

    def __init__(
        self, app, mesh_controls_builder=build_command_bar_controls,
    ) -> None:
        self.app = app
        self.mesh_controls_builder = mesh_controls_builder
        self.routes = build_feature_routes(app)
        self.items: dict[str, QTreeWidgetItem] = {}
        self.groups: dict[str, QTreeWidgetItem] = {}
        self.feature_sources: dict[str, ExistingHybridSource] = {}
        self.solid_specs: dict[str, SolidPrimitiveSpec] = {}
        self.solid_items: dict[str, QTreeWidgetItem] = {}
        self.solid_counts = {kind: 0 for kind in SOLID_KINDS}
        self.solid_group: QTreeWidgetItem | None = None
        self.active_solid_id: str | None = None
        self.active_route_key: str | None = None
        self.pending_solid_spec: SolidPrimitiveSpec | None = None
        self.solid_support_mesh = None
        self.solid_support_actor = None
        self._solid_return_route: str | None = None
        self._solid_return_identifier: str | None = None
        self._activating_route = False
        self._allow_route_autocreate = True
        self.panel = self._build_panel()

    def _build_panel(self) -> QFrame:
        self.history_dialog = FeatureHistoryDialog(
            self.app, self._build_tree(), self.remove_selected_feature, self.select_active_feature,
        )
        self.command_bar = self._build_command_bar()
        self.history_dialog.add_button.setMenu(self._build_add_menu())
        panel = self._prepare_properties_panel()
        panel.setStyleSheet(workbench_stylesheet())
        return panel

    def _build_command_bar(self) -> QFrame:
        bar = CommandBar()
        bar.setStyleSheet(workbench_stylesheet())
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(
            COMMAND_BAR_HORIZONTAL_MARGIN, COMMAND_BAR_MARGIN,
            COMMAND_BAR_HORIZONTAL_MARGIN, COMMAND_BAR_MARGIN,
        )
        layout.setSpacing(COMMAND_BAR_SPACING)
        actions = self._build_feature_actions()
        self.feature_actions = actions
        self.mesh_controls_builder(self.app, layout, actions)
        layout.addStretch(1)
        self.auto_mesh_button = getattr(self.app, "sticky_mesh_auto_btn", None)
        return bar

    def _build_tree(self) -> QTreeWidget:
        self.tree = QTreeWidget()
        self.tree.setObjectName("FeatureTree")
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Model", "State", "Source"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(1, FEATURE_STATE_COLUMN_WIDTH)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tree.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_tree_context_menu)
        self.root = QTreeWidgetItem([FEATURE_ROOT_LABEL])
        self.root.setIcon(0, self._root_icon())
        self.tree.addTopLevelItem(self.root)
        self.tree.itemSelectionChanged.connect(self._activate_selection)
        self.root.setExpanded(True)
        return self.tree

    def _root_icon(self):
        return self.app.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogContentsView)

    def _build_history_button(self) -> QPushButton:
        button = QPushButton(FEATURE_TREE_LABEL)
        button.setObjectName("FeatureTreeButton")
        configure_command_button(button, bottom=True)
        button.clicked.connect(self.history_dialog.open_window)
        self.history_button = button
        return button

    def _build_feature_actions(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COMMAND_BAR_SPACING)
        layout.addWidget(self._build_history_button())
        layout.addWidget(self._build_add_button())
        surface = getattr(self.app, "surface_select_button", None)
        if surface is not None:
            configure_command_button(surface, COMMAND_BUTTON_PRIMARY_WIDTH, bottom=True)
            layout.addWidget(surface)
        layout.addWidget(self._build_remove_button())
        for index in range(layout.count()):
            retain_command_slot(layout.itemAt(index).widget())
        return layout

    def _build_add_button(self) -> QPushButton:
        button = QPushButton(FEATURE_ADD_LABEL)
        self._configure_command_button(button)
        button.setMenu(self._build_add_menu())
        self.add_button = button
        return button

    def _build_remove_button(self) -> QPushButton:
        button = QPushButton(FEATURE_REMOVE_LABEL)
        button.setObjectName("WorkbenchCommand")
        configure_command_button(button, 65, COMMAND_DESTRUCTIVE, bottom=True)
        button.clicked.connect(self.remove_selected_feature)
        self.remove_button = button
        return button

    @staticmethod
    def _configure_command_button(button: QPushButton) -> None:
        button.setObjectName("WorkbenchCommand")
        configure_command_button(button, 62, bottom=True)

    def _build_add_menu(self, modes=None, callback=None) -> QMenu:
        menu = QMenu(self.app)
        routes = tuple(route for route in self.routes if modes is None or route.mode in modes)
        if modes is None and callback is None:
            self._add_contextual_feature_actions(menu)
            menu.addSeparator()
        for category in self._categories(routes):
            self._add_category_actions(menu.addMenu(category), category, routes, callback)
        return menu

    def _add_contextual_feature_actions(self, menu: QMenu) -> None:
        current_menu = menu.addMenu(FEATURE_FROM_CURRENT_MODEL_LABEL)
        routes = tuple(route for route in self.routes if route.mode in SEQUENTIAL_FEATURE_MODES)
        self._add_flat_route_actions(current_menu, routes, self.add_feature_new_way)

    @staticmethod
    def _add_flat_route_actions(menu: QMenu, routes, callback) -> None:
        for route in routes:
            action = menu.addAction(route.display_label)
            action.triggered.connect(lambda checked=False, value=route: callback(value))

    def _categories(self, routes=None) -> tuple[str, ...]:
        return tuple(dict.fromkeys(route.category_label for route in (routes or self.routes)))

    def _add_category_actions(self, menu: QMenu, category: str, routes=None, callback=None) -> None:
        handler = callback or self.add_feature
        for route in routes or self.routes:
            if route.category_label == category:
                action = menu.addAction(route.display_label)
                action.triggered.connect(lambda checked=False, value=route: handler(value))

    def _prepare_properties_panel(self) -> QFrame:
        panel = self.app.left_panel
        panel.setObjectName("WorkbenchPropertiesPanel")
        panel.setMinimumWidth(PROPERTIES_MIN_WIDTH)
        self.app.properties_panel = panel
        panel.setAccessibleName(PROPERTIES_LABEL)
        self.solid_properties = SolidPropertiesPanel(
            self.apply_solid_properties, self.cancel_solid_properties, self.select_solid_surface,
        )
        self.solid_properties.hide()
        panel.layout().insertWidget(1, self.solid_properties)
        return panel

    def add_solid(self, kind: str, surface: str) -> None:
        """Create, select, and render one independent solid primitive."""
        spec = self._new_solid_spec(kind, surface)
        self._commit_new_solid(spec)

    def begin_solid(self, kind: str) -> None:
        """Open a non-mutating Solid draft in Properties."""
        self.solid_support_mesh = getattr(self.app, "selected_surface_mesh", None)
        self.solid_support_actor = getattr(self.app, "selected_surface_actor", None)
        if self.pending_solid_spec is None:
            self._solid_return_route = self.active_route_key
            self._solid_return_identifier = self.active_solid_id
        spec = self._new_solid_spec(kind, SOLID_SURFACE_XY, reserve=False)
        reference = getattr(self.app, "selected_surface_reference", None)
        self.pending_solid_spec = spec if reference is None else solid_with_surface_reference(spec, reference)
        self.active_solid_id = None
        self.active_route_key = None
        self._show_solid_properties(self.pending_solid_spec, new=True)
        self._set_status("Set Solid properties, then choose Apply or Cancel.")

    def _commit_new_solid(self, spec: SolidPrimitiveSpec) -> None:
        self.solid_counts[spec.kind] = max(self.solid_counts[spec.kind], self._solid_number(spec))
        self.solid_specs[spec.identifier] = spec
        item = self._create_solid_item(spec)
        self._select_item(item)
        self._activate_solid(spec.identifier, reset_camera=True)
        self._schedule_state_save()

    def _new_solid_spec(self, kind: str, surface: str, reserve: bool = True) -> SolidPrimitiveSpec:
        number = self.solid_counts[kind] + 1
        self.solid_counts[kind] += int(reserve)
        identifier = f"solid:{kind}:{number}"
        reference = plane_surface_reference(surface)
        return SolidPrimitiveSpec(
            identifier, kind, f"{kind.title()} {number}", surface,
            support_origin=reference.origin, support_normal=reference.normal,
            support_x_axis=reference.x_axis,
        )

    @staticmethod
    def _solid_number(spec: SolidPrimitiveSpec) -> int:
        return int(spec.identifier.rsplit(":", 1)[1])

    def _create_solid_item(self, spec: SolidPrimitiveSpec) -> QTreeWidgetItem:
        group = self._solid_group()
        item = QTreeWidgetItem([spec.name])
        item.setData(0, Qt.ItemDataRole.UserRole, spec.identifier)
        item.setIcon(0, solid_primitive_icon(spec.kind))
        group.addChild(item)
        group.setExpanded(True)
        self.solid_items[spec.identifier] = item
        return item

    def _solid_group(self) -> QTreeWidgetItem:
        if self.solid_group is None:
            self.solid_group = QTreeWidgetItem([SOLID_GROUP_LABEL])
            self.solid_group.setIcon(0, self._group_icon())
            self.root.insertChild(0, self.solid_group)
        return self.solid_group

    def update_active_solid(self, values: dict[str, object]) -> None:
        """Apply property edits to the selected solid and rerender it."""
        identifier = self.active_solid_id
        if identifier is None:
            return
        self.solid_specs[identifier] = self.solid_specs[identifier].updated(**values)
        self._activate_solid(identifier, reset_camera=False)

    def apply_solid_properties(self, spec: SolidPrimitiveSpec) -> None:
        """Commit the Properties snapshot only after explicit Apply."""
        if spec.surface == SOLID_SURFACE_SELECTED and self._surface_is_unselected(spec):
            self._set_status(SOLID_SURFACE_REQUIRED_MESSAGE)
            return
        if self.pending_solid_spec is not None:
            self.pending_solid_spec = None
            self._commit_new_solid(spec)
            return
        if spec.identifier in self.solid_specs:
            self._commit_solid_edit(spec)

    @staticmethod
    def _surface_is_unselected(spec: SolidPrimitiveSpec) -> bool:
        return not spec.support_selected

    def _commit_solid_edit(self, spec: SolidPrimitiveSpec) -> None:
        self.solid_specs[spec.identifier] = spec
        self._activate_solid(spec.identifier, reset_camera=False)
        self._schedule_state_save()

    def cancel_solid_properties(self) -> None:
        """Discard a Solid draft or reload the selected committed Solid."""
        if self.pending_solid_spec is not None:
            self.pending_solid_spec = None
            self._restore_solid_return_target()
            return
        if self.active_solid_id in self.solid_specs:
            self._show_solid_properties(self.solid_specs[self.active_solid_id])

    def _restore_solid_return_target(self) -> None:
        identifier = self._solid_return_identifier
        route = self._route_by_key(self._solid_return_route)
        self._solid_return_identifier = None
        self._solid_return_route = None
        if identifier in self.solid_specs:
            self._select_item(self.solid_items[identifier])
            self._activate_solid(identifier, reset_camera=False)
        elif route is not None and route.key in self.items:
            self._select_item(self.items[route.key])
            self._activate_route(route)
        else:
            self._activate_available_route()

    def select_solid_surface(self) -> None:
        """Use the globally selected viewport surface for the current Solid."""
        reference = getattr(self.app, "selected_surface_reference", None)
        if reference is None:
            self._set_status("Hover a surface and click it in the viewport.")
            return
        self.solid_properties.set_surface_reference(reference)
        self._set_status("Surface selected. Review dimensions and choose Apply.")

    def on_viewport_surface_changed(self, reference, mesh, actor) -> None:
        """Synchronize a persistent viewport selection with Solid Properties."""
        self.solid_support_mesh = mesh
        self.solid_support_actor = actor
        if not self.solid_properties.isVisible():
            return
        if reference is None:
            self.solid_properties.clear_selected_surface()
        else:
            self.solid_properties.set_surface_reference(reference)

    def _activate_solid(self, identifier: str, reset_camera: bool) -> None:
        spec = self.solid_specs.get(identifier)
        if spec is None:
            return
        self._remember_route(self.active_route_key, identifier)
        self.active_route_key = None
        self.active_solid_id = identifier
        self._show_solid_properties(spec)
        self._render_solid(spec, reset_camera)

    def _show_solid_properties(self, spec: SolidPrimitiveSpec, new: bool = False) -> None:
        title = f"New {spec.kind.title()}" if new else spec.name
        self.app.left_panel.setAccessibleName(f"{PROPERTIES_LABEL} - {title}")
        stack = getattr(self.app, "stacked_widget", None)
        if stack is not None:
            stack.hide()
            for tree in getattr(self.app, "family_trees", {}).values():
                tree.sync()
        self.solid_properties.load(spec)
        self.solid_properties.show()
        self._set_auto_mesh_visible(False)
        self._refresh_tree_details()

    def _render_solid(self, spec: SolidPrimitiveSpec, reset_camera: bool) -> None:
        result = build_solid_primitive_model(spec)
        if not result.is_success or result.value is None:
            self._set_status(result.error or "Solid geometry could not be created.")
            return
        self._publish_solid_model(result.value, spec, reset_camera)
        self._add_inactive_solid_actors(spec.identifier, reset_camera)

    def _add_inactive_solid_actors(self, active_identifier: str, reset_camera: bool) -> None:
        if getattr(self.app, "plotter", None) is None:
            return
        for identifier, spec in self.solid_specs.items():
            if identifier != active_identifier:
                self._add_inactive_solid_actor(spec)
        sync = getattr(self.app, "_sync_surface_interaction_targets", None)
        if callable(sync):
            sync()
        if reset_camera:
            self.app.set_camera_view(ISO_CAMERA_VIEW)
        self.app.plotter.render()

    def _add_inactive_solid_actor(self, spec: SolidPrimitiveSpec) -> None:
        result = build_solid_primitive_mesh(spec)
        if not result.is_success or result.value is None:
            return
        render_mesh = create_render_mesh(result.value, getattr(self.app, "current_color", MODEL_COLOR))
        style = getattr(self.app, "_style_main_mesh_actor", None)
        if callable(style):
            style(render_mesh.actor)
        self.app.plotter.add(render_mesh)
        self.app.current_region_vedo_meshes.append(render_mesh)
        self.app.current_region_mesh_actors.append(render_mesh.actor)

    def _publish_solid_model(self, model, spec: SolidPrimitiveSpec, reset_camera: bool) -> None:
        self.app.current_model = model
        self.app.current_model_is_visual_preview = False
        self.app.current_model_is_direct_geometry = True
        self.app.current_product_cache_key = f"{spec.identifier}:{hash(spec)}"
        mesh_builder = getattr(self.app, "_prepare_current_mesh_for_render", None)
        renderer = getattr(self.app, "apply_render_settings", None)
        if callable(mesh_builder):
            mesh_builder()
        if callable(renderer):
            renderer(reset_camera=reset_camera)
        self._set_status(f"{spec.name} added. Edit dimensions in Properties.")

    def add_feature(self, route: FeatureRoute) -> None:
        """Add an independent feature using the classic direct-generation path."""
        self.feature_sources.pop(route.key, None)
        if route.mode == "Hybrid":
            self._unlock_existing_hybrid_controls()
        self._add_route(route)

    def add_feature_new_way(self, route: FeatureRoute) -> None:
        """Add a transformation whose input is the current generated feature."""
        if route.main_tab_id != self.app.current_main_tab:
            self._set_status("Add Feature New Way must stay in the generated structure family.")
            return
        source = self._capture_feature_source()
        if source is None:
            return
        self.feature_sources[route.key] = source
        self._add_route(route, source)

    def add_feature_from_current(self, mode: str) -> bool:
        """Continue the current generated feature through a central mode route."""
        route = next((item for item in self.routes if self._is_current_route(item, mode)), None)
        if route is None:
            self._set_status(f"{mode} is unavailable for the current structure family.")
            return False
        self.add_feature_new_way(route)
        return self.active_route_key == route.key and route.key in self.feature_sources

    def _is_current_route(self, route: FeatureRoute, mode: str) -> bool:
        return route.main_tab_id == self.app.current_main_tab and route.mode == mode

    def _add_route(self, route: FeatureRoute, source=None) -> None:
        self.history_dialog.search.clear()
        self._allow_route_autocreate = True
        item = self.items.get(route.key) or self._create_feature_item(route)
        self._select_item(item)
        self._activate_route(route)
        if source is not None and route.mode == "Hybrid":
            self._lock_existing_hybrid_controls(source)
        self._schedule_state_save()

    def _capture_feature_source(self) -> ExistingHybridSource | None:
        model = getattr(self.app, "current_model", None)
        if model is None or getattr(self.app, "current_model_is_visual_preview", False):
            self._set_status("Generate the current structure before using Add Feature New Way.")
            return None
        return self._build_hybrid_source(model)

    def _build_hybrid_source(self, model: object) -> ExistingHybridSource | None:
        try:
            values = self.app._collect_mode_values(self.app.current_mode)
            if values.get("twist_after_generated"):
                raise ValueError("Use field-space Twist before continuing to Gradient or Hybrid.")
            fingerprint = str(getattr(self.app, "current_product_cache_key", "") or id(model))
            return ExistingHybridSource.from_model(model, values, fingerprint)
        except (AttributeError, TypeError, ValueError) as exc:
            self._set_status(f"Sequential feature unavailable: {exc}")
            return None

    def _set_status(self, message: str) -> None:
        status = getattr(self.app, "status", None)
        if status is not None and hasattr(status, "setText"):
            status.setText(message)

    def active_feature_source(self) -> ExistingHybridSource | None:
        """Return the predecessor owned by the active New Way tree node."""
        return self.feature_sources.get(str(self.active_route_key))

    def _lock_existing_hybrid_controls(self, source: ExistingHybridSource) -> None:
        widgets = self.app.sequential_pages["Hybrid"].structures
        if not widgets:
            return
        first = widgets[0]
        self._set_source_name(first.get("name"), source.name)
        self._set_source_type(first.get("tpms"))
        self._set_source_density(first.get("density"), source.density_percent)
        for key in ("family", "density_mode", "cell", "custom", "eq", "lattice_variant"):
            self._disable_source_control(first.get(key))

    def _unlock_existing_hybrid_controls(self) -> None:
        widgets = self.app.sequential_pages["Hybrid"].structures
        if not widgets:
            return
        first = widgets[0]
        for key in ("name", "tpms", "density", "family", "density_mode", "cell", "custom", "eq", "lattice_variant"):
            self._enable_source_control(first.get(key))
        self._remove_existing_field_item(first.get("tpms"))

    @staticmethod
    def _set_source_name(control, name: str) -> None:
        if control is not None and hasattr(control, "setText"):
            control.setText(name)
        FeatureWorkbench._disable_source_control(control)

    @staticmethod
    def _set_source_type(control) -> None:
        if control is not None and hasattr(control, "insertItem"):
            control.insertItem(0, "Existing Field")
            control.setCurrentIndex(0)
        FeatureWorkbench._disable_source_control(control)

    @staticmethod
    def _set_source_density(control, density: float) -> None:
        if control is not None and hasattr(control, "setText"):
            control.setText(f"{density:.3g}")
        FeatureWorkbench._disable_source_control(control)

    @staticmethod
    def _disable_source_control(control) -> None:
        if control is None:
            return
        control.setEnabled(False)
        control.setToolTip("Preserved from the generated predecessor; Hybrid does not recalculate it.")

    @staticmethod
    def _enable_source_control(control) -> None:
        if control is not None:
            control.setEnabled(True)
            control.setToolTip("")

    @staticmethod
    def _remove_existing_field_item(control) -> None:
        if control is not None and hasattr(control, "findText"):
            index = control.findText("Existing Field")
            if index >= 0:
                control.removeItem(index)

    def _create_feature_item(self, route: FeatureRoute) -> QTreeWidgetItem:
        group = self._category_group(route)
        item = QTreeWidgetItem([route.display_label])
        item.setData(0, Qt.ItemDataRole.UserRole, route.key)
        item.setIcon(0, self._feature_icon())
        group.addChild(item)
        group.setExpanded(True)
        self.items[route.key] = item
        return item

    def _category_group(self, route: FeatureRoute) -> QTreeWidgetItem:
        group = self.groups.get(route.main_tab_id)
        if group is not None:
            return group
        group = QTreeWidgetItem([route.category_label])
        group.setIcon(0, self._group_icon())
        self.root.addChild(group)
        self.groups[route.main_tab_id] = group
        return group

    def _group_icon(self):
        return self.app.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)

    def _feature_icon(self):
        return self.app.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)

    def _select_item(self, item: QTreeWidgetItem) -> None:
        self.tree.blockSignals(True)
        self.tree.setCurrentItem(item)
        self.tree.blockSignals(False)
        self._sync_remove_button()

    def _activate_selection(self) -> None:
        self._sync_remove_button()
        solid_id = self._selected_solid_id()
        if solid_id is not None:
            self._activate_solid(solid_id, reset_camera=False)
            return
        route = self._selected_route()
        if route is not None:
            self._activate_route(route)

    def _sync_remove_button(self) -> None:
        folder_selected = self._selected_group_id() is not None or self._solid_group_selected()
        removable = folder_selected or self._selected_route() is not None or self._selected_solid_id() is not None
        self.remove_button.setText(FEATURE_REMOVE_FOLDER_LABEL if folder_selected else FEATURE_REMOVE_LABEL)
        self.remove_button.setEnabled(removable)
        self.history_dialog.set_remove_enabled(removable, self.remove_button.text())

    def select_active_feature(self) -> None:
        """Reveal the active model even when a search or collapsed group hides it."""
        item = self.solid_items.get(self.active_solid_id) or self.items.get(self.active_route_key)
        if item is None:
            return
        self.history_dialog.search.clear()
        item.parent().setExpanded(True)
        self._select_item(item)
        self.tree.scrollToItem(item)

    def _refresh_tree_details(self) -> None:
        active = self.active_solid_id or self.active_route_key
        entries = {**self.items, **self.solid_items}
        for key, item in entries.items():
            item.setText(1, "Active" if key == active else "")
            font = item.font(0)
            font.setBold(key == active)
            item.setFont(0, font)
            source = self.feature_sources.get(key)
            description = source.name if source is not None else "Independent"
            if key in self.solid_specs:
                description = SOLID_SURFACE_LABELS[self.solid_specs[key].surface]
            item.setText(2, description)
            item.setToolTip(2, f"Captured source: {description}" if source else description)
        self.history_dialog.refresh(len(entries), active in entries)
        self._sync_remove_button()

    def _selected_route(self) -> FeatureRoute | None:
        item = self.tree.currentItem()
        key = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        return self._route_by_key(key)

    def _selected_group_id(self) -> str | None:
        selected = self.tree.currentItem()
        return next((key for key, item in self.groups.items() if item is selected), None)

    def _selected_solid_id(self) -> str | None:
        item = self.tree.currentItem()
        identifier = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        return str(identifier) if identifier in self.solid_specs else None

    def _solid_group_selected(self) -> bool:
        return self.solid_group is not None and self.tree.currentItem() is self.solid_group

    def _show_tree_context_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        label = self._selected_remove_label()
        if label is None:
            return
        menu = QMenu(self.tree)
        menu.addAction(label, self.remove_selected_feature)
        menu.exec(self.tree.viewport().mapToGlobal(position))

    def _selected_remove_label(self) -> str | None:
        if self._selected_route() is not None or self._selected_solid_id() is not None:
            return FEATURE_REMOVE_FEATURE_LABEL
        if self._selected_group_id() is not None or self._solid_group_selected():
            return FEATURE_REMOVE_FOLDER_LABEL
        return None

    def _route_by_key(self, key: object) -> FeatureRoute | None:
        return next((route for route in self.routes if route.key == key), None)

    def _activate_route(self, route: FeatureRoute) -> None:
        if self._activating_route:
            return
        previous_key = self.active_route_key
        self._remember_route(previous_key, route.key)
        self.active_route_key = route.key
        self.active_solid_id = None
        self._show_route_properties()
        self._switch_route_controls(route)
        self.app.left_panel.setAccessibleName(f"{PROPERTIES_LABEL} - {route.display_label}")
        self._restore_route(route, previous_key)
        self._refresh_tree_details()

    def _show_route_properties(self) -> None:
        self.solid_properties.hide()
        stack = getattr(self.app, "stacked_widget", None)
        if stack is not None:
            stack.show()
            for tree in getattr(self.app, "family_trees", {}).values():
                tree.sync()
        self._set_auto_mesh_visible(True)

    def _set_auto_mesh_visible(self, visible: bool) -> None:
        button = getattr(self, "auto_mesh_button", None)
        if button is not None:
            button.setVisible(visible)

    def _switch_route_controls(self, route: FeatureRoute) -> None:
        if self._is_current(route) and (
            getattr(self.app, "_incremental_navigation_requested", False)
            or route.mode in getattr(self.app, "_created_mode_pages", ())
        ):
            return
        self._activating_route = True
        try:
            self.app.switch_main_tab(route.main_tab_id)
            self.app.switch_sub_tab(route.mode)
        finally:
            self._activating_route = False

    def _remember_route(self, previous_key: str | None, next_key: str) -> None:
        remember = getattr(self.app, "remember_feature_render", None)
        if previous_key and previous_key != next_key and callable(remember):
            remember(previous_key)

    def _restore_route(self, route: FeatureRoute, previous_key: str | None) -> None:
        if previous_key == route.key:
            return
        restore = getattr(self.app, "restore_feature_render", None)
        restored = bool(callable(restore) and restore(route.key, route.mode))
        if not restored and route.key in self.feature_sources:
            return
        clear = getattr(self.app, "clear_feature_render", None)
        if not restored and callable(clear):
            clear()

    def remove_selected_feature(self) -> None:
        """Remove the selected feature or family folder completely."""
        route = self._selected_route()
        solid_id = self._selected_solid_id()
        group_id = self._selected_group_id()
        if route is not None:
            self._remove_route(route)
        elif solid_id is not None:
            self._remove_solid(solid_id)
            if self.active_solid_id is None and self.solid_specs:
                self.active_solid_id = next(iter(self.solid_specs))
        elif self._solid_group_selected():
            self._remove_all_solids()
        elif group_id is not None:
            self._remove_group(group_id)
        else:
            return
        self._activate_available_route()
        self._schedule_state_save()

    def _remove_solid(self, identifier: str) -> None:
        item = self.solid_items.pop(identifier)
        self.solid_specs.pop(identifier, None)
        if self.solid_group is not None:
            self.solid_group.removeChild(item)
        if self.active_solid_id == identifier:
            self.active_solid_id = None
        self._remove_empty_solid_group()

    def _remove_all_solids(self) -> None:
        for identifier in tuple(self.solid_items):
            self._remove_solid(identifier)

    def _remove_empty_solid_group(self) -> None:
        if self.solid_group is not None and not self.solid_group.childCount():
            self.root.removeChild(self.solid_group)
            self.solid_group = None

    def _remove_group(self, main_tab_id: str) -> None:
        routes = tuple(route for route in self.routes if route.main_tab_id == main_tab_id)
        for route in routes:
            if route.key in self.items:
                self._remove_route(route)

    def _remove_route(self, route: FeatureRoute) -> None:
        item = self.items.pop(route.key)
        self.feature_sources.pop(route.key, None)
        group = item.parent()
        group.removeChild(item)
        self._remove_empty_group(route.main_tab_id, group)
        if self.active_route_key == route.key:
            self.active_route_key = None
        self.app.feature_render_memory.remove(route.key)

    def _remove_empty_group(self, main_tab_id: str, group: QTreeWidgetItem) -> None:
        if group.childCount():
            return
        self.root.removeChild(group)
        self.groups.pop(main_tab_id, None)

    def _activate_available_route(self) -> None:
        if self.active_solid_id in self.solid_specs:
            identifier = self.active_solid_id
            self._select_item(self.solid_items[identifier])
            self._activate_solid(identifier, reset_camera=False)
            return
        route = self._route_by_key(self.active_route_key)
        route = route if route and route.key in self.items else self._first_added_route()
        if route is not None:
            self._select_item(self.items[route.key])
            self._activate_route(route)
            return
        if self.solid_specs:
            identifier = next(iter(self.solid_specs))
            self._select_item(self.solid_items[identifier])
            self._activate_solid(identifier, reset_camera=False)
            return
        self._show_empty_tree_state()
        self._refresh_tree_details()

    def _first_added_route(self) -> FeatureRoute | None:
        first_key = next(iter(self.items), None)
        return self._route_by_key(first_key)

    def _show_empty_tree_state(self) -> None:
        self.active_route_key = None
        self.active_solid_id = None
        self._allow_route_autocreate = False
        self.app.left_panel.setAccessibleName(PROPERTIES_LABEL)
        self._show_route_properties()
        clear = getattr(self.app, "clear_feature_render", None)
        if callable(clear):
            clear()

    def route_keys(self) -> list[str]:
        """Return feature route keys in insertion order."""
        return list(self.items)

    def workspace_state(self) -> list[str]:
        """Return the serializable flat feature-route state."""
        return self.route_keys()

    def restore_route_keys(self, value: object) -> None:
        """Restore flat feature routes and ignore obsolete folder state."""
        if not isinstance(value, list):
            return
        self._clear_features()
        self._allow_route_autocreate = bool(value)
        legacy_keys = {f"printing:{mode}": f"{tab}:{mode}" for mode, tab in PRINTING_TAB_BY_MODE.items()}
        for route_key in value:
            key = legacy_keys.get(route_key, route_key) if isinstance(route_key, str) else route_key
            route = self._route_by_key(key)
            if route is not None:
                self._create_feature_item(route)
        self._activate_available_route()

    def _clear_features(self) -> None:
        while self.root.childCount():
            self.root.takeChild(0)
        self.items.clear()
        self.groups.clear()
        self.feature_sources.clear()
        self.solid_specs.clear()
        self.solid_items.clear()
        self.solid_group = None
        self.active_solid_id = None
        self.active_route_key = None
        self.app.feature_render_memory.clear()

    def _schedule_state_save(self) -> None:
        scheduler = getattr(self.app, "_schedule_left_panel_state_save", None)
        if callable(scheduler):
            scheduler()

    def refresh_selection(self) -> None:
        """Synchronize the current family and feature selection."""
        if self._activating_route:
            return
        if self.active_solid_id is not None:
            return
        route = self._current_route()
        if route is None:
            return
        item = self.items.get(route.key)
        if item is None and not self._allow_route_autocreate:
            return
        stack = getattr(self.app, "stacked_widget", None)
        if (item is not None and self.active_route_key == route.key and self.tree.currentItem() is item
                and (stack is None or not stack.isHidden())):
            return
        item = item or self._create_feature_item(route)
        self._select_item(item)
        self._activate_route(route)

    def reset_to_current_route(self) -> None:
        """Reset transient feature routes for deterministic UI captures."""
        self._clear_features()
        self._allow_route_autocreate = True
        self.refresh_selection()

    def _current_route(self) -> FeatureRoute | None:
        return next((route for route in self.routes if self._is_current(route)), None)

    def open_workspace(self, main_tab_id: str, mode: str) -> None:
        """Select a workspace in place of any active Solid properties."""
        route = self._route_by_key(f"{main_tab_id}:{mode}")
        if route is not None:
            item = self.items.get(route.key) or self._create_feature_item(route)
            self._select_item(item)
            self._activate_route(route)

    def _is_current(self, route: FeatureRoute) -> bool:
        return route.main_tab_id == self.app.current_main_tab and route.mode == self.app.current_mode

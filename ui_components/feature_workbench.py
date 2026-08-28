"""Feature Tree navigation for the shared application viewport."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSplitter, QStyle,
    QSizePolicy, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from .feature_catalog import FeatureRoute, build_feature_routes
from .feature_workbench_constants import (
    FEATURE_ADD_LABEL, FEATURE_ADD_NEW_WAY_LABEL, FEATURE_REMOVE_FEATURE_LABEL, FEATURE_REMOVE_FOLDER_LABEL,
    FEATURE_REMOVE_LABEL, FEATURE_ROOT_LABEL, FEATURE_TREE_LABEL,
    FEATURE_TREE_MIN_WIDTH, FEATURE_TREE_PREFERRED_HEIGHT, FEATURE_TREE_PREFERRED_WIDTH,
    PROPERTIES_LABEL, PROPERTIES_MIN_WIDTH, WORKBENCH_PANEL_MARGIN,
    SEQUENTIAL_FEATURE_MODES, SOLID_GROUP_LABEL, WORKBENCH_PANEL_SPACING,
    WORKBENCH_SPLITTER_HANDLE_WIDTH,
)
from .sticky_actions_bar import build_feature_tree_mesh_controls
from .solid_primitive_icons import solid_primitive_icon
from .solid_properties_panel import SolidPropertiesPanel
from .workbench_styles import workbench_stylesheet
from services.existing_hybrid_source import ExistingHybridSource
from services.solid_primitive_constants import SOLID_KINDS
from services.solid_primitive_model import build_solid_primitive_model
from services.solid_primitive_spec import SolidPrimitiveSpec


class FeatureWorkbench:
    """Coordinate feature routes and their shared viewport state."""

    def __init__(self, app, mesh_controls_builder=build_feature_tree_mesh_controls) -> None:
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
        self._activating_route = False
        self._allow_route_autocreate = True
        self.panel = self._build_panel()

    def _build_panel(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(WORKBENCH_SPLITTER_HANDLE_WIDTH)
        splitter.addWidget(self._build_tree_panel())
        splitter.addWidget(self._prepare_properties_panel())
        self._configure_splitter(splitter)
        return splitter

    def _configure_splitter(self, splitter: QSplitter) -> None:
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([FEATURE_TREE_PREFERRED_WIDTH, PROPERTIES_MIN_WIDTH])
        splitter.setStyleSheet(workbench_stylesheet())

    def _build_tree_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("FeatureTreePanel")
        panel.setMinimumWidth(FEATURE_TREE_MIN_WIDTH)
        layout = self._panel_layout(panel)
        layout.addWidget(self._title(FEATURE_TREE_LABEL))
        layout.addWidget(self._build_tree())
        layout.addLayout(self._build_action_row())
        layout.addStretch(1)
        self.mesh_controls_builder(self.app, layout)
        return panel

    def _panel_layout(self, panel: QFrame) -> QVBoxLayout:
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(*(WORKBENCH_PANEL_MARGIN,) * 4)
        layout.setSpacing(WORKBENCH_PANEL_SPACING)
        return layout

    def _title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("WorkbenchPaneTitle")
        label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        return label

    def _build_tree(self) -> QTreeWidget:
        self.tree = QTreeWidget()
        self.tree.setObjectName("FeatureTree")
        self.tree.setHeaderHidden(True)
        self.tree.setMaximumHeight(FEATURE_TREE_PREFERRED_HEIGHT)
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

    def _build_action_row(self) -> QVBoxLayout:
        layout = QVBoxLayout()
        layout.setSpacing(WORKBENCH_PANEL_SPACING)
        layout.addLayout(self._build_classic_action_row())
        layout.addWidget(self._build_new_way_button())
        return layout

    def _build_classic_action_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(WORKBENCH_PANEL_SPACING)
        row.addWidget(self._build_add_button(), 1)
        row.addWidget(self._build_remove_button())
        return row

    def _build_add_button(self) -> QPushButton:
        button = QPushButton(FEATURE_ADD_LABEL)
        button.setObjectName("WorkbenchCommand")
        button.setMenu(self._build_add_menu())
        self.add_button = button
        return button

    def _build_remove_button(self) -> QPushButton:
        button = QPushButton(FEATURE_REMOVE_LABEL)
        button.setObjectName("WorkbenchCommand")
        button.clicked.connect(self.remove_selected_feature)
        self.remove_button = button
        return button

    def _build_new_way_button(self) -> QPushButton:
        button = QPushButton(FEATURE_ADD_NEW_WAY_LABEL)
        button.setObjectName("WorkbenchCommand")
        button.setMenu(self._build_add_menu(SEQUENTIAL_FEATURE_MODES, self.add_feature_new_way))
        self.add_new_way_button = button
        return button

    def _build_add_menu(self, modes=None, callback=None) -> QMenu:
        menu = QMenu(self.app)
        routes = tuple(route for route in self.routes if modes is None or route.mode in modes)
        for category in self._categories(routes):
            self._add_category_actions(menu.addMenu(category), category, routes, callback)
        return menu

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
        self.properties_title = self._title(PROPERTIES_LABEL)
        panel.layout().insertWidget(0, self.properties_title)
        self.solid_properties = SolidPropertiesPanel(self.update_active_solid)
        self.solid_properties.hide()
        panel.layout().insertWidget(1, self.solid_properties)
        self._attach_auto_mesh_button(panel.layout())
        return panel

    def _attach_auto_mesh_button(self, layout: QVBoxLayout) -> None:
        button = getattr(self.app, "sticky_mesh_auto_btn", None)
        if button is not None:
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
            self.auto_mesh_button = button

    def add_solid(self, kind: str) -> None:
        """Create, select, and render one independent solid primitive."""
        spec = self._new_solid_spec(kind)
        self.solid_specs[spec.identifier] = spec
        item = self._create_solid_item(spec)
        self._select_item(item)
        self._activate_solid(spec.identifier, reset_camera=True)
        self._schedule_state_save()

    def _new_solid_spec(self, kind: str) -> SolidPrimitiveSpec:
        self.solid_counts[kind] += 1
        number = self.solid_counts[kind]
        identifier = f"solid:{kind}:{number}"
        return SolidPrimitiveSpec(identifier, kind, f"{kind.title()} {number}")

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

    def _activate_solid(self, identifier: str, reset_camera: bool) -> None:
        spec = self.solid_specs.get(identifier)
        if spec is None:
            return
        self._remember_route(self.active_route_key, identifier)
        self.active_route_key = None
        self.active_solid_id = identifier
        self._show_solid_properties(spec)
        self._render_solid(spec, reset_camera)

    def _show_solid_properties(self, spec: SolidPrimitiveSpec) -> None:
        self.properties_title.setText(f"{PROPERTIES_LABEL} - {spec.name}")
        stack = getattr(self.app, "stacked_widget", None)
        if stack is not None:
            stack.hide()
        self._expand_properties_spacer()
        self.solid_properties.load(spec)
        self.solid_properties.show()
        self._set_auto_mesh_visible(False)

    def _expand_properties_spacer(self) -> None:
        spacer = getattr(self.app, "left_panel_content_spacer", None)
        if spacer is None:
            return
        spacer.changeSize(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        self.app.left_panel.layout().invalidate()

    def _render_solid(self, spec: SolidPrimitiveSpec, reset_camera: bool) -> None:
        result = build_solid_primitive_model(spec)
        if not result.is_success or result.value is None:
            self._set_status(result.error or "Solid geometry could not be created.")
            return
        self._publish_solid_model(result.value, spec, reset_camera)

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

    def _add_route(self, route: FeatureRoute, source=None) -> None:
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
            fingerprint = str(getattr(self.app, "current_product_cache_key", "") or id(model))
            return ExistingHybridSource.from_model(model, values, fingerprint)
        except (AttributeError, TypeError, ValueError) as exc:
            self._set_status(f"Hybrid conversion unavailable: {exc}")
            return None

    def _set_status(self, message: str) -> None:
        status = getattr(self.app, "status", None)
        if status is not None and hasattr(status, "setText"):
            status.setText(message)

    def active_feature_source(self) -> ExistingHybridSource | None:
        """Return the predecessor owned by the active New Way tree node."""
        return self.feature_sources.get(str(self.active_route_key))

    def _lock_existing_hybrid_controls(self, source: ExistingHybridSource) -> None:
        widgets = getattr(self.app, "hybrid_region_widgets", [])
        if not widgets:
            return
        first = widgets[0]
        self._set_source_name(first.get("name"), source.name)
        self._set_source_type(first.get("tpms"))
        self._set_source_density(first.get("density"), source.density_percent)
        for key in ("family", "density_mode", "cell", "custom", "eq", "lattice_variant"):
            self._disable_source_control(first.get(key))

    def _unlock_existing_hybrid_controls(self) -> None:
        widgets = getattr(self.app, "hybrid_region_widgets", [])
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
        self.properties_title.setText(f"{PROPERTIES_LABEL} - {route.display_label}")
        self._restore_route(route, previous_key)

    def _show_route_properties(self) -> None:
        self.solid_properties.hide()
        stack = getattr(self.app, "stacked_widget", None)
        if stack is not None:
            stack.show()
        self._set_auto_mesh_visible(True)

    def _set_auto_mesh_visible(self, visible: bool) -> None:
        button = getattr(self, "auto_mesh_button", None)
        if button is not None:
            button.setVisible(visible)

    def _switch_route_controls(self, route: FeatureRoute) -> None:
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

    def _first_added_route(self) -> FeatureRoute | None:
        first_key = next(iter(self.items), None)
        return self._route_by_key(first_key)

    def _show_empty_tree_state(self) -> None:
        self.active_route_key = None
        self.active_solid_id = None
        self._allow_route_autocreate = False
        self.properties_title.setText(PROPERTIES_LABEL)
        self.solid_properties.hide()
        stack = getattr(self.app, "stacked_widget", None)
        if stack is not None:
            stack.show()
        self._set_auto_mesh_visible(True)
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
        for route_key in value:
            route = self._route_by_key(route_key)
            if route is not None:
                self._create_feature_item(route)
        if self.items:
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

    def _is_current(self, route: FeatureRoute) -> bool:
        return route.main_tab_id == self.app.current_main_tab and route.mode == self.app.current_mode

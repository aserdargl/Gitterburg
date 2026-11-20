"""Inspector for RustMech volume meshing and solver export."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from mesh_module.rustmech_mesh import MeshSettings, PROFILES, apply_profile
from mesh_module.rustmech_mesh.imported_geometry import SURFACE_FILE_FILTER
from mesh_module.rustmech_mesh.structure_library import ALL_STRUCTURES_BY_FAMILY, STRUCTURE_FAMILIES, TPMS_MORPHOLOGIES
from services.file_dialog_history import get_open_file_name
from services.mesh_workbench_constants import MESH_ELEMENT_TYPES, MESH_MODE
from services.rustmech_meshing import generate_workbench_mesh
from services.streamed_generation_settings import streamed_generation_enabled
from services.task_cancellation import TaskCancelledError
from .custom_widgets import _NoScrollComboBox
from .datenburg_theme import datenburg_stylesheet
from .numeric_stepper import NumericStepper
from .solid_mesh_export_dialog import select_solid_mesh_export_path, write_solid_mesh


class MeshWorkbench(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.result = None
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(7)
        self.source_form = self._form("Geometry")
        self.volume_form = self._form("Mesh Settings")
        self.settings_groups = (self.source_form.parentWidget(), self.volume_form.parentWidget())
        self._build_source()
        self._build_volume_settings()

        result_box = QGroupBox("Result")
        result_layout = QVBoxLayout(result_box)
        self.summary = QLabel("No volume mesh generated.")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        result_layout.addWidget(self.summary)
        self.layout_box.addWidget(result_box)
        self.app.mesh_generate_button.clicked.connect(self.generate)
        self.app.mesh_export_button.clicked.connect(self.export)
        self.app.mesh_export_button.setEnabled(False)
        self._sync_fields()

    def _form(self, title):
        group = QGroupBox(title)
        form = QFormLayout(group)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setVerticalSpacing(4)
        self.layout_box.addWidget(group)
        return form

    @staticmethod
    def _combo(form, label, entries):
        combo = _NoScrollComboBox()
        for text, value in entries:
            combo.addItem(text, value)
        combo.setFixedWidth(156)
        combo.setFixedHeight(25)
        combo.setAccessibleName(label)
        combo.view().setMinimumWidth(max(156, max(combo.fontMetrics().horizontalAdvance(text) for text, _ in entries) + 28))
        form.addRow(label, combo)
        return combo

    @staticmethod
    def _number(form, label, value, minimum=0.001, maximum=1_000_000, decimals=3, step=0.05):
        spin = NumericStepper(minimum, maximum, decimals, step)
        spin.setStyleSheet(datenburg_stylesheet())
        spin.setFixedSize(100, 25)
        spin.setAccessibleName(label)
        spin.setValue(value)
        form.addRow(label, spin)
        return spin

    def _build_source(self):
        form = self.source_form
        self.source = self._combo(form, "Source", (
            ("Current Model", "active"), ("Surface File", "file"), ("RustMech Specimen", "specimen"),
        ))
        self.path = QLineEdit()
        self.path.setFixedSize(156, 25)
        self.path.setReadOnly(True)
        self.path.setPlaceholderText("STL, OBJ, PLY, VTP")
        self.path.setAccessibleName("Surface file")
        form.addRow("File", self.path)
        self.browse = QPushButton("Browse...")
        self.browse.setFixedSize(100, 25)
        self.browse.clicked.connect(self._choose_surface)
        form.addRow("", self.browse)

        self.profile = self._combo(form, "Profile", (
            ("Custom", "custom"), ("ISO 13314 Cube", "iso13314_cube"),
            ("ASTM E8 Tension", "astm_e8_subsize"), ("ISO 178 Flexure", "iso178_preferred"),
        ))
        self.architecture = self._combo(form, "Architecture", (
            ("Solid", "solid"), ("Porous Centre", "porous_centre"), ("Porous Throughout", "porous_all"),
        ))
        self.core = self._number(form, "Porous Centre (%)", 100, 10, 100, 1, 1)
        self.size = self._number(form, "Specimen Size (mm)", 6)
        self.period = self._number(form, "Cell Size (mm)", 3)
        self.fraction = self._number(form, "Solid Fraction (%)", 30, 0.1, 99.9, 1, 1)
        self.family = self._combo(form, "Structure Family", tuple(
            (name, family) for family, name in STRUCTURE_FAMILIES.items()
        ))
        self.structure = self._combo(form, "Structure", (("Gyroid", "Gyroid"),))
        self.morphology = self._combo(form, "TPMS Morphology", tuple(
            (name, value) for value, name in TPMS_MORPHOLOGIES.items()
        ))
        self.seed = self._number(form, "Random Seed", 42, 0, 2**32 - 1, 0, 1)
        self.source.currentIndexChanged.connect(self._sync_fields)
        self.profile.currentIndexChanged.connect(self._apply_profile)
        self.architecture.currentIndexChanged.connect(self._sync_fields)
        self.family.currentIndexChanged.connect(self._sync_structures)
        self._sync_structures()

    def _build_volume_settings(self):
        form = self.volume_form
        self.element = self._combo(form, "Element Type", tuple((value, value) for value in MESH_ELEMENT_TYPES))
        self.method = self._combo(form, "Tetra Method", (
            ("Auto", "auto"), ("Netgen", "netgen"), ("Periodic", "periodic"),
        ))
        self.global_size = self._number(form, "Global Size (mm)", 0.2)
        self.local_size = self._number(form, "Local Size (mm)", 0.05)
        self.auto_surface = QCheckBox("Automatic")
        self.auto_surface.setChecked(True)
        self.auto_surface.setAccessibleName("Automatic surface resolution")
        form.addRow("Surface Resolution", self.auto_surface)
        self.surface_size = self._number(form, "Surface Step (mm)", 0.05, step=0.01)
        self.surface_backend = self._combo(form, "Surface Method", (
            ("Flying Edges", "flying_edges"), ("Marching Cubes", "marching_cubes"),
        ))
        self.element.currentIndexChanged.connect(self._sync_fields)
        self.auto_surface.toggled.connect(self._sync_fields)

    def _sync_structures(self, *_):
        old = self.structure.currentData()
        self.structure.clear()
        names = ALL_STRUCTURES_BY_FAMILY[self.family.currentData()]
        for name in names:
            self.structure.addItem(name, name)
        self.structure.setCurrentIndex(max(0, self.structure.findData(old or "Gyroid")))
        width = max(self.structure.fontMetrics().horizontalAdvance(name) for name in names) + 28
        self.structure.view().setMinimumWidth(max(156, width))
        if hasattr(self, "element"):
            self._sync_fields()

    def _apply_profile(self, *_):
        defaults = apply_profile(MeshSettings(), self.profile.currentData())
        self.architecture.setCurrentIndex(self.architecture.findData(defaults.specimen_architecture))
        if self.profile.currentData() in PROFILES:
            self.size.setValue(defaults.size)
            self.period.setValue(defaults.cell_size)
            self.fraction.setValue(defaults.solid_fraction)
            self.core.setValue(defaults.core_fraction)
            self.global_size.setValue(defaults.mesh_resolution)
            self.local_size.setValue(defaults.local_mesh_size)
        self._sync_fields()

    def _sync_fields(self, *_):
        source = self.source.currentData()
        specimen = source == "specimen"
        custom = self.profile.currentData() == "custom"
        tetra = self.element.currentData().startswith("TET")
        architecture = self.architecture.currentData()
        porous = specimen and (custom or architecture != "solid")
        for field, visible in (
            (self.path, source == "file"), (self.browse, source == "file"), (self.profile, specimen),
            (self.architecture, specimen and not custom), (self.core, specimen and not custom and architecture == "porous_centre"),
            (self.size, specimen and custom), (self.period, porous), (self.fraction, porous),
            (self.family, porous), (self.structure, porous),
            (self.morphology, porous and self.family.currentData() == "tpms"),
            (self.seed, porous and self.family.currentData() == "porous"),
        ):
            self.source_form.setRowVisible(field, visible)

        if tetra and specimen and custom and self.method.findData("periodic") < 0:
            self.method.addItem("Periodic", "periodic")
        elif (not specimen or not custom) and self.method.findData("periodic") >= 0:
            self.method.removeItem(self.method.findData("periodic"))
        for field, visible in (
            (self.method, tetra), (self.local_size, tetra), (self.auto_surface, tetra and specimen),
            (self.surface_size, tetra and specimen and not self.auto_surface.isChecked()),
            (self.surface_backend, tetra and specimen and custom),
        ):
            self.volume_form.setRowVisible(field, visible)

    def _choose_surface(self):
        path = get_open_file_name(self.app, "Open Surface for Meshing", self.path.text(), SURFACE_FILE_FILTER)
        if path:
            self.path.setText(path)
            self.path.setToolTip(path)

    def _settings(self):
        profile = self.profile.currentData() if self.source.currentData() == "specimen" else "custom"
        size = PROFILES[profile].dimensions[2] if profile in PROFILES else self.size.value()
        return MeshSettings(
            test_profile=profile, specimen_architecture=self.architecture.currentData(), core_fraction=self.core.value(),
            size=size, cell_size=self.period.value(), solid_fraction=self.fraction.value(),
            stl_resolution=self.surface_size.value() if not self.auto_surface.isChecked() else None,
            mesh_type=self.element.currentData(), mesh_resolution=self.global_size.value(),
            local_mesh_size=self.local_size.value(), tetra_strategy=self.method.currentData(),
            structure_family=self.family.currentData(), structure_name=self.structure.currentData(),
            tpms_morphology=self.morphology.currentData(), random_seed=int(self.seed.value()),
        )

    def generate(self):
        source = self.source.currentData()
        model = self.app.current_model if source == "active" else None
        surface = self.app.current_mesh if source == "active" else None
        path = self.path.text() if source == "file" else ""
        if getattr(model, "beam_lattice_geometry", None) is not None or getattr(model, "beam_preview_geometry", None) is not None:
            self._message("Generate a closed solid surface for the beam lattice before volume meshing.")
            return
        if source == "active" and not (getattr(model, "mesh_chunks", None) or getattr(surface, "n_cells", 0)):
            self._message("Generate or import a closed model, or choose another mesh source.")
            return
        if source == "active" and model is not None and getattr(self.app, "_periodic_bounds_only", False):
            surface = None
        if source == "file" and not path:
            self._message("Choose a surface file.")
            return
        settings = self._settings()
        chunked = streamed_generation_enabled()
        backend = self.surface_backend.currentData()

        def task(cancelled, progress):
            def report(message):
                if cancelled():
                    raise TaskCancelledError()
                progress(message)

            return generate_workbench_mesh(
                settings, model=model, surface=surface, path=path, chunked=chunked,
                surface_backend=backend, on_progress=report,
            )

        self.app._start_background_task(
            "rustmech-volume-mesh", "Generating volume mesh...", task, self._accept, self._message,
            busy_widgets=(*self.settings_groups, self.app.mesh_generate_button, self.app.mesh_export_button),
            cancellable=True, reports_progress=True,
        )

    def _accept(self, result):
        self.result = result
        text = f"{result.element_type} | {result.method}\n{result.grid.n_points:,} nodes | {result.grid.n_cells:,} elements"
        if result.discarded_cells:
            text += f"\n{result.discarded_cells:,} disconnected elements discarded"
        self._message(text)
        if self.app.current_mode == MESH_MODE:
            self.app.apply_render_settings(reset_camera=True)

    def _message(self, text):
        self.summary.setText(text)
        self.app.status.setText(text.splitlines()[0])
        self.app.mesh_export_button.setEnabled(self.result is not None)

    def export(self):
        if self.result is None:
            return
        grid = self.result.grid
        selection = select_solid_mesh_export_path(self.app, f"mesh_{self.result.element_type.lower()}")
        if selection is None:
            return
        output, selected_filter = selection

        def write():
            destination = Path(output)
            with TemporaryDirectory(dir=destination.parent) as staging:
                temporary = Path(staging) / destination.name
                write_solid_mesh(grid, str(temporary), selected_filter)
                temporary.replace(destination)
            return destination

        self.app._start_background_task(
            "rustmech-volume-export", "Exporting volume mesh...", write,
            lambda saved: self.app.status.setText(f"Mesh saved: {saved}"), self._message,
            busy_widgets=(self.app.mesh_export_button,),
        )

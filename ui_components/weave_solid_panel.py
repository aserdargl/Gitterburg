"""Weave solid generation, revision checks and shared viewport handoff."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import blake2b

from core.weave_units import MIN_SIZE_MM, SIZE_DECIMALS, measurement
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from services.mesh_auto_spacing_constants import AUTO_MESH_QUALITY_SPACING_FACTORS
from services.mesh_spacing import MESH_SPACING_UNIT_TO_MM
from services.weave_corrections import effective_settings, propose_settings
from .message_dialogs import show_question_box
from .setting_arrows import SettingArrows
from services.weave_solid import SECTIONS, SolidSettingError, SolidSettings, build_weave_solid
from .command_button import configure_command_button
from .command_bar_constants import COMMAND_NEUTRAL, COMMAND_PRIMARY
from .weave_shape_panel import WeaveForm

TASK = "weave-solid"


class SolidImage(QWidget):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        side = min(self.width(), self.height())
        painter.fillRect(self.rect(), self.image.pixelColor(0, 0))
        painter.drawImage((self.width()-side)//2, (self.height()-side)//2,
                          self.image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        painter.end()


class SolidPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor = editor
        self.app = editor.app
        self.builder = builder
        self.group = builder._make_group("Wire and output")
        # Dynamic rows can change visibility even while the section is collapsed.
        content = QWidget()
        self.group.layout().addWidget(content)
        self.layout = QVBoxLayout(content)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(self.group.layout().spacing())
        self.captions = []
        self.section = self.combo(SECTIONS, "Section", "Kesit")
        self.width = self.number("Width (mm)", "Geni\u015flik (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.depth = self.number("Depth (mm)", "Kal\u0131nl\u0131k (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.fill = self.combo(("Solid", "Hollow"), "Interior", "\u0130\u00e7 yap\u0131")
        self.wall = self.number("Wall (mm)", "Et kal\u0131nl\u0131\u011f\u0131 (mm)", MIN_SIZE_MM, 4999, SIZE_DECIMALS)
        self.wall.setValue(.5)
        self.fill.currentIndexChanged.connect(self.changed)
        self.top = self.number("Top scale (%)", "\u00dcst oran (%)", 10, 400, 1)
        self.joint = self.number("Joint dia. (mm)", "Eklem \u00e7ap\u0131 (mm)", 0, 10000, SIZE_DECIMALS)
        self.resolution = self.number("Samples", "\u00d6rnek say\u0131s\u0131", 4, 12, 0)
        self.microns = QLabel()
        self.microns.setWordWrap(True)
        self.layout.addWidget(self.microns)
        self.manual_mm = None
        self.arrows = SettingArrows(self.app)
        self.controls = (self.width, self.depth, self.top, self.joint, self.resolution, self.wall)
        actions = QWidget()
        row = QHBoxLayout(actions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.geometry, self.show, self.generate, self.pull = (QPushButton() for _ in range(4))
        for button, en, tr, action in (
            (self.geometry, "Edit", "D\u00fczenle", lambda: editor.workbench.choose("body", preview=False)),
            (self.show, "Show", "G\u00f6ster", self.display),
            (self.generate, "Generate", "Olu\u015ftur", self.start),
            (self.pull, "Pull", "\u00c7ek", self.pull_surface),
        ):
            self.caption(button, en, tr)
            role = COMMAND_PRIMARY if button is self.generate else COMMAND_NEUTRAL
            configure_command_button(button, bottom=True, role=role)
            button.clicked.connect(action)
            row.addWidget(button)
        row.addStretch()
        self.layout.addWidget(actions)

        self.info = QLabel()
        self.info.setWordWrap(True)
        self.layout.addWidget(self.info)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.layout.addWidget(self.hint)
        self.group.setChecked(False)
        self.group.toggled.connect(self.opened)
        self.section.currentIndexChanged.connect(self.changed)
        for field in self.controls:
            field.valueChanged.connect(self.changed)
        self.image_view = None
        self.image_key = None
        self.key = None
        self.preview_key = None
        self.pending = None
        self.show.setEnabled(False)

    def pull_surface(self):
        self.editor.workbench.choose("body")
        self.editor.body.brush.enabled.setChecked(True)

    def parameters(self):
        return SolidSettings(SECTIONS[self.section.currentIndex()], self.width.value(), self.depth.value(),
                             self.top.value(), self.joint.value(), int(self.resolution.value()), self.manual_mm,
                             self.fill.currentIndex() == 1, self.wall.value())

    def settings(self):
        spec = self.parameters()
        factor = AUTO_MESH_QUALITY_SPACING_FACTORS.get(self.app._auto_mesh_quality(), 1.)
        return effective_settings(spec, factor)

    def sync_mesh(self):
        if self.app.current_mode != "Weave" or not hasattr(self.app, "sticky_mesh_input"):
            return
        auto = self.manual_mm is None
        self.app._set_sticky_mesh_auto_state(auto, True)
        self.app._set_sticky_mesh_value_mm(self.settings().pitch)
        self.app.sticky_mesh_input.setEnabled(not auto)
        self.resolution.setEnabled(auto)

    def set_mesh(self, spacing):
        if spacing != self.manual_mm:
            self.manual_mm = spacing
            self.sync_mesh()
            self.invalidate()

    def restore(self, data):
        spec = SolidSettings(**data)
        self.manual_mm = spec.mesh_mm
        with QSignalBlocker(self.fill):
            self.fill.setCurrentIndex(int(spec.hollow))
        with QSignalBlocker(self.section):
            self.section.setCurrentIndex(SECTIONS.index(spec.section))
        for field, value in zip(self.controls, (spec.width, spec.depth, spec.top, spec.joint, spec.resolution, spec.wall)):
            with QSignalBlocker(field):
                field.setValue(value)
        self.sync_mesh()
        self.invalidate()

    def language(self, tr):
        self.tr = tr
        self.pull.setToolTip("Y\u00fczeyi \u00e7ek" if tr else "Pull surface")
        self.group.setTitle("Tel ve \u00e7\u0131kt\u0131" if tr else "Wire and output")
        for label, en, turkish in self.captions:
            label.setText(turkish if tr else en)
        self.fill.setItemText(0, "Dolu" if tr else "Solid")
        self.fill.setItemText(1, "\u0130\u00e7i bo\u015f" if tr else "Hollow")
        names = ("Daire", "Elips", "Kare", "Dikd\u00f6rtgen") if tr else SECTIONS
        for i, name in enumerate(names):
            self.section.setItemText(i, name)
        tip = (
            "Otomatik a\u011fda en ince tel kesitindeki aral\u0131k say\u0131s\u0131d\u0131r. "
            "Orta kalitede 2 mm \u00e7ap ve 5 \u00f6rnek, 0,4 mm a\u011f aral\u0131\u011f\u0131 verir. "
            "Daha fazla \u00f6rnek daha ince ayr\u0131nt\u0131, daha uzun s\u00fcre ve daha fazla bellek gerektirir. "
            "Elle ayarda alttaki a\u011f aral\u0131\u011f\u0131 kullan\u0131l\u0131r."
            if tr else "Grid intervals across the thinnest strand section with Auto Mesh. "
            "At Moderate quality, a 2 mm diameter and 5 samples give 0.4 mm spacing. "
            "More samples capture finer detail but require more time and memory. "
            "Manual mode uses the spacing in the bottom bar.")
        for widget in (self.resolution, self.resolution.caption, self.resolution.parentWidget()):
            widget.setToolTip(tip)
        self.resolution.setAccessibleDescription(tip)
        self.hint.setText(
            "Kesit +Z boyunca \u00fcst orana ula\u015f\u0131r. Eklem \u00e7ap\u0131 0 ise k\u00fcre eklenmez. "
            "\u00d6rnek say\u0131s\u0131 en ince kesit boyunca \u00e7\u00f6z\u00fcn\u00fcrl\u00fc\u011f\u00fc belirler. Temas eden teller birle\u015fir."
            if tr else "Section scales toward +Z. Zero joint diameter omits node spheres. "
            "Samples control resolution across the thinnest section. Touching strands fuse.")
        self.labels()

    def labels(self):
        section = self.settings().section
        sizes = [self.width.value()]
        if section in ("Ellipse", "Rectangle"):
            sizes.append(self.depth.value())
        text = " \u00d7 ".join(f"{x*1000:g}" for x in sizes) + " \u00b5m"
        if self.fill.currentIndex():
            text += ("   /   Et " if self.tr else "   /   Wall ") + f"{self.wall.value()*1000:g} \u00b5m"
        self.microns.setText(text)
        self.microns.setVisible(self.editor.unit == "mm" and (min(sizes) < 1 or self.fill.currentIndex() == 1 and self.wall.value() < .1))
        self.wall.parentWidget().setVisible(self.fill.currentIndex() == 1)
        self.depth.parentWidget().setVisible(section in ("Ellipse", "Rectangle"))
        if section == "Circle":
            self.width.caption.setText("\u00c7ap (mm)" if self.tr else "Diameter (mm)")
        else:
            self.width.caption.setText("Geni\u015flik (mm)" if self.tr else "Width (mm)")

    def opened(self, visible):
        if visible:
            self.labels()
            self.show.setEnabled(self.current())

    def changed(self):
        self.sync_mesh()
        self.labels()
        if self.editor.links.data["mode"] == "Contact":
            self.editor.refresh()
        self.invalidate()

    def paths(self):
        e = self.editor
        for edge in sorted(e.edges):
            yield e.woven[edge] if edge in e.woven else e.nodes[list(edge)]
        yield from e.curves.values()

    def reference_body(self, *, include_cage=True):
        e=self.editor
        return dict(shape=e.shape,size=e.size,profile=e.effective_profile,
                    axis="XYZ"[e.order[-1]],polar=e.topology.get("polar",(0,0)),
                    exponent=e.options["exponent"],waist=e.options["waist"],
                    wrap=e.wrap.effective() if e.shape=="Wrap" else None,
                    sketch=e.sketch.spec,
                    cage=e.ffd.deformation() if include_cage else None)

    def fingerprint(self):
        digest = blake2b(digest_size=16)
        digest.update(repr(self.settings()).encode())
        digest.update(repr(self.editor.advanced.solid_options()).encode())
        body=self.reference_body()
        cage=body.pop("cage")
        if cage is not None:
            for data in (*cage[0], *cage[1:]):
                digest.update(data.tobytes())
        digest.update(repr(body).encode())
        for plate in self.editor.advanced.plates():
            digest.update(repr(plate).encode())
        links = self.editor.links
        if links.welds is not None:
            digest.update(links.welds.tobytes())
            digest.update(repr(links.data["diameter"]).encode())
        for path in self.paths():
            digest.update(len(path).to_bytes(8, "little"))
            digest.update(path.tobytes())
        return digest.hexdigest()

    def current(self):
        model = getattr(self.app, "current_model", None)
        return bool(self.key and model is not None and model.profile.get("weave_key") == self.key
                    and (self.preview_key or self.key) == self.fingerprint())

    def check_geometry(self):
        if (self.pending or self.key) and self.fingerprint() != (self.preview_key or self.pending or self.key):
            self.invalidate()

    def invalidate(self):
        self.arrows.stop()
        if self.pending:
            self.app.cancel_background_key(TASK)
        if self.key and self.app.current_mode == "Weave":
            self.edit()
        self.key = self.pending = None
        self.preview_key = None
        self.show.setEnabled(False)
        self.info.clear()
        if hasattr(self.editor,"advanced"):
            self.editor.advanced.clear_results()

    def edit(self):
        self.app.right_preview_stack.setCurrentWidget(self.editor.view)

    def offer_correction(self, message, kind, chunk_option, original, proposed):
        app = self.app
        tr = self.tr
        if kind == "grid":
            if original.mesh_mm is not None:
                message = ("Izgara \u00e7ok b\u00fcy\u00fck. A\u011f aral\u0131\u011f\u0131n\u0131 art\u0131r\u0131n." if tr else
                           "Grid too large. Increase mesh spacing.")
            elif tr:
                message = ("Izgara \u00e7ok b\u00fcy\u00fck. \u00d6rnek say\u0131s\u0131n\u0131 azalt\u0131n "
                           "veya tel kal\u0131nl\u0131\u011f\u0131n\u0131 art\u0131r\u0131n.")
            else:
                message = "Grid too large. Reduce Samples or increase strand thickness."
        fields = []
        changes = []
        for name in ("resolution", "width", "depth", "wall", "mesh_mm"):
            old = getattr(original, name)
            new = getattr(proposed, name) if proposed else old
            if old == new:
                continue
            if name == "mesh_mm":
                field = app.sticky_mesh_input
                label = "A\u011f aral\u0131\u011f\u0131 (mm)" if tr else "Mesh spacing (mm)"
            else:
                field = getattr(self, name)
                label = field.caption.text()
            fields.append(field)
            if name != "resolution":
                old *= self.editor.unit_factor
                new *= self.editor.unit_factor
                label = label.replace("(mm)", f"({self.editor.unit})")
            changes.append(f"{label}   {old:.8g} \u2192 {new:.8g}")
        if not fields:
            if kind == "wall":
                fields = [self.wall, self.width]
            elif original.mesh_mm is not None:
                fields = [app.sticky_mesh_input]
            else:
                fields = [self.resolution, self.width]
                if original.hollow:
                    fields.append(self.wall)
        if kind == "grid" and original.mesh_mm is None:
            for dimension in (self.width, self.depth):
                if dimension.isVisible() and dimension not in fields:
                    fields.append(dimension)
        if chunk_option:
            message += (" Par\u00e7al\u0131 Mod'u da a\u00e7abilirsiniz." if tr else
                        " You can also enable Chunked Mode.")
            fields.append(app.chunked_generation.button)
        if not self.group.isVisible():
            self.editor.workbench.choose("solid", preview=False)
        if fields[0] in self.controls:
            self.editor.workbench.scroll.ensureWidgetVisible(fields[0], 10, 36)
        self.info.setText(message)
        app.status.setText(message)
        self.arrows.start(fields)
        if not proposed:
            self.arrows.finish()
            return
        question = "Ayarlar\u0131 otomatik d\u00fczenleyeyim mi?" if tr else "Adjust these settings automatically?"
        detail = "\n".join(changes)
        if chunk_option:
            detail += "\n\n" + ("Par\u00e7al\u0131 Mod de\u011fi\u015fmeyecek." if tr else
                                 "Chunked Mode will stay off.")
        answer = show_question_box(app, "Weave", message + "\n\n" + question,
                                   informative_text=detail, default_button=QMessageBox.No)
        self.arrows.finish()
        if answer != QMessageBox.Yes or app.current_mode != "Weave" or self.parameters() != original:
            return
        self.restore(asdict(proposed))
        self.changed()
        status = ("Ayarlar g\u00fcncellendi. Yeniden olu\u015fturun." if tr else
                  "Settings updated. Generate again to rebuild the solid.")
        self.info.setText(status)
        app.status.setText(status)

    def start(self):
        self.arrows.stop()
        self.editor.preview_through(None)
        paths = [p.copy() for p in self.paths()]
        if not paths:
            self.info.setText("En az bir tel ekleyin." if self.tr else "Add at least one strand.")
            return
        if "network" not in self.editor.features:
            self.editor.add_features(["network"])
            self.editor.workbench.sync()
            self.editor.view.update()
        original = self.parameters()
        factor = AUTO_MESH_QUALITY_SPACING_FACTORS.get(self.app._auto_mesh_quality(), 1.)
        spec = effective_settings(original, factor)
        unit = self.app._sticky_mesh_unit()
        step = MESH_SPACING_UNIT_TO_MM[unit] * 10**-self.app.sticky_mesh_input.decimals()
        reference_body=deepcopy(self.reference_body())
        design = deepcopy(self.editor.advanced.solid_options())
        plates = self.editor.advanced.plates()
        links = self.editor.links
        welds = None if links.welds is None else (links.welds.copy(), links.data["diameter"])
        key = self.fingerprint()
        previous = self.app.current_model
        chunked = self.app.chunked_generation.button.isChecked()
        self.pending = key
        message = "Kat\u0131 olu\u015fturuluyor..." if self.tr else "Generating solid..."
        self.info.setText(message)

        fallback = self.app.plotter is None
        camera = tuple(v.copy() for v in self.editor.view.camera_axes())

        def build(cancel, report):
            options = dict(chunked=chunked, cancel=cancel, welds=welds, design=design, plates=plates)
            try:
                model = build_weave_solid(paths, spec, progress=report, reference_body=reference_body, **options)
            except SolidSettingError as error:
                issue = error.with_traceback(None)
            else:
                issue = None
            if issue:
                # Release the failed mesh traceback before checking candidate grids.
                proposed = propose_settings(paths, original, issue, factor, step, **options)
                return issue, proposed
            if not fallback:
                return model, None
            from services.weave_preview import solid_preview
            report("Weave  97%")
            return model, solid_preview(model, camera, cancel)

        def done(result):
            self.pending = None
            if self.app.current_mode != "Weave" or self.fingerprint() != key or self.app.current_model is not previous:
                self.info.clear()
                return
            if isinstance(result[0], SolidSettingError):
                issue, proposed = result
                if chunked == self.app.chunked_generation.button.isChecked() and original == self.parameters():
                    self.offer_correction(str(issue), issue.kind, issue.chunk_option, original, proposed)
                else:
                    self.info.clear()
                return
            model, image = result
            model.profile["weave_key"] = key
            self.key = key
            self.app.current_model = model
            self.app.current_model_is_visual_preview = False
            self.app.current_model_is_direct_geometry = True
            self.app.current_product_cache_key = "weave:" + key
            self.app.current_mesh = None
            self.app.current_mesh_parts = []
            self.app._prepare_current_mesh_for_render()
            if image is not None:
                if self.image_view is None:
                    self.image_view = SolidImage()
                    self.app.right_preview_stack.addWidget(self.image_view)
                h, w, _ = image.shape
                self.image_view.image = QImage(image.data, w, h, image.strides[0], QImage.Format_RGB888).copy()
                self.image_key = key
                self.image_view.update()
            self.show.setEnabled(True)
            self.editor.advanced.summary()
            if self.editor.workbench.current in ("network", "solid"):
                self.display()
            else:
                self.info.clear()

        def failed(reason):
            self.pending = None
            self.info.setText(str(reason))
            self.app.status.setText(str(reason))

        self.app.submit_background(TASK, build, done, failed, self.info.setText,
                                   status=message, reports_progress=True)

    def measurements(self, model):
        e = self.editor
        label = "Kapal\u0131 a\u011f" if self.tr else "Closed mesh"
        return (f"{label}   {measurement(model.stats.solid_volume*e.unit_factor**3)} {e.unit}\u00b3\n"
                   f"{measurement(model.stats.surface_area*e.unit_factor**2)} {e.unit}\u00b2   /   {e.length_text(model.profile['mesh_pitch'])}")

    def refresh_measurements(self):
        if self.current() and self.info.text().startswith(("Closed mesh", "Kapal\u0131 a\u011f")):
            lines = self.info.text().splitlines()[2:]
            self.info.setText("\n".join([self.measurements(self.app.current_model), *lines]))

    def display(self):
        if not self.current():
            self.invalidate()
            return
        model = self.app.current_model
        message = self.measurements(model)
        if self.app.current_mesh is not None and self.app.plotter is not None:
            self.app._hide_visual_preview()
            self.app.right_preview_stack.setCurrentWidget(self.app.geometry_preview_panel)
            result = self.app._apply_current_render_settings(True)
            if not result.viewport_available:
                self.edit()
                message += "\n" + str(result.error)
        elif self.image_view is not None and self.image_key == self.key:
            self.app.right_preview_stack.setCurrentWidget(self.image_view)
            message += "\n" + ("Sabit g\u00f6r\u00fcn\u00fcm" if self.tr else "Static preview")
        else:
            message += "\n" + ("3B g\u00f6r\u00fcn\u00fcm kullan\u0131lam\u0131yor." if self.tr else "3D viewport unavailable.")
        self.info.setText(message)
        self.app.status.setText(message.replace("\n", "   "))

    def snapshot(self):
        return asdict(self.parameters())

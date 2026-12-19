from pathlib import Path

from PySide6.QtCore import QRect, Qt, QUrl, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QVBoxLayout,
)

from services.academic_notes import build_academic_notes_text
from services.window_size_state import bind_window_size_state

from constants import (
    C_BG_SOFT, C_BTN_BLUE, C_TEXT_BLUE, ABOUT_DIALOG_INITIAL_SIDE,
    ABOUT_DIALOG_MIN_SIDE,
    MATERIAL_COLOR_DEFAULT_BUTTON_TEXT,
    MATERIAL_COLOR_DEFAULT_BUTTON_TEXT_TR,
    WINDOW_GEOMETRY_KEY_ACADEMICS_DIALOG,
    WINDOW_GEOMETRY_KEY_ABOUT_DIALOG,
)
from localization import (
    PAGE_TITLES, FIELD_LABELS, UI_LABELS,
)
from resources import audio_asset_path, brand_asset_path
from version_display import app_version_title
from ui_components.app_bootstrap_components import AboutDialog, AboutImageLabel
from ui_components.language_update_helpers import (
    apply_mode_page_language,
    apply_sequential_region_language,
    apply_texture_studio_language,
)
from services.model_service_constants import CORE_LAYERS_MODE, CORE_LAYER_HEIGHT_Z_KEY
from services.dimension_label_text import (
    CYLINDER_HEIGHT_Z_LABEL,
    GEOMETRY_HEIGHT_Z_LABEL,
    GEOMETRY_LENGTH_X_LABEL,
    GEOMETRY_WIDTH_Y_LABEL,
    SAMPLE_HEIGHT_Z_LABEL,
    SAMPLE_LENGTH_X_LABEL,
    SAMPLE_WIDTH_Y_LABEL,
    translated_dimension_label,
)
from ui_components.compact_button_tooltips import set_button_purpose
from ui_components.icon_button_constants import IconName, header_icon_purpose
from ui_components.render_camera_constants import CAMERA_VIEW_BUTTON_LABELS, RENDER_VIEW_BUTTON_TOOLTIP

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
from app_version_fallback import APP_VERSION

class MainWindowLanguageAudioMixin:
        def _height_input_key(self, mode: str) -> str:
            for key in self._height_input_key_candidates(mode):
                if key in self.inputs:
                    return key
            return f"{mode}_lz"

        def _height_input_key_candidates(self, mode: str) -> tuple[str, ...]:
            standard_key = f"{mode}_lz"
            if mode == CORE_LAYERS_MODE:
                return (f"{mode}_{CORE_LAYER_HEIGHT_Z_KEY}", standard_key)
            return (standard_key,)

        def _set_height_label(self, height_meta: dict, text: str, height_key: str) -> None:
            label = height_meta.get("label")
            if label is not None:
                label.setText(self._height_label_text(text, height_key))

        def _height_label_text(self, text: str, height_key: str) -> str:
            return text

        def _sync_global_height_row(self, height_meta: dict, height_widget, height_key: str) -> None:
            return

        def update_radius_state(self, mode: str) -> None:
            boundary = self.inputs[f"{mode}_bound"].currentText()
            height_key = self._height_input_key(mode)
            radius_widget = self.inputs[f"{mode}_radius"]
            length_widget = self.inputs[f"{mode}_lx"]
            width_widget = self.inputs[f"{mode}_ly"]
            height_widget = self.inputs.get(height_key)
            radius_meta = self.input_meta[f"{mode}_radius"]
            length_meta = self.input_meta[f"{mode}_lx"]
            width_meta = self.input_meta[f"{mode}_ly"]
            height_meta = self.input_meta.get(height_key)
            is_tr = self.current_language == "TR"

            if boundary == "Cuboid" or (self.imported_geometry is not None and boundary == self.imported_geometry.name):
                radius_widget.setEnabled(False)
                length_widget.setEnabled(True)
                width_widget.setEnabled(True)
                self._set_optional_height_enabled(height_widget, True)
                radius_meta["row"].setVisible(False)
                length_meta["row"].setVisible(True)
                width_meta["row"].setVisible(True)
                self._set_optional_height_visible(height_meta, True)
                if self.imported_geometry is not None and boundary == self.imported_geometry.name:
                    length_meta["label"].setText(translated_dimension_label(GEOMETRY_LENGTH_X_LABEL, is_tr))
                    width_meta["label"].setText(translated_dimension_label(GEOMETRY_WIDTH_Y_LABEL, is_tr))
                    self._set_optional_height_label(
                        height_meta,
                        translated_dimension_label(GEOMETRY_HEIGHT_Z_LABEL, is_tr),
                        height_key,
                    )
                else:
                    length_meta["label"].setText(translated_dimension_label(SAMPLE_LENGTH_X_LABEL, is_tr))
                    width_meta["label"].setText(translated_dimension_label(SAMPLE_WIDTH_Y_LABEL, is_tr))
                    self._set_optional_height_label(
                        height_meta,
                        translated_dimension_label(SAMPLE_HEIGHT_Z_LABEL, is_tr),
                        height_key,
                    )
                radius_meta["label"].setText("Yaricap" if is_tr else "Radius")
            elif boundary == "Cylindrical":
                radius_widget.setEnabled(True)
                length_widget.setEnabled(False)
                width_widget.setEnabled(False)
                self._set_optional_height_enabled(height_widget, True)
                radius_meta["row"].setVisible(True)
                length_meta["row"].setVisible(False)
                width_meta["row"].setVisible(False)
                self._set_optional_height_visible(height_meta, True)
                radius_meta["label"].setText("Silindir Yaricapi" if is_tr else "Cylinder Radius")
                self._set_optional_height_label(
                    height_meta,
                    translated_dimension_label(CYLINDER_HEIGHT_Z_LABEL, is_tr),
                    height_key,
                )
            else:
                radius_widget.setEnabled(True)
                length_widget.setEnabled(False)
                width_widget.setEnabled(False)
                self._set_optional_height_enabled(height_widget, False)
                radius_meta["row"].setVisible(True)
                length_meta["row"].setVisible(False)
                width_meta["row"].setVisible(False)
                self._set_optional_height_visible(height_meta, False)
                radius_meta["label"].setText("Kure Yaricapi" if is_tr else "Sphere Radius")
            if height_meta is not None and height_widget is not None:
                self._sync_global_height_row(height_meta, height_widget, height_key)

            page_builder = getattr(self, "page_builder", None)
            if hasattr(page_builder, "_update_coord_note"):
                page_builder._update_coord_note(mode)
            if hasattr(page_builder, "_update_twist_ui_for_mode"):
                page_builder._update_twist_ui_for_mode(mode)

        def _set_optional_height_enabled(self, height_widget, enabled: bool) -> None:
            if height_widget is not None:
                height_widget.setEnabled(enabled)

        def _set_optional_height_visible(self, height_meta: dict | None, visible: bool) -> None:
            if height_meta is not None:
                height_meta["row"].setVisible(visible)

        def _set_optional_height_label(self, height_meta: dict | None, text: str, height_key: str) -> None:
            if height_meta is not None:
                self._set_height_label(height_meta, text, height_key)

        def set_language(self, language: str) -> None:
            self.current_language = language
            self.apply_language()

        def _refresh_header_icon_purposes(self) -> None:
            for button in self.findChildren(QPushButton, "outputIconButton"):
                label = "Cikti" if self.current_language == "TR" else "Output"
                set_button_purpose(button, label)
            actions = {
                IconName.OPEN_PROJECT: self.btn_open_project,
                IconName.SAVE_PROJECT: self.btn_save_project,
                IconName.UPLOAD_GEOMETRY: self.btn_upload_geometry,
                IconName.NEW_PROJECT: self.btn_clear_geometry,
                IconName.SETTINGS: self.btn_settings,
            }
            for icon, button in actions.items():
                set_button_purpose(button, header_icon_purpose(icon, self.current_language))

        def apply_language(self) -> None:
            from ui_components.gui_slices import drain_slices

            drain_slices(self.apply_language_steps())

        def apply_language_steps(self) -> None:
            self.refresh_workspace_object_labels()
            if hasattr(self, "anatomy_panel"):
                self.anatomy_panel.language()
            for tree in getattr(self, "family_trees", {}).values():
                tree.set_language(self.current_language)
            yield
            ui = UI_LABELS[self.current_language]
            yield
            section_titles = PAGE_TITLES[self.current_language]
            yield
            field_labels = FIELD_LABELS.get(self.current_language, {})
            yield
            is_tr = self.current_language == "TR"
            yield
            self.setWindowTitle(app_version_title())
            yield
            self.title_label.setText(self.brand.display_name)
            yield
            self.subtitle_label.setText(ui["app_subtitle"])
            yield
            self._refresh_header_icon_purposes()
            if hasattr(self, "window_pin_button"):
                self.window_pin_button.refresh_language()
            yield
            if hasattr(self, "btn_academics"):
                self.btn_academics.setText("Science")
            yield
            if self.imported_geometry is None:
                self.imported_geometry_label.setText("")
                self.imported_geometry_label.hide()
            else:
                self.imported_geometry_label.show()
            yield
            self.btn_about.setToolTip(self.tr("about"))
            self.btn_about.setAccessibleName(self.tr("about"))
            self.workbench_toolbar.fit_navigation()
            yield
            self.status.setText("")
            yield
            self.preview_hint.setText(self._empty_preview_text())
            yield
            self.view_group.setTitle(field_labels.get("View", "View"))
            yield
            self.display_group.setTitle(f"{ui.get('display_panel', 'Display')} >")
            yield
            self.gradient_button.setText(ui["gradient_button"])
            yield
            if hasattr(self, "_update_scalar_palette_button_state"):
                self._update_scalar_palette_button_state()
            yield
            if hasattr(self, "csa_button"):
                self.csa_button.setText("CSA")
            yield
            if hasattr(self, "field_view_button"):
                self.field_view_button.setText("Field")
            yield
            self.section_button.setText("Kesit" if is_tr else "Section")
            yield
            if hasattr(self, "sticky_generate_btn"):
                self.sticky_generate_btn.setText(ui["generate"])
                for button in getattr(self, "surface_mesh_edge_buttons", []) or []:
                    button.setText("Mesh")
                self.sticky_save_btn.setText(ui["save_stl"])
                if hasattr(self, "sticky_cad_mesh_btn"):
                    self._style_sticky_cad_mesh_button(bool(getattr(self, "general_cad_mesh_enabled", False)))
            yield
            if hasattr(self, "status_stop_button"):
                self.status_stop_button.setText(ui["stop_operation"])
            yield
            if hasattr(self, "_gradient_helical_button"):
                self._gradient_helical_button.setText(field_labels.get("Helical", "Helical"))
            yield
            if hasattr(self, "_gradient_soft_button"):
                self._gradient_soft_button.setText(field_labels.get("Soft", "Soft"))
            yield
            self._apply_appearance_dialog_language(ui, field_labels, is_tr)
            yield
            if self.theme_dialog is not None:
                self.theme_dialog.setWindowTitle("Tema Ayarlari" if is_tr else "Theme Settings")
                usage_group = getattr(self, "usage_statistics_group", None)
                if usage_group is not None:
                    from ui_components.usage_tracking import refresh_usage_settings_language
                    refresh_usage_settings_language(usage_group, is_tr)
                self._apply_update_alert_styles()
            yield
            dialog = getattr(self, "section_control_dialog", None)
            yield
            if dialog is not None:
                dialog.apply_language(is_tr)
            yield
            for name, btn in self.view_buttons.items():
                set_button_purpose(btn, field_labels.get(name, CAMERA_VIEW_BUTTON_LABELS[name]))
            set_button_purpose(self.view_rotate_minus_btn, "Gorunumu sola dondur" if is_tr else "Rotate view left")
            set_button_purpose(self.view_rotate_plus_btn, "Gorunumu saga dondur" if is_tr else "Rotate view right")
            self.perspective_button.setText("Perspektif" if is_tr else "Perspective")
            set_button_purpose(
                self.perspective_button,
                "Perspektif ve ortografik gorunum arasinda gecis yap" if is_tr
                else "Switch between perspective and orthographic projection",
            )
            set_button_purpose(self.render_button, "Gelismis render onizlemesini ac" if is_tr else RENDER_VIEW_BUTTON_TOOLTIP)
            yield
            for name, btn in getattr(self, "viewport_view_buttons", {}).items():
                btn.setText(field_labels.get(name, name))
            yield
            if self.sequential_pages["Hybrid"].apply_button is not None:
                self.sequential_pages["Hybrid"].apply_button.setText("Uygula" if self.current_language == "TR" else "Apply")
            yield
            if hasattr(self.page_builder, "_refresh_coordinate_selector_texts"):
                self.page_builder._refresh_coordinate_selector_texts()
            yield
            if hasattr(self, "graded_mode_buttons"):
                self.graded_mode_buttons["mm"].setText("Milimetre" if self.current_language == "TR" else "Millimeters")
                self.graded_mode_buttons["count"].setText("Unit Cell")
                self.page_builder._refresh_graded_mode_buttons()
            yield
            self._update_gradient_button_state()
            yield

            for key, meta in self.input_meta.items():
                base_text = meta.get("base_text", "")
                if meta.get("label") is not None:
                    meta["label"].setText(field_labels.get(base_text, base_text))
            yield
            apply_sequential_region_language(self, ui, is_tr)
            yield

            apply_texture_studio_language(self, is_tr)
            yield
            apply_mode_page_language(self, ui, section_titles)
            for inspector in self._grouped_inspectors.values():
                inspector.set_language(self.current_language)
            for controls, attribute in ((getattr(self, "sla_slicer_controls", None), "plate"),
                                        (getattr(self, "orca_slicer_controls", None), "groups")):
                plate = getattr(controls, attribute, None)
                if plate is not None:
                    plate.set_frame_number_language(ui)
            self.chunked_generation._sync_toggle_label()
            self.rustmech_export_action.setText("RustMech'e gonder" if is_tr else "Send to RustMech")
            export_label = "Disa aktar" if is_tr else "Export"
            self.sticky_output_btn.setText("Aktar" if is_tr else export_label)
            self.sticky_output_btn.setToolTip(export_label)
            self.sticky_output_btn.setAccessibleName(export_label)
            if hasattr(self, "workspace_commands"):
                self.workspace_commands.sync()
            yield
            yield from self._normalize_button_layout_steps()
            self.feature_workbench.command_bar._fit_commands()

        def _apply_appearance_dialog_language(self, ui, field_labels, is_tr: bool) -> None:
            if self.appearance_dialog is None:
                return
            self.color_label.setText(ui["color"])
            self.tone_label.setText(ui["tone"])
            self.lighting_label.setText(ui["lighting"])
            self.appearance_dialog.setWindowTitle(ui.get("display_panel", "Display"))
            self.appearance_dialog_group.setTitle(ui.get("display_panel", "Display"))
            self._apply_appearance_control_language(field_labels, is_tr)

        def _apply_appearance_control_language(self, field_labels, is_tr: bool) -> None:
            self._sync_material_color_controls()
            self.color_default_button.setText(
                MATERIAL_COLOR_DEFAULT_BUTTON_TEXT_TR if is_tr else MATERIAL_COLOR_DEFAULT_BUTTON_TEXT
            )
            self.section_group.setTitle("Kesit" if is_tr else "Section Cut")
            self.section_toggle.setText("Kesit" if is_tr else "Section")
            self.color_pick_button.setText("Renk" if is_tr else "Color")
            self.section_controls_button.setText("Hassas ayar" if is_tr else "Fine Controls")
            self._apply_appearance_field_language(field_labels)

        def _apply_appearance_field_language(self, field_labels) -> None:
            self.roughness_label.setText(field_labels.get("Roughness", "Roughness"))
            self.metallic_label.setText(field_labels.get("Metallic", "Metallic"))
            self.light_az_label.setText(field_labels.get("Light Az.", "Light Az."))
            self.light_el_label.setText(field_labels.get("Light El.", "Light El."))
            self.presets_label.setText(field_labels.get("Presets", "Presets"))
            for name, button in self.light_preset_buttons.items():
                button.setText(field_labels.get(name, name))

        def _init_audio_players(self) -> None:
            self._music_tracks = self._scan_audio_tracks(audio_asset_path("music"))
            self._about_tracks = self._scan_audio_tracks(audio_asset_path("about"))

            self._music_output = QAudioOutput(self)
            self._music_output.setVolume(0.35)
            self._music_player = QMediaPlayer(self)
            self._music_player.setAudioOutput(self._music_output)
            self._music_player.mediaStatusChanged.connect(self._handle_music_status)

            self._about_audio_output = QAudioOutput(self)
            self._about_audio_output.setVolume(0.45)
            self._about_music_player = QMediaPlayer(self)
            self._about_music_player.setAudioOutput(self._about_audio_output)
            self._about_music_player.mediaStatusChanged.connect(self._handle_about_music_status)
            self._refresh_sound_button()

        def _ensure_audio_players(self) -> None:
            if getattr(self, "_music_player", None) is None:
                self._init_audio_players()

        @staticmethod
        def _scan_audio_tracks(folder: Path) -> list[Path]:
            extensions = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac"}
            if not folder.exists():
                return []
            return sorted(path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in extensions)

        def _refresh_audio_tracks(self) -> None:
            self._music_tracks = self._scan_audio_tracks(audio_asset_path("music"))
            self._about_tracks = self._scan_audio_tracks(audio_asset_path("about"))
            if self._music_tracks:
                self._music_index %= len(self._music_tracks)
            else:
                self._music_index = 0
            if self._about_tracks:
                self._about_music_index %= len(self._about_tracks)
            else:
                self._about_music_index = 0

        def _refresh_sound_button(self) -> None:
            button = getattr(self, "sound_button", None)
            if button is None:
                return
            button.blockSignals(True)
            button.setChecked(bool(self.music_enabled))
            button.blockSignals(False)
            button.setIcon(
                self.style().standardIcon(
                    QStyle.StandardPixmap.SP_MediaVolume if self.music_enabled else QStyle.StandardPixmap.SP_MediaVolumeMuted
                )
            )
            button.setToolTip("Music on" if self.music_enabled else "Music off")

        def toggle_music(self, checked: bool) -> None:
            self._ensure_audio_players()
            self.music_enabled = bool(checked)
            self._refresh_audio_tracks()
            self._refresh_sound_button()
            if self.music_enabled:
                if self._about_music_active:
                    self.status.setText("Music will resume after About closes.")
                    return
                self._play_next_music_track()
            else:
                self._music_player.stop()
                self.status.setText("Music off.")

        def _play_next_music_track(self) -> None:
            self._ensure_audio_players()
            if not self.music_enabled:
                return
            self._refresh_audio_tracks()
            if not self._music_tracks:
                self.status.setText("No music files found in assets/audio/music.")
                return
            track = self._music_tracks[self._music_index % len(self._music_tracks)]
            self._music_index = (self._music_index + 1) % len(self._music_tracks)
            self._music_player.setSource(QUrl.fromLocalFile(str(track)))
            self._music_player.play()
            self.status.setText(f"Music: {track.name}")

        @Slot(QMediaPlayer.MediaStatus)
        def _handle_music_status(self, status: QMediaPlayer.MediaStatus) -> None:
            if status == QMediaPlayer.MediaStatus.EndOfMedia and self.music_enabled and not self._about_music_active:
                self._play_next_music_track()

        def _play_about_music(self) -> None:
            self._ensure_audio_players()
            self._refresh_audio_tracks()
            self._about_music_active = True
            self._music_player.stop()
            if not self._about_tracks:
                return
            track = self._about_tracks[self._about_music_index % len(self._about_tracks)]
            self._about_music_index = (self._about_music_index + 1) % len(self._about_tracks)
            self._about_music_player.setSource(QUrl.fromLocalFile(str(track)))
            self._about_music_player.play()

        def _stop_about_music(self) -> None:
            if getattr(self, "_about_music_player", None) is None:
                self._about_music_active = False
                return
            self._about_music_player.stop()
            self._about_music_active = False
            if self.music_enabled:
                self._play_next_music_track()

        @Slot(QMediaPlayer.MediaStatus)
        def _handle_about_music_status(self, status: QMediaPlayer.MediaStatus) -> None:
            if status != QMediaPlayer.MediaStatus.EndOfMedia or not self._about_music_active:
                return
            if self._about_tracks:
                self._play_about_music()

        def show_about(self) -> None:
            about_image = QPixmap(
                str(brand_asset_path(self.brand.about_relative_path)),
            )
            if about_image.isNull():
                return
            dialog = AboutDialog(about_image.size(), ABOUT_DIALOG_INITIAL_SIDE, ABOUT_DIALOG_MIN_SIDE, self)
            dialog.setWindowTitle(app_version_title())
            bind_window_size_state(dialog, WINDOW_GEOMETRY_KEY_ABOUT_DIALOG)

            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            image_label = AboutImageLabel(
                "aserdarguldibi@karabuk.edu.tr",
                QRect(455, 575, 445, 45),
            )
            image_label.set_source_pixmap(about_image)
            layout.addWidget(image_label)

            self._play_about_music()
            try:
                dialog.exec()
            finally:
                self._stop_about_music()
                dialog.deleteLater()

        def show_academics(self) -> None:
            dialog = QDialog(self)
            dialog.setWindowTitle("Science")
            dialog.resize(780, 620)
            dialog.setStyleSheet(f"background-color: {C_BG_SOFT};")
            bind_window_size_state(dialog, WINDOW_GEOMETRY_KEY_ACADEMICS_DIALOG)

            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(18, 18, 18, 18)
            layout.setSpacing(10)

            header = QLabel("Science")
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
            header.setStyleSheet(f"color: {C_TEXT_BLUE}; font-size: 22px; font-weight: 700;")
            layout.addWidget(header)

            subtitle = QLabel("Calculation notes, visualization meanings, merge methods, and lattice equations.")
            subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            subtitle.setWordWrap(True)
            subtitle.setStyleSheet("color: #4A5568; font-size: 12px;")
            layout.addWidget(subtitle)

            text = QPlainTextEdit()
            text.setReadOnly(True)
            text.setPlainText(build_academic_notes_text())
            text.setStyleSheet(
                "QPlainTextEdit { background: #FFFFFF; color: #172033; border: 1px solid #C9D3DF; "
                "border-radius: 6px; padding: 8px; font-family: Consolas, 'Courier New', monospace; font-size: 10pt; }"
            )
            layout.addWidget(text, 1)

            close_btn = QPushButton("Close")
            close_btn.setFixedHeight(35)
            close_btn.setStyleSheet(
                f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; border-radius: 6px; padding: 0px; }}"
                "QPushButton:pressed { padding: 0px; }"
            )
            close_btn.clicked.connect(dialog.accept)
            layout.addWidget(close_btn)

            dialog.exec()

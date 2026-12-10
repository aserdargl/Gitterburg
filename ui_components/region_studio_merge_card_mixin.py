from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit


class RegionStudioMergeCardMixin:
            def _region_studio_update_merge_titles(self) -> None:
                project = self.app.region_studio_project
                controls = getattr(self.app, "region_studio_controls", [])
                names = []
                for index, recipe in enumerate(project.regions):
                    name = recipe.name
                    if index < len(controls):
                        widget = controls[index].get("name")
                        if isinstance(widget, QLineEdit) and widget.text().strip():
                            name = widget.text().strip()
                            recipe.name = name
                    names.append(name)
                for index, transition in enumerate(project.transitions):
                    merge_controls = getattr(self.app, "region_studio_merge_controls", [])
                    if index < len(merge_controls):
                        left_combo = merge_controls[index].get("left")
                        right_combo = merge_controls[index].get("right")
                        if isinstance(left_combo, QComboBox):
                            transition.left = left_combo.currentData() or left_combo.currentText()
                        if isinstance(right_combo, QComboBox):
                            transition.right = right_combo.currentData() or right_combo.currentText()
                        title = merge_controls[index].get("title")
                        if isinstance(title, QLabel):
                            title.setText(f"C{index + 1}")

            def _region_studio_remove_contact(self, index: int) -> None:
                self._region_studio_sync_region_cards_only()
                if 0 <= index < len(self.app.region_studio_project.transitions):
                    del self.app.region_studio_project.transitions[index]
                self._region_contacts_refresh()
                self.app.schedule_live_preview("Contacts" if self.app.current_mode == "Contacts" else "Region Studio")

# -*- coding: utf-8 -*-
"""
Gitterburg Texture Studio - Yüzey Seçim Kontrolörü (Vedo/VTK Uyumlu)
"""
import numpy as np
import vtk
import vedo
from typing import Any, cast

from services.texture.face_selection import valid_face_indices

from services.texture.selection_constants import (
    BRUSH_MODEL_RADIUS_DIVISOR,
    CELL_PICKER_TOLERANCE,
    CTRL_SELECTION_MODES,
    DEFAULT_BRUSH_RADIUS_PX,
    DEFAULT_SURFACE_ANGLE_DEGREES,
    SELECTION_MODE_OBJECT,
    SELECTION_MODE_PAINT,
    SELECTION_MODE_SURFACE,
    SELECTION_MODIFIER_INSTRUCTION_EN,
    SELECTION_OVERLAY_COLOR,
    SELECTION_OVERLAY_LINE_COLOR,
    SELECTION_OVERLAY_LINE_WIDTH,
    SELECTION_OVERLAY_OPACITY,
    VTK_LEFT_BUTTON_PRESS_EVENT,
    VTK_LEFT_BUTTON_RELEASE_EVENT,
    VTK_MOUSE_MOVE_EVENT,
)

class SelectionController:
    """
    VTK vtkCellPicker sistemini kullanarak Vedo/VTK üzerinde
    etkileşimli tekil yüzey tıklama ve fırça ile 3D boyama işlemlerini yönetir.
    """
    def __init__(self, plotter, interactor=None, on_selection_changed_cb=None, on_selection_instruction_cb=None):
        self.plotter = plotter
        self.interactor = interactor
        self.mesh = None
        self.on_selection_changed_cb = on_selection_changed_cb
        self.on_selection_instruction_cb = on_selection_instruction_cb

        # Seçim durumu
        self.selected_face_indices = set()
        self.selection_mode = SELECTION_MODE_PAINT
        self.brush_radius = DEFAULT_BRUSH_RADIUS_PX
        self.surface_angle_degrees = DEFAULT_SURFACE_ANGLE_DEGREES
        self.is_painting = False
        self._capture_callback = None

        # Seçilen hücrelerin görsel aktörü ve vedo mesh'i
        self.selection_vedo_mesh = None
        self.selection_actor = None
        self.pick_actor = None

        # VTK Observers listesi (temizlemek için saklanır)
        self.observers = []

        # Picker ilklendirme
        self.setup_picker()

    def setup_picker(self):
        """vtkCellPicker kurar ve plotter'a bağlar."""
        self.picker = vtk.vtkCellPicker()
        self.picker.SetTolerance(CELL_PICKER_TOLERANCE)
        plotter, interactor = self.plotter, self.interactor
        self.plotter = None
        self.interactor = None
        self.bind_viewport(plotter, interactor)

        # VTK interaktör olaylarını gözlemle
    def bind_viewport(self, plotter, interactor=None):
        """Bind picking to the active preview viewport after lazy initialization."""
        resolved = interactor or self._resolve_interactor_for(plotter)
        if plotter is self.plotter and resolved is self.interactor:
            return
        self._remove_observers()
        self.plotter = plotter
        self.interactor = resolved
        self._attach_observers()

    def _attach_observers(self):
        """Attach VTK input observers to the currently active interactor."""
        if self.interactor:
            self.observers.append(self.interactor.AddObserver(VTK_LEFT_BUTTON_PRESS_EVENT, self.on_left_button_press))
            self.observers.append(self.interactor.AddObserver(VTK_MOUSE_MOVE_EVENT, self.on_mouse_move))
            self.observers.append(self.interactor.AddObserver(VTK_LEFT_BUTTON_RELEASE_EVENT, self.on_left_button_release))

    @staticmethod
    def _resolve_interactor_for(plotter):
        """Resolve an interactor from supported plotter APIs."""
        if not plotter:
            return None
        return getattr(plotter, "iren", None) or getattr(plotter, "interactor", None)

    def _remove_observers(self):
        """Detach input observers before replacing the viewport."""
        if self.interactor:
            for observer_id in self.observers:
                self.interactor.RemoveObserver(observer_id)
        self.observers.clear()

    def cleanup(self):
        """Kayıtlı VTK observer'larını ve görsel aktörleri temizler."""
        self._remove_observers()
        self.remove_selection_visual()
        if self.plotter:
            self.plotter.render()

    def set_mesh(self, mesh, preserve_selection: bool = False):
        """Set the editable mesh and optionally retain stable preview cell ids."""
        if mesh is self.mesh:
            return
        self.mesh = mesh
        if not preserve_selection:
            self.selected_face_indices.clear()
        else:
            self.selected_face_indices = self._selectable_faces(self.selected_face_indices)
        self.remove_selection_visual()

        # Performans için hücre merkezlerini (cell centers) önceden hesaplayıp saklayalım (Fırça boyama için)
        if self.mesh and self.mesh.n_cells > 0:
            self.cell_centers = self.mesh.cell_centers().points
        else:
            self.cell_centers = None

        self.update_selection_visual()

    def remove_selection_visual(self):
        """Seçim aktörünü sahneden kaldırır."""
        if self.selection_vedo_mesh and self.plotter:
            try:
                self.plotter.remove(self.selection_vedo_mesh)
            except Exception:
                pass
            self.selection_vedo_mesh = None
            self.selection_actor = None

    def update_selection_visual(self):
        """Seçilen hücreleri mor renkli yarı saydam bir kabuk olarak sahnede görselleştirir."""
        self.remove_selection_visual()

        if not self.mesh or len(self.selected_face_indices) == 0:
            if self.plotter:
                self.plotter.render()
            if self.on_selection_changed_cb:
                self.on_selection_changed_cb(len(self.selected_face_indices))
            return

        try:
            # Seçilen hücreleri extract et (PyVista mesh üzerinden)
            selection_mesh = self.mesh.extract_cells(list(self.selected_face_indices))

            # Vedo mesh olarak mor yarı saydam olarak sahneye ekle
            self.selection_vedo_mesh = vedo.Mesh(selection_mesh, c=SELECTION_OVERLAY_COLOR, alpha=cast(Any, SELECTION_OVERLAY_OPACITY))
            self.selection_vedo_mesh.lw(SELECTION_OVERLAY_LINE_WIDTH).lc(SELECTION_OVERLAY_LINE_COLOR)
            self.selection_vedo_mesh.pickable(False)

            self.plotter.add(self.selection_vedo_mesh)
            self.selection_actor = self.selection_vedo_mesh.actor

        except Exception:
            self.selection_vedo_mesh = None
            self.selection_actor = None

        if self.plotter:
            self.plotter.render()

        if self.on_selection_changed_cb:
            self.on_selection_changed_cb(len(self.selected_face_indices))

    def perform_raycast(self, click_pos, is_drag=False):
        """Verilen ekran koordinatlarında raycast çarpışması yapar."""
        if not self.mesh or not self.plotter or not self.plotter.renderer:
            return

        x, y = click_pos
        # Picker ile çarpışma tespiti
        self.picker.Pick(x, y, 0, self.plotter.renderer)
        cell_id = self.picker.GetCellId()

        if cell_id >= 0:
            remove = self._is_shift_pressed()
            if self.selection_mode == SELECTION_MODE_SURFACE:
                if not is_drag:
                    self.select_surface(cell_id, remove)
            elif self.selection_mode == SELECTION_MODE_OBJECT:
                if not is_drag:
                    self.select_object(cell_id, self._is_ctrl_pressed(), remove)
            elif self.selection_mode == SELECTION_MODE_PAINT:
                # Fırça modu: Çarpışma noktası etrafındaki hücreleri seçer
                hit_pt = np.array(self.picker.GetPickPosition())
                self.paint_select_world_space(hit_pt, remove)

    def paint_select_world_space(self, hit_pt, remove: bool = False):
        """Dünya uzayında fırça boyutu yarıçapına göre dairesel seçim yapar."""
        if self.cell_centers is None or self.mesh is None:
            return

        # Model boyutuna bağlı olarak fırça yarıçapını dünya koordinatlarına eşle
        bounds = self.mesh.bounds
        max_dim = max(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4])

        # Fırça slider'ından gelen değeri dünya uzayında orantılı bir yarıçapa çevir
        world_radius = max_dim * (self.brush_radius / BRUSH_MODEL_RADIUS_DIVISOR)

        # Çarpışma noktasına olan mesafeleri NumPy ile paralel hesapla
        distances = np.linalg.norm(self.cell_centers - hit_pt, axis=1)

        # Yarıçap içerisindeki tüm hücrelerin indekslerini bul
        indices_in_radius = np.where(distances <= world_radius)[0]

        self._update_selected_faces(set(indices_in_radius.tolist()), remove)

    def select_surface(self, cell_id: int, remove: bool = False) -> None:
        """Select the smooth surface bounded by sharp edges."""
        if self.mesh is None:
            return
        from services.texture.feature_surface import select_feature_surface

        selected = select_feature_surface(self.mesh, cell_id, self.surface_angle_degrees)
        self._update_selected_faces(selected, remove)

    def select_object(self, cell_id: int, additive: bool = False, remove: bool = False) -> None:
        """Select, add, toggle, or remove the connected object under the cursor."""
        if self.mesh is None:
            return
        from services.texture.object_selection import connected_object_faces

        faces = self._selectable_faces(connected_object_faces(self.mesh, cell_id))
        before = set(self.selected_face_indices)
        self._apply_object_selection(faces, additive, remove)
        if self.selected_face_indices != before:
            self.update_selection_visual()

    def _apply_object_selection(self, faces: set[int], additive: bool, remove: bool) -> None:
        """Apply standard single-click and Ctrl multi-selection semantics."""
        if remove or (additive and faces.issubset(self.selected_face_indices)):
            self.selected_face_indices.difference_update(faces)
        elif additive:
            self.selected_face_indices.update(faces)
        else:
            self.selected_face_indices = set(faces)

    def _update_selected_faces(self, faces: set[int], remove: bool) -> None:
        """Add or remove a face set and redraw only when selection changes."""
        faces = self._selectable_faces(faces)
        before = set(self.selected_face_indices)
        if remove:
            self.selected_face_indices.difference_update(faces)
        else:
            self.selected_face_indices.update(faces)
        if self.selected_face_indices != before:
            self.update_selection_visual()

    def _selectable_faces(self, faces: set[int]) -> set[int]:
        """Exclude previously generated brick shells from Texture Studio selection."""
        if self.mesh is None:
            return set()
        valid_faces = valid_face_indices(self.mesh, faces)
        from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY, ADVANCED_BRICK_REGION_BASE
        cell_data = getattr(self.mesh, "cell_data", None)
        if cell_data is None or ADVANCED_BRICK_REGION_ARRAY not in cell_data:
            return valid_faces
        regions = cell_data[ADVANCED_BRICK_REGION_ARRAY]
        return {face_id for face_id in valid_faces if face_id < len(regions) and regions[face_id] == ADVANCED_BRICK_REGION_BASE}

    def set_pick_actor(self, actor):
        """Restrict cell picking to the rendered editable mesh actor."""
        self.pick_actor = actor
        self.picker.InitializePickList()
        if actor is None:
            self.picker.PickFromListOff()
            return
        self.picker.PickFromListOn()
        self.picker.AddPickList(actor)

    def begin_surface_capture(self, callback) -> None:
        """Capture the next visible surface hit without changing face selection."""
        self._capture_callback = callback

    def _capture_surface_hit(self, click_pos) -> bool:
        """Deliver one picked cell and world position to a pending callback."""
        if self._capture_callback is None:
            return False
        x, y = click_pos
        self.picker.Pick(x, y, 0, self.plotter.renderer)
        if self.picker.GetCellId() < 0:
            return True
        callback, self._capture_callback = self._capture_callback, None
        callback(self.picker.GetCellId(), tuple(float(value) for value in self.picker.GetPickPosition()))
        return True

    # ==========================================================================
    # VTK OBSERVERS (FARE ETKİLEŞİMLERİ)
    # ==========================================================================

    def on_left_button_press(self, obj, event):
        """Fare sol tuşuna basıldığında tetiklenir."""
        if not self.mesh or not self.plotter or not self.interactor:
            return

        if self._capture_surface_hit(self.interactor.GetEventPosition()):
            return

        if self._requires_ctrl_selection() and not self._has_selection_modifier():
            self._show_ctrl_instruction()
            return
        self._clear_selection_instruction()
        self.is_painting = self.selection_mode == SELECTION_MODE_PAINT
        click_pos = self.interactor.GetEventPosition()
        self.perform_raycast(click_pos, is_drag=False)

    def on_mouse_move(self, obj, event):
        """Ctrl basılıyken Paint Brush seçimini hover ile uygular."""
        if self.selection_mode != SELECTION_MODE_PAINT or not self.is_painting:
            return
        if not self._has_selection_modifier():
            self.is_painting = False
            self._show_ctrl_instruction()
            return
        self.perform_raycast(self.interactor.GetEventPosition(), is_drag=True)

    def _requires_ctrl_selection(self) -> bool:
        """Return whether the active mode requires Ctrl-modified input."""
        return self.selection_mode in CTRL_SELECTION_MODES

    def _is_ctrl_pressed(self) -> bool:
        """Read the current VTK Control-key state."""
        return bool(self.interactor.GetControlKey())

    def _is_shift_pressed(self) -> bool:
        """Read the current VTK Shift-key state."""
        return bool(self.interactor.GetShiftKey())

    def _has_selection_modifier(self) -> bool:
        """Return whether the current pointer action adds or removes faces."""
        return self._is_ctrl_pressed() or self._is_shift_pressed()

    def _show_ctrl_instruction(self) -> None:
        """Request Ctrl without placing an overlay above the model."""
        if self.on_selection_instruction_cb is not None:
            self.on_selection_instruction_cb(SELECTION_MODIFIER_INSTRUCTION_EN)

    def _clear_selection_instruction(self) -> None:
        """Clear the selection instruction after modified input begins."""
        if self.on_selection_instruction_cb is not None:
            self.on_selection_instruction_cb("")

    def on_left_button_release(self, obj, event):
        """Fare sol tuşu bırakıldığında tetiklenir."""
        self.is_painting = False

    def select_all(self):
        """Tüm poligonları seçer."""
        if not self.mesh:
            return
        self.selected_face_indices = self._selectable_faces(set(range(self.mesh.n_cells)))
        self.update_selection_visual()

    def clear_selection(self):
        """Seçimi sıfırlar."""
        self.selected_face_indices.clear()
        self.update_selection_visual()

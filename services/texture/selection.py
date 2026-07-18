# -*- coding: utf-8 -*-
"""
Gitterburg Texture Studio - Yüzey Seçim Kontrolörü (Vedo/VTK Uyumlu)
"""
import numpy as np
import vtk
import vedo
from typing import Any, cast

from services.texture.selection_constants import (
    BRUSH_MODEL_RADIUS_DIVISOR,
    CELL_PICKER_TOLERANCE,
    DEFAULT_BRUSH_RADIUS_PX,
    SELECTION_MODE_PAINT,
    SELECTION_MODE_SINGLE,
    SELECTION_MODE_SURFACE,
    VTK_LEFT_BUTTON_PRESS_EVENT,
    VTK_LEFT_BUTTON_RELEASE_EVENT,
    VTK_MOUSE_MOVE_EVENT,
)

class SelectionController:
    """
    VTK vtkCellPicker sistemini kullanarak Vedo/VTK üzerinde
    etkileşimli tekil yüzey tıklama ve fırça ile 3D boyama işlemlerini yönetir.
    """
    def __init__(self, plotter, interactor=None, on_selection_changed_cb=None):
        self.plotter = plotter
        self.interactor = interactor
        self.mesh = None
        self.on_selection_changed_cb = on_selection_changed_cb

        # Seçim durumu
        self.selected_face_indices = set()
        self.selection_mode = SELECTION_MODE_SINGLE
        self.brush_radius = DEFAULT_BRUSH_RADIUS_PX
        self.is_painting = False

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
        self.interactor = self._resolve_interactor()

        # VTK interaktör olaylarını gözlemle
        if self.interactor:
            self.observers.append(self.interactor.AddObserver(VTK_LEFT_BUTTON_PRESS_EVENT, self.on_left_button_press))
            self.observers.append(self.interactor.AddObserver(VTK_MOUSE_MOVE_EVENT, self.on_mouse_move))
            self.observers.append(self.interactor.AddObserver(VTK_LEFT_BUTTON_RELEASE_EVENT, self.on_left_button_release))

    def _resolve_interactor(self):
        """Resolve the active VTK interactor from DI or supported plotter APIs."""
        if self.interactor:
            return self.interactor
        if not self.plotter:
            return None
        return getattr(self.plotter, "iren", None) or getattr(self.plotter, "interactor", None)

    def cleanup(self):
        """Kayıtlı VTK observer'larını ve görsel aktörleri temizler."""
        if self.interactor:
            for obs_id in self.observers:
                self.interactor.RemoveObserver(obs_id)
            self.observers.clear()
        self.remove_selection_visual()
        if self.plotter:
            self.plotter.render()

    def set_mesh(self, mesh):
        """Üzerinde seçim yapılacak aktif mesh'i ayarlar."""
        if mesh is self.mesh:
            return
        self.mesh = mesh
        self.selected_face_indices.clear()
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
            self.selection_vedo_mesh = vedo.Mesh(selection_mesh, c='#a855f7', alpha=cast(Any, 0.6))
            self.selection_vedo_mesh.lw(1).lc('white')
            self.selection_vedo_mesh.pickable(False)

            self.plotter.add(self.selection_vedo_mesh)
            self.selection_actor = self.selection_vedo_mesh.actor

        except Exception as e:
            print(f"Seçim görselleştirilirken hata oluştu: {e}")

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
            if self.selection_mode == SELECTION_MODE_SINGLE:
                # Tekil mod sürüklerken tetiklenmez
                if not is_drag:
                    self.selected_face_indices = {cell_id}
                    self.update_selection_visual()
            elif self.selection_mode == SELECTION_MODE_SURFACE:
                if not is_drag:
                    self.select_connected_surface(cell_id)
            elif self.selection_mode == SELECTION_MODE_PAINT:
                # Fırça modu: Çarpışma noktası etrafındaki hücreleri seçer
                hit_pt = np.array(self.picker.GetPickPosition())
                self.paint_select_world_space(hit_pt)

    def paint_select_world_space(self, hit_pt):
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

        changed = False
        for idx in indices_in_radius:
            if idx not in self.selected_face_indices:
                self.selected_face_indices.add(idx)
                changed = True

        if changed:
            self.update_selection_visual()

    def select_connected_surface(self, cell_id):
        """Select the connected surface containing the picked face."""
        if not self.mesh:
            return
        connected_mesh = self.mesh.connectivity()
        region_ids = connected_mesh.cell_data["RegionId"]
        selected_region = region_ids[cell_id]
        self.selected_face_indices = set(np.where(region_ids == selected_region)[0])
        self.update_selection_visual()

    def set_pick_actor(self, actor):
        """Restrict cell picking to the rendered editable mesh actor."""
        self.pick_actor = actor
        self.picker.InitializePickList()
        if actor is None:
            self.picker.PickFromListOff()
            return
        self.picker.PickFromListOn()
        self.picker.AddPickList(actor)

    # ==========================================================================
    # VTK OBSERVERS (FARE ETKİLEŞİMLERİ)
    # ==========================================================================

    def on_left_button_press(self, obj, event):
        """Fare sol tuşuna basıldığında tetiklenir."""
        if not self.mesh or not self.plotter or not self.interactor:
            return

        if self.selection_mode == SELECTION_MODE_PAINT:
            self.is_painting = False
            return

        self.is_painting = True
        click_pos = self.interactor.GetEventPosition()
        self.perform_raycast(click_pos, is_drag=False)

    def on_mouse_move(self, obj, event):
        """Ctrl basılıyken Paint Brush seçimini hover ile uygular."""
        if not self._can_paint_on_hover():
            self.is_painting = False
            return
        self.is_painting = True
        self.perform_raycast(self.interactor.GetEventPosition(), is_drag=True)

    def _can_paint_on_hover(self) -> bool:
        """Return whether paint mode should react to mouse hover."""
        return (
            bool(self.mesh and self.plotter and self.interactor)
            and self.selection_mode == SELECTION_MODE_PAINT
            and self._is_ctrl_pressed()
        )

    def _is_ctrl_pressed(self) -> bool:
        """Read the VTK Control-key state when the interactor exposes it."""
        get_control_key = getattr(self.interactor, "GetControlKey", None)
        return bool(get_control_key()) if get_control_key is not None else False

    def on_left_button_release(self, obj, event):
        """Fare sol tuşu bırakıldığında tetiklenir."""
        self.is_painting = False

    def select_all(self):
        """Tüm poligonları seçer."""
        if not self.mesh:
            return
        self.selected_face_indices = set(range(self.mesh.n_cells))
        self.update_selection_visual()

    def clear_selection(self):
        """Seçimi sıfırlar."""
        self.selected_face_indices.clear()
        self.update_selection_visual()

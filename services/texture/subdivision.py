# -*- coding: utf-8 -*-
"""
Gitterburg Texture Studio - Geometri Alt Bölümleme (Subdivision) Modülü
"""
import numpy as np
import pyvista as pv

def subdivide_selected_faces(mesh, selected_face_indices):
    """
    Seçili yüzeyleri (üçgenleri) 4 küçük üçgene böler (Linear Subdivision).
    NumPy kullanarak hızlıca hesaplama yapar ve kenar orta noktalarını birleştirir.

    Args:
        mesh (pyvista.PolyData): İşlem yapılacak orijinal mesh.
        selected_face_indices (set/list): Alt bölümlere ayrılacak yüzey indeksleri.

    Returns:
        tuple: (new_mesh, new_selected_face_indices)
    """
    if not selected_face_indices:
        return mesh.copy(), set()

    # Mesh'in sadece üçgenlerden oluştuğundan emin oluyoruz (VTK Triangulate)
    tri_mesh = mesh.triangulate()

    points = list(tri_mesh.points)
    # faces formatı flat array'dir: [3, i0, i1, i2, 3, j0, j1, j2, ...]
    faces = tri_mesh.faces.reshape(-1, 4)
    triangles = faces[:, 1:]

    new_faces = []
    midpoint_cache = {}  # (idx_kucuk, idx_buyuk) -> yeni_nokta_indeksi

    def get_or_create_midpoint(idx_a, idx_b):
        """İki köşe arasındaki orta noktanın indeksini döndürür, yoksa oluşturur."""
        key = tuple(sorted((idx_a, idx_b)))
        if key in midpoint_cache:
            return midpoint_cache[key]

        # Orta nokta koordinatlarını hesapla
        pt_a = np.array(points[idx_a])
        pt_b = np.array(points[idx_b])
        pt_mid = (pt_a + pt_b) / 2.0

        points.append(pt_mid)
        new_idx = len(points) - 1
        midpoint_cache[key] = new_idx
        return new_idx

    new_selected_face_indices = set()
    new_face_counter = 0

    # Tüm yüzeyleri döngüyle tara
    for f in range(len(triangles)):
        idx0, idx1, idx2 = triangles[f]

        if f in selected_face_indices:
            # Seçili üçgen yüzey: 4 adet yeni üçgene bölünür
            m01 = get_or_create_midpoint(idx0, idx1)
            m12 = get_or_create_midpoint(idx1, idx2)
            m20 = get_or_create_midpoint(idx2, idx0)

            # 4 Yeni Üçgen Ekle
            new_faces.append([3, idx0, m01, m20])
            new_selected_face_indices.add(new_face_counter)
            new_face_counter += 1

            new_faces.append([3, idx1, m12, m01])
            new_selected_face_indices.add(new_face_counter)
            new_face_counter += 1

            new_faces.append([3, idx2, m20, m12])
            new_selected_face_indices.add(new_face_counter)
            new_face_counter += 1

            new_faces.append([3, m01, m12, m20])
            new_selected_face_indices.add(new_face_counter)
            new_face_counter += 1
        else:
            # Seçili olmayan yüzey: Aynen korunur
            new_faces.append([3, idx0, idx1, idx2])
            new_face_counter += 1

    # Yeni verilerle PolyData nesnesini yeniden oluştur
    new_points = np.array(points, dtype=np.float32)
    new_faces_flat = np.array(new_faces, dtype=np.int32).flatten()

    subdivided_mesh = pv.PolyData(new_points, new_faces_flat)

    # Vertex normallerini yeniden hesapla
    subdivided_mesh.compute_normals(cell_normals=False, point_normals=True, inplace=True)

    return subdivided_mesh, new_selected_face_indices

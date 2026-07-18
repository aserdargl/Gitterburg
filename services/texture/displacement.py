# -*- coding: utf-8 -*-
"""
Gitterburg Texture Studio - Kabartma (Displacement) Motoru
"""
import numpy as np
from PIL import Image

# ==========================================================================
# 1. VECTORIZED 3D PERLIN NOISE GENERATOR
# ==========================================================================
class PerlinNoise3D:
    """
    NumPy ile vektörize edilmiş, binlerce vertex için anında çalışan
    yüksek performanslı 3D Perlin Gürültüsü (Procedural Noise) sınıfı.
    """
    def __init__(self, seed=42):
        np.random.seed(seed)
        # Permütasyon tablosu kurulumu
        self.p = np.arange(256, dtype=int)
        np.random.shuffle(self.p)
        self.p = np.stack([self.p, self.p]).flatten()

    def fade(self, t):
        return t * t * t * (t * (t * 6 - 15) + 10)

    def lerp(self, t, a, b):
        return a + t * (b - a)

    def grad(self, hash_code, x, y, z):
        h = hash_code & 15
        u = np.where(h < 8, x, y)
        v = np.where(h < 4, y, np.where((h == 12) | (h == 14), x, z))
        return np.where((h & 1) == 0, u, -u) + np.where((h & 2) == 0, v, -v)

    def noise(self, x, y, z):
        X = np.floor(x).astype(int) & 255
        Y = np.floor(y).astype(int) & 255
        Z = np.floor(z).astype(int) & 255

        xf = x - np.floor(x)
        yf = y - np.floor(y)
        zf = z - np.floor(z)

        u = self.fade(xf)
        v = self.fade(yf)
        w = self.fade(zf)

        A = self.p[X] + Y
        AA = self.p[A] + Z
        AB = self.p[A + 1] + Z
        B = self.p[X + 1] + Y
        BA = self.p[B] + Z
        BB = self.p[B + 1] + Z

        # Gradyanları çek
        g_aa = self.grad(self.p[AA], xf, yf, zf)
        g_ba = self.grad(self.p[BA], xf - 1, yf, zf)
        g_ab = self.grad(self.p[AB], xf, yf - 1, zf)
        g_bb = self.grad(self.p[BB], xf - 1, yf - 1, zf)

        g_aa1 = self.grad(self.p[AA + 1], xf, yf, zf - 1)
        g_ba1 = self.grad(self.p[BA + 1], xf - 1, yf, zf - 1)
        g_ab1 = self.grad(self.p[AB + 1], xf, yf - 1, zf - 1)
        g_bb1 = self.grad(self.p[BB + 1], xf - 1, yf - 1, zf - 1)

        # Lineer enterpolasyon (lerp)
        l_a = self.lerp(u, g_aa, g_ba)
        l_b = self.lerp(u, g_ab, g_bb)
        l1_a = self.lerp(u, g_aa1, g_ba1)
        l1_b = self.lerp(u, g_ab1, g_bb1)

        l_c = self.lerp(v, l_a, l_b)
        l1_c = self.lerp(v, l1_a, l1_b)

        val = self.lerp(w, l_c, l1_c)
        return (val + 1.0) / 2.0  # 0.0 ile 1.0 arasına getir

# Tekil gürültü örneği
noise_engine = PerlinNoise3D()

# ==========================================================================
# 2. PROJECTION & TEXTURE MAPPING UTILITIES
# ==========================================================================

def get_height_procedural_stripes(u, v, scale):
    """Matematiksel çizgili kabartma deseni."""
    return 0.5 * (np.sin(u * scale * np.pi * 4) + 1.0)

def get_height_procedural_bricks(u, v, scale):
    """Pürüzsüzleştirilmiş derz geçişli tuğla kabartma deseni (Vektörize)."""
    uu = (u * scale * 2.0) % 1.0
    vv = (v * scale) % 1.0

    # Her ikinci satırı kaydır (şaşırtmalı tuğla dizilimi)
    row = np.floor(v * scale).astype(int)
    row_is_odd = (row % 2 == 1)
    uu = np.where(row_is_odd, (uu + 0.5) % 1.0, uu)

    # Derz sınırları
    # Sınır yakınlıklarına göre yumuşatma uygulayalım
    dist_u = np.minimum(uu, 1.0 - uu)
    dist_v = np.minimum(vv, 1.0 - vv)
    dist_to_edge = np.minimum(dist_u, dist_v)

    # Sınır geçiş katsayısı
    transition_width = 0.04
    h = np.clip(dist_to_edge / transition_width, 0.15, 0.85)
    return h

def get_height_procedural_stone(u, v, scale):
    """Return a multi-scale rough-stone height field."""
    coarse = noise_engine.noise(u * scale, v * scale, 0.25)
    fine = noise_engine.noise(u * scale * 4.0, v * scale * 4.0, 0.75)
    return np.clip(coarse * 0.75 + fine * 0.25, 0.0, 1.0)

def get_height_procedural_fur(u, v, scale):
    """Return a directional high-frequency fiber-relief height field."""
    fibers = 0.5 + 0.5 * np.sin((u + v * 0.15) * scale * np.pi * 18.0)
    variation = noise_engine.noise(u * scale * 3.0, v * scale * 3.0, 0.5)
    return np.clip(fibers * 0.7 + variation * 0.3, 0.0, 1.0)

def get_height_from_image(u, v, img_array, scale):
    """Pillow görsel matrisinden bilinear enterpolasyonla yükseklik okuma (Vektörize)."""
    h_dim, w_dim = img_array.shape[:2]

    # UV wrap-around
    uu = (u * scale) % 1.0
    vv = (v * scale) % 1.0

    x = uu * (w_dim - 1)
    y = (1.0 - vv) * (h_dim - 1)  # Canvas dikey koordinatı terstir

    x0 = np.floor(x).astype(int)
    x1 = np.clip(x0 + 1, 0, w_dim - 1)
    y0 = np.floor(y).astype(int)
    y1 = np.clip(y0 + 1, 0, h_dim - 1)

    dx = x - x0
    dy = y - y0

    # Görsel tek kanallı (L) veya RGB/RGBA olabilir
    if len(img_array.shape) == 3:
        # Grayscale ortalaması al
        pixels = np.mean(img_array, axis=2) / 255.0
    else:
        pixels = img_array / 255.0

    val00 = pixels[y0, x0]
    val10 = pixels[y0, x1]
    val01 = pixels[y1, x0]
    val11 = pixels[y1, x1]

    # Bilinear interpolasyon formülü
    val_top = val00 * (1.0 - dx) + val10 * dx
    val_bottom = val01 * (1.0 - dx) + val11 * dx
    return val_top * (1.0 - dy) + val_bottom * dy

# ==========================================================================
# 3. CORE DISPLACEMENT ENGINE
# ==========================================================================

def apply_displacement(mesh, selected_face_indices, texture_type='noise',
                       proj_mode='triplanar', strength=1.0, scale=3.0, custom_img_path=None):
    """
    Seçili hücrelerdeki vertex konumlarını normal doğrultusunda öteler.
    Çoklu projeksiyon modlarını ve UV bağımsız triplanar projeksiyonları destekler.
    """
    if not selected_face_indices:
        return mesh.copy()

    # Orijinal mesh'i kopyala ve üçgenleştir
    displaced_mesh = mesh.copy()

    # Seçili yüzeylerin içindeki vertex indislerini tespit et
    faces = displaced_mesh.faces.reshape(-1, 4)
    triangles = faces[:, 1:]

    # Seçili yüzeylerde yer alan benzersiz köşe noktası (vertex) indekslerini NumPy ile bul
    selected_triangles = triangles[list(selected_face_indices)]
    selected_vertex_indices = np.unique(selected_triangles)

    if len(selected_vertex_indices) == 0:
        return displaced_mesh

    # Konum, normal ve bounding box bilgilerini çek
    points = displaced_mesh.points
    normals = displaced_mesh.point_normals

    # Tüm mesh'in Bounding Box verilerini bul (UV ölçekleme için)
    bounds = displaced_mesh.bounds
    x_min, x_max = bounds[0], bounds[1]
    y_min, y_max = bounds[2], bounds[3]
    z_min, z_max = bounds[4], bounds[5]

    x_range = max(x_max - x_min, 1e-5)
    y_range = max(y_max - y_min, 1e-5)
    z_range = max(z_max - z_min, 1e-5)

    # Seçili vertexlerin koordinatları ve normalleri
    selected_pts = points[selected_vertex_indices]
    selected_norms = normals[selected_vertex_indices]

    x_coords = selected_pts[:, 0]
    y_coords = selected_pts[:, 1]
    z_coords = selected_pts[:, 2]

    # Yükseklik değeri hesapla
    heights = np.zeros(len(selected_vertex_indices))

    if texture_type == 'noise' and proj_mode == '3d_procedural':
        #世界座標での3D Perlin Noise
        heights = noise_engine.noise(x_coords * scale * 0.5, y_coords * scale * 0.5, z_coords * scale * 0.5)
    else:
        # İzdüşüm / Projeksiyon Tabanlı (2D desenler veya resimler için)
        u = np.zeros(len(selected_vertex_indices))
        v = np.zeros(len(selected_vertex_indices))

        # Projeksiyon modu uygulama
        if proj_mode == 'z':
            u = (x_coords - x_min) / x_range
            v = (y_coords - y_min) / y_range
        elif proj_mode == 'y':
            u = (x_coords - x_min) / x_range
            v = (z_coords - z_min) / z_range
        elif proj_mode == 'x':
            u = (y_coords - y_min) / y_range
            v = (z_coords - z_min) / z_range
        elif proj_mode == 'triplanar':
            # Triplanar Projeksiyon
            abs_norms = np.abs(selected_norms)
            norm_sum = np.sum(abs_norms, axis=1, keepdims=True)
            norm_sum = np.where(norm_sum == 0, 1.0, norm_sum)
            weights = abs_norms / norm_sum  # Harmanlama ağırlıkları (x, y, z)

            # X İzdüşümü (Düzlem Y-Z)
            ux = (y_coords - y_min) / y_range
            vx = (z_coords - z_min) / z_range
            # Y İzdüşümü (Düzlem X-Z)
            uy = (x_coords - x_min) / x_range
            vy = (z_coords - z_min) / z_range
            # Z İzdüşümü (Düzlem X-Y)
            uz = (x_coords - x_min) / x_range
            vz = (y_coords - y_min) / y_range

        # Doku görselini veya formülünü çalıştır
        if texture_type == 'custom' and custom_img_path:
            try:
                img = Image.open(custom_img_path).convert('L')
                img_array = np.array(img)

                if proj_mode == 'triplanar':
                    hx = get_height_from_image(ux, vx, img_array, scale)
                    hy = get_height_from_image(uy, vy, img_array, scale)
                    hz = get_height_from_image(uz, vz, img_array, scale)
                    heights = weights[:, 0] * hx + weights[:, 1] * hy + weights[:, 2] * hz
                else:
                    heights = get_height_from_image(u, v, img_array, scale)
            except Exception as e:
                print(f"Resim dokusu yüklenirken hata oluştu: {e}")
                heights = np.ones(len(selected_vertex_indices)) * 0.5
        else:
            # Hazır Desenler (Noise, Stripes, Bricks)
            if texture_type == 'noise':
                if proj_mode == 'triplanar':
                    hx = noise_engine.noise(ux * scale, vx * scale, 0)
                    hy = noise_engine.noise(uy * scale, vy * scale, 0.5)
                    hz = noise_engine.noise(uz * scale, vz * scale, 1.0)
                    heights = weights[:, 0] * hx + weights[:, 1] * hy + weights[:, 2] * hz
                else:
                    heights = noise_engine.noise(u * scale, v * scale, 0)
            elif texture_type == 'stripes':
                if proj_mode == 'triplanar':
                    hx = get_height_procedural_stripes(ux, vx, scale)
                    hy = get_height_procedural_stripes(uy, vy, scale)
                    hz = get_height_procedural_stripes(uz, vz, scale)
                    heights = weights[:, 0] * hx + weights[:, 1] * hy + weights[:, 2] * hz
                else:
                    heights = get_height_procedural_stripes(u, v, scale)
            elif texture_type == 'bricks':
                if proj_mode == 'triplanar':
                    hx = get_height_procedural_bricks(ux, vx, scale)
                    hy = get_height_procedural_bricks(uy, vy, scale)
                    hz = get_height_procedural_bricks(uz, vz, scale)
                    heights = weights[:, 0] * hx + weights[:, 1] * hy + weights[:, 2] * hz
                else:
                    heights = get_height_procedural_bricks(u, v, scale)
            elif texture_type == 'stone':
                if proj_mode == 'triplanar':
                    hx = get_height_procedural_stone(ux, vx, scale)
                    hy = get_height_procedural_stone(uy, vy, scale)
                    hz = get_height_procedural_stone(uz, vz, scale)
                    heights = weights[:, 0] * hx + weights[:, 1] * hy + weights[:, 2] * hz
                else:
                    heights = get_height_procedural_stone(u, v, scale)
            elif texture_type == 'fur':
                if proj_mode == 'triplanar':
                    hx = get_height_procedural_fur(ux, vx, scale)
                    hy = get_height_procedural_fur(uy, vy, scale)
                    hz = get_height_procedural_fur(uz, vz, scale)
                    heights = weights[:, 0] * hx + weights[:, 1] * hy + weights[:, 2] * hz
                else:
                    heights = get_height_procedural_fur(u, v, scale)

    # 3. KÖŞE ÖTELEME (DISPLACEMENT)
    max_dim = max(x_range, y_range, z_range)
    # Şiddeti fiziksel boyuta orantılıyoruz (Strength slider'ından gelen değeri %0 ile %50 arası ölçekle)
    scale_factor = max_dim * (strength / 200.0)

    offsets = (heights - 0.5) * scale_factor
    points[selected_vertex_indices] += selected_norms * offsets[:, np.newaxis]

    displaced_mesh.points = points
    displaced_mesh.compute_normals(cell_normals=False, point_normals=True, inplace=True)

    return displaced_mesh

"""Fast vectorized 3D ray-sphere Typographic Globe Renderer for Pygame-CE."""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image
import pygame

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import atlas_builder as ab

CACHE_DIR = BASE_DIR / "cache"


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else float(x))


def smoothstep(x: float) -> float:
    u = clamp01(x)
    return u * u * (3.0 - 2.0 * u)


def ease_in_out_cubic(x: float) -> float:
    u = clamp01(x)
    return 4.0 * u * u * u if u < 0.5 else 1.0 - ((-2.0 * u + 2.0) ** 3) / 2.0


def sph_to_xyz(lat_deg: float, lon_deg: float) -> np.ndarray:
    """Geographic (lat, lon) in degrees -> unit 3D vector (+Y North, +Z Prime Meridian, +X East)."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    clat = math.cos(lat)
    return np.array(
        [clat * math.sin(lon), math.sin(lat), clat * math.cos(lon)],
        dtype=np.float32,
    )


class _RegionAtlas:
    """In-memory texture + language ID + land mask holder."""

    def __init__(self, key: str, w: int, h: int, lon0: float, lon1: float, lat0: float, lat1: float) -> None:
        self.key = key
        self.w = w
        self.h = h
        self.lon0 = lon0
        self.lon1 = lon1
        self.lat0 = lat0
        self.lat1 = lat1

        if key == "world":
            png = CACHE_DIR / "world_atlas_4096x2048.png"
            lid = CACHE_DIR / "world_lang_id.npy"
            msk = CACHE_DIR / "world_land_mask.npy"
        else:
            png = CACHE_DIR / f"{key}_{w}x{h}.png"
            lid = CACHE_DIR / f"{key}_lang_id.npy"
            msk = CACHE_DIR / f"{key}_land_mask.npy"

        self.rgb = np.asarray(Image.open(png).convert("RGB"), dtype=np.uint8)
        self.lang_id = np.load(lid)
        self.land = np.load(msk)


class GlobeRenderer:
    """Analytical NumPy 3D Globe with multi-res detail blending, ocean stipple, and optical bloom."""

    def __init__(self, view_w: int, view_h: int, fov_deg: float = 42.0) -> None:
        self.vw = int(view_w)
        self.vh = int(view_h)
        self.tan_half_fov = math.tan(math.radians(fov_deg * 0.5))

        ab.ensure_all_atlases(force=False)
        self.world = _RegionAtlas("world", *ab.ATLAS_SPECS["world"][:6])
        self.details = [
            _RegionAtlas(k, *ab.ATLAS_SPECS[k][:6])
            for k in ("india_detail", "europe_detail", "americas_detail")
        ]

        # Precompute normalized screen ray grid (vh, vw)
        aspect = self.vw / max(1, self.vh)
        xs = (np.linspace(-1.0, 1.0, self.vw, dtype=np.float32) * aspect * self.tan_half_fov)
        ys = (np.linspace(1.0, -1.0, self.vh, dtype=np.float32) * self.tan_half_fov)
        self._sx, self._sy = np.meshgrid(xs, ys)

        # Reusable output frame buffer & bloom surfaces (strictly 24-bit RGB, zero SRCALPHA)
        self._rgb_buf = np.zeros((self.vh, self.vw, 3), dtype=np.uint8)
        self._raw_surf = pygame.Surface((self.vw, self.vh))
        self._bloom_surf = pygame.Surface((self.vw, self.vh))

    def render_to_surface(
        self,
        cam_lat: float,
        cam_lon: float,
        cam_dist: float,
        look_lat: float,
        look_lon: float,
        look_radius: float,
        active_langs: int,
        land_reveal: float,
        t_sec: float,
        palette_mode: str = "rose_dev",
        bg_rgb: tuple[int, int, int] = (8, 6, 12),
    ) -> pygame.Surface:
        cam_pos = sph_to_xyz(cam_lat, cam_lon) * np.float32(cam_dist)
        look_pos = sph_to_xyz(look_lat, look_lon) * np.float32(look_radius)

        fwd = look_pos - cam_pos
        fwd /= np.float32(np.linalg.norm(fwd) + 1e-8)
        world_up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
        if abs(float(fwd[1])) > 0.98:
            world_up = np.array([0.0, 0.0, -1.0], dtype=np.float32)
        right = np.cross(fwd, world_up)
        right /= np.float32(np.linalg.norm(right) + 1e-8)
        up = np.cross(right, fwd)

        # Ray directions (vh, vw, 3) normalized
        rdx = self._sx * right[0] + self._sy * up[0] + fwd[0]
        rdy = self._sx * right[1] + self._sy * up[1] + fwd[1]
        rdz = self._sx * right[2] + self._sy * up[2] + fwd[2]
        inv_len = np.float32(1.0) / np.sqrt(rdx * rdx + rdy * rdy + rdz * rdz)
        rdx *= inv_len
        rdy *= inv_len
        rdz *= inv_len

        # Ray-sphere intersection (sphere radius = 1.0 centered at origin)
        b = cam_pos[0] * rdx + cam_pos[1] * rdy + cam_pos[2] * rdz
        c = np.float32(np.dot(cam_pos, cam_pos) - 1.0)
        disc = b * b - c
        hit = disc > 0.0

        # Background + subtle atmospheric outer halo around globe limb
        b_neg = np.minimum(b, 0.0)
        # Closest distance from ray to origin when passing outside sphere
        c_plus = np.float32(np.dot(cam_pos, cam_pos))
        d_sq = np.maximum(0.0, c_plus - b_neg * b_neg)
        d_min = np.sqrt(d_sq)
        halo = np.exp(-np.maximum(0.0, d_min - 0.995) * np.float32(13.0 if cam_dist > 1.8 else 7.0))
        halo *= (b < 0.0).astype(np.float32)

        out = np.zeros((self.vh, self.vw, 3), dtype=np.float32)
        out[:, :, 0] = bg_rgb[0]
        out[:, :, 1] = bg_rgb[1]
        out[:, :, 2] = bg_rgb[2]

        if palette_mode == "india_gold":
            rim_col = np.array([255.0, 148.0, 194.0], dtype=np.float32)
            halo_col = np.array([185.0, 72.0, 125.0], dtype=np.float32)
            ocean_base = np.array([10.0, 7.0, 20.0], dtype=np.float32)
            stipple_col = np.array([58.0, 142.0, 162.0], dtype=np.float32)
        else:
            rim_col = np.array([255.0, 94.0, 162.0], dtype=np.float32)
            halo_col = np.array([162.0, 48.0, 112.0], dtype=np.float32)
            ocean_base = np.array([9.0, 6.0, 19.0], dtype=np.float32)
            stipple_col = np.array([52.0, 134.0, 154.0], dtype=np.float32)

        # Apply outer glow onto non-hit pixels
        out += halo[..., None] * (halo_col[None, None, :] * np.float32(0.45))

        if np.any(hit):
            t_hit = -b[hit] - np.sqrt(disc[hit])
            px = cam_pos[0] + t_hit * rdx[hit]
            py = cam_pos[1] + t_hit * rdy[hit]
            pz = cam_pos[2] + t_hit * rdz[hit]

            lat_deg = np.degrees(np.arcsin(np.clip(py, -1.0, 1.0)))
            lon_deg = np.degrees(np.arctan2(px, pz))

            # Diffuse + Fresnel term
            ndotv = np.clip(-(px * rdx[hit] + py * rdy[hit] + pz * rdz[hit]), 0.0, 1.0)
            fresnel = np.power(np.float32(1.0) - ndotv, np.float32(3.1))

            # Subtle key light near camera upper-right for 3D spherical shading
            ldir = np.array([0.38, 0.55, 0.74], dtype=np.float32)
            ndotl = np.clip(px * ldir[0] + py * ldir[1] + pz * ldir[2], 0.0, 1.0)
            shade = np.float32(0.55) + np.float32(0.55) * ndotl

            # Sample base world atlas
            wu = np.clip(((lon_deg + 180.0) / 360.0 * self.world.w).astype(np.int32), 0, self.world.w - 1)
            wv = np.clip(((90.0 - lat_deg) / 180.0 * self.world.h).astype(np.int32), 0, self.world.h - 1)

            tex_rgb = self.world.rgb[wv, wu].astype(np.float32)
            lid = self.world.lang_id[wv, wu].copy()
            land = self.world.land[wv, wu].copy()

            # Blend high-DPI detail sub-atlas smoothly during close fly-ins
            det_blend = clamp01((2.25 - cam_dist) / 0.55)
            if det_blend > 0.02:
                for det in self.details:
                    in_box = (
                        (lon_deg >= det.lon0)
                        & (lon_deg < det.lon1)
                        & (lat_deg > det.lat0)
                        & (lat_deg <= det.lat1)
                    )
                    if np.any(in_box):
                        du = np.clip(
                            ((lon_deg[in_box] - det.lon0) / (det.lon1 - det.lon0) * det.w).astype(np.int32),
                            0,
                            det.w - 1,
                        )
                        dv = np.clip(
                            ((det.lat1 - lat_deg[in_box]) / (det.lat1 - det.lat0) * det.h).astype(np.int32),
                            0,
                            det.h - 1,
                        )
                        d_rgb = det.rgb[dv, du].astype(np.float32)
                        tex_rgb[in_box] = tex_rgb[in_box] * (1.0 - det_blend) + d_rgb * det_blend
                        if det_blend > 0.45:
                            lid[in_box] = det.lang_id[dv, du]
                            land[in_box] = det.land[dv, du]

            # Progressive reveal: landmasses tint gently, words unlock by lang_id <= active_langs
            is_land = (land > 0)
            has_word = (lid > 0) & (lid <= active_langs)

            # Base sphere surface color (dark midnight ocean vs faint land silhouette)
            surf_col = np.empty((len(px), 3), dtype=np.float32)
            surf_col[:] = ocean_base[None, :] * shade[:, None]

            # Subtle animated cyan/teal ocean stipple flecks (matches reference reel ocean dots!)
            ocean_mask = ~is_land
            if np.any(ocean_mask):
                olon = lon_deg[ocean_mask]
                olat = lat_deg[ocean_mask]
                phase = np.float32(t_sec * 1.1)
                grid_val = (
                    np.sin(olon * np.float32(2.8) + phase * 0.4)
                    * np.cos(olat * np.float32(4.2))
                    * np.sin((olon + olat) * np.float32(5.1) - phase * 0.25)
                )
                dots = np.clip((grid_val - np.float32(0.83)) * np.float32(8.0), 0.0, 1.0)
                surf_col[ocean_mask] += dots[:, None] * stipple_col[None, :] * shade[ocean_mask, None]

            # Faint plum-rose land base tint during 'land' phase before words fill
            land_glow = np.float32(0.14 * land_reveal)
            surf_col[is_land] += np.array([34.0, 14.0, 32.0], dtype=np.float32)[None, :] * land_glow * shade[is_land, None]

            # Composite luminous word typography where language is unlocked
            # Boost intensity on active words so globe glows crisp
            word_boost = np.float32(1.18) * np.clip(shade + 0.22, 0.72, 1.25)[:, None]
            word_pix = np.clip(tex_rgb * word_boost, 0.0, 255.0)
            # Keep non-active word pixels dimmed into faint coastline/land only
            w_alpha = np.where(has_word, np.float32(1.0), np.where(is_land, np.float32(0.18 * land_reveal), np.float32(0.0)))
            surf_col = surf_col * (1.0 - w_alpha[:, None]) + word_pix * w_alpha[:, None]

            # Rose-magenta Fresnel atmosphere rim
            surf_col += fresnel[:, None] * rim_col[None, :] * np.float32(0.88)

            out[hit] = surf_col

        self._rgb_buf[...] = np.clip(out, 0, 255).astype(np.uint8)
        # pygame.surfarray.blit_array expects (vw, vh, 3) -> transpose first 2 axes
        pygame.surfarray.blit_array(self._raw_surf, np.transpose(self._rgb_buf, (1, 0, 2)))

        # Crisp 4x downsampled additive optical bloom on top of words & Fresnel rim
        small = pygame.transform.smoothscale(self._raw_surf, (max(4, self.vw // 4), max(4, self.vh // 4)))
        bloom = pygame.transform.smoothscale(small, (self.vw, self.vh))
        self._bloom_surf.blit(self._raw_surf, (0, 0))
        self._bloom_surf.blit(bloom, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        return self._bloom_surf

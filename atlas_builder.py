"""Build and cache HarfBuzz-shaped 189-language word atlases from Natural Earth polygons."""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np
from PIL import Image, ImageDraw
import pygame

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import globe_data as gd

CACHE_DIR = BASE_DIR / "cache"

FONT_PATHS = {
    "Latn": r"C:\Windows\Fonts\georgiai.ttf",
    "Cyrl": r"C:\Windows\Fonts\segoeuii.ttf",
    "Grek": r"C:\Windows\Fonts\georgiai.ttf",
    "Deva": r"C:\Windows\Fonts\Nirmala.ttc",
    "Telu": r"C:\Windows\Fonts\Nirmala.ttc",
    "Knda": r"C:\Windows\Fonts\Nirmala.ttc",
    "Taml": r"C:\Windows\Fonts\Nirmala.ttc",
    "Mlym": r"C:\Windows\Fonts\Nirmala.ttc",
    "Beng": r"C:\Windows\Fonts\Nirmala.ttc",
    "Gujr": r"C:\Windows\Fonts\Nirmala.ttc",
    "Guru": r"C:\Windows\Fonts\Nirmala.ttc",
    "Orya": r"C:\Windows\Fonts\Nirmala.ttc",
    "Sinh": r"C:\Windows\Fonts\Nirmala.ttc",
    "Arab": r"C:\Windows\Fonts\tahoma.ttf",
    "Hebr": r"C:\Windows\Fonts\tahoma.ttf",
    "Hani": r"C:\Windows\Fonts\msyh.ttc",
    "Jpan": r"C:\Windows\Fonts\YuGothM.ttc",
    "Kore": r"C:\Windows\Fonts\malgun.ttf",
    "Thai": r"C:\Windows\Fonts\LeelawUI.ttf",
    "Laoo": r"C:\Windows\Fonts\LeelawUI.ttf",
    "Ethi": r"C:\Windows\Fonts\ebrima.ttf",
    "Tibt": r"C:\Windows\Fonts\himalaya.ttf",
    "Mymr": r"C:\Windows\Fonts\mmrtext.ttf",
    "Geor": r"C:\Windows\Fonts\sylfaen.ttf",
    "Armn": r"C:\Windows\Fonts\sylfaen.ttf",
}
FALLBACK_FONT = r"C:\Windows\Fonts\segoeui.ttf"

# Luminous rose-pink / magenta-lavender palette matching reference reel
WORD_PALETTE = np.array(
    [
        [248, 184, 214],  # Soft petal rose
        [232, 144, 184],  # Rose pink
        [255, 212, 232],  # Highlight blush
        [214, 110, 162],  # Deep rose
        [240, 165, 205],  # Satin magenta-rose
        [228, 178, 224],  # Rose-lavender
    ],
    dtype=np.uint8,
)

# Region specs: (key, width, height, lon_min, lon_max, lat_min, lat_max, font_sizes)
ATLAS_SPECS = {
    "world": (4096, 2048, -180.0, 180.0, -90.0, 90.0, (22, 16, 12, 9)),
    "india_detail": (2048, 2048, 67.0, 97.0, 6.0, 36.0, (42, 32, 24, 18)),
    "europe_detail": (2048, 1024, -12.0, 34.0, 35.0, 68.0, (38, 28, 20, 15)),
    "americas_detail": (2048, 1024, -126.0, -64.0, 14.0, 52.0, (36, 26, 19, 14)),
}


class ShapedGlyphCache:
    """Renders and caches HarfBuzz/FriBidi-shaped text masks via pygame-ce."""

    def __init__(self) -> None:
        self._fonts: dict[tuple[str, int, bool], pygame.font.Font] = {}
        self._stamps: dict[tuple[int, int, int], np.ndarray] = {}

    def _get_font(self, script: str, size: int, rtl: bool) -> pygame.font.Font:
        key = (script, size, rtl)
        f = self._fonts.get(key)
        if f is None:
            path = FONT_PATHS.get(script, FALLBACK_FONT)
            f = pygame.font.Font(path, size)
            try:
                f.set_script(script)
            except Exception:
                pass
            if rtl:
                try:
                    f.set_direction(pygame.DIRECTION_RTL)
                except Exception:
                    pass
            self._fonts[key] = f
        return f

    def get_stamp(self, lang_entry: dict, size: int, angle_deg: float = 0.0) -> np.ndarray:
        q_ang = int(round(angle_deg / 5.0) * 5)
        key = (lang_entry["id"], size, q_ang)
        cached = self._stamps.get(key)
        if cached is not None:
            return cached

        script = lang_entry["script"]
        rtl = lang_entry["rtl"]
        text = lang_entry["text"]
        # Use Segoe UI Italic for Latin-extended African/IPA chars missing in Georgia Italic
        if script == "Latn" and any(ord(ch) > 0x017F for ch in text):
            font = pygame.font.Font(r"C:\Windows\Fonts\segoeuii.ttf", size)
        else:
            font = self._get_font(script, size, rtl)

        # Verify glyph support cleanly; fallback to segoeui if needed
        if any(m is None for m in font.metrics(text)):
            font = pygame.font.Font(FALLBACK_FONT, size)
            try:
                font.set_script(script)
            except Exception:
                pass
            if rtl:
                try:
                    font.set_direction(pygame.DIRECTION_RTL)
                except Exception:
                    pass

        surf = font.render(text, True, (255, 255, 255))
        if q_ang != 0:
            surf = pygame.transform.rotate(surf, q_ang)

        # pygame.surfarray.array_alpha reads (w, h) -> transpose to (h, w) float [0..1]
        alpha_wh = pygame.surfarray.pixels_alpha(surf).copy()
        del surf
        alpha_hw = (alpha_wh.T.astype(np.float32) / 255.0)
        # Trim empty border rows/cols for tight packing
        ys, xs = np.nonzero(alpha_hw > 0.05)
        if len(ys) > 0:
            alpha_hw = alpha_hw[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
        else:
            alpha_hw = np.zeros((2, 2), dtype=np.float32)

        self._stamps[key] = alpha_hw
        return alpha_hw


def _load_country_polygons() -> tuple[list[tuple[str, list]], dict[str, int]]:
    data = json.loads(gd.GEOJSON_PATH.read_text(encoding="utf-8"))
    countries: list[tuple[str, list]] = []
    iso_to_cid: dict[str, int] = {}
    for feat in data["features"]:
        props = feat["properties"]
        iso = props.get("ADM0_A3") or props.get("ISO_A3") or props.get("ADMIN") or "UNK"
        if iso == "ATA":
            # Keep Antarctica lightly populated or skip dense hero words there
            pass
        geom = feat["geometry"]
        gtype = geom["type"]
        polys = [geom["coordinates"]] if gtype == "Polygon" else geom["coordinates"]
        if iso not in iso_to_cid:
            iso_to_cid[iso] = len(iso_to_cid) + 1
        countries.append((iso, polys))
    return countries, iso_to_cid


def _rasterize_countries(
    w: int,
    h: int,
    lon_min: float,
    lon_max: float,
    lat_min: float,
    lat_max: float,
    countries: list[tuple[str, list]],
    iso_to_cid: dict[str, int],
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize countries onto (h, w) cid_map (uint16) and land_mask (uint8)."""
    img = Image.new("I;16", (w, h), 0)
    draw = ImageDraw.Draw(img)

    sx = w / (lon_max - lon_min)
    sy = h / (lat_max - lat_min)

    for iso, polys in countries:
        cid = iso_to_cid[iso]
        for poly in polys:
            ring = poly[0]
            # Quick bbox reject
            lons = [pt[0] for pt in ring]
            lats = [pt[1] for pt in ring]
            if max(lons) < lon_min or min(lons) > lon_max or max(lats) < lat_min or min(lats) > lat_max:
                continue
            pts = [((pt[0] - lon_min) * sx, (lat_max - pt[1]) * sy) for pt in ring]
            if len(pts) >= 3:
                draw.polygon(pts, fill=cid)

    cid_map = np.asarray(img, dtype=np.uint16)
    land_mask = (cid_map > 0).astype(np.uint8)
    return cid_map, land_mask


def _build_region_lookup(
    iso_to_cid: dict[str, int],
) -> tuple[dict[int, list[dict]], list[tuple[dict, float, float, float, float, set[int]]]]:
    """Precompute country-to-languages map and sub-national box overrides."""
    cid_to_langs: dict[int, list[dict]] = {}
    boxed_langs: list[tuple[dict, float, float, float, float, set[int]]] = []

    for entry in gd.LANGUAGES:
        cids = {iso_to_cid[code] for code in entry["iso"] if code in iso_to_cid}
        if entry["boxes"]:
            for bx in entry["boxes"]:
                boxed_langs.append((entry, bx[0], bx[1], bx[2], bx[3], cids))
        else:
            for cid in cids:
                cid_to_langs.setdefault(cid, []).append(entry)

    # Ensure only Hindi is the country-wide fallback for IND so southern/eastern scripts never leak north
    ind_cid = iso_to_cid.get("IND")
    if ind_cid:
        found = next((x for x in gd.LANGUAGES if x["lang"] == "Hindi"), None)
        if found:
            cid_to_langs.setdefault(ind_cid, []).append(found)
    return cid_to_langs, boxed_langs


def _pick_language(
    cid: int,
    lon: float,
    lat: float,
    cid_to_langs: dict[int, list[dict]],
    boxed_langs: list[tuple[dict, float, float, float, float, set[int]]],
    rng: random.Random,
) -> dict:
    # Check sub-national regional boxes first (Navajo, Maharashtra, Karnataka, Telugu, etc.)
    box_matches = [
        item
        for (item, x0, y0, x1, y1, cids) in boxed_langs
        if x0 <= lon <= x1 and y0 <= lat <= y1 and (not cids or cid in cids)
    ]
    if box_matches and rng.random() < 0.94:
        weights = [max(8, it["n"]) for it in box_matches]
        return rng.choices(box_matches, weights=weights, k=1)[0]

    pool = cid_to_langs.get(cid)
    if pool:
        weights = [max(5, it["n"] ** 0.72) for it in pool]
        return rng.choices(pool, weights=weights, k=1)[0]

    return gd.LANGUAGES[rng.randrange(0, 6)]


def build_single_atlas(
    key: str,
    countries: list[tuple[str, list]],
    iso_to_cid: dict[str, int],
    cid_to_langs: dict[int, list[dict]],
    boxed_langs: list[tuple[dict, float, float, float, float, set[int]]],
    glyphs: ShapedGlyphCache,
    force: bool = False,
) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    w, h, lon_min, lon_max, lat_min, lat_max, sizes = ATLAS_SPECS[key]

    out_png = CACHE_DIR / f"{key}_{w}x{h}.png"
    out_lid = CACHE_DIR / f"{key}_lang_id.npy"
    out_mask = CACHE_DIR / f"{key}_land_mask.npy"
    if key == "world":
        out_png = CACHE_DIR / "world_atlas_4096x2048.png"
        out_lid = CACHE_DIR / "world_lang_id.npy"
        out_mask = CACHE_DIR / "world_land_mask.npy"
        out_mask_png = CACHE_DIR / "world_land_mask.png"
    else:
        out_png = CACHE_DIR / f"{key}_{w}x{h}.png"
        out_lid = CACHE_DIR / f"{key}_lang_id.npy"
        out_mask = CACHE_DIR / f"{key}_land_mask.npy"
        out_mask_png = None

    if not force and out_png.exists() and out_lid.exists() and out_mask.exists():
        print(f"Cached {key} already exists -> skipping.")
        return

    t0 = time.perf_counter()
    cid_map, land_mask = _rasterize_countries(w, h, lon_min, lon_max, lat_min, lat_max, countries, iso_to_cid)

    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    lang_id_map = np.zeros((h, w), dtype=np.uint16)
    occ = np.zeros((h, w), dtype=np.uint8)

    # Subtle 1px rose coastline border trace on landmass boundary for crisp globe silhouette
    edge = (
        (land_mask != np.roll(land_mask, 1, axis=1))
        | (land_mask != np.roll(land_mask, -1, axis=1))
        | (land_mask != np.roll(land_mask, 1, axis=0))
        | (land_mask != np.roll(land_mask, -1, axis=0))
    ) & (land_mask > 0)
    rgb[edge] = np.array([118, 48, 86], dtype=np.uint8)

    rng = random.Random(4200 + hash(key) % 997)
    # Pre-filter Antarctica out of dense placement so inhabited continents pack maximally
    ata_cid = iso_to_cid.get("ATA", -1)
    valid_mask = land_mask & (cid_map != ata_cid)
    land_ys, land_xs = np.nonzero(valid_mask)
    if len(land_ys) == 0:
        raise RuntimeError(f"Empty land mask for region {key}")

    placed = 0
    # Dense multi-size packing passes (extra micro pass fills narrow peninsulas like South India, Italy, Japan)
    pass_budgets = [
        (sizes[0], 2600 if key == "world" else 750),
        (sizes[1], 7500 if key == "world" else 1900),
        (sizes[2], 16000 if key == "world" else 3600),
        (sizes[3], 32000 if key == "world" else 5600),
        (max(7, sizes[3] - 2), 28000 if key == "world" else 4200),
    ]

    # Pre-shuffle land coordinate candidates once for fast sampling
    n_land = len(land_ys)
    for px_size, attempts in pass_budgets:
        idxs = np.random.default_rng(1000 + px_size).integers(0, n_land, size=attempts)
        for idx in idxs:
            cy = int(land_ys[idx])
            cx = int(land_xs[idx])
            if occ[cy, cx]:
                continue

            lat = lat_max - (cy / h) * (lat_max - lat_min)
            lon = lon_min + (cx / w) * (lon_max - lon_min)
            cid = int(cid_map[cy, cx])

            lang = _pick_language(cid, lon, lat, cid_to_langs, boxed_langs, rng)
            # Slight organic tilt (-10 to +10 deg) on Latin words, straight crisp on Indic/Arab/CJK
            ang = rng.choice((-8, -4, 0, 4, 8)) if lang["script"] == "Latn" else 0
            stamp = glyphs.get_stamp(lang, px_size, ang)
            sh, sw = stamp.shape

            x0 = cx - sw // 2
            y0 = cy - sh // 2
            x1 = x0 + sw
            y1 = y0 + sh
            if x0 < 2 or y0 < 2 or x1 >= w - 2 or y1 >= h - 2:
                continue

            # Ensure 1px breathing gap around word
            pad_occ = occ[y0 - 1 : y1 + 1, x0 - 1 : x1 + 1]
            if np.any(pad_occ):
                continue

            # Allow narrow coastal peninsulas (South India, Italy, Japan) to fill cleanly with micro words
            min_land = 0.56 if px_size <= sizes[3] else 0.72
            land_patch = land_mask[y0:y1, x0:x1]
            if float(land_patch.mean()) < min_land:
                continue

            # Composite luminous rose typography
            col = WORD_PALETTE[rng.randrange(0, len(WORD_PALETTE))].astype(np.float32)
            # Brighten larger anchor words slightly
            if px_size == sizes[0]:
                col = np.clip(col * 1.12, 0, 255)
            a = stamp[..., None]
            dst = rgb[y0:y1, x0:x1].astype(np.float32)
            blended = np.clip(dst * (1.0 - a) + col[None, None, :] * a, 0, 255).astype(np.uint8)
            rgb[y0:y1, x0:x1] = blended

            mask_word = stamp > 0.14
            lid_slice = lang_id_map[y0:y1, x0:x1]
            lid_slice[mask_word] = lang["id"]
            occ[y0:y1, x0:x1] = 1
            placed += 1

    Image.fromarray(rgb, mode="RGB").save(out_png, format="PNG", optimize=True)
    np.save(out_lid, lang_id_map)
    np.save(out_mask, land_mask)
    if out_mask_png is not None:
        Image.fromarray((land_mask * 255).astype(np.uint8), mode="L").save(out_mask_png, format="PNG")

    dt = time.perf_counter() - t0
    print(f"Built atlas '{key}' ({w}x{h}): {placed} words placed in {dt:.1f}s -> {out_png.name}")


def ensure_all_atlases(force: bool = False) -> None:
    keys = ("world", "india_detail", "europe_detail", "americas_detail")
    if not force:
        all_ready = True
        for k in keys:
            w, h = ATLAS_SPECS[k][:2]
            png = CACHE_DIR / ("world_atlas_4096x2048.png" if k == "world" else f"{k}_{w}x{h}.png")
            lid = CACHE_DIR / f"{k}_lang_id.npy"
            msk = CACHE_DIR / f"{k}_land_mask.npy"
            if not (png.exists() and lid.exists() and msk.exists()):
                all_ready = False
                break
        if all_ready:
            return

    was_init = pygame.get_init()
    if not was_init:
        pygame.init()
    try:
        countries, iso_to_cid = _load_country_polygons()
        cid_to_langs, boxed_langs = _build_region_lookup(iso_to_cid)
        glyphs = ShapedGlyphCache()
        for key in keys:
            build_single_atlas(key, countries, iso_to_cid, cid_to_langs, boxed_langs, glyphs, force=force)
    finally:
        if not was_init:
            pygame.quit()


if __name__ == "__main__":
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    force_flag = "--force" in sys.argv
    ensure_all_atlases(force=force_flag)

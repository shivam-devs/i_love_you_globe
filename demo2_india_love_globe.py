"""Demo 2: India-Special Fullscreen Romantic Stardust Globe (Kashmir to Kanyakumari)."""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import random
import sys

import pygame

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import globe_engine as ge

W, H = 540, 960
DURATION = 20.0
BG_COLOR = (7, 5, 13)

FONT_GEORGIAB = r"C:\Windows\Fonts\georgiab.ttf"
FONT_GEORGIAI = r"C:\Windows\Fonts\georgiai.ttf"
FONT_NIRMALA = r"C:\Windows\Fonts\Nirmala.ttc"
FONT_CONSOLAB = r"C:\Windows\Fonts\consolab.ttf"
FONT_SEGOEUIB = r"C:\Windows\Fonts\segoeuib.ttf"

# Keyframes: (t, cam_lat, cam_lon, cam_dist, look_lat, look_lon, look_radius)
_CAM_KEYS = [
    (0.0, 22.0, -30.0, 3.25, 0.0, 0.0, 0.0),
    (3.8, 22.0, 62.0, 2.95, 18.0, 74.0, 0.16),
    (5.8, 30.0, 75.5, 1.38, 30.5, 76.5, 0.72),   # Punjab / Kashmir / North India
    (8.0, 25.5, 77.5, 1.30, 25.8, 79.5, 0.78),   # Delhi / Hindi Belt / UP / MP
    (10.4, 19.2, 74.8, 1.28, 19.5, 76.5, 0.80),  # Maharashtra (Marathi) & Gujarat
    (12.6, 16.5, 79.5, 1.30, 16.0, 79.5, 0.78),  # Telangana / Karnataka / Odisha
    (14.8, 11.2, 77.5, 1.30, 11.0, 78.2, 0.78),  # Tamil Nadu / Kerala
    (17.2, 18.0, 78.0, 3.28, -5.0, 78.0, 0.08),  # Pull back over glowing India & Earth
    (20.0, 18.0, 96.0, 3.28, -5.0, 96.0, 0.08),
]

_STATE_BADGES = [
    (5.0, 7.2, "PUNJAB  ·  NORTH INDIA", "ਮੈਂ ਤੈਨੂੰ ਪਿਆਰ ਕਰਦਾ ਹਾਂ", "Guru"),
    (7.2, 9.6, "HINDI BELT  ·  DELHI · UP · MP", "मैं तुमसे प्यार करता हूँ", "Deva"),
    (9.6, 12.0, "MAHARASHTRA  ·  MUMBAI · PUNE", "माझं तुझ्यावर प्रेम आहे", "Deva"),
    (12.0, 14.0, "ANDHRA & KARNATAKA", "నేను నిన్ను ప్రేమిస్తున్నాను", "Telu"),
    (14.0, 16.2, "TAMIL NADU  ·  SOUTH INDIA", "நான் உன்னை காதலிக்கிறேன்", "Taml"),
]


class Demo2Engine:
    """Fullscreen romantic rose-gold globe with India state-by-state fly-in & fireflies."""

    def __init__(self, scale: float = 0.65) -> None:
        rw = max(240, int(W * scale))
        rh = max(400, int(H * scale))
        self.rw, self.rh = rw, rh
        self.renderer = ge.GlobeRenderer(rw, rh, fov_deg=44.0)

        self.f_pill = pygame.font.Font(FONT_CONSOLAB, 12)
        self.f_title = pygame.font.Font(FONT_GEORGIAB, 24)
        self.f_sub = pygame.font.Font(FONT_GEORGIAI, 17)
        self.f_quote = pygame.font.Font(FONT_GEORGIAI, 21)
        self.f_cta = pygame.font.Font(FONT_SEGOEUIB, 14)

        self._indic_fonts: dict[str, pygame.font.Font] = {}
        rng = random.Random(2026)
        self.fireflies = [
            (
                rng.uniform(0, W),
                rng.uniform(0, H),
                rng.uniform(8.0, 22.0),
                rng.uniform(0, math.tau),
                rng.choice(((255, 217, 125), (245, 166, 200), (235, 226, 248))),
                rng.choice((1, 1, 2)),
            )
            for _ in range(70)
        ]

    def _get_indic_font(self, script: str) -> pygame.font.Font:
        f = self._indic_fonts.get(script)
        if f is None:
            f = pygame.font.Font(FONT_NIRMALA, 22)
            try:
                f.set_script(script)
            except Exception:
                pass
            self._indic_fonts[script] = f
        return f

    def _catmull_lerp(self, t: float) -> tuple[float, ...]:
        if t <= _CAM_KEYS[0][0]:
            return _CAM_KEYS[0][1:]
        if t >= _CAM_KEYS[-1][0]:
            return _CAM_KEYS[-1][1:]
        for idx in range(len(_CAM_KEYS) - 1):
            k0, k1 = _CAM_KEYS[idx], _CAM_KEYS[idx + 1]
            if k0[0] <= t <= k1[0]:
                u = ge.ease_in_out_cubic((t - k0[0]) / max(1e-5, k1[0] - k0[0]))
                return tuple(k0[j] + (k1[j] - k0[j]) * u for j in range(1, len(k0)))
        return _CAM_KEYS[-1][1:]

    def render_frame(self, screen: pygame.Surface, t_sec: float) -> None:
        t = t_sec % DURATION
        land_reveal = ge.smoothstep(t / 0.9)
        word_u = ge.clamp01((t - 0.3) / 4.0)
        active_langs = max(1, min(189, int(round(1 + (1.0 - (1.0 - word_u) ** 1.6) * 188))))

        cam_lat, cam_lon, cam_dist, look_lat, look_lon, look_rad = self._catmull_lerp(t)
        globe_surf = self.renderer.render_to_surface(
            cam_lat=cam_lat,
            cam_lon=cam_lon,
            cam_dist=cam_dist,
            look_lat=look_lat,
            look_lon=look_lon,
            look_radius=look_rad,
            active_langs=active_langs,
            land_reveal=land_reveal,
            t_sec=t,
            palette_mode="india_gold",
            bg_rgb=BG_COLOR,
        )
        if (self.rw, self.rh) != (W, H):
            screen.blit(pygame.transform.smoothscale(globe_surf, (W, H)), (0, 0))
        else:
            screen.blit(globe_surf, (0, 0))

        # Floating golden/rose fireflies
        for fx0, fy0, spd, phase, col, rad in self.fireflies:
            fx = int((fx0 + math.sin(t * 0.8 + phase) * 14.0) % W)
            fy = int((fy0 - t * spd + math.cos(t * 0.6 + phase) * 8.0) % H)
            tw = max(0.08, min(1.0, 0.52 + 0.48 * math.sin(t * 2.4 + phase)))
            c = (int(col[0] * tw), int(col[1] * tw), int(col[2] * tw))
            pygame.draw.circle(screen, c, (fx, fy), rad)

        # Minimal top header cleanly above orbital rim
        top_pill_w = 290
        pygame.draw.rect(screen, (20, 14, 32), (W // 2 - top_pill_w // 2, 24, top_pill_w, 28), border_radius=14)
        pygame.draw.rect(screen, (112, 74, 106), (W // 2 - top_pill_w // 2, 24, top_pill_w, 28), width=1, border_radius=14)
        p_txt = self.f_pill.render("189 LANGUAGES  ·  ONE FEELING", True, (255, 217, 125))
        screen.blit(p_txt, (W // 2 - p_txt.get_width() // 2, 32))

        # State-by-state poetic badge during India fly-in (5.0s -> 16.2s)
        for t0, t1, region_lbl, phrase, script in _STATE_BADGES:
            if t0 <= t < t1:
                fade = min(ge.smoothstep((t - t0) / 0.4), ge.smoothstep((t1 - t) / 0.4))
                card_w, card_h = 440, 86
                cx, cy = W // 2 - card_w // 2, 738
                bg_c = (int(16 * fade + 7 * (1 - fade)), int(11 * fade + 5 * (1 - fade)), int(26 * fade + 13 * (1 - fade)))
                bd_c = (int(160 * fade), int(95 * fade), int(125 * fade))
                pygame.draw.rect(screen, bg_c, (cx, cy, card_w, card_h), border_radius=20)
                pygame.draw.rect(screen, bd_c, (cx, cy, card_w, card_h), width=2, border_radius=20)

                r_s = self.f_pill.render(region_lbl, True, (int(255 * fade), int(217 * fade), int(125 * fade)))
                screen.blit(r_s, (W // 2 - r_s.get_width() // 2, cy + 16))
                f_ind = self._get_indic_font(script)
                ph_s = f_ind.render(phrase, True, (int(248 * fade), int(208 * fade), int(228 * fade)))
                screen.blit(ph_s, (W // 2 - ph_s.get_width() // 2, cy + 40))

        # Climax Hinglish Quote + CTA (16.4s -> 20.0s)
        if t >= 16.4:
            qu = ge.smoothstep((t - 16.4) / 0.9)
            q1 = self.f_quote.render("28 States. 189 Languages. Ek hi ehsaas...", True, (int(246 * qu), int(240 * qu), int(252 * qu)))
            q2 = self.f_title.render("...I Love You.", True, (int(245 * qu), int(166 * qu), int(200 * qu)))
            screen.blit(q1, (W // 2 - q1.get_width() // 2, 686))
            screen.blit(q2, (W // 2 - q2.get_width() // 2, 720))

            if t >= 17.2:
                cu = ge.smoothstep((t - 17.2) / 0.6)
                pw, ph = 240, 36
                px, py = W // 2 - pw // 2, 774
                pygame.draw.rect(screen, (int(46 * cu), int(22 * cu), int(38 * cu)), (px, py, pw, ph), border_radius=18)
                pygame.draw.rect(screen, (int(245 * cu), int(146 * cu), int(190 * cu)), (px, py, pw, ph), width=2, border_radius=18)
                cta = self.f_cta.render('Comment "CODE"  ♥', True, (int(255 * cu), int(228 * cu), int(240 * cu)))
                screen.blit(cta, (W // 2 - cta.get_width() // 2, py + 8))


def run_snapshots(snap_dir: Path) -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        eng = Demo2Engine(scale=1.0)
        surf = pygame.Surface((W, H))
        snap_dir.mkdir(parents=True, exist_ok=True)
        for t_sec, name in (
            (3.0, "demo2_03.0s_world.png"),
            (8.2, "demo2_08.2s_hindi.png"),
            (10.6, "demo2_10.6s_marathi.png"),
            (14.6, "demo2_14.6s_tamil.png"),
            (18.5, "demo2_18.5s_climax.png"),
        ):
            eng.render_frame(surf, t_sec)
            out = snap_dir / name
            pygame.image.save(surf, str(out))
            print(f"Saved {out}")
    finally:
        pygame.quit()


def run_live(pos: str | None = None) -> None:
    if pos:
        os.environ["SDL_VIDEO_WINDOW_POS"] = pos
    pygame.init()
    try:
        screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Demo 2: India-Special Stardust Globe (@shubham_bramhane16)")
        eng = Demo2Engine(scale=0.62)
        clock = pygame.time.Clock()
        paused = False
        sim_t = 0.0
        running = True
        while running:
            dt = clock.tick(60) / 1000.0
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif ev.key == pygame.K_SPACE:
                        paused = not paused
                    elif ev.key == pygame.K_r:
                        sim_t = 0.0
            if not paused:
                sim_t = (sim_t + dt) % DURATION
            eng.render_frame(screen, sim_t)
            pygame.display.flip()
    finally:
        pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, default=None)
    parser.add_argument("--pos", type=str, default=None)
    args = parser.parse_args()
    if args.snapshot is not None:
        run_snapshots(args.snapshot)
    else:
        run_live(args.pos)

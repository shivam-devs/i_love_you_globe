"""Demo 1: Pure Python Split-Screen Dev UI ('I Love You' 3D Typographic Globe)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import time

import pygame

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import globe_data as gd
import globe_engine as ge

W, H = 540, 960
DURATION = 24.0

FONT_SEGOEUIB = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_SEGOEUI = r"C:\Windows\Fonts\segoeui.ttf"
FONT_GEORGIAI = r"C:\Windows\Fonts\georgiai.ttf"
FONT_CONSOLA = r"C:\Windows\Fonts\consola.ttf"
FONT_CONSOLAB = r"C:\Windows\Fonts\consolab.ttf"

WIN_BG = (10, 10, 15)
WIN_BORDER = (34, 32, 46)
EDITOR_BG = (11, 10, 17)
ROSE_ACCENT = (255, 75, 114)
ROSE_SOFT = (246, 180, 210)
GOLD_KEY = (246, 210, 139)
MINT_NUM = (154, 230, 200)
COMMENT_COL = (124, 114, 148)


def _catmull_lerp(keys: list[tuple[float, ...]], t: float) -> tuple[float, ...]:
    """Smooth cubic Hermite/cosine interpolation across timeline keyframes."""
    if t <= keys[0][0]:
        return keys[0][1:]
    if t >= keys[-1][0]:
        return keys[-1][1:]
    for idx in range(len(keys) - 1):
        k0 = keys[idx]
        k1 = keys[idx + 1]
        if k0[0] <= t <= k1[0]:
            u = ge.ease_in_out_cubic((t - k0[0]) / max(1e-5, k1[0] - k0[0]))
            return tuple(k0[j] + (k1[j] - k0[j]) * u for j in range(1, len(k0)))
    return keys[-1][1:]


# Keyframes: (t, cam_lat, cam_lon, cam_dist, look_lat, look_lon, look_radius)
_CAM_KEYS = [
    (0.0, 22.0, -75.0, 2.78, 0.0, 0.0, 0.0),
    (3.8, 20.0, -35.0, 2.70, 0.0, 0.0, 0.0),
    (7.5, 25.0, -96.0, 2.55, 22.0, -95.0, 0.25),
    (9.2, 29.0, -104.0, 1.36, 23.0, -97.0, 0.72),   # USA / Navajo / Mexico low fly-in
    (11.4, 34.0, -92.0, 1.44, 31.0, -82.0, 0.68),
    (13.2, 47.0, 6.0, 1.34, 48.0, 13.0, 0.74),      # Western & Central Europe fly-in
    (15.4, 44.0, 18.0, 1.42, 40.0, 28.0, 0.68),
    (17.4, 19.5, 76.5, 1.32, 21.0, 79.0, 0.76),     # India state-by-state fly-in
    (19.4, 21.0, 82.0, 1.50, 16.0, 80.0, 0.62),
    (21.2, 16.0, 72.0, 2.86, -8.0, 72.0, 0.12),     # Orbital pull-back lifting globe above quote
    (24.0, 14.0, 105.0, 2.86, -8.0, 105.0, 0.12),
]


class Demo1Engine:
    """Split-screen developer workstation UI + 3D typographic globe."""

    def __init__(self, scale: float = 0.72) -> None:
        self.vp_x, self.vp_y, self.vp_w, self.vp_h = 15, 44, 510, 514
        rw = max(240, int(self.vp_w * scale))
        rh = max(240, int(self.vp_h * scale))
        self.rw, self.rh = rw, rh
        self.renderer = ge.GlobeRenderer(rw, rh, fov_deg=42.0)

        self.f_win = pygame.font.Font(FONT_SEGOEUIB, 13)
        self.f_mono_sm = pygame.font.Font(FONT_CONSOLA, 11)
        self.f_mono = pygame.font.Font(FONT_CONSOLA, 12)
        self.f_mono_b = pygame.font.Font(FONT_CONSOLAB, 12)
        self.f_hud_num = pygame.font.Font(FONT_CONSOLAB, 24)
        self.f_hud_lbl = pygame.font.Font(FONT_CONSOLA, 11)
        self.f_hook = pygame.font.Font(FONT_SEGOEUIB, 20)
        self.f_quote = pygame.font.Font(FONT_GEORGIAI, 21)
        self.f_cta = pygame.font.Font(FONT_SEGOEUIB, 14)
        self.f_code_fallback = pygame.font.Font(r"C:\Windows\Fonts\segoeui.ttf", 12)
        self.f_code_mmr = pygame.font.Font(r"C:\Windows\Fonts\mmrtext.ttf", 12)
        self.f_heart = pygame.font.Font(r"C:\Windows\Fonts\seguisym.ttf" if Path(r"C:\Windows\Fonts\seguisym.ttf").exists() else FONT_SEGOEUI, 15)

        # Precompute cumulative sentence counts for crisp tabular odometer
        self.cum_sentences: list[int] = []
        acc = 0
        for item in gd.LANGUAGES:
            acc += item["n"]
            self.cum_sentences.append(acc)

    def _draw_rounded_panel(self, surf: pygame.Surface, rect: tuple[int, int, int, int], fill, border) -> None:
        pygame.draw.rect(surf, fill, rect, border_radius=12)
        pygame.draw.rect(surf, border, rect, width=1, border_radius=12)

    def render_frame(self, screen: pygame.Surface, t_sec: float) -> None:
        t = t_sec % DURATION
        screen.fill((0, 0, 0))

        # 1. Top macOS 3D Viewport Window (512 x 580)
        top_rect = (14, 12, 512, 578)
        self._draw_rounded_panel(screen, top_rect, WIN_BG, WIN_BORDER)

        # macOS window header bar
        for idx, dot_col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
            pygame.draw.circle(screen, dot_col, (32 + idx * 16, 28), 5)
        title_s = self.f_mono_sm.render("i_love_you_globe — Python 3D", True, (195, 190, 212))
        screen.blit(title_s, (top_rect[0] + top_rect[2] // 2 - title_s.get_width() // 2, 21))
        url_s = self.f_mono_sm.render("pygame-ce · 60fps", True, (112, 108, 134))
        screen.blit(url_s, (top_rect[0] + top_rect[2] - url_s.get_width() - 14, 21))
        pygame.draw.line(screen, (28, 26, 40), (15, 42), (525, 42), 1)

        # Timeline progress calculations
        land_reveal = ge.smoothstep(t / 1.1)
        word_u = ge.clamp01((t - 0.5) / 7.2)
        # Rapid front-loaded word count ramp matching 23,733 sentences by t=7.7s
        eased_word = 1.0 - (1.0 - word_u) ** 1.75
        active_langs = max(1, min(189, int(round(1 + eased_word * 188))))
        if t < 0.5:
            active_langs = max(1, int((t / 0.5) * 6))
        sent_count = self.cum_sentences[active_langs - 1]

        cam_lat, cam_lon, cam_dist, look_lat, look_lon, look_rad = _catmull_lerp(_CAM_KEYS, t)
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
            palette_mode="rose_dev",
            bg_rgb=WIN_BG,
        )
        if (self.rw, self.rh) != (self.vp_w, self.vp_h):
            globe_scaled = pygame.transform.smoothscale(globe_surf, (self.vp_w, self.vp_h))
            screen.blit(globe_scaled, (self.vp_x, self.vp_y))
        else:
            screen.blit(globe_surf, (self.vp_x, self.vp_y))

        # Top-left HUD tabular counters
        screen.blit(self.f_hud_lbl.render("sentences", True, (150, 142, 174)), (28, 56))
        s_main = self.f_hud_num.render(f"{sent_count:,}", True, (244, 238, 252))
        s_tot = self.f_mono_sm.render(" / 23,733", True, (118, 110, 142))
        screen.blit(s_main, (28, 70))
        screen.blit(s_tot, (28 + s_main.get_width() + 2, 79))

        screen.blit(self.f_hud_lbl.render("languages", True, (150, 142, 174)), (28, 102))
        l_main = self.f_hud_num.render(f"{active_langs}", True, ROSE_SOFT)
        l_tot = self.f_mono_sm.render(" / 189", True, (118, 110, 142))
        screen.blit(l_main, (28, 116))
        screen.blit(l_tot, (28 + l_main.get_width() + 2, 125))

        # Climax Quote & CTA overlay (19.6s -> 24.0s)
        if t >= 19.6:
            qu = ge.smoothstep((t - 19.6) / 1.1)
            q1 = self.f_quote.render("Every country says it differently.", True, (int(244 * qu), int(240 * qu), int(250 * qu)))
            q2 = self.f_quote.render("Every heart means the same.", True, (int(244 * qu), int(240 * qu), int(250 * qu)))
            screen.blit(q1, (270 - q1.get_width() // 2, 422))
            screen.blit(q2, (270 - q2.get_width() // 2, 449))

            if t >= 20.6:
                cu = ge.smoothstep((t - 20.6) / 0.7)
                pill_w, pill_h = 224, 34
                px, py = 270 - pill_w // 2, 492
                fill_col = (int(48 * cu), int(18 * cu), int(34 * cu))
                bord_col = (int(255 * cu), int(75 * cu), int(114 * cu))
                pygame.draw.rect(screen, fill_col, (px, py, pill_w, pill_h), border_radius=17)
                pygame.draw.rect(screen, bord_col, (px, py, pill_w, pill_h), width=2, border_radius=17)
                cta_s = self.f_cta.render('Comment "CODE"  ♥', True, (int(255 * cu), int(224 * cu), int(238 * cu)))
                screen.blit(cta_s, (270 - cta_s.get_width() // 2, py + 7))

        # Bottom status bar of top panel: 4-stage phase tracker + clock
        pygame.draw.line(screen, (28, 26, 40), (15, 558), (525, 558), 1)
        phase_idx = 0 if t < 1.1 else (1 if t < 7.6 else (2 if t < 19.6 else 3))
        phases = ("land", "words", "fly-in", "quote")
        px_cur = 28
        for idx, pname in enumerate(phases):
            active = idx == phase_idx
            dot_c = ROSE_ACCENT if active else (68, 62, 86)
            txt_c = (242, 236, 250) if active else (106, 98, 126)
            pygame.draw.circle(screen, dot_c, (px_cur, 574), 4)
            ps = self.f_mono_b.render(pname, True, txt_c) if active else self.f_mono.render(pname, True, txt_c)
            screen.blit(ps, (px_cur + 9, 567))
            px_cur += ps.get_width() + 26

        clk = self.f_mono.render(f"00:{int(t):02d} / 00:24", True, (150, 144, 172))
        screen.blit(clk, (514 - clk.get_width(), 567))

        # 2. Middle Hook Text (between viewport & editor)
        h1 = self.f_hook.render('pov: i wrote "i love you" 23,733 times...', True, (246, 244, 250))
        h2 = self.f_hook.render("and it became the world", True, ROSE_SOFT)
        screen.blit(h1, (270 - h1.get_width() // 2, 601))
        screen.blit(h2, (270 - h2.get_width() // 2, 628))

        # 3. Bottom VS Code Mockup (512 x 284 -> y=664..948)
        ed_rect = (14, 664, 512, 284)
        self._draw_rounded_panel(screen, ed_rect, EDITOR_BG, WIN_BORDER)

        # Editor tabs
        pygame.draw.rect(screen, (18, 16, 27), (15, 665, 510, 28), border_top_left_radius=12, border_top_right_radius=12)
        tabs = (("languages.json", True), ("countries.geo.json", False), ("globe.py", False))
        tx = 24
        for tname, is_act in tabs:
            ts = self.f_mono_b.render(tname, True, (242, 236, 250) if is_act else (112, 106, 134))
            screen.blit(ts, (tx, 672))
            if is_act:
                pygame.draw.line(screen, ROSE_ACCENT, (tx, 691), (tx + ts.get_width(), 691), 2)
            tx += ts.get_width() + 24

        # Live streaming lines from languages.json synced to active_langs
        max_rows = 9
        total_lines = len(gd.LANGUAGES)
        # Scroll window smoothly as active_langs advances from 1 to 189
        end_idx = active_langs
        start_idx = max(0, end_idx - max_rows + 1)
        cur_y = 702
        last_col = 48

        for row_i in range(max_rows):
            lang_idx = start_idx + row_i
            if lang_idx < total_lines and lang_idx < active_langs:
                entry = gd.LANGUAGES[lang_idx]
                ln_no = lang_idx + 2
                ln_s = self.f_mono_sm.render(f"{ln_no:3d}", True, (76, 68, 98))
                screen.blit(ln_s, (22, cur_y + 2))

                # Format JSON syntax tokens safely without overflowing width
                l_name = entry["lang"]
                # Render script safely via fallback if needed for JSON preview
                phrase = entry["text"] if len(entry["text"]) <= 18 else entry["text"][:16] + ".."
                p1 = self.f_mono.render('{ "lang": ', True, (182, 174, 204))
                p2 = self.f_mono.render(f'"{l_name}"', True, GOLD_KEY)
                p3 = self.f_mono.render(', "n": ', True, (182, 174, 204))
                p4 = self.f_mono.render(f'{entry["n"]}', True, MINT_NUM)
                p5 = self.f_mono.render(', "txt": ', True, (182, 174, 204))

                x_c = 52
                for part in (p1, p2, p3, p4, p5):
                    screen.blit(part, (x_c, cur_y + 1))
                    x_c += part.get_width()

                txt_font = self.f_code_mmr if entry["script"] == "Mymr" else self.f_code_fallback
                txt_surf = txt_font.render(f'"{phrase}"', True, ROSE_SOFT)
                avail = 510 - x_c
                if avail > 20:
                    if txt_surf.get_width() > avail:
                        screen.blit(txt_surf, (x_c, cur_y), (0, 0, avail, txt_surf.get_height()))
                    else:
                        screen.blit(txt_surf, (x_c, cur_y))
                    x_c += min(avail, txt_surf.get_width())

                if x_c + 12 < 520:
                    br = self.f_mono.render(" },", True, (182, 174, 204))
                    screen.blit(br, (x_c, cur_y + 1))
                    last_col = (x_c - 40) // 7

                # Glowing rose cursor on active typing line
                if lang_idx == active_langs - 1 and int(t * 6) % 2 == 0 and x_c + 18 < 522:
                    pygame.draw.rect(screen, ROSE_ACCENT, (x_c + 16, cur_y + 2, 7, 15))

            elif lang_idx == 189 and active_langs == 189:
                ln_s = self.f_mono_sm.render("192", True, (76, 68, 98))
                screen.blit(ln_s, (22, cur_y + 2))
                cm = self.f_mono.render("// 189 languages -> 23,733 sentences -> one world", True, COMMENT_COL)
                screen.blit(cm, (52, cur_y + 1))
                last_col = 48
            cur_y += 23

        # Editor bottom status bar
        pygame.draw.line(screen, (28, 26, 40), (15, 920), (525, 920), 1)
        pygame.draw.circle(screen, ROSE_ACCENT, (28, 934), 4)
        st_l = self.f_mono_sm.render("live   JSON   UTF-8", True, (176, 170, 198))
        st_r = self.f_mono_sm.render(f"Ln {min(192, active_langs + 1)}, Col {max(12, last_col)}", True, (132, 126, 158))
        screen.blit(st_l, (38, 928))
        screen.blit(st_r, (514 - st_r.get_width(), 928))


def run_snapshots(snap_dir: Path) -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    try:
        eng = Demo1Engine(scale=1.0)
        surf = pygame.Surface((W, H))
        snap_dir.mkdir(parents=True, exist_ok=True)
        for t_sec, name in (
            (3.5, "demo1_03.5s_words.png"),
            (9.2, "demo1_09.2s_americas.png"),
            (13.2, "demo1_13.2s_europe.png"),
            (17.4, "demo1_17.4s_india.png"),
            (22.5, "demo1_22.5s_quote.png"),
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
        pygame.display.set_caption("Demo 1: Python Split-Screen Globe (@shubham_bramhane16)")
        eng = Demo1Engine(scale=0.68)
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

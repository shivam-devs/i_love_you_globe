"""Deterministic 2K @ 60 FPS Exporter for Demo 3 Three.js Globe via Headless Chrome + FFmpeg."""

from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHROME_BIN = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def _find_ffmpeg() -> str:
    env_ff = shutil.which("ffmpeg")
    if env_ff:
        return env_ff
    fallback = Path(
        r"D:\python\cosmic_morph_3d\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
    )
    if fallback.exists():
        return str(fallback)
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError("FFmpeg executable not found.") from exc


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def run_capture(mode: str, check_dir: Path | None = None, out_mp4: Path | None = None) -> None:
    if not CHROME_BIN.exists():
        raise FileNotFoundError(f"Chrome not found at {CHROME_BIN}")

    done_event = threading.Event()
    fatal_errors: list[str] = []
    frame_lock = threading.Lock()
    ff_proc: subprocess.Popen | None = None
    t_start = time.perf_counter()
    frames_written = 0

    if mode == "export":
        assert out_mp4 is not None
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_bin = _find_ffmpeg()
        cmd = [
            ffmpeg_bin,
            "-y",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-r",
            "60",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-profile:v",
            "high",
            "-level:v",
            "4.2",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        ff_stderr_chunks: list[bytes] = []
        ff_proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        def _drain_stderr() -> None:
            assert ff_proc is not None and ff_proc.stderr is not None
            while True:
                chunk = ff_proc.stderr.read(4096)
                if not chunk:
                    break
                ff_stderr_chunks.append(chunk)

        threading.Thread(target=_drain_stderr, daemon=True).start()
    elif check_dir is not None:
        ff_stderr_chunks = []
        check_dir.mkdir(parents=True, exist_ok=True)
    else:
        ff_stderr_chunks = []

    class CaptureHandler(SimpleHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(PROJECT_ROOT), **kwargs)

        def log_message(self, format: str, *args) -> None:
            return

        def _ok_empty(self) -> None:
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:
            nonlocal frames_written
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length > 0 else b""

            if parsed.path == "/log":
                msg = body.decode("utf-8", errors="replace")
                print(f"[Browser] {msg}", flush=True)
                if msg.startswith(("FATAL:", "WINDOW_ERROR:", "PROMISE_ERROR:")):
                    fatal_errors.append(msg)
                    done_event.set()
                self._ok_empty()
                return

            if parsed.path == "/save_check":
                assert check_dir is not None
                qs = parse_qs(parsed.query)
                fname = Path(qs.get("name", ["check.png"])[0]).name
                dest = check_dir / fname
                dest.write_bytes(body)
                self._ok_empty()
                return

            if parsed.path == "/frame":
                assert ff_proc is not None and ff_proc.stdin is not None
                with frame_lock:
                    ff_proc.stdin.write(body)
                    frames_written += 1
                    if frames_written % 120 == 0 or frames_written == 1440:
                        elapsed = time.perf_counter() - t_start
                        pct = frames_written * 100.0 / 1440.0
                        print(f"Encoded {frames_written}/1440 ({pct:.1f}%) in {elapsed:.1f}s", flush=True)
                self._ok_empty()
                return

            if parsed.path == "/done":
                done_event.set()
                self._ok_empty()
                return

            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    port = _pick_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), CaptureHandler)
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    tmp_profile = Path(tempfile.mkdtemp(prefix="yt_globe_chrome_"))
    url = f"http://127.0.0.1:{port}/demo3_interactive_web/reel_capture.html?mode={mode}"
    chrome_cmd = [
        str(CHROME_BIN),
        "--headless=new",
        f"--user-data-dir={tmp_profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--enable-webgl",
        "--ignore-gpu-blocklist",
        "--use-gl=angle",
        "--use-angle=d3d11",
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--window-size=1440,2560",
        url,
    ]
    chrome_proc = subprocess.Popen(chrome_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        timeout_sec = 90.0 if mode == "check" else 600.0
        finished = done_event.wait(timeout=timeout_sec)
        if not finished:
            raise TimeoutError(f"Timed out after {timeout_sec:.0f}s waiting for Chrome WebGL capture ({mode}).")
        if fatal_errors:
            raise RuntimeError("Browser reported fatal errors:\n" + "\n".join(fatal_errors))
    finally:
        try:
            chrome_proc.terminate()
            chrome_proc.wait(timeout=5)
        except Exception:
            chrome_proc.kill()
        server.shutdown()
        server.server_close()
        shutil.rmtree(tmp_profile, ignore_errors=True)

    if ff_proc is not None:
        assert ff_proc.stdin is not None
        ff_proc.stdin.close()
        rc = ff_proc.wait()
        stderr_txt = b"".join(ff_stderr_chunks).decode("utf-8", errors="replace")
        if rc != 0:
            raise RuntimeError(f"FFmpeg exited with code {rc}:\n{stderr_txt}")
        assert out_mp4 is not None
        mb = out_mp4.stat().st_size / (1024 * 1024)
        print(f"Export complete: {out_mp4} ({mb:.2f} MB) in {time.perf_counter() - t_start:.1f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export 2K 60 FPS Three.js Globe Reel.")
    parser.add_argument("--check-dir", type=Path, default=None)
    parser.add_argument("--export", type=Path, default=None)
    args = parser.parse_args()

    if args.check_dir is not None:
        run_capture("check", check_dir=args.check_dir)
    elif args.export is not None:
        run_capture("export", out_mp4=args.export)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

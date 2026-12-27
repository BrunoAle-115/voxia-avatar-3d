"""Render the fluid 30 fps VoxTi Labs promotional video from the REAL Three.js WebGL app.

Captures every frame deterministically via window.__voxiaRenderAt(timeSec) at
1280x720, pipes frames directly into ffmpeg stdin, and muxes the Gemini TTS
voiceover (assets/audio/voxti_promo_es.wav) into output/voxia_voxti_labs_promo.mp4.

Also writes 4 visual QA snapshots (output/proof_*.jpg) for quick frame inspection.
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import subprocess
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "web" / "dist"
WAV_PATH = ROOT / "assets" / "audio" / "voxti_promo_es.wav"
OUT_DIR = ROOT / "output"
OUT_MP4 = OUT_DIR / "voxia_voxti_labs_promo.mp4"

FPS = 30
WIDTH = 1280
HEIGHT = 720


def start_static_server(directory: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))

    class QuietServer(socketserver.TCPServer):
        allow_reuse_address = True

    # Suppress verbose request logs
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, format, *args):
            pass

    httpd = QuietServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not DIST_DIR.exists():
        raise RuntimeError(f"Missing {DIST_DIR}. Run `npm run build` in web/ first.")
    if not WAV_PATH.exists():
        raise RuntimeError(f"Missing {WAV_PATH}. Run scripts/generate_promo_audio.py first.")

    httpd, port = start_static_server(DIST_DIR)
    url = f"http://127.0.0.1:{port}/?mode=promo"
    print(f"[video] Serving {DIST_DIR} at {url}")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=d3d11",
                    "--enable-webgl",
                    "--enable-gpu-rasterization",
                    "--ignore-gpu-blocklist",
                    "--disable-dev-shm-usage",
                ],
            )
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            page.on("pageerror", lambda exc: print(f"[pageerror] {exc}"))
            page.goto(url, wait_until="networkidle", timeout=45000)
            page.wait_for_function("() => window.__voxiaReady === true", timeout=45000)

            duration_sec = float(page.evaluate("() => window.__voxiaPromoDuration || 0"))
            errors = page.evaluate("() => window.__voxiaErrors || []")
            if errors:
                print(f"[video] Page errors detected: {errors}")
            if duration_sec <= 1.0:
                raise RuntimeError(f"Invalid promo duration: {duration_sec}")

            total_frames = int(round(duration_sec * FPS))
            print(f"[video] Capturing {total_frames} frames ({duration_sec:.2f}s @ {FPS} fps, {WIDTH}x{HEIGHT})...")

            ffmpeg_cmd = [
                "ffmpeg",
                "-y",
                "-f", "image2pipe",
                "-vcodec", "mjpeg",
                "-framerate", str(FPS),
                "-i", "-",
                "-i", str(WAV_PATH),
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                str(OUT_MP4),
            ]
            ffmpeg_log = OUT_DIR / "ffmpeg_render.log"
            log_fh = open(ffmpeg_log, "wb")
            proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log_fh)
            assert proc.stdin is not None

            proof_times = {
                int(round(1.6 * FPS)): "proof_01_intro.jpg",
                int(round(23.2 * FPS)): "proof_02_iaxti.jpg",
                int(round(30.2 * FPS)): "proof_03_sentrycore.jpg",
                int(round((duration_sec - 4.0) * FPS)): "proof_04_outro.jpg",
            }

            t_start = time.time()
            for idx in range(total_frames):
                t = idx / FPS
                page.evaluate("(sec) => window.__voxiaRenderAt(sec)", t)
                jpg_bytes = page.screenshot(type="jpeg", quality=92)
                proc.stdin.write(jpg_bytes)

                if idx in proof_times:
                    (OUT_DIR / proof_times[idx]).write_bytes(jpg_bytes)

                if (idx + 1) % 150 == 0 or idx == total_frames - 1:
                    elapsed = time.time() - t_start
                    fps_actual = (idx + 1) / max(0.01, elapsed)
                    eta = (total_frames - (idx + 1)) / max(0.1, fps_actual)
                    print(f"  [{idx+1}/{total_frames}] t={t:.1f}s | {fps_actual:.1f} cap-fps | ETA {eta:.0f}s")

            proc.stdin.close()
            rc = proc.wait()
            log_fh.close()
            browser.close()
            if rc != 0:
                tail = ffmpeg_log.read_text(encoding="utf-8", errors="ignore")[-1200:]
                print(tail)
                raise RuntimeError(f"ffmpeg failed with exit code {rc}")

            size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
            print(f"[video] DONE! {OUT_MP4} ({size_mb:.2f} MB)")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()

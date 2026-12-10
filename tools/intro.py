"""Build a "city powers on" intro for a wallpaper: the still with its lights
off, the lights coming on in a wave with a slow pull-back, ending exactly on
the still. Usage: intro.py still.jpg out.mp4 [seed] [--preview]"""
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom

src, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 7
preview = "--preview" in sys.argv

OW, OH = (1280, 720) if preview else (2560, 1440)
FPS, SECONDS = 24, 6.0
ZOOM = 1.07                    # pull-back start; ends at 1.0
MOVE_END, ON_END = 5.0, 4.6    # camera settles, last light is on
WW, WH = int(OW * ZOOM / 2) * 2, int(OH * ZOOM / 2) * 2   # working canvas

rng = np.random.default_rng(seed)
still = np.asarray(Image.open(src).convert("RGB").resize((WW, WH), Image.LANCZOS), np.float32) / 255
lum = still @ np.array([0.2126, 0.7152, 0.0722], np.float32)

# The scene with its lights off: highlights squashed to a dim, cool ambient.
cap = 0.085
ambient = cap * np.tanh(still * 0.55 / cap)
grey = ambient.mean(axis=2, keepdims=True)
ambient = (grey + (ambient - grey) * 0.45) * np.array([0.82, 0.9, 1.18], np.float32)
ambient = np.minimum(ambient, still)
light = still - ambient

k = WW / 2560  # scale pixel distances with the canvas


def noise(cell, blur=0.0):
    """Random field in -1..1, one value per `cell` pixels, optionally smoothed."""
    h, w = int(np.ceil(WH / cell)) + 1, int(np.ceil(WW / cell)) + 1
    field = rng.uniform(-1, 1, (h, w)).astype(np.float32)
    field = zoom(field, cell, order=0 if blur == 0 else 1)[:WH, :WW]
    if blur:
        field = gaussian_filter(field, blur)
        field /= np.abs(field).max() + 1e-6
    return field


# Fine detail (windows, signs) twinkles on pixel-cluster by cluster; smooth
# areas (sky glow, moon, reflections) come up as one soft wash.
detail = gaussian_filter(np.abs(lum - gaussian_filter(lum, 3 * k)), 6 * k)
detail = np.clip(detail / (np.percentile(detail, 97) + 1e-6), 0, 1)

# The wave starts at the brightest part of the skyline and spreads outward.
glow = gaussian_filter(lum, 70 * k)
cy, cx = np.unravel_index(np.argmax(glow), glow.shape)
yy, xx = np.mgrid[0:WH, 0:WW].astype(np.float32)
dist = np.hypot((xx - cx) / WW, (yy - cy) / WH * 0.6)
dist /= dist.max()

# Neon tubes stutter once or twice as they catch.
sat = still.max(axis=2) - still.min(axis=2)
neon = np.clip((sat - 0.35) * 3, 0, 1) * np.clip((lum - 0.25) * 4, 0, 1)
neon = gaussian_filter(neon, 2 * k)
# Big bright bodies (the moon, its halo) rise first, slowly and smoothly.
body = np.clip((gaussian_filter(lum, 24 * k) - 0.42) * 4, 0, 1)
windows = detail * (1 - body) * (1 - np.clip(gaussian_filter(neon, 4 * k) * 2.5, 0, 1))

t_on = 0.35 + 3.3 * dist ** 0.8
t_on += 0.45 * noise(int(140 * k), 60 * k)            # districts
t_on += 0.55 * windows * noise(max(2, int(7 * k)))    # individual windows
fade = 1.15 - 0.85 * windows                          # seconds to full
t_on = t_on * (1 - body) + 0.15 * body
fade = fade * (1 - body) + 1.7 * body
t_on = np.clip(t_on, 0.15, ON_END - fade)
flick_phase = noise(int(90 * k)) * 0.08

enc = subprocess.Popen([
    "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
    "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
    "-c:v", "libx264", "-preset", "veryfast" if preview else "slow", "-crf", "23" if preview else "17",
    "-x264-params", "aq-mode=3:deblock=-1,-1", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-color_range", "tv", "-movflags", "+faststart", "-an", out], stdin=subprocess.PIPE)

frames = int(FPS * SECONDS)
final = None
for n in range(frames):
    t = n / FPS
    m = np.clip((t - t_on) / fade, 0, 1)
    m = m * m * (3 - 2 * m)
    since = t - t_on - flick_phase
    dip = ((since > 0.16) & (since < 0.23)) | ((since > 0.34) & (since < 0.38))
    m = m * (1 - 0.7 * neon * dip)
    frame = ambient + light * m[..., None]
    if t >= ON_END:
        frame = still
    # Slow pull-back that eases to a stop on the full frame.
    p = min(t / MOVE_END, 1.0)
    z = 1 + (ZOOM - 1) * (1 - p) ** 3
    cw, ch = WW / z, WH / z
    x0, y0 = (WW - cw) / 2, (WH - ch) / 2
    img = Image.fromarray((np.clip(frame, 0, 1) * 255 + 0.5).astype(np.uint8))
    img = img.resize((OW, OH), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))
    enc.stdin.write(img.tobytes())
enc.stdin.close()
sys.exit(enc.wait())

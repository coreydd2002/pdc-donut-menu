"""Draws the donut illustrations used by the site (original artwork, no external images).

Run:  python tools/make_images.py   ->  writes frontend/images/*.png
"""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 1400          # working size (supersampled)
OUT = 520         # final size
C = S / 2
OUT_DIR = Path(__file__).resolve().parent.parent / "frontend" / "images"

yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
dx, dy = xx - C, yy - C
D = np.hypot(dx, dy)
TH = np.arctan2(dy, dx)


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def wave(th, base, amp, k, phase):
    return base + amp * np.sin(k * th + phase) + amp * 0.45 * np.sin((k * 2 + 1) * th + phase * 1.7)


def shade(color, mask_dist, light=0.22):
    """Light from the top-left: brighten pixels toward that side."""
    lx, ly = -0.55, -0.65
    t = (dx * lx + dy * ly) / (C * 0.9)
    f = 1 + light * np.clip(t, -1, 1)
    return np.clip(color[None, None, :] * f[..., None], 0, 255)


def rounded_rect_sdf(hw, hh, rad):
    qx = np.abs(dx) - (hw - rad)
    qy = np.abs(dy) - (hh - rad)
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
    inside = np.minimum(np.maximum(qx, qy), 0)
    return outside + inside - rad


def body_masks(style, rng):
    R = S * 0.40
    if style == "bar":
        sdf = rounded_rect_sdf(S * 0.42, S * 0.19, S * 0.17)
        dough = sdf < 0
        icing = sdf < -S * 0.035 + S * 0.008 * np.sin(TH * 9 + rng.uniform(0, 6))
        hole = np.zeros_like(dough)
        return dough, icing, hole, sdf
    if style == "filled":
        dough = D < R
        icing = D < wave(TH, R * 0.86, R * 0.025, 7, rng.uniform(0, 6))
        hole = np.zeros_like(dough)
        return dough, icing, hole, D - R
    r = R * 0.30
    if style == "oldfashioned":
        outer = R * (0.95 + 0.05 * np.abs(np.sin(TH * 7 + 0.4)))
        dough = (D < outer) & (D > r)
    else:
        dough = (D < R) & (D > r)
    icing = (D < wave(TH, R * 0.87, R * 0.028, 6, rng.uniform(0, 6))) & \
            (D > wave(TH, r * 1.18, r * 0.05, 5, rng.uniform(0, 6)))
    hole = D <= r
    return dough, icing, hole, D - R


def draw(spec, seed):
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    dough, icing, hole, _ = body_masks(spec["style"], rng)

    img = np.zeros((S, S, 4), dtype=np.float32)

    # dough with a toasted edge and a paler ring where it meets the icing
    dcol = shade(rgb(spec.get("dough", "#d9984f")), D)
    edge = np.clip((D / (S * 0.40)) ** 3, 0, 1)
    dcol = dcol * (1 - 0.18 * edge[..., None])
    if spec["style"] == "oldfashioned":
        crack = (np.sin(TH * 14) * np.sin(D / 9.0)) > 0.55
        dcol[crack] *= 0.82
    img[dough, :3] = dcol[dough]
    img[dough, 3] = 255

    icol = spec.get("icing")
    if icol:
        col = shade(rgb(icol), D, light=0.28)
        alpha = spec.get("icing_alpha", 1.0)
        m = icing & dough
        img[m, :3] = img[m, :3] * (1 - alpha) + col[m] * alpha
        # soft glossy highlight toward the light
        ang = np.clip((np.cos(TH + 2.3) - 0.55) / 0.45, 0, 1)
        if spec["style"] in ("ring", "oldfashioned"):
            mid, width = S * 0.40 * 0.64, S * 0.40 * 0.09
        elif spec["style"] == "bar":
            mid, width = S * 0.20, S * 0.07
        else:
            mid, width = S * 0.22, S * 0.08
        rad = np.exp(-((D - mid) / width) ** 2)
        w = (ang * rad * 0.42)[..., None] * m[..., None]
        img[..., :3] = img[..., :3] * (1 - w) + 255 * w

    layer = Image.fromarray(img.astype(np.uint8), "RGBA")
    over = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    imask = icing & dough if icol else dough

    def inside(x, y):
        xi, yi = int(x), int(y)
        return 0 <= xi < S and 0 <= yi < S and imask[yi, xi]

    def rand_point():
        while True:
            x, y = rng.uniform(0, S), rng.uniform(0, S)
            if inside(x, y):
                return x, y

    # drizzle lines
    if spec.get("drizzle"):
        dc = spec["drizzle"]
        for i in range(7):
            y0 = S * (0.22 + i * 0.09) + rng.uniform(-15, 15)
            pts = []
            for k in range(0, 101):
                x = S * 0.08 + k * S * 0.0084
                y = y0 + 38 * math.sin(k * 0.33 + i) + (x - C) * 0.25
                pts.append((x, y))
            seg = []
            for p in pts:
                if inside(*p):
                    seg.append(p)
                elif len(seg) > 1:
                    d.line(seg, fill=dc, width=16, joint="curve")
                    seg = []
                else:
                    seg = []
            if len(seg) > 1:
                d.line(seg, fill=dc, width=16, joint="curve")

    # sprinkles
    if spec.get("sprinkles"):
        for _ in range(spec.get("sprinkle_count", 130)):
            x, y = rand_point()
            a = rng.uniform(0, math.pi)
            L = rng.uniform(22, 34)
            d.line([(x - L * math.cos(a), y - L * math.sin(a)), (x + L * math.cos(a), y + L * math.sin(a))],
                   fill=rng.choice(spec["sprinkles"]), width=13)
    if spec.get("seeds"):
        for _ in range(170):
            x, y = rand_point()
            a = rng.uniform(0, 180)
            e = Image.new("RGBA", (40, 22), (0, 0, 0, 0))
            ImageDraw.Draw(e).ellipse((2, 2, 38, 20), fill=spec["seeds"])
            e = e.rotate(a, expand=True)
            over.alpha_composite(e, (int(x) - e.width // 2, int(y) - e.height // 2))
    if spec.get("zest"):
        for _ in range(260):
            x, y = rand_point()
            r = rng.uniform(4, 9)
            d.ellipse((x - r, y - r, x + r, y + r), fill=rng.choice(spec["zest"]))
    if spec.get("petals"):
        for _ in range(11):
            x, y = rand_point()
            rot = rng.uniform(0, math.tau)
            for p in range(5):
                a = rot + p * math.tau / 5
                px, py = x + 26 * math.cos(a), y + 26 * math.sin(a)
                d.ellipse((px - 20, py - 20, px + 20, py + 20), fill=spec["petals"][0])
            d.ellipse((x - 10, y - 10, x + 10, y + 10), fill=spec["petals"][1])
    if spec.get("cream_dot"):
        d.ellipse((C - 70, C - 50, C + 70, C + 50), fill=spec["cream_dot"])

    layer.alpha_composite(over)
    # clip decorations to the dough outline
    a = np.array(layer)
    a[~dough] = 0
    layer = Image.fromarray(a, "RGBA")

    # soft drop shadow
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sa = np.zeros((S, S, 4), dtype=np.uint8)
    sh = np.roll(np.roll(dough, 34, axis=0), 18, axis=1)
    sa[sh] = (60, 30, 10, 70)
    shadow = Image.fromarray(sa, "RGBA").filter(ImageFilter.GaussianBlur(30))
    shadow.alpha_composite(layer)
    return shadow.resize((OUT, OUT), Image.LANCZOS)


RAINBOW = ["#ff4d6d", "#ffd23f", "#3bceac", "#4361ee", "#ffffff", "#f77f00"]
DONUTS = {
    "glazed":             {"style": "ring", "icing": "#f6e3c4", "icing_alpha": 0.55},
    "maple-bar":          {"style": "bar", "icing": "#b06a2c"},
    "boston-cream":       {"style": "filled", "icing": "#4a2614"},
    "chocolate-sprinkle": {"style": "ring", "icing": "#5a2e17", "sprinkles": RAINBOW},
    "strawberry-frosted": {"style": "ring", "icing": "#f48fb1", "sprinkles": ["#ffffff", "#ffd6e7", "#ff4d6d"], "sprinkle_count": 90},
    "old-fashioned":      {"style": "oldfashioned", "dough": "#d18a3f", "icing": "#f4dfb8", "icing_alpha": 0.4},
    "matcha":             {"style": "ring", "icing": "#7fa650", "drizzle": "#f8f4e8"},
    "black-sesame":       {"style": "ring", "icing": "#8e8c88", "seeds": "#1d1b19"},
    "hojicha":            {"style": "ring", "icing": "#9c6b45", "drizzle": "#f1e0c8"},
    "yuzu":               {"style": "ring", "icing": "#f7d046", "zest": ["#e9a400", "#f3b81f", "#c8d24a"]},
    "sakura":             {"style": "ring", "icing": "#f8c8d4", "petals": ["#ffffff", "#e75480"]},
    "ube":                {"style": "ring", "icing": "#8e6bbf", "sprinkles": ["#ffffff", "#f3e8ff"], "sprinkle_count": 70},
}

if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for i, (name, spec) in enumerate(DONUTS.items()):
        img = draw(spec, seed=100 + i)
        img.save(OUT_DIR / f"{name}.png", optimize=True)
        print("wrote", name)

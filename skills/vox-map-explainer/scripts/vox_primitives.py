#!/usr/bin/env python3
"""Reusable rendering, map-engraving, ink, typography, timing & SFX primitives
for the vox-map-explainer skill.

Palette (strict):
  BOARD  = #EFEBE3 (239, 235, 227)
  INK    = #1D1C20 (29, 28, 32)
  YELLOW = #EDBD2E (237, 189, 46)
  BEIGE  = #F1EDE4 (241, 237, 228)
"""

from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path
from typing import Iterable, Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from scipy.io import wavfile

SKILL_ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = SKILL_ROOT / "resources" / "fonts"

# Strict 4-colour RGB palette
BOARD_RGB = (239, 235, 227)    # #EFEBE3
INK_RGB = (29, 28, 32)         # #1D1C20
YELLOW_RGB = (237, 189, 46)    # #EDBD2E
BEIGE_RGB = (241, 237, 228)    # #F1EDE4

FONTS = {
    "caslon": FONT_DIR / "LibreCaslonText-Var.ttf",
    "caslon_bold": FONT_DIR / "LibreCaslonText-Var.ttf",
    "caslon_italic": FONT_DIR / "LibreCaslonText-Italic-Var.ttf",
    "marker": FONT_DIR / "PermanentMarker-Regular.ttf",
    "elite": FONT_DIR / "SpecialElite-Regular.ttf",
    "anton": FONT_DIR / "Anton-Regular.ttf",
}
_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(key: str, size: int) -> ImageFont.FreeTypeFont:
    k = (key, int(size))
    if k not in _FONT_CACHE:
        p = FONTS[key]
        if not p.exists():
            raise FileNotFoundError(f"Missing bundled font {p}; run scripts/fetch_fonts.sh")
        f = ImageFont.truetype(str(p), int(size))
        if key == "caslon_bold":
            try:
                f.set_variation_by_axes([700])
            except Exception:
                pass
        elif key in ("caslon", "caslon_italic"):
            try:
                f.set_variation_by_axes([400])
            except Exception:
                pass
        _FONT_CACHE[k] = f
    return _FONT_CACHE[k]


def smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, float(x)))
    return x * x * (3.0 - 2.0 * x)


def on_twos(frame: int) -> int:
    return (frame // 2) * 2


def slap_scale(frame: int, t0: int) -> float:
    """Slap-in arrival scale (1.1 -> 0.98 -> 1.0, on twos); never a fade."""
    df = on_twos(frame) - on_twos(t0)
    if df < 0:
        return 0.0
    if df < 2:
        return 1.10
    if df < 4:
        return 0.98
    return 1.00


def paper_boil(frame: int, seed: int = 0) -> tuple[float, float, float]:
    """Return (dx_px, dy_px, drot_deg) boiling +/-1.5 px and +/-0.4 deg every 8 frames."""
    step = frame // 8
    r = np.random.default_rng((step * 7919 + seed * 104729) & 0xFFFFFFFF)
    dx = float(r.uniform(-1.5, 1.5))
    dy = float(r.uniform(-1.5, 1.5))
    drot = float(r.uniform(-0.4, 0.4))
    return dx, dy, drot


# =====================================================================
# 1. PROJECTION, CHAIKIN SMOOTHING & 4-MIP ENGRAVED MAP
# =====================================================================
def chaikin_smooth(pts: Sequence[tuple[float, float]], passes: int = 3, closed: bool = True) -> np.ndarray:
    """Apply Chaikin corner-cutting passes. Push map-edge closing corners off-canvas first!"""
    arr = np.asarray(pts, dtype=np.float64)
    for _ in range(passes):
        if closed:
            p0 = arr
            p1 = np.roll(arr, -1, axis=0)
            q = 0.75 * p0 + 0.25 * p1
            r = 0.25 * p0 + 0.75 * p1
            out = np.empty((len(arr) * 2, 2), dtype=np.float64)
            out[0::2] = q
            out[1::2] = r
            arr = out
        else:
            p0, p1 = arr[:-1], arr[1:]
            q = 0.75 * p0 + 0.25 * p1
            r = 0.25 * p0 + 0.75 * p1
            out = np.empty((len(p0) * 2 + 2, 2), dtype=np.float64)
            out[0] = arr[0]
            out[1:-1:2] = q
            out[2:-1:2] = r
            out[-1] = arr[-1]
            arr = out
    return arr


class MapProjection:
    """Equirectangular projection with longitude scaled by cos(mid_lat), default 7200 px wide."""

    def __init__(self, lon_min: float, lon_max: float, lat_min: float, lat_max: float, width: int = 7200):
        self.lon_min, self.lon_max = lon_min, lon_max
        self.lat_min, self.lat_max = lat_min, lat_max
        self.mid_lat = 0.5 * (lat_min + lat_max)
        self.cos_mid = math.cos(math.radians(self.mid_lat))
        self.width = int(width)
        lon_span_scaled = (lon_max - lon_min) * self.cos_mid
        lat_span = lat_max - lat_min
        self.px_per_deg_lat = self.width / lon_span_scaled
        self.height = int(round(lat_span * self.px_per_deg_lat))

    def to_px(self, lon: float, lat: float) -> tuple[float, float]:
        x = (lon - self.lon_min) * self.cos_mid * self.px_per_deg_lat
        y = (self.lat_max - lat) * self.px_per_deg_lat
        return x, y

    def poly_to_px(self, lonlat_pts: Sequence[tuple[float, float]]) -> np.ndarray:
        return np.array([self.to_px(lo, la) for lo, la in lonlat_pts], dtype=np.float64)


def build_mip_pyramid(img_rgb: np.ndarray, levels: int = 4) -> list[np.ndarray]:
    """Build 4 INTER_AREA mip levels so hatching never shimmers at wide zoom."""
    mips = [img_rgb]
    cur = img_rgb
    for _ in range(1, levels):
        cur = cv2.resize(cur, (cur.shape[1] // 2, cur.shape[0] // 2), interpolation=cv2.INTER_AREA)
        mips.append(cur)
    return mips


def pick_mip_level(zoom: float, num_levels: int = 4) -> int:
    lvl = int(math.floor(math.log2(max(1e-6, 1.0 / zoom)) + 0.15))
    return max(0, min(num_levels - 1, lvl))


def build_engraved_map(
    proj: MapProjection,
    land_polys_lonlat: Sequence[Sequence[tuple[float, float]]],
    featured_polys_lonlat: Sequence[Sequence[tuple[float, float]]] = (),
    border_lines_lonlat: Sequence[Sequence[tuple[float, float]]] = (),
    labels: Sequence[tuple[str, float, float, int, bool]] = (),
    compass_lonlat: tuple[float, float] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Render the 7200px engraved paper map and a separate featured-region mask (uint8 0/255).

    labels: list of (text, lon, lat, font_size, is_ocean_italic)
    """
    W, H = proj.width, proj.height
    canvas = np.full((H, W, 3), BOARD_RGB, dtype=np.uint8)
    land_mask = np.zeros((H, W), dtype=np.uint8)
    feat_mask = np.zeros((H, W), dtype=np.uint8)

    smoothed_land = []
    for poly in land_polys_lonlat:
        pts = chaikin_smooth(proj.poly_to_px(poly), passes=3, closed=True).astype(np.int32)
        smoothed_land.append(pts)
        cv2.fillPoly(land_mask, [pts], 255)

    for poly in featured_polys_lonlat:
        pts = chaikin_smooth(proj.poly_to_px(poly), passes=3, closed=True).astype(np.int32)
        cv2.fillPoly(feat_mask, [pts], 255)
    feat_mask = cv2.bitwise_and(feat_mask, land_mask)

    ink_mask = np.zeros((H, W), dtype=np.uint8)

    # 1. Sea: 4 coast-parallel lines at 8/19/32/48 px from shore
    sea = (land_mask == 0).astype(np.uint8)
    dist = cv2.distanceTransform(sea, cv2.DIST_L2, 5)
    for d_px, alpha in [(8, 200), (19, 165), (32, 130), (48, 95)]:
        ring = ((dist >= d_px - 1.1) & (dist <= d_px + 1.1) & (sea > 0))
        ink_mask[ring] = np.maximum(ink_mask[ring], alpha)

    # Wavy horizontal sea lines every 22 px outside the 48 px coastal band
    xx = np.arange(W, dtype=np.float32)
    wave = (2.8 * np.sin(xx * (2 * math.pi / 95.0))).astype(np.int32)
    for y0 in range(11, H, 22):
        ys = np.clip(y0 + wave, 0, H - 1)
        valid = (sea[ys, np.arange(W)] > 0) & (dist[ys, np.arange(W)] > 52)
        xs = np.where(valid)[0]
        ink_mask[ys[xs], xs] = np.maximum(ink_mask[ys[xs], xs], 72)

    # 2. Land: diagonal hatch every 22 px; featured region cross-hatch every 13 px
    yy_idx, xx_idx = np.ogrid[:H, :W]
    diag1 = ((xx_idx + yy_idx) % 22) < 2
    ink_mask[diag1 & (land_mask > 0)] = np.maximum(ink_mask[diag1 & (land_mask > 0)], 78)

    diag_f1 = ((xx_idx + yy_idx) % 13) < 2
    diag_f2 = ((xx_idx - yy_idx) % 13) < 2
    feat_bool = feat_mask > 0
    ink_mask[(diag_f1 | diag_f2) & feat_bool] = np.maximum(ink_mask[(diag_f1 | diag_f2) & feat_bool], 112)

    # 3. Dotted graticule every 10 degrees
    for lon in range(int(math.ceil(proj.lon_min / 10.0) * 10), int(proj.lon_max) + 1, 10):
        x = int(round(proj.to_px(lon, proj.mid_lat)[0]))
        if 0 <= x < W:
            for y in range(0, H, 18):
                cv2.circle(ink_mask, (x, y), 1, 80, -1)
    for lat in range(int(math.ceil(proj.lat_min / 10.0) * 10), int(proj.lat_max) + 1, 10):
        y = int(round(proj.to_px(proj.lon_min, lat)[1]))
        if 0 <= y < H:
            for x in range(0, W, 18):
                cv2.circle(ink_mask, (x, y), 1, 80, -1)

    # 4. Borders: 4 px dashed (22 on, 18 off)
    for line in border_lines_lonlat:
        pts = proj.poly_to_px(line)
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            L = float(np.linalg.norm(p1 - p0))
            if L < 1.0:
                continue
            dvec = (p1 - p0) / L
            s = 0.0
            while s < L:
                e = min(L, s + 22.0)
                a = tuple(np.round(p0 + dvec * s).astype(int))
                b = tuple(np.round(p0 + dvec * e).astype(int))
                cv2.line(ink_mask, a, b, 215, 4, cv2.LINE_AA)
                s += 40.0

    # 5. Coastlines: 6 px solid
    for pts in smoothed_land:
        cv2.polylines(ink_mask, [pts], isClosed=True, color=245, thickness=6, lineType=cv2.LINE_AA)

    # Composite ink onto board
    a_f = (ink_mask.astype(np.float32) / 255.0)[..., None]
    out = canvas.astype(np.float32) * (1.0 - a_f) + np.array(INK_RGB, np.float32) * a_f
    pil = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(pil)

    # 6. Open-sea compass rose
    if compass_lonlat is not None:
        cx, cy = proj.to_px(*compass_lonlat)
        r = 120
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=INK_RGB, width=4)
        draw.ellipse([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], outline=INK_RGB, width=2)
        for ang, rl, w in [(0, r + 35, 5), (90, r + 28, 4), (180, r + 28, 4), (270, r + 28, 4),
                           (45, r * 0.72, 2), (135, r * 0.72, 2), (225, r * 0.72, 2), (315, r * 0.72, 2)]:
            rad = math.radians(ang - 90)
            draw.line([(cx, cy), (cx + rl * math.cos(rad), cy + rl * math.sin(rad))], fill=INK_RGB, width=w)
        fn = get_font("caslon_bold", 42)
        draw.text((cx - 14, cy - r - 76), "N", font=fn, fill=INK_RGB)

    # 7. Engraved letter-spaced Libre Caslon labels (italic for oceans)
    for text, lon, lat, fsize, is_ocean in labels:
        x, y = proj.to_px(lon, lat)
        fnt = get_font("caslon_italic" if is_ocean else "caslon", fsize)
        spaced = " ".join(list(text))
        bb = fnt.getbbox(spaced)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text((x - tw / 2, y - th / 2), spaced, font=fnt, fill=INK_RGB)

    return np.array(pil, dtype=np.uint8), feat_mask


def apply_yellow_sweep(frame_rgb: np.ndarray, feat_mask_screen: np.ndarray, progress: float) -> np.ndarray:
    """Multiply featured region with #EDBD2E at 90% strength, revealed south->north over 16 frames."""
    if progress <= 0.0:
        return frame_rgb
    H, W = feat_mask_screen.shape[:2]
    ys = np.where(feat_mask_screen.any(axis=1))[0]
    if len(ys) == 0:
        return frame_rgb
    y_min, y_max = int(ys[0]), int(ys[-1])
    cut_y = y_max - (y_max - y_min + 20) * smoothstep(progress)
    yy = np.arange(H, dtype=np.float32)[:, None]
    sweep = np.clip((yy - cut_y) / 18.0, 0.0, 1.0)
    mask = (feat_mask_screen.astype(np.float32) / 255.0) * sweep * 0.90
    y_norm = np.array(YELLOW_RGB, dtype=np.float32) / 255.0
    f = frame_rgb.astype(np.float32)
    mult = f * y_norm[None, None, :]
    out = f * (1.0 - mask[..., None]) + mult * mask[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


# =====================================================================
# 2. HALFTONE CUT-OUTS, SCISSOR EDGE & DROP SHADOW
# =====================================================================
def apply_halftone(gray_img: Image.Image, dot_px: float = 5.0, mix: float = 0.34, contrast: float = 1.25, seed: int = 1) -> Image.Image:
    """Apply 5 px dot screen at 45 deg, mixed at 34%, contrast 1.25, plus subtle grain."""
    rng = np.random.default_rng(seed)
    g = ImageEnhance.Contrast(gray_img.convert("L")).enhance(contrast)
    arr = np.array(g, dtype=np.float32) / 255.0
    h, w = arr.shape
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    c45 = math.sqrt(0.5)
    u = (xx * c45 + yy * c45) * (2.0 * math.pi / dot_px)
    v = (-xx * c45 + yy * c45) * (2.0 * math.pi / dot_px)
    screen = 0.5 + 0.25 * (np.cos(u) + np.cos(v))
    dots = (arr > screen).astype(np.float32)
    blended = arr * (1.0 - mix) + dots * mix
    blended = np.clip(blended + rng.normal(0, 0.025, (h, w)), 0.0, 1.0)
    # Map grayscale strictly between INK_RGB and BEIGE_RGB (never outside palette!)
    rgb = np.array(INK_RGB, np.float32) + (np.array(BEIGE_RGB, np.float32) - np.array(INK_RGB, np.float32)) * blended[..., None]
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def make_scissor_cutout(
    content_rgba: Image.Image,
    halftone: bool = True,
    edge_px: int = 7,
    shadow_offset: tuple[int, int] = (5, 7),
    shadow_blur: int = 6,
    shadow_alpha: float = 0.32,
    seed: int = 7,
) -> Image.Image:
    """Wrap a drawn RGBA silhouette in a 7 px noisy-wobble scissor edge + 32% drop shadow."""
    rng = np.random.default_rng(seed)
    src = content_rgba.convert("RGBA")
    if halftone:
        ht_rgb = apply_halftone(src.convert("L"), seed=seed)
        src = Image.merge("RGBA", (*ht_rgb.split(), src.split()[3]))

    pad = edge_px + shadow_blur * 2 + max(abs(shadow_offset[0]), abs(shadow_offset[1])) + 8
    W, H = src.width + 2 * pad, src.height + 2 * pad
    alpha = np.zeros((H, W), dtype=np.uint8)
    alpha[pad:pad + src.height, pad:pad + src.width] = np.array(src.split()[3])

    # Dilate alpha by edge_px + subtle scissor hand wobble
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (edge_px * 2 + 1, edge_px * 2 + 1))
    dil = cv2.dilate(alpha, k)
    noise = cv2.GaussianBlur(rng.normal(0, 1.0, (H, W)).astype(np.float32), (9, 9), 2.5)
    edge_mask = ((dil.astype(np.float32) + noise * 35.0) > 120).astype(np.uint8) * 255

    # Drop shadow offset (5, 7) px, blurred 6 px, at 32%
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.fromarray(edge_mask, "L").filter(ImageFilter.GaussianBlur(shadow_blur))
    sh_arr = (np.array(sh, dtype=np.float32) * shadow_alpha).astype(np.uint8)
    sh_img = Image.new("RGBA", (W, H), INK_RGB + (0,))
    sh_img.putalpha(Image.fromarray(sh_arr, "L"))
    out.alpha_composite(sh_img, shadow_offset)

    # White/beige scissor border
    border = Image.new("RGBA", (W, H), BEIGE_RGB + (0,))
    border.putalpha(Image.fromarray(edge_mask, "L"))
    out.alpha_composite(border)
    out.alpha_composite(src, (pad, pad))
    return out


# =====================================================================
# 3. PAPER TEXT: TITLE CARD, TAGS, MARKER NOTES & RANSOM LETTERS
# =====================================================================
def make_title_card(lines: Sequence[str], fig_tag: str, chars_shown: int) -> Image.Image:
    """560 px wide beige title card, height sized from line count, rotated -1.2 deg, yellow FIG. tag."""
    w = 560
    f_serif = get_font("caslon", 68)
    line_h = 78
    pad_top, pad_bot = 62, 34
    h = pad_top + len(lines) * line_h + pad_bot
    card = Image.new("RGBA", (w + 40, h + 50), (0, 0, 0, 0))

    # Shadow
    sh = Image.new("L", card.size, 0)
    ImageDraw.Draw(sh).rectangle([25, 35, 25 + w, 35 + h], fill=82)
    card.paste(INK_RGB + (255,), (0, 0), sh.filter(ImageFilter.GaussianBlur(6)))

    sheet = Image.new("RGBA", (w, h), BEIGE_RGB + (255,))
    sd = ImageDraw.Draw(sheet)
    sd.rectangle([0, 0, w - 1, h - 1], outline=INK_RGB + (220,), width=3)

    rem = max(0, int(chars_shown))
    for i, line in enumerate(lines):
        sub = line[:rem]
        rem = max(0, rem - len(line))
        if sub:
            sd.text((28, pad_top + i * line_h), sub, font=f_serif, fill=INK_RGB + (255,))

    card.alpha_composite(sheet, (20, 28))

    # Small yellow FIG. 0N tag top-left
    tag = make_yellow_tag(fig_tag, font_size=22)
    card.alpha_composite(tag, (36, 6))
    return card.rotate(-1.2, resample=Image.BICUBIC, expand=True)


def make_yellow_tag(text: str, font_size: int = 24) -> Image.Image:
    f = get_font("elite", font_size)
    spaced = " ".join(list(text))
    bb = f.getbbox(spaced)
    tw, th = (bb[2] - bb[0]) + 28, (bb[3] - bb[1]) + 18
    im = Image.new("RGBA", (int(tw) + 16, int(th) + 16), (0, 0, 0, 0))
    sh = Image.new("L", im.size, 0)
    ImageDraw.Draw(sh).rectangle([9, 11, 9 + tw, 11 + th], fill=78)
    im.paste(INK_RGB + (255,), (0, 0), sh.filter(ImageFilter.GaussianBlur(4)))
    strip = Image.new("RGBA", (int(tw), int(th)), YELLOW_RGB + (255,))
    d = ImageDraw.Draw(strip)
    d.rectangle([0, 0, tw - 1, th - 1], outline=INK_RGB + (200,), width=2)
    d.text((14 - bb[0], 9 - bb[1]), spaced, font=f, fill=INK_RGB + (255,))
    im.alpha_composite(strip, (4, 4))
    return im


def make_marker_note(text: str, chars_shown: int, font_size: int = 68) -> Image.Image:
    f = get_font("marker", font_size)
    txt = text.lower()[:max(0, int(chars_shown))]
    if not txt:
        return Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    bb = f.getbbox(text.lower())
    w, h = (bb[2] - bb[0]) + 24, (bb[3] - bb[1]) + 24
    im = Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((12 - bb[0], 12 - bb[1]), txt, font=f, fill=INK_RGB + (255,))
    return im


def draw_ransom_word(
    canvas: Image.Image,
    word: str,
    center: tuple[float, float],
    frame: int,
    t0: int,
    step_frames: int = 3,
    font_size: int = 74,
    seed: int = 11,
):
    """Slap down one cut-paper ransom letter every 3-4 frames, cycling fonts & palette squares."""
    font_cycle = ["caslon_bold", "anton", "elite"]
    style_cycle = [
        (INK_RGB, BEIGE_RGB),
        (BEIGE_RGB, INK_RGB),
        (YELLOW_RGB, INK_RGB),
    ]
    tiles = []
    total_w = 0
    for i, ch in enumerate(word):
        if ch == " ":
            tiles.append(None)
            total_w += int(font_size * 0.45)
            continue
        fk = font_cycle[i % 3]
        bg, fg = style_cycle[i % 3]
        f = get_font(fk, font_size)
        bb = f.getbbox(ch)
        tw, th = (bb[2] - bb[0]) + 26, (bb[3] - bb[1]) + 24
        sq = Image.new("RGBA", (int(tw) + 16, int(th) + 16), (0, 0, 0, 0))
        d = ImageDraw.Draw(sq)
        d.rectangle([8, 10, 8 + tw, 10 + th], fill=INK_RGB + (85,))
        d.rectangle([4, 4, 4 + tw, 4 + th], fill=bg + (255,), outline=INK_RGB + (220,), width=2)
        d.text((17 - bb[0], 15 - bb[1]), ch, font=f, fill=fg + (255,))
        ang = ((i * 37 + seed * 13) % 13) - 6
        sq = sq.rotate(ang, resample=Image.BICUBIC, expand=True)
        tiles.append(sq)
        total_w += sq.width - 6

    cur_x = center[0] - total_w / 2.0
    for i, tile in enumerate(tiles):
        if tile is None:
            cur_x += int(font_size * 0.45)
            continue
        lt0 = t0 + i * step_frames
        sc = slap_scale(frame, lt0)
        if sc > 0.0:
            dx, dy, drot = paper_boil(frame, seed=seed + i * 19)
            t_rot = tile.rotate(drot, resample=Image.BILINEAR, expand=True)
            if abs(sc - 1.0) > 0.005:
                t_rot = t_rot.resize((max(2, int(t_rot.width * sc)), max(2, int(t_rot.height * sc))), Image.BILINEAR)
            cx = cur_x + tile.width / 2.0 + dx
            cy = center[1] + dy
            canvas.alpha_composite(t_rot, (int(cx - t_rot.width / 2), int(cy - t_rot.height / 2)))
        cur_x += tile.width - 6


# =====================================================================
# 4. FELT MARKER + DRY CRAYON INK (SCREEN SPACE, max() MERGE)
# =====================================================================
def draw_felt_stroke(
    ink_mask: np.ndarray,
    pts_screen: Sequence[tuple[float, float]],
    reveal: float = 1.0,
    width: float = 5.5,
    frame: int = 0,
    seed: int = 1,
    dashed: bool = False,
):
    """Felt marker (1.6 px stamps, +/-15% wobble, tapered ends) merged via np.maximum()
    with a dry crayon pass (0.32 width, 35% dropouts). Cycles 3 boil seeds every 8 frames."""
    if reveal <= 0.0 or len(pts_screen) < 2:
        return
    pts = np.asarray(pts_screen, dtype=np.float32)
    segs = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(segs)])
    total_len = float(cum[-1])
    if total_len < 1.0:
        return
    max_s = total_len * max(0.0, min(1.0, reveal))
    boil_seed = ((frame // 8) % 3) * 1009 + seed * 37
    rng = np.random.default_rng(boil_seed)

    H, W = ink_mask.shape[:2]
    marker_layer = np.zeros((H, W), dtype=np.uint8)
    crayon_layer = np.zeros((H, W), dtype=np.uint8)

    s = 0.0
    step = 1.6
    while s <= max_s:
        if dashed and ((s % 46.0) > 27.0):  # 27 on, 19 off
            s += step
            continue
        idx = int(np.searchsorted(cum, s, side="right") - 1)
        idx = max(0, min(len(pts) - 2, idx))
        seg_l = max(1e-5, cum[idx + 1] - cum[idx])
        u = (s - cum[idx]) / seg_l
        x = float(pts[idx, 0] * (1.0 - u) + pts[idx + 1, 0] * u)
        y = float(pts[idx, 1] * (1.0 - u) + pts[idx + 1, 1] * u)

        # Taper ends
        end_taper = min(1.0, s / 14.0, (max_s - s + 2.0) / 14.0)
        r_m = max(1, int(round(0.5 * width * (0.55 + 0.45 * end_taper) * rng.uniform(0.85, 1.15))))
        cv2.circle(marker_layer, (int(round(x)), int(round(y))), r_m, 240, -1, cv2.LINE_AA)

        # Dry crayon pass: 0.32 width, 35% dropouts
        if rng.random() > 0.35:
            r_c = max(1, int(round(0.5 * width * 0.32)))
            ox = int(round(x + rng.uniform(-1.5, 1.5)))
            oy = int(round(y + rng.uniform(-1.5, 1.5)))
            cv2.circle(crayon_layer, (ox, oy), r_c, 220, -1)
        s += step

    # CRITICAL GOTCHA: merge with max(), NEVER overwrite!
    combined = np.maximum(marker_layer, crayon_layer)
    ink_mask[:] = np.maximum(ink_mask, combined)


def draw_arrowhead(ink_mask: np.ndarray, tip: tuple[float, float], prev: tuple[float, float], frame: int = 0, seed: int = 99):
    ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
    for side in (-0.48, 0.48):
        px = tip[0] - 26.0 * math.cos(ang + side)
        py = tip[1] - 26.0 * math.sin(ang + side)
        draw_felt_stroke(ink_mask, [tip, (px, py)], reveal=1.0, width=5.5, frame=frame, seed=seed + int(side * 100))


def draw_ink_x(ink_mask: np.ndarray, center: tuple[float, float], frame: int, t0: int, size: float = 20.0, seed: int = 5):
    """Draw an ink X (two 20 px strokes over 6 frames)."""
    df = frame - t0
    if df < 0:
        return
    cx, cy = center
    r1 = min(1.0, df / 3.0)
    r2 = max(0.0, min(1.0, (df - 3.0) / 3.0))
    draw_felt_stroke(ink_mask, [(cx - size, cy - size), (cx + size, cy + size)], reveal=r1, width=5.5, frame=frame, seed=seed)
    if r2 > 0:
        draw_felt_stroke(ink_mask, [(cx + size, cy - size), (cx - size, cy + size)], reveal=r2, width=5.5, frame=frame, seed=seed + 7)


# =====================================================================
# 5. PAPER TEXTURE FINISH & DUST SPECKS
# =====================================================================
def build_paper_overlay(w: int = 1920, h: int = 1080, seed: int = 404) -> np.ndarray:
    """Multiplicative paper texture (cloud noise, fibres, creases, grain, soft vignette)."""
    rng = np.random.default_rng(seed)
    cloud = cv2.resize(rng.uniform(0.95, 1.03, (h // 32, w // 32)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    grain = rng.normal(1.0, 0.018, (h, w)).astype(np.float32)
    tex = cloud * grain
    # Subtle fold crease lines
    tex[h // 2 - 1:h // 2 + 2, :] *= 0.96
    tex[:, w // 3 - 1:w // 3 + 2] *= 0.97
    # Soft vignette
    yy, xx = np.ogrid[:h, :w]
    vig = 1.0 - 0.14 * np.clip(((xx - w / 2) / (w * 0.58)) ** 2 + ((yy - h / 2) / (h * 0.58)) ** 2, 0, 1)
    tex *= vig.astype(np.float32)
    return np.clip(tex, 0.80, 1.04)


def apply_paper_finish(frame_rgb: np.ndarray, paper_tex: np.ndarray, frame: int) -> np.ndarray:
    out = frame_rgb.astype(np.float32) * paper_tex[..., None]
    # Dust specks swapped every 8 frames
    rng = np.random.default_rng(9001 + (frame // 8) * 131)
    h, w = frame_rgb.shape[:2]
    for _ in range(18):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        r = int(rng.integers(1, 3))
        cv2.circle(out, (x, y), r, (35.0, 34.0, 38.0), -1)
    return np.clip(out, 0, 255).astype(np.uint8)


# =====================================================================
# 6. WORD TIMING ALIGNMENT (faster-whisper -> silencedetect fallback)
# =====================================================================
def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 1
    groups = re.findall(r"[aeiouy]+", w)
    cnt = max(1, len(groups) - (1 if w.endswith("e") and len(groups) > 1 else 0))
    return cnt


def align_words_silencedetect(audio_path: Path, script_text: str) -> list[dict]:
    """Fallback aligner: ffmpeg silencedetect (-35 dB, 0.15 s) + syllable distribution."""
    proc = subprocess.run(
        ["ffmpeg", "-i", str(audio_path), "-af", "silencedetect=noise=-35dB:d=0.15", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    dur_p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(audio_path)],
        capture_output=True, text=True, check=True,
    )
    total_dur = float(dur_p.stdout.strip())
    silences = []
    cur_start = None
    for line in proc.stderr.splitlines():
        m_s = re.search(r"silence_start:\s*([0-9.]+)", line)
        m_e = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m_s:
            cur_start = float(m_s.group(1))
        elif m_e and cur_start is not None:
            silences.append((cur_start, float(m_e.group(1))))
            cur_start = None
    if cur_start is not None:
        silences.append((cur_start, total_dur))

    spans = []
    t = 0.0
    for s0, s1 in silences:
        if s0 - t > 0.05:
            spans.append((t, s0))
        t = s1
    if total_dur - t > 0.05:
        spans.append((t, total_dur))
    if not spans:
        spans = [(0.0, total_dur)]

    words = script_text.split()
    syls = [_count_syllables(w) for w in words]
    tot_syl = sum(syls)
    tot_sp = sum(b - a for a, b in spans)

    out = []
    cum_syl = 0
    for w, sy in zip(words, syls):
        frac0 = cum_syl / tot_syl
        frac1 = (cum_syl + sy) / tot_syl
        cum_syl += sy
        # Map speech-time fraction onto actual spans
        def map_time(frac: float) -> float:
            target = frac * tot_sp
            acc = 0.0
            for a, b in spans:
                if acc + (b - a) >= target:
                    return a + (target - acc)
                acc += (b - a)
            return spans[-1][1]
        out.append({"word": w, "start": round(map_time(frac0), 3), "end": round(map_time(frac1), 3)})
    return out


# =====================================================================
# 7. SYNTHESIZED VOX SFX MIXER (0.32x voice peak, merge <=3f, -0.3 dB)
# =====================================================================
def build_vox_sfx(
    voice_wav: Path,
    events: Sequence[tuple[str, int]],
    out_wav: Path,
    fps: int = 30,
    tail_sec: float = 1.3,
    voice_start_frame: int = 4,
):
    """Synthesize paper slap, marker scratch, typewriter tick, yellow scribble, and soft whoosh.
    events: list of (kind, frame) where kind in {'slap', 'marker', 'type', 'scribble', 'whoosh'}.
    """
    SR = 48000
    tmp_v = out_wav.with_suffix(".v48.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(voice_wav), "-ar", str(SR), "-ac", "1", str(tmp_v)],
        check=True,
    )
    _, vd = wavfile.read(str(tmp_v))
    tmp_v.unlink(missing_ok=True)
    v = vd.astype(np.float32) / 32768.0
    v_peak = float(np.max(np.abs(v)) + 1e-6)

    offset = int(round((voice_start_frame / fps) * SR))
    N = offset + len(v) + int(round(tail_sec * SR))
    mix = np.zeros(N, dtype=np.float32)
    mix[offset:offset + len(v)] = v
    sfx = np.zeros(N, dtype=np.float32)

    # Merge same-type hits within 3 frames
    last_by_kind: dict[str, int] = {}
    filtered = []
    for kind, fr in sorted(events, key=lambda x: x[1]):
        if kind in last_by_kind and (fr - last_by_kind[kind]) <= 3:
            continue
        last_by_kind[kind] = fr
        filtered.append((kind, fr))

    rng = np.random.default_rng(123)
    target_amp = 0.32 * v_peak

    for kind, fr in filtered:
        i0 = int(round((fr / fps) * SR))
        if i0 >= N:
            continue
        if kind == "slap":
            ln = min(N - i0, int(0.09 * SR))
            lt = np.arange(ln, dtype=np.float32) / SR
            sig = np.sin(2 * np.pi * 190 * np.exp(-lt * 18) * lt) * np.exp(-lt * 34) + 0.5 * rng.normal(0, 1, ln) * np.exp(-lt * 55)
        elif kind == "marker":
            ln = min(N - i0, int(0.24 * SR))
            lt = np.arange(ln, dtype=np.float32) / SR
            sig = np.diff(rng.normal(0, 1, ln), prepend=0) * np.sin(np.pi * lt / (ln / SR)) * 0.45
        elif kind == "type":
            ln = min(N - i0, int(0.025 * SR))
            lt = np.arange(ln, dtype=np.float32) / SR
            sig = rng.normal(0, 1, ln) * np.exp(-lt * 210) * 0.65
        elif kind == "scribble":
            ln = min(N - i0, int(0.45 * SR))
            lt = np.arange(ln, dtype=np.float32) / SR
            sig = np.diff(rng.normal(0, 1, ln), prepend=0) * (0.6 + 0.4 * np.sin(2 * np.pi * 14 * lt)) * np.sin(np.pi * lt / (ln / SR)) * 0.5
        else:  # whoosh
            ln = min(N - i0, int(0.32 * SR))
            lt = np.arange(ln, dtype=np.float32) / SR
            wn = np.convolve(rng.normal(0, 1, ln), np.ones(20) / 20.0, mode="same")
            sig = wn * np.sin(np.pi * lt / (ln / SR)) * 0.85
        pk = float(np.max(np.abs(sig)) + 1e-6)
        sfx[i0:i0 + ln] += (sig / pk) * target_amp

    total = mix + sfx
    # Normalize peak strictly to -0.3 dB (0.966)
    pk = float(np.max(np.abs(total)) + 1e-6)
    total = total * (0.966 / pk)
    wavfile.write(str(out_wav), SR, np.clip(total * 32767, -32768, 32767).astype(np.int16))
    return out_wav

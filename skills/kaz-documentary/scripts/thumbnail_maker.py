#!/usr/bin/env python3
"""Reusable YouTube thumbnail (1280x720) & channel banner (2560x1440) generator
for Kaz-style evidence-board documentaries.

Layouts:
  hero     - Single dramatic portrait + curiosity headline + distressed stamp
  ring     - 3-5 archival polaroids fanned with red pushpins/strings + top headline
  dossier  - Noir photo/map split + crimson headline bar + tilted manila dossier & red circle
  banner   - 2560x1440 YouTube channel banner with strict 1546x423 center safe zone

Palette defaults to matte charcoal-teal (#1c292b), aged cream (#efe7d2), and crimson (#ce2c26).
Uses the bundled 8K Natural Earth map in ../resources/maps/world_8k_master.png by default.
"""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MAP = SKILL_ROOT / "resources" / "maps" / "world_8k_master.png"
DEFAULT_LOGO = SKILL_ROOT / "resources" / "brand" / "utc_logo.jpg"

TEAL_DARK = np.array([28, 41, 43], dtype=np.float32)      # #1c292b
TEAL_LIGHT = np.array([76, 98, 96], dtype=np.float32)     # engraved map highlight
CREAM = (239, 231, 210)
PAPER = (232, 222, 198)
RED = (206, 44, 38)
DARK_RED = (164, 28, 24)
INK = (26, 23, 20)


def _get_font(candidates: Sequence[str]) -> str:
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


MONO_PATH = _get_font([
    "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf",
    "/usr/share/fonts/gnu-free/FreeMonoBold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
])
SERIF_PATH = _get_font([
    "/usr/share/fonts/truetype/crosextra/Caladea-Bold.ttf",
    "/usr/share/fonts/caladea/Caladea-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
])


def F(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(10, int(size)))


def fit_font(path: str, text: str, max_size: int, max_width: int, min_size: int = 24) -> ImageFont.FreeTypeFont:
    """Return the largest font <= max_size whose rendered text fits within max_width."""
    size = max_size
    while size > min_size:
        font = F(path, size)
        bb = font.getbbox(text)
        if (bb[2] - bb[0]) <= max_width:
            return font
        size -= 4
    return F(path, min_size)


def parse_labeled_image(spec: str) -> tuple[Path, str]:
    """Parse 'path/to/img.jpg:LABEL' or 'path/to/img.jpg' (defaults label to stem)."""
    if ":" in spec:
        p_str, label = spec.rsplit(":", 1)
        if Path(p_str).exists():
            return Path(p_str), label.strip()
    p = Path(spec)
    return p, p.stem.replace("_", " ").upper()


def build_map_bg(
    w: int,
    h: int,
    map_path: Path | None = None,
    crop_frac: tuple[float, float, float, float] = (0.36, 0.14, 0.72, 0.56),
    map_strength: float = 0.62,
    rng: np.random.Generator | None = None,
) -> Image.Image:
    """Build dark charcoal-teal engraved Natural Earth background with grain & vignette."""
    rng = rng or np.random.default_rng(2026)
    mp = map_path if (map_path and map_path.exists()) else DEFAULT_MAP
    if mp.exists():
        m = Image.open(mp).convert("L")
        mw, mh = m.size
        x0, y0, x1, y1 = crop_frac
        m = m.crop((int(mw * x0), int(mh * y0), int(mw * x1), int(mh * y1))).resize((w, h), Image.LANCZOS)
        ma = np.array(m, dtype=np.float32) / 255.0
        bg = TEAL_DARK + (TEAL_LIGHT - TEAL_DARK) * (ma[..., None] * map_strength)
    else:
        bg = np.broadcast_to(TEAL_DARK, (h, w, 3)).copy()

    bg += rng.normal(0, 5.0, (h, w, 1))
    yy, xx = np.ogrid[:h, :w]
    vig = 1.0 - 0.52 * np.clip(((xx - w * 0.5) / (w * 0.60)) ** 2 + ((yy - h * 0.5) / (h * 0.62)) ** 2, 0, 1)
    bg *= vig[..., None]
    return Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB")


def build_noir_photo_bg(
    w: int,
    h: int,
    photo_path: Path,
    rng: np.random.Generator | None = None,
) -> Image.Image:
    """Grade a grayscale/photo backdrop into moody charcoal-teal noir with warm crimson right accent."""
    rng = rng or np.random.default_rng(2026)
    im = Image.open(photo_path).convert("L")
    iw, ih = im.size
    tar, cur = w / h, iw / ih
    if cur > tar:
        nw = int(ih * tar)
        x0 = (iw - nw) // 2
        im = im.crop((x0, 0, x0 + nw, ih))
    else:
        nh = int(iw / tar)
        y0 = (ih - nh) // 2
        im = im.crop((0, y0, iw, y0 + nh))
    im = im.resize((w, h), Image.LANCZOS)
    ca = np.array(im, dtype=np.float32) / 255.0
    bg = np.stack([18 + ca * 88, 28 + ca * 98, 30 + ca * 94], axis=-1)
    xx = np.linspace(0, 1, w)[None, :, None]
    bg *= (0.48 + 0.52 * xx)
    bg[..., 0] += np.clip((xx[..., 0] - 0.55) / 0.45, 0, 1) * 32.0
    bg += rng.normal(0, 5.0, (h, w, 1))
    return Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB")


def load_portrait(
    path: Path,
    size: tuple[int, int],
    contrast: float = 1.24,
    sepia: float = 0.12,
    rng: np.random.Generator | None = None,
) -> Image.Image:
    """Top-weighted portrait crop (preserves heads/eyes) with archival monochrome grade & grain."""
    rng = rng or np.random.default_rng(2026)
    im = Image.open(path).convert("RGB")
    tw, th = size
    iw, ih = im.size
    tar, cur = tw / th, iw / ih
    if cur > tar:
        nw = int(ih * tar)
        x0 = (iw - nw) // 2
        im = im.crop((x0, 0, x0 + nw, ih))
    else:
        nh = int(iw / tar)
        y0 = int((ih - nh) * 0.20)
        im = im.crop((0, y0, iw, y0 + nh))
    im = im.resize((tw, th), Image.LANCZOS).convert("L")
    im = ImageEnhance.Contrast(im).enhance(contrast)
    arr = np.array(im, dtype=np.float32) + rng.normal(0, 4.0, (th, tw))
    rgb = np.stack(
        [arr * (1.0 + sepia * 0.45), arr * (1.0 + sepia * 0.15), arr * (1.0 - sepia * 0.65)],
        axis=-1,
    )
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


def make_polaroid(
    photo: Image.Image,
    border: int = 16,
    bottom_pad: int = 46,
    caption: str = "",
    rot: float = 0.0,
    rng: np.random.Generator | None = None,
) -> Image.Image:
    rng = rng or np.random.default_rng(2026)
    pw, ph = photo.size
    cw, ch = pw + 2 * border, ph + border + bottom_pad
    pad = 44
    card = Image.new("RGBA", (cw + 2 * pad, ch + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", card.size, 0)
    ImageDraw.Draw(sh).rectangle([pad, pad + 14, pad + cw, pad + ch + 14], fill=170)
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    card.paste((0, 0, 0, 255), (0, 0), sh)

    paper = Image.new("RGBA", (cw, ch), PAPER + (255,))
    pa = np.array(paper, dtype=np.float32)
    pa[..., :3] += rng.normal(0, 4.5, (ch, cw, 1))
    paper = Image.fromarray(np.clip(pa, 0, 255).astype(np.uint8), "RGBA")
    paper.paste(photo.convert("RGBA"), (border, border))
    if caption:
        pd = ImageDraw.Draw(paper)
        fc = fit_font(MONO_PATH, caption, max(16, int(bottom_pad * 0.48)), cw - 20, min_size=12)
        bb = fc.getbbox(caption)
        tw, th_t = bb[2] - bb[0], bb[3] - bb[1]
        pd.text(((cw - tw) / 2 - bb[0], ph + border + (bottom_pad - th_t) / 2 - bb[1]), caption, font=fc, fill=INK + (255,))
    card.alpha_composite(paper, (pad, pad))
    if abs(rot) > 0.01:
        card = card.rotate(rot, resample=Image.BICUBIC, expand=True)
    return card


def make_distressed_stamp(
    text: str,
    font_size: int = 74,
    rot: float = -4.5,
    col: tuple[int, int, int] = RED,
    fill_bg: bool = True,
    max_width: int = 560,
    rng: np.random.Generator | None = None,
) -> Image.Image:
    rng = rng or np.random.default_rng(2026)
    f = fit_font(SERIF_PATH, text, font_size, max_width - 54, min_size=28)
    bb = f.getbbox(text)
    tw = (bb[2] - bb[0]) + 54
    th = (bb[3] - bb[1]) + 36
    im = Image.new("RGBA", (int(tw), int(th)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if fill_bg:
        d.rectangle([4, 4, tw - 4, th - 4], fill=DARK_RED + (235,), outline=CREAM + (200,), width=4)
        d.text((27 - bb[0], 16 - bb[1]), text, font=f, fill=CREAM + (255,))
    else:
        d.rectangle([5, 5, tw - 5, th - 5], outline=col + (245,), width=8)
        d.text((27 - bb[0], 16 - bb[1]), text, font=f, fill=col + (245,))
    arr = np.array(im)
    h, w = arr.shape[:2]
    speck = rng.random((h, w)) > (0.12 if fill_bg else 0.18)
    arr[..., 3] = (arr[..., 3] * speck).astype(np.uint8)
    im = Image.fromarray(arr, "RGBA")
    if abs(rot) > 0.01:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    return im


def make_logo_badge(logo_path: Path, size: int = 74) -> Image.Image:
    logo = Image.open(logo_path).convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([2, 2, size - 2, size - 2], fill=255)
    out = Image.new("RGBA", (size + 12, size + 12), (0, 0, 0, 0))
    ring = Image.new("RGBA", (size + 12, size + 12), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([2, 2, size + 10, size + 10], fill=(16, 22, 24, 220), outline=CREAM + (220,), width=3)
    out.alpha_composite(ring)
    out.paste(logo, (6, 6), mask)
    return out


def draw_text_shadow(d: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, font, fill, shadow=(0, 0, 0, 200), off=(4, 5)):
    x, y = xy
    d.text((x + off[0], y + off[1]), text, font=font, fill=shadow)
    d.text((x, y), text, font=font, fill=fill)


def paste_centered(base: Image.Image, overlay: Image.Image, cx: int, cy: int):
    ow, oh = overlay.size
    base.alpha_composite(overlay, (int(cx - ow / 2), int(cy - oh / 2)))


def draw_pushpin(d: ImageDraw.ImageDraw, cx: float, cy: float, radius: int = 10):
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=RED + (255,), outline=(60, 12, 10, 255), width=2)
    r2 = max(2, radius // 3)
    d.ellipse([cx - r2 - 1, cy - r2 - 2, cx + 1, cy], fill=(255, 195, 190, 230))


def draw_red_string(d: ImageDraw.ImageDraw, p1: tuple[float, float], p2: tuple[float, float], width: int = 5):
    d.line([p1, p2], fill=RED + (235,), width=width)
    draw_pushpin(d, p1[0], p1[1], radius=9)
    draw_pushpin(d, p2[0], p2[1], radius=9)


def draw_wobble_circle(d: ImageDraw.ImageDraw, cx: float, cy: float, rx: float, ry: float, width: int = 7, seed: int = 4):
    """Smooth organic single hand-drawn red grease-pencil loop (never jagged)."""
    pts = []
    for i in range(96):
        th = -2.2 + 2 * math.pi * 1.08 * (i / 95.0)
        jit = 1.0 + 0.022 * math.sin(th * 2 + seed) + 0.012 * math.cos(th * 3 - seed)
        pts.append((cx + rx * jit * math.cos(th), cy + ry * jit * math.sin(th)))
    d.line(pts, fill=RED + (240,), width=width, joint="curve")


def draw_headline_with_red_period(d: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, font):
    if text.endswith("."):
        core = text[:-1]
        draw_text_shadow(d, xy, core, font, CREAM + (255,))
        w_core = font.getbbox(core)[2]
        draw_text_shadow(d, (xy[0] + w_core, xy[1]), ".", font, RED + (255,))
    else:
        draw_text_shadow(d, xy, text, font, CREAM + (255,))


# =====================================================================
# LAYOUT 1: HERO (1280x720)
# =====================================================================
def render_hero(
    out_path: Path,
    hero_path: Path,
    hero_caption: str,
    line1: str,
    line2: str,
    stamp: str = "",
    kicker: str = "",
    peeking: Sequence[str] = (),
    channel: str = "",
    file_tag: str = "",
    logo_path: Path | None = None,
    map_path: Path | None = None,
    crop_frac: tuple[float, float, float, float] = (0.36, 0.14, 0.72, 0.56),
    seed: int = 2026,
):
    rng = np.random.default_rng(seed)
    W, H = 1280, 720
    base = build_map_bg(W, H, map_path=map_path, crop_frac=crop_frac, map_strength=0.65, rng=rng).convert("RGBA")

    # Optional peeking background dossiers behind the hero card
    peek_slots = [((775, 455), -10.0, (745, 315)), ((1140, 445), 11.0, (1165, 310))]
    d = ImageDraw.Draw(base, "RGBA")
    hero_pin = (954, 106)
    for idx, spec in enumerate(peeking[:2]):
        p_img, p_cap = parse_labeled_image(spec)
        (cx, cy), rot, _ = peek_slots[idx]
        card = make_polaroid(load_portrait(p_img, (215, 255), rng=rng), border=12, bottom_pad=32, caption=p_cap, rot=rot, rng=rng)
        paste_centered(base, card, cx, cy)

    # Red strings strictly BEHIND hero card so they never cross the hero's face
    d = ImageDraw.Draw(base, "RGBA")
    draw_red_string(d, (555, 138), hero_pin, width=5)
    for idx in range(min(2, len(peeking))):
        draw_red_string(d, peek_slots[idx][2], hero_pin, width=4)

    # Hero polaroid
    hero_card = make_polaroid(
        load_portrait(hero_path, (390, 480), contrast=1.28, rng=rng),
        border=18,
        bottom_pad=56,
        caption=hero_caption,
        rot=3.5,
        rng=rng,
    )
    paste_centered(base, hero_card, 965, 365)

    # Single clean red pushpin at top-center of hero card
    d = ImageDraw.Draw(base, "RGBA")
    draw_pushpin(d, hero_pin[0], hero_pin[1], radius=11)

    # Left dark gradient scrim for razor-sharp mobile typography
    sa = np.zeros((H, W, 4), dtype=np.uint8)
    gx = np.clip(1.0 - np.linspace(0, 1, W) / 0.62, 0, 1) ** 1.3
    sa[..., 0], sa[..., 1], sa[..., 2] = 14, 21, 22
    sa[..., 3] = (gx * 195).astype(np.uint8)[None, :]
    base.alpha_composite(Image.fromarray(sa, "RGBA"))

    d = ImageDraw.Draw(base, "RGBA")
    header_x = 48
    if logo_path and logo_path.exists():
        base.alpha_composite(make_logo_badge(logo_path, 74), (44, 34))
        header_x = 136
    if channel:
        d.text((header_x, 56), channel, font=F(MONO_PATH, 24), fill=CREAM + (225,))
    if file_tag:
        d.text((header_x, 84), file_tag, font=F(MONO_PATH, 18), fill=(180, 186, 178, 200))

    f1 = fit_font(SERIF_PATH, line1, 132, 650)
    f2 = fit_font(SERIF_PATH, line2, 154, 650)
    draw_headline_with_red_period(d, (48, 172), line1, f1)
    draw_headline_with_red_period(d, (48, 302), line2, f2)

    if stamp:
        st = make_distressed_stamp(stamp, font_size=74, rot=-4.5, fill_bg=True, max_width=560, rng=rng)
        paste_centered(base, st, 295, 545)

    if kicker:
        d = ImageDraw.Draw(base, "RGBA")
        fk = fit_font(MONO_PATH, kicker, 22, 680, min_size=14)
        d.text((52, 640), kicker, font=fk, fill=CREAM + (225,))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path)
    print(f"Saved {out_path} ({W}x{H})")


# =====================================================================
# LAYOUT 2: RING / MULTI-SUBJECT EVIDENCE BOARD (1280x720)
# =====================================================================
def render_ring(
    out_path: Path,
    portraits: Sequence[str],
    headline: str,
    subtitle: str = "",
    stamp: str = "",
    logo_path: Path | None = None,
    map_path: Path | None = None,
    crop_frac: tuple[float, float, float, float] = (0.36, 0.14, 0.72, 0.56),
    seed: int = 2026,
):
    rng = np.random.default_rng(seed)
    W, H = 1280, 720
    base = build_map_bg(W, H, map_path=map_path, crop_frac=crop_frac, map_strength=0.72, rng=rng).convert("RGBA")

    items = [parse_labeled_image(s) for s in portraits[:5]]
    n = len(items)
    if n == 0:
        raise ValueError("ring layout requires at least 1 portrait")

    # Evenly fan 1..5 portraits across the lower half with center card slightly elevated
    mid = (n - 1) / 2.0
    xs = np.linspace(265, 1140, n) if n >= 4 else np.linspace(300, 1020, n)
    pins = []
    for idx, (p_img, cap) in enumerate(items):
        is_center = (idx == int(round(mid)))
        sz = (250, 295) if is_center else (210, 250)
        dist = idx - mid
        cx = int(xs[idx])
        cy = int(455 + abs(dist) * 24)
        rot = float(dist * 4.2)
        card = make_polaroid(load_portrait(p_img, sz, contrast=1.26, rng=rng), border=12, bottom_pad=36, caption=cap, rot=rot, rng=rng)
        paste_centered(base, card, cx, cy)
        pins.append((cx, cy - sz[1] // 2 - 8))

    # Top dark scrim for headline legibility
    sa = np.zeros((H, W, 4), dtype=np.uint8)
    gy = np.clip(1.0 - np.linspace(0, 1, H) / 0.44, 0, 1) ** 1.2
    sa[..., 0], sa[..., 1], sa[..., 2] = 14, 21, 22
    sa[..., 3] = (gy * 215).astype(np.uint8)[:, None]
    base.alpha_composite(Image.fromarray(sa, "RGBA"))

    # Taut crimson strings converging to central pin
    d = ImageDraw.Draw(base, "RGBA")
    hub = (int(xs[int(round(mid))]), 292)
    for p in pins:
        draw_red_string(d, hub, p, width=4)

    fh = fit_font(SERIF_PATH, headline, 118, 860 if stamp else 1180)
    draw_headline_with_red_period(d, (46, 30), headline, fh)

    if subtitle:
        fs = fit_font(MONO_PATH, subtitle, 27, 860 if stamp else 1180, min_size=16)
        d.text((52, 162), subtitle, font=fs, fill=CREAM + (235,))

    if stamp:
        st = make_distressed_stamp(stamp, font_size=76, rot=-7.5, fill_bg=True, max_width=430, rng=rng)
        paste_centered(base, st, 1025, 138)

    if logo_path and logo_path.exists():
        base.alpha_composite(make_logo_badge(logo_path, 64), (34, 624))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path)
    print(f"Saved {out_path} ({W}x{H})")


# =====================================================================
# LAYOUT 3: DOSSIER / NOIR SPLIT (1280x720)
# =====================================================================
def render_dossier(
    out_path: Path,
    hero_path: Path,
    hero_name: str,
    hero_role: str,
    line1: str,
    bar_text: str,
    sub1: str = "",
    sub2: str = "",
    tab_label: str = "CLASSIFIED FILE",
    file_no: str = "TOP SECRET   FILE NO. 54",
    peeking: Sequence[str] = (),
    bg_photo: Path | None = None,
    channel: str = "",
    logo_path: Path | None = None,
    map_path: Path | None = None,
    seed: int = 2026,
):
    rng = np.random.default_rng(seed)
    W, H = 1280, 720
    if bg_photo and bg_photo.exists():
        base = build_noir_photo_bg(W, H, bg_photo, rng=rng).convert("RGBA")
    else:
        base = build_map_bg(W, H, map_path=map_path, map_strength=0.60, rng=rng).convert("RGBA")

    # Optional 1..4 mini portraits peeking behind dossier
    peek_pos = [((675, 220), -14), ((670, 465), -9), ((1155, 215), 14), ((1145, 445), 10)]
    for idx, spec in enumerate(peeking[:4]):
        p_img, _ = parse_labeled_image(spec)
        (cx, cy), rot = peek_pos[idx]
        mini = make_polaroid(load_portrait(p_img, (140, 168), rng=rng), border=8, bottom_pad=22, rot=rot, rng=rng)
        paste_centered(base, mini, cx, cy)

    # Aged manila dossier folder
    folder = Image.new("RGBA", (540, 610), (0, 0, 0, 0))
    fd = ImageDraw.Draw(folder)
    fd.rectangle([24, 34, 516, 586], fill=(216, 198, 160, 255), outline=INK + (255,), width=4)
    fd.rectangle([24, 8, 255, 38], fill=(216, 198, 160, 255), outline=INK + (255,), width=3)
    fd.text((38, 14), tab_label[:22], font=F(MONO_PATH, 18), fill=INK + (255,))
    fd.text((46, 54), file_no[:34], font=F(MONO_PATH, 19), fill=(72, 62, 48, 255))

    ph = load_portrait(hero_path, (290, 355), contrast=1.26, rng=rng)
    folder.paste(ph.convert("RGBA"), (125, 95))
    fd.rectangle([125, 95, 415, 450], outline=INK + (255,), width=4)

    fn = fit_font(SERIF_PATH, hero_name, 29, 430, min_size=18)
    fr = fit_font(MONO_PATH, hero_role, 15, 430, min_size=11)
    fd.text((125, 468), hero_name, font=fn, fill=INK + (255,))
    fd.text((125, 506), hero_role, font=fr, fill=(72, 62, 48, 255))
    folder = folder.rotate(-5.5, resample=Image.BICUBIC, expand=True)
    paste_centered(base, folder, 930, 365)

    # Organic hand-drawn red circle around hero portrait
    d = ImageDraw.Draw(base, "RGBA")
    draw_wobble_circle(d, 922, 310, 125, 145, width=7, seed=seed % 17 + 1)

    header_x = 48
    if logo_path and logo_path.exists():
        base.alpha_composite(make_logo_badge(logo_path, 74), (44, 34))
        header_x = 136
    if channel:
        d.text((header_x, 56), channel, font=F(MONO_PATH, 24), fill=CREAM + (230,))

    f1 = fit_font(SERIF_PATH, line1, 134, 590)
    draw_headline_with_red_period(d, (46, 158), line1, f1)

    # Solid crimson retro highlight bar
    d.rectangle([48, 326, 610, 424], fill=RED + (248,))
    fb = fit_font(SERIF_PATH, bar_text, 82, 530)
    bb = fb.getbbox(bar_text)
    d.text((66 - bb[0], 326 + (98 - (bb[3] - bb[1])) / 2 - bb[1]), bar_text, font=fb, fill=CREAM + (255,))

    if sub1:
        d.text((52, 460), sub1, font=fit_font(MONO_PATH, sub1, 28, 560, min_size=16), fill=CREAM + (240,))
    if sub2:
        d.text((52, 502), sub2, font=fit_font(MONO_PATH, sub2, 28, 560, min_size=16), fill=CREAM + (240,))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path)
    print(f"Saved {out_path} ({W}x{H})")


# =====================================================================
# LAYOUT 4: YOUTUBE CHANNEL BANNER (2560x1440, 1546x423 Safe Zone)
# =====================================================================
def render_banner(
    out_path: Path,
    channel: str,
    tagline: str,
    sub_tagline: str = "ARCHIVAL DOCUMENTARIES",
    logo_path: Path | None = None,
    outer_photos: Sequence[str] = (),
    map_path: Path | None = None,
    seed: int = 2026,
):
    rng = np.random.default_rng(seed)
    W, H = 2560, 1440
    base = build_map_bg(W, H, map_path=map_path, crop_frac=(0.22, 0.14, 0.72, 0.62), map_strength=0.52, rng=rng).convert("RGBA")

    # Outer archival polaroids placed strictly outside YouTube's 1546x423 mobile safe zone
    slots = [
        ((320, 280), (240, 260), -8),
        ((320, 260), (220, 740), 5),
        ((320, 260), (270, 1180), -6),
        ((320, 260), (2310, 270), 7),
        ((320, 260), (2340, 730), -5),
        ((300, 260), (2290, 1180), 6),
    ]
    placed = []
    for idx, spec in enumerate(outer_photos[:6]):
        p_img, _ = parse_labeled_image(spec)
        if p_img.exists():
            sz, (cx, cy), rot = slots[idx]
            card = make_polaroid(load_portrait(p_img, sz, contrast=1.18, rng=rng), border=12, bottom_pad=28, rot=rot, rng=rng)
            paste_centered(base, card, cx, cy)
            placed.append(idx)

    # Dark subtle center band so the 1546x423 safe zone pops on every device
    yy, xx = np.ogrid[:H, :W]
    sa = np.zeros((H, W, 4), dtype=np.uint8)
    g_center = np.exp(-(((xx - W / 2) / 920.0) ** 2 + ((yy - H / 2) / 290.0) ** 2))
    sa[..., 0], sa[..., 1], sa[..., 2] = 16, 24, 26
    sa[..., 3] = (g_center * 185).astype(np.uint8)
    base.alpha_composite(Image.fromarray(sa, "RGBA"))

    d = ImageDraw.Draw(base, "RGBA")
    if 0 in placed:
        draw_red_string(d, (240, 260), (540, 560), width=4)
    if 1 in placed:
        draw_red_string(d, (220, 740), (540, 560), width=4)
    if 3 in placed:
        draw_red_string(d, (2310, 270), (2020, 880), width=4)
    if 4 in placed:
        draw_red_string(d, (2340, 730), (2020, 880), width=4)

    # Strictly inside YouTube center safe zone: x in [507..2053], y in [508..931]
    has_logo = bool(logo_path and logo_path.exists())
    if has_logo:
        logo_im = Image.open(logo_path).convert("RGBA").resize((290, 290), Image.LANCZOS)
        badge_frame = Image.new("RGBA", (320, 320), (0, 0, 0, 0))
        sh = Image.new("L", (320, 320), 0)
        ImageDraw.Draw(sh).rectangle([18, 22, 304, 308], fill=175)
        badge_frame.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(10)))
        badge_frame.paste(logo_im, (15, 15))
        ImageDraw.Draw(badge_frame).rectangle([15, 15, 305, 305], outline=CREAM + (220,), width=4)
        badge_frame = badge_frame.rotate(-3.0, resample=Image.BICUBIC, expand=True)
        paste_centered(base, badge_frame, 755, 720)
        tx = 955
        max_tw = 1040
    else:
        tx = 620
        max_tw = 1320

    d = ImageDraw.Draw(base, "RGBA")
    ft = fit_font(SERIF_PATH, channel, 114, max_tw)
    draw_text_shadow(d, (tx, 595), channel, ft, CREAM + (255,))
    title_w = ft.getbbox(channel)[2]
    d.line([(tx, 738), (tx + title_w, 738)], fill=RED + (245,), width=7)
    d.text((tx + 4, 766), tagline, font=fit_font(MONO_PATH, tagline, 30, max_tw, min_size=18), fill=CREAM + (230,))
    if sub_tagline:
        d.text((tx + 4, 814), sub_tagline, font=fit_font(MONO_PATH, sub_tagline, 24, max_tw, min_size=16), fill=(182, 188, 178, 200))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path)
    print(f"Saved {out_path} ({W}x{H})")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Generate Kaz-style YouTube thumbnails (1280x720) and channel banners (2560x1440).")
    sub = p.add_subparsers(dest="layout", required=True)

    def add_common(sp: argparse.ArgumentParser):
        sp.add_argument("--out", required=True, type=Path, help="Output PNG path")
        sp.add_argument("--logo", type=Path, default=DEFAULT_LOGO if DEFAULT_LOGO.exists() else None, help="Channel logo image (defaults to bundled UTC logo if present; pass 'none' to omit)")
        sp.add_argument("--map", dest="map_path", type=Path, default=DEFAULT_MAP, help="Background engraved map PNG")
        sp.add_argument("--seed", type=int, default=2026, help="Random seed for grain & stamp distress")

    # hero
    sp = sub.add_parser("hero", help="1280x720 single hero portrait + giant 2-line headline + distressed stamp")
    add_common(sp)
    sp.add_argument("--hero", required=True, type=Path, help="Hero archival portrait image")
    sp.add_argument("--caption", default="", help="Polaroid caption under hero portrait")
    sp.add_argument("--line1", required=True, help="Top headline line (e.g. 'HE RAN')")
    sp.add_argument("--line2", required=True, help="Bottom headline line (trailing '.' turns crimson, e.g. 'MI6.')")
    sp.add_argument("--stamp", default="", help="Distressed crimson stamp text (e.g. 'SOVIET SPY')")
    sp.add_argument("--kicker", default="", help="Bottom mono kicker text")
    sp.add_argument("--channel", default="UNDER THE COVER", help="Top-left channel label")
    sp.add_argument("--file-tag", default="", help="Sub-label under channel name (e.g. 'FILE NO. 01 · MI6')")
    sp.add_argument("--peek", action="append", default=[], help="Up to 2 background peeking portraits as 'path:LABEL'")

    # ring
    sp = sub.add_parser("ring", help="1280x720 fanned 3-5 polaroids linked by red pushpins/strings + top headline")
    add_common(sp)
    sp.add_argument("--portrait", action="append", required=True, help="Portrait as 'path:LABEL' (repeat 1 to 5 times)")
    sp.add_argument("--headline", required=True, help="Top-left giant serif headline (trailing '.' turns crimson)")
    sp.add_argument("--subtitle", default="", help="Mono subtitle under headline")
    sp.add_argument("--stamp", default="", help="Top-right angled crimson stamp")

    # dossier
    sp = sub.add_parser("dossier", help="1280x720 noir split with crimson highlight bar + tilted manila dossier & red circle")
    add_common(sp)
    sp.add_argument("--hero", required=True, type=Path, help="Main portrait inside the manila dossier")
    sp.add_argument("--hero-name", required=True, help="Subject name printed inside dossier")
    sp.add_argument("--hero-role", default="", help="Mono role/subtext inside dossier")
    sp.add_argument("--line1", required=True, help="Giant serif line above crimson bar (e.g. '30 YEARS')")
    sp.add_argument("--bar", required=True, help="Text inside solid crimson retro bar (e.g. 'UNDETECTED.')")
    sp.add_argument("--sub1", default="", help="First mono line under bar")
    sp.add_argument("--sub2", default="", help="Second mono line under bar")
    sp.add_argument("--tab-label", default="CLASSIFIED FILE", help="Folder tab label")
    sp.add_argument("--file-no", default="TOP SECRET   FILE NO. 54", help="Top dossier file number line")
    sp.add_argument("--bg-photo", type=Path, default=None, help="Optional atmospheric B&W photo for noir split backdrop")
    sp.add_argument("--channel", default="UNDER THE COVER", help="Top-left channel label")
    sp.add_argument("--peek", action="append", default=[], help="Up to 4 mini portraits peeking behind dossier")

    # banner
    sp = sub.add_parser("banner", help="2560x1440 YouTube channel banner strictly centered in 1546x423 safe zone")
    add_common(sp)
    sp.add_argument("--channel", default="UNDER THE COVER", help="Channel title inside center safe zone")
    sp.add_argument("--tagline", default="DECLASSIFIED HISTORY  ·  ESPIONAGE  ·  SECRETS", help="Main mono tagline")
    sp.add_argument("--sub-tagline", default="ARCHIVAL DOCUMENTARIES", help="Secondary mono tagline")
    sp.add_argument("--outer", action="append", default=[], help="Up to 6 outer archival photos outside safe zone")

    return p


def main():
    args = build_parser().parse_args()
    logo = None if (args.logo is None or str(args.logo).lower() == "none") else args.logo
    if args.layout == "hero":
        render_hero(
            out_path=args.out,
            hero_path=args.hero,
            hero_caption=args.caption,
            line1=args.line1,
            line2=args.line2,
            stamp=args.stamp,
            kicker=args.kicker,
            peeking=args.peek,
            channel=args.channel,
            file_tag=args.file_tag,
            logo_path=logo,
            map_path=args.map_path,
            seed=args.seed,
        )
    elif args.layout == "ring":
        render_ring(
            out_path=args.out,
            portraits=args.portrait,
            headline=args.headline,
            subtitle=args.subtitle,
            stamp=args.stamp,
            logo_path=logo,
            map_path=args.map_path,
            seed=args.seed,
        )
    elif args.layout == "dossier":
        render_dossier(
            out_path=args.out,
            hero_path=args.hero,
            hero_name=args.hero_name,
            hero_role=args.hero_role,
            line1=args.line1,
            bar_text=args.bar,
            sub1=args.sub1,
            sub2=args.sub2,
            tab_label=args.tab_label,
            file_no=args.file_no,
            peeking=args.peek,
            bg_photo=args.bg_photo,
            channel=args.channel,
            logo_path=logo,
            map_path=args.map_path,
            seed=args.seed,
        )
    elif args.layout == "banner":
        render_banner(
            out_path=args.out,
            channel=args.channel,
            tagline=args.tagline,
            sub_tagline=args.sub_tagline,
            logo_path=logo,
            outer_photos=args.outer,
            map_path=args.map_path,
            seed=args.seed,
        )


if __name__ == "__main__":
    main()

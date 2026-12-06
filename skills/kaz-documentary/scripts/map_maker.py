#!/usr/bin/env python3
"""Reusable Kaz Documentary Cartography Engine (Natural Earth 1:50m).

Generates either:
  1. The global 8K reusable engraved world master (`--global-master`) saved in the skill's
     `resources/maps/` folder (8192x4608 Mercator, grayscale + sepia + projection metadata).
  2. Any custom region map for a specific documentary (`--bbox lon_min,lon_max,lat_min,lat_max`)
     with city pins, graticule, compass rose, and exact `map_coords.json` export.

Usage examples:
  python3 map_maker.py --global-master
  python3 map_maker.py --bbox -84,48,28,63 --size 4500x3000 --out world_map.png \
      --cities '{"LONDON":[-0.12,51.50],"MOSCOW":[37.62,55.75]}' --coords-out map_coords.json
"""

import argparse
import json
import math
import os
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
MAPS_DIR = SKILL_ROOT / "resources" / "maps"

def _get_font(pref, alts):
    for p in [pref] + alts:
        if os.path.exists(p): return p
    return pref

MONO = _get_font("/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf", ["/usr/share/fonts/gnu-free/FreeMonoBold.otf"])
SERIF = _get_font("/usr/share/fonts/truetype/crosextra/Caladea-Bold.ttf", ["/usr/share/fonts/caladea/Caladea-Bold.ttf"])
SERIF_IT = _get_font("/usr/share/fonts/caladea/Caladea-BoldItalic.ttf", [SERIF])

def F(p, s): return ImageFont.truetype(p, int(s))

def merc_y(lat: float) -> float:
    lat = max(-82.0, min(82.0, lat))
    r = math.radians(lat)
    return math.log(math.tan(math.pi / 4.0 + r / 2.0))

def make_projector(w, h, lon_min, lon_max, lat_min, lat_max):
    ymin, ymax = merc_y(lat_min), merc_y(lat_max)
    def proj(lon, lat):
        x = (lon - lon_min) / (lon_max - lon_min) * w
        y = (ymax - merc_y(lat)) / (ymax - ymin) * h
        return (x, y)
    return proj

def iter_rings(geom):
    t = geom["type"]
    if t == "Polygon":
        yield geom["coordinates"]
    elif t == "MultiPolygon":
        for poly in geom["coordinates"]:
            yield poly

def load_geo():
    countries = json.loads((MAPS_DIR / "ne_50m_countries.geojson").read_text(encoding="utf-8"))["features"]
    lakes = json.loads((MAPS_DIR / "ne_50m_lakes.geojson").read_text(encoding="utf-8"))["features"]
    return countries, lakes

def rasterize_map(w, h, lon_min, lon_max, lat_min, lat_max, sepia=False, countries=None, lakes=None):
    if countries is None or lakes is None:
        countries, lakes = load_geo()
    proj = make_projector(w, h, lon_min, lon_max, lat_min, lat_max)
    land_mask = np.zeros((h, w), dtype=np.uint8)
    border_mask = np.zeros((h, w), dtype=np.uint8)
    bw = max(1, w // 2200)

    for feat in countries:
        geom = feat.get("geometry")
        if not geom: continue
        for rings in iter_rings(geom):
            ext = np.array([proj(pt[0], pt[1]) for pt in rings[0]], dtype=np.int32)
            if ext[:, 0].max() < -100 or ext[:, 0].min() > w + 100 or ext[:, 1].max() < -100 or ext[:, 1].min() > h + 100:
                continue
            cv2.fillPoly(land_mask, [ext], 255)
            cv2.polylines(border_mask, [ext], True, 255, bw, cv2.LINE_AA)
            for hole in rings[1:]:
                hpts = np.array([proj(pt[0], pt[1]) for pt in hole], dtype=np.int32)
                cv2.fillPoly(land_mask, [hpts], 0)

    for feat in lakes:
        geom = feat.get("geometry")
        if not geom: continue
        for rings in iter_rings(geom):
            ext = np.array([proj(pt[0], pt[1]) for pt in rings[0]], dtype=np.int32)
            if ext[:, 0].max() < -50 or ext[:, 0].min() > w + 50 or ext[:, 1].max() < -50 or ext[:, 1].min() > h + 50:
                continue
            cv2.fillPoly(land_mask, [ext], 0)

    water_mask = (land_mask == 0).astype(np.uint8)
    dist_water = cv2.distanceTransform(water_mask, cv2.DIST_L2, 5)
    dist_land = cv2.distanceTransform((land_mask > 0).astype(np.uint8), cv2.DIST_L2, 5)

    scale = w / 2200.0
    ripples = np.zeros((h, w), dtype=np.float32)
    for r_px, amp in [(5.5 * scale, 0.72), (13 * scale, 0.46), (22 * scale, 0.28), (33 * scale, 0.16)]:
        band = np.exp(-((dist_water - r_px) / (1.3 * scale)) ** 2)
        ripples = np.maximum(ripples, band * amp)

    coast_edge = ((dist_land > 0) & (dist_land <= 2.1 * scale)).astype(np.float32)
    inner_shade = np.clip(1.0 - dist_land / (40.0 * scale), 0.0, 1.0) * (land_mask > 0)

    rng = np.random.default_rng(77)
    grain = rng.normal(0, 4.2, (h, w)).astype(np.float32)
    coarse = cv2.resize(rng.random((max(8, h // 48), max(8, w // 48))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    coarse = (coarse - 0.5) * 14.0

    if not sepia:
        val = np.full((h, w), 34.0, dtype=np.float32)
        val += np.exp(-dist_water / (85.0 * scale)) * 22.0 * water_mask
        val += ripples * 48.0 * water_mask
        land_tone = 152.0 + inner_shade * 34.0 + coarse
        val = np.where(land_mask > 0, land_tone, val)
        val = np.where((border_mask > 0) & (dist_land > 2.4 * scale), val - 42.0, val)
        val = np.where(coast_edge > 0, 234.0, val)
        val += grain
        return Image.fromarray(np.clip(val, 0, 255).astype(np.uint8), mode="L"), proj
    else:
        paper = np.array([224, 206, 170], dtype=np.float32)
        sea = np.array([184, 162, 126], dtype=np.float32)
        ink = np.array([56, 40, 26], dtype=np.float32)
        rgb = np.zeros((h, w, 3), dtype=np.float32) + sea
        rgb = rgb * (1.0 - ripples[..., None] * 0.36) + ink * (ripples[..., None] * 0.36)
        land_rgb = paper - inner_shade[..., None] * np.array([24, 22, 18], dtype=np.float32) + coarse[..., None] * 0.7
        rgb = np.where((land_mask > 0)[..., None], land_rgb, rgb)
        rgb = np.where(((border_mask > 0) & (dist_land > 2.2 * scale))[..., None], rgb * 0.62 + ink * 0.38, rgb)
        rgb = np.where((coast_edge > 0)[..., None], ink, rgb)
        rgb += grain[..., None]
        return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB"), proj

def draw_graticule(d, w, h, proj, lons, lats, col, lbl_col, font_size):
    fm = F(MONO, font_size)
    for lon in lons:
        pts = [proj(lon, lat) for lat in np.linspace(min(lats) - 10, max(lats) + 10, 48)]
        d.line(pts, fill=col, width=1)
        x0, _ = proj(lon, min(lats))
        if 30 < x0 < w - 80:
            lbl = f"{abs(lon)}°{'W' if lon < 0 else 'E' if lon > 0 else ''}"
            d.text((x0 + 6, h - font_size - 14), lbl, font=fm, fill=lbl_col)
    for lat in lats:
        pts = [proj(lon, lat) for lon in np.linspace(min(lons) - 15, max(lons) + 15, 48)]
        d.line(pts, fill=col, width=1)
        _, y0 = proj(min(lons), lat)
        if 30 < y0 < h - 40:
            lbl = f"{abs(lat)}°{'N' if lat >= 0 else 'S'}"
            d.text((16, y0 - font_size - 4), lbl, font=fm, fill=lbl_col)

def draw_compass(d, cx, cy, r, col, bright):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=3)
    d.ellipse([cx - int(r * 0.84), cy - int(r * 0.84), cx + int(r * 0.84), cy + int(r * 0.84)], outline=col, width=1)
    for i in range(8):
        ang = math.radians(i * 45 - 90)
        len_r = r * (1.12 if i % 2 == 0 else 0.72)
        side = r * (0.16 if i % 2 == 0 else 0.11)
        tip = (cx + len_r * math.cos(ang), cy + len_r * math.sin(ang))
        p_l = (cx + side * math.cos(ang - math.pi / 2), cy + side * math.sin(ang - math.pi / 2))
        p_r = (cx + side * math.cos(ang + math.pi / 2), cy + side * math.sin(ang + math.pi / 2))
        d.polygon([(cx, cy), p_l, tip], fill=bright)
        d.polygon([(cx, cy), p_r, tip], fill=col)
    d.text((cx - r * 0.14, cy - r * 1.48), "N", font=F(SERIF, int(r * 0.42)), fill=bright)

def build_global_masters():
    """Generate reusable 8K global engraved masters (grayscale for teal board + sepia for vintage)."""
    W, H = 8192, 4608
    lon_min, lon_max, lat_min, lat_max = -180.0, 180.0, -60.0, 76.0
    countries, lakes = load_geo()

    for sepia, fname in [(False, "world_8k_master.png"), (True, "world_8k_sepia.png")]:
        im, proj = rasterize_map(W, H, lon_min, lon_max, lat_min, lat_max, sepia=sepia, countries=countries, lakes=lakes)
        d = ImageDraw.Draw(im)
        col = (162, 142, 110) if sepia else 84
        lbl = (96, 74, 52) if sepia else 146
        draw_graticule(d, W, H, proj, list(range(-150, 180, 30)), [-40, -20, 0, 20, 40, 60], col=col, lbl_col=lbl, font_size=28)
        draw_compass(d, 420, H - 420, 130, col=(110, 86, 62) if sepia else 135, bright=(62, 46, 32) if sepia else 230)
        ocean_col = (102, 80, 56) if sepia else 112
        for txt, lon, lat in [
            ("NORTH ATLANTIC OCEAN", -48, 36),
            ("SOUTH ATLANTIC OCEAN", -28, -22),
            ("PACIFIC OCEAN", -148, 12),
            ("INDIAN OCEAN", 74, -22),
            ("MEDITERRANEAN SEA", 12, 35),
        ]:
            d.text(proj(lon, lat), txt, font=F(SERIF_IT, 64), fill=ocean_col)
        out_path = MAPS_DIR / fname
        im.save(out_path, optimize=True)
        print(f"Saved global reusable master -> {out_path} ({W}x{H}, {out_path.stat().st_size / (1024*1024):.1f} MB)")

    meta = {
        "width": W,
        "height": H,
        "projection": "web_mercator",
        "lon_min": lon_min,
        "lon_max": lon_max,
        "lat_min": lat_min,
        "lat_max": lat_max,
        "files": {
            "grayscale_board": str(MAPS_DIR / "world_8k_master.png"),
            "sepia_vintage": str(MAPS_DIR / "world_8k_sepia.png"),
        },
    }
    (MAPS_DIR / "world_8k_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

def main():
    p = argparse.ArgumentParser(description="Reusable Kaz Documentary Cartography Engine")
    p.add_argument("--global-master", action="store_true", help="Build 8K global masters inside skill resources/maps/")
    p.add_argument("--bbox", help="lon_min,lon_max,lat_min,lat_max")
    p.add_argument("--size", default="4500x3000", help="WIDTHxHEIGHT")
    p.add_argument("--sepia", action="store_true", help="Render warm sepia vintage map instead of grayscale board map")
    p.add_argument("--cities", default="{}", help='JSON dict: {"NAME": [lon, lat], ...}')
    p.add_argument("--out", help="Output PNG path")
    p.add_argument("--coords-out", help="Optional output JSON for projected city pixels")
    args = p.parse_args()

    if args.global_master:
        build_global_masters()
        return

    if not args.bbox or not args.out:
        p.error("Provide --global-master OR (--bbox and --out)")

    lon_min, lon_max, lat_min, lat_max = [float(x) for x in args.bbox.split(",")]
    w, h = [int(x) for x in args.size.lower().split("x")]
    im, proj = rasterize_map(w, h, lon_min, lon_max, lat_min, lat_max, sepia=args.sepia)
    d = ImageDraw.Draw(im)
    span_lon = lon_max - lon_min
    step = 1 if span_lon <= 10 else 5 if span_lon <= 40 else 10 if span_lon <= 150 else 30
    lons = list(range(int(math.floor(lon_min / step) * step), int(math.ceil(lon_max / step) * step) + 1, step))
    lats = list(range(int(math.floor(lat_min / step) * step), int(math.ceil(lat_max / step) * step) + 1, step))
    draw_graticule(d, w, h, proj, lons, lats, col=(162, 142, 110) if args.sepia else 86, lbl_col=(96, 74, 52) if args.sepia else 148, font_size=max(18, w // 140))
    draw_compass(d, int(w * 0.08), int(h * 0.87), max(52, w // 38), col=(110, 86, 62) if args.sepia else 135, bright=(62, 46, 32) if args.sepia else 230)

    cities = json.loads(args.cities)
    proj_coords = {}
    fm = F(MONO, max(22, w // 145))
    for name, (lon, lat) in cities.items():
        x, y = proj(lon, lat)
        proj_coords[name] = [round(x, 1), round(y, 1)]
        fill_dot = (42, 30, 20) if args.sepia else 250
        fill_txt = (42, 30, 20) if args.sepia else 242
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=fill_dot)
        d.text((x + 14, y - 14), name, font=fm, fill=fill_txt)

    im.save(args.out)
    print(f"Saved {args.out} ({w}x{h})")
    if args.coords_out:
        Path(args.coords_out).write_text(json.dumps(proj_coords, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()

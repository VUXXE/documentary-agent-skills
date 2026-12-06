#!/usr/bin/env python3
"""Fetch public-domain archival B&W stills from Destockd (FedFlix CLIP visual search)
and build a visual contact sheet for mandatory QC inspection.

Usage:
  python3 fetch_destockd.py --queries queries.json --out-dir assets_destockd --sheet qc_stills/destockd_sheet.jpg
  where queries.json is {"key_name": "descriptive visual search query", ...}
"""

import argparse
import json
import math
from pathlib import Path
import numpy as np
import requests
from PIL import Image, ImageDraw

def crop_pillarbox(im: Image.Image) -> Image.Image:
    g = np.array(im.convert("L"))
    xs = np.where(g.mean(axis=0) > 14)[0]
    ys = np.where(g.mean(axis=1) > 14)[0]
    if len(xs) > 100 and len(ys) > 100:
        return im.crop((int(xs[0]) + 6, int(ys[0]) + 4, int(xs[-1]) - 6, int(ys[-1]) - 4))
    return im

def main():
    p = argparse.ArgumentParser(description="Search and download public-domain B&W archival stills from destockd.com")
    p.add_argument("--queries", required=True, help="JSON file mapping asset_key -> CLIP visual query")
    p.add_argument("--out-dir", default="assets_destockd", help="Output directory for downloaded JPGs")
    p.add_argument("--sheet", default="destockd_contact_sheet.jpg", help="Output QC contact sheet path")
    p.add_argument("--prefer-bw", action="store_true", default=True, help="Prefer B&W archival shots")
    args = p.parse_args()

    queries = json.loads(Path(args.queries).read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {}
    thumbs = []

    for key, q in queries.items():
        r = requests.get("https://www.destockd.com/api/search", params={"q": q, "page": 1}, timeout=20)
        r.raise_for_status()
        results = r.json().get("results", [])
        bw = [x for x in results if x.get("color_type") == "bw"] if args.prefer_bw else results
        chosen = (bw or results)[0] if (bw or results) else None
        if not chosen:
            print(f"[MISS] {key}: {q}")
            continue
        url = "https://www.destockd.com" + chosen["keyframe"]
        img_r = requests.get(url, timeout=20)
        img_r.raise_for_status()
        out_path = out_dir / f"{key}.jpg"
        out_path.write_bytes(img_r.content)
        im = Image.open(out_path).convert("RGB")
        manifest[key] = {
            "file": str(out_path),
            "film": chosen["film"],
            "shot": chosen["shot"],
            "color_type": chosen.get("color_type"),
            "score": chosen.get("score"),
            "size": list(im.size),
        }
        th = crop_pillarbox(im).resize((400, 260), Image.LANCZOS)
        d = ImageDraw.Draw(th)
        d.rectangle([0, 0, 400, 28], fill=(0, 0, 0))
        d.text((8, 6), f"{key} ({chosen.get('color_type')} {chosen.get('score', 0):.2f})", fill=(255, 230, 80))
        thumbs.append(th)
        print(f"[OK] {key:16s} -> {im.size[0]}x{im.size[1]} ({chosen.get('color_type')}, {chosen.get('score', 0):.2f}) | {chosen['film']}")

    (out_dir / "destockd_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if thumbs:
        cols = min(4, len(thumbs))
        rows = math.ceil(len(thumbs) / cols)
        sheet = Image.new("RGB", (cols * 400, rows * 260), (20, 20, 20))
        for i, th in enumerate(thumbs):
            r, c = divmod(i, cols)
            sheet.paste(th, (c * 400, r * 260))
        sheet_path = Path(args.sheet)
        sheet_path.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(sheet_path, quality=90)
        print(f"Saved QC contact sheet ({len(thumbs)} stills) -> {sheet_path}")

if __name__ == "__main__":
    main()

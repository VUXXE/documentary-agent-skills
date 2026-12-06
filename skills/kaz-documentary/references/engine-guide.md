# Engine guide

## Shared Reusable Maps (`scripts/map_maker.py` & `resources/maps/`)
- Pre-rendered 8K global Natural Earth 1:50m masters live in `resources/maps/`:
  - `world_8k_master.png` (8192×4608 grayscale master for teal-tinted evidence boards)
  - `world_8k_sepia.png` (8192×4608 warm sepia master for vintage 2D inserts)
  - `ne_50m_countries.geojson` + `ne_50m_lakes.geojson` (raw public-domain vectors)
- To generate a custom region map with engraved coastal bathymetry ripples, borders, compass rose, and exact `map_coords.json` pixel locations for cities:
  ```bash
  python3 ~/.agents/skills/kaz-documentary/scripts/map_maker.py \
    --bbox -84,48,28,63 --size 4500x3000 --out assets_gen/world_map.png \
    --cities '{"LONDON":[-0.12,51.50],"MOSCOW":[37.62,55.75]}' \
    --coords-out assets_gen/map_coords.json
  ```
  Pass `--sepia` for vintage 2D silent-film maps. Load `map_coords.json` directly in `board_engine.py` / `vintage_engine.py` so every pin and red string hits exact geographic coordinates without manual guessing.

## board_engine.py
- **Coordinates:** world space is `WW×WH` (e.g., `5000×4100` or `6400×4600` for longer 6-act films). Cards store pixels at `R=1.6–2.0` per world unit.
- **Data blocks to edit per video:**
  - `IMG`: asset paths (generated v2 dossiers + auto-cropped Destockd archival B&W photos + user-supplied portraits).
  - `build_bg()`: background teal BGR `(42,40,22)` + Natural Earth map tinted dark `(38,36,18)` to light `(154,152,114)` in BGR.
  - `K`: camera keys `(t, cx, cy, zoom, rot)`. Use pairs: a short move key, then a long slow drift key. Interpolation is eased, with zoom in log space.
  - `TAGS`: `(world anchor, text, t0, screen offset)`. Anchor tags **above card top edges** (`cy - card_half_h - 40`) so tags never overlap document headers. Type on at 22 chars/s, fade at `t0+7.5`, and return for the final `NETWORK_REVEAL`.
  - `LINES`: red strings `(A, B, t0, dur)`.
  - `ELLS`: hand-drawn wobble circles `(centre, rx, ry, t0, dur)`.
  - `STROKES`: red underlines / strike-through lines `(A, B, t0, dur)`.
  - `STAMPS`: red slam stamps with back-out overshoot, camera shake, and RGB split.
  - `screen_overlays()`: year cards, closing thesis card, and glitch end title.
- **Modes:** `stills t1,t2,...` writes `board_contact_sheet.jpg`; `full START END out.mp4 [x264]` renders a frame range.
- **Frames are BGR.** Specify background colours and OpenCV overlay colours (`RED_BGR = (45, 49, 208)`) in BGR.

## Speed & GPU Optimizations (5–8× faster, identical 1080p visual quality)
1. **ROI-bounded `warpAffine` + `uint16` alpha compositing (`blend_roi_uint8`):** Transform each card's 4 corners through `card_M`, clip to `[0..W, 0..H]`, offset `M_roi`, and warp/blend only the visible bounding box in `uint16` instead of full-frame `1920×1080` float32 arrays.
2. **OpenCV native vector overlays + cached tag sprites:** Draw red circles (`cv2.polylines` with `LINE_AA`), strings (`cv2.line`, `cv2.circle`), and underlines directly in OpenCV, and cache tiny PIL-rendered BGRA typewriter tag sprites (`~400×48`) so you never do a full `1920×1080` BGR↔RGB↔PIL round-trip every frame.
3. **Fast integer vignette + grain:** Pre-multiply vignette as `uint16` (`(frame * vig_u16) >> 8`) and add pre-generated `int16` grain arrays.
4. **Skip board frames inside vintage inserts:** Never render board frames `[F0, F1)` that will be replaced by `vintage_engine.py`. Render `board_pre`, `vintage`, and `board_post` chunks directly and concat losslessly (`ffmpeg -f concat -c copy`).
5. **GPU encoding (`h264_nvenc`):** Pipe raw `bgr24` frames directly to `-c:v h264_nvenc -preset p4 -rc vbr -cq 20 -b:v 0 -pix_fmt yuv420p` across 5–6 concurrent workers (~11 fps per worker ≈ 45–60 fps aggregate on a GTX 1650 + 12-thread CPU), with automatic fallback to `libx264 -preset ultrafast` if an NVENC session cap is hit.

## vintage_engine.py
- `F0, F1` (`T0, T1`): frame-aligned insert range.
- **Cache the `on-twos` (12 fps) graded base frame:** Since `tq = math.floor(t * 12) / 12.0` only changes every 2.5 frames at 30 fps, cache `last_tq -> graded_bgr` and only apply per-frame flicker, scratches, dust, gate weave, and iris wipes in fast integer OpenCV (`film_fast`). Gives a 2.5–4× speedup with identical output.
- Use real Natural Earth sepia maps (`map_maker.py --sepia`) for map beats so coastlines and city routes look authentic.
- Supports `stills t1,t2,...`, `chunk START END out.mp4 [x264]`, and `full` modes so long vintage inserts can also split across parallel GPU workers.

## Performance & File Size
- Optimized 1080p board/vintage frames run at ~0.08–0.10 s/frame per core (~10–12 fps/worker). A full 13–15 minute documentary (~24,750 frames) finishes in ~12–17 minutes across 6 NVENC workers.
- Always cap shareable bitrate in `mix_and_mux.sh` (`-cq 29 -b:v 3500k -maxrate 5500k -bufsize 10M`) — film grain inflates unconstrained `-cq 20–24` to ~15 Mbps (~1.5 GB for 14 min), whereas capped VBR delivers crisp 1080p at ~35 MB/min (~480 MB for 14 min).

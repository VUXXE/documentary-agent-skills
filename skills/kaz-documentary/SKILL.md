---
name: kaz-documentary
description: This skill should be used when the user asks to "make a Kaz documentary", "make a documentary video", "make an evidence-board video", "animate this history script", "turn my voiceover into a documentary", "add a vintage 2D animation part", "make a silent-film style section", "make a documentary thumbnail", "make a YouTube thumbnail for this documentary", or wants a narrated explainer with archival photos, maps, red annotations, typed labels and one continuous camera rendered to MP4.
---

# Kaz Documentary

Build narrated documentary videos in code, in the Kaz evidence-board style. Optionally cut in vintage 2D silent-film sections for key moments. Render to MP4 with the voiceover, music bed and SFX.

Bundled scripts are in this skill's `scripts/` directory (e.g. `~/.agents/skills/kaz-documentary/scripts/` or `~/.gemini/config/skills/kaz-documentary/scripts/`):

| Script | Role |
|---|---|
| `gemini_tts.py` | Word-budget batched Gemini TTS voiceover generator (`gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts`) with RPM pacing, `MAX_TOKENS` guard, caching, and ffmpeg stitching to `full_narration.wav` + `full_narration.mp3` + `manifest.json`. |
| `whisper_align.py` | Exact word-level timestamp extractor using `faster-whisper` (`tiny.en`/`small.en`, CPU `int8`, direct 16kHz NumPy resampling that bypasses PyAV & CUDA mismatches). |
| `map_maker.py` | Reusable Natural Earth 1:50m vintage cartography engine. Uses shared 8K global masters in `resources/maps/` (`world_8k_master.png`, `world_8k_sepia.png`) or renders any custom region bbox with engraved coastal bathymetry ripples, borders, compass rose, and exact `map_coords.json` city pixels. |
| `fetch_destockd.py` | CLIP visual search client for `https://www.destockd.com/api/search` (41,000+ public-domain FedFlix government archival B&W film stills) with pillarbox auto-crop and QC contact sheet generation. |
| `board_engine.py` | Evidence-board renderer: one world surface, a camera with keyframes, pinned cards, tags, strings, circles, stamps, year card, thesis card, end title, grain and vignette. |
| `vintage_engine.py` | Vintage 2D silent-film renderer: sepia street/region map, side-view street/action scene, ornate intertitle cards, boiling lines on twos, grain, scratches, flicker, gate weave and iris wipes. |
| `align_timing.py` | Fallback silence-based sentence estimator for when Whisper is unavailable. |
| `sound_bed.py` | Synthesizes a drone, pulse and SFX from a cue JSON. No downloads. |
| `splice.sh` | Replaces a frame range of the board video with a vintage insert. |
| `mix_and_mux.sh` | Ducks the bed under the voice, normalizes to -14 LUFS and outputs a compact shareable MP4 (auto-uses NVIDIA `h264_nvenc` with VBR bitrate cap when GPU is present, else `libx264`). |
| `thumbnail_maker.py` | Generates high-CTR `1280×720` YouTube thumbnails (`hero`, `ring`, `dossier` layouts) and matching `2560×1440` YouTube channel banners (`banner` layout, strict `1546×423` safe zone) using the shared 8K map, archival portraits, distressed stamps, red pushpins/strings, and channel logo (`resources/brand/utc_logo.jpg` or `--logo`). |

Both engines are worked examples from a real project (Sarajevo 1914). For each new video, copy them into a project folder and edit the data blocks: asset paths, card layout, camera keys, tags, lines, ellipses, overlay times and scene drawings. Keep the rendering machinery (plus the ROI/OpenCV/NVENC speed optimizations in `references/engine-guide.md`) intact.

Read `references/style-guide.md` before planning shots. Read `references/engine-guide.md` before editing an engine.

## Workflow

0. **Channel Voice, Script & Packaging Gate (`voice.md` + `yt-script` + `yt-package`).**
   - Always read `~/.claude/youtube/voice.md` first (channel tone, banned hype words, format, and historical-accuracy rules).
   - If writing a new script or cold-open hook, use `~/.agents/skills/yt-script/hooks.json` (21 hook formulas) and score 5 hook candidates with `python3 ~/.agents/skills/yt-script/hookscore.py` before recording/synthesizing audio. **Never start a cold-open hook with a year or date** (e.g., *"In 1943…"*); lead straight with the paradox, contradiction, or concrete artifact.
   - Pair the video title and thumbnail text as ONE unit and lint with `python3 ~/.agents/skills/yt-package/title.py --title "..." --thumb "..."` (target `≤ 40` chars mobile-safe / `≤ 60` desktop, zero repeated words between title and thumbnail, concrete number/name).
1. **Intake.** Collect the voiceover (or script), any user-supplied archival photos, aspect ratio (16:9 by default), resolution (1080p by default), and which moments should become vintage 2D sections. Use the defaults when unstated and say so.
2. **Voiceover (when given a script without audio).** Load the `gemini-tts` skill and run bundled `scripts/gemini_tts.py` (default model `gemini-3.8-flash-tts`, default documentary voice `Charon`; alternatives: `Orus`, `Sadaltager`, `Algenib`, `Schedar`).
   - **Anti-rate-limit rules (mandatory):** Free Tier limits `gemini-3.8-flash-tts` to **10 requests/day per model** and ~3 RPM; each request holds up to 16,384 audio output tokens (~10.9 min hard cap). **Never send 1 paragraph per request or run parallel workers.** Use word-budget chunking (`--max-words 1000`, ~7–8 min per request) sequentially with `--delay 18`, so scripts ≤ 1,000 words finish in **1 request** and a full ~14-minute documentary takes **only 2 requests** with zero `429` errors or `MAX_TOKENS` truncation.
   - **Delivery formatting:** Keep `text` strictly verbatim; pass tone/accent via `speechMetadata.style` and convert bracketed cues (`[sighs]` → `<sigh>`, `[exhales sharply]` → `<breath> <short pause>`, `[thoughtful]` / `[whisper]` → `speechMetadata.style`).
   - **Caching & quota fallback:** Completed parts are cached automatically. Daily quota (`PerDay`) errors fail fast; if `gemini-3.8-flash-tts` hits its daily cap, switch to `--model gemini-3.8-flash-lite-tts` (separate per-model daily quota, same voices) or use another API key. Never hardcode or print API keys (`--api-key-file` or `GEMINI_API_KEY` env var only).
3. **Assets & Maps.**
   - **Real people rule:** Photos of named real people must come from the user. Never download photos of real people from the web. When the user supplies portraits, apply top-weighted smart cropping (`y0 = (ih - nh) * 0.22`) so heads and eyes are never clipped.
   - **Public-domain archival B&W footage stills (`destockd.com`):** For atmospheric historical scenes and objects (war rooms, crowds, codebreakers, buildings, ships, press flashbulbs, documents), run `scripts/fetch_destockd.py` against `https://www.destockd.com/api/search`, visually inspect `destockd_contact_sheet.jpg`, drop any off-topic frames, and auto-crop 4:3 black pillarbox bars before pinning.
   - **High-craft generated documents:** Give every dossier/newspaper/cable tri-fold paper creases, subtle coffee/age rings, metal staples, and embedded B&W archival stills. Never recreate a real outlet's logo or masthead; use a generic masthead (e.g. *The London Chronicle*, *The Daily Dispatch*).
   - **Real cartography (`map_maker.py`):** Never draw crude polygons for continents. Use the bundled Natural Earth 1:50m `scripts/map_maker.py` and `resources/maps/world_8k_master.png` / `world_8k_sepia.png` to generate crisp engraved maps (with coastal bathymetry ripples, country borders, compass rose, and exact `map_coords.json` pixel coordinates) for both the main board and any Act IV vintage maps.
4. **Timing.** Run `scripts/whisper_align.py` via `uv run --python 3.12 --with faster-whisper --with soundfile --with scipy` on `full_narration.wav` to get exact word-level timestamps in `whisper_timing.json`. Only fall back to `align_timing.py` if Whisper cannot download.
5. **Shot list.** One beat per sentence/section synced to exact Whisper trigger words. Give time range, beat recipe (`style-guide §2`), assets, trigger word, and camera move. Mark vintage-2D beats.
6. **Build the board.** Copy/adapt `board_engine.py` with the speed optimizations from `references/engine-guide.md` (ROI-bounded `warpAffine` + `uint16` blend, OpenCV native vector overlays, cached tag sprites, and `h264_nvenc` GPU encoding). Anchor typewriter tags cleanly **outside/above** card top borders so they never overlap document headings. Render stills (`python3 board_engine.py stills ...`), tile into a contact sheet, and inspect visually to fix any circle/tag alignment before full render.
7. **Build vintage inserts.** Copy/adapt `vintage_engine.py`, set frame-aligned `F0`/`F1`, use real Natural Earth sepia maps from `map_maker.py`, cache the `on-twos` (12 fps) graded base frame per `tq` for 2.5x speedup, and verify stills on a contact sheet.
8. **Render (GPU-accelerated, no subagents).** Do not spawn slow subagents for orchestration. Skip board frames inside `[F0, F1)` completely — render `board_pre`, `vintage`, and `board_post` chunks in parallel (5–6 concurrent workers with `h264_nvenc` and automatic `libx264` fallback), then concatenate all chunks losslessly (`-c copy`) into `master_video.mp4`.
9. **Sound.** Write `cues.json` synced to camera moves, typewriter tags, stamp/card thuds, red-circle scratches, tension peaks, and vintage `film`/`engine` ranges. Run `sound_bed.py` (can run in parallel with video chunks), then `mix_and_mux.sh` for `-14 LUFS` loudnorm, voice ducking, and compact GPU shareable H.264 output.
10. **10-Second Cold-Open Hook & Final QC.**
    - Never open a YouTube documentary with 20 seconds of a single slow card. If the main script opens slowly, build a tight **10–12s Cold-Open Hook** (`hook_10s.mp4`) using the punchiest voiceover lines (or a dedicated scored hook), rapid evidence-board visual payoff (red circle whip, RGB-split crimson stamp slam, rapid subject fan, and brief channel ident sting), loudness-normalized to `-14 LUFS` at the exact stream spec (`1920×1080`, `30 fps`, `h264 High`, matching timescale & audio sample rate), and prepend losslessly via `ffmpeg -f concat -c copy`.
    - Extract frames from the **final rendered MP4** around the hook, every insert boundary, and key marks into a contact sheet and inspect visually. Verify marks land on their spoken words, no text overlaps bright card paper, no glyph boxes exist, and clean up intermediate chunks (`render_parts/`, `master_video.mp4`).
11. **YouTube Thumbnails, Channel Art & Upload Pack (`thumbnail_maker.py` + `yt-package` + `yt-chapters` + `yt-seo`).**
    - Generate 2–3 high-CTR `1280×720` PNG thumbnails (`hero`, `ring`, `dossier`) and optional `2560×1440` channel banner via `scripts/thumbnail_maker.py` (uses `resources/brand/utc_logo.jpg` by default, or `--logo <path>` / `--logo none`), keeping connecting red strings **behind** hero cards, bottom-right clear for YouTube's duration badge, and banner copy strictly inside the `1546×423` safe zone. Visually inspect every PNG.
    - Lint every title + thumbnail pairing with `python3 ~/.agents/skills/yt-package/title.py --title "..." --thumb "..."` until zero duplicate-word warnings remain.
    - Generate & validate chapters against YouTube's rules (`00:00` start, ≥ 3 chapters, ≥ 10s each, shifted by any prepended hook duration) with `python3 ~/.agents/skills/yt-chapters/chapters.py <transcript>`.
    - Deliver the complete upload pack following `~/.agents/skills/yt-seo/SKILL.md`: linted title/thumbnail pairings, copy-paste description (2-line search hook above the fold + chapters + 3 hashtags), ≤ 15 disambiguation tags, and optional Shorts cut candidates (`~/.agents/skills/yt-shorts/SKILL.md`). Post-publish, analyze Studio exports with `~/.agents/skills/yt-retention/retention.py` and niche outliers with `~/.agents/skills/yt-viral/swipe.py`.

## Rules

- Keep one continuous camera with no hard cuts, except planned world changes (iris wipes into and out of vintage inserts, a glitch into the end title).
- Use red only for meaning: circles, strings, stamps, key labels and the end title.
- Keep violence non-graphic: flash, smoke and an intertitle, never blood or wounds.
- Keep the file small: shareable encodes capped around 3.5–5.5 Mbps (`h264_nvenc -cq 29 -b:v 3500k -maxrate 5500k` or `libx264 -crf 24`). Film grain inflates unconstrained VBR bitrates.
- Never use slow subagents for asset/render work when direct scripts + `destockd.com` + `map_maker.py` run in seconds.

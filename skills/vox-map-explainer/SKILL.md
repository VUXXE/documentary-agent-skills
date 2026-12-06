---
name: vox-map-explainer
description: This skill should be used when the user asks to "make a Vox-style map explainer", "make a Vox map video", "make an engraved paper map video", "animate a map explainer", "make a paper collage map documentary", or wants a 1920x1080 light-paper engraved map video with yellow paint sweeps, halftone scissor cut-outs, felt-marker ink, ransom-note letters, and a continuous camera flying across one map.
---

# Vox-Style Engraved Map Explainer

Build a `1920×1080` Vox-style map explainer video in Python. The entire video lives on **ONE engraved paper map** (`7200 px` wide), and a continuous camera flies across it as the story unfolds. Collage pieces are pinned to real places: black-and-white halftone cut-outs, yellow paint sweeps, felt-marker ink, paper tags, and ransom-note letters.

Bundled assets and reusable engine helpers live in this skill's directory (`~/.agents/skills/vox-map-explainer/`):
- `scripts/vox_primitives.py` — Complete reusable rendering & audio primitives (4-mip engraved map builder, Chaikin coast smoothing, halftone scissor-edge cut-outs, felt-marker + dry-crayon ink with `max()` merge, ransom letters, typewriter title cards, paper boil on twos, faster-whisper + silencedetect timing aligner, and procedural SFX synthesizer).
- `resources/fonts/` — Bundled Google Fonts (`LibreCaslonText-Regular/Bold/Italic`, `PermanentMarker-Regular`, `SpecialElite-Regular`, `Anton-Regular`).

---

## 1. Intake, Voice & Approval Gate (Always Start Here)

0. **Read channel voice & packaging tools:** Load `~/.claude/youtube/voice.md` if present. When writing a script or packaging for YouTube, score opening lines with `python3 ~/.agents/skills/yt-script/hookscore.py` (from `~/.agents/skills/yt-script/hooks.json`) and lint title + thumbnail pairings with `python3 ~/.agents/skills/yt-package/title.py --title "..." --thumb "..."` (`≤ 40` mobile / `≤ 60` desktop, zero repeated words).
1. **Ask the user for:**
   - Their voiceover (`mp3` or `wav`) and its **exact script** pasted as text.
   - Whether they have an **SFX pack** to upload (otherwise synthesize the full foley suite).
2. **If the user does not have a voiceover yet:**
   - Pitch **3 map stories** (e.g. a war, a voyage, a trade route, or how a country was made), each with **one surprising true fact**.
   - Once they pick one, write a tight **25–35 second script** for them to record — **one short sentence per beat** (or optionally generate via `~/.agents/skills/gemini-tts/scripts/gemini_tts.py` if the user asks).
3. **Before rendering anything:**
   - Present the full **beat list** (cue words, visuals, pinned coordinates, end frames) and the **camera plan** `(frame, lon, lat, zoom)` for approval.
4. **Before the full render:**
   - Render and visually inspect a **10–12 frame contact sheet** (`qc_contact_sheet.jpg`). Fix any overlaps, empty stretches, text clipped off-frame (especially when a pinned note is viewed at both wide and zoomed-in cameras), and blank map edges before starting the full render.
5. **YouTube Delivery Pack (at delivery):**
   - Pair with a linted title + thumbnail (`~/.agents/skills/yt-package/title.py`), validated chapters if > 2 min (`~/.agents/skills/yt-chapters/chapters.py`), search-first description + ≤ 15 tags (`~/.agents/skills/yt-seo/SKILL.md`), and optional Shorts cut recommendations (`~/.agents/skills/yt-shorts/SKILL.md`).

---

## 2. Art Direction & Hard Rules

### Palette (Strict — Zero Exceptions)
| Role | Hex | RGB |
|---|---|---|
| Paper Board | `#EFEBE3` | `(239, 235, 227)` |
| Ink | `#1D1C20` | `(29, 28, 32)` |
| Single Accent Yellow | `#EDBD2E` | `(237, 189, 46)` |
| Beige Sheets | `#F1EDE4` | `(241, 237, 228)` |

- **No other colours, ever.** Never use a dark background.

### Engraved Map Spec
- **Projection:** Equirectangular with longitude scaled by `cos(mid_latitude)`, `7200 px` wide. Draw coastlines as hand-written lon/lat vertices (or Natural Earth polygons with closing corners pushed off-canvas) smoothed with **3 Chaikin passes**. Always disclose that coastlines are approximations, while **every date, number, and place must be 100% real**.
- **Safety margin:** Draw the map at least **`25°` beyond any shot** so city/coastal zooms never show blank board past the map edge.
- **Mipmap pyramid:** Build **4 mip levels** (`cv2.INTER_AREA`) and pick `level = floor(log2(1 / zoom) + 0.15)` each frame so hatching never shimmers.
- **Sea:** 4 coast-parallel contour lines at **`8 / 19 / 32 / 48 px`** from the shore, then wavy horizontal lines every **`22 px`**.
- **Land:** Diagonal hatch every **`22 px`**. The featured region gets a **cross-hatch every `13 px`**.
- **Lines:** Coastline `6 px`. Borders `4 px` dashed (`22 on, 18 off`). Dotted graticule every `10°`. One compass rose in open sea.
- **Baked labels:** Engraved place names in letter-spaced **Libre Caslon** (*italic* for oceans). **No other text is baked into the map.**
- **Featured region highlight:** Painted `#EDBD2E` yellow, **multiplied at 90%** so the cross-hatching shows through, revealed with a **south → north sweep over 16 frames** on the word that names it.

### Animation & Paper Physics
- **Everything animates on twos** (15 unique poses/sec inside a 30 fps output).
- **Paper boil:** Every paper piece boils `±1.5 px` and `±0.4°` every **8 frames**.
- **Arrival:** Pieces arrive with a **slap** (`scale 1.1 → 0.98 → 1.0`, on twos) — **never a fade**.
- **No static frames:** Every frame has motion (boil, camera drift, ink reveal, typing, or mover travel).

### Text Only on Paper
- **Title card:** Top-left, beige `#F1EDE4`, `560 px` wide (height auto-sized from line count!), rotated `−1.2°`, with a small yellow `"FIG. 0N"` tag. Serif lines (**Libre Caslon**, `68 px`) type on at **`1` letter per frame**.
- **Notes:** **Permanent Marker**, `58–84 px`, **lower-case**, written on at **`1.3` letters per frame**.
- **Tags:** **Special Elite**, `22–26 px`, letter-spaced, on small yellow paper strips.
- **Ransom letters:** One cut-paper letter slapped down every **`3–4` frames**, cycling **Libre Caslon Bold**, **Anton**, and **Special Elite** across ink `#1D1C20`, beige `#F1EDE4`, and yellow `#EDBD2E` squares.

### Hard Bans
- Any colour outside the 4-colour palette.
- Photos of real people (or real person likenesses — draw generic code-generated characters: a king, a colonist, a sailor, a courier).
- Logos, burned-in subtitles, glassy UI cards, static frames where nothing moves, and any invented fact.

---

## 3. Narrative & Camera Structure

- **Length:** Driven by the voiceover, plus a **`1.3 s` hold** after the last word.
- **Beat rule:** One sentence = one beat. Each beat starts **6 frames before** its first word. Voice starts at **frame 4**. Every cue is `"word ± frames"`, with repeated words addressed by occurrence number.
- **Camera:** Keyframes `(frame, lon, lat, zoom)`, eased with `smoothstep`, zoom interpolated in **log space**, stepped on twos. One move every 1–3 sentences (`16–26` frames long). Camera strictly clamped inside map bounds.

### Standard 8-Beat Story Arc
1. **`0 s` — Home Region (`zoom ~0.6`):** Featured region paints yellow (S→N, 16 frames) on its name; a ransom-note number slaps onto it.
2. **Pull Out WIDE (`~0.32`):** Both sides of the story fit in frame; a dashed ink arc connects them with a distance tag; the far party appears as a halftone cut-out pinned to its capital, circled in ink.
3. **Causes Across the Map:** Ink arrows draw across the map, one per clause, each with a dated yellow tag; a cut-out prop travels along the last arrow's spline (`smoothstep`, `±4°` wobble) and lands.
4. **Zoom to Event City (`~1.35`):** Date appears on the top-left title card; cut-out pieces drop in one by one with ink splash marks; the big true number slaps in as ransom letters with a yellow tag beneath it.
5. **Reaction / Joke Beat (same spot):** A generic cut-out character slaps in with a Permanent Marker lower-case note and an ink circle.
6. **Next City (`~1.15`):** Dated tag + engraved cream document cut-out (no halftone); on the action verb, pull **WIDE** and fly the document along a dashed trail to the other side.
7. **Consequence Back on Region (`~0.7`):** An ink **`X`** (`20 px` strokes over 6 frames) per event, in date order, each paired with a `"PLACE YEAR"` yellow tag.
8. **Final Pull Out WIDE:** Payoff name slaps in as ransom letters over the region; the losing side's cut-out swaps to its sad version with a marker note; a bottom-centre beige sheet slaps in with a bold Caslon line and a ransom payoff word underlined with a **`26–34 px` yellow highlighter** (multiplied). Hold `1.3 s` to the end.

---

## 4. Technical Build Spec (`scripts/vox_primitives.py`)

1. **Dependencies:** Python, `numpy`, `cv2`, `PIL`, `scipy`, `ffmpeg`. Fonts bundled in `resources/fonts/` (fetched from `github.com/google/fonts`). Always report anything newly installed.
2. **Timing (`align_words`):**
   - Try `faster-whisper` word timestamps first (via `uv run --python 3.12 --with faster-whisper --with soundfile --with scipy` using CPU `int8` + 16 kHz NumPy resample).
   - Fallback if model download is blocked: `ffmpeg silencedetect (-35 dB, 0.15 s)` to extract speech spans → map each span to script words → distribute word timestamps proportionally by syllable count.
3. **Collage Pieces (100% Drawn in Code):**
   - Grayscale shapes with soft shading for generic characters, props, and documents.
   - **Halftone:** `5 px` dot screen at `45°`, mixed at `34%`, contrast `1.25`, plus subtle grain.
   - **Scissor Edge & Shadow:** `7 px` white scissor edge with noisy wobble + drop shadow offset `(5, 7) px`, blurred `6 px`, at `32%` opacity.
   - **Documents:** Engraved line art on cream paper `#F1EDE4` with **no halftone**.
   - **Pinning:** Pin to `(lon, lat) + (dx_px, dy_px)` keeping **constant screen size** across zoom changes.
4. **Ink Layer:**
   - Project lon/lat control points to screen coordinates every frame so stroke weight stays **`5–6 px`** at every zoom.
   - **Felt marker:** Circle stamps every `1.6 px` with `±15%` width wobble and tapered ends, merged via **`np.maximum()`** (never overwritten!) with a dry-crayon pass (`0.32` width, `35%` dropouts).
   - **Boil:** 3 jitter seeds cycled every `8` frames.
   - **Reveal:** Draw along path over `8–15` frames. Arrowheads `26 px` at `±0.48 rad`. Dashes `27 on, 19 off`. Ink `X`: two `20 px` strokes over `6` frames. Highlighter: `26–34 px` yellow, multiplied.
5. **Paper Finish Overlay:** Multiply a composite paper texture (cloud noise, fibres, creases, grain, soft vignette) over every frame + dust specks swapped every `8` frames.
6. **Render:** Draw frames at `30 fps` across parallel CPU workers piping raw RGB to `ffmpeg` (`libx264 -crf 16 -pix_fmt yuv420p`), then concat segments losslessly (`-c copy`).
7. **Sound:** Use user's SFX pack if provided; else synthesize via `build_vox_sfx`: paper slap, marker scratch, typewriter ticks, yellow scribble, soft whoosh. Merge same-type hits within `3` frames, set SFX at `~0.32×` voice peak, peak-normalize final mix to `-0.3 dB`, mux as AAC `192k`.

---

## 5. Critical Gotchas Checklist

- **Closing map polygons:** Push closing land-polygon corners **off the canvas** before Chaikin smoothing, or smoothing rounds map-edge corners into fake coastlines.
- **25° map margin:** Extend map geometry ≥ `25°` past every camera view so zoomed coastal shots never expose blank board.
- **Pixel spacing at city zoom:** At city zoom (`~1.35`), `0.2°` is only `~16 px` — always space nearby pieces with **pixel offsets**, not degree offsets.
- **Mandatory end frames:** Give **every element an explicit end frame** so tags and notes from Beat N never linger and collide with Beat N+1.
- **Two-camera note check:** Inspect every pinned note at **both** its wide and zoomed-in camera frames so it never clips off-screen.
- **Never overwrite marker with crayon:** Always combine felt-marker and dry-crayon masks with `np.maximum()` — overwriting makes ink and yellow go see-through.
- **Dynamic title card height:** Always compute the top-left beige title card's height from its line count.
- **Honesty & likeness:** State that hand-plotted coastlines are approximations; verify every real date, number, and place; never draw a real person's likeness.

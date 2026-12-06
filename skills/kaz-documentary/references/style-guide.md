# Kaz Documentary style guide

Distilled from four reference edits: a map evidence-board film, a news-on-paper piece, a scrapbook dossier and a crime-scene board. The vintage 2D layer was added afterwards.

## 1. Grammar (always)
- **One continuous camera** over one big world surface. Pushes, pulls, pans and slight tilts; no hard cuts.
- **Shallow 3D cards:** rotated ±2–8°, soft drop shadow, cream paper border.
- **One accent colour (red #d0312d).** Use it for circles, underlines, strings, pins, stamps and key labels, and for nothing else.
- **Marks synced to the voiceover:** a circle or underline draws on the spoken word in 8–15 frames, with a hand-drawn wobble.
- **Two typefaces:** a typewriter mono for labels and the "old idea", a bold serif for years, names and the thesis.
- **Texture:** grain, vignette, slight flicker.

## 2. Beat recipes
REVEAL_PHOTO (slide in, back-out settle, slow push) · DOC_FOCUS (whip to a document, circle the key phrase) · YEAR_CARD (dim, warm flash, serif year rolls between rules) · NAME_TAG (black-tape mono label types on, red leader line to a pin) · CONNECT (red string draws A→B) · STAMP (FAILED/DENIED slams on with overshoot, shake and RGB split; one or two per video) · HIGHLIGHT_LINE (red brush swipes words) · THESIS (mono line, red strike, serif answer, red full stop) · NETWORK_REVEAL (pull out to every item) · COUNTER · TITLE_GLITCH (red serif title, glitch slices, fade to black).

Pacing: holds of 3–5 seconds early on, faster toward the climax. Tags fade about 7 seconds after appearing, then all of them return for the network reveal.

## 3. Surfaces
| Surface | Look | Use |
|---|---|---|
| Map Board | Dark teal, tinted map, pins and strings | Events across places |
| Paper Press | Cream grid paper, highlighter, cut-outs | News and politics |
| Scrapbook Dossier | Charcoal, polaroids, masking tape, typewriter | Biographies |
| Chalk Case Board | Green-black top-down, white tape, chalk notes | Crime and conspiracies |
| Digital Coda | Black, counters, particles | The modern turn |

## 4. Vintage 2D inserts (silent-film)
Use for the dramatic action beat (an attack, a chase, a turning point) where no photo exists.
- **Palette:** sepia paper (226,208,172), ink (52,38,26); red only for the route, target circles, the subject label and the intertitle accents.
- **Animate on twos** (12 fps steps) with boiling lines (re-jitter outlines each step). Switch to full 30 fps only for the impact moment.
- **Film treatment:** sepia grade, grain σ≈13, flicker ±7%, 0–2 vertical scratches, dust specks, gate-weave jitter and a heavy vignette.
- **Structure:** iris in → schematic map with the red dashed route and the event circled → iris → side-view scene with flat silhouettes, the subject stepping out of the crowd and a white flash with a frame jump on impact, then smoke → **intertitle card** (black, double border, red corner dots, serif text) → iris out to the board.
- **Sound:** projector clatter at 24/s, hiss, an engine putter, board SFX halved.
- Keep it non-graphic.

## 5. Tokens & Archival Craft
- Teal background BGR `(42,40,22)`; map tint dark `(38,36,18)` to light `(154,152,114)` in BGR; cream `(234,227,210)`; red `(208,49,45)` RGB / `(45,49,208)` BGR.
- Fonts: `FreeMonoBold` for mono, `Caladea-Bold` for serif (check that glyphs render; GFS Baskerville has no Latin capitals).
- **Archival document realism:** Add subtle tri-fold paper creases, paper fiber micro-streaks, light edge vignette, occasional coffee/water rings, metallic corner staples, and embedded B&W archival photographs (auto-cropped to remove 4:3 pillarboxes; top-weighted portrait crops so heads/eyes are never clipped).
- **Tag hygiene:** Place typewriter `TAGS` cleanly outside/above card top borders so labels never obscure card headlines.

## 6. YouTube Thumbnails & Channel Branding (`thumbnail_maker.py`)
- **Canvas & safe zones:** Thumbnails are `1280×720` PNG (always keep the **bottom-right corner clear** for YouTube's duration timestamp badge). Channel banners are `2560×1440` PNG with logo, channel name, crimson underline, and tagline strictly inside YouTube's **`1546×423` center safe zone** (`x: 507..2053`, `y: 508..931`), framed outside by archival polaroids and red strings for desktop/TV.
- **Channel palette (Under The Cover / Kaz retro espionage):** Matte charcoal-teal `#1c292b` (`(28,41,43)`), engraved map highlight `(76,98,96)`, aged cream manila `#efe7d2` (`(239,231,210)`), distressed crimson `#ce2c26` (`(206,44,38)`).
- **3 Proven Thumbnail Archetypes:**
  1. `hero` — Single dramatic archival portrait on the right with a single crisp red pushpin (connect any background strings **behind** the hero card so strings never cross the face), left dark gradient scrim, 2–3 giant serif words (`HE RAN / MI6.` with crimson period), and a tilted distressed crimson rubber stamp (`SOVIET SPY`).
  2. `ring` — 3–5 archival polaroids fanned across the lower half linked by taut crimson strings to a central pin, dark top scrim, giant top-left serif hook + angled crimson stamp.
  3. `dossier` — Noir split with a moody B&W/map left backdrop, giant serif top line + solid crimson highlight bar (`UNDETECTED.`), and a tilted manila dossier on the right with the hero portrait circled by a smooth organic single grease-pencil loop (`0.022·sin(2θ) + 0.012·cos(3θ)`).
- **Typography & CTR rules:** Keep headline text to 2–4 giant words readable on a tiny mobile feed, never repeat the full YouTube title verbatim, always use top-weighted portrait crops (`y0 = (ih - nh) * 0.20`), and visually inspect every rendered thumbnail before delivery.

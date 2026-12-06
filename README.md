# Documentary Agent Skills

End-to-end AI coding agent skills for producing narrated archival documentaries, Vox-style engraved paper-map explainers, Gemini TTS voiceovers, YouTube thumbnails/banners, vertical Shorts, and YouTube growth packaging.

Works with **Antigravity / Gemini**, **Claude Code**, **Codex**, and any agent that reads `SKILL.md` directories.

---

## Included Skills (14 Total)

### Core Production Skills
| Skill | What it builds |
|---|---|
| [`kaz-documentary`](skills/kaz-documentary/SKILL.md) | 1080p **Kaz evidence-board documentaries** in Python: 8K Natural Earth engraved maps, Destockd public-domain archival B&W stills, top-weighted portrait dossiers, red strings/circles/stamps, optional sepia silent-film 2D inserts, 10s cold-open hooks, procedural SFX + `-14 LUFS` audio mix, GPU NVENC rendering, and `1280×720` thumbnails + `2560×1440` YouTube banners (`scripts/thumbnail_maker.py`). |
| [`vox-map-explainer`](skills/vox-map-explainer/SKILL.md) | 1080p **Vox-style engraved paper-map explainers** (`#EFEBE3` paper, `#1D1C20` ink, `#EDBD2E` yellow sweep, `#F1EDE4` beige sheets): 4-mip engraved map, Chaikin coastlines, halftone scissor cut-outs, felt-marker + dry-crayon ink, ransom-note letters, animation on twos, bundled Google Fonts, and synthesized foley (`scripts/vox_primitives.py`). |
| [`gemini-tts`](skills/gemini-tts/SKILL.md) | Word-budget batched **Gemini TTS voiceover generator** (`gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts`) with Free Tier RPM pacing, `MAX_TOKENS` guard, caching, and seamless FFmpeg stitching. |

### YouTube Creator & Growth Suite *(MIT — adapted from [jakeschincariol/youtube-agent-skill](https://github.com/jakeschincariol/youtube-agent-skill))*
| Skill | Purpose |
|---|---|
| [`yt-script`](skills/yt-script/SKILL.md) | 5 hooks off 21 formulas scored via `hookscore.py` + beat-by-beat spoken script |
| [`yt-package`](skills/yt-package/SKILL.md) | Lints title + thumbnail as one pairing (`title.py`: mobile 40-char cut, desktop 60-char cut, duplicate words) |
| [`yt-chapters`](skills/yt-chapters/SKILL.md) | Extracts YouTube-validated chapter timestamps (`chapters.py`) |
| [`yt-seo`](skills/yt-seo/SKILL.md) | Search-first description, 3 target queries, and disambiguation tags |
| [`yt-shorts`](skills/yt-shorts/SKILL.md) | Picks self-contained 20–55s Shorts from a long video with new opening hooks & loop points |
| [`yt-edit`](skills/yt-edit/SKILL.md) | Transcript → Edit Decision List (`deadair.py`: dead air, filler, retakes) |
| [`yt-retention`](skills/yt-retention/SKILL.md) | Reads YouTube Studio `retention.csv` (`retention.py`: hook leak, cliffs, slide) |
| [`yt-viral`](skills/yt-viral/SKILL.md) | Ranks niche outliers by multiple over each channel's own median (`swipe.py`) |
| [`yt-plan`](skills/yt-plan/SKILL.md) | Weekly upload schedule fitting your available hours |
| [`yt-comment`](skills/yt-comment/SKILL.md) | Triages comments and drafts replies in your channel voice |
| [`yt-audit`](skills/yt-audit/SKILL.md) | Full-channel audit ending in one high-leverage fix |

Both `kaz-documentary` and `vox-map-explainer` integrate directly with the `yt-*` suite and `~/.claude/youtube/voice.md`.

---

## Quick Install

```bash
git clone https://github.com/VUXXE/documentary-agent-skills.git
cd documentary-agent-skills
./install.sh
```

### Build the Reusable 8K Engraved World Maps (One-Time, ~15s)
To keep the repository lightweight (~5 MB), the Natural Earth 1:50m GeoJSON data is included while the 62 MB pre-rendered 8K PNG masters are generated locally:

```bash
python3 ~/.agents/skills/kaz-documentary/scripts/map_maker.py --global-master
```

This renders both `world_8k_master.png` (grayscale board) and `world_8k_sepia.png` (vintage 2D sepia) into `~/.agents/skills/kaz-documentary/resources/maps/`.

### Customize Your Channel Voice & Logo
1. Edit `~/.claude/youtube/voice.md` (created from `templates/voice.template.md` by `install.sh`).
2. Pass your channel logo to `thumbnail_maker.py --logo /path/to/logo.jpg` (or place it at `~/.agents/skills/kaz-documentary/resources/brand/utc_logo.jpg` as a default).
3. For `gemini-tts`, export `GEMINI_API_KEY` (never commit keys to git).

---

## Requirements

- **Python 3.10+** with `numpy`, `opencv-python`, `pillow`, `scipy`
- **FFmpeg** (with `h264_nvenc` optional for GPU acceleration; auto-falls back to `libx264`)
- **Optional:** [`uv`](https://github.com/astral-sh/uv) for isolated `faster-whisper` word-level timestamp alignment

---

## Usage

Once installed, simply prompt your coding agent with one of the main skills:

- **Evidence-board documentary:** *"Use `kaz-documentary` to make a documentary about [topic]. Start with `yt-script` hooks and `yt-package` title linting."*
- **Vox-style paper map explainer:** *"Use `vox-map-explainer` to make a map video about [topic] (or pitch 3 map stories first)."*
- **Standalone Shorts repurposing:** *"Use `yt-shorts` to cut 5 vertical Shorts from my documentary."*

---

## Credits & License

- MIT License — see [LICENSE](LICENSE).
- The `yt-*` skills and `templates/voice.template.md` are from [jakeschincariol/youtube-agent-skill](https://github.com/jakeschincariol/youtube-agent-skill) (MIT License).
- Bundled map vectors are public-domain [Natural Earth](https://www.naturalearthdata.com/) 1:50m cultural/physical datasets.
- Bundled Vox fonts (`Libre Caslon Text`, `Permanent Marker`, `Special Elite`, `Anton`) are open-source fonts from [Google Fonts](https://github.com/google/fonts).

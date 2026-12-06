---
name: gemini-tts
description: >-
  Generate narrated audio and voiceovers using Google Gemini TTS models
  (gemini-3.8-flash-tts, gemini-3.8-flash-lite-tts, gemini-2.5-flash-preview-tts)
  with multi-paragraph batching, RPM pacing, speechMetadata.style delivery control,
  inline vocal tags, and ffmpeg stitching. Use when the user asks to generate TTS,
  voiceover, or documentary narration with Gemini TTS.
---

# Gemini TTS

Generate high-fidelity voiceovers and long-form narration via the Gemini REST API (`v1beta`), with built-in **paragraph batching** and **RPM pacing** to avoid HTTP `429` rate limits and fit full scripts inside Free Tier quotas.

Helper CLI: [gemini_tts.py](./scripts/gemini_tts.py)

## Models & Quotas

| Model | Notes |
|---|---|
| `gemini-3.8-flash-tts` | Default. Native `audio/wav` (24 kHz 16-bit mono), structured `speechMetadata.style`, angle-bracket vocal tags (`<sigh>`, `<laugh>`, `<breath>`, `<short pause>`). |
| `gemini-3.8-flash-lite-tts` | Lighter & faster sibling. Shares the same 30 prebuilt voices and **has a separate per-model Free Tier daily quota**. |
| `gemini-2.5-flash-preview-tts` / `gemini-2.5-pro-preview-tts` | Legacy preview models; may return headerless `audio/L16` PCM (handled automatically by the helper script). |

> **Free Tier & Single-Request Limits:** Free Tier caps `gemini-3.8-flash-tts` at **10 requests/day per model** (resets at `00:00 PST` / `08:00 UTC`) plus ~3 RPM. Each single request supports up to **8,192 input tokens** and **16,384 audio output tokens** (~655s / **10.9 min** hard cap at 25 tok/s). Use `--max-words 1000` (~7–8 min per request) so scripts ≤ 1,000 words finish in **1 request** and a full ~14-minute documentary takes **only 2 requests** without risking `MAX_TOKENS` truncation.

## Critical Formatting Rules (`gemini-3.8-flash-tts`)

1. **Keep `text` verbatim:** Never put stage directions like `Speak thoughtfully:` or `[thoughtful]` inside `text` — `gemini-3.8-flash-tts` will read them aloud.
2. **Pass tone/style via `speechMetadata.style`:** Attach delivery guidance (accent, pace, emotion) on each part in `contents[0].parts`.
3. **Convert bracketed cues:**
   - Mood cues (`[thoughtful]`, `[whisper]`, `[annoyed]`) → remove from `text` and fold into `speechMetadata.style`.
   - Vocal events (`[sighs]` → `<sigh>`, `[chuckles]` / `[laughs]` → `<laugh>`, `[exhales sharply]` → `<breath> <short pause>`).
4. **Batch multiple paragraphs in one request:** Put 4–6 paragraphs as separate items in `contents[0].parts` (append `<short pause>` between paragraphs) so each paragraph retains its own `speechMetadata.style` while consuming only **1 API request**.
5. **Prevent accidental batch spillover:** `gemini_tts.py` counts alphanumeric word tokens (ignoring standalone punctuation like ` — ` and inline `<tag>` markers), and you should dry-check `chunk_paragraphs(..., max_words=1000)` before calling the API so ~1,900-word scripts stay inside 2 Free Tier requests.

## REST API Contract

```http
POST https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent
x-goog-api-key: <GEMINI_API_KEY>
Content-Type: application/json
```

```json
{
  "contents": [
    {
      "role": "user",
      "parts": [
        {
          "text": "First paragraph text. <sigh> Final sentence. <short pause>",
          "speechMetadata": {
            "style": "Dry, measured British documentary narrator; thoughtful"
          }
        },
        {
          "text": "Second paragraph text.",
          "speechMetadata": {
            "style": "Dry, measured British documentary narrator; tense"
          }
        }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["AUDIO"],
    "speechConfig": {
      "voiceConfig": {
        "prebuiltVoiceConfig": {
          "voiceName": "Charon"
        }
      }
    }
  }
}
```

## Recommended Prebuilt Voices

| Voice | Tone | Good For |
|---|---|---|
| `Charon` | Informative, measured | Historical & investigative documentaries |
| `Orus` | Firm, authoritative | Explainers, news, dramatic narration |
| `Sadaltager` | Knowledgeable | Essays, educational videos |
| `Algenib` | Deeper, gravelly | Noir, thriller, espionage |
| `Schedar` | Even, composed | Calm technical or documentary narration |
| `Kore` | Firm, clear | Crisp product / corporate voiceovers |
| `Sulafat` | Warm | Storytelling, podcasts |
| `Puck` / `Zephyr` | Upbeat / Bright | Energetic shorts and intros |

*(All 30 prebuilt voices are supported: `Zephyr`, `Puck`, `Charon`, `Kore`, `Fenrir`, `Leda`, `Orus`, `Aoede`, `Callirrhoe`, `Autonoe`, `Enceladus`, `Iapetus`, `Umbriel`, `Algieba`, `Despina`, `Erinome`, `Algenib`, `Rasalgethi`, `Laomedeia`, `Achernar`, `Alnilam`, `Schedar`, `Gacrux`, `Achird`, `Pulcherrima`, `Sadachbia`, `Sadaltager`, `Sulafat`, `Vindemiatrix`, `Zubenelgenubi`.)*

## Workflow

1. **Get API key safely:** Never hardcode or print keys. Read from `GEMINI_API_KEY` env var or `--api-key-file` (in T3 Code, request a key via `request_secret` with `delivery: "file"`).
2. **Run the batched generator script:**
   ```bash
   python3 ~/.agents/skills/gemini-tts/scripts/gemini_tts.py \
     --input script.txt \
     --out-dir audio_out \
     --voice Charon \
     --model gemini-3.8-flash-tts \
     --style "Dry, measured British historical documentary narrator" \
     --max-words 1000 \
     --delay 18 \
     --api-key-file /path/to/key_file
   ```
   - `--input` accepts `.txt`/`.md` (split on blank lines) or `.json` (list of strings or `{"text": ..., "style": ...}` objects).
   - `--max-words 1000` (default) sends ≤ 1,000-word scripts (~7–8 min) in **1 single request** and ~1,900-word (~14 min) documentaries in **2 requests**, while checking `finishReason == "MAX_TOKENS"` to catch truncation.
   - `--delay 18` paces sequential live requests to stay safely under ~3 RPM.
   - Completed batch files are cached automatically — re-running resumes only missing batches.
   - Daily quota (`PerDay`) errors fail fast instead of burning retries; switch to `--model gemini-3.8-flash-lite-tts` or another key if needed.
3. **Verify outputs:** Confirm `audio_out/full_narration.wav`, `audio_out/full_narration.mp3`, and `audio_out/manifest.json` exist and check total duration with `ffprobe`.

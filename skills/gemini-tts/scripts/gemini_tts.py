#!/usr/bin/env python3
"""Reusable Gemini TTS generator with word-budget batching (~7-8 min/request), RPM pacing, caching, and ffmpeg stitching."""

import argparse
import base64
import json
import os
import re
import subprocess
import time
import wave
from pathlib import Path

import requests

DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_VOICE = "Charon"
DEFAULT_STYLE = "Clear, natural, well-paced narrator"

MOOD_TAG_HINTS = {
    "thoughtful": "thoughtful and reflective",
    "whisper": "hushed, soft intimate whisper",
    "whispers": "hushed, soft intimate whisper",
    "whispering": "hushed, soft intimate whisper",
    "annoyed": "subtly exasperated and sharp",
    "angry": "firm and indignant",
    "sad": "somber and subdued",
    "excited": "energetic and enthusiastic",
    "serious": "grave and authoritative",
}

VOCAL_TAG_MAP = {
    "sigh": "<sigh>",
    "sighs": "<sigh>",
    "sighing": "<sigh>",
    "laugh": "<laugh>",
    "laughs": "<laugh>",
    "chuckle": "<short pause>",
    "chuckles": "<short pause>",
    "cough": "<cough>",
    "coughs": "<cough>",
    "breath": "<breath>",
    "exhales": "<breath>",
    "exhales sharply": "<breath> <short pause>",
    "pause": "<short pause>",
    "short pause": "<short pause>",
}


def load_api_key(api_key_file: str | None) -> str:
    if api_key_file:
        key = Path(api_key_file).read_text(encoding="utf-8").strip()
        if key:
            return key
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not key:
        raise SystemExit("Error: provide GEMINI_API_KEY env var or --api-key-file.")
    return key


def convert_bracket_cues(text: str, base_style: str) -> tuple[str, str]:
    """Convert ElevenLabs-style [cue] tags into Gemini 3.8 speechMetadata.style + <tag> markers."""
    mood_notes: list[str] = []

    def replace_tag(match: re.Match[str]) -> str:
        raw = match.group(1).strip().lower()
        if raw in VOCAL_TAG_MAP:
            return VOCAL_TAG_MAP[raw]
        if raw in MOOD_TAG_HINTS:
            mood_notes.append(MOOD_TAG_HINTS[raw])
            return ""
        mood_notes.append(raw)
        return ""

    cleaned = re.sub(r"\[([^\]]+)\]", replace_tag, text)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    if mood_notes:
        style = f"{base_style}; {'; '.join(dict.fromkeys(mood_notes))}"
    else:
        style = base_style
    return cleaned, style


def load_paragraphs(input_path: Path, base_style: str) -> list[tuple[str, str]]:
    if input_path.suffix.lower() == ".json":
        data = json.loads(input_path.read_text(encoding="utf-8"))
        out: list[tuple[str, str]] = []
        for item in data:
            if isinstance(item, str):
                out.append(convert_bracket_cues(item, base_style))
            elif isinstance(item, dict):
                raw_text = item["text"]
                item_style = item.get("style") or base_style
                cleaned, merged_style = convert_bracket_cues(raw_text, item_style)
                out.append((cleaned, merged_style))
        return [(t, s) for t, s in out if t]

    raw = input_path.read_text(encoding="utf-8")
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", raw) if b.strip()]
    paragraphs: list[tuple[str, str]] = []
    for block in blocks:
        if block.startswith("#"):
            continue
        joined = re.sub(r"\s*\n\s*", " ", block).strip()
        if joined:
            paragraphs.append(convert_bracket_cues(joined, base_style))
    return paragraphs


def count_words(text: str) -> int:
    """Count spoken word tokens (Unicode-aware), ignoring standalone punctuation and <tags>."""
    stripped = re.sub(r"<[^>]+>", " ", text)
    return len(re.findall(r"\w+(?:['’,-]\w+)*", stripped))


def chunk_paragraphs(
    paragraphs: list[tuple[str, str]],
    max_words: int,
    batch_size: int | None = None,
) -> list[list[tuple[str, str]]]:
    """Group paragraphs into as few requests as possible while staying under max_words (~7-8 min audio)."""
    if batch_size is not None and batch_size > 0:
        return [paragraphs[i : i + batch_size] for i in range(0, len(paragraphs), batch_size)]

    batches: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    current_words = 0

    for item in paragraphs:
        w = count_words(item[0])
        if current and (current_words + w > max_words):
            batches.append(current)
            current = [item]
            current_words = w
        else:
            current.append(item)
            current_words += w

    if current:
        batches.append(current)
    return batches


def write_wav_bytes(out_wav: Path, raw_bytes: bytes, mime_type: str) -> None:
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        out_wav.write_bytes(raw_bytes)
        return
    rate = 24000
    for part in mime_type.split(";"):
        part = part.strip()
        if part.lower().startswith("rate="):
            try:
                rate = int(part.split("=", 1)[1])
            except ValueError:
                pass
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(raw_bytes)


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def generate_batch(
    batch_idx: int,
    total_batches: int,
    items: list[tuple[str, str]],
    api_key: str,
    voice: str,
    model: str,
    out_dir: Path,
    force: bool = False,
) -> tuple[Path, Path, bool]:
    stem = f"part_{batch_idx:02d}"
    out_wav = out_dir / f"{stem}.wav"
    out_mp3 = out_dir / f"{stem}.mp3"

    if not force and out_wav.exists() and out_wav.stat().st_size > 2000 and out_mp3.exists() and out_mp3.stat().st_size > 2000:
        print(f"[{batch_idx:02d}/{total_batches:02d}] Cached: {out_mp3.name}", flush=True)
        return out_wav, out_mp3, True

    parts = []
    word_count = 0
    for pos, (text, style) in enumerate(items):
        word_count += count_words(text)
        if pos < len(items) - 1:
            text = f"{text} <short pause>"
        if "3.8" in model or "3." in model:
            parts.append({"text": text, "speechMetadata": {"style": style}})
        else:
            parts.append({"text": text})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice}
                }
            },
        },
    }

    max_retries = 6
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            print(
                f"[{batch_idx:02d}/{total_batches:02d}] Requesting {len(items)} paragraphs ({word_count} words)...",
                flush=True,
            )
            resp = requests.post(url, headers=headers, json=payload, timeout=360)
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                finish = candidates[0].get("finishReason") if candidates else "NO_CANDIDATES"
                if finish == "MAX_TOKENS":
                    raise SystemExit(
                        f"Part {batch_idx:02d} hit MAX_TOKENS (audio truncated at ~10.9 min ceiling). "
                        f"Re-run with a smaller --max-words value (e.g. --max-words 800)."
                    )
                res_parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
                audio_part = next((p for p in res_parts if "inlineData" in p), None)
                if not audio_part:
                    raise RuntimeError(f"No audio returned (finishReason={finish})")
                inline = audio_part["inlineData"]
                raw = base64.b64decode(inline["data"])
                mime = inline.get("mimeType", "audio/wav")
                if len(raw) < 2000:
                    raise RuntimeError(f"Audio too small ({len(raw)} bytes)")
                write_wav_bytes(out_wav, raw, mime)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loglevel", "error",
                        "-i", str(out_wav),
                        "-codec:a", "libmp3lame", "-b:a", "192k",
                        str(out_mp3),
                    ],
                    check=True,
                )
                print(
                    f"[{batch_idx:02d}/{total_batches:02d}] OK ({probe_duration(out_wav):.1f}s, finish={finish}, {len(items)} paragraphs, {word_count} words)",
                    flush=True,
                )
                return out_wav, out_mp3, False
            elif resp.status_code == 429:
                body = resp.text[:500]
                if "PerDay" in body or "per day" in body.lower():
                    raise SystemExit(f"Daily quota exhausted for {model} (HTTP 429):\n{body}")
                last_err = f"HTTP 429: {body}"
                wait = min(60, 15 * attempt)
                print(f"[{batch_idx:02d}/{total_batches:02d}] 429 RPM; retry {attempt}/{max_retries} in {wait}s", flush=True)
                time.sleep(wait)
            elif resp.status_code in (500, 502, 503, 504):
                last_err = f"HTTP {resp.status_code}: {resp.text[:250]}"
                wait = min(30, 5 * attempt)
                print(f"[{batch_idx:02d}/{total_batches:02d}] {resp.status_code}; retry {attempt}/{max_retries} in {wait}s", flush=True)
                time.sleep(wait)
            else:
                raise SystemExit(f"HTTP {resp.status_code}: {resp.text[:500]}")
        except SystemExit:
            raise
        except Exception as e:
            last_err = str(e)
            if attempt < max_retries:
                wait = min(20, 3 * attempt)
                print(f"[{batch_idx:02d}/{total_batches:02d}] Error: {e}; retrying in {wait}s", flush=True)
                time.sleep(wait)

    raise SystemExit(f"Part {batch_idx:02d} failed after {max_retries} attempts: {last_err}")


def stitch_wavs(out_dir: Path, wav_files: list[Path], model: str, voice: str, pause_sec: float) -> tuple[Path, Path]:
    pause_wav = out_dir / "_pause.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
            "-t", str(pause_sec),
            "-c:a", "pcm_s16le",
            str(pause_wav),
        ],
        check=True,
    )
    concat_list = out_dir / "concat_list.txt"
    timeline = []
    cursor = 0.0
    with concat_list.open("w", encoding="utf-8") as f:
        for i, wp in enumerate(wav_files):
            dur = probe_duration(wp)
            timeline.append({
                "wav": wp.name,
                "mp3": wp.with_suffix(".mp3").name,
                "start_sec": round(cursor, 3),
                "end_sec": round(cursor + dur, 3),
                "duration_sec": round(dur, 3),
            })
            f.write(f"file '{wp.name}'\n")
            cursor += dur
            if i < len(wav_files) - 1 and pause_sec > 0:
                f.write("file '_pause.wav'\n")
                cursor += pause_sec

    full_wav = out_dir / "full_narration.wav"
    full_mp3 = out_dir / "full_narration.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c:a", "pcm_s16le", str(full_wav)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(full_wav), "-codec:a", "libmp3lame", "-b:a", "192k", str(full_mp3)], check=True)
    pause_wav.unlink(missing_ok=True)

    manifest = {
        "model": model,
        "voice": voice,
        "pause_sec": pause_sec,
        "total_duration_sec": round(probe_duration(full_wav), 3),
        "parts": timeline,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return full_wav, full_mp3


def main() -> None:
    parser = argparse.ArgumentParser(description="Word-budget batched Gemini TTS narration generator")
    parser.add_argument("--input", required=True, help="Script file (.txt, .md, or .json)")
    parser.add_argument("--out-dir", default="gemini_tts_out", help="Output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini TTS model (default: {DEFAULT_MODEL})")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help=f"Prebuilt voice name (default: {DEFAULT_VOICE})")
    parser.add_argument("--style", default=DEFAULT_STYLE, help="Base delivery style for speechMetadata.style")
    parser.add_argument("--max-words", type=int, default=1000, help="Max words per API request (default: 1000 ≈ 7-8 min audio, safe under 10.9 min API cap)")
    parser.add_argument("--batch-size", type=int, default=None, help="Optional fixed paragraphs per request (overrides --max-words)")
    parser.add_argument("--delay", type=float, default=18.0, help="Seconds between live API calls (default: 18)")
    parser.add_argument("--pause", type=float, default=0.35, help="Silence pause between stitched parts (default: 0.35)")
    parser.add_argument("--api-key-file", default=None, help="File containing Gemini API key")
    parser.add_argument("--force", action="store_true", help="Overwrite cached part audio")
    args = parser.parse_args()

    api_key = load_api_key(args.api_key_file)
    paragraphs = load_paragraphs(Path(args.input), args.style)
    if not paragraphs:
        raise SystemExit("No paragraphs found in input file.")

    batches = chunk_paragraphs(paragraphs, max_words=args.max_words, batch_size=args.batch_size)
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    total_words = sum(count_words(t) for t, _ in paragraphs)
    print(
        f"Loaded {len(paragraphs)} paragraphs ({total_words} words) -> {len(batches)} API request(s) "
        f"(max_words={args.max_words}, delay={args.delay}s, model={args.model}, voice={args.voice})",
        flush=True,
    )

    wavs: list[Path] = []
    live_calls = 0
    for idx, batch in enumerate(batches, 1):
        stem = f"part_{idx:02d}"
        is_cached = (not args.force) and (out_dir / f"{stem}.wav").exists() and (out_dir / f"{stem}.mp3").exists()
        if not is_cached and live_calls > 0 and args.delay > 0:
            print(f"Waiting {args.delay:.0f}s to stay within RPM limit...", flush=True)
            time.sleep(args.delay)
        out_wav, _, cached = generate_batch(idx, len(batches), batch, api_key, args.voice, args.model, out_dir, args.force)
        if not cached:
            live_calls += 1
        wavs.append(out_wav)

    full_wav, full_mp3 = stitch_wavs(out_dir, wavs, args.model, args.voice, args.pause)
    dur = probe_duration(full_wav)
    mins, secs = divmod(dur, 60)
    print(f"\nDONE! {full_mp3} ({int(mins)}m {secs:04.1f}s)")


if __name__ == "__main__":
    main()

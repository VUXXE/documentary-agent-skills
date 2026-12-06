#!/usr/bin/env python3
"""Exact word-level Whisper timestamp extractor for Kaz Documentary voiceovers.
Resamples audio directly to 16kHz float32 NumPy so faster-whisper bypasses PyAV
(av.open metadata_errors) and runs cleanly on CPU int8 without CUDA driver mismatches.

Recommended invocation (no global pip installs needed):
  uv run --python 3.12 --with faster-whisper --with soundfile --with scipy \
      python3 ~/.agents/skills/kaz-documentary/scripts/whisper_align.py \
      --audio audio_sections/full_narration.wav --out whisper_timing.json
"""

import argparse
import json
import math
import os
import time
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from faster_whisper import WhisperModel

def main():
    p = argparse.ArgumentParser(description="Word-level narration timestamp extractor")
    p.add_argument("--audio", required=True, help="Input WAV/FLAC audio file")
    p.add_argument("--out", default="whisper_timing.json", help="Output JSON path")
    p.add_argument("--model", default="tiny.en", help="Whisper model size (default: tiny.en; or small.en)")
    p.add_argument("--threads", type=int, default=os.cpu_count() or 8, help="CPU threads")
    args = p.parse_args()

    t0 = time.time()
    audio, sr = sf.read(args.audio, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != 16000:
        g = math.gcd(16000, sr)
        audio_16k = resample_poly(audio, 16000 // g, sr // g).astype(np.float32)
    else:
        audio_16k = audio

    model = WhisperModel(args.model, device="cpu", compute_type="int8", cpu_threads=args.threads)
    segments, _ = model.transcribe(audio_16k, word_timestamps=True, vad_filter=True)

    segs_out, words_out = [], []
    for s in segments:
        segs_out.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip()})
        if s.words:
            for w in s.words:
                words_out.append({"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip()})

    out_path = Path(args.out)
    out_path.write_text(
        json.dumps({"duration": round(len(audio) / sr, 3), "segments": segs_out, "words": words_out}, indent=2),
        encoding="utf-8",
    )
    print(f"Transcribed {len(segs_out)} segments, {len(words_out)} words in {time.time() - t0:.1f}s -> {out_path}")

if __name__ == "__main__":
    main()

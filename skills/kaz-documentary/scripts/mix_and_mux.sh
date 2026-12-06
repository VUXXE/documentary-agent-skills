#!/usr/bin/env bash
# Usage: mix_and_mux.sh video.mp4 voiceover.(mp3|wav) bed.wav out.mp4
# Ducks the bed under the voice, normalises to -14 LUFS, and outputs a compact shareable H.264 MP4.
# Uses NVIDIA h264_nvenc automatically when available (bitrate-capped so film grain doesn't bloat size),
# falling back to libx264 CRF 24 otherwise.
set -e

if ffmpeg -hide_banner -f lavfi -i color=c=black:s=320x180:d=0.1 -c:v h264_nvenc -f null - >/dev/null 2>&1; then
  VENC="-c:v h264_nvenc -preset p5 -rc vbr -cq 29 -b:v 3500k -maxrate 5500k -bufsize 10M"
else
  VENC="-c:v libx264 -preset veryfast -crf 24 -maxrate 5500k -bufsize 10M"
fi

ffmpeg -loglevel error -y -i "$1" -i "$2" -i "$3" -filter_complex \
 "[1:a]aresample=48000,asplit=2[v1][v2];[2:a]aformat=channel_layouts=mono[b];[b][v1]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=300[bd];[bd][v2]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5[a]" \
 -map 0:v -map "[a]" $VENC -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart -shortest "$4"

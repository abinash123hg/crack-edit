#!/bin/bash
# ============================================================
#  GHXZ Crisp Export – macOS / Linux (Instagram Viral Proof)
#  1080x1920 · 60fps CFR · libx264 high · CRF 15 · slow
#  Usage: ./crisp_export.sh myvideo.mp4
# ============================================================

if [ -z "$1" ]; then
  echo ""
  echo "  Usage: ./crisp_export.sh input.mp4"
  echo "  Or drag and drop an .mp4 / .mov onto this script."
  echo ""
  exit 1
fi

INPUT="$1"
BASE="${INPUT%.*}"
OUTPUT="${BASE}_IG_VIRAL_60FPS.mp4"

echo ""
echo "  Input : $INPUT"
echo "  Output: $OUTPUT"
echo ""
echo "  Applying Instagram-proof settings (1080x1920 60fps CRF15)..."
echo ""

ffmpeg -y -i "$INPUT" \
  -vf "scale=1080:1920:flags=lanczos,cas=0.5,fps=60" \
  -c:v libx264 -preset slow -crf 15 \
  -profile:v high -level 4.2 -pix_fmt yuv420p \
  -movflags +faststart \
  -c:a aac -b:a 320k -ar 48000 \
  "$OUTPUT"

if [ $? -ne 0 ]; then
  echo ""
  echo "  FFmpeg failed. Make sure ffmpeg is installed and on PATH."
  exit 1
fi

echo ""
echo "  Export Complete: $OUTPUT"
echo ""

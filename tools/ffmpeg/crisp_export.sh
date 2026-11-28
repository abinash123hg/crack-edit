#!/bin/bash
# ============================================================
#  GHXZ Crisp Export – macOS / Linux
#  Drag & drop or: ./crisp_export.sh myvideo.mp4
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
OUTPUT="${BASE}_CRISP.mp4"

echo ""
echo "  Input : $INPUT"
echo "  Output: $OUTPUT"
echo ""
echo "  Applying unsharp + contrast/sat + high-bitrate x264..."
echo ""

ffmpeg -y -i "$INPUT" \
  -vf "unsharp=luma_msize_x=5:luma_msize_y=5:luma_amount=0.8,eq=contrast=1.06:saturation=1.08" \
  -c:v libx264 -crf 16 -preset slow -pix_fmt yuv420p \
  -c:a aac -b:a 192k \
  -movflags +faststart \
  "$OUTPUT"

if [ $? -ne 0 ]; then
  echo ""
  echo "  FFmpeg failed. Make sure ffmpeg is installed and on PATH."
  exit 1
fi

echo ""
echo "  Done → $OUTPUT"
echo ""

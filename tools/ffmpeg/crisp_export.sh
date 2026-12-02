#!/bin/bash
# ============================================================
#  GHXZ Crisp Export - macOS / Linux (Instagram Viral Proof)
#  Default: 1080x1920, 60fps CFR, hardware encoder when available
#  Usage: ./crisp_export.sh input.mp4 [proxy]
# ============================================================

if [ -z "$1" ]; then
  echo ""
  echo "  Usage: ./crisp_export.sh input.mp4 [proxy]"
  echo "  Or drag and drop an .mp4 / .mov onto this script."
  echo ""
  exit 1
fi

INPUT="$1"
BASE="${INPUT%.*}"
MODE="$2"

if [ "$MODE" = "proxy" ]; then
  OUTPUT="${BASE}_IG_PROXY.mp4"
  FILTER="scale=540:960:flags=lanczos,cas=0.3,fps=24"
  VOPTS=(-preset ultrafast -crf 30)
  AUDIO=(-c:a aac -b:a 96k -ar 44100)
else
  OUTPUT="${BASE}_IG_VIRAL_60FPS.mp4"
  FILTER="scale=1080:1920:flags=lanczos,cas=0.5,fps=60"
  VOPTS=(-preset slow -crf 15 -profile:v high -level 4.2)
  AUDIO=(-c:a aac -b:a 320k -ar 48000)
fi

# Pick a hardware encoder when FFmpeg lists one; always able to fall back.
VCODEC="libx264"
if [ "$MODE" != "proxy" ] && ffmpeg -hide_banner -encoders 2>/dev/null | grep -q "h264_nvenc"; then
  VCODEC="h264_nvenc"
  VOPTS=(-preset p6 -rc vbr -cq 19 -b:v 0)
elif [ "$MODE" != "proxy" ] && ffmpeg -hide_banner -encoders 2>/dev/null | grep -q "h264_videotoolbox"; then
  VCODEC="h264_videotoolbox"
  VOPTS=(-q:v 65)
elif [ "$MODE" != "proxy" ] && ffmpeg -hide_banner -encoders 2>/dev/null | grep -q "h264_qsv"; then
  VCODEC="h264_qsv"
  VOPTS=(-preset veryfast -global_quality 19)
elif [ "$MODE" != "proxy" ] && ffmpeg -hide_banner -encoders 2>/dev/null | grep -q "h264_amf"; then
  VCODEC="h264_amf"
  VOPTS=(-quality quality -rc cqp -qp_i 19 -qp_p 19)
fi

echo ""
echo "  Input : $INPUT"
echo "  Output: $OUTPUT"
echo "  Codec : $VCODEC"
echo ""

ffmpeg -y -i "$INPUT" \
  -vf "$FILTER" \
  -c:v "$VCODEC" "${VOPTS[@]}" \
  -pix_fmt yuv420p \
  -movflags +faststart \
  "${AUDIO[@]}" \
  "$OUTPUT"

STATUS=$?
if [ $STATUS -ne 0 ] && [ "$VCODEC" != "libx264" ]; then
  echo ""
  echo "  Hardware encoder failed. Retrying on CPU (libx264)..."
  echo ""
  ffmpeg -y -i "$INPUT" \
    -vf "$FILTER" \
    -c:v libx264 -preset slow -crf 15 -profile:v high -level 4.2 \
    -pix_fmt yuv420p \
    -movflags +faststart \
    "${AUDIO[@]}" \
    "$OUTPUT"
  STATUS=$?
fi

if [ $STATUS -ne 0 ]; then
  echo ""
  echo "  FFmpeg failed. Make sure ffmpeg is installed and on PATH."
  exit 1
fi

echo ""
echo "  Export Complete: $OUTPUT"
echo ""

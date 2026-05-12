#!/usr/bin/env bash
# vision_loop.sh — run a model.py in headless Blender, then render 4 views.
#
# Usage:
#   bash vision_loop.sh <model.py> [reference.png]
#
# Produces:
#   $WORK/renders/{iso,top,front,right}.png
#
# Env overrides:
#   BLENDER       blender binary (default: blender on PATH)
#   IMAGE_TO_3D_WORK  work dir (default: /tmp/image-to-3d)
#   IMAGE_TO_3D_RES   render resolution (default: 1024)

set -euo pipefail

MODEL="${1:?usage: vision_loop.sh <model.py> [reference.png]}"
REF="${2:-}"

BLENDER_BIN="${BLENDER:-blender}"
WORK="${IMAGE_TO_3D_WORK:-/tmp/image-to-3d}"
RENDERS="$WORK/renders"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$RENDERS"

if [[ -n "$REF" && -f "$REF" ]]; then
  cp -f "$REF" "$WORK/reference.png"
fi

if ! command -v "$BLENDER_BIN" >/dev/null 2>&1; then
  echo "[image-to-3d] ERROR: '$BLENDER_BIN' not found on PATH." >&2
  echo "             Install Blender 3.6+ or set BLENDER=/path/to/blender." >&2
  exit 127
fi

if [[ ! -f "$MODEL" ]]; then
  echo "[image-to-3d] ERROR: model script not found: $MODEL" >&2
  exit 2
fi

export IMAGE_TO_3D_RENDERS="$RENDERS"

# Run model.py + blender_render.py in the same Blender instance so the rendered
# scene is the one the model script just built.
"$BLENDER_BIN" --background \
  --python "$MODEL" \
  --python "$SCRIPT_DIR/blender_render.py"

echo
echo "[image-to-3d] renders at: $RENDERS"
ls -1 "$RENDERS"

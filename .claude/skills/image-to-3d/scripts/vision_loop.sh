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

if [[ ! -f "$MODEL" ]]; then
  echo "[image-to-3d] ERROR: model script not found: $MODEL" >&2
  exit 2
fi

export IMAGE_TO_3D_RENDERS="$RENDERS"

if command -v "$BLENDER_BIN" >/dev/null 2>&1; then
  echo "[image-to-3d] using Blender binary: $BLENDER_BIN"
  # Run model.py + blender_render.py in the same Blender instance so the rendered
  # scene is the one the model script just built.
  "$BLENDER_BIN" --background \
    --python "$MODEL" \
    --python "$SCRIPT_DIR/blender_render.py"
elif python3 -c "import bpy" >/dev/null 2>&1; then
  echo "[image-to-3d] no blender binary; using pip-installed bpy module"
  python3 "$SCRIPT_DIR/run_bpy.py" "$MODEL" --renderer "$SCRIPT_DIR/blender_render.py"
else
  echo "[image-to-3d] ERROR: neither '$BLENDER_BIN' on PATH nor pip-bpy importable." >&2
  echo "             Install Blender 3.6+ OR run: pip install bpy" >&2
  exit 127
fi

echo
echo "[image-to-3d] renders at: $RENDERS"
ls -1 "$RENDERS"

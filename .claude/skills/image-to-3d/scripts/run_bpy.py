"""Run a bpy model script then the renderer in a single Python process.

This is the no-Blender-binary path: works wherever `pip install bpy` works
(Linux/Mac/Windows + Python 3.11). Use this when you don't have the
Blender desktop app installed but want headless rendering.

Usage:
    python run_bpy.py <model.py>
    python run_bpy.py <model.py> --renderer blender_render.py
"""

from __future__ import annotations

import argparse
import runpy
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", type=Path, help="bpy model script (e.g. model.py)")
    ap.add_argument("--renderer", type=Path, default=HERE / "blender_render.py",
                    help="Renderer script (default scripts/blender_render.py)")
    args = ap.parse_args()

    if not args.model.exists():
        sys.exit(f"model not found: {args.model}")
    if not args.renderer.exists():
        sys.exit(f"renderer not found: {args.renderer}")

    try:
        import bpy  # noqa: F401
    except ImportError:
        sys.exit("bpy not installed. Run: pip install bpy")

    print(f"[image-to-3d] running model: {args.model}")
    runpy.run_path(str(args.model), run_name="__main__")

    print(f"[image-to-3d] running renderer: {args.renderer}")
    runpy.run_path(str(args.renderer), run_name="__main__")


if __name__ == "__main__":
    main()

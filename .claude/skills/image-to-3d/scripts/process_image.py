"""End-to-end orchestrator for the image-to-3d skill.

Pipeline:
    image ──┐
            ├─► CLIP catalog match (cheap, local) ──► high sim? reuse CAD, exit
            │
            ├─► HF scaffold (TripoSR/Hunyuan3D) ──► rough .glb (optional)
            │
            └─► report decision + emit context.json for Claude

The script does NOT model. It produces context.json with everything Claude
needs to write a focused bpy/Fusion script next.

context.json schema:
    {
        "image": "<path>",
        "decision": "reuse-cad" | "scaffold-then-model" | "model-from-scratch",
        "match": { "part_id": ..., "similarity": ..., "cad_files": [...] } | null,
        "scaffold": "<glb path>" | null,
        "notes": [...]
    }

Usage:
    python process_image.py <image> \
        [--catalog <catalog_root>] \
        [--match-threshold 0.85] \
        [--scaffold hf|replicate|none] \
        [--out /tmp/image-to-3d]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent


def cmd_clip_match(image: Path, catalog: Path, top: int = 3, threshold: float = 0.0) -> dict:
    out = subprocess.run(
        [sys.executable, str(HERE / "clip_match.py"),
         str(image), str(catalog),
         "--top", str(top), "--threshold", str(threshold),
         "--format", "json"],
        capture_output=True, text=True, check=False,
    )
    if out.returncode != 0:
        sys.stderr.write(out.stderr)
        sys.exit(out.returncode)
    return json.loads(out.stdout)


def cmd_hf_scaffold(image: Path, backend: str, out_path: Path, model: str | None = None) -> Path | None:
    args = [sys.executable, str(HERE / "hf_scaffold.py"),
            str(image), "--backend", backend, "--out", str(out_path)]
    if model:
        args += ["--model", model]
    r = subprocess.run(args, capture_output=False, check=False)
    if r.returncode != 0:
        sys.stderr.write(f"\nScaffold step failed (rc={r.returncode}). Continuing without scaffold.\n")
        return None
    return out_path if out_path.exists() else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path)
    ap.add_argument("--catalog", type=Path, default=None,
                    help="Path to catalog root with .clip_index.npz. Skip CLIP match if omitted.")
    ap.add_argument("--match-threshold", type=float, default=0.85,
                    help="Cosine similarity above which we say 'reuse-cad' (default 0.85)")
    ap.add_argument("--scaffold", choices=["hf", "replicate", "none"], default="none",
                    help="Generate rough mesh scaffold (default none)")
    ap.add_argument("--scaffold-model", default=None)
    ap.add_argument("--out", type=Path, default=Path("/tmp/image-to-3d"),
                    help="Work directory (default /tmp/image-to-3d)")
    args = ap.parse_args()

    if not args.image.exists():
        sys.exit(f"image not found: {args.image}")

    args.out.mkdir(parents=True, exist_ok=True)
    ref_dest = args.out / "reference.png"
    if args.image.resolve() != ref_dest.resolve():
        shutil.copy2(args.image, ref_dest)

    context: dict = {
        "image": str(ref_dest),
        "decision": "model-from-scratch",
        "match": None,
        "scaffold": None,
        "notes": [],
    }

    # Step 1: CLIP catalog match
    if args.catalog and (args.catalog / ".clip_index.npz").exists():
        result = cmd_clip_match(args.image, args.catalog, top=3, threshold=0.0)
        matches = result.get("matches", [])
        if matches:
            best = matches[0]
            context["match"] = best
            if best["similarity"] >= args.match_threshold:
                context["decision"] = "reuse-cad"
                context["notes"].append(
                    f"High-confidence match: {best['part_id']} (sim={best['similarity']}). "
                    f"Consider reusing existing CAD."
                )
            else:
                context["notes"].append(
                    f"Top match {best['part_id']} (sim={best['similarity']}) below threshold "
                    f"{args.match_threshold}. Use as reference, not direct reuse."
                )
        else:
            context["notes"].append("No catalog matches.")
    else:
        context["notes"].append("No catalog provided or index missing — skipping CLIP match.")

    # Step 2: HF scaffold (skip if we're reusing CAD)
    if args.scaffold != "none" and context["decision"] != "reuse-cad":
        scaffold_path = args.out / "scaffold.glb"
        result = cmd_hf_scaffold(args.image, args.scaffold, scaffold_path, args.scaffold_model)
        if result:
            context["scaffold"] = str(result)
            context["decision"] = "scaffold-then-model"
            context["notes"].append(f"Scaffold mesh at {result}")

    # Step 3: emit next_action so Claude can pick up without re-reasoning
    skill_dir = Path(__file__).resolve().parent.parent
    analysis_prompt = skill_dir / "prompts" / "three_view_analysis.md"
    analysis_out    = args.out / "analysis.md"

    if context["decision"] == "reuse-cad":
        match = context["match"] or {}
        cad_files = (match.get("metadata") or {}).get("cad_files", [])
        context["next_action"] = {
            "step": "offer-reuse",
            "summary": f"Matched {match.get('part_id')} at similarity {match.get('similarity')}. "
                       f"Offer the user the existing CAD before doing any modeling.",
            "cad_files": cad_files,
        }
    elif context["decision"] == "scaffold-then-model":
        context["next_action"] = {
            "step": "import-scaffold-then-analyze",
            "summary": "Import scaffold into Blender as a reference layer, then run "
                       "the three-view analysis against the original reference image.",
            "commands": [
                f"python {skill_dir / 'scripts' / 'bpy_import_scaffold.py'} "
                f"{context['scaffold']} --auto-scale",
                f"# Then perform analysis using {analysis_prompt}",
                f"# Write the analysis output to {analysis_out}",
            ],
            "analysis_prompt": str(analysis_prompt),
            "analysis_output": str(analysis_out),
        }
    else:  # model-from-scratch
        context["next_action"] = {
            "step": "analyze",
            "summary": "No catalog hit. Run the three-view analysis against the "
                       "reference image, then proceed to bpy/Fusion modeling.",
            "analysis_prompt": str(analysis_prompt),
            "analysis_output": str(analysis_out),
        }

    out_ctx = args.out / "context.json"
    out_ctx.write_text(json.dumps(context, indent=2))
    print(json.dumps(context, indent=2))
    print(f"\nContext written to {out_ctx}", file=sys.stderr)


if __name__ == "__main__":
    main()

"""Match a dropped reference image against a CLIP catalog index.

Pairs with build_catalog_index.py. Returns top-K nearest parts as JSON so
the calling Claude session can decide whether to:
  - reuse the matched CAD file (best case, zero modeling tokens)
  - fork from the matched part as a starting point
  - fall back to HF scaffold or from-scratch bpy

Usage:
    python clip_match.py <image.png> <catalog_root>
    python clip_match.py <image.png> <catalog_root> --top 5 --threshold 0.7
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path, help="Reference image to match")
    ap.add_argument("catalog_root", type=Path, help="Catalog folder (must contain .clip_index.npz)")
    ap.add_argument("--top", type=int, default=5, help="Number of matches to return (default 5)")
    ap.add_argument("--threshold", type=float, default=0.0,
                    help="Minimum cosine similarity to include (default 0.0)")
    ap.add_argument("--device", default="cpu", help="cpu | cuda | mps (default cpu)")
    ap.add_argument("--format", choices=["json", "table"], default="json")
    args = ap.parse_args()

    if not args.image.exists():
        sys.exit(f"image not found: {args.image}")
    index_path = args.catalog_root / ".clip_index.npz"
    if not index_path.exists():
        sys.exit(f"index not found: {index_path}\nRun build_catalog_index.py first.")

    # Lazy imports
    import numpy as np
    import torch
    import open_clip
    from PIL import Image

    data = np.load(index_path, allow_pickle=False)
    part_ids = data["part_ids"].astype(str)
    embeddings = data["embeddings"]
    metadata = json.loads(bytes(data["metadata"]).decode())
    model_name = str(data["model_name"])
    pretrained = str(data["pretrained"])

    model, _, preprocess = open_clip.create_model_and_transforms(model_name, pretrained=pretrained)
    model = model.to(args.device).eval()

    img = Image.open(args.image).convert("RGB")
    with torch.no_grad():
        tensor = preprocess(img).unsqueeze(0).to(args.device)
        q = model.encode_image(tensor)
        q = q / q.norm(dim=-1, keepdim=True)
    q_np = q.cpu().numpy()[0]

    sims = embeddings @ q_np  # cosine since both L2-normalized
    order = np.argsort(-sims)[: args.top]

    results = []
    for idx in order:
        s = float(sims[idx])
        if s < args.threshold:
            continue
        pid = part_ids[idx]
        results.append({
            "part_id": pid,
            "similarity": round(s, 4),
            "metadata": metadata.get(pid, {}),
        })

    if args.format == "json":
        print(json.dumps({"query": str(args.image), "matches": results}, indent=2))
    else:
        if not results:
            print("(no matches above threshold)")
            return
        print(f"{'part_id':<24} {'sim':>6}  name")
        for r in results:
            name = r["metadata"].get("name", "")
            print(f"{r['part_id']:<24} {r['similarity']:>6.3f}  {name}")


if __name__ == "__main__":
    main()

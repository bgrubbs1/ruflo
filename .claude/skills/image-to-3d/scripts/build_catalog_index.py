"""Build an OpenCLIP image embedding index for a local parts catalog.

The catalog is just a folder structure:

    catalog_root/
        <part_id>/
            ref.png            # representative image (REQUIRED)
            ref2.jpg           # optional extra views
            metadata.json      # optional: { "name": ..., "description": ..., "cad_files": ["m1234.step"] }
            m1234.step         # CAD file(s) — referenced by metadata.cad_files
            m1234.f3d
            m1234.obj

We embed every image found under each part dir, average per-part, and save
a single numpy index at <catalog_root>/.clip_index.npz so lookups are O(N)
with cheap dot products. For 100k parts this is still ~50MB and ~10ms search.

Why local CLIP and not Claude vision: matching is per-image expensive when
Claude does it. CLIP runs on CPU in ~20ms/image. No API tokens burned.

Default model: ViT-B-32 (~150MB, CPU-friendly). Override with --model.

Usage:
    python build_catalog_index.py <catalog_root>
    python build_catalog_index.py <catalog_root> --model ViT-L-14 --pretrained openai
    python build_catalog_index.py <catalog_root> --rebuild
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Lazy-loaded heavy deps so --help works without them installed
_torch = None
_open_clip = None
_Image = None


def _lazy_imports():
    global _torch, _open_clip, _Image
    if _torch is None:
        import torch
        import open_clip
        from PIL import Image
        _torch = torch
        _open_clip = open_clip
        _Image = Image


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def load_model(model_name: str, pretrained: str, device: str):
    _lazy_imports()
    model, _, preprocess = _open_clip.create_model_and_transforms(
        model_name, pretrained=pretrained
    )
    model = model.to(device).eval()
    return model, preprocess


def embed_image(model, preprocess, image_path: Path, device: str):
    _lazy_imports()
    img = _Image.open(image_path).convert("RGB")
    with _torch.no_grad():
        tensor = preprocess(img).unsqueeze(0).to(device)
        feats = model.encode_image(tensor)
        feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats.cpu().numpy()[0]


def find_part_dirs(root: Path):
    """Yield (part_id, part_dir) for each subdir under root."""
    for entry in sorted(root.iterdir()):
        if entry.is_dir() and not entry.name.startswith("."):
            yield entry.name, entry


def find_images(part_dir: Path):
    for p in sorted(part_dir.iterdir()):
        if p.suffix.lower() in IMAGE_EXTS:
            yield p


def load_metadata(part_dir: Path) -> dict:
    meta_path = part_dir / "metadata.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text())
    except json.JSONDecodeError as exc:
        print(f"  ! bad metadata.json in {part_dir.name}: {exc}", file=sys.stderr)
        return {}


def build_index(
    catalog_root: Path,
    model_name: str = "ViT-B-32",
    pretrained: str = "openai",
    device: str = "cpu",
    rebuild: bool = False,
) -> Path:
    _lazy_imports()
    import numpy as np

    index_path = catalog_root / ".clip_index.npz"
    if index_path.exists() and not rebuild:
        print(f"Index already exists at {index_path}. Use --rebuild to regenerate.")
        return index_path

    print(f"Loading {model_name} / {pretrained} on {device}...")
    model, preprocess = load_model(model_name, pretrained, device)

    part_ids = []
    embeddings = []
    metadata = {}

    for part_id, part_dir in find_part_dirs(catalog_root):
        images = list(find_images(part_dir))
        if not images:
            print(f"  - {part_id}: no images, skip")
            continue
        feats = [embed_image(model, preprocess, p, device) for p in images]
        avg = np.mean(feats, axis=0)
        avg = avg / np.linalg.norm(avg)
        part_ids.append(part_id)
        embeddings.append(avg)
        metadata[part_id] = {
            "image_count": len(images),
            "images": [str(p.relative_to(catalog_root)) for p in images],
            **load_metadata(part_dir),
        }
        print(f"  + {part_id}: {len(images)} image(s)")

    if not part_ids:
        print("No parts indexed. Add subdirs with reference images.", file=sys.stderr)
        return index_path

    arr = np.stack(embeddings).astype("float32")
    np.savez_compressed(
        index_path,
        part_ids=np.array(part_ids),
        embeddings=arr,
        metadata=json.dumps(metadata).encode(),
        model_name=model_name,
        pretrained=pretrained,
    )
    print(f"\nWrote {len(part_ids)} embeddings → {index_path} ({arr.nbytes // 1024} KB)")
    return index_path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("catalog_root", type=Path, help="Folder with <part_id>/ subdirs")
    ap.add_argument("--model", default="ViT-B-32", help="OpenCLIP architecture (default ViT-B-32)")
    ap.add_argument("--pretrained", default="openai", help="OpenCLIP pretrained tag (default openai)")
    ap.add_argument("--device", default="cpu", help="cpu | cuda | mps (default cpu)")
    ap.add_argument("--rebuild", action="store_true", help="Re-embed even if index exists")
    args = ap.parse_args()

    if not args.catalog_root.is_dir():
        sys.exit(f"Not a directory: {args.catalog_root}")

    build_index(
        args.catalog_root,
        model_name=args.model,
        pretrained=args.pretrained,
        device=args.device,
        rebuild=args.rebuild,
    )


if __name__ == "__main__":
    main()

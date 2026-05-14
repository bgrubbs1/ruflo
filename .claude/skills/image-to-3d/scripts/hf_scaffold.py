"""Generate a rough 3D mesh from a single image via Hugging Face / Replicate.

This is a SCAFFOLD step — the output is a topology-bad rough mesh meant only
as a Blender reference layer. Final geometry comes from the bpy modeling
step that runs on top of this scaffold (which uses CAD-grade primitives).

Two backends, pick whichever the user has credentials for:

  - hf:  Hugging Face Inference API (TripoSR is small and free-tier viable)
  - replicate: Replicate (better for Hunyuan3D, paid per-call)

The script is HTTP-only — no local model download, no torch needed here.

Env vars:
    HF_TOKEN            for backend=hf
    REPLICATE_API_TOKEN for backend=replicate

Usage:
    python hf_scaffold.py <image.png> --backend hf --out /tmp/image-to-3d/scaffold.glb
    python hf_scaffold.py <image.png> --backend replicate --model tencent/hunyuan3d-2 --out out.glb
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


def _require_env(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        sys.exit(f"Missing env var: {name}")
    return v


def via_hf(image_path: Path, model_id: str, out_path: Path) -> None:
    """Call HF Inference API. TripoSR returns a binary .glb."""
    import requests

    token = _require_env("HF_TOKEN")
    url = f"https://api-inference.huggingface.co/models/{model_id}"
    headers = {"Authorization": f"Bearer {token}"}

    data = image_path.read_bytes()
    print(f"POST {url}  ({len(data)} bytes)")

    # Inference API may need to warm up the model; retry on 503 with backoff.
    for attempt in range(6):
        r = requests.post(url, headers=headers, data=data, timeout=180)
        if r.status_code == 200:
            content_type = r.headers.get("content-type", "")
            if "json" in content_type:
                sys.exit(f"Unexpected JSON response: {r.text[:500]}")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(r.content)
            print(f"Wrote {out_path}  ({len(r.content)} bytes)")
            return
        if r.status_code == 503:
            wait = 2 ** attempt
            print(f"  503 (loading), retry in {wait}s")
            time.sleep(wait)
            continue
        sys.exit(f"HF error {r.status_code}: {r.text[:500]}")
    sys.exit("HF model did not become ready after retries")


def via_replicate(image_path: Path, model_ref: str, out_path: Path) -> None:
    """Call Replicate. model_ref is owner/name[:version]."""
    import requests
    import base64

    token = _require_env("REPLICATE_API_TOKEN")
    img_b64 = base64.b64encode(image_path.read_bytes()).decode()
    image_data_url = f"data:image/png;base64,{img_b64}"

    # Allow caller to pass either name or name:version. If version missing,
    # use the alias endpoint (Replicate resolves to latest).
    if ":" in model_ref:
        owner_name, version = model_ref.split(":", 1)
        url = "https://api.replicate.com/v1/predictions"
        body = {"version": version, "input": {"image": image_data_url}}
    else:
        url = f"https://api.replicate.com/v1/models/{model_ref}/predictions"
        body = {"input": {"image": image_data_url}}

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    r = requests.post(url, headers=headers, json=body, timeout=60)
    if r.status_code not in (200, 201):
        sys.exit(f"Replicate create error {r.status_code}: {r.text[:500]}")
    pred = r.json()
    poll = pred["urls"]["get"]

    print(f"Replicate prediction {pred['id']} — polling...")
    while True:
        time.sleep(2)
        s = requests.get(poll, headers=headers, timeout=30).json()
        status = s.get("status")
        print(f"  status={status}")
        if status in ("succeeded", "failed", "canceled"):
            break

    if status != "succeeded":
        sys.exit(f"Replicate prediction {status}: {s.get('error')}")

    output = s.get("output")
    if isinstance(output, list):
        output = output[0] if output else None
    if not output:
        sys.exit("Replicate succeeded but no output URL")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {output}")
    bin_r = requests.get(output, timeout=300)
    bin_r.raise_for_status()
    out_path.write_bytes(bin_r.content)
    print(f"Wrote {out_path}  ({len(bin_r.content)} bytes)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path)
    ap.add_argument("--backend", choices=["hf", "replicate"], required=True)
    ap.add_argument("--model", default=None,
                    help="HF model id (default stabilityai/TripoSR) or Replicate owner/name[:version]")
    ap.add_argument("--out", type=Path, required=True, help="Output mesh path (.glb / .obj)")
    args = ap.parse_args()

    if not args.image.exists():
        sys.exit(f"image not found: {args.image}")

    if args.backend == "hf":
        model_id = args.model or "stabilityai/TripoSR"
        via_hf(args.image, model_id, args.out)
    else:
        model_ref = args.model or "tencent/hunyuan3d-2"
        via_replicate(args.image, model_ref, args.out)


if __name__ == "__main__":
    main()

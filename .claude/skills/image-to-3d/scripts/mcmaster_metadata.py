"""Convert an inventory CSV/JSON into per-part metadata.json files in the catalog.

McMaster-Carr (and most parts suppliers) don't expose a public metadata JSON
format. This helper bridges from whatever export you DO have to the catalog
structure that build_catalog_index.py expects:

    catalog_root/
        91290A115/
            ref.png
            metadata.json    ← we write this
            91290A115.step

Three input formats are supported. Pick whichever matches what you can export.

1) CSV (most common). Required columns:
     part_id, name
   Optional columns:
     description, cad_files (semicolon-separated), category, supplier_url, *
   Any extra column becomes a top-level key in metadata.json.

2) JSON list. Each entry must have at minimum `part_id` and `name`.

3) Folder scan (--scan). For each subdir in catalog_root, if metadata.json
   is missing, write a minimal one inferring `name` from the dir name.

Usage:
    python mcmaster_metadata.py <catalog_root> --csv parts.csv
    python mcmaster_metadata.py <catalog_root> --json parts.json
    python mcmaster_metadata.py <catalog_root> --scan
    python mcmaster_metadata.py <catalog_root> --csv parts.csv --overwrite
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Iterable


REQUIRED = {"part_id", "name"}


def _from_csv(path: Path) -> Iterable[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not REQUIRED.issubset(reader.fieldnames):
            sys.exit(f"CSV must have columns: {sorted(REQUIRED)} (got {reader.fieldnames})")
        for row in reader:
            yield {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items() if v not in ("", None)}


def _from_json(path: Path) -> Iterable[dict]:
    data = json.loads(path.read_text())
    if not isinstance(data, list):
        sys.exit("JSON input must be a top-level array of part objects")
    for entry in data:
        if not REQUIRED.issubset(entry):
            sys.exit(f"each JSON entry must include {sorted(REQUIRED)}; got {entry}")
        yield entry


def _normalize(entry: dict) -> dict:
    """Turn a flat row dict into the metadata.json shape."""
    out = {
        "part_id": entry.pop("part_id"),
        "name": entry.pop("name"),
    }
    if "description" in entry:
        out["description"] = entry.pop("description")
    if "cad_files" in entry:
        v = entry.pop("cad_files")
        if isinstance(v, str):
            out["cad_files"] = [s.strip() for s in v.split(";") if s.strip()]
        elif isinstance(v, list):
            out["cad_files"] = v
    # everything left becomes a passthrough
    for k, v in entry.items():
        out[k] = v
    return out


def _write_part(catalog: Path, part: dict, overwrite: bool) -> str:
    pid = part["part_id"]
    part_dir = catalog / pid
    part_dir.mkdir(parents=True, exist_ok=True)
    meta_path = part_dir / "metadata.json"
    if meta_path.exists() and not overwrite:
        return "skip"
    meta_path.write_text(json.dumps(part, indent=2))
    return "write"


def _scan(catalog: Path, overwrite: bool):
    for entry in sorted(catalog.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        meta_path = entry / "metadata.json"
        if meta_path.exists() and not overwrite:
            print(f"  - {entry.name}: metadata.json exists, skip")
            continue
        # Auto-detect CAD files in the part dir
        cad_exts = {".step", ".stp", ".f3d", ".obj", ".stl", ".iges", ".igs", ".dxf"}
        cad = sorted(p.name for p in entry.iterdir() if p.suffix.lower() in cad_exts)
        meta = {"part_id": entry.name, "name": entry.name.replace("_", " ")}
        if cad:
            meta["cad_files"] = cad
        meta_path.write_text(json.dumps(meta, indent=2))
        print(f"  + {entry.name}: wrote metadata.json ({len(cad)} CAD file(s))")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("catalog_root", type=Path)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--csv", type=Path, help="CSV file with part rows")
    src.add_argument("--json", type=Path, help="JSON array of part objects")
    src.add_argument("--scan", action="store_true", help="Scan existing subdirs, infer minimal metadata")
    ap.add_argument("--overwrite", action="store_true",
                    help="Replace existing metadata.json files (default: skip)")
    args = ap.parse_args()

    if not args.catalog_root.is_dir():
        sys.exit(f"not a directory: {args.catalog_root}")

    if args.scan:
        _scan(args.catalog_root, args.overwrite)
        return

    source = args.csv or args.json
    parser_fn = _from_csv if args.csv else _from_json
    written = 0
    skipped = 0
    for row in parser_fn(source):
        normalized = _normalize(dict(row))
        result = _write_part(args.catalog_root, normalized, args.overwrite)
        if result == "write":
            print(f"  + {normalized['part_id']}: {normalized.get('name', '')}")
            written += 1
        else:
            print(f"  - {normalized['part_id']}: skip (exists)")
            skipped += 1
    print(f"\nWrote {written}, skipped {skipped}.")


if __name__ == "__main__":
    main()

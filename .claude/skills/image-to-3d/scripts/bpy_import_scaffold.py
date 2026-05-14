"""Import a HF/Replicate scaffold mesh (.glb/.obj/.stl) as a Blender reference layer.

The scaffold is the rough mesh from TripoSR/Hunyuan3D — bad topology, not
the final geometry. We import it into a separate collection called "scaffold",
lock it (no accidental edits), wireframe-display it, and make it semi-transparent
so the parametric model being built on top is clearly visible.

This script is meant to be CONCATENATED before the user's model script:
    python run_bpy.py <model.py> --pre-import <scaffold.glb>

Or run standalone in Blender:
    blender --background --python bpy_import_scaffold.py -- <scaffold.glb> [--auto-scale]

Env / args:
    SCAFFOLD_PATH       (or first positional after `--`) path to mesh
    --auto-scale        scale scaffold to bounding box from analysis.md if present
                        (reads /tmp/image-to-3d/analysis.md for BBOX hints)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import bpy


SCAFFOLD_COLLECTION = "scaffold"


def _parse_argv():
    # When run via `blender --python script.py -- a b c`, sys.argv has the
    # blender args before `--` and ours after. runpy passes them straight.
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", default=os.environ.get("SCAFFOLD_PATH"))
    ap.add_argument("--auto-scale", action="store_true")
    return ap.parse_args(argv)


def _get_or_create_collection(name: str) -> bpy.types.Collection:
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


def _import_mesh(path: Path) -> list[bpy.types.Object]:
    ext = path.suffix.lower()
    before = set(bpy.data.objects)
    if ext == ".glb" or ext == ".gltf":
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".obj":
        # Blender 4+ uses bpy.ops.wm.obj_import; older versions used import_scene.obj.
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=str(path))
        else:
            bpy.ops.import_scene.obj(filepath=str(path))
    elif ext == ".stl":
        if hasattr(bpy.ops.wm, "stl_import"):
            bpy.ops.wm.stl_import(filepath=str(path))
        else:
            bpy.ops.import_mesh.stl(filepath=str(path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        sys.exit(f"unsupported scaffold format: {ext}")
    return [o for o in bpy.data.objects if o not in before]


def _reparent_to_collection(objs: list[bpy.types.Object], coll: bpy.types.Collection):
    for obj in objs:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        coll.objects.link(obj)


def _stylize_scaffold(objs: list[bpy.types.Object]):
    mat_name = "scaffold_ref"
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    if mat.node_tree:
        for node in list(mat.node_tree.nodes):
            mat.node_tree.nodes.remove(node)
        out = mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.4, 0.7, 1.0, 1.0)
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = 0.35
        mat.node_tree.links.new(bsdf.outputs[0], out.inputs[0])
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"

    for obj in objs:
        if obj.type != "MESH":
            continue
        obj.display_type = "WIRE"
        obj.show_in_front = True
        obj.hide_select = True
        if obj.data.materials:
            obj.data.materials[0] = mat
        else:
            obj.data.materials.append(mat)


def _bbox_from_analysis(path: Path) -> tuple[float, float, float] | None:
    """Best-effort parse of analysis.md for `X (width)`, `Y (depth)`, `Z (height)` mm."""
    if not path.exists():
        return None
    import re
    text = path.read_text()
    dims = {}
    for axis, label in (("x", "width"), ("y", "depth"), ("z", "height")):
        m = re.search(rf"{axis.upper()} \({label}\):\s*([\d.]+)", text, re.IGNORECASE)
        if m:
            dims[axis] = float(m.group(1))
    if {"x", "y", "z"} <= dims.keys():
        return dims["x"], dims["y"], dims["z"]
    return None


def _scale_to_bbox(objs: list[bpy.types.Object], target_mm: tuple[float, float, float]):
    import mathutils
    mesh_objs = [o for o in objs if o.type == "MESH"]
    if not mesh_objs:
        return
    xs, ys, zs = [], [], []
    for o in mesh_objs:
        for v in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(v)
            xs.append(w.x); ys.append(w.y); zs.append(w.z)
    cur = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    if min(cur) <= 0:
        return
    # bpy units are meters; target_mm in mm
    factors = [t / 1000.0 / c for t, c in zip(target_mm, cur)]
    f = sum(factors) / len(factors)  # uniform scale to preserve proportions
    for o in mesh_objs:
        o.scale = (o.scale[0] * f, o.scale[1] * f, o.scale[2] * f)


def main():
    args = _parse_argv()
    if not args.path:
        sys.exit("usage: bpy_import_scaffold.py <scaffold path> [--auto-scale]")
    path = Path(args.path)
    if not path.exists():
        sys.exit(f"scaffold not found: {path}")

    objs = _import_mesh(path)
    if not objs:
        sys.exit("import produced no objects")

    coll = _get_or_create_collection(SCAFFOLD_COLLECTION)
    _reparent_to_collection(objs, coll)
    _stylize_scaffold(objs)

    if args.auto_scale:
        bbox = _bbox_from_analysis(Path("/tmp/image-to-3d/analysis.md"))
        if bbox:
            _scale_to_bbox(objs, bbox)
            print(f"[image-to-3d] scaffold scaled to {bbox} mm")
        else:
            print("[image-to-3d] --auto-scale set but no bbox found in analysis.md")

    print(f"[image-to-3d] imported {len(objs)} object(s) into '{SCAFFOLD_COLLECTION}' collection")


if __name__ == "__main__":
    main()

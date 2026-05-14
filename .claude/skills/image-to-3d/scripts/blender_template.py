"""Blender parametric model template.

Run headlessly via vision_loop.sh, or interactively:
    blender --background --python model.py

Conventions enforced by the image-to-3d skill:
- All dimensions are named constants at the top so the critique loop can
  rewrite them without restructuring code.
- One function per primitive. Compose at the bottom.
- Apply transforms explicitly. Never depend on bpy.context.active_object
  unless the calling function just set it.
- Units: millimeters. Blender's internal unit is meters, so we scale.
"""

import math
import bpy

# ---------------------------------------------------------------------------
# PARAMETER BLOCK — the critique loop edits these.
# Add one constant per dimension that appeared in analysis.md.
# ---------------------------------------------------------------------------

# Bounding box (mm)
BBOX_X = 100.0
BBOX_Y = 60.0
BBOX_Z = 40.0

# Example feature params — replace with the ones from analysis.md
BORE_DIAMETER = 20.0
BORE_DEPTH = 35.0
WALL_THICKNESS = 4.0
FILLET_RADIUS = 2.0

# Mesh density
BEVEL_SEGMENTS = 4
CYLINDER_VERTS = 64

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

MM = 0.001  # mm → meters scale factor for Blender


def mm(v):
    """Convert mm to Blender meters."""
    return v * MM


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras,
                  bpy.data.lights):
        for item in list(block):
            block.remove(item)


def set_units_mm():
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "MILLIMETERS"
    scene.unit_settings.scale_length = 1.0


def add_box(name, size_xyz_mm, location_mm=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=tuple(mm(c) for c in location_mm))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = tuple(mm(d) for d in size_xyz_mm)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def add_cylinder(name, radius_mm, depth_mm, location_mm=(0, 0, 0), axis="Z"):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=CYLINDER_VERTS,
        radius=mm(radius_mm),
        depth=mm(depth_mm),
        location=tuple(mm(c) for c in location_mm),
    )
    obj = bpy.context.active_object
    obj.name = name
    if axis == "X":
        obj.rotation_euler = (0, math.pi / 2, 0)
    elif axis == "Y":
        obj.rotation_euler = (math.pi / 2, 0, 0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    return obj


def boolean(target, tool, op="DIFFERENCE"):
    """op ∈ {DIFFERENCE, UNION, INTERSECT}"""
    mod = target.modifiers.new(name=f"bool_{op}", type="BOOLEAN")
    mod.operation = op
    mod.object = tool
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(tool, do_unlink=True)


def add_bevel(obj, radius_mm, segments=BEVEL_SEGMENTS):
    mod = obj.modifiers.new(name="bevel", type="BEVEL")
    mod.width = mm(radius_mm)
    mod.segments = segments
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def recalc_normals(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")


# ---------------------------------------------------------------------------
# Model — REPLACE this section with primitives from analysis.md
# ---------------------------------------------------------------------------

def build():
    body = add_box("body", (BBOX_X, BBOX_Y, BBOX_Z))

    bore = add_cylinder(
        "bore",
        radius_mm=BORE_DIAMETER / 2,
        depth_mm=BORE_DEPTH + 1,  # +1 to ensure clean through-cut
        location_mm=(0, 0, BBOX_Z / 2 - BORE_DEPTH / 2),
    )
    boolean(body, bore, op="DIFFERENCE")

    add_bevel(body, FILLET_RADIUS)
    recalc_normals(body)
    return body


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    clear_scene()
    set_units_mm()
    model = build()
    print(f"[image-to-3d] built '{model.name}' bbox={tuple(model.dimensions)}")

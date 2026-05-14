"""Render four orthographic views of the current Blender scene.

Invoked by vision_loop.sh AFTER the user's model script has built the geometry.
Reads OUT_DIR from env (default /tmp/image-to-3d/renders).
"""

import math
import os
import sys

import bpy

OUT_DIR = os.environ.get("IMAGE_TO_3D_RENDERS", "/tmp/image-to-3d/renders")
RES = int(os.environ.get("IMAGE_TO_3D_RES", "1024"))
SAMPLES = int(os.environ.get("IMAGE_TO_3D_SAMPLES", "32"))

os.makedirs(OUT_DIR, exist_ok=True)


def scene_bbox():
    """Return (center, size) in Blender (meter) units for the visible mesh."""
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        raise RuntimeError("No mesh objects in scene")
    xs, ys, zs = [], [], []
    for o in objs:
        for v in o.bound_box:
            wv = o.matrix_world @ __import__("mathutils").Vector(v)
            xs.append(wv.x); ys.append(wv.y); zs.append(wv.z)
    cx, cy, cz = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2
    sx, sy, sz = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
    return (cx, cy, cz), (sx, sy, sz)


def setup_lighting():
    bpy.ops.object.light_add(type="SUN", location=(5, -5, 10))
    bpy.context.object.data.energy = 3.0
    bpy.ops.object.light_add(type="AREA", location=(-3, 3, 4))
    bpy.context.object.data.energy = 200
    bpy.context.object.data.size = 5


def add_camera(name, location, look_at):
    bpy.ops.object.camera_add(location=location)
    cam = bpy.context.object
    cam.name = name
    # point at look_at
    import mathutils
    direction = mathutils.Vector(look_at) - mathutils.Vector(location)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam


def render_view(name, cam):
    scene = bpy.context.scene
    scene.camera = cam
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_x = RES
    scene.render.resolution_y = RES
    scene.render.filepath = os.path.join(OUT_DIR, f"{name}.png")
    # Cycles if available, else Eevee for speed
    if "CYCLES" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]:
        scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
    try:
        scene.eevee.taa_render_samples = SAMPLES
    except Exception:
        pass
    bpy.ops.render.render(write_still=True)
    print(f"[image-to-3d] wrote {scene.render.filepath}")


def main():
    setup_lighting()
    center, size = scene_bbox()
    radius = max(size) * 2.2 + 0.001  # frame the object

    views = {
        "iso":   (center[0] + radius, center[1] - radius, center[2] + radius),
        "top":   (center[0],           center[1],           center[2] + radius * 1.4),
        "front": (center[0],           center[1] - radius * 1.4, center[2]),
        "right": (center[0] + radius * 1.4, center[1],           center[2]),
    }

    for name, loc in views.items():
        cam = add_camera(f"cam_{name}", loc, center)
        render_view(name, cam)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        sys.stderr.write(f"[image-to-3d] render error: {e}\n")
        sys.exit(1)

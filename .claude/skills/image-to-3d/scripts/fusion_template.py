"""Fusion 360 parametric model template.

Fusion has no headless mode. The user runs this from:
  Utilities ▸ Add-Ins ▸ Scripts and Add-Ins (Shift+S) ▸ My Scripts ▸ + ▸ paste this file ▸ Run

Conventions enforced by the image-to-3d skill:
- All dimensions are named constants at the top so the critique loop can
  rewrite them without restructuring code.
- Use the sketch → feature workflow (parametric), never raw BRep imports.
- All units in millimeters via adsk.core.ValueInput.createByString("xx mm").
- Each feature gets a meaningful name so the timeline is readable.

To export STEP for downstream use, set EXPORT_STEP_PATH below.
"""

import adsk.core
import adsk.fusion
import traceback

# ---------------------------------------------------------------------------
# PARAMETER BLOCK — the critique loop edits these.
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

# Set to a writable path to auto-export STEP after build, or None to skip.
EXPORT_STEP_PATH = None  # e.g. "/Users/me/Desktop/model.step"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def mm(v):
    """Wrap a millimeter scalar in Fusion's ValueInput."""
    return adsk.core.ValueInput.createByString(f"{v} mm")


def get_design():
    app = adsk.core.Application.get()
    return adsk.fusion.Design.cast(app.activeProduct), app.userInterface


def sketch_rect_centered(sketches, plane, width_mm, height_mm):
    sk = sketches.add(plane)
    lines = sk.sketchCurves.sketchLines
    half_w, half_h = width_mm / 2.0 / 10.0, height_mm / 2.0 / 10.0  # cm internally
    p0 = adsk.core.Point3D.create(-half_w, -half_h, 0)
    p1 = adsk.core.Point3D.create( half_w,  half_h, 0)
    lines.addTwoPointRectangle(p0, p1)
    return sk


def extrude_profile(features, profile, distance_mm, operation):
    inp = features.extrudeFeatures.createInput(profile, operation)
    inp.setDistanceExtent(False, mm(distance_mm))
    return features.extrudeFeatures.add(inp)


def add_fillet(features, edges, radius_mm):
    edge_col = adsk.core.ObjectCollection.create()
    for e in edges:
        edge_col.add(e)
    inp = features.filletFeatures.createInput()
    inp.addConstantRadiusEdgeSet(edge_col, mm(radius_mm), True)
    return features.filletFeatures.add(inp)


# ---------------------------------------------------------------------------
# Model — REPLACE this section with primitives from analysis.md
# ---------------------------------------------------------------------------

def build(design):
    root = design.rootComponent
    sketches = root.sketches
    features = root.features
    ops = adsk.fusion.FeatureOperations

    # 1. Base block
    sk_base = sketch_rect_centered(sketches, root.xYConstructionPlane, BBOX_X, BBOX_Y)
    sk_base.name = "sk_base"
    body_extrude = extrude_profile(
        features, sk_base.profiles.item(0), BBOX_Z, ops.NewBodyFeatureOperation
    )
    body_extrude.name = "ex_body"
    body = body_extrude.bodies.item(0)
    body.name = "body"

    # 2. Bore (cut from top face)
    top_face = None
    for f in body.faces:
        normal_ok, normal = f.evaluator.getNormalAtPoint(
            f.pointOnFace
        )
        if normal_ok and abs(normal.z - 1.0) < 1e-3:
            top_face = f
            break

    if top_face is not None:
        sk_bore = sketches.add(top_face)
        sk_bore.name = "sk_bore"
        circles = sk_bore.sketchCurves.sketchCircles
        circles.addByCenterRadius(
            adsk.core.Point3D.create(0, 0, 0),
            BORE_DIAMETER / 2.0 / 10.0,
        )
        bore_extrude = extrude_profile(
            features, sk_bore.profiles.item(0), -BORE_DEPTH, ops.CutFeatureOperation
        )
        bore_extrude.name = "ex_bore"

    # 3. Fillet top edges
    top_edges = []
    for e in body.edges:
        sp = e.startVertex.geometry
        ep = e.endVertex.geometry
        if abs(sp.z - BBOX_Z / 10.0) < 1e-3 and abs(ep.z - BBOX_Z / 10.0) < 1e-3:
            top_edges.append(e)
    if top_edges:
        add_fillet(features, top_edges, FILLET_RADIUS).name = "fl_top"


def export_step(design, path):
    if not path:
        return
    export_mgr = design.exportManager
    opts = export_mgr.createSTEPExportOptions(path)
    export_mgr.execute(opts)


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------

def run(_context):
    try:
        design, ui = get_design()
        if not design:
            adsk.core.Application.get().userInterface.messageBox(
                "Open a Fusion 360 design first."
            )
            return
        build(design)
        export_step(design, EXPORT_STEP_PATH)
        ui.messageBox("[image-to-3d] build complete")
    except Exception:
        ui = adsk.core.Application.get().userInterface
        ui.messageBox("Failure:\n{}".format(traceback.format_exc()))

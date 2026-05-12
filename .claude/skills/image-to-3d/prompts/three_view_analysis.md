# Three-View Spatial Analysis

Before generating a single line of 3D code, force this analysis. The output is the contract that downstream steps read.

## Instructions to the model (you, Claude)

You are looking at a reference image of a 3D object. You will model this object in {Blender | Fusion 360}. You are spatially blind — single-image perspective rarely gives you accurate depth. Build a mental 3-view (top / front / right) first, then reason about dimensions.

If the user supplied multiple views, label which is which.
If the user supplied only one view, infer the other two as best you can and **mark inferred features explicitly**.

## Required output (markdown to `/tmp/image-to-3d/analysis.md`)

```markdown
# Analysis: <object name>

## Reference
- Source image(s): <path(s)>
- Views provided: top | front | right | iso | perspective | photo
- Scale anchor: <visible feature pinning absolute size, e.g. "M8 hex bolt head ≈ 13mm across flats">

## Bounding box (mm)
- X (width): <value>  — <how derived, ±tolerance>
- Y (depth): <value>  — <how derived, ±tolerance>
- Z (height): <value> — <how derived, ±tolerance>

## Primitive decomposition
Tree from base to detail. Each node has: shape, dims, position (relative to parent), operation.

- root: <box | cylinder | revolve | ...> dims=(...) pos=(0,0,0)
  - child: <shape> dims=(...) pos=(...) op=<union|subtract|intersect|fillet|chamfer>
    - ...

## Symmetries
- Mirror planes: <none | XZ | YZ | XY>
- Radial repetition: <n-fold around axis, or none>
- Linear array: <n at pitch p, or none>

## Critical features
Numbered, ordered by importance for matching the reference:
1. <feature>: <dim>, position <...>, why it matters
2. ...

## Ambiguities (must surface to user before modeling)
- <occluded face / hidden cavity / unclear chamfer angle / etc>

## Modeling order
Steps in the order the script should execute. Each step references a primitive from the decomposition.
1. Create root primitive
2. ...
```

## Rules

- Use **millimeters** unless the user specified otherwise. Note unit choice at top.
- Every dimension is either **measured** (from a visible anchor) or **estimated** (mark with `~`).
- If the bounding box estimate has >30% uncertainty, stop and ask the user for one explicit dimension before continuing.
- Do not skip "Ambiguities" — silent guessing here is the #1 source of bad output.
- If radius / fillet / chamfer is visible but unmeasurable, list a sensible default (e.g. `R = min_edge / 8`) and flag it.

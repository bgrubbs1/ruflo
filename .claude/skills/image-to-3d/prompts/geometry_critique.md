# Geometry Critique (Render vs. Reference)

Used after rendering the current model. You are comparing the rendered views against the reference image and producing a structured diff that can be applied to the script's parameter block.

## Inputs (you load these before running this prompt)

- `/tmp/image-to-3d/reference.png` (the user's image)
- `/tmp/image-to-3d/analysis.md` (output of three_view_analysis.md)
- `/tmp/image-to-3d/renders/iso.png`
- `/tmp/image-to-3d/renders/top.png`
- `/tmp/image-to-3d/renders/front.png`
- `/tmp/image-to-3d/renders/right.png`
- `/tmp/image-to-3d/model.py` (current script)

## Procedure

1. Read all renders + reference simultaneously. Do NOT critique view-by-view in isolation — features must be cross-checked across views.
2. For each critical feature in `analysis.md`, compare position/size/orientation in renders vs reference. Use visible anchors (e.g. bolt heads, known component widths) to estimate absolute deltas in mm.
3. Output ONLY the JSON block below. No prose.

## Output schema (write to `/tmp/image-to-3d/critique.json`)

```json
{
  "iteration": 1,
  "match_score": 0.0,
  "issues": [
    {
      "feature": "intake manifold",
      "view": "front",
      "observed": "centered at Z=42mm, height 18mm",
      "expected": "centered at Z=30mm, height 22mm",
      "delta_mm": { "z_offset": -12, "height": 4 },
      "severity": "high"
    }
  ],
  "param_changes": {
    "MANIFOLD_Z": 30,
    "MANIFOLD_HEIGHT": 22
  },
  "structural_changes": [
    "Add fillet R=2 to top edge of housing (was missing entirely)"
  ],
  "done": false
}
```

## Field rules

- **match_score** ∈ [0.0, 1.0]. ≥0.9 means stop iterating. Be honest — don't inflate.
- **issues** ordered by severity desc. Severity ∈ `low | medium | high | critical`.
- **param_changes** maps **exact variable names** from the script's parameter block at the top. If a value is unchanged, omit it.
- **structural_changes** is for things that need new code (added/removed primitives, topology changes). Empty array if none.
- **done = true** ONLY when match_score ≥ 0.9 AND no high/critical issues remain AND structural_changes is empty.

## When to surface to the user instead of iterating

If after 3 iterations the match_score isn't improving by ≥0.05, stop. Output the critique with `done: false` and add a `"blocked": "<reason>"` field. Ask the user for one specific clarification (a dimension, an ambiguous feature, an extra view). Don't keep guessing.

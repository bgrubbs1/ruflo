---
name: "Image to 3D Model"
description: "Turn a dropped isometric drawing, orthographic view, or reference photo into a 3D model in Blender or Fusion 360. Use when the user attaches an image of a part, mechanical assembly, or object and asks to model it, recreate it, or build it in 3D. Includes a vision feedback loop that renders the model and self-corrects against the reference."
---

# Image to 3D Model

Bridges the spatial reasoning gap: instead of one-shot script generation, this skill enforces an analyze → generate → render → critique → iterate loop so the 3D output actually matches the reference image.

## When to use

Activate when the user does any of the following:
- Drops an isometric, orthographic (top/side/front), or perspective image and asks to "model this", "make this in Blender", "build this in Fusion", "recreate", "3D print this", or similar.
- Pastes a CAD screenshot, engineering drawing, or photo of a mechanical part.
- Asks for `.blend`, `.stl`, `.obj`, `.step`, or `.f3d` output from a picture.

If the user only wants a 2D sketch, image edit, or text description, **do not** activate.

## Prerequisites

- **Blender path**: Blender 3.6+ on PATH as `blender`, or known absolute path. Verify with `blender --version`.
- **Fusion 360**: Desktop app (Mac/Windows). Fusion has no headless mode — script must be run manually via `Utilities → Add-Ins → Scripts and Add-Ins → +`.
- **Python 3.10+** for the orchestrator side (no extra deps).

If Blender isn't installed and the user wants Blender output, tell them and offer Fusion-only mode or stop. Don't fabricate paths.

### Working directory by OS

The skill writes intermediate files (analysis, renders, critique) to a work dir. Pick the right default for the host OS:

| OS | Default `WORK` | Override |
|---|---|---|
| macOS / Linux / WSL / Git Bash | `/tmp/image-to-3d` | `IMAGE_TO_3D_WORK=...` |
| Windows (native PowerShell) | `$env:TEMP\image-to-3d` | `$env:IMAGE_TO_3D_WORK = ...` |

All paths below shown as `/tmp/image-to-3d/...` for brevity — substitute the Windows path when running natively.

## The Workflow (do not skip steps)

### Step 1 — Three-view analysis (BEFORE writing code)

LLMs are spatially blind on a single 2D image. Force a structured analysis pass first using the prompt in `prompts/three_view_analysis.md`. Output must include:

1. **Bounding box** in mm (X, Y, Z) — best estimate with reasoning.
2. **Primitive decomposition** — list the object as a tree of primitives (box, cylinder, fillet, hole, extrusion, sweep, loft, boolean).
3. **Symmetries** — mirror planes, radial repetition, arrays.
4. **Reference units & scale anchor** — what visible feature pins absolute size (a bolt head, a hand, a known component).
5. **Ambiguities** — what is hidden / occluded. Surface these to the user **before** modeling, don't guess silently.

Write the analysis to `/tmp/image-to-3d/analysis.md` so subsequent steps can read it.

### Step 2 — Pick the target

Default to whichever tool the user named. If unspecified, ask once:

- **Blender** — mesh modeling, organic shapes, visualization, fast iteration. Full automated vision loop available.
- **Fusion 360** — parametric CAD, manufacturing, holes/threads, fillets with engineering tolerances. Manual loop (user re-screenshots).

For mechanical / "engineering" / "to-print" / "bolts and threads" → prefer Fusion.
For "render this", "game asset", "sculpt", "organic" → prefer Blender.

### Step 3 — Generate the script

Copy the matching template into the project workspace, then edit it:

- Blender: `scripts/blender_template.py` → `/tmp/image-to-3d/model.py`
- Fusion: `scripts/fusion_template.py` → `/tmp/image-to-3d/fusion_script.py`

**Hard rules for the script:**
- All dimensions as named variables at the top (BORE_DIAMETER, DECK_HEIGHT…) so the critique step can rewrite numbers without rewriting structure.
- Use the primitive decomposition from Step 1 — one function per primitive, composed at the bottom.
- Apply transforms with explicit pivot + axis. Never rely on the active selection.
- Mesh normals consistent (Blender: `bpy.ops.object.shade_smooth()` only after `recalculate_outside`).
- For Fusion: parametric sketches → extrude/revolve/loft. Never raw mesh import for CAD work.

### Step 4 — Render + critique (vision feedback loop)

**Blender (automated):**

```bash
# macOS / Linux / WSL / Git Bash
bash scripts/vision_loop.sh /tmp/image-to-3d/model.py /tmp/image-to-3d/reference.png
```

```powershell
# Windows native PowerShell
pwsh -File scripts\vision_loop.ps1 -Model $env:TEMP\image-to-3d\model.py -Reference $env:TEMP\image-to-3d\reference.png
```

Both wrappers render four views (iso, top, front, right) into `<WORK>/renders/`, then you read them with the Read tool and compare against the reference using `prompts/geometry_critique.md`.

Critique output is a JSON delta: `{ "issues": [...], "param_changes": { "BORE_DIAMETER": 14.2 } }`. Apply the param changes to the script via Edit, re-render. Stop when no issues remain or after 5 iterations (whichever first). Surface remaining issues to the user — don't claim success on a mismatched model.

**Fusion (manual):**

Fusion can't render headless. Give the user the script and a checklist:
1. Open Fusion → Utilities → Scripts and Add-Ins → +.
2. Paste `/tmp/image-to-3d/fusion_script.py`.
3. Run, then capture a screenshot (Shift+N for orbit view) and drop it back into chat.
4. You then run the critique prompt against their screenshot + the reference, propose param changes, and edit the script. They re-run.

### Step 5 — Export

- Blender: `.blend` always, plus user-requested format (`.stl` / `.obj` / `.glb` / `.fbx`). Write to `/tmp/image-to-3d/output/`.
- Fusion: emit `.f3d` save + `.step` export commands in the script body. The user runs them.

Tell the user the absolute paths.

## Optional: Image-to-3D scaffold

For organic / sculpted shapes (not engineering parts), suggest TripoSR or Hunyuan3D-2.1 as a **scaffold-only** pre-step: generate a rough `.glb`, import into Blender as a reference layer, then write precise modeling code on top. Never deliver the raw scaffold as the final result — it has no clean topology.

## Output contract

When done, reply with:

```
Reference: <path>
Target: blender | fusion360
Script: <path>
Renders: <paths>  (Blender only)
Output: <path>    (or instructions for Fusion)
Iterations: N
Open issues: <list, or "none">
```

## Files in this skill

| File | Purpose |
|---|---|
| `prompts/three_view_analysis.md` | Structured analysis prompt — run before any code |
| `prompts/geometry_critique.md` | Render-vs-reference diff prompt — drives iteration |
| `scripts/blender_template.py` | Parametric bpy starter with named dimensions |
| `scripts/blender_render.py` | Headless 4-view renderer invoked by Blender |
| `scripts/vision_loop.sh` | Bash wrapper: runs model.py then renders, all headless (macOS/Linux/WSL) |
| `scripts/vision_loop.ps1` | PowerShell wrapper: same as above for native Windows |
| `scripts/fusion_template.py` | Fusion 360 parametric script starter |

## Anti-patterns (do not do)

- ❌ Generate a 200-line bpy script from one image without the Step 1 analysis. It will be wrong.
- ❌ Claim "done" without rendering and comparing.
- ❌ Hard-code magic numbers throughout the script. Use named params at the top.
- ❌ For Fusion, generate mesh imports when the user wants parametric CAD.
- ❌ Silently invent dimensions for occluded features. Ask the user.

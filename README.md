# floor-plan-analyzer

**Turn a PDF, screenshot, or photo of a floor plan into a to-scale, layered SVG
working drawing — and an editable JSON model you can keep changing.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Renderer: no dependencies](https://img.shields.io/badge/renderer-no%20dependencies-brightgreen.svg)

This is a [Claude Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview):
a packaged workflow that Claude follows when you hand it a floor plan. Show it a
plan — a builder's PDF, a listing screenshot, a photo of a page — and ask for a
drawing.

<p align="center">
  <img src="examples/sample_cottage.png" width="470"
       alt="A rendered floor plan: walls, doors with swing arcs, windows, stairs marked UP, a tub, room names with square footages, dimension lines reading 24'-0&quot; and 20'-0&quot;, and a scale bar.">
</p>

## The two files you get back

| | |
|---|---|
| **`plan.svg`** | A layered vector drawing where **1 SVG unit = 1 inch**, so distances measured in the file are real distances. |
| **`plan.json`** | The geometry model the SVG was rendered from — the editable source of truth. Move a wall by editing the JSON and re-rendering, not by redrawing vectors. |

Read out of the source plan: walls with their thickness, doors with swing
direction, windows, open passages, stairs, fixed fixtures (counters, baths,
closets, fireplaces), room names with computed areas, and the plan's own printed
dimensions reproduced as dimension lines.

## How it works

The hard part of digitizing a floor plan is not drawing it — it's reading it
correctly. The skill separates those two jobs, and never hand-writes SVG:

![The workflow: a floor plan in PDF, photo, or scan form feeds four steps — transcribe with tile_image.py, calibrate, model against schema.md, render and check with render_floorplan.py — where checking loops back into the model because every warning is a model bug. The outputs are plan.svg and plan.json.](docs/media/pipeline.svg)

### Why the output can be trusted

**Printed dimensions are ground truth.** Scans and photos are distorted; the
numbers printed on them are not. When a wall is labeled 12'-6", the model says
150 inches no matter what the pixels suggest. Pixel measurement only fills the
gaps between printed numbers.

**Transcribe before drawing.** Extraction errors come from working off a memory
of the image instead of a written inventory of it. Every printed dimension, room
name, door, and window gets written down at full resolution first.

**The renderer checks the arithmetic.** Because the model reproduces the plan's
printed dimension strings verbatim, the script can cross-check them against the
geometry they label — which catches transcription and scale mistakes
mechanically, before you ever look at the drawing:

```console
$ python scripts/render_floorplan.py plan.json --validate-only
WARNING: opening #0 (door) at [60, 232] is 8.0 in from the nearest wall centerline - it will not cut a wall. Move it onto a wall.
WARNING: dimension #0 text "23'-0"" = 276.0 but the points are 288.0 apart (24'-0"). Fix the geometry or the text.
validated: 2 warning(s)
```

Then the drawing goes next to the original for a room-by-room comparison, and
the loop repeats until they agree.

## The SVG is built to be edited

Output is grouped into named layers, so the drawing opens cleanly in Figma,
Illustrator, or Inkscape and you can work on one class of thing at a time:

![Eight panels of the sample plan. Seven isolate one layer each — walls, openings, rooms, fixtures, dimensions, labels, annotations — against a ghosted copy of the whole drawing; the eighth shows all layers combined.](docs/media/layers.svg)

<sub>Room fills are tinted here for visibility; they default to `none`.</sub>

## Install

**Claude Code** — clone the repo into your skills directory:

```bash
git clone https://github.com/reminiscent-io/floor-plan-analyzer.git \
  ~/.claude/skills/floor-plan-analyzer
```

Use `.claude/skills/` inside a project instead to scope it to that project.

**Claude apps** — upload [`floor-plan-analyzer.skill`](floor-plan-analyzer.skill)
(the packaged bundle: `SKILL.md`, `scripts/`, `references/`) under
Settings → Capabilities → Skills.

Then hand Claude a plan:

> Here's the floor plan for our apartment — recreate it as an SVG I can measure.

> Turn this listing screenshot into a to-scale drawing so I can plan furniture.

## Use it without Claude

The renderer is a standalone script; nothing about it needs an AI to run.

```bash
# model -> layered SVG (+ optional PNG preview)
python scripts/render_floorplan.py examples/sample_cottage.json \
  -o plan.svg --png preview.png

# check a model without writing output
python scripts/render_floorplan.py plan.json --validate-only

# cut an image into tiles so small dimension text can be read
python scripts/tile_image.py plan.png --out tiles              # 3x3 grid
python scripts/tile_image.py plan.png --crop 800 200 600 500 --out tiles
```

## Editing a plan

Everything lives in the JSON model. Walls are centerlines with a thickness,
openings sit on those centerlines, dimensions carry the text the plan printed:

```json
{
  "title": "Sample Cottage - First Floor",
  "units": "in",
  "walls": [
    {"from": [0, 0], "to": [288, 0], "thickness": 6},
    {"from": [180, 0], "to": [180, 240], "thickness": 4.5}
  ],
  "rooms": [
    {"name": "Bedroom", "polygon": [[180,0],[288,0],[288,140],[180,140]]}
  ],
  "openings": [
    {"type": "door", "center": [180, 60], "width": 32, "hinge": "start", "swing": "right"},
    {"type": "window", "center": [90, 0], "width": 48}
  ],
  "dimensions": [
    {"from": [0, 240], "to": [288, 240], "offset": 28, "text": "24'-0\""}
  ]
}
```

Widen a doorway, move a partition, add a fixture — change the numbers, re-run the
renderer, and the drawing stays consistent and to scale. The full format,
including fixtures, labels, and units in centimeters, is in
[`references/schema.md`](references/schema.md).

## Requirements

- **Python 3** — the renderer uses only the standard library.
- **[Pillow](https://pypi.org/project/Pillow/)** — for `tile_image.py`, the
  reading step (`pip install pillow`).
- **`pdftoppm`** (poppler-utils) — only for PDF input.
- **`cairosvg`** or **`rsvg-convert`** — only for `--png` previews. SVG output
  needs neither, and the script says so instead of failing when they're absent.

## Repo layout

```
SKILL.md                     the workflow Claude follows
references/schema.md         the geometry model format, with a worked example
scripts/render_floorplan.py  JSON model -> layered to-scale SVG, with validation
scripts/tile_image.py        tile/crop an image for full-resolution reading
examples/                    a small synthetic plan: model, SVG, and render
docs/make_media.py           regenerates the README figures
floor-plan-analyzer.skill    packaged skill bundle
```

## Development

The example render and both README figures are generated from what's in the
repo, so they can't drift from the code:

```bash
python scripts/render_floorplan.py examples/sample_cottage.json \
  -o examples/sample_cottage.svg
python docs/make_media.py

# rebuild the installable bundle after changing the skill
git archive --format=zip --prefix=floor-plan-analyzer/ HEAD \
  SKILL.md scripts references > floor-plan-analyzer.skill
```

Issues and pull requests are welcome.

## License

MIT — see [LICENSE](LICENSE).

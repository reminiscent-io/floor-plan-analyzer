---
name: floor-plan-analyzer
description: Analyze a floor plan from a PDF, image, screenshot, or photo and recreate it as a to-scale, layered SVG working drawing (walls, doors, windows, fixtures, room labels, dimensions) plus an editable JSON geometry model. Use this whenever the user shares a floor plan, house plan, apartment layout, room diagram, or blueprint and wants it digitized, recreated, vectorized, cleaned up, measured, or used for planning furniture, renovations, or space changes - even if they never say "SVG". Any request shaped like "turn this floor plan into..." or "here's my floor plan, help me..." should use this skill.
compatibility: Requires Python 3 with Pillow. pdftoppm (poppler-utils) for PDF input. cairosvg or rsvg-convert for PNG previews (pip install cairosvg if missing).
---

# Floor Plan Analyzer

Turn a picture of a floor plan into a to-scale digital drawing. The output is
two files that travel together:

- `<name>.svg` - a layered, to-scale vector drawing. 1 SVG unit = 1 inch, so
  anyone (including future you) can measure real distances directly in it.
- `<name>.json` - the geometry model the SVG is rendered from. This is the
  editable source of truth: to move a wall later, edit the JSON and re-render.

Never hand-write the SVG. Author the JSON model, then render it with
`scripts/render_floorplan.py`. This keeps output consistent, keeps the
drawing editable, and gives you free validation.

## Principles

1. **Printed dimensions are ground truth.** Scanned and photographed plans
   are distorted; the numbers printed on them are not. When a wall says
   12'-6", the model says 150 inches, even if pixels suggest otherwise.
   Pixel measurement is only for filling gaps between printed numbers.
2. **Transcribe before you draw.** Extraction errors come from working from
   memory of the image. Read the whole plan first and write down what it
   says; only then build geometry.
3. **Verify by looking.** After rendering, put the recreation next to the
   original and compare like a human would. One honest comparison pass
   catches more than any amount of care during authoring.

## Workflow

### 1. Prepare the input

- PDF: convert at high resolution, one image per page:
  `pdftoppm -png -r 300 plan.pdf page`
- Image/screenshot/photo: use as-is.
- Multi-floor plans: treat each floor as its own model + SVG. Photos taken
  at an angle have perspective distortion - lean even harder on printed
  dimensions, and tell the user recreation accuracy depends on them.

### 2. Read the plan and transcribe

View the full image first for overall structure. Then cut it into tiles and
read every one at full resolution:

```bash
python <skill>/scripts/tile_image.py plan.png --out tiles   # then view each tile
```

Build a written inventory as you go (a scratch markdown file works well):

- Every printed dimension, verbatim, with what it measures
- Every room name and any area figures
- Per wall: doors (with swing direction), windows, openings
- Fixtures: stairs (UP/DN), kitchen/bath fixtures, closets, built-ins
- Wall thickness if discernible; scale notation if printed

Dimension text is small and dense - it is the single most common thing to
misread or miss. If a number is illegible even in tiles, crop tighter with
`--crop X Y W H`. Still illegible: mark it unknown in the inventory and
estimate later; never invent a plausible-looking number.

### 3. Calibrate scale

Establish pixels-per-inch from the LONGEST printed dimension you can find
(longest = smallest relative error), using tile origins to map tile pixels
back to original pixels. Cross-check against a second printed dimension in
the other axis; they should agree within a few percent. Use the calibration
to size anything without a printed number, then snap to sensible increments
(nearest 0.5", or 1" for long runs).

Make the numbers reconcile: interior room dimensions + wall thicknesses must
sum to overall dimensions. When they don't, printed overall dimensions win,
and the slack goes into the least-certain interior measurement. Note the
wall thickness you settled on (typical: 6" exterior, 4.5" interior).

If the plan has NO printed dimensions, calibrate from a standard feature -
an entry door is almost always 36" (interior doors 30-32") - and say
prominently in your reply that the drawing is estimated from standard door
width, not stated dimensions.

### 4. Author the model

Write `<name>.json` following `references/schema.md` (read it now if you
haven't). Author in this order, checking each against your inventory:

1. Exterior shell (wall centerlines; corners share endpoints)
2. Interior partitions (run centerlines through junctions)
3. Rooms (polygons, names, `label_pos` where the centroid is bad)
4. Openings (doors with hinge/swing matching the source's arcs, windows,
   passages) - centers must sit on wall centerlines
5. Fixtures (stairs, counters, tubs, etc.)
6. Dimensions - reproduce the plan's printed dimension strings verbatim in
   `text`; the renderer cross-checks them against your geometry, which is
   your best automated defense against transcription and scale errors

### 5. Render and fix warnings

```bash
python <skill>/scripts/render_floorplan.py <name>.json -o <name>.svg --png preview.png
```

Every warning is a probable model bug (opening off its wall, dimension text
disagreeing with geometry). Fix the model and re-render until clean, or be
able to say exactly why a warning is acceptable.

### 6. Compare against the original

View `preview.png` and the source image together and walk this checklist:

- Room count, names, and adjacency match
- Proportions look right (a room that reads long-and-narrow in the source
  must read long-and-narrow in the recreation)
- Every door present, swinging the same way as the source
- Every window present, on the correct wall segment
- Stairs, major fixtures, and labels present and placed sensibly
- No colliding or orphaned text

Fix the model, re-render, re-compare. Iterate until a fresh look finds no
discrepancies - typically 1-3 passes. Do not skip this step even when
authoring felt clean; it exists because authoring always feels clean.

### 7. Deliver

Deliver the SVG and the JSON model together, and tell the user:

- What scale means here (1 unit = 1 inch; distances in the SVG are real)
- Anything estimated rather than read (unlabeled walls, assumed thickness)
- Anything illegible or ambiguous in the source, and what you assumed
- That edits (moving walls, adding furniture) are best made in the JSON,
  re-rendering with the script

## Layer conventions (produced by the renderer)

`rooms` (fills), `walls`, `openings`, `fixtures`, `dimensions`, `labels`,
`annotations` (title, scale bar). These named groups make the SVG directly
editable in Figma/Illustrator - preserve them if you post-process the file.

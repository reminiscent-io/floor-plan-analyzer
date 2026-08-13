# Floor plan model schema

The model is a single JSON file describing one floor. Author every coordinate
in real-world units (inches by default), y increasing downward, exactly as the
plan appears on screen. The renderer (`scripts/render_floorplan.py`) turns
this into the SVG; you never write SVG by hand.

Multi-floor plans get one JSON + one SVG per floor.

## Top level

```json
{
  "title": "First Floor - 12 Maple Ln",
  "units": "in",
  "rooms": [],
  "walls": [],
  "openings": [],
  "fixtures": [],
  "dimensions": [],
  "labels": []
}
```

- `units`: `"in"` (default, labels render as ft-in, areas as sq ft) or
  `"cm"` (labels render as meters, areas as m²). Pick one and author every
  coordinate in it.
- `title`: rendered top-left. Include the floor name and source if known.

## walls

Straight segments along the wall **centerline**, with thickness.

```json
{"from": [0, 0], "to": [288, 0], "thickness": 6}
```

- Typical thickness: exterior 6, interior 4.5 (inches). Measure from the plan
  when legible (compare overall vs. room-interior dimensions).
- Walls that meet must share an endpoint (within 1 unit) - the renderer
  patches corners at shared endpoints. Run centerlines through junctions:
  a T-junction is the through-wall drawn full length plus the branch wall
  ending on the through-wall's centerline.
- Approximate a curved wall with several short segments and note it.

## rooms

Interior region of each room, for the name label, area figure, and optional
fill. Use the wall centerline rectangle/polygon of the room - small overlap
under walls is fine and invisible.

```json
{"name": "Living Room", "polygon": [[0,0],[180,0],[180,240],[0,240]],
 "label_pos": [90, 110], "show_area": true, "fill": "none"}
```

- `label_pos` optional (defaults to the polygon centroid). Set it when the
  centroid lands on a fixture or outside an L-shaped room.
- `show_area` defaults to true; area is computed from the polygon.

## openings

Doors, windows, and open passages. Each one clears a gap in the wall it sits
on, so its `center` must lie ON a wall centerline (the renderer warns
otherwise, and finds the wall - and its thickness and direction -
automatically).

```json
{"type": "door", "center": [60, 240], "width": 32, "hinge": "start", "swing": "left"}
{"type": "window", "center": [90, 0], "width": 48}
{"type": "opening", "center": [180, 190], "width": 60}
```

- `width`: the clear opening along the wall. Common doors: 24-36 (30/32
  typical interior, 36 typical entry). If no dimension is printed, use the
  door symbol's drawn width via your pixel calibration.
- Door orientation: stand at the opening's **start end** (the end toward the
  wall's `from` point) facing along the wall. `hinge` is `"start"` or
  `"end"` - which jamb holds the hinge. `swing` is `"left"` or `"right"` -
  which side of the wall the door opens into (screen sense: for a wall drawn
  left-to-right, `"right"` swings toward the bottom of the screen). Match the
  arc drawn on the source plan; verify in the visual check.
- `angle` (degrees) and `wall_thickness` can be set explicitly but are
  normally inferred from the nearest wall.

## fixtures

Built-ins and fixed elements: stairs, counters, islands, tubs, showers,
toilets, sinks, closets, fireplaces, appliances. Give exactly one shape:

```json
{"type": "tub", "rect": [256, 150, 30, 60], "label": "Tub"}
{"type": "sink", "ellipse": [200, 155, 9, 7]}
{"type": "counter", "polygon": [[180,0],[288,0],[288,25],[180,25]], "label": "Counter"}
{"type": "stairs", "rect": [8, 8, 40, 110], "label": "UP"}
```

- `rect` is `[x, y, w, h]`; `ellipse` is `[cx, cy, rx, ry]`.
- `angle` rotates the shape about its center for non-orthogonal fixtures.
- `stairs` get treads and a direction arrow automatically (arrow points
  toward the rect's top/left end of the long axis; set `"reverse": true` to
  flip). Label it `"UP"` or `"DN"` as the plan shows.
- Anything without special handling renders as a light gray outline - that is
  the intent: fixtures are context, not the star.

## dimensions

Dimension lines with extension lines, tick marks, and text.

```json
{"from": [0, 240], "to": [288, 240], "offset": 28, "text": "24'-0\""}
```

- `offset`: perpendicular distance from the measured points to the dimension
  line. Positive is to the RIGHT of the from→to direction (screen sense);
  use the sign that pushes the line outside the building. 24-32 reads well.
- `text` optional. When present, USE THE PLAN'S PRINTED TEXT verbatim - the
  renderer parses it and warns if it disagrees with the point geometry by
  more than 2%, which catches transcription and scale errors. When absent,
  the true measured length is rendered.
- Reproduce at minimum the overall dimensions on two perpendicular sides,
  plus the printed room dimensions you relied on.

## labels

Free-floating text for anything else (closet names, "OPEN TO BELOW", etc.).

```json
{"text": "Pantry", "pos": [30, 40], "size": 8, "angle": 0}
```

## Complete minimal example

A 24' x 20' cottage, one bedroom, one bath:

```json
{
  "title": "Sample Cottage - First Floor",
  "units": "in",
  "walls": [
    {"from": [0, 0], "to": [288, 0], "thickness": 6},
    {"from": [288, 0], "to": [288, 240], "thickness": 6},
    {"from": [288, 240], "to": [0, 240], "thickness": 6},
    {"from": [0, 240], "to": [0, 0], "thickness": 6},
    {"from": [180, 0], "to": [180, 240], "thickness": 4.5},
    {"from": [180, 140], "to": [288, 140], "thickness": 4.5}
  ],
  "rooms": [
    {"name": "Living Room", "polygon": [[0,0],[180,0],[180,240],[0,240]]},
    {"name": "Bedroom", "polygon": [[180,0],[288,0],[288,140],[180,140]]},
    {"name": "Bath", "polygon": [[180,140],[288,140],[288,240],[180,240]]}
  ],
  "openings": [
    {"type": "door", "center": [60, 240], "width": 36, "hinge": "start", "swing": "right"},
    {"type": "window", "center": [90, 0], "width": 48},
    {"type": "window", "center": [288, 70], "width": 36},
    {"type": "door", "center": [180, 60], "width": 32, "hinge": "start", "swing": "right"},
    {"type": "door", "center": [230, 140], "width": 28, "hinge": "end", "swing": "right"}
  ],
  "fixtures": [
    {"type": "tub", "rect": [256, 150, 30, 60], "label": "Tub"},
    {"type": "sink", "ellipse": [200, 158, 9, 7]},
    {"type": "stairs", "rect": [8, 8, 40, 110], "label": "UP"}
  ],
  "dimensions": [
    {"from": [0, 240], "to": [288, 240], "offset": 28, "text": "24'-0\""},
    {"from": [288, 0], "to": [288, 240], "offset": -28, "text": "20'-0\""},
    {"from": [0, 0], "to": [180, 0], "offset": -28, "text": "15'-0\""}
  ]
}
```

#!/usr/bin/env python3
"""Regenerate the figures used by README.md into docs/media/.

    python docs/make_media.py

Both figures are derived from the repo itself: the layer breakdown is built
from the real example render, so it cannot drift from what the renderer
actually produces.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE_SVG = os.path.join(ROOT, "examples", "sample_cottage.svg")
MEDIA = os.path.join(ROOT, "docs", "media")

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
INK, GRAY, LINE, BLUE, TINT = "#111418", "#5b6472", "#d8dde5", "#3d6bb3", "#f6f8fb"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write(name, body, size):
    path = os.path.join(MEDIA, name)
    os.makedirs(MEDIA, exist_ok=True)
    with open(path, "w") as fh:
        fh.write(body)
    print(f"wrote {os.path.relpath(path, ROOT)} ({size[0]:.0f} x {size[1]:.0f})")


# ------------------------------------------------------------------ layers --

LAYER_CAPTIONS = {
    "walls": "centerlines with real thickness",
    "openings": "doors with swing, windows, passages",
    "rooms": "region polygons, names, areas",
    "fixtures": "stairs, baths, counters, closets",
    "dimensions": "the plan's printed measurements",
    "labels": "room names and free text",
    "annotations": "title and scale bar",
}
LAYER_ORDER = ["walls", "openings", "rooms", "fixtures", "dimensions", "labels",
               "annotations"]


def parse_layers(path):
    """Split a rendered plan SVG into its top-level <g id="..."> groups."""
    lines = open(path).read().split("\n")
    vb = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', lines[0])
    view = [float(v) for v in vb.groups()]
    layers, name, buf = {}, None, []
    for line in lines:
        if name is None:
            m = re.match(r'<g id="([a-z]+)">$', line)
            if m:
                name, buf = m.group(1), []
            continue
        if line == "</g>":
            layers[name], name = "\n".join(buf), None
        else:
            buf.append(line)
    return view, layers


def build_layers():
    (vx, vy, vw, vh), layers = parse_layers(EXAMPLE_SVG)
    missing = [n for n in LAYER_ORDER if n not in layers]
    if missing:
        sys.exit(f"layers missing from {EXAMPLE_SVG}: {missing}")

    # Room polygons render with fill:none by default, which would leave the
    # rooms panel looking empty. Tint them so the panel shows what the layer holds.
    rooms_shown = layers["rooms"].replace(
        'fill="none" stroke="none"',
        'fill="#7aa9e0" fill-opacity="0.32" stroke="#5b8ec4" stroke-width="1.6"')
    everything = "\n".join(layers[n] for n in
                           ["rooms", "walls", "openings", "fixtures", "dimensions",
                            "labels", "annotations"])

    COLS, ROWS = 4, 2
    CW = 196.0                     # panel width
    CH = CW * vh / vw              # keep the drawing's aspect ratio
    GX, GY, CAP, M = 22.0, 20.0, 40.0, 24.0
    W = M * 2 + COLS * CW + (COLS - 1) * GX
    H = M * 2 + ROWS * (CH + CAP) + (ROWS - 1) * GY
    s = CW / vw

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" '
         f'width="{W:.0f}" height="{H:.0f}" font-family="{FONT}">',
         f'<rect width="{W:.0f}" height="{H:.0f}" fill="#ffffff"/>', '<defs>']
    for i in range(COLS * ROWS):
        o.append(f'<clipPath id="c{i}"><rect x="0" y="0" width="{CW:.1f}" '
                 f'height="{CH:.1f}" rx="4"/></clipPath>')
    o.append('</defs>')

    panels = [(n, LAYER_CAPTIONS[n], rooms_shown if n == "rooms" else layers[n], True)
              for n in LAYER_ORDER]
    panels.append(("all layers", "the delivered SVG", everything, False))

    for i, (title, caption, layer, ghost) in enumerate(panels):
        x = M + (i % COLS) * (CW + GX)
        y = M + (i // COLS) * (CH + CAP + GY)
        o.append(f'<g transform="translate({x:.1f} {y:.1f})">')
        o.append(f'<rect x="0" y="0" width="{CW:.1f}" height="{CH:.1f}" rx="4" '
                 f'fill="#ffffff" stroke="{LINE}" stroke-width="1"/>')
        o.append(f'<g clip-path="url(#c{i})">')
        o.append(f'<g transform="scale({s:.5f}) translate({-vx:.1f} {-vy:.1f})">')
        if ghost:
            o.append(f'<g opacity="0.11">\n{everything}\n</g>')
        o.append(layer)
        o.append('</g></g>')
        o.append(f'<text x="1" y="{CH + 17:.1f}" font-size="12.5" font-weight="600" '
                 f'fill="{INK}">{esc(title)}</text>')
        o.append(f'<text x="1" y="{CH + 31:.1f}" font-size="10.5" '
                 f'fill="#6b7280">{esc(caption)}</text>')
        o.append('</g>')

    o.append('</svg>')
    write("layers.svg", "\n".join(o) + "\n", (W, H))


# ---------------------------------------------------------------- pipeline --

STEPS = [
    ("1", "Transcribe", ["Tile the image and read", "every printed dimension",
                         "into a written inventory."], "tile_image.py"),
    ("2", "Calibrate", ["Set pixels-per-inch from", "the longest dimension,",
                        "then reconcile the math."], None),
    ("3", "Model", ["Author the JSON geometry:", "walls, rooms, openings,",
                    "fixtures, dimensions."], "schema.md"),
    ("4", "Render &amp; check", ["Draw the SVG, fix every", "warning, compare with the",
                                 "original, repeat."], "render_floorplan.py"),
]


def build_pipeline():
    M, CHIP_W, CARD_W, CARD_H, GAP, OUT_W, LOOP = 22.0, 118.0, 158.0, 150.0, 24.0, 140.0, 44.0
    W = M * 2 + CHIP_W + GAP * 5 + 4 * CARD_W + OUT_W
    H = M * 2 + CARD_H + LOOP
    cy = M + CARD_H / 2.0

    def arrow(x1, x2, y):
        return (f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2 - 5:.1f}" y2="{y:.1f}" '
                f'stroke="{LINE}" stroke-width="1.6"/>'
                f'<path d="M {x2:.1f} {y:.1f} l -6 -3.6 v 7.2 z" fill="{LINE}"/>')

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" '
         f'width="{W:.0f}" height="{H:.0f}" font-family="{FONT}">',
         f'<rect width="{W:.0f}" height="{H:.0f}" fill="#ffffff"/>']

    # source chip: a dog-eared page with a plan sketched on it
    x = M
    o.append(f'<g transform="translate({x:.1f} {cy - 58:.1f})">')
    o.append(f'<rect x="0" y="0" width="{CHIP_W}" height="116" rx="6" fill="{TINT}" '
             f'stroke="{LINE}" stroke-width="1"/>')
    o.append('<g transform="translate(31 16)">'
             '<path d="M 0 0 h 40 l 16 16 v 52 h -56 z" fill="#ffffff" stroke="#aab3c0" '
             'stroke-width="1.4" stroke-linejoin="round"/>'
             '<path d="M 40 0 v 16 h 16" fill="none" stroke="#aab3c0" stroke-width="1.4" '
             'stroke-linejoin="round"/>'
             '<g stroke="#8e99a8" stroke-width="2.2" fill="none">'
             '<path d="M 9 26 h 38 v 32 h -38 z"/><path d="M 31 26 v 32"/>'
             '<path d="M 31 44 h 16"/></g>'
             '<path d="M 9 40 h 8" stroke="#ffffff" stroke-width="3"/></g>')
    o.append(f'<text x="{CHIP_W / 2:.0f}" y="99" font-size="11.5" font-weight="600" '
             f'text-anchor="middle" fill="{INK}">floor plan</text>')
    o.append(f'<text x="{CHIP_W / 2:.0f}" y="112" font-size="10" text-anchor="middle" '
             f'fill="{GRAY}">PDF · photo · scan</text>')
    o.append('</g>')

    xs = []
    x += CHIP_W
    for num, title, body, mono in STEPS:
        o.append(arrow(x + 6, x + GAP - 6, cy))
        x += GAP
        xs.append(x)
        o.append(f'<g transform="translate({x:.1f} {M:.1f})">')
        o.append(f'<rect x="0" y="0" width="{CARD_W}" height="{CARD_H}" rx="6" '
                 f'fill="#ffffff" stroke="{LINE}" stroke-width="1"/>')
        o.append(f'<circle cx="19" cy="24" r="9.5" fill="{BLUE}"/>')
        o.append(f'<text x="19" y="27.8" font-size="10.5" font-weight="700" '
                 f'text-anchor="middle" fill="#ffffff">{num}</text>')
        o.append(f'<text x="35" y="28.5" font-size="13.5" font-weight="600" '
                 f'fill="{INK}">{title}</text>')
        for j, ln in enumerate(body):
            o.append(f'<text x="15" y="{55 + j * 14}" font-size="10" fill="{GRAY}">{ln}</text>')
        if mono:
            o.append(f'<line x1="15" y1="{CARD_H - 34:.0f}" x2="{CARD_W - 15:.0f}" '
                     f'y2="{CARD_H - 34:.0f}" stroke="{LINE}" stroke-width="1"/>')
            o.append(f'<text x="15" y="{CARD_H - 17:.0f}" font-size="9.2" '
                     f'font-family="{MONO}" fill="{BLUE}">{mono}</text>')
        o.append('</g>')
        x += CARD_W

    # output chip
    o.append(arrow(x + 6, x + GAP - 6, cy))
    x += GAP
    o.append(f'<g transform="translate({x:.1f} {cy - 58:.1f})">')
    o.append(f'<rect x="0" y="0" width="{OUT_W}" height="116" rx="6" fill="{TINT}" '
             f'stroke="{LINE}" stroke-width="1"/>')
    for j, (nm, sub) in enumerate([("plan.svg", "to scale, layered"),
                                   ("plan.json", "editable model")]):
        ty = 14 + j * 48
        o.append(f'<rect x="14" y="{ty}" width="{OUT_W - 28:.0f}" height="40" rx="5" '
                 f'fill="#ffffff" stroke="{LINE}" stroke-width="1"/>')
        o.append(f'<text x="{OUT_W / 2:.0f}" y="{ty + 18}" font-size="11.5" '
                 f'font-family="{MONO}" text-anchor="middle" fill="{INK}">{nm}</text>')
        o.append(f'<text x="{OUT_W / 2:.0f}" y="{ty + 32}" font-size="9.8" '
                 f'text-anchor="middle" fill="{GRAY}">{sub}</text>')
    o.append('</g>')

    # the render/check loop feeding back into the model
    y0 = M + CARD_H
    ly = y0 + 20
    x3, x4 = xs[2] + CARD_W / 2, xs[3] + CARD_W / 2
    o.append(f'<path d="M {x4:.1f} {y0:.1f} V {ly:.1f} H {x3:.1f} V {y0 + 6:.1f}" '
             f'fill="none" stroke="{BLUE}" stroke-width="1.3" stroke-dasharray="4 3.2"/>')
    o.append(f'<path d="M {x3:.1f} {y0:.1f} l -3.6 6 h 7.2 z" fill="{BLUE}"/>')
    o.append(f'<text x="{(x3 + x4) / 2:.1f}" y="{ly + 15:.1f}" font-size="10" '
             f'text-anchor="middle" fill="{BLUE}">every warning is a model bug</text>')

    o.append('</svg>')
    write("pipeline.svg", "\n".join(o) + "\n", (W, H))


if __name__ == "__main__":
    build_pipeline()
    build_layers()

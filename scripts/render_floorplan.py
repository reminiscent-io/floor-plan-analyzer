#!/usr/bin/env python3
"""Render a floor plan model (JSON) into a layered, to-scale SVG working drawing.

Coordinate system: real-world INCHES. 1 SVG user unit = 1 inch, so distances
measured in the SVG are real distances. y increases DOWNWARD (SVG convention).
Angle 0 deg points +x (right/east on screen); angles increase clockwise on
screen.

Usage:
    python render_floorplan.py model.json -o plan.svg
    python render_floorplan.py model.json -o plan.svg --png preview.png
    python render_floorplan.py model.json --validate-only

The script validates the model and prints warnings for geometry that looks
wrong (openings that don't sit on a wall, dimension text that disagrees with
the measured geometry, etc.). Warnings usually mean the model has a mistake:
fix the model and re-render rather than ignoring them.

See references/schema.md (in the skill folder) for the model format.
"""

import argparse
import json
import math
import re
import shutil
import subprocess
import sys

STYLE = {
    "background": "#ffffff",
    "wall_color": "#1c1c1c",
    "line_color": "#1c1c1c",
    "fixture_stroke": "#808080",
    "fixture_fill": "#f4f4f4",
    "dim_color": "#3d6bb3",
    "label_color": "#222222",
    "room_label_size": 10.0,
    "area_label_size": 7.0,
    "dim_text_size": 7.5,
    "fixture_label_size": 6.5,
    "free_label_size": 8.0,
    "title_size": 16.0,
    "thin": 0.8,
    "font": "Helvetica, Arial, sans-serif",
}

DEFAULT_WALL_THICKNESS = 4.5


# ---------------------------------------------------------------- geometry --

def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def v_scale(a, s):
    return (a[0] * s, a[1] * s)


def v_len(a):
    return math.hypot(a[0], a[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def unit(a):
    l = v_len(a)
    return (0.0, 0.0) if l == 0 else (a[0] / l, a[1] / l)


def perp(a):
    """Rotate 90 deg clockwise on screen: the 'right side' when facing along a."""
    return (-a[1], a[0])


def point_seg_dist(p, a, b):
    ab = v_sub(b, a)
    ab2 = ab[0] ** 2 + ab[1] ** 2
    if ab2 == 0:
        return dist(p, a)
    t = ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / ab2
    t = max(0.0, min(1.0, t))
    proj = (a[0] + ab[0] * t, a[1] + ab[1] * t)
    return dist(p, proj)


def polygon_area(pts):
    """Signed shoelace area (positive is fine either way; caller takes abs)."""
    n = len(pts)
    s = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def polygon_centroid(pts):
    a = polygon_area(pts)
    if abs(a) < 1e-9:
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    return (cx / (6 * a), cy / (6 * a))


# ------------------------------------------------------------------- units --

def format_length(inches, units):
    if units == "cm":
        m = inches / 100.0  # model authored in cm; "inches" var is really cm
        return f"{m:.2f} m".replace(".00 m", " m")
    sign = "-" if inches < 0 else ""
    x = abs(inches)
    ft = int(x // 12)
    rem = x - ft * 12
    rem = round(rem * 2) / 2  # nearest half inch
    if rem >= 12:
        ft += 1
        rem -= 12
    rem_s = str(int(rem)) if rem == int(rem) else f"{rem:.1f}"
    if ft == 0:
        return f'{sign}{rem_s}"'
    return f"{sign}{ft}'-{rem_s}\""


def parse_length(text, units):
    """Parse dimension text back to model units. Returns None if unparseable."""
    t = text.strip()
    for a, b in (("”", '"'), ("’", "'"), ("′", "'"), ("″", '"')):
        t = t.replace(a, b)
    if units == "cm":
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*m\s*", t)
        if m:
            return float(m.group(1)) * 100
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*cm\s*", t)
        if m:
            return float(m.group(1))
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*'\s*[-– ]?\s*(?:(\d+(?:\.\d+)?)\s*\"?)?\s*", t)
    if m:
        ft = float(m.group(1))
        inch = float(m.group(2)) if m.group(2) else 0.0
        return ft * 12 + inch
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*"\s*', t)
    if m:
        return float(m.group(1))
    return None


# --------------------------------------------------------------- svg utils --

def fmt(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def text_el(x, y, s, size, color, anchor="middle", rotate=None, weight=None,
            halo=False):
    tr = f' transform="rotate({fmt(rotate)} {fmt(x)} {fmt(y)})"' if rotate else ""
    w = f' font-weight="{weight}"' if weight else ""
    base = (f'font-family="{STYLE["font"]}" font-size="{fmt(size)}"'
            f' text-anchor="{anchor}"{w}{tr}')
    el = (f'<text x="{fmt(x)}" y="{fmt(y)}" {base}'
          f' fill="{color}">{esc(s)}</text>')
    if halo:
        # Separate stroked copy underneath (not paint-order, which some
        # rasterizers ignore) so labels stay readable over line work.
        el = (f'<text x="{fmt(x)}" y="{fmt(y)}" {base}'
              f' fill="none" stroke="{STYLE["background"]}"'
              f' stroke-width="{fmt(size * 0.3)}">{esc(s)}</text>') + el
    return el


class Drawing:
    LAYER_ORDER = ["rooms", "walls", "openings", "fixtures",
                   "dimensions", "labels", "annotations"]

    def __init__(self):
        self.layers = {k: [] for k in self.LAYER_ORDER}
        self.points = []  # for bounds

    def add(self, layer, el):
        self.layers[layer].append(el)

    def track(self, *pts):
        self.points.extend(pts)

    def bounds(self):
        if not self.points:
            return (0, 0, 100, 100)
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return (min(xs), min(ys), max(xs), max(ys))


# ---------------------------------------------------------------- renderers --

def render_rooms(model, dw):
    units = model.get("units", "in")
    for room in model.get("rooms", []):
        pts = room.get("polygon", [])
        if len(pts) < 3:
            continue
        pstr = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in pts)
        fill = room.get("fill", "none")
        dw.add("rooms", f'<polygon points="{pstr}" fill="{fill}" stroke="none"/>')
        dw.track(*pts)
        name = room.get("name")
        if name:
            c = room.get("label_pos") or polygon_centroid(pts)
            dw.add("labels", text_el(c[0], c[1], name,
                                     STYLE["room_label_size"],
                                     STYLE["label_color"], halo=True))
            if room.get("show_area", True):
                area = abs(polygon_area(pts))
                if units == "cm":
                    area_s = f"{area / 10000.0:.1f} m²"
                else:
                    area_s = f"{area / 144.0:.0f} sq ft"
                dw.add("labels", text_el(c[0], c[1] + STYLE["room_label_size"],
                                         area_s, STYLE["area_label_size"],
                                         "#777777", halo=True))


def render_walls(model, dw):
    walls = model.get("walls", [])
    for w in walls:
        a, b = w["from"], w["to"]
        t = w.get("thickness", DEFAULT_WALL_THICKNESS)
        dw.add("walls",
               f'<line x1="{fmt(a[0])}" y1="{fmt(a[1])}" x2="{fmt(b[0])}"'
               f' y2="{fmt(b[1])}" stroke="{STYLE["wall_color"]}"'
               f' stroke-width="{fmt(t)}" stroke-linecap="butt"/>')
        dw.track(a, b)
    # Patch the notches where wall centerlines meet (works for orthogonal
    # plans; angled junctions may need a small manual wall segment).
    clusters = []  # (point, [thicknesses])
    for w in walls:
        t = w.get("thickness", DEFAULT_WALL_THICKNESS)
        for p in (w["from"], w["to"]):
            for c in clusters:
                if dist(c[0], p) <= 1.0:
                    c[1].append(t)
                    break
            else:
                clusters.append((p, [t]))
    for (p, ts) in clusters:
        if len(ts) >= 2:
            s = max(ts)
            dw.add("walls",
                   f'<rect x="{fmt(p[0] - s / 2)}" y="{fmt(p[1] - s / 2)}"'
                   f' width="{fmt(s)}" height="{fmt(s)}"'
                   f' fill="{STYLE["wall_color"]}"/>')


def nearest_wall(center, walls):
    best, best_d = None, float("inf")
    for w in walls:
        d = point_seg_dist(center, w["from"], w["to"])
        if d < best_d:
            best, best_d = w, d
    return best, best_d


def render_openings(model, dw, warnings):
    walls = model.get("walls", [])
    thin = STYLE["thin"]
    for i, op in enumerate(model.get("openings", [])):
        c = op["center"]
        w = op["width"]
        typ = op.get("type", "opening")
        wall, d = nearest_wall(c, walls) if walls else (None, 0.0)
        t = op.get("wall_thickness") or (
            wall.get("thickness", DEFAULT_WALL_THICKNESS) if wall
            else DEFAULT_WALL_THICKNESS)
        if wall is not None and d > t / 2 + 1.0:
            warnings.append(
                f"opening #{i} ({typ}) at {c} is {d:.1f} in from the nearest "
                f"wall centerline - it will not cut a wall. Move it onto a wall.")
        if "angle" in op:
            ang = float(op["angle"])
        elif wall is not None:
            wd = v_sub(wall["to"], wall["from"])
            ang = math.degrees(math.atan2(wd[1], wd[0]))
        else:
            ang = 0.0

        g = [f'<g transform="translate({fmt(c[0])} {fmt(c[1])}) rotate({fmt(ang)})">']
        # clear the wall
        g.append(f'<rect x="{fmt(-w / 2)}" y="{fmt(-t / 2 - 0.4)}"'
                 f' width="{fmt(w)}" height="{fmt(t + 0.8)}"'
                 f' fill="{STYLE["background"]}" stroke="none"/>')
        # jamb caps (close the cut wall ends)
        for jx in (-w / 2, w / 2):
            g.append(f'<line x1="{fmt(jx)}" y1="{fmt(-t / 2)}" x2="{fmt(jx)}"'
                     f' y2="{fmt(t / 2)}" stroke="{STYLE["line_color"]}"'
                     f' stroke-width="{fmt(thin)}"/>')

        if typ == "door":
            hinge = op.get("hinge", "start")
            swing = op.get("swing", "right")
            hx = -w / 2 if hinge == "start" else w / 2
            fx = -hx
            sy = 1.0 if swing == "right" else -1.0
            tipx, tipy = hx, sy * w
            sweep = 1 if (hinge == "start") == (sy > 0) else 0
            g.append(f'<line x1="{fmt(hx)}" y1="0" x2="{fmt(tipx)}"'
                     f' y2="{fmt(tipy)}" stroke="{STYLE["line_color"]}"'
                     f' stroke-width="{fmt(thin)}"/>')
            g.append(f'<path d="M {fmt(fx)} 0 A {fmt(w)} {fmt(w)} 0 0 {sweep}'
                     f' {fmt(tipx)} {fmt(tipy)}" fill="none"'
                     f' stroke="{STYLE["line_color"]}"'
                     f' stroke-width="{fmt(thin * 0.8)}"'
                     f' stroke-dasharray="3 2.2"/>')
        elif typ == "window":
            g.append(f'<rect x="{fmt(-w / 2)}" y="{fmt(-t * 0.3)}"'
                     f' width="{fmt(w)}" height="{fmt(t * 0.6)}" fill="none"'
                     f' stroke="{STYLE["line_color"]}"'
                     f' stroke-width="{fmt(thin)}"/>')
            g.append(f'<line x1="{fmt(-w / 2)}" y1="0" x2="{fmt(w / 2)}" y2="0"'
                     f' stroke="{STYLE["line_color"]}"'
                     f' stroke-width="{fmt(thin)}"/>')
        else:  # plain opening / archway
            g.append(f'<line x1="{fmt(-w / 2)}" y1="0" x2="{fmt(w / 2)}" y2="0"'
                     f' stroke="{STYLE["line_color"]}"'
                     f' stroke-width="{fmt(thin * 0.8)}"'
                     f' stroke-dasharray="4 3"/>')
        g.append("</g>")
        dw.add("openings", "".join(g))
        dw.track(c)


def render_fixtures(model, dw):
    thin = STYLE["thin"]
    for f in model.get("fixtures", []):
        typ = f.get("type", "fixture")
        rot = f.get("angle", 0)
        shape = ""
        if "rect" in f:
            x, y, w, h = f["rect"]
            cx, cy = x + w / 2, y + h / 2
            shape = (f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}"'
                     f' height="{fmt(h)}"')
            dw.track((x, y), (x + w, y + h))
        elif "polygon" in f:
            pts = f["polygon"]
            cx, cy = polygon_centroid(pts)
            pstr = " ".join(f"{fmt(px)},{fmt(py)}" for px, py in pts)
            shape = f'<polygon points="{pstr}"'
            dw.track(*pts)
        elif "ellipse" in f:
            cx, cy, rx, ry = f["ellipse"]
            shape = (f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy)}" rx="{fmt(rx)}"'
                     f' ry="{fmt(ry)}"')
            dw.track((cx - rx, cy - ry), (cx + rx, cy + ry))
        else:
            continue
        shape += (f' fill="{STYLE["fixture_fill"]}"'
                  f' stroke="{STYLE["fixture_stroke"]}"'
                  f' stroke-width="{fmt(thin)}"/>')
        parts = [shape]

        if typ == "stairs" and "rect" in f:
            x, y, w, h = f["rect"]
            vertical = h >= w
            run = h if vertical else w
            n = max(2, round(run / 10.5))
            step = run / n
            for k in range(1, n):
                if vertical:
                    yy = y + k * step
                    parts.append(f'<line x1="{fmt(x)}" y1="{fmt(yy)}"'
                                 f' x2="{fmt(x + w)}" y2="{fmt(yy)}"'
                                 f' stroke="{STYLE["fixture_stroke"]}"'
                                 f' stroke-width="{fmt(thin)}"/>')
                else:
                    xx = x + k * step
                    parts.append(f'<line x1="{fmt(xx)}" y1="{fmt(y)}"'
                                 f' x2="{fmt(xx)}" y2="{fmt(y + h)}"'
                                 f' stroke="{STYLE["fixture_stroke"]}"'
                                 f' stroke-width="{fmt(thin)}"/>')
            # direction arrow along the long axis
            if vertical:
                x0, y0, x1, y1 = x + w / 2, y + run * 0.82, x + w / 2, y + run * 0.12
            else:
                x0, y0, x1, y1 = x + run * 0.12, y + h / 2, x + run * 0.82, y + h / 2
            if f.get("reverse"):
                x0, y0, x1, y1 = x1, y1, x0, y0
            d = unit(v_sub((x1, y1), (x0, y0)))
            p = perp(d)
            for s in (1, -1):
                hx = x1 - d[0] * 6 + p[0] * 3 * s
                hy = y1 - d[1] * 6 + p[1] * 3 * s
                parts.append(f'<line x1="{fmt(x1)}" y1="{fmt(y1)}"'
                             f' x2="{fmt(hx)}" y2="{fmt(hy)}"'
                             f' stroke="{STYLE["line_color"]}"'
                             f' stroke-width="{fmt(thin)}"/>')
            parts.append(f'<line x1="{fmt(x0)}" y1="{fmt(y0)}" x2="{fmt(x1)}"'
                         f' y2="{fmt(y1)}" stroke="{STYLE["line_color"]}"'
                         f' stroke-width="{fmt(thin)}"/>')

        body = "".join(parts)
        if rot:
            body = (f'<g transform="rotate({fmt(rot)} {fmt(cx)} {fmt(cy)})">'
                    f"{body}</g>")
        dw.add("fixtures", body)
        label = f.get("label")
        if label:
            lx, ly = cx, cy + 2
            if typ == "stairs" and "rect" in f:
                # keep the label off the direction arrow
                x, y, w, h = f["rect"]
                if h >= w:
                    ly = (y + h - 7) if not f.get("reverse") else (y + 10)
                    lx = x + w / 2
                else:
                    lx = (x + 10) if not f.get("reverse") else (x + w - 10)
                    ly = y + h / 2 + 2
            dw.add("fixtures", text_el(lx, ly, label,
                                       STYLE["fixture_label_size"],
                                       "#666666", halo=True))


def render_dimensions(model, dw, warnings):
    units = model.get("units", "in")
    for i, dim in enumerate(model.get("dimensions", [])):
        a, b = dim["from"], dim["to"]
        off = dim.get("offset", 18)
        length = dist(a, b)
        if length == 0:
            warnings.append(f"dimension #{i} has zero length - skipped")
            continue
        d = unit(v_sub(b, a))
        n = perp(d)
        A = v_add(a, v_scale(n, off))
        B = v_add(b, v_scale(n, off))
        col = STYLE["dim_color"]
        thin = STYLE["thin"] * 0.8
        els = []
        # extension lines (small gap at the object, slight overshoot past line)
        for p0, p1 in ((a, A), (b, B)):
            gap = v_add(p0, v_scale(n, 3 if off >= 0 else -3))
            over = v_add(p1, v_scale(n, 2 if off >= 0 else -2))
            els.append(f'<line x1="{fmt(gap[0])}" y1="{fmt(gap[1])}"'
                       f' x2="{fmt(over[0])}" y2="{fmt(over[1])}" stroke="{col}"'
                       f' stroke-width="{fmt(thin)}"/>')
        els.append(f'<line x1="{fmt(A[0])}" y1="{fmt(A[1])}" x2="{fmt(B[0])}"'
                   f' y2="{fmt(B[1])}" stroke="{col}"'
                   f' stroke-width="{fmt(thin)}"/>')
        # architectural tick marks
        tick = unit(v_add(d, n))
        for P in (A, B):
            t0 = v_sub(P, v_scale(tick, 2.4))
            t1 = v_add(P, v_scale(tick, 2.4))
            els.append(f'<line x1="{fmt(t0[0])}" y1="{fmt(t0[1])}"'
                       f' x2="{fmt(t1[0])}" y2="{fmt(t1[1])}" stroke="{col}"'
                       f' stroke-width="{fmt(thin * 1.4)}"/>')
        text = dim.get("text") or format_length(length, units)
        parsed = parse_length(text, units) if dim.get("text") else None
        if parsed is not None:
            tol = max(1.0, 0.02 * parsed)
            if abs(parsed - length) > tol:
                warnings.append(
                    f'dimension #{i} text "{text}" = {parsed:.1f} but the '
                    f"points are {length:.1f} apart ({format_length(length, units)}). "
                    f"Fix the geometry or the text.")
        mid = v_scale(v_add(A, B), 0.5)
        ang = math.degrees(math.atan2(d[1], d[0]))
        # keep text readable: from the bottom or the right of the sheet
        if 90 <= ang <= 270:
            ang -= 180
        elif -270 <= ang < -90:
            ang += 180
        els.append(text_el(mid[0], mid[1] + STYLE["dim_text_size"] * 0.34,
                           text, STYLE["dim_text_size"], col, rotate=ang,
                           halo=True))
        dw.add("dimensions", "".join(els))
        dw.track(A, B, a, b)


def render_free_labels(model, dw):
    for lab in model.get("labels", []):
        dw.add("labels", text_el(lab["pos"][0], lab["pos"][1], lab["text"],
                                 lab.get("size", STYLE["free_label_size"]),
                                 STYLE["label_color"],
                                 rotate=lab.get("angle"), halo=True))
        dw.track(lab["pos"])


def render_annotations(model, dw):
    units = model.get("units", "in")
    minx, miny, maxx, maxy = dw.bounds()
    title = model.get("title")
    if title:
        dw.add("annotations", text_el(minx, miny - 18, title,
                                      STYLE["title_size"],
                                      STYLE["label_color"], anchor="start",
                                      weight="bold"))
    unit_note = "1 unit = 1 inch" if units == "in" else "1 unit = 1 cm"
    dw.add("annotations", text_el(minx, maxy + 24,
                                  f"To scale: {unit_note}", 6.5, "#888888",
                                  anchor="start"))
    # scale bar
    seg = 12 if units == "in" else 50
    nseg = 4
    y0 = maxy + 32
    for k in range(nseg):
        fill = STYLE["wall_color"] if k % 2 == 0 else STYLE["background"]
        dw.add("annotations",
               f'<rect x="{fmt(minx + k * seg)}" y="{fmt(y0)}"'
               f' width="{fmt(seg)}" height="4" fill="{fill}"'
               f' stroke="{STYLE["wall_color"]}" stroke-width="0.6"/>')
    end_label = "4 ft" if units == "in" else "2 m"
    dw.add("annotations", text_el(minx, y0 + 12, "0", 6, "#888888"))
    dw.add("annotations", text_el(minx + nseg * seg, y0 + 12, end_label, 6,
                                  "#888888"))
    dw.track((minx, miny - 30), (minx + nseg * seg, y0 + 16))


# ------------------------------------------------------------------- main --

def validate(model, warnings):
    units = model.get("units", "in")
    if units not in ("in", "cm"):
        warnings.append(f'units "{units}" not recognized - use "in" or "cm". '
                        f"Proceeding as inches.")
    if not model.get("walls"):
        warnings.append("model has no walls")
    for i, room in enumerate(model.get("rooms", [])):
        if len(room.get("polygon", [])) < 3:
            warnings.append(f"room #{i} ({room.get('name', '?')}) polygon has "
                            f"fewer than 3 points")
    for i, w in enumerate(model.get("walls", [])):
        if dist(w["from"], w["to"]) < 1:
            warnings.append(f"wall #{i} is shorter than 1 unit")


def build_svg(model, warnings):
    dw = Drawing()
    validate(model, warnings)
    render_rooms(model, dw)
    render_walls(model, dw)
    render_openings(model, dw, warnings)
    render_fixtures(model, dw)
    render_dimensions(model, dw, warnings)
    render_free_labels(model, dw)
    render_annotations(model, dw)

    minx, miny, maxx, maxy = dw.bounds()
    pad = 20
    vx, vy = minx - pad, miny - pad
    vw, vh = (maxx - minx) + 2 * pad, (maxy - miny) + 2 * pad
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg"'
        f' viewBox="{fmt(vx)} {fmt(vy)} {fmt(vw)} {fmt(vh)}"'
        f' width="{fmt(vw)}" height="{fmt(vh)}">',
        f'<rect x="{fmt(vx)}" y="{fmt(vy)}" width="{fmt(vw)}"'
        f' height="{fmt(vh)}" fill="{STYLE["background"]}"/>',
    ]
    for layer in Drawing.LAYER_ORDER:
        parts.append(f'<g id="{layer}">')
        parts.extend(dw.layers[layer])
        parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts), (vw, vh)


def rasterize(svg_path, png_path, vw, vh):
    px_per_unit = 3.0
    longest = max(vw, vh) * px_per_unit
    if longest > 4000:
        px_per_unit *= 4000 / longest
    try:
        import cairosvg
        cairosvg.svg2png(url=svg_path, write_to=png_path, scale=px_per_unit)
        return True
    except ImportError:
        pass
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        subprocess.run([rsvg, "-z", str(px_per_unit), "-o", png_path, svg_path],
                       check=True)
        return True
    print("note: install cairosvg (pip install cairosvg) or rsvg-convert to "
          "produce a PNG preview", file=sys.stderr)
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", help="floor plan model JSON")
    ap.add_argument("-o", "--output", help="output SVG path")
    ap.add_argument("--png", help="also rasterize a PNG preview to this path")
    ap.add_argument("--validate-only", action="store_true",
                    help="check the model and print warnings, write nothing")
    args = ap.parse_args()

    with open(args.model) as f:
        model = json.load(f)

    warnings = []
    svg, (vw, vh) = build_svg(model, warnings)

    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)

    if args.validate_only:
        print(f"validated: {len(warnings)} warning(s)")
        return

    out = args.output or re.sub(r"\.json$", "", args.model) + ".svg"
    with open(out, "w") as f:
        f.write(svg)
    print(f"wrote {out} ({fmt(vw)} x {fmt(vh)} units)")

    if args.png:
        if rasterize(out, args.png, vw, vh):
            print(f"wrote {args.png}")


if __name__ == "__main__":
    main()

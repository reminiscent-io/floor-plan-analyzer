#!/usr/bin/env python3
"""Cut a floor plan image into overlapping tiles (or a single crop) so small
text - dimensions, room names - can be read at full resolution.

Usage:
    python tile_image.py plan.png --out tiles              # 3x3 grid
    python tile_image.py plan.png --grid 4x3 --out tiles
    python tile_image.py plan.png --crop 800 200 600 500 --out tiles

Each saved tile is upscaled so its short side is at least --min-side pixels.
The printed manifest gives every tile's origin in ORIGINAL image pixels and
the upscale factor, so a feature at tile pixel (tx, ty) sits at original
pixel (origin_x + tx / scale, origin_y + ty / scale). Use that when
calibrating pixels-per-inch from a printed dimension.
"""

import argparse
import os

from PIL import Image


def save_tile(im, path, origin, scale_factor, min_side):
    sf = scale_factor
    if min(im.size) < min_side:
        sf = scale_factor * (min_side / min(im.size))
        im = im.resize((round(im.size[0] * sf / scale_factor),
                        round(im.size[1] * sf / scale_factor)),
                       Image.LANCZOS)
    im.save(path)
    print(f"{os.path.basename(path)}: origin=({origin[0]},{origin[1]}) "
          f"size={im.size[0]}x{im.size[1]} scale={sf:.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image")
    ap.add_argument("--grid", default="3x3", help="COLSxROWS, default 3x3")
    ap.add_argument("--overlap", type=float, default=0.12,
                    help="fractional overlap between tiles")
    ap.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "W", "H"),
                    help="save one crop instead of a grid")
    ap.add_argument("--out", default="tiles", help="output directory")
    ap.add_argument("--min-side", type=int, default=1200,
                    help="upscale tiles so the short side is at least this")
    args = ap.parse_args()

    img = Image.open(args.image)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    W, H = img.size
    os.makedirs(args.out, exist_ok=True)
    print(f"original: {W}x{H}")

    if args.crop:
        x, y, w, h = args.crop
        tile = img.crop((x, y, min(x + w, W), min(y + h, H)))
        save_tile(tile, os.path.join(args.out, "crop.png"), (x, y), 1.0,
                  args.min_side)
        return

    cols, rows = (int(v) for v in args.grid.lower().split("x"))
    tw, th = W / cols, H / rows
    ox, oy = tw * args.overlap, th * args.overlap
    for r in range(rows):
        for c in range(cols):
            x0 = max(0, round(c * tw - ox))
            y0 = max(0, round(r * th - oy))
            x1 = min(W, round((c + 1) * tw + ox))
            y1 = min(H, round((r + 1) * th + oy))
            tile = img.crop((x0, y0, x1, y1))
            save_tile(tile, os.path.join(args.out, f"r{r}c{c}.png"),
                      (x0, y0), 1.0, args.min_side)


if __name__ == "__main__":
    main()

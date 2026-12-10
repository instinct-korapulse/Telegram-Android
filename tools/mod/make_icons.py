#!/usr/bin/env python3
"""Generate the mod's launcher icons into the Telegram res tree.

Run from the repository root after apply_mod.py:  python3 tools/mod/make_icons.py
Needs Pillow (pip install pillow).
"""
import pathlib
import shutil
import sys

from PIL import Image, ImageDraw

root = pathlib.Path.cwd()
res = root / "TMessagesProj/src/main/res"
if not res.is_dir():
    sys.exit("run this from the Telegram-Android repository root")

DENS = {"mdpi": 1.0, "hdpi": 1.5, "xhdpi": 2.0, "xxhdpi": 3.0, "xxxhdpi": 4.0}
TOP, BOT = (10, 132, 255), (0, 87, 217)   # iOS system blue gradient
SS = 4                                    # supersample factor
PLANE = [(9.0, 51.0), (93.0, 7.0), (69.0, 93.0), (49.5, 63.0)]  # in a 100x100 box


def grad(size):
    col = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / (size - 1)
        col.putpixel((0, y), tuple(round(TOP[i] + (BOT[i] - TOP[i]) * t) for i in range(3)))
    return col.resize((size, size), Image.BILINEAR)


def mask(size, round_):
    m = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(m)
    if round_:
        d.ellipse([0, 0, size * SS - 1, size * SS - 1], fill=255)
    else:
        d.rounded_rectangle([0, 0, size * SS - 1, size * SS - 1],
                            radius=round(size * SS * 0.225), fill=255)
    return m.resize((size, size), Image.LANCZOS)


def plane_layer(size, frac):
    """White paper plane on a transparent square occupying `frac` of the canvas."""
    s = size * SS
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w = s * frac
    off = (s - w) / 2.0
    pts = [(off + x / 100.0 * w, off + y / 100.0 * w) for x, y in PLANE]
    d.polygon(pts, fill=(255, 255, 255, 255))
    d.polygon([pts[3], pts[1], pts[2]], fill=(214, 232, 255, 255))  # fold shading
    return layer.resize((size, size), Image.LANCZOS)


def icon(size, round_, plane_frac=0.52):
    base = grad(size).convert("RGBA")
    base.putalpha(mask(size, round_))
    base.alpha_composite(plane_layer(size, plane_frac))
    return base


def save(img, dens, name):
    d = res / ("mipmap-" + dens)
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / name)


for dens, s in DENS.items():
    px = round(48 * s)
    save(icon(px, False), dens, "ic_launcher.png")
    save(icon(px, True), dens, "ic_launcher_round.png")
    fpx = round(108 * s)
    save(plane_layer(fpx, 0.42), dens, "icon_foreground.png")
    save(plane_layer(fpx, 0.42), dens, "icon_foreground_round.png")
    save(plane_layer(fpx, 0.42), dens, "icon_foreground_sa.png")
    print("icons written for mipmap-" + dens)

bg = """<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android">
    <gradient
        android:type="linear"
        android:angle="270"
        android:startColor="#0A84FF"
        android:endColor="#0057D9" />
</shape>
"""
for name in ("icon_background.xml", "icon_background_sa.xml"):
    target = res / "drawable" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(bg, encoding="utf-8")
    print("wrote drawable/" + name)

# The normal app's standalone build uses the standalone manifest but does not
# inherit resources from the separate upstream AppStandalone module.
upstream_sa = root / "TMessagesProj_AppStandalone/src/main/res"
target_sa = root / "TMessagesProj_App/src/standalone/res"
launcher_names = ["ic_launcher_sa"] + [f"icon_{i}_launcher_sa" for i in range(2, 7)]
files = [pathlib.Path(f"mipmap-{density}") / f"{name}.png"
         for density in DENS for name in launcher_names]
files += [pathlib.Path("mipmap-anydpi-v26") / f"{name}.xml" for name in launcher_names]
for rel in files:
    if not (upstream_sa / rel).is_file():
        sys.exit(f"Missing upstream standalone launcher resource: {upstream_sa / rel}")
for rel in files:
    dst = target_sa / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if rel.name == "ic_launcher_sa.png":
        with Image.open(upstream_sa / rel) as original:
            if original.width != original.height:
                sys.exit(f"Unexpected non-square upstream launcher icon: {rel}")
            icon(original.width, False).save(dst)
    else:
        shutil.copyfile(upstream_sa / rel, dst)
print(f"Standalone launcher resources written: {len(files)}")

icon(512, False).save(root / "icon_preview.png")
print("preview written to icon_preview.png")

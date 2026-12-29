"""Rebuild these three original geometric prints. Authoring only: Pillow 13.0.0."""
import argparse
from pathlib import Path
import random
from PIL import Image, ImageDraw

W, H = 1200, 900
S = 2
parser = argparse.ArgumentParser(description="Create three original 1200x900 PNG art files.")
parser.add_argument("--out", type=Path, required=True, help="Fresh destination assets directory.")
OUT = parser.parse_args().out
OUT.mkdir(parents=True, exist_ok=False)
PAPER = "#F0E5D0"
INK = "#223A6A"
OCHRE = "#E5A34D"
ROSE = "#D37B69"
YELLOW = "#ECD171"
INDIGO = "#283354"
CORAL = "#CB746A"

def new():
    im = Image.new("RGB", (W*S, H*S), PAPER)
    d = ImageDraw.Draw(im)
    def box(kind, bounds, color):
        getattr(d, kind)(tuple(round(v*S) for v in bounds), fill=color)
    def poly(points, color):
        d.polygon([(round(x*S), round(y*S)) for x,y in points], fill=color)
    return im, box, poly

def finish(im, name, seed):
    # A sparse deterministic paper-grain layer; never uses remote assets.
    im = im.resize((W,H), Image.Resampling.LANCZOS)
    rng = random.Random(seed)
    px = im.load()
    for _ in range(24000):
        x, y = rng.randrange(W), rng.randrange(H)
        r,g,b = px[x,y]
        delta = rng.choice((-8,-5,5,8))
        px[x,y] = tuple(max(0,min(255,v+delta)) for v in (r,g,b))
    target = OUT / f"{name}.png"
    im.save(target, "PNG", optimize=True)

# Morning: warm, calm disc, partly interrupted by the low blue horizon.
im, box, poly = new()
box("ellipse", (325,120,875,670), OCHRE)
box("ellipse", (350,132,850,632), ROSE)
box("rectangle", (90,562,1110,582), INK)
box("rectangle", (90,585,1110,688), PAPER)
box("rectangle", (90,693,1110,699), INK)
finish(im, "morning", 7421)

# Noon: distinct off-centre square and circle, with a dark angular shadow.
im, box, poly = new()
poly([(336,665),(722,665),(950,730),(563,730)], INDIGO)
box("rectangle", (305,212,740,648), INK)
box("ellipse", (618,128,1020,530), YELLOW)
finish(im, "noon", 7422)

# Evening: large dark crescent crossing a muted coral strip.
im, box, poly = new()
box("rectangle", (100,510,1100,652), CORAL)
# Crescent as a drawn disc with a precisely offset paper-colored cut-out.
box("ellipse", (330,108,890,668), INDIGO)
box("ellipse", (507,56,927,476), PAPER)
finish(im, "evening", 7423)

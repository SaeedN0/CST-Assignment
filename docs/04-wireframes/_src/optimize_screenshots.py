#!/usr/bin/env python3
"""Shrink screenshots ~70% by quantizing to a 256-colour palette (flat UI, no visible loss)."""
from pathlib import Path
from PIL import Image

for p in sorted((Path(__file__).resolve().parent.parent / "screenshots").glob("*.png")):
    im = Image.open(p)
    if im.mode == "P":
        continue
    im.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(p, optimize=True)
print("optimized")

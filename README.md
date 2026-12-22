# Night Shift Miso

[![make.fun competition](https://img.shields.io/badge/make.fun-competition-ff7a59)](https://make.fun/c/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5)

Entry for the make.fun bounty
[One Image: A Cat Working the Night Shift at a Convenience Store](https://make.fun/c/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5).

Miso the cat has run the Night Mart till for years: uniform cap, name tag,
one paw on the scanner, a tuna can ringing up at $0.00 (employee discount),
and a deeply unimpressed "NEXT..." for whoever is out there at 3:07 a.m.

## How it works

`main.py` is a pure-stdlib Python program (no third-party dependencies). It
draws the scene into a supersampled pixel buffer with span-based shape
rasterisers (ellipses, polygons, thick lines, a tiny 5x7 bitmap font),
box-downsamples to 1024x1024, and writes the PNG to `/output/entry.png`.

Run it with:

```sh
python3 main.py
```

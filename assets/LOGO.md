# Typographic identity

The wordmark and monogram are typographic: the letterforms are the **Space
Grotesk** capitals outlined to SVG paths, so they render identically everywhere
without shipping a font at runtime.

| File | Usage |
| :--- | :--- |
| `logo.svg` | Lockup on a dark plate — works on light and dark backgrounds (README) |
| `logo-dark.svg` | Transparent, light ink — for dark backgrounds |
| `logo-light.svg` | Transparent, dark ink — for light backgrounds |
| `logo-mark.svg` | Square monogram (S ×), avatars and badges |
| `favicon.svg` | 64 × 64 monogram (copied to `scrapling_studio/web/static/`) |
| `social-preview.svg` / `.png` | 1280 × 640 GitHub social preview |

## Palette

| Token | Value |
| :--- | :--- |
| Background | `#070b14` |
| Panel | `#0b1322` |
| Border | `#1f2d46` |
| Ink | `#f8fafc` |
| Muted | `#94a3b8` |
| Cyan → Violet → Amber | `#38bdf8` → `#a855f7` → `#f59e0b` |

## Regenerate

The generator needs the variable font `SpaceGrotesk[wght].ttf` (SIL Open Font
License 1.1, see [`OFL-SpaceGrotesk.txt`](./OFL-SpaceGrotesk.txt)):

```bash
python tools/build_logo.py --font /path/to/SpaceGrotesk.ttf
```

Then render the social card:

```bash
chrome --headless --screenshot=assets/social-preview.png --window-size=1280,640 \
  file:///absolute/path/to/assets/social-preview.svg
```

Only the outlined SVG paths are distributed; the font binary is not part of the
repository. The logotype itself is released under the same MIT license as the
project.

#!/usr/bin/env python3
"""Build the typographic identity: wordmark, monogram, favicon and social card.

The letterforms are outlined from **Space Grotesk** (SIL Open Font License 1.1)
so the SVGs render identically everywhere — no font dependency at display time.

Usage:
    python tools/build_logo.py --font /path/to/SpaceGrotesk.ttf

Generated files:
    assets/logo.svg                  horizontal wordmark (transparent)
    assets/logo-mark.svg             square monogram
    assets/social-preview.svg       1280x640 social card
    assets/favicon.svg              64x64 mark
    scrapling_studio/web/static/favicon.svg

Render the social card to PNG with:
    chrome --headless --screenshot=assets/social-preview.png --window-size=1280,640 \
        file:///.../assets/social-preview.svg
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Tuple

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
FONT_CACHE: Dict[int, TTFont] = {}

BG = "#070b14"
PANEL = "#0b1322"
LINE = "#1f2d46"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
CYAN = "#38bdf8"
VIOLET = "#a855f7"
AMBER = "#f59e0b"

GRADIENT = f"""<linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{CYAN}"/>
      <stop offset="0.55" stop-color="{VIOLET}"/>
      <stop offset="1" stop-color="{AMBER}"/>
    </linearGradient>"""


def face(weight: int) -> TTFont:
    if weight not in FONT_CACHE:
        font = TTFont(FONT)
        instantiateVariableFont(font, {"wght": weight}, inplace=True)
        FONT_CACHE[weight] = font
    return FONT_CACHE[weight]


def glyph(weight: int, char: str, scale: float, x: float, baseline: float, fill: str = TEXT) -> Tuple[str, float]:
    font = face(weight)
    glyph_set = font.getGlyphSet()
    name = font.getBestCmap()[ord(char)]
    pen = SVGPathPen(glyph_set)
    glyph_set[name].draw(pen)
    path = f'<path d="{pen.getCommands()}" fill="{fill}" transform="translate({x:.3f} {baseline:.3f}) scale({scale:.6f} {-scale:.6f})"/>'
    return path, font["hmtx"][name][0] * scale


def word(weight: int, text: str, size: float, x: float, baseline: float, tracking: float, fill: str = TEXT):
    scale = size / 1000.0
    parts = []
    for char in text:
        piece, advance = glyph(weight, char, scale, x, baseline, fill)
        parts.append(piece)
        x += advance + tracking
    return "".join(parts), x - tracking


def _wordmark_parts(size: float = 200.0, ink: str = TEXT, sub: str = MUTED):
    baseline = 208.0
    tracking = -7.0
    body, end = word(700, "scrapling", size, 24, baseline, tracking, ink)
    slash_x = end + 26
    studio, end2 = word(500, "STUDIO", 56, slash_x + 34, baseline - 2, 15, sub)
    width = end2 + 26
    slash = (
        f'<polygon points="{slash_x:.1f},88 {slash_x + 11:.1f},88 '
        f'{slash_x + 26:.1f},{baseline + 2:.1f} {slash_x + 15:.1f},{baseline + 2:.1f}" fill="url(#g)"/>'
    )
    rule = f'<rect x="24" y="262" width="{width - 48:.0f}" height="4" rx="2" fill="url(#g)" opacity="0.9"/>'
    return body + slash + studio + rule, width


def build_wordmark(plate: bool = True, ink: str = TEXT, sub: str = MUTED) -> str:
    content, width = _wordmark_parts(200.0, ink, sub)
    if not plate:
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="300" viewBox="0 0 {width:.0f} 300" role="img" aria-label="Scrapling Studio">
  <defs>{GRADIENT}</defs>
  {content}
</svg>"""
    plate_w = width + 64
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{plate_w:.0f}" height="300" viewBox="0 0 {plate_w:.0f} 300" role="img" aria-label="Scrapling Studio">
  <defs>
    {GRADIENT}
    <linearGradient id="plate" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{BG}"/>
      <stop offset="0.6" stop-color="#0f172a"/>
      <stop offset="1" stop-color="#171033"/>
    </linearGradient>
  </defs>
  <rect width="{plate_w:.0f}" height="300" rx="26" fill="url(#plate)"/>
  <rect x="1.5" y="1.5" width="{plate_w - 3:.0f}" height="297" rx="24.5" fill="none" stroke="{LINE}" stroke-width="3"/>
  <g transform="translate(32 0)">{content}</g>
</svg>"""


def build_mark() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512" role="img" aria-label="Scrapling Studio mark">
  <defs>
    {GRADIENT}
    <radialGradient id="glow" cx="0.72" cy="0.18" r="0.75">
      <stop offset="0" stop-color="{CYAN}" stop-opacity="0.20"/>
      <stop offset="1" stop-color="{BG}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="512" height="512" rx="112" fill="{PANEL}"/>
  <rect width="512" height="512" rx="112" fill="url(#glow)"/>
  <rect x="6" y="6" width="500" height="500" rx="106" fill="none" stroke="{LINE}" stroke-width="4"/>
  <!-- S -->
  <path d="{S_PATH}" fill="url(#g)" transform="translate(150 380) scale(0.36 -0.36)"/>
  <!-- typographic multiply -->
  <g stroke="{AMBER}" stroke-width="13" stroke-linecap="round">
    <line x1="386" y1="122" x2="446" y2="182"/>
    <line x1="446" y1="122" x2="386" y2="182"/>
  </g>
</svg>"""


def build_favicon() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 512 512" role="img" aria-label="Scrapling Studio">
  <defs>{GRADIENT}</defs>
  <rect width="512" height="512" rx="112" fill="{PANEL}"/>
  <path d="{S_PATH}" fill="url(#g)" transform="translate(150 380) scale(0.36 -0.36)"/>
</svg>"""


def build_social() -> str:
    baseline = 372.0
    body, end = word(700, "scrapling", 132, 300, baseline, -4.5)
    studio, end2 = word(500, "STUDIO", 38, end + 22, baseline - 2, 11, MUTED)
    mark = f"""<g transform="translate(96 190) scale(0.36)">
    <rect width="512" height="512" rx="112" fill="{PANEL}"/>
    <rect x="6" y="6" width="500" height="500" rx="106" fill="none" stroke="{LINE}" stroke-width="4"/>
    <path d="{S_PATH}" fill="url(#g)" transform="translate(150 380) scale(0.36 -0.36)"/>
    <g stroke="{AMBER}" stroke-width="13" stroke-linecap="round">
      <line x1="356" y1="118" x2="422" y2="184"/>
      <line x1="422" y1="118" x2="356" y2="184"/>
    </g>
  </g>"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="640" viewBox="0 0 1280 640">
  <defs>
    {GRADIENT}
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{BG}"/>
      <stop offset="0.6" stop-color="#0f172a"/>
      <stop offset="1" stop-color="#171033"/>
    </linearGradient>
  </defs>
  <rect width="1280" height="640" fill="url(#bg)"/>
  <g opacity="0.16" stroke="{LINE}" stroke-width="1">
    {"".join(f'<line x1="{x}" y1="0" x2="{x}" y2="640"/>' for x in range(0, 1281, 64))}
    {"".join(f'<line x1="0" y1="{y}" x2="1280" y2="{y}"/>' for y in range(0, 641, 64))}
  </g>
  {mark}
  {body}
  {studio}
  <rect x="300" y="430" width="640" height="4" rx="2" fill="url(#g)"/>
  <text x="300" y="500" font-family="Segoe UI, Arial, 'DejaVu Sans', sans-serif" font-size="26" fill="{MUTED}">Stealth collection · Kaggle Cloud GPU · UHD video forensics</text>
</svg>"""


def main() -> None:
    global FONT
    parser = argparse.ArgumentParser(description="Build the Scrapling Studio typographic identity.")
    parser.add_argument("--font", required=True, type=Path, help="Path to SpaceGrotesk[wght].ttf")
    args = parser.parse_args()
    FONT = args.font
    if not FONT.is_file():
        raise SystemExit(f"[!] Font not found: {FONT}")

    global S_PATH
    s_font = face(700)
    s_set = s_font.getGlyphSet()
    pen = SVGPathPen(s_set)
    s_set[s_font.getBestCmap()[ord("S")]].draw(pen)
    S_PATH = pen.getCommands()

    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets" / "logo.svg").write_text(build_wordmark(plate=True), encoding="utf-8")
    (ROOT / "assets" / "logo-dark.svg").write_text(build_wordmark(plate=False, ink=TEXT), encoding="utf-8")
    (ROOT / "assets" / "logo-light.svg").write_text(build_wordmark(plate=False, ink="#0f172a", sub="#475569"), encoding="utf-8")
    (ROOT / "assets" / "logo-mark.svg").write_text(build_mark(), encoding="utf-8")
    (ROOT / "assets" / "favicon.svg").write_text(build_favicon(), encoding="utf-8")
    (ROOT / "assets" / "social-preview.svg").write_text(build_social(), encoding="utf-8")
    static = ROOT / "scrapling_studio" / "web" / "static"
    static.mkdir(parents=True, exist_ok=True)
    (static / "favicon.svg").write_text(build_favicon(), encoding="utf-8")
    print("[+] assets/logo.svg, logo-dark.svg, logo-light.svg, logo-mark.svg, favicon.svg, social-preview.svg")
    print("[+] scrapling_studio/web/static/favicon.svg")


if __name__ == "__main__":
    FONT = Path()
    S_PATH = ""
    main()
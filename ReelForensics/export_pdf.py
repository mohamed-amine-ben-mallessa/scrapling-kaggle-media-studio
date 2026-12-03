#!/usr/bin/env python3
"""
export_pdf.py — Bundle ReelForensics UHD boards into a single PDF report.

Pillow-only (no extra dependency). Each `3080 × 2940 px` board is scaled to fit an
A4 portrait page, an optional cover page is generated, and every page gets a
footer with the board name and page number.

Examples
--------
    python3 ReelForensics/export_pdf.py -i output_v2 -o forensic_report.pdf
    python3 ReelForensics/export_pdf.py -i output_v2 --title "Creator DNA — Batch 10"
    python3 ReelForensics/export_pdf.py -i output_v2 --no-cover --dpi 150
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable, List, Optional

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent
A4_AT_150_DPI = (1240, 1754)
INK = (17, 24, 39)
MUTED = (107, 114, 128)
ACCENT = (239, 68, 68)
BG = (250, 250, 252)

FONT_CANDIDATES = {
    False: (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ),
    True: (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
}


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES[bold]:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def natural_key(path: Path) -> List[object]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


def collect_boards(source: Path) -> List[Path]:
    if source.is_file() and source.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        return [source]
    if not source.exists():
        raise SystemExit(f"[!] Input not found: {source}")
    boards = [p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}]
    boards = [p for p in boards if "timeline" not in p.name.lower()]
    return sorted(boards, key=natural_key)


def render_cover(size: tuple[int, int], title: str, subtitle: str, count: int) -> Image.Image:
    page = Image.new("RGB", size, BG)
    draw = ImageDraw.Draw(page)
    width, height = size

    draw.rectangle([0, 0, width, 18], fill=ACCENT)
    draw.text((90, 300), "REELFORENSICS V2", font=load_font(30, bold=True), fill=ACCENT)
    draw.text((90, 355), title, font=load_font(58, bold=True), fill=INK)

    y = 470
    for line in subtitle.split("\n"):
        draw.text((90, y), line, font=load_font(26), fill=MUTED)
        y += 40

    draw.line([(90, height - 250), (width - 90, height - 250)], fill=(226, 232, 240), width=2)
    draw.text((90, height - 210), f"{count} forensic board(s)", font=load_font(26, bold=True), fill=INK)
    draw.text(
        (90, height - 165),
        "Multimodal video forensics — Whisper · EasyOCR · OpenCV · Qwen2.5-VL",
        font=load_font(20),
        fill=MUTED,
    )
    return page


def fit_on_page(board: Image.Image, page_size: tuple[int, int], caption: str) -> Image.Image:
    width, height = page_size
    margin_x, margin_top, margin_bottom = 60, 70, 110
    page = Image.new("RGB", page_size, (255, 255, 255))
    draw = ImageDraw.Draw(page)

    draw.text((margin_x, 26), caption, font=load_font(20, bold=True), fill=INK)

    max_w = width - 2 * margin_x
    max_h = height - margin_top - margin_bottom
    scale = min(max_w / board.width, max_h / board.height)
    new_size = (max(1, int(board.width * scale)), max(1, int(board.height * scale)))
    resized = board.convert("RGB").resize(new_size, Image.LANCZOS)
    x = (width - new_size[0]) // 2
    y = margin_top + (max_h - new_size[1]) // 2
    page.paste(resized, (x, y))
    return page


def export_pdf(
    boards: Iterable[Path],
    output: Path,
    title: Optional[str] = None,
    subtitle: str = "Automated multimodal analysis of public short-form video.",
    dpi: int = 150,
    cover: bool = True,
) -> Path:
    board_list = list(boards)
    if not board_list:
        raise SystemExit("[!] No board image found (expected .png/.jpg files).")

    scale = dpi / 150.0
    page_size = (int(A4_AT_150_DPI[0] * scale), int(A4_AT_150_DPI[1] * scale))
    pages: List[Image.Image] = []

    if cover:
        pages.append(render_cover(page_size, title or "Forensic Report", subtitle, len(board_list)))

    for index, path in enumerate(board_list, 1):
        with Image.open(path) as board:
            caption = f"{index:02d}/{len(board_list):02d} — {path.stem.replace('_', ' ')}"
            pages.append(fit_on_page(board, page_size, caption))

    for number, page in enumerate(pages, 1):
        draw = ImageDraw.Draw(page)
        width, height = page.size
        footer = f"Page {number} / {len(pages)}"
        draw.text((width - 200, height - 45), footer, font=load_font(16), fill=MUTED)
        draw.text((60, height - 45), "Scrapling × Kaggle Media Studio", font=load_font(16), fill=MUTED)

    output.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(output, "PDF", resolution=dpi, save_all=True, append_images=pages[1:])
    return output


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Export ReelForensics UHD boards as a PDF report.")
    p.add_argument("-i", "--input", type=Path, default=PROJECT_ROOT / "output_v2", help="Board directory or single image")
    p.add_argument("-o", "--output", type=Path, default=Path("forensic_report.pdf"), help="Output PDF path")
    p.add_argument("--title", type=str, default=None, help="Cover title")
    p.add_argument("--subtitle", type=str, default="Automated multimodal analysis of public short-form video.")
    p.add_argument("--dpi", type=int, default=150, help="PDF resolution (default: 150)")
    p.add_argument("--no-cover", action="store_true", help="Skip the cover page")
    return p


def main() -> None:
    args = build_parser().parse_args()
    boards = collect_boards(args.input)
    out = export_pdf(
        boards,
        args.output,
        title=args.title,
        subtitle=args.subtitle,
        dpi=args.dpi,
        cover=not args.no_cover,
    )
    print(f"[+] {len(boards)} board(s) exported -> {out.resolve()} ({out.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
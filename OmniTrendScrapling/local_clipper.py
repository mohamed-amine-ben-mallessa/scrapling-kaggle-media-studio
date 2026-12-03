#!/usr/bin/env python3
"""
local_clipper.py — Local FFmpeg fallback (no Kaggle account required).

Reads any catalog produced by the Scrapling collectors (OmniTrend movies/anime,
Sakuga anime, Shinobi episodes), downloads the source locally, runs the same
multimodal climax detector (`detect_and_slice_viral`) and exports 16:9 + 9:16
masters with FFmpeg.

This is the offline counterpart of `kaggle_omnitrend_cli.py deploy`: slower and
bandwidth-heavy, but it needs no Kaggle token, no GPU and no private Dataset.

Examples
--------
    python3 OmniTrendScrapling/local_clipper.py --limit 3 --top-k 2
    python3 OmniTrendScrapling/local_clipper.py --catalog my_catalog.json -o clips
    python3 OmniTrendScrapling/local_clipper.py --no-vertical --max-height 1080
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from universal_video_clipper import (
    UniversalVideoExtractor,
    detect_and_slice_viral,
    resolve_ffmpeg_bin,
)

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_CATALOGS = [
    PROJECT_ROOT / "data" / "movies_viral_scenes_catalog.json",
    PROJECT_ROOT / "data" / "anime_discovered_sakuga_clips.json",
    PROJECT_ROOT.parent / "ShinobiScrapling" / "data" / "all_1013_episodes_multisource.json",
    PROJECT_ROOT.parent / "MangaTrendScrapling" / "data" / "sakuga_multimanga_catalog.json",
]

URL_KEYS = ("direct_mp4_1080p", "direct_mp4_720p", "file_url", "sakuga_top_mp4", "hls_m3u8_url")
PAGE_KEYS = ("page_url", "source_url", "url", "video_page")


def load_catalog(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        raise SystemExit(f"[!] Catalog not found: {path}")
    if path.suffix.lower() == ".csv":
        import csv

        with path.open("r", encoding="utf-8", newline="") as fh:
            return [dict(row) for row in csv.DictReader(fh)]
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        for key in ("items", "data", "catalog", "results"):
            if isinstance(data.get(key), list):
                return data[key]
        raise SystemExit(f"[!] Unsupported JSON catalog shape in {path}")
    if not isinstance(data, list):
        raise SystemExit(f"[!] Unsupported JSON catalog shape in {path}")
    return data


def first_value(item: Dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def item_label(item: Dict[str, Any], index: int) -> str:
    for key in ("movie_title", "series_title", "title_en", "scene_title", "title"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            slug = "".join(ch if ch.isalnum() else "_" for ch in value.lower())[:40].strip("_")
            if slug:
                return slug
    return f"item{index:03d}"


def has_playable_source(item: Dict[str, Any]) -> bool:
    return bool(first_value(item, URL_KEYS) or first_value(item, PAGE_KEYS))


def download_source(
    item: Dict[str, Any],
    out_path: Path,
    extractor: UniversalVideoExtractor,
    max_height: int,
) -> Path:
    direct = first_value(item, URL_KEYS)
    page = first_value(item, PAGE_KEYS)
    if direct:
        referer = page or "https://www.imdb.com/"
        try:
            return extractor.fetch_direct_mp4(direct, out_path, referer=referer)
        except Exception as exc:  # pragma: no cover - network dependent
            print(f"    [!] Direct stream failed ({exc}); trying page/yt-dlp...")
    if page:
        if "youtube.com" in page or "youtu.be" in page:
            return extractor.fetch_ytdlp_viral_section(page, out_path, max_height=max_height)
        return extractor.fetch_stealth_hls_or_mp4(page, out_path)
    raise RuntimeError("No usable direct URL or page URL in catalog entry")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Local FFmpeg climax clipper — 16:9 + 9:16 without Kaggle.",
    )
    p.add_argument("--catalog", type=Path, default=None, help="Catalog JSON/CSV (auto-detected if omitted)")
    p.add_argument("--limit", type=int, default=5, help="Maximum catalog entries to process (default: 5)")
    p.add_argument("--top-k", type=int, default=2, help="Climaxes per source (default: 2)")
    p.add_argument("-o", "--out", type=Path, default=Path("local_clips"), help="Output directory")
    p.add_argument("--no-vertical", action="store_true", help="Skip the 9:16 vertical master")
    p.add_argument("--max-height", type=int, default=1080, help="Maximum download height (default: 1080)")
    p.add_argument("--keep-source", action="store_true", help="Keep the downloaded source video")
    p.add_argument("--dry-run", action="store_true", help="List the sources that would be processed")
    return p


def main() -> None:
    args = build_parser().parse_args()
    resolve_ffmpeg_bin()  # Fail fast with a clear message if FFmpeg is missing.

    catalog = args.catalog
    if catalog is None:
        catalog = next((p for p in DEFAULT_CATALOGS if p.is_file()), None)
        if catalog is None:
            raise SystemExit("[!] No default catalog found; pass --catalog <file.json>.")
    items = [item for item in load_catalog(catalog) if has_playable_source(item)][: max(1, args.limit)]
    if not items:
        raise SystemExit(f"[!] No playable entry in {catalog} (expected one of {URL_KEYS + PAGE_KEYS}).")

    print(f"[*] Catalog: {catalog}")
    print(f"[*] {len(items)} source(s) selected · {args.top_k} climax(es) each · vertical={'off' if args.no_vertical else 'on'}")
    if args.dry_run:
        for i, item in enumerate(items, 1):
            print(f"    {i:02d}. {item_label(item, i)} <- {first_value(item, URL_KEYS) or first_value(item, PAGE_KEYS)}")
        return

    out_dir: Path = args.out
    raw_dir = out_dir / "_sources"
    raw_dir.mkdir(parents=True, exist_ok=True)
    summary: Dict[str, Any] = {
        "catalog": str(catalog),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "limits": {"sources": len(items), "top_k": args.top_k, "vertical": not args.no_vertical},
        "results": [],
    }
    failures = 0

    with UniversalVideoExtractor() as extractor:
        for index, item in enumerate(items, 1):
            label = item_label(item, index)
            source = raw_dir / f"{index:03d}_{label}.mp4"
            print(f"\n[{index}/{len(items)}] {label}")
            try:
                if not source.exists() or source.stat().st_size < 4096:
                    print("    > downloading source...")
                    source = download_source(item, source, extractor, args.max_height)
                print(f"    > analyzing {source.name} ({source.stat().st_size / 1e6:.1f} MB)...")
                report = detect_and_slice_viral(
                    video_path=source,
                    out_dir=out_dir / label,
                    prefix=label,
                    top_k=args.top_k,
                    export_vertical_9x16=not args.no_vertical,
                )
                summary["results"].append(
                    {
                        "label": label,
                        "catalog_entry": {k: item.get(k) for k in ("movie_title", "series_title", "title_en", "page_url") if item.get(k)},
                        "source_duration_s": report.get("duration_s"),
                        "clips": report.get("highlights", []),
                    }
                )
                print(f"    > {len(report.get('highlights', []))} climax(es) exported to {out_dir / label}")
            except Exception as exc:
                failures += 1
                print(f"    [!] Failed: {exc}")
                summary["results"].append({"label": label, "error": str(exc)})
            finally:
                if not args.keep_source and source.exists():
                    source.unlink(missing_ok=True)

    if not args.keep_source:
        shutil.rmtree(raw_dir, ignore_errors=True)

    report_path = out_dir / "local_clip_report.json"
    report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] Report: {report_path}")
    print(f"[+] {len(summary['results']) - failures} source(s) ok · {failures} failure(s)")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
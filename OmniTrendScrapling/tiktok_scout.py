#!/usr/bin/env python3
"""
tiktok_scout.py — Public TikTok metadata connector (no API key, no login).

Strategy
--------
1. **oEmbed** (`https://www.tiktok.com/oembed?url=...`) is public and stable:
   title, author, author URL and thumbnail.
2. **Page hydration JSON** is parsed when available for engagement counters
   (`playCount`, `diggCount`, `commentCount`, `shareCount`) and creation time.

TikTok heavily relies on client-side rendering, so profile listing is best-effort:
pass explicit video URLs for deterministic results.

Examples
--------
    python3 OmniTrendScrapling/tiktok_scout.py --urls https://www.tiktok.com/@user/video/7300000000000000000
    python3 OmniTrendScrapling/tiktok_scout.py --from-file tiktok_urls.txt
    python3 OmniTrendScrapling/tiktok_scout.py --handle somecreator --limit 10
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from scrapling.fetchers import FetcherSession

try:  # installed package / repo-root import
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger
except ModuleNotFoundError:  # flat-script execution: python OmniTrendScrapling/tiktok_scout.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger

_LOG = get_logger("omnitrend.tiktok_scout")
_LIMITER = RateLimiter(min_interval=1.0)

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
OEMBED = "https://www.tiktok.com/oembed?url={url}"
VIDEO_RE = re.compile(r"/(?:video|photo)/(\d+)")
HANDLE_RE = re.compile(r"(?:tiktok\.com/)?@([A-Za-z0-9._-]+)")
STATS_RE = re.compile(r'"stats":\{"diggCount":(\d+),"shareCount":(\d+),"commentCount":(\d+),"playCount":(\d+)')
CREATE_RE = re.compile(r'"createTime":"(\d{4}-\d{2}-\d{2}T[^"]+)"')


def normalize_url(raw: str) -> Optional[str]:
    raw = raw.strip()
    if not raw:
        return None
    if raw.startswith("http"):
        return raw.split("?")[0] if "/video/" in raw else raw
    if raw.isdigit():
        return f"https://www.tiktok.com/@_/video/{raw}"
    handle = HANDLE_RE.search(raw)
    if handle:
        return f"https://www.tiktok.com/@{handle.group(1)}"
    return None


def extract_video_id(url: str) -> Optional[str]:
    match = VIDEO_RE.search(url)
    return match.group(1) if match else None


def fetch_video(url: str, session: FetcherSession) -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "platform": "tiktok",
        "video_id": extract_video_id(url),
        "url": url,
    }
    try:
        resp = fetch_with_retry(
            session,
            OEMBED.format(url=quote(url, safe="")),
            timeout=45,
            limiter=_LIMITER,
            logger=_LOG,
        )
        if resp.status == 200:
            payload = json.loads(resp.body.decode("utf-8", errors="ignore"))
            record.update(
                {
                    "title": payload.get("title"),
                    "author_name": payload.get("author_name"),
                    "author_url": payload.get("author_url"),
                    "thumbnail_url": payload.get("thumbnail_url"),
                }
            )
        else:
            record["oembed_status"] = resp.status
    except Exception as exc:  # pragma: no cover - network dependent
        record["oembed_error"] = str(exc)

    try:
        page = fetch_with_retry(session, url, timeout=60, limiter=_LIMITER, logger=_LOG)
        if page.status == 200:
            html = page.body.decode("utf-8", errors="ignore")
            stats = STATS_RE.search(html)
            if stats:
                record.update(
                    {
                        "play_count": int(stats.group(4)),
                        "like_count": int(stats.group(1)),
                        "comment_count": int(stats.group(3)),
                        "share_count": int(stats.group(2)),
                    }
                )
            created = CREATE_RE.search(html)
            if created:
                record["create_time"] = created.group(1)
    except Exception as exc:  # pragma: no cover - network dependent
        record["page_error"] = str(exc)

    return record


def discover_handle(handle: str, limit: int, session: FetcherSession) -> List[str]:
    """Best-effort profile listing from the hydrated HTML."""
    url = f"https://www.tiktok.com/@{handle.lstrip('@')}"
    urls: List[str] = []
    try:
        resp = fetch_with_retry(session, url, timeout=60, limiter=_LIMITER, logger=_LOG)
        if resp.status != 200:
            _LOG.debug("handle %s page returned HTTP %s", handle, resp.status)
            return urls
        html = resp.body.decode("utf-8", errors="ignore")
        for match in re.finditer(r'"id":"(\d{15,25})"', html):
            candidate = f"https://www.tiktok.com/@{handle.lstrip('@')}/video/{match.group(1)}"
            if candidate not in urls:
                urls.append(candidate)
            if len(urls) >= limit:
                break
    except Exception:
        pass
    return urls


def read_urls(args: argparse.Namespace) -> List[str]:
    raw: List[str] = list(args.urls or [])
    if args.from_file:
        path = Path(args.from_file)
        if not path.is_file():
            raise SystemExit(f"[!] URL file not found: {path}")
        raw.extend(line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#"))
    return raw


def write_catalog(records: List[Dict[str, Any]], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "tiktok_catalog.json"
    csv_path = out_dir / "tiktok_catalog.csv"
    json_path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    fields = [
        "platform", "video_id", "url", "title", "author_name", "author_url",
        "play_count", "like_count", "comment_count", "share_count",
        "create_time", "thumbnail_url",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    return json_path, csv_path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Public TikTok metadata connector (oEmbed + hydrated JSON).")
    p.add_argument("--urls", nargs="*", default=[], help="TikTok video URLs")
    p.add_argument("--from-file", type=str, default=None, help="File with one URL per line")
    p.add_argument("--handle", type=str, default=None, help="Best-effort profile listing (@handle)")
    p.add_argument("--limit", type=int, default=10, help="Max videos from --handle (default: 10)")
    p.add_argument("-o", "--out", type=Path, default=DATA_DIR, help="Output directory")
    p.add_argument("--delay", type=float, default=1.2, help="Delay between requests in seconds")
    return p


def main() -> None:
    args = build_parser().parse_args()
    targets = [normalize_url(u) for u in read_urls(args)]
    targets = [t for t in targets if t and "/video/" in t]

    records: List[Dict[str, Any]] = []
    with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=60) as session:
        if args.handle:
            discovered = discover_handle(args.handle, args.limit, session)
            print(f"[*] @{args.handle.lstrip('@')}: {len(discovered)} video URL(s) discovered")
            targets.extend(discovered)
        targets = list(dict.fromkeys(targets))
        if not targets:
            sys.exit("[!] No TikTok video URL. Pass --urls, --from-file or a handle with public videos.")

        for index, url in enumerate(targets, 1):
            print(f"[{index}/{len(targets)}] {url}")
            record = fetch_video(url, session)
            records.append(record)
            print(f"    author={record.get('author_name')} title={(record.get('title') or '')[:60]!r}")
            _LOG.debug("video %s -> author=%s status=%s", url, record.get("author_name"), record.get("oembed_status"))
            if args.delay and index < len(targets):
                time.sleep(args.delay)

    json_path, csv_path = write_catalog(records, args.out)
    _LOG.debug("catalog written: %d record(s) -> %s", len(records), json_path)
    print(f"[+] {len(records)} record(s) -> {json_path} + {csv_path}")


if __name__ == "__main__":
    main()
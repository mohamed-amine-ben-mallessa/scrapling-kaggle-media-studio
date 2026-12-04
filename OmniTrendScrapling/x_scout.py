#!/usr/bin/env python3
"""
x_scout.py — Public X/Twitter post metadata connector (no API key, no login).

Uses the public syndication endpoint
(`https://cdn.syndication.twimg.com/tweet-result?id=<id>&lang=en`) which returns
the same JSON payload embedded in public embed widgets: author, text, engagement
counters, media details and creation date.

Search timelines require authentication, so this connector works on explicit post
URLs / IDs (or a file), which also keeps the crawler polite and deterministic.

Examples
--------
    python3 OmniTrendScrapling/x_scout.py --urls https://x.com/user/status/1800000000000000000
    python3 OmniTrendScrapling/x_scout.py --from-file tweet_urls.txt
    python3 OmniTrendScrapling/x_scout.py --ids 1800000000000000000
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

from scrapling.fetchers import FetcherSession

try:  # installed package / repo-root import
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger
except ModuleNotFoundError:  # flat-script execution: python OmniTrendScrapling/x_scout.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger

_LOG = get_logger("omnitrend.x_scout")
_LIMITER = RateLimiter(min_interval=1.0)

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
SYNDICATION = "https://cdn.syndication.twimg.com/tweet-result?id={tid}&lang=en&token=a"
STATUS_RE = re.compile(r"(?:twitter\.com|x\.com)/[^/]+/status(?:es)?/(\d+)")
BARE_ID_RE = re.compile(r"^\d{15,25}$")


def normalize_target(raw: str) -> Optional[str]:
    raw = raw.strip()
    if not raw:
        return None
    if BARE_ID_RE.match(raw):
        return raw
    match = STATUS_RE.search(raw)
    return match.group(1) if match else None


def media_urls(payload: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    for media in payload.get("mediaDetails") or []:
        if isinstance(media, dict) and media.get("media_url_https"):
            urls.append(media["media_url_https"])
    for photo in payload.get("photos") or []:
        if isinstance(photo, dict) and photo.get("url"):
            urls.append(photo["url"])
    video = payload.get("video")
    if isinstance(video, dict):
        variants = video.get("variants") or []
        for variant in variants:
            if isinstance(variant, dict) and variant.get("src"):
                urls.append(variant["src"])
                break
    return list(dict.fromkeys(urls))


def fetch_post(post_id: str, session: FetcherSession) -> Dict[str, Any]:
    record: Dict[str, Any] = {"platform": "x", "post_id": post_id, "url": f"https://x.com/i/status/{post_id}"}
    try:
        resp = fetch_with_retry(
            session,
            SYNDICATION.format(tid=post_id),
            timeout=45,
            limiter=_LIMITER,
            logger=_LOG,
        )
        if resp.status != 200:
            _LOG.debug("post %s returned HTTP %s", post_id, resp.status)
            record["error"] = f"HTTP {resp.status}"
            return record
        payload = json.loads(resp.body.decode("utf-8", errors="ignore"))
        user = payload.get("user") or {}
        record.update(
            {
                "text": payload.get("text"),
                "created_at": payload.get("created_at"),
                "lang": payload.get("lang"),
                "author_name": user.get("name"),
                "screen_name": user.get("screen_name"),
                "verified": user.get("verified"),
                "followers_count": user.get("followers_count"),
                "favorite_count": payload.get("favorite_count"),
                "conversation_count": payload.get("conversation_count"),
                "media_urls": media_urls(payload),
                "hashtags": [h.get("text") for h in payload.get("entities", {}).get("hashtags", []) if isinstance(h, dict)],
            }
        )
    except Exception as exc:  # pragma: no cover - network dependent
        record["error"] = str(exc)
    return record


def read_targets(args: argparse.Namespace) -> List[str]:
    raw: List[str] = list(args.urls or []) + list(args.ids or [])
    if args.from_file:
        path = Path(args.from_file)
        if not path.is_file():
            raise SystemExit(f"[!] URL file not found: {path}")
        raw.extend(line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#"))
    return raw


def write_catalog(records: List[Dict[str, Any]], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "x_catalog.json"
    csv_path = out_dir / "x_catalog.csv"
    json_path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    fields = [
        "platform", "post_id", "url", "author_name", "screen_name", "text", "created_at", "lang",
        "favorite_count", "conversation_count", "followers_count", "verified", "hashtags", "media_urls", "error",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    return json_path, csv_path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Public X/Twitter post metadata connector (syndication JSON).")
    p.add_argument("--urls", nargs="*", default=[], help="Post URLs")
    p.add_argument("--ids", nargs="*", default=[], help="Numeric post IDs")
    p.add_argument("--from-file", type=str, default=None, help="File with one URL/ID per line")
    p.add_argument("-o", "--out", type=Path, default=DATA_DIR, help="Output directory")
    p.add_argument("--delay", type=float, default=0.8, help="Delay between requests in seconds")
    return p


def main() -> None:
    args = build_parser().parse_args()
    ids = [normalize_target(t) for t in read_targets(args)]
    ids = list(dict.fromkeys(t for t in ids if t))
    if not ids:
        sys.exit("[!] No valid post ID/URL. Pass --urls, --ids or --from-file.")

    records: List[Dict[str, Any]] = []
    with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=45) as session:
        for index, post_id in enumerate(ids, 1):
            print(f"[{index}/{len(ids)}] {post_id}")
            record = fetch_post(post_id, session)
            records.append(record)
            if record.get("error"):
                print(f"    [!] {record['error']}")
                _LOG.debug("post %s failed: %s", post_id, record["error"])
            else:
                print(f"    @{record.get('screen_name')} :: {(record.get('text') or '')[:70]!r}")
                _LOG.debug("post %s ok (author=%s)", post_id, record.get("screen_name"))
            if args.delay and index < len(ids):
                time.sleep(args.delay)

    json_path, csv_path = write_catalog(records, args.out)
    ok = sum(1 for r in records if not r.get("error"))
    _LOG.debug("catalog written: %d/%d ok -> %s", ok, len(records), json_path)
    print(f"[+] {ok}/{len(records)} record(s) -> {json_path} + {csv_path}")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
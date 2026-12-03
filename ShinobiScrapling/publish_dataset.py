#!/usr/bin/env python3
"""
publish_dataset.py — Publish the 1,013-episode multi-source ranking as a Kaggle Dataset.

The dataset is a *derived compilation*: TVMaze catalog + AnimeFillerList canon
labels + MyAnimeList poll scores + Sakugabooru animation density + IMDb ratings.
It contains no video and no personal data.

Examples
--------
    # dry run: build the staging folder + metadata, no upload
    python3 ShinobiScrapling/publish_dataset.py --dry-run

    # publish publicly (default)
    python3 ShinobiScrapling/publish_dataset.py

    # publish/update a private copy
    python3 ShinobiScrapling/publish_dataset.py --private
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_SRC_DIR = PROJECT_ROOT / "data"
STAGING_DIR = PROJECT_ROOT / "kaggle" / "dataset_public"

DEFAULT_SLUG = "naruto-1013-episodes-multisource-ranking"
DEFAULT_TITLE = "Naruto / Shippuden / Boruto — 1,013 Episodes Multi-Source Ranking"
DESCRIPTION = """\
1,013 episodes of Naruto (220), Naruto Shippuden (500) and Boruto (293), merged from four public sources:

- **TVMaze** — canonical numbering, official titles, air dates
- **AnimeFillerList** — Manga Canon / Mixed Canon / Filler classification
- **MyAnimeList** — community 5★ vote rate per episode
- **Sakugabooru** — key-animation (sakuga) clip count and scores
- **IMDb** — public episode rating and vote count

Files
- `all_1013_episodes_multisource.csv|json` — one row per episode with every source signal
- `top_100_best_episodes_overall.csv`, `top_30_*.csv` — composite ranking (0–100)
- `sakuga_key_moments_catalog.csv|json` — sakuga key moments per episode
- `dataset_summary.json` — coverage and source statistics

Built with Scrapling. Code: https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio
"""


def load_dotenv(env: Dict[str, str]) -> None:
    for candidate in (PROJECT_ROOT / ".env", PROJECT_ROOT.parent / ".env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def require_token() -> Dict[str, str]:
    env = os.environ.copy()
    load_dotenv(env)
    if not env.get("KAGGLE_API_TOKEN", "").strip():
        sys.exit("[!] KAGGLE_API_TOKEN missing (environment or .env).")
    os.environ["KAGGLE_API_TOKEN"] = env["KAGGLE_API_TOKEN"]
    return env


def kaggle_username(env: Dict[str, str]) -> str:
    if env.get("KAGGLE_USERNAME", "").strip():
        return env["KAGGLE_USERNAME"].strip()
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    username = str(api.config_values.get("username") or "").strip()
    if not username:
        sys.exit("[!] Cannot resolve the Kaggle username; set KAGGLE_USERNAME in .env.")
    return username


def run_kaggle(args: List[str], env: Dict[str, str]) -> str:
    proc = subprocess.run(["kaggle", *args], env=env, text=True, capture_output=True)
    output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    if proc.returncode != 0:
        raise RuntimeError(f"kaggle {' '.join(args)} failed:\n{output}")
    return output.strip()


def stage(data_dir: Path, slug: str, title: str, username: str, private: bool) -> Path:
    if not (data_dir / "all_1013_episodes_multisource.csv").is_file():
        sys.exit(f"[!] Missing data in {data_dir}. Run shinobi_sources.py first.")
    shutil.rmtree(STAGING_DIR, ignore_errors=True)
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    copied = 0
    for path in sorted(data_dir.iterdir()):
        if path.is_file() and path.suffix.lower() in {".csv", ".json", ".md"}:
            shutil.copy2(path, STAGING_DIR / path.name)
            copied += 1

    metadata = {
        "title": title,
        "id": f"{username}/{slug}",
        "subtitle": "TVMaze × AnimeFillerList × MyAnimeList × Sakugabooru × IMDb",
        "description": DESCRIPTION,
        "isPrivate": private,
        "licenses": [{"name": "CC-BY-4.0"}],
        "keywords": ["anime", "naruto", "dataset", "ranking", "sakuga", "web scraping"],
        "collaborators": [],
    }
    (STAGING_DIR / "dataset-metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (STAGING_DIR / "README.md").write_text(DESCRIPTION, encoding="utf-8")
    print(f"[*] Staged {copied} file(s) in {STAGING_DIR}")
    return STAGING_DIR


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Publish the 1,013-episode ranking as a Kaggle Dataset.")
    p.add_argument("--slug", type=str, default=DEFAULT_SLUG)
    p.add_argument("--title", type=str, default=DEFAULT_TITLE)
    p.add_argument("--data-dir", type=Path, default=DATA_SRC_DIR)
    p.add_argument("--private", action="store_true", help="Publish as private (default: public)")
    p.add_argument("--dry-run", action="store_true", help="Build the staging folder without uploading")
    p.add_argument("--new", action="store_true", help="Force dataset creation even if it already exists")
    return p


def main() -> None:
    args = build_parser().parse_args()
    env = require_token()
    username = kaggle_username(env)
    folder = stage(args.data_dir, args.slug, args.title, username, args.private)
    ref = f"{username}/{args.slug}"

    if args.dry_run:
        print(f"[+] Dry run complete. Metadata ready for https://www.kaggle.com/datasets/{ref}")
        return

    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    existing = {getattr(ds, "ref", "") for ds in api.dataset_list(user=username, search=args.slug)}
    if ref in existing and not args.new:
        print(f"[*] Updating dataset '{ref}'...")
        print(run_kaggle(["datasets", "version", "-p", str(folder), "-m", "Update ranking", "--dir-mode", "zip"], env))
    else:
        print(f"[*] Creating dataset '{ref}' (private={args.private})...")
        print(run_kaggle(["datasets", "create", "-p", str(folder), "--dir-mode", "zip"], env))

    visibility = "private" if args.private else "public"
    print(f"[+] Published ({visibility}): https://www.kaggle.com/datasets/{ref}")


if __name__ == "__main__":
    main()
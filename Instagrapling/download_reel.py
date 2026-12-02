#!/usr/bin/env python3
"""
download_reel.py — Script CLI réutilisable pour télécharger un ou plusieurs Reels / Posts vidéo Instagram
avec Scrapling (FetcherSession + fallback StealthySession).

Exemples d'utilisation :
  python3 download_reel.py "https://www.instagram.com/reel/DfxiO7ah1Ob/" "https://www.instagram.com/reel/DgOPqV_I6P9/"
  python3 download_reel.py --from-file urls.txt -o downloads/reels --save-metadata
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

from ig_scrapling import InstagramScraplingClient, extract_shortcode, item_to_dict


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Télécharge un ou plusieurs Reels / Posts vidéo Instagram via Scrapling."
    )
    parser.add_argument(
        "urls",
        nargs="*",
        help="Une ou plusieurs URLs (ou shortcodes) de Reels / Posts Instagram.",
    )
    parser.add_argument(
        "-f",
        "--from-file",
        type=Path,
        help="Fichier texte contenant une URL ou un shortcode par ligne.",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("downloads/reels"),
        help="Dossier de destination des vidéos MP4 (défaut: downloads/reels).",
    )
    parser.add_argument(
        "--By-author-prefix",
        "--author-prefix",
        dest="author_prefix",
        action="store_true",
        help="Préfixer le nom du fichier par le nom du créateur (ex: auteur_SHORTCODE.mp4).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Forcer le re-téléchargement même si le fichier MP4 existe déjà.",
    )
    parser.add_argument(
        "--save-metadata",
        action="store_true",
        help="Enregistrer un fichier JSON de métadonnées à côté de chaque vidéo.",
    )
    return parser.parse_args()


def collect_targets(args: argparse.Namespace) -> List[str]:
    targets: List[str] = list(args.urls or [])
    if args.from_file:
        if not args.from_file.exists():
            sys.exit(f"[!] Fichier introuvable : {args.from_file}")
        for line in args.from_file.read_text(encoding="utf-8").splitlines():
            clean = line.strip()
            if clean and not clean.startswith("#"):
                targets.append(clean)
    if not targets:
        sys.exit("[!] Veuillez fournir au moins une URL Instagram ou utiliser --from-file.")
    return targets


def main() -> None:
    args = parse_args()
    targets = collect_targets(args)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    successes = 0
    failures = 0

    with InstagramScraplingClient() as client:
        for idx, target in enumerate(targets, start=1):
            try:
                sc = extract_shortcode(target)
                print(f"[{idx}/{len(targets)}] Analyse de {sc}...")
                item = client.resolve_video(sc, fetch_og=True)
                prefix = f"{item.owner}_" if (args.author_prefix and item.owner) else ""
                paths = client.download_video_item(
                    item,
                    output_dir=args.output_dir,
                    filename_prefix=prefix,
                    skip_existing=not args.overwrite,
                )

                if args.save_metadata:
                    meta_path = args.output_dir / f"{prefix}{item.shortcode}.json"
                    meta_path.write_text(
                        json.dumps(item_to_dict(item), indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )

                for p in paths:
                    mb = p.stat().st_size / (1024 * 1024)
                    dur_info = f", {item.duration_s:.1f}s" if item.duration_s else ""
                    res_info = f", {item.width}x{item.height}" if (item.width and item.height) else ""
                    print(
                        f"    [+] OK (@{item.owner or 'inconnu'}{res_info}{dur_info}, via {item.source_method}) -> {p} ({mb:.2f} Mo)"
                    )
                successes += 1
            except Exception as exc:
                failures += 1
                print(f"    [!] Erreur sur {target} : {exc}", file=sys.stderr)

    print(f"\nTerminé : {successes} réussi(s), {failures} échec(s). Dossier : {args.output_dir.resolve()}")
    if failures > 0 and successes == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
download_profile.py — Script CLI réutilisable pour indexer et télécharger toutes les vidéos
d'un créateur Instagram avec Scrapling (FetcherSession + StealthySession).

Exemples d'utilisation :
  # Télécharger les 40 vidéos les plus récentes + générer l'index complet JSON/CSV :
  python3 download_profile.py "https://www.instagram.com/raikkonenaf" --limit 40

  # Générer uniquement le catalogue complet JSON/CSV de toutes les vidéos sans télécharger les MP4 :
  python3 download_profile.py raikkonenaf --index-only

  # Reprendre le téléchargement à partir d'un index déjà généré (ignore les vidéos déjà présentes) :
  python3 download_profile.py raikkonenaf --from-index downloads/raikkonenaf/raikkonenaf_index.json --limit 50 --offset 40

  # Tout télécharger sur votre machine locale sans limite :
  python3 download_profile.py raikkonenaf --all
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from ig_scrapling import (
    InstagramScraplingClient,
    VideoItem,
    export_profile_index,
    extract_username,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Indexe et télécharge les vidéos d'un profil créateur Instagram via Scrapling."
    )
    parser.add_argument(
        "profile",
        help="URL du profil Instagram ou @username (ex: https://www.instagram.com/raikkonenaf).",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=None,
        help="Dossier de sortie (défaut: downloads/<username>).",
    )
    parser.add_argument(
        "-n",
        "--limit",
        type=int,
        default=40,
        help="Nombre maximum de vidéos à télécharger dans ce lot (défaut: 40 ; utiliser --all pour tout télécharger).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Télécharger toutes les vidéos répertoriées sans limite de nombre.",
    )
    parser.add_argument(
        "--offset",
        type=int,
        default=0,
        help="Indice de départ dans la liste des vidéos (utile pour télécharger par lots, défaut: 0).",
    )
    parser.add_argument(
        "--max-mb",
        type=float,
        default=None,
        help="Plafond optionnel de volume cumulé en Mo pour ce lot (ex: 95).",
    )
    parser.add_argument(
        "--index-only",
        action="store_true",
        help="Générer uniquement les fichiers d'index JSON et CSV sans télécharger les MP4.",
    )
    parser.add_argument(
        "--from-index",
        type=Path,
        default=None,
        help="Utiliser un fichier <username>_index.json existant au lieu de ré-énumérer le profil.",
    )
    parser.add_argument(
        "--sessionid",
        type=str,
        default=os.environ.get("IG_SESSIONID"),
        help="Cookie Instagram sessionid optionnel (ou variable d'env IG_SESSIONID) pour GraphQL authentifié.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Re-télécharger les fichiers MP4 même s'ils existent déjà.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.25,
        help="Délai de politesse (en secondes) entre deux téléchargements (défaut: 0.25).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    username = extract_username(args.profile)
    out_dir = args.output_dir or Path("downloads") / username
    out_dir.mkdir(parents=True, exist_ok=True)

    json_index_path = out_dir / f"{username}_index.json"
    csv_index_path = out_dir / f"{username}_index.csv"

    with InstagramScraplingClient(sessionid=args.sessionid) as client:
        if args.from_index and args.from_index.exists():
            print(f"[*] Chargement de l'index existant : {args.from_index}")
            profile_data: Dict[str, Any] = json.loads(args.from_index.read_text(encoding="utf-8"))
        else:
            print(f"[*] Énumération complète des vidéos de @{username} avec Scrapling...")
            profile_data = client.enumerate_profile_videos(username)
            export_profile_index(profile_data, json_index_path, csv_index_path)
            print(
                f"[+] Profil @{username} ({profile_data.get('full_name') or username}) — "
                f"Abonnés : {profile_data.get('followers_count')} | "
                f"Publications totales : {profile_data.get('posts_count')} | "
                f"Vidéos/Reels indexés : {profile_data.get('total_videos_found')}"
            )
            print(f"[+] Index complet sauvegardé :\n    - {json_index_path}\n    - {csv_index_path}")

        if args.index_only:
            return

        videos: List[Dict[str, Any]] = profile_data.get("videos", [])
        if not videos:
            print("[!] Aucune vidéo trouvée sur ce profil.")
            return

        sliced = videos[args.offset :] if args.all else videos[args.offset : args.offset + args.limit]
        print(
            f"\n[*] Téléchargement du lot : {len(sliced)} vidéo(s) "
            f"(offset={args.offset}, total disponible={len(videos)})..."
        )

        downloaded_count = 0
        skipped_count = 0
        failed_count = 0
        cumulative_mb = 0.0

        for i, entry in enumerate(sliced, start=1):
            sc = entry["shortcode"]
            global_idx = args.offset + i
            prefix = f"{global_idx:03d}_"
            existing = list(out_dir.glob(f"{prefix}{sc}*.mp4")) or list(out_dir.glob(f"{sc}*.mp4"))

            if existing and not args.overwrite:
                size_mb = sum(p.stat().st_size for p in existing) / (1024 * 1024)
                cumulative_mb += size_mb
                skipped_count += 1
                print(f"[{i}/{len(sliced)}] {sc} déjà présent ({size_mb:.2f} Mo) — ignoré.")
                continue

            if args.max_mb is not None and cumulative_mb >= args.max_mb:
                print(
                    f"[*] Plafond de volume atteint ({cumulative_mb:.2f} Mo >= {args.max_mb:.2f} Mo). "
                    f"Arrêt propre du lot."
                )
                break

            try:
                item = client.resolve_video(sc)
                paths = client.download_video_item(
                    item,
                    output_dir=out_dir,
                    filename_prefix=prefix,
                    skip_existing=not args.overwrite,
                )
                batch_mb = sum(p.stat().st_size for p in paths) / (1024 * 1024)
                cumulative_mb += batch_mb
                downloaded_count += 1
                print(
                    f"[{i}/{len(sliced)}] [+] {paths[0].name} ({batch_mb:.2f} Mo, "
                    f"cumul={cumulative_mb:.2f} Mo, via {item.source_method})"
                )
                if args.delay > 0:
                    time.sleep(args.delay)
            except Exception as exc:
                failed_count += 1
                print(f"[{i}/{len(sliced)}] [!] Échec sur {sc} : {exc}", file=sys.stderr)

        print(
            f"\n[+] Récapitulatif @{username} : "
            f"{downloaded_count} téléchargée(s), {skipped_count} déjà présente(s), "
            f"{failed_count} échec(s) | Volume total du lot : {cumulative_mb:.2f} Mo"
        )
        print(f"    Dossier : {out_dir.resolve()}")


if __name__ == "__main__":
    main()

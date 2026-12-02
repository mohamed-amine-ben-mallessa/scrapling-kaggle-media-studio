#!/usr/bin/env python3
"""
download_batch.py — Script CLI unifié et réutilisable acceptant un mélange d'URLs de Reels/Posts
et d'URLs de Profils créateurs Instagram (en arguments ou via --from-file), en partageant une
seule session Scrapling (FetcherSession + StealthySession) pour des performances maximales.

Exemples :
  python3 download_batch.py \
    https://instagram.com/reel/Depk_F-Iw_G \
    https://instagram.com/rabi3_bouden \
    https://instagram.com/malonebrev \
    --profile-limit 12

  python3 download_batch.py --from-file batch_targets.txt --all-profile-videos
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import List

from ig_scrapling import (
    InstagramScraplingClient,
    export_profile_index,
    extract_shortcode,
    extract_username,
    item_to_dict,
)


def is_post_or_reel_url(target: str) -> bool:
    return bool(re.search(r"instagram\.com/(?:[^/?#]+/)?(?:reel|reels|p|tv)/[A-Za-z0-9_-]+", target))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Télécharge en lot un mélange de Reels/Posts et de Profils Instagram via Scrapling."
    )
    parser.add_argument(
        "targets",
        nargs="*",
        help="URLs Instagram (Reels, Posts ou Profils créateurs).",
    )
    parser.add_argument(
        "-f",
        "--from-file",
        type=Path,
        help="Fichier texte contenant une cible (URL Reel ou Profil) par ligne.",
    )
    parser.add_argument(
        "-o",
        "--base-dir",
        type=Path,
        default=Path("downloads"),
        help="Dossier racine des téléchargements (défaut: downloads).",
    )
    parser.add_argument(
        "-n",
        "--profile-limit",
        type=int,
        default=12,
        help="Nombre max de vidéos à télécharger par profil dans ce lot (défaut: 12).",
    )
    parser.add_argument(
        "--all-profile-videos",
        action="store_true",
        help="Télécharger l'intégralité des vidéos de chaque profil sans limite.",
    )
    parser.add_argument(
        "--index-only",
        action="store_true",
        help="Pour les profils, générer uniquement les index JSON/CSV sans télécharger les MP4.",
    )
    parser.add_argument(
        "--sessionid",
        type=str,
        default=os.environ.get("IG_SESSIONID"),
        help="Cookie Instagram sessionid optionnel (ou variable d'env IG_SESSIONID).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Forcer le re-téléchargement des fichiers existants.",
    )
    return parser.parse_args()


def load_targets(args: argparse.Namespace) -> List[str]:
    items: List[str] = list(args.targets or [])
    if args.from_file:
        if not args.from_file.exists():
            sys.exit(f"[!] Fichier introuvable : {args.from_file}")
        for line in args.from_file.read_text(encoding="utf-8").splitlines():
            clean = line.strip()
            if clean and not clean.startswith("#"):
                items.append(clean)
    if not items:
        sys.exit("[!] Aucune cible fournie. Passez des URLs en arguments ou via --from-file.")
    return items


def main() -> None:
    args = parse_args()
    targets = load_targets(args)
    reels_dir = args.base_dir / "reels"
    reels_dir.mkdir(parents=True, exist_ok=True)

    reel_targets = [t for t in targets if is_post_or_reel_url(t)]
    profile_targets = [t for t in targets if not is_post_or_reel_url(t)]

    with InstagramScraplingClient(sessionid=args.sessionid) as client:
        # 1. Traitement des Reels / Posts individuels
        if reel_targets:
            print(f"=== [1/2] Reels / Posts individuels ({len(reel_targets)}) ===")
            for idx, target in enumerate(reel_targets, start=1):
                try:
                    sc = extract_shortcode(target)
                    item = client.resolve_video(sc, fetch_og=True)
                    paths = client.download_video_item(
                        item,
                        output_dir=reels_dir,
                        skip_existing=not args.overwrite,
                    )
                    meta_path = reels_dir / f"{item.shortcode}.json"
                    meta_path.write_text(
                        json.dumps(item_to_dict(item), indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                    mb = sum(p.stat().st_size for p in paths) / (1024 * 1024)
                    print(
                        f"  [{idx}/{len(reel_targets)}] [+] {sc} (@{item.owner or 'inconnu'}, via {item.source_method}) -> {paths[0].name} ({mb:.2f} Mo)"
                    )
                except Exception as exc:
                    print(f"  [{idx}/{len(reel_targets)}] [!] {target} : {exc}", file=sys.stderr)

        # 2. Traitement des Profils créateurs
        if profile_targets:
            print(f"\n=== [2/2] Profils créateurs ({len(profile_targets)}) ===")
            for p_idx, p_target in enumerate(profile_targets, start=1):
                try:
                    username = extract_username(p_target)
                    p_dir = args.base_dir / username
                    p_dir.mkdir(parents=True, exist_ok=True)
                    print(f"\n--- ({p_idx}/{len(profile_targets)}) Indexation de @{username} ---")

                    pdata = client.enumerate_profile_videos(username)
                    json_idx = p_dir / f"{username}_index.json"
                    csv_idx = p_dir / f"{username}_index.csv"
                    export_profile_index(pdata, json_idx, csv_idx)

                    vids = pdata.get("videos", [])
                    print(
                        f"  [+] @{username} ({pdata.get('full_name') or username}) : "
                        f"{len(vids)} vidéo(s) répertoriée(s) -> {csv_idx}"
                    )

                    if args.index_only or not vids:
                        continue

                    to_dl = vids if args.all_profile_videos else vids[: args.profile_limit]
                    dl_ok = 0
                    dl_mb = 0.0
                    for i, v in enumerate(to_dl, start=1):
                        sc = v["shortcode"]
                        prefix = f"{i:03d}_"
                        try:
                            v_item = client.resolve_video(sc)
                            v_paths = client.download_video_item(
                                v_item,
                                output_dir=p_dir,
                                filename_prefix=prefix,
                                skip_existing=not args.overwrite,
                            )
                            sz = sum(p.stat().st_size for p in v_paths) / (1024 * 1024)
                            dl_mb += sz
                            dl_ok += 1
                            print(
                                f"    [{i}/{len(to_dl)}] [+] {v_paths[0].name} ({sz:.2f} Mo, via {v_item.source_method})"
                            )
                            time.sleep(0.15)
                        except Exception as v_exc:
                            print(f"    [{i}/{len(to_dl)}] [!] {sc} : {v_exc}", file=sys.stderr)

                    print(f"  => Lot @{username} terminé : {dl_ok}/{len(to_dl)} vidéo(s) ({dl_mb:.2f} Mo)")
                except Exception as p_exc:
                    print(f"  [!] Erreur profil {p_target} : {p_exc}", file=sys.stderr)


if __name__ == "__main__":
    main()

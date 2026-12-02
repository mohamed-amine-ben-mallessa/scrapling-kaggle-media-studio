#!/usr/bin/env python3
"""
shinobi_pipeline.py — CLI unifié pour :
  1. Scraper & classer les 1 013 épisodes de Naruto / Shippuden / Boruto sur 6 sources ('rank')
  2. Extraire un épisode complet ou ses séquences multi-sources ('fetch')
  3. Détecter les meilleurs moments d'une vidéo complète et la découper en 16:9 + 9:16 ('clip')
  4. Exécuter le pipeline bout-en-bout ('auto')
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from episode_fetcher import ShinobiEpisodeFetcher
from moment_detector import detect_best_moments, slice_moments_and_plot
from shinobi_sources import ShinobiMultiSourceScraper, export_multisource_datasets


def main() -> None:
    p = argparse.ArgumentParser(description="Pipeline ShinobiScrapling — Meilleurs épisodes & découpage automatique.")
    sub = p.add_subparsers(dest="cmd", required=True)

    # 1. rank
    p_rank = sub.add_parser("rank", help="Collecte les 6 sources (IMDb, MAL, AFL, Sakugabooru, TVMaze, AniList) et classe les 1 013 épisodes.")
    p_rank.add_argument("-o", "--out-dir", type=Path, default=Path("data"))
    p_rank.add_argument("--sakuga-pages", type=int, default=10)

    # 2. fetch
    p_fetch = sub.add_parser("fetch", help="Extrait un épisode complet (URL directe, lecteur Web Stealth HLS/MP4, yt-dlp ou Sakuga).")
    p_fetch.add_argument("--mode", choices=["direct", "stealth", "ytdlp", "sakuga"], required=True)
    p_fetch.add_argument("--url", type=str, default=None, help="URL source (pour direct, stealth, ytdlp).")
    p_fetch.add_argument("--series", choices=["naruto", "naruto_shippuden", "boruto"], default="naruto_shippuden")
    p_fetch.add_argument("--episode", type=int, default=375)
    p_fetch.add_argument("--catalog", type=Path, default=Path("data/sakuga_key_moments_catalog.json"))
    p_fetch.add_argument("-o", "--output", type=Path, default=Path("episodes_work"))

    # 3. clip
    p_clip = sub.add_parser("clip", help="Détecte automatiquement les meilleurs moments d'un épisode et les découpe (16:9 + 9:16).")
    p_clip.add_argument("video", type=Path, help="Chemin du fichier vidéo complet (.mp4 / .mkv / .webm).")
    p_clip.add_argument("--subs", type=Path, default=None, help="Sous-titres optionnels (.srt / .vtt / .ass).")
    p_clip.add_argument("--top-k", type=int, default=3, help="Nombre de meilleurs moments à extraire (défaut: 3).")
    p_clip.add_argument("--duration", type=float, default=None, help="Durée cible de chaque extrait en secondes (auto par défaut).")
    p_clip.add_argument("--no-vertical", action="store_true", help="Désactiver l'export 9:16 vertical Reels/TikTok.")
    p_clip.add_argument("--prefix", type=str, default=None, help="Préfixe des fichiers générés.")
    p_clip.add_argument("-o", "--out-dir", type=Path, default=Path("clips_out"))

    args = p.parse_args()

    if args.cmd == "rank":
        scraper = ShinobiMultiSourceScraper()
        recs, sak_posts = scraper.collect_all(sakuga_pages=args.sakuga_pages)
        summary = export_multisource_datasets(recs, sak_posts, args.out_dir)
        print(json.dumps(summary, indent=2, ensure_ascii=False))

    elif args.cmd == "fetch":
        with ShinobiEpisodeFetcher() as fetcher:
            if args.mode == "direct":
                out_f = args.output / f"{args.series}_ep{args.episode:03d}.mp4"
                res = fetcher.fetch_direct_video(args.url, out_f)
                print(f"[+] Épisode téléchargé : {res}")
            elif args.mode == "stealth":
                out_f = args.output / f"{args.series}_ep{args.episode:03d}.mp4"
                res = fetcher.fetch_via_stealth_stream_sniffer(args.url, out_f)
                print(f"[+] Flux extrait & remuxé : {res}")
            elif args.mode == "ytdlp":
                out_f = args.output / f"{args.series}_ep{args.episode:03d}.mp4"
                res = fetcher.fetch_via_ytdlp(args.url, out_f)
                print(f"[+] Vidéo officielle extraite : {res}")
            elif args.mode == "sakuga":
                cat = json.loads(args.catalog.read_text(encoding="utf-8"))
                info = fetcher.fetch_episode_sakuga_reel(args.series, args.episode, cat, args.output)
                print(json.dumps(info, indent=2, ensure_ascii=False))

    elif args.cmd == "clip":
        prefix = args.prefix or args.video.stem
        analysis = detect_best_moments(
            args.video,
            subtitle_path=args.subs,
            top_k=args.top_k,
            clip_duration_s=args.duration,
        )
        rep = slice_moments_and_plot(
            analysis,
            out_dir=args.out_dir,
            prefix=prefix,
            export_vertical_9x16=not args.no_vertical,
        )
        print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

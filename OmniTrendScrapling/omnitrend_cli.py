#!/usr/bin/env python3
"""
omnitrend_cli.py — Interface CLI Unifiée & Réutilisable pour OmniTrendScrapling :
  1. 'movies'   : Trouver des sources vidéos 1080p & scènes virales (Heatmap Most-Replayed) de films connus et récents
  2. 'anime'    : Trouver d'autres séries anime tendances comme One Piece & scraper leurs meilleurs épisodes/Sakuga
  3. 'creators' : Trouver d'autres créateurs tendances (YouTube/Shorts, Instagram, TikTok, Dailymotion) & scraper leurs tops
  4. 'clip'     : Extraire & découper automatiquement n'importe quelle vidéo en 16:9 Cinema HD + 9:16 Vertical
  5. 'charts'   : Générer le tableau de bord visuel HD des films, séries & créateurs découverts
  6. 'all'      : Lancer la découverte complète multi-domaines en une seule commande
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from anime_series_hunter import AnimeSeriesHunter
from creator_scout import DEFAULT_NICHES, CreatorScout
from movie_viral_finder import MovieViralFinder
from universal_video_clipper import UniversalVideoExtractor, detect_and_slice_viral


def generate_omnitrend_dashboard(data_dir: Path, out_dir: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    out_dir.mkdir(parents=True, exist_ok=True)
    mv_path = data_dir / "movies_viral_scenes_catalog.json"
    an_path = data_dir / "anime_like_one_piece_discovered.json"
    cr_path = data_dir / "trending_creators_discovered.json"

    movies: List[Dict[str, Any]] = json.loads(mv_path.read_text(encoding="utf-8")) if mv_path.exists() else []
    animes: List[Dict[str, Any]] = json.loads(an_path.read_text(encoding="utf-8")) if an_path.exists() else []
    creators: List[Dict[str, Any]] = json.loads(cr_path.read_text(encoding="utf-8")) if cr_path.exists() else []

    fig, axes = plt.subplots(1, 3, figsize=(17.5, 5.8), dpi=150)

    # Panneau 1 : Top Scènes Virales de Films (Vues en millions)
    yt_mv = sorted([m for m in movies if m["views_count"] > 0], key=lambda x: x["views_count"], reverse=True)
    seen_m = set()
    top_mv = []
    for m in yt_mv:
        if m["movie_title"] not in seen_m:
            seen_m.add(m["movie_title"])
            top_mv.append(m)
        if len(top_mv) >= 10:
            break
    if top_mv:
        lbls = [f"{m['movie_title'][:24]} ({m['release_year']})" for m in top_mv]
        vals = [m["views_count"] / 1_000_000.0 for m in top_mv]
        y = np.arange(len(lbls))
        axes[0].barh(y, vals, color="#ef4444", alpha=0.9)
        axes[0].set_yticks(y)
        axes[0].set_yticklabels(lbls, fontsize=8.5)
        axes[0].invert_yaxis()
        axes[0].set_xlim(0, max(vals) * 1.18)
        axes[0].set_xlabel("Vues de la scène #1 (Millions)")
        axes[0].set_title("Films Connus & Récents — Scènes Virales")
        axes[0].grid(True, axis="x", alpha=0.25)
        for i, v in enumerate(vals):
            axes[0].text(v + max(vals) * 0.02, i, f"{v:.1f}M", va="center", fontsize=8, fontweight="bold")

    # Panneau 2 : Séries Anime Découvertes (Similaires à One Piece — Volume Sakuga & Top IMDb)
    top_an = sorted(
        [a for a in animes if a.get("sakuga_total_posts", 0) > 0],
        key=lambda x: int(x.get("sakuga_total_posts", 0)),
        reverse=True,
    )[:10]
    if top_an:
        lbls_a = [f"{a['title'][:24]} ({a['top_episode_imdb'] or '-'}★)" for a in top_an]
        vals_a = [int(a["sakuga_total_posts"]) for a in top_an]
        ya = np.arange(len(lbls_a))
        axes[1].barh(ya, vals_a, color="#f59e0b", alpha=0.9)
        axes[1].set_yticks(ya)
        axes[1].set_yticklabels(lbls_a, fontsize=8.5)
        axes[1].invert_yaxis()
        axes[1].set_xlim(0, max(vals_a) * 1.18)
        axes[1].set_xlabel("Séquences Sakugabooru Disponibles")
        axes[1].set_title("Séries Similaires à One Piece Découvertes")
        axes[1].grid(True, axis="x", alpha=0.25)
        for i, v in enumerate(vals_a):
            axes[1].text(v + max(vals_a) * 0.02, i, str(v), va="center", fontsize=8, fontweight="bold")

    # Panneau 3 : Créateurs Tendances Découverts (Top Vues Vidéo/Short en millions)
    plat_code = {"youtube": "YT", "dailymotion": "DM", "instagram": "IG", "tiktok": "TT"}
    top_cr = sorted(
        [c for c in creators if c.get("top_video_views", 0) > 0],
        key=lambda x: int(x.get("top_video_views", 0)),
        reverse=True,
    )[:10]
    if top_cr:
        lbls_c = [
            f"{c['creator_handle'][:20]} [{plat_code.get(c['platform'], c['platform'][:2].upper())}]"
            for c in top_cr
        ]
        vals_c = [c["top_video_views"] / 1_000_000.0 for c in top_cr]
        yc = np.arange(len(lbls_c))
        axes[2].barh(yc, vals_c, color="#3b82f6", alpha=0.9)
        axes[2].set_yticks(yc)
        axes[2].set_yticklabels(lbls_c, fontsize=8.5)
        axes[2].invert_yaxis()
        axes[2].set_xlim(0, max(vals_c) * 1.18)
        axes[2].set_xlabel("Vues Top Vidéo / Short (Millions)")
        axes[2].set_title("Créateurs Tendances Découverts")
        axes[2].grid(True, axis="x", alpha=0.25)
        for i, v in enumerate(vals_c):
            axes[2].text(v + max(vals_c) * 0.02, i, f"{v:.1f}M", va="center", fontsize=8, fontweight="bold")

    fig.suptitle(
        "OmniTrendScrapling — Scènes Virales de Films (2026), Séries Type One Piece & Créateurs Tendances",
        fontsize=12.5,
        fontweight="bold",
    )
    fig.tight_layout()
    out_png = out_dir / "panorama_omnitrend_movies_anime_creators.png"
    fig.savefig(out_png)
    plt.close(fig)
    return out_png


def main() -> None:
    p = argparse.ArgumentParser(description="CLI Unifié OmniTrendScrapling — Films Viraux, Séries Anime & Créateurs.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_mv = sub.add_parser("movies", help="Découvre les films récents/connus, flux 1080p IMDb & scènes virales YouTube.")
    p_mv.add_argument("--movies", nargs="*", default=[])
    p_mv.add_argument("--moviemeter-top", type=int, default=4)
    p_mv.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    p_an = sub.add_parser("anime", help="Découvre des séries tendances similaires à One Piece et scrape leurs séquences.")
    p_an.add_argument("--seed", type=str, default="One Piece")
    p_an.add_argument("--limit", type=int, default=12)
    p_an.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    p_cr = sub.add_parser("creators", help="Découvre des créateurs tendances et classe leurs vidéos/Shorts + comptes IG/TikTok.")
    p_cr.add_argument("--niches", nargs="*", default=DEFAULT_NICHES)
    p_cr.add_argument("--per-niche", type=int, default=4)
    p_cr.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    p_cl = sub.add_parser("clip", help="Extrait & découpe automatiquement une vidéo en 16:9 HD + 9:16 Vertical.")
    p_cl.add_argument("--mode", choices=["local", "direct_mp4", "ytdlp", "stealth"], default="local")
    p_cl.add_argument("source", type=str, help="Chemin local ou URL de la source vidéo.")
    p_cl.add_argument("--start", type=float, default=None, help="Début optionnel pour yt-dlp (ex: pic Most Replayed).")
    p_cl.add_argument("--end", type=float, default=None, help="Fin optionnelle pour yt-dlp.")
    p_cl.add_argument("--top-k", type=int, default=2)
    p_cl.add_argument("--prefix", type=str, default="viral_scene")
    p_cl.add_argument("-o", "--out-dir", type=Path, default=Path("clips_out"))

    p_ch = sub.add_parser("charts", help="Génère le panorama visuel 3-en-1.")
    p_ch.add_argument("--data-dir", type=Path, default=Path("data"))
    p_ch.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    p_all = sub.add_parser("all", help="Exécute movies + anime + creators + charts en une seule commande.")
    p_all.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    args = p.parse_args()

    if args.cmd == "movies":
        print(json.dumps(MovieViralFinder().run(args.out_dir, args.movies, args.moviemeter_top), indent=2, ensure_ascii=False))
    elif args.cmd == "anime":
        print(json.dumps(AnimeSeriesHunter().run(args.out_dir, args.seed, args.limit), indent=2, ensure_ascii=False))
    elif args.cmd == "creators":
        print(json.dumps(CreatorScout().run(args.out_dir, args.niches, args.per_niche), indent=2, ensure_ascii=False))
    elif args.cmd == "clip":
        with UniversalVideoExtractor() as ext:
            if args.mode == "local":
                vpath = Path(args.source)
            elif args.mode == "direct_mp4":
                vpath = ext.fetch_direct_mp4(args.source, args.out_dir / f"_src_{args.prefix}.mp4")
            elif args.mode == "ytdlp":
                vpath = ext.fetch_ytdlp_viral_section(
                    args.source, args.out_dir / f"_src_{args.prefix}.mp4", start_s=args.start, end_s=args.end
                )
            else:
                vpath = ext.fetch_stealth_hls_or_mp4(args.source, args.out_dir / f"_src_{args.prefix}.mp4")
        rep = detect_and_slice_viral(vpath, args.out_dir, prefix=args.prefix, top_k=args.top_k)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    elif args.cmd == "charts":
        pt = generate_omnitrend_dashboard(args.data_dir, args.out_dir)
        print(f"[+] Panorama généré : {pt}")
    elif args.cmd == "all":
        r1 = MovieViralFinder().run(args.out_dir)
        r2 = AnimeSeriesHunter().run(args.out_dir)
        r3 = CreatorScout().run(args.out_dir, DEFAULT_NICHES)
        pt = generate_omnitrend_dashboard(args.out_dir, args.out_dir)
        print(json.dumps({"movies": r1, "anime": r2, "creators": r3, "chart": str(pt)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

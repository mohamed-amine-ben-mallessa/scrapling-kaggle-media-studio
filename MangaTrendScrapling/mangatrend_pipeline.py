#!/usr/bin/env python3
"""
mangatrend_pipeline.py — CLI unifié pour MangaTrendScrapling :
  1. Radar Temps Réel des Mangas & Animes les plus recherchés / tendances ('trends')
  2. Classement Multi-Sources de Hunter x Hunter + Franchises Tendances 2026 + Auto-découverte ('rank')
  3. Extraction d'épisodes complets ou séquences Sakuga ('fetch')
  4. Détection Multimodale des Meilleurs Moments & Découpage FFmpeg 16:9 + 9:16 ('clip')
  5. Génération des Panoramas Graphiques HD ('charts')
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from episode_fetcher import MangaTrendEpisodeFetcher
from moment_detector import detect_best_moments, slice_moments_and_plot
from multimanga_ranker import CURATED_2026_TARGETS, MultiMangaScraper, export_multimanga_data
from trend_radar import fetch_live_trends


def generate_panorama_charts(data_dir: Path, out_dir: Path) -> List[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    out_dir.mkdir(parents=True, exist_ok=True)
    episodes: List[Dict[str, Any]] = json.loads(
        (data_dir / "all_trending_mangas_episodes.json").read_text(encoding="utf-8")
    )
    generated: List[Path] = []

    # 1. Panorama dédié aux 148 épisodes de Hunter x Hunter (2011) par Arc narratif
    hxh = sorted(
        [e for e in episodes if e["series_key"] == "hunter_x_hunter"],
        key=lambda x: x["abs_episode"],
    )
    if hxh:
        fig, ax = plt.subplots(figsize=(13.5, 5.2), dpi=150)
        arcs = [
            (1, 21, "Hunter Exam", "#10b981"),
            (22, 26, "Famille Zoldyck", "#6366f1"),
            (27, 36, "Tour Céleste (Nen)", "#3b82f6"),
            (37, 58, "Yorknew City (Brigade)", "#8b5cf6"),
            (59, 75, "Greed Island", "#f59e0b"),
            (76, 136, "Fourmis Chimères", "#ef4444"),
            (137, 148, "Élection 13e Président", "#14b8a6"),
        ]
        for a0, a1, label, col in arcs:
            ax.axvspan(a0 - 0.5, a1 + 0.5, color=col, alpha=0.10)
            sub_arc = [e for e in hxh if a0 <= e["abs_episode"] <= a1 and not e["is_filler"]]
            if sub_arc:
                ax.scatter(
                    [e["abs_episode"] for e in sub_arc],
                    [e["master_score"] for e in sub_arc],
                    color=col,
                    s=28,
                    alpha=0.9,
                    label=f"{label} (#{a0}-#{a1})",
                )
        fillers = [e for e in hxh if e["is_filler"]]
        if fillers:
            ax.scatter(
                [e["abs_episode"] for e in fillers],
                [e["master_score"] for e in fillers],
                color="#94a3b8",
                marker="x",
                s=34,
                label="Récap / Filler (#13, #26)",
            )
        # Courbe de tendance glissante (fenêtre 5 épisodes)
        ys = np.array([e["master_score"] for e in hxh], dtype=float)
        xs = np.array([e["abs_episode"] for e in hxh], dtype=float)
        if len(ys) >= 5:
            smooth = np.convolve(ys, np.ones(5) / 5.0, mode="valid")
            ax.plot(xs[2:-2], smooth, color="#1e293b", linewidth=1.6, alpha=0.55)

        top_hxh = sorted(
            sorted(hxh, key=lambda x: x["master_score"], reverse=True)[:6],
            key=lambda x: x["abs_episode"],
        )
        offsets = [(-16, 6), (18, -11), (-18, 6), (-22, 6), (0, -13), (22, -4)]
        for idx_lbl, ep in enumerate(top_hxh):
            dx, dy = offsets[idx_lbl % len(offsets)]
            ax.annotate(
                f"#{ep['abs_episode']} ({ep['imdb_rating']})",
                (ep["abs_episode"], ep["master_score"]),
                textcoords="offset points",
                xytext=(dx, dy),
                ha="center",
                fontsize=8,
                fontweight="bold",
                color="#0f172a",
            )
        ax.set_title("Hunter x Hunter (2011) — Panorama Multi-Sources des 148 Épisodes par Arc (IMDb + MAL + Canon)")
        ax.set_xlabel("Numéro d'épisode (1 à 148)")
        ax.set_ylabel("Master Score (/100)")
        ax.set_xlim(0, 150)
        ax.set_ylim(30, 101)
        ax.grid(True, alpha=0.25)
        ax.legend(loc="lower right", fontsize=8, ncol=2)
        fig.tight_layout()
        p1 = out_dir / "panorama_hunter_x_hunter_148_episodes.png"
        fig.savefig(p1)
        plt.close(fig)
        generated.append(p1)

    # 2. Comparatif des Franchises Mangas / Animes les plus recherchés & tendances (Novembre 2026)
    sak_cat_path = data_dir / "sakuga_multimanga_catalog.json"
    sak_cat = json.loads(sak_cat_path.read_text(encoding="utf-8")) if sak_cat_path.exists() else []

    series_order = list(dict.fromkeys(e["series_key"] for e in episodes))
    labels: List[str] = []
    top1_scores: List[float] = []
    top5_means: List[float] = []
    sakuga_totals: List[int] = []

    for sk in series_order:
        sub = sorted([e for e in episodes if e["series_key"] == sk], key=lambda x: x["master_score"], reverse=True)
        if not sub:
            continue
        short_name = sub[0]["series_title"].split("(")[0].strip()
        if sk == "hunter_x_hunter":
            short_name = "Hunter x Hunter (2011)"
        elif sk == "hunter_x_hunter_1999":
            short_name = "Hunter x Hunter (1999)"
        labels.append(short_name)
        top1_scores.append(sub[0]["master_score"])
        top5_means.append(float(np.mean([x["master_score"] for x in sub[: min(5, len(sub))]])))
        sakuga_totals.append(sum(1 for p in sak_cat if p.get("series_key") == sk))

    if labels:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8), dpi=150)
        y_pos = np.arange(len(labels))
        h = 0.36
        ax1.barh(y_pos - h / 2, top1_scores, height=h, color="#ef4444", label="Meilleur Épisode (#1)")
        ax1.barh(y_pos + h / 2, top5_means, height=h, color="#3b82f6", label="Moyenne Top 5 Épisodes")
        ax1.set_yticks(y_pos)
        ax1.set_yticklabels(labels, fontsize=9)
        ax1.invert_yaxis()
        ax1.set_xlim(60, 100)
        ax1.set_xlabel("Master Score Multi-Sources (/100)")
        ax1.set_title("Scores des Meilleurs Épisodes par Franchise (2026)")
        ax1.grid(True, axis="x", alpha=0.25)
        ax1.legend(loc="lower right", fontsize=8)

        ax2.barh(y_pos, sakuga_totals, color="#f59e0b", alpha=0.9)
        ax2.set_yticks(y_pos)
        ax2.set_yticklabels(labels, fontsize=9)
        ax2.invert_yaxis()
        ax2.set_xlim(0, max(sakuga_totals + [100]) * 1.16)
        ax2.set_xlabel("Séquences Clés Sakugabooru Uniques (.mp4/.webm)")
        ax2.set_title("Volume de Séquences Sakuga par Franchise")
        ax2.grid(True, axis="x", alpha=0.25)
        for idx, val in enumerate(sakuga_totals):
            note = "0 (masqué TV)" if val == 0 else str(val)
            ax2.text(val + 6, idx, note, va="center", fontsize=8, fontweight="bold")

        fig.suptitle("MangaTrendScrapling — Comparatif Hunter x Hunter & Mangas/Animes Tendances (Nov. 2026)", fontsize=12, fontweight="bold")
        fig.tight_layout()
        p2 = out_dir / "panorama_2026_trending_mangas_comparison.png"
        fig.savefig(p2)
        plt.close(fig)
        generated.append(p2)

    return generated


def main() -> None:
    p = argparse.ArgumentParser(description="Pipeline MangaTrendScrapling — Tendances 2026, Classement & Découpage.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_tr = sub.add_parser("trends", help="Interroge en direct AniList, MAL Top Airing et Sakugabooru.")
    p_tr.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    p_rk = sub.add_parser("rank", help="Classe Hunter x Hunter + les Mangas/Animes tendances 2026 (+ auto-découverte).")
    p_rk.add_argument("--discover", nargs="*", default=[], help="Titres additionnels à auto-découvrir.")
    p_rk.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    p_ft = sub.add_parser("fetch", help="Extrait un épisode complet ou ses séquences Sakuga.")
    p_ft.add_argument("--mode", choices=["direct", "stealth", "ytdlp", "sakuga"], required=True)
    p_ft.add_argument("--url", type=str, default=None)
    p_ft.add_argument("--series", type=str, default="jujutsu_kaisen")
    p_ft.add_argument("--episode", type=int, default=59)
    p_ft.add_argument("--catalog", type=Path, default=Path("data/sakuga_multimanga_catalog.json"))
    p_ft.add_argument("-o", "--output", type=Path, default=Path("episodes_work"))

    p_cl = sub.add_parser("clip", help="Détecte les meilleurs moments et découpe en 16:9 HD + 9:16 Vertical.")
    p_cl.add_argument("video", type=Path)
    p_cl.add_argument("--subs", type=Path, default=None)
    p_cl.add_argument("--top-k", type=int, default=2)
    p_cl.add_argument("--duration", type=float, default=None)
    p_cl.add_argument("--no-vertical", action="store_true")
    p_cl.add_argument("--prefix", type=str, default=None)
    p_cl.add_argument("-o", "--out-dir", type=Path, default=Path("clips_out"))

    p_ch = sub.add_parser("charts", help="Génère les panoramas graphiques HD.")
    p_ch.add_argument("--data-dir", type=Path, default=Path("data"))
    p_ch.add_argument("-o", "--out-dir", type=Path, default=Path("data"))

    args = p.parse_args()

    if args.cmd == "trends":
        res = fetch_live_trends(args.out_dir)
        print(f"[+] {len(res['anilist_trending_anime_now'])} tendances Anime & {len(res['mal_top_airing_now'])} Top Airing MAL exportés.")

    elif args.cmd == "rank":
        scraper = MultiMangaScraper()
        eps, saks = scraper.run(CURATED_2026_TARGETS, extra_discover_names=args.discover)
        summary = export_multimanga_data(eps, saks, args.out_dir)
        print(json.dumps(summary, indent=2, ensure_ascii=False))

    elif args.cmd == "fetch":
        with MangaTrendEpisodeFetcher() as fetcher:
            if args.mode == "direct":
                res = fetcher.fetch_direct_video(args.url, args.output / f"{args.series}_ep{args.episode:04d}.mp4")
                print(f"[+] Épisode téléchargé : {res}")
            elif args.mode == "stealth":
                res = fetcher.fetch_via_stealth_stream_sniffer(args.url, args.output / f"{args.series}_ep{args.episode:04d}.mp4")
                print(f"[+] Flux extrait & remuxé : {res}")
            elif args.mode == "ytdlp":
                res = fetcher.fetch_via_ytdlp(args.url, args.output / f"{args.series}_ep{args.episode:04d}.mp4")
                print(f"[+] Vidéo officielle extraite : {res}")
            elif args.mode == "sakuga":
                cat = json.loads(args.catalog.read_text(encoding="utf-8"))
                info = fetcher.fetch_episode_sakuga_reel(args.series, args.episode, cat, args.output)
                print(json.dumps(info, indent=2, ensure_ascii=False))

    elif args.cmd == "clip":
        prefix = args.prefix or args.video.stem
        analysis = detect_best_moments(args.video, subtitle_path=args.subs, top_k=args.top_k, clip_duration_s=args.duration)
        rep = slice_moments_and_plot(analysis, out_dir=args.out_dir, prefix=prefix, export_vertical_9x16=not args.no_vertical)
        print(json.dumps(rep, indent=2, ensure_ascii=False))

    elif args.cmd == "charts":
        paths = generate_panorama_charts(args.data_dir, args.out_dir)
        for pt in paths:
            print(f"[+] Graphique généré : {pt}")


if __name__ == "__main__":
    main()

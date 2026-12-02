#!/usr/bin/env python3
"""
kaggle_shinobi_cli.py — Orchestrateur Kaggle gratuit pour ShinobiScrapling
(Naruto + Naruto Shippuden + Boruto : Classement Multi-Sources, Extraction & Découpage Automatique).

Crée et pilote sur Kaggle :
  1. Dataset privé : <user>/shinobiscrapling-episodes-dataset (1 013 épisodes + 1 428 séquences Sakuga, 6 sources)
  2. Dataset privé : <user>/shinobiscrapling-engine           (Code source réutilisable Scrapling + Détecteur FFmpeg)
  3. Notebook privé: <user>/shinobiscrapling-clipper          (Analyse, extraction & découpage automatique 16:9 + 9:16)

Sécurité : aucune clé API n'est stockée dans le code (lit exclusivement $KAGGLE_API_TOKEN).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_SRC_DIR = PROJECT_ROOT / "data"
DS_EPISODES_DIR = PROJECT_ROOT / "kaggle" / "dataset_episodes"
DS_ENGINE_DIR = PROJECT_ROOT / "kaggle" / "dataset_engine"
KERNEL_DIR = PROJECT_ROOT / "kaggle" / "kernel"


def _load_dotenv_into(env: Dict[str, str]) -> None:
    for candidate in (Path("/home/user/.env"), PROJECT_ROOT / ".env", PROJECT_ROOT.parent / ".env"):
        if candidate.is_file():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                ln = line.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                k, v = k.strip(), v.strip().strip("'").strip('"')
                if k and k not in env:
                    env[k] = v


def require_token_env() -> Dict[str, str]:
    env = os.environ.copy()
    if not env.get("KAGGLE_API_TOKEN", "").strip():
        _load_dotenv_into(env)
    tok = env.get("KAGGLE_API_TOKEN", "").strip()
    if not tok:
        sys.exit("[!] Variable KAGGLE_API_TOKEN manquante (ni dans l'environnement ni dans .env).")
    os.environ["KAGGLE_API_TOKEN"] = tok
    return env


def get_kaggle_username(env: Dict[str, str]) -> str:
    from kaggle.api.kaggle_api_extended import KaggleApi

    os.environ["KAGGLE_API_TOKEN"] = env["KAGGLE_API_TOKEN"]
    api = KaggleApi()
    api.authenticate()
    user = api.config_values.get("username")
    if not user:
        sys.exit("[!] Impossible d'identifier l'utilisateur Kaggle.")
    return str(user)


def run_kaggle_cmd(args: List[str], env: Dict[str, str]) -> str:
    proc = subprocess.run(["kaggle", *args], env=env, text=True, capture_output=True)
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    if proc.returncode != 0:
        raise RuntimeError(f"Échec 'kaggle {' '.join(args)}' :\n{out}")
    return out.strip()


def upsert_dataset(env: Dict[str, str], username: str, slug: str, title: str, folder: Path) -> str:
    from kaggle.api.kaggle_api_extended import KaggleApi

    ref = f"{username}/{slug}"
    meta = {"title": title, "id": ref, "licenses": [{"name": "MIT"}]}
    (folder / "dataset-metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    api = KaggleApi()
    api.authenticate()
    existing = [getattr(d, "ref", "") for d in api.dataset_list(user=username, search=slug)]
    if ref in existing:
        print(f"[*] Mise à jour du Dataset privé '{ref}'...")
        out = run_kaggle_cmd(["datasets", "version", "-p", str(folder), "-m", f"Update {slug}", "--dir-mode", "zip"], env)
    else:
        print(f"[*] Création du nouveau Dataset privé '{ref}'...")
        out = run_kaggle_cmd(["datasets", "create", "-p", str(folder), "--dir-mode", "zip"], env)
    print(f"    {out}")
    return ref


def stage_and_push_datasets(env: Dict[str, str], username: str) -> tuple[str, str]:
    # 1. Dataset des 1 013 épisodes & 1 428 séquences Sakuga (6 sources)
    if not (DATA_SRC_DIR / "all_1013_episodes_multisource.csv").exists():
        raise FileNotFoundError("Données absentes dans data/. Lancez d'abord shinobi_sources.py.")
    DS_EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    for f in DATA_SRC_DIR.iterdir():
        if f.is_file():
            shutil.copy2(f, DS_EPISODES_DIR / f.name)
    ref_data = upsert_dataset(
        env,
        username,
        "shinobiscrapling-episodes-dataset",
        "ShinobiScrapling — 1013 Episodes Multi-Source",
        DS_EPISODES_DIR,
    )

    # 2. Dataset du moteur Python ShinobiScrapling
    DS_ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ["shinobi_sources.py", "episode_fetcher.py", "moment_detector.py", "shinobi_pipeline.py"]:
        shutil.copy2(PROJECT_ROOT / fname, DS_ENGINE_DIR / fname)
    ref_engine = upsert_dataset(
        env,
        username,
        "shinobiscrapling-engine",
        "ShinobiScrapling Engine",
        DS_ENGINE_DIR,
    )
    return ref_data, ref_engine


def build_shinobi_notebook(
    top_per_series: int = 2,
    moments_per_episode: int = 2,
    custom_episodes: Optional[List[Dict[str, Any]]] = None,
    refresh_live_sources: bool = False,
) -> Dict[str, Any]:
    if custom_episodes is None:
        custom_episodes = []

    def lines(txt: str) -> List[str]:
        return txt.splitlines(keepends=True)

    md_intro = """# ShinobiScrapling — Meilleurs Épisodes & Découpage Automatique (Naruto / Shippuden / Boruto)

Pipeline Cloud gratuit sur Kaggle propulsé par **[Scrapling](https://github.com/D4Vinci/Scrapling)** (`FetcherSession` + `StealthySession`), **FFmpeg** et **NumPy** :
1. **Agrégation Multi-Sources (6 sources)** : `IMDb` + `MyAnimeList` + `AnimeFillerList` + `Sakugabooru` + `TVMaze` + `AniList GraphQL` sur les **1 013 épisodes** (*Naruto* 220 + *Naruto Shippuden* 500 + *Boruto* 293).
2. **Extraction Vidéo Multi-Connecteurs** : Flux directs `.mp4` (`FetcherSession`), sniffer de lecteurs Web `.m3u8` HLS / `.mp4` (`StealthySession` + remux `FFmpeg`), plateformes officielles (`yt-dlp`), dossiers d'épisodes complets montés dans `/kaggle/input/`, et séquences clés `Sakugabooru`.
3. **Détection Multimodale des Meilleurs Moments & Découpage Automatique** : Analyse seconde par seconde (Mouvement Sakuga + Densité de coupes caméra + Énergie Audio/OST + Sous-titres `.srt`), exclusion OP/ED sur les épisodes de 24 min, et export automatique en **16:9 HD** + **9:16 Vertical (Reels / TikTok / Shorts)** !
"""

    c1_install = """# === CELLULE 1 : Installation de Scrapling, yt-dlp, FFmpeg & Matplotlib ===
import shutil
import subprocess
import sys

print("[1/3] Installation des paquets Python (scrapling[fetchers], yt-dlp, imageio-ffmpeg, matplotlib)...")
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "scrapling[fetchers]>=0.5.1", "yt-dlp", "imageio-ffmpeg", "matplotlib"],
    check=True,
)

if not shutil.which("ffmpeg"):
    print("[2/3] Installation de ffmpeg système...")
    subprocess.run(["apt-get", "update", "-qq"], check=False)
    subprocess.run(["apt-get", "install", "-y", "-qq", "ffmpeg"], check=False)
else:
    print(f"[2/3] FFmpeg déjà disponible : {shutil.which('ffmpeg')}")

print("[3/3] Configuration du navigateur furtif Chromium (StealthySession)...")
subprocess.run(["scrapling", "install"], check=True)
subprocess.run(["patchright", "install", "chromium"], check=True)
print("[+] Environnement ShinobiScrapling opérationnel !")
"""

    c2_config = f"""# === CELLULE 2 : Configuration du Run ShinobiScrapling ===

# A. Rafraîchir en direct les 6 sources (IMDb, MAL, AFL, Sakugabooru, TVMaze, AniList) ?
#    False = charge instantanément le dataset pré-calculé des 1 013 épisodes attaché au Notebook.
REFRESH_LIVE_SOURCES = {repr(refresh_live_sources)}

# B. Épisodes complets personnalisés à extraire et découper en entier (optionnel) :
#    Exemples d'entrées :
#      {{"series": "naruto_shippuden", "episode": 476, "mode": "direct",  "url": "https://.../ep476.mp4", "subs": None}}
#      {{"series": "boruto",           "episode": 65,  "mode": "stealth", "url": "https://.../player/65", "subs": None}}
#      {{"series": "naruto",           "episode": 1,   "mode": "ytdlp",   "url": "https://www.youtube.com/watch?v=...", "subs": None}}
CUSTOM_FULL_EPISODES = {json.dumps(custom_episodes, indent=4, ensure_ascii=False)}

# C. Dossier optionnel d'épisodes complets déjà montés en Dataset Kaggle (ex: "/kaggle/input/mes-episodes-naruto")
MOUNTED_EPISODES_DIR = None

# D. Sélection automatique des Meilleurs Épisodes détectés par série (Naruto, Shippuden, Boruto) :
TOP_EPISODES_PER_SERIES = {int(top_per_series)}       # Nombre de meilleurs épisodes analysés & découpés par série
MOMENTS_PER_EPISODE = {int(moments_per_episode)}           # Nombre de meilleurs moments (extraits) découpés par épisode
EXPORT_VERTICAL_9X16 = True     # Génère aussi automatiquement le format vertical 9:16 (Reels / Shorts / TikTok)
"""

    c3_load_and_viz = """# === CELLULE 3 : Chargement du Moteur & Analyse Multi-Sources des 1 013 Épisodes ===
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Localisation automatique des 2 Datasets attachés dans /kaggle/input/
ENGINE_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/shinobi_sources.py")), None)
DATA_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/all_1013_episodes_multisource.csv")), None)

if ENGINE_DIR is None:
    raise FileNotFoundError("Dataset 'shinobiscrapling-engine' introuvable dans /kaggle/input/.")
sys.path.insert(0, str(ENGINE_DIR))

from shinobi_sources import ShinobiMultiSourceScraper, export_multisource_datasets
from episode_fetcher import ShinobiEpisodeFetcher
from moment_detector import detect_best_moments, slice_moments_and_plot

REPORTS_OUT = Path("/kaggle/working/reports")
REPORTS_OUT.mkdir(parents=True, exist_ok=True)

if REFRESH_LIVE_SOURCES or DATA_DIR is None:
    print("[*] Collecte en direct sur les 6 sources (IMDb, MAL, AFL, Sakugabooru, TVMaze, AniList)...")
    scraper = ShinobiMultiSourceScraper()
    recs, sak_posts = scraper.collect_all(sakuga_pages=10)
    export_multisource_datasets(recs, sak_posts, REPORTS_OUT)
    ACTIVE_DATA_DIR = REPORTS_OUT
else:
    ACTIVE_DATA_DIR = DATA_DIR
    for f in ACTIVE_DATA_DIR.glob("*"):
        if f.is_file() and f.name != "dataset-metadata.json":
            (REPORTS_OUT / f.name).write_bytes(f.read_bytes())

episodes_data = json.loads((ACTIVE_DATA_DIR / "all_1013_episodes_multisource.json").read_text(encoding="utf-8"))
sakuga_catalog = json.loads((ACTIVE_DATA_DIR / "sakuga_key_moments_catalog.json").read_text(encoding="utf-8"))

print(f"[+] {len(episodes_data)} épisodes chargés & {len(sakuga_catalog)} séquences Sakuga indexées !")

# Affichage du Top 5 de chaque série + Génération du panorama graphique des 1 013 épisodes
fig, axes = plt.subplots(3, 1, figsize=(13, 9.5), dpi=140)
colors_canon = {"naruto": "#f97316", "naruto_shippuden": "#ef4444", "boruto": "#8b5cf6"}

for ax, (skey, stitle) in zip(
    axes,
    [("naruto", "Naruto (220 ép.)"), ("naruto_shippuden", "Naruto Shippuden (500 ép.)"), ("boruto", "Boruto (293 ép.)")],
):
    sub = [e for e in episodes_data if e["series_key"] == skey]
    xs_c = [e["episode"] for e in sub if not e["is_filler"]]
    ys_c = [e["shinobi_master_score"] for e in sub if not e["is_filler"]]
    xs_f = [e["episode"] for e in sub if e["is_filler"]]
    ys_f = [e["shinobi_master_score"] for e in sub if e["is_filler"]]

    ax.scatter(xs_f, ys_f, s=12, alpha=0.45, color="#94a3b8", label="Filler")
    ax.scatter(xs_c, ys_c, s=18, alpha=0.85, color=colors_canon[skey], label="Canon / Anime Canon")

    top_s = sorted(sub, key=lambda x: x["shinobi_master_score"], reverse=True)[:5]
    print(f"\\n=== TOP 5 MEILLEURS ÉPISODES — {stitle} ===")
    for rnk, ep in enumerate(top_s, start=1):
        print(
            f"  #{rnk} Ép.{ep['episode']:3d} | {ep['title_en'][:40]:40s} | "
            f"Score={ep['shinobi_master_score']:5.2f}/100 | IMDb={ep['imdb_rating']} ({ep['imdb_votes']}v) | "
            f"MAL={ep['mal_score_5']}/5 | Sakuga={ep['sakuga_clips_count']}"
        )
        ax.annotate(
            f"#{ep['episode']}",
            (ep["episode"], ep["shinobi_master_score"]),
            textcoords="offset points",
            xytext=(0, 6),
            ha="center",
            fontsize=8,
            fontweight="bold",
        )

    ax.set_title(f"{stitle} — Shinobi Master Score (/100, 6 sources)")
    ax.set_ylabel("Score /100")
    ax.set_ylim(25, 102)
    ax.grid(True, alpha=0.25)
    ax.legend(loc="lower right", fontsize=8)

axes[-1].set_xlabel("Numéro d'épisode")
fig.tight_layout()
panorama_png = REPORTS_OUT / "panorama_1013_episodes_naruto_shippuden_boruto.png"
fig.savefig(panorama_png)
plt.close(fig)
print(f"\\n[+] Panorama visuel des 1 013 épisodes sauvegardé : {panorama_png}")
"""

    c4_extract_and_clip = """# === CELLULE 4 : Extraction des Épisodes / Séquences & Découpage Automatique des Meilleurs Moments ===
import shutil
from pathlib import Path

WORK_TMP = Path("/tmp/shinobi_work")
if WORK_TMP.exists():
    shutil.rmtree(WORK_TMP, ignore_errors=True)
WORK_TMP.mkdir(parents=True, exist_ok=True)

CLIPS_STAGE = WORK_TMP / "sliced_clips"
CLIPS_STAGE.mkdir(parents=True, exist_ok=True)

videos_to_analyze = []

with ShinobiEpisodeFetcher() as fetcher:
    # 1. Ingestion éventuelle d'un dossier d'épisodes complets montés dans /kaggle/input/
    if MOUNTED_EPISODES_DIR and Path(MOUNTED_EPISODES_DIR).exists():
        for item in fetcher.scan_local_episodes(Path(MOUNTED_EPISODES_DIR)):
            videos_to_analyze.append({
                "label": f"{item['series_key']}_ep{item['episode']:03d}_full",
                "series_key": item["series_key"],
                "episode": item["episode"],
                "video_path": Path(item["video_path"]),
                "subs_path": None,
                "source_type": "mounted_full_episode",
            })

    # 2. Extraction éventuelle d'épisodes complets personnalisés (Direct MP4 / Stealth HLS .m3u8 / yt-dlp)
    for idx, ce in enumerate(CUSTOM_FULL_EPISODES, start=1):
        skey = ce.get("series", "naruto_shippuden")
        ep_n = int(ce.get("episode", idx))
        mode = ce.get("mode", "direct")
        url = ce["url"]
        dest = WORK_TMP / "custom_full" / f"{skey}_ep{ep_n:03d}.mp4"
        try:
            if mode == "direct":
                vp = fetcher.fetch_direct_video(url, dest)
            elif mode == "stealth":
                vp = fetcher.fetch_via_stealth_stream_sniffer(url, dest)
            elif mode == "ytdlp":
                vp = fetcher.fetch_via_ytdlp(url, dest)
            else:
                raise ValueError(f"Mode inconnu: {mode}")
            videos_to_analyze.append({
                "label": f"{skey}_ep{ep_n:03d}_full",
                "series_key": skey,
                "episode": ep_n,
                "video_path": vp,
                "subs_path": Path(ce["subs"]) if ce.get("subs") else None,
                "source_type": f"custom_{mode}",
            })
        except Exception as exc:
            print(f"[!] Échec extraction custom {url} : {exc}")

    # 3. Extraction automatique des séquences clés des Meilleurs Épisodes classés par série
    for skey in ("naruto", "naruto_shippuden", "boruto"):
        # Sélectionner les meilleurs épisodes ayant des séquences vidéo disponibles
        ranked_s = sorted(
            [e for e in episodes_data if e["series_key"] == skey and e["sakuga_clips_count"] >= 2],
            key=lambda x: x["shinobi_master_score"],
            reverse=True,
        )[:TOP_EPISODES_PER_SERIES]

        for ep in ranked_s:
            ep_n = int(ep["episode"])
            print(f"\\n[*] Extraction multi-plans de {ep['series_title']} #{ep_n} — {ep['title_en']} (Score {ep['shinobi_master_score']}/100)...")
            info = fetcher.fetch_episode_sakuga_reel(
                series_key=skey,
                episode_num=ep_n,
                sakuga_catalog=sakuga_catalog,
                out_dir=WORK_TMP / "sakuga_episodes",
                max_clips=6,
                assemble_composite=True,
            )
            if info.get("composite_video"):
                videos_to_analyze.append({
                    "label": f"{skey}_ep{ep_n:03d}",
                    "series_key": skey,
                    "episode": ep_n,
                    "title_en": ep["title_en"],
                    "master_score": ep["shinobi_master_score"],
                    "video_path": Path(info["composite_video"]),
                    "subs_path": None,
                    "source_type": "sakuga_composite_reel",
                })

# 4. Détection Multimodale des Meilleurs Moments & Découpage FFmpeg (16:9 HD + 9:16 Reels)
all_highlight_reports = []
for vinfo in videos_to_analyze:
    lbl = vinfo["label"]
    vpath = vinfo["video_path"]
    print(f"\\n=== Détection de moments & Découpage FFmpeg : {lbl} ({vpath.name}) ===")
    analysis = detect_best_moments(
        video_path=vpath,
        subtitle_path=vinfo.get("subs_path"),
        top_k=MOMENTS_PER_EPISODE,
    )
    ep_out_dir = CLIPS_STAGE / lbl
    rep = slice_moments_and_plot(
        analysis,
        out_dir=ep_out_dir,
        prefix=lbl,
        export_vertical_9x16=EXPORT_VERTICAL_9X16,
    )
    rep["series_key"] = vinfo["series_key"]
    rep["episode"] = vinfo["episode"]
    rep["title_en"] = vinfo.get("title_en", "")
    rep["episode_master_score"] = vinfo.get("master_score")
    rep["source_type"] = vinfo["source_type"]
    all_highlight_reports.append(rep)
    for h in rep["highlights"]:
        print(
            f"  [+] Moment #{h['rank']} : {h['start_s']:.1f}s -> {h['end_s']:.1f}s "
            f"(durée={h['duration_s']:.1f}s, climax_score={h['climax_score']}/100)"
        )
"""

    c5_pack = """# === CELLULE 5 : Empaquetage ZIP_STORED par format (16:9 HD & 9:16 Reels) et Bilan ===
import json
import shutil
import zipfile
from pathlib import Path

CLIPS_OUT = Path("/kaggle/working/clips")
CLIPS_OUT.mkdir(parents=True, exist_ok=True)

zip_16x9 = CLIPS_OUT / "shinobi_best_moments_16x9_hd.zip"
zip_9x16 = CLIPS_OUT / "shinobi_best_moments_9x16_vertical.zip"
zip_plots = REPORTS_OUT / "timelines_and_charts.zip"

count_16x9 = 0
count_9x16 = 0

with zipfile.ZipFile(zip_16x9, "w", compression=zipfile.ZIP_STORED) as z16, \\
     zipfile.ZipFile(zip_9x16, "w", compression=zipfile.ZIP_STORED) as z9, \\
     zipfile.ZipFile(zip_plots, "w", compression=zipfile.ZIP_STORED) as zp:

    if panorama_png.exists():
        zp.write(panorama_png, arcname=panorama_png.name)

    for mp4 in sorted(CLIPS_STAGE.rglob("*_16x9_*.mp4")):
        z16.write(mp4, arcname=f"{mp4.parent.name}/{mp4.name}")
        count_16x9 += 1

    for mp4 in sorted(CLIPS_STAGE.rglob("*_9x16_*.mp4")):
        z9.write(mp4, arcname=f"{mp4.parent.name}/{mp4.name}")
        count_9x16 += 1

    for png in sorted(CLIPS_STAGE.rglob("*.png")):
        zp.write(png, arcname=png.name)
        shutil.copy2(png, REPORTS_OUT / png.name)

master_clip_summary = {
    "episodes_analyzed_and_sliced": len(all_highlight_reports),
    "clips_16x9_generated": count_16x9,
    "clips_9x16_vertical_generated": count_9x16,
    "archive_16x9_mb": round(zip_16x9.stat().st_size / (1024 * 1024), 2) if zip_16x9.exists() else 0.0,
    "archive_9x16_mb": round(zip_9x16.stat().st_size / (1024 * 1024), 2) if zip_9x16.exists() else 0.0,
    "episodes_details": all_highlight_reports,
}

(REPORTS_OUT / "highlights_master_report.json").write_text(
    json.dumps(master_clip_summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
shutil.rmtree(WORK_TMP, ignore_errors=True)

print("\\n=== BILAN FINAL SHINOBISCRAPLING SUR KAGGLE ===")
print(json.dumps({k: v for k, v in master_clip_summary.items() if k != "episodes_details"}, indent=2, ensure_ascii=False))
"""

    return {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": lines(md_intro)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c1_install)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c2_config)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c3_load_and_viz)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c4_extract_and_clip)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c5_pack)},
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.10.12"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def cmd_deploy(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    print(f"[+] Authentifié sur Kaggle : @{username}")

    ref_data = f"{username}/shinobiscrapling-episodes-dataset"
    ref_engine = f"{username}/shinobiscrapling-engine"

    if not args.skip_datasets:
        ref_data, ref_engine = stage_and_push_datasets(env, username)
        print("[*] Attente de 10 secondes pour l'indexation des 2 nouveaux Datasets côté Kaggle...")
        time.sleep(10)

    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    kernel_ref = f"{username}/{args.slug}"
    meta = {
        "id": kernel_ref,
        "title": args.title,
        "code_file": "shinobiscrapling.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [ref_data, ref_engine],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    nb = build_shinobi_notebook(
        top_per_series=args.top_per_series,
        moments_per_episode=args.moments,
        refresh_live_sources=args.refresh_sources,
    )
    (KERNEL_DIR / "kernel-metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (KERNEL_DIR / "shinobiscrapling.ipynb").write_text(json.dumps(nb, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[*] Envoi et démarrage du nouveau Notebook privé '{kernel_ref}' sur Kaggle...")
    out = run_kaggle_cmd(["kernels", "push", "-p", str(KERNEL_DIR)], env)
    print(f"    {out}")
    print(f"\n[+] Notebook en cours d'exécution : https://www.kaggle.com/code/{kernel_ref}")


def cmd_status(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/shinobiscrapling-clipper"
    while True:
        out = run_kaggle_cmd(["kernels", "status", kernel_ref], env)
        print(f"[{time.strftime('%H:%M:%S')}] {out}")
        if not args.watch or any(s in out.lower() for s in ("complete", "error", "cancel")):
            break
        time.sleep(args.interval)


def cmd_download(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/shinobiscrapling-clipper"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    files, _ = api.kernels_output(kernel_ref, path=str(args.output_dir), file_pattern=args.pattern, force=True, quiet=False)
    print(f"[+] {len(files)} fichier(s) téléchargé(s) dans {args.output_dir.resolve()}")


def main() -> None:
    p = argparse.ArgumentParser(description="Orchestrateur Kaggle pour ShinobiScrapling.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_dep = sub.add_parser("deploy", help="Publie les 2 nouveaux Datasets + pousse et lance le Notebook sur Kaggle.")
    p_dep.add_argument("--slug", type=str, default="shinobiscrapling-clipper")
    p_dep.add_argument("--title", type=str, default="ShinobiScrapling Clipper")
    p_dep.add_argument("--top-per-series", type=int, default=2, help="Top N épisodes analysés par série (défaut: 2).")
    p_dep.add_argument("--moments", type=int, default=2, help="Nombre de moments découpés par épisode (défaut: 2).")
    p_dep.add_argument("--refresh-sources", action="store_true")
    p_dep.add_argument("--skip-datasets", action="store_true")

    p_st = sub.add_parser("status")
    p_st.add_argument("--kernel", type=str, default=None)
    p_st.add_argument("-w", "--watch", action="store_true")
    p_st.add_argument("--interval", type=int, default=15)

    p_dl = sub.add_parser("download")
    p_dl.add_argument("-o", "--output-dir", type=Path, default=Path("shinobi_kaggle_out"))
    p_dl.add_argument("--pattern", type=str, default=None)
    p_dl.add_argument("--kernel", type=str, default=None)

    args = p.parse_args()
    if args.cmd == "deploy":
        cmd_deploy(args)
    elif args.cmd == "status":
        cmd_status(args)
    elif args.cmd == "download":
        cmd_download(args)


if __name__ == "__main__":
    main()

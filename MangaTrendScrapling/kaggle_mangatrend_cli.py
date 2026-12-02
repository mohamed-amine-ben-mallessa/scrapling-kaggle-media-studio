#!/usr/bin/env python3
"""
kaggle_mangatrend_cli.py — Orchestrateur Kaggle gratuit pour MangaTrendScrapling
(Hunter x Hunter + Mangas & Animes les plus recherchés et tendances de Novembre 2026).

Crée et pilote sur Kaggle (sans toucher aux ressources Instagrapling ni ShinobiScrapling) :
  1. Dataset privé : <user>/mangatrend-hxh-2026-dataset (832 épisodes, 2 781 séquences Sakuga, Radar Tendances 2026)
  2. Dataset privé : <user>/mangatrend-engine           (Code source réutilisable Scrapling + Détecteur FFmpeg)
  3. Notebook privé: <user>/mangatrend-hxh-clipper      (Extraction & découpage automatique 16:9 HD + 9:16 Reels)

Sécurité : aucune clé API n'est stockée dans le code ni écrite sur disque (lit exclusivement $KAGGLE_API_TOKEN).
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
DS_DATA_DIR = PROJECT_ROOT / "kaggle" / "dataset_data"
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
    if not (DATA_SRC_DIR / "all_trending_mangas_episodes.csv").exists():
        raise FileNotFoundError("Données absentes dans data/. Lancez d'abord multimanga_ranker.py.")

    if DS_DATA_DIR.exists():
        shutil.rmtree(DS_DATA_DIR, ignore_errors=True)
    DS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for f in DATA_SRC_DIR.iterdir():
        if f.is_file():
            shutil.copy2(f, DS_DATA_DIR / f.name)

    ref_data = upsert_dataset(
        env,
        username,
        "mangatrend-hxh-2026-dataset",
        "MangaTrendScrapling — HxH & Top 2026 Mangas",
        DS_DATA_DIR,
    )
    # Nettoyage immédiat de la copie locale redondante
    shutil.rmtree(DS_DATA_DIR, ignore_errors=True)

    if DS_ENGINE_DIR.exists():
        shutil.rmtree(DS_ENGINE_DIR, ignore_errors=True)
    DS_ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    for fname in [
        "trend_radar.py",
        "multimanga_ranker.py",
        "episode_fetcher.py",
        "moment_detector.py",
        "mangatrend_pipeline.py",
    ]:
        shutil.copy2(PROJECT_ROOT / fname, DS_ENGINE_DIR / fname)

    ref_engine = upsert_dataset(
        env,
        username,
        "mangatrend-engine",
        "MangaTrendScrapling Engine",
        DS_ENGINE_DIR,
    )
    shutil.rmtree(DS_ENGINE_DIR, ignore_errors=True)
    return ref_data, ref_engine


def build_mangatrend_notebook(
    moments_per_episode: int = 2,
    custom_episodes: Optional[List[Dict[str, Any]]] = None,
    refresh_live_sources: bool = False,
) -> Dict[str, Any]:
    if custom_episodes is None:
        custom_episodes = []

    def lines(txt: str) -> List[str]:
        return txt.splitlines(keepends=True)

    md_intro = """# MangaTrendScrapling — Hunter x Hunter & Mangas/Animes Tendances 2026

Pipeline Cloud gratuit sur Kaggle propulsé par **[Scrapling](https://github.com/D4Vinci/Scrapling)** (`FetcherSession` + `StealthySession`), **FFmpeg** et **NumPy** :
1. **Radar Temps Réel 2026 (`trend_radar.py`)** : Détection en direct des mangas et animes les plus recherchés et tendances (`AniList GraphQL TRENDING_DESC`, `MyAnimeList Top Airing`, `Sakugabooru`).
2. **Classement Multi-Sources Universel (`multimanga_ranker.py`)** : **832 épisodes** et **2 781 séquences Sakuga** classés sur **11 franchises majeures** (*Hunter x Hunter 2011*, *Hunter x Hunter 1999*, *One Piece*, *Jujutsu Kaisen S1-S3 Culling Game*, *Bleach TYBW Cours 1-4*, *Solo Leveling S1-S2*, *Dandadan*, *Frieren S1-S2*, *Demon Slayer*, *Black Clover*, *Chainsaw Man*) + **auto-découverte automatique** de n'importe quel autre manga/anime.
3. **Détection Multimodale des Meilleurs Moments & Découpage FFmpeg (`moment_detector.py`)** : Analyse seconde par seconde (Mouvement Sakuga + Densité de coupes caméra + Énergie Audio/OST + Sous-titres `.srt` Nen/Domain/Bankai/Gear-5) et découpage automatique en **16:9 HD** + **9:16 Vertical (Reels / TikTok / Shorts)** !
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
print("[+] Environnement MangaTrendScrapling opérationnel !")
"""

    c2_config = f"""# === CELLULE 2 : Configuration du Run MangaTrendScrapling ===

# A. Rafraîchir en direct le Radar Tendances 2026 et les classements multi-sources ?
REFRESH_LIVE_SOURCES = {repr(refresh_live_sources)}

# B. Auto-découverte dynamique d'autres mangas/animes (ex: ["JoJo Steel Ball Run", "Sakamoto Days"]) :
DISCOVER_EXTRA_TITLES = []

# C. Épisodes complets personnalisés de 24 min à extraire et découper en entier (optionnel) :
#    Exemples :
#      {{"series": "hunter_x_hunter", "episode": 131, "mode": "direct",  "url": "https://.../hxh_131.mp4", "subs": None}}
#      {{"series": "jujutsu_kaisen",  "episode": 59,  "mode": "stealth", "url": "https://.../player/59",   "subs": None}}
CUSTOM_FULL_EPISODES = {json.dumps(custom_episodes, indent=4, ensure_ascii=False)}

# D. Dossier optionnel d'épisodes complets montés en Dataset Kaggle (ex: "/kaggle/input/hxh-episodes")
MOUNTED_EPISODES_DIR = None

# E. Paramètres de découpage automatique :
MOMENTS_PER_EPISODE = {int(moments_per_episode)}           # Nombre d'extraits découpés par épisode analysé
EXPORT_VERTICAL_9X16 = True     # Export automatique 9:16 Vertical (Reels / TikTok / Shorts) en plus du 16:9 HD
"""

    c3_load_and_viz = """# === CELLULE 3 : Chargement du Radar 2026, Classements Multi-Mangas & Panoramas HD ===
import json
import shutil
import sys
from pathlib import Path

ENGINE_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/multimanga_ranker.py")), None)
DATA_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/all_trending_mangas_episodes.csv")), None)

if ENGINE_DIR is None:
    raise FileNotFoundError("Dataset 'mangatrend-engine' introuvable dans /kaggle/input/.")
sys.path.insert(0, str(ENGINE_DIR))

from trend_radar import fetch_live_trends
from multimanga_ranker import CURATED_2026_TARGETS, MultiMangaScraper, export_multimanga_data
from episode_fetcher import MangaTrendEpisodeFetcher
from moment_detector import detect_best_moments, slice_moments_and_plot
from mangatrend_pipeline import generate_panorama_charts

REPORTS_OUT = Path("/kaggle/working/reports")
REPORTS_OUT.mkdir(parents=True, exist_ok=True)

if REFRESH_LIVE_SOURCES or DATA_DIR is None or DISCOVER_EXTRA_TITLES:
    print("[*] Collecte en direct du Radar 2026 & des classements multi-sources...")
    fetch_live_trends(REPORTS_OUT)
    scraper = MultiMangaScraper()
    eps, saks = scraper.run(CURATED_2026_TARGETS, extra_discover_names=DISCOVER_EXTRA_TITLES)
    export_multimanga_data(eps, saks, REPORTS_OUT)
    ACTIVE_DATA_DIR = REPORTS_OUT
else:
    ACTIVE_DATA_DIR = DATA_DIR
    for f in ACTIVE_DATA_DIR.glob("*"):
        if f.is_file() and f.name != "dataset-metadata.json":
            shutil.copy2(f, REPORTS_OUT / f.name)

trends_data = json.loads((ACTIVE_DATA_DIR / "live_trends_radar_2026.json").read_text(encoding="utf-8"))
episodes_data = json.loads((ACTIVE_DATA_DIR / "all_trending_mangas_episodes.json").read_text(encoding="utf-8"))
sakuga_catalog = json.loads((ACTIVE_DATA_DIR / "sakuga_multimanga_catalog.json").read_text(encoding="utf-8"))

print(f"[+] {len(episodes_data)} épisodes chargés & {len(sakuga_catalog)} séquences Sakuga indexées sur 11 franchises !")
print("\\n=== TOP 10 ANIMES EN TENDANCE TEMPS RÉEL (NOVEMBRE 2026 — ANILIST) ===")
for item in trends_data.get("anilist_trending_anime_now", [])[:10]:
    print(f"  #{item['rank']:2d} | {item['title'][:46]:46s} | Buzz={item['trending_velocity']} | Score={item['average_score']}/100")

print("\\n=== TOP 5 HUNTER X HUNTER (2011 — 148 ÉPISODES) ===")
for rnk, ep in enumerate(
    sorted([e for e in episodes_data if e["series_key"] == "hunter_x_hunter"], key=lambda x: x["master_score"], reverse=True)[:5],
    start=1,
):
    print(f"  #{rnk} {ep['episode_code']} | {ep['title'][:38]:38s} | Score={ep['master_score']}/100 | IMDb={ep['imdb_rating']} ({ep['imdb_votes']}v) | MAL={ep['mal_score_5']}/5")

panorama_paths = generate_panorama_charts(ACTIVE_DATA_DIR, REPORTS_OUT)
for pt in panorama_paths:
    print(f"[+] Panorama généré : {pt}")
"""

    c4_extract_and_clip = """# === CELLULE 4 : Extraction & Découpage Multimodal (Hunter x Hunter + 8 Hits Tendances 2026) ===
import shutil
from pathlib import Path

WORK_TMP = Path("/tmp/mangatrend_work")
if WORK_TMP.exists():
    shutil.rmtree(WORK_TMP, ignore_errors=True)
WORK_TMP.mkdir(parents=True, exist_ok=True)

CLIPS_STAGE = WORK_TMP / "sliced_clips"
CLIPS_STAGE.mkdir(parents=True, exist_ok=True)

videos_to_analyze = []

with MangaTrendEpisodeFetcher() as fetcher:
    # 1. Ingestion d'épisodes complets montés en Dataset Kaggle (optionnel)
    if MOUNTED_EPISODES_DIR and Path(MOUNTED_EPISODES_DIR).exists():
        for item in fetcher.scan_local_episodes(Path(MOUNTED_EPISODES_DIR)):
            videos_to_analyze.append({
                "label": f"{item['series_key']}_ep{item['episode']:04d}_full",
                "series_key": item["series_key"],
                "episode": item["episode"],
                "video_path": Path(item["video_path"]),
                "subs_path": None,
                "source_type": "mounted_full_episode",
            })

    # 2. Extraction d'épisodes complets personnalisés (Direct MP4 / Stealth HLS .m3u8 / yt-dlp)
    for idx, ce in enumerate(CUSTOM_FULL_EPISODES, start=1):
        skey = ce.get("series", "hunter_x_hunter")
        ep_n = int(ce.get("episode", idx))
        mode = ce.get("mode", "direct")
        url = ce["url"]
        dest = WORK_TMP / "custom_full" / f"{skey}_ep{ep_n:04d}.mp4"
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
                "label": f"{skey}_ep{ep_n:04d}_full",
                "series_key": skey,
                "episode": ep_n,
                "video_path": vp,
                "subs_path": Path(ce["subs"]) if ce.get("subs") else None,
                "source_type": f"custom_{mode}",
            })
        except Exception as exc:
            print(f"[!] Échec extraction custom {url} : {exc}")

    # 3. Sélection automatique :
    #    - 2 arcs cultes de Hunter x Hunter (Yorknew Kurapika #56 + Tour Céleste Gon vs Hisoka #28)
    #    - + le Meilleur Épisode (#1 avec séquences Sakuga) des 8 plus gros mangas/animes tendances 2026
    selection_plan = [
        ("hunter_x_hunter_1999", 56),   # Yorknew City : Kurapika Scarlet Eyes
        ("hunter_x_hunter_1999", 28),   # Heaven's Arena : Gon vs Hisoka (score Sakuga 2650)
    ]
    for skey in [
        "one_piece_modern",
        "jujutsu_kaisen",
        "bleach_tybw",
        "solo_leveling",
        "dandadan",
        "frieren",
        "demon_slayer",
        "black_clover",
    ]:
        cands = sorted(
            [e for e in episodes_data if e["series_key"] == skey and int(e["sakuga_clips_count"]) >= 3],
            key=lambda x: x["master_score"],
            reverse=True,
        )
        if cands:
            selection_plan.append((skey, int(cands[0]["abs_episode"])))

    for skey, target_abs_ep in selection_plan:
        ep_obj = next(
            (e for e in episodes_data if e["series_key"] == skey and int(e["abs_episode"]) == target_abs_ep),
            None,
        )
        if not ep_obj:
            continue
        ep_n = int(ep_obj["abs_episode"])
        ep_in_s = int(ep_obj["episode_in_season"])
        print(
            f"\\n[*] Extraction multi-plans : {ep_obj['series_title']} {ep_obj['episode_code']} — "
            f"{ep_obj['title']} (Score {ep_obj['master_score']}/100)..."
        )
        info = fetcher.fetch_episode_sakuga_reel(
            series_key=skey,
            episode_num=ep_n,
            sakuga_catalog=sakuga_catalog,
            out_dir=WORK_TMP / "sakuga_episodes",
            episode_in_season=ep_in_s,
            max_clips=6,
            assemble_composite=True,
        )
        if info.get("composite_video"):
            videos_to_analyze.append({
                "label": f"{skey}_{ep_obj['episode_code']}",
                "series_key": skey,
                "series_title": ep_obj["series_title"],
                "episode": ep_n,
                "episode_code": ep_obj["episode_code"],
                "title": ep_obj["title"],
                "master_score": ep_obj["master_score"],
                "video_path": Path(info["composite_video"]),
                "subs_path": None,
                "source_type": "sakuga_composite_reel",
            })

# 4. Détection Multimodale des Meilleurs Moments & Découpage FFmpeg (16:9 HD + 9:16 Vertical)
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
    rep["series_title"] = vinfo.get("series_title", "")
    rep["episode"] = vinfo["episode"]
    rep["episode_code"] = vinfo.get("episode_code", "")
    rep["title"] = vinfo.get("title", "")
    rep["episode_master_score"] = vinfo.get("master_score")
    rep["source_type"] = vinfo["source_type"]
    all_highlight_reports.append(rep)
    for h in rep["highlights"]:
        print(
            f"  [+] Moment #{h['rank']} : {h['start_s']:.1f}s -> {h['end_s']:.1f}s "
            f"(durée={h['duration_s']:.1f}s, climax_score={h['climax_score']}/100)"
        )
"""

    c5_pack = """# === CELLULE 5 : Empaquetage ZIP_STORED (16:9 HD & 9:16 Vertical) et Nettoyage /tmp ===
import json
import shutil
import zipfile
from pathlib import Path

CLIPS_OUT = Path("/kaggle/working/clips")
CLIPS_OUT.mkdir(parents=True, exist_ok=True)

zip_16x9 = CLIPS_OUT / "mangatrend_best_moments_16x9_hd.zip"
zip_9x16 = CLIPS_OUT / "mangatrend_best_moments_9x16_vertical.zip"
zip_plots = REPORTS_OUT / "timelines_and_panoramas.zip"

count_16x9 = 0
count_9x16 = 0

with zipfile.ZipFile(zip_16x9, "w", compression=zipfile.ZIP_STORED) as z16, \\
     zipfile.ZipFile(zip_9x16, "w", compression=zipfile.ZIP_STORED) as z9, \\
     zipfile.ZipFile(zip_plots, "w", compression=zipfile.ZIP_STORED) as zp:

    for p_png in REPORTS_OUT.glob("panorama_*.png"):
        zp.write(p_png, arcname=p_png.name)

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

(REPORTS_OUT / "highlights_mangatrend_report.json").write_text(
    json.dumps(master_clip_summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
shutil.rmtree(WORK_TMP, ignore_errors=True)

print("\\n=== BILAN FINAL MANGATRENDSCRAPLING SUR KAGGLE ===")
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

    ref_data = f"{username}/mangatrend-hxh-2026-dataset"
    ref_engine = f"{username}/mangatrend-engine"

    if not args.skip_datasets:
        ref_data, ref_engine = stage_and_push_datasets(env, username)
        print("[*] Attente de 10 secondes pour l'indexation des 2 nouveaux Datasets côté Kaggle...")
        time.sleep(10)

    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    kernel_ref = f"{username}/{args.slug}"
    meta = {
        "id": kernel_ref,
        "title": args.title,
        "code_file": "mangatrendscrapling.ipynb",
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
    nb = build_mangatrend_notebook(
        moments_per_episode=args.moments,
        refresh_live_sources=args.refresh_sources,
    )
    (KERNEL_DIR / "kernel-metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (KERNEL_DIR / "mangatrendscrapling.ipynb").write_text(json.dumps(nb, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[*] Envoi et démarrage du nouveau Notebook privé '{kernel_ref}' sur Kaggle...")
    out = run_kaggle_cmd(["kernels", "push", "-p", str(KERNEL_DIR)], env)
    print(f"    {out}")
    print(f"\n[+] Notebook en cours d'exécution : https://www.kaggle.com/code/{kernel_ref}")


def cmd_status(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/mangatrendscrapling-hxh-2026-clipper"
    while True:
        out = run_kaggle_cmd(["kernels", "status", kernel_ref], env)
        print(f"[{time.strftime('%H:%M:%S')}] {out}")
        if not args.watch or any(s in out.lower() for s in ("complete", "error", "cancel")):
            break
        time.sleep(args.interval)


def cmd_download(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/mangatrendscrapling-hxh-2026-clipper"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    files, _ = api.kernels_output(kernel_ref, path=str(args.output_dir), file_pattern=args.pattern, force=True, quiet=False)
    print(f"[+] {len(files)} fichier(s) téléchargé(s) dans {args.output_dir.resolve()}")


def main() -> None:
    p = argparse.ArgumentParser(description="Orchestrateur Kaggle pour MangaTrendScrapling.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_dep = sub.add_parser("deploy", help="Publie les 2 nouveaux Datasets + pousse et lance le Notebook sur Kaggle.")
    p_dep.add_argument("--slug", type=str, default="mangatrendscrapling-hxh-2026-clipper")
    p_dep.add_argument("--title", type=str, default="MangaTrendScrapling HxH 2026 Clipper")
    p_dep.add_argument("--moments", type=int, default=2, help="Nombre de moments découpés par épisode (défaut: 2).")
    p_dep.add_argument("--refresh-sources", action="store_true")
    p_dep.add_argument("--skip-datasets", action="store_true")

    p_st = sub.add_parser("status")
    p_st.add_argument("--kernel", type=str, default=None)
    p_st.add_argument("-w", "--watch", action="store_true")
    p_st.add_argument("--interval", type=int, default=15)

    p_dl = sub.add_parser("download")
    p_dl.add_argument("-o", "--output-dir", type=Path, default=Path("kaggle_reports"))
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

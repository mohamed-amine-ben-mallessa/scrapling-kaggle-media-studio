#!/usr/bin/env python3
"""
kaggle_omnitrend_cli.py — Orchestrateur Cloud Kaggle Réutilisable pour OmniTrendScrapling
(Films Connus & Récents 2026, Séries Anime Similaires à One Piece, et Créateurs Viraux).

Déploie et pilote sur Kaggle (en mode 100 % privé sous votre propre compte Kaggle) :
  1. Dataset privé : <user>/omnitrend-2026-dataset (Catalogues Films 1080p + Heatmaps Most-Replayed, Séries Anime, Créateurs)
  2. Dataset privé : <user>/omnitrend-engine       (Scripts Scrapling modulaires + Découpeur Multimodal FFmpeg)
  3. Notebook privé: <user>/omnitrend-viral-clipper (Téléchargement & découpage lourd .mp4 16:9 HD + 9:16 Vertical sur Kaggle)

Sécurité :
  - Lit exclusivement $KAGGLE_API_TOKEN depuis l'environnement (aucun secret écrit sur disque).
  - Par défaut, 'download' ne rapatrie en local QUE les rapports légers (.json / .png / .csv) afin de garder 0 .mp4 dans /home/user.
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
        sys.exit(
            "[!] Variable d'environnement KAGGLE_API_TOKEN absente (ni dans l'environnement ni dans .env).\n"
            "    Exécutez : export KAGGLE_API_TOKEN='KGAT_...' && python3 kaggle_omnitrend_cli.py deploy"
        )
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
    if not (DATA_SRC_DIR / "movies_viral_scenes_catalog.json").exists():
        raise FileNotFoundError("Catalogues absents dans data/. Lancez d'abord 'python3 omnitrend_cli.py all'.")

    if DS_DATA_DIR.exists():
        shutil.rmtree(DS_DATA_DIR, ignore_errors=True)
    DS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for f in DATA_SRC_DIR.iterdir():
        if f.is_file() and f.suffix.lower() in {".csv", ".json", ".txt", ".png"}:
            shutil.copy2(f, DS_DATA_DIR / f.name)

    ref_data = upsert_dataset(
        env,
        username,
        "omnitrend-2026-dataset",
        "OmniTrendScrapling 2026 Movies Anime Creators",
        DS_DATA_DIR,
    )
    shutil.rmtree(DS_DATA_DIR, ignore_errors=True)

    if DS_ENGINE_DIR.exists():
        shutil.rmtree(DS_ENGINE_DIR, ignore_errors=True)
    DS_ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    for fname in [
        "movie_viral_finder.py",
        "anime_series_hunter.py",
        "creator_scout.py",
        "universal_video_clipper.py",
        "omnitrend_cli.py",
    ]:
        shutil.copy2(PROJECT_ROOT / fname, DS_ENGINE_DIR / fname)

    ref_engine = upsert_dataset(
        env,
        username,
        "omnitrend-engine",
        "OmniTrendScrapling Reusable Engine",
        DS_ENGINE_DIR,
    )
    shutil.rmtree(DS_ENGINE_DIR, ignore_errors=True)
    return ref_data, ref_engine


def build_omnitrend_notebook(
    moments_per_source: int = 2,
    max_movies_to_clip: int = 6,
    max_anime_to_clip: int = 5,
    refresh_live_discovery: bool = False,
    extra_movies: Optional[List[str]] = None,
    anime_seed: str = "One Piece",
) -> Dict[str, Any]:
    if extra_movies is None:
        extra_movies = []

    def lines(txt: str) -> List[str]:
        return txt.splitlines(keepends=True)

    md_intro = """# OmniTrendScrapling — Films Viraux 1080p (2026), Séries Type One Piece & Créateurs

Pipeline Cloud gratuit sur Kaggle propulsé par **[Scrapling](https://github.com/D4Vinci/Scrapling)** (`FetcherSession` + `StealthySession`), **FFmpeg**, **yt-dlp** et **NumPy** :
1. **Films Connus & Récents (`movie_viral_finder.py`)** : Extraction directe des flux officiels **1080p MP4** (`imdb-video.media-imdb.com`) + détection des scènes virales YouTube et de leurs pics **Most Replayed** (`macroMarkersListEntity`).
2. **Séries Anime Similaires à *One Piece* (`anime_series_hunter.py`)** : Auto-découverte via graphe de recommandations AniList + épisodes les mieux notés IMDb + séquences `.mp4` Sakugabooru.
3. **Créateurs Tendances (`creator_scout.py`)** : Découverte multi-niches YouTube / Shorts / Dailymotion + extraction automatique des comptes Instagram & TikTok liés.
4. **Découpage Multimodal 16:9 Cinema HD + 9:16 Vertical (`universal_video_clipper.py`)** : Stockage intégral des `.mp4` lourds dans Kaggle Cloud (`0` `.mp4` en local).
"""

    c1_install = """# === CELLULE 1 : Installation de Scrapling, yt-dlp, FFmpeg & Matplotlib ===
import shutil
import subprocess
import sys

subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "scrapling[fetchers]>=0.5.1", "yt-dlp", "imageio-ffmpeg", "matplotlib"],
    check=True,
)
if not shutil.which("ffmpeg"):
    subprocess.run(["apt-get", "update", "-qq"], check=False)
    subprocess.run(["apt-get", "install", "-y", "-qq", "ffmpeg"], check=False)

subprocess.run(["scrapling", "install"], check=True)
print("[+] Environnement OmniTrendScrapling prêt sur Kaggle !")
"""

    c2_config = f"""# === CELLULE 2 : Paramètres Réutilisables du Run ===
REFRESH_LIVE_DISCOVERY = {repr(refresh_live_discovery)}
EXTRA_MOVIES = {json.dumps(extra_movies, ensure_ascii=False)}
ANIME_SEED = {repr(anime_seed)}
MAX_MOVIES_TO_CLIP = {int(max_movies_to_clip)}
MAX_ANIME_TO_CLIP = {int(max_anime_to_clip)}
MOMENTS_PER_SOURCE = {int(moments_per_source)}
EXPORT_VERTICAL_9X16 = True
"""

    c3_load = """# === CELLULE 3 : Chargement (ou Rafraîchissement Live) des Catalogues & Panorama ===
import json
import shutil
import sys
from pathlib import Path

ENGINE_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/movie_viral_finder.py")), None)
DATA_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/movies_viral_scenes_catalog.json")), None)
if ENGINE_DIR is None:
    raise FileNotFoundError("Dataset 'omnitrend-engine' introuvable dans /kaggle/input/.")
sys.path.insert(0, str(ENGINE_DIR))

from movie_viral_finder import MovieViralFinder
from anime_series_hunter import AnimeSeriesHunter
from creator_scout import CreatorScout, DEFAULT_NICHES
from universal_video_clipper import UniversalVideoExtractor, detect_and_slice_viral
from omnitrend_cli import generate_omnitrend_dashboard

REPORTS_OUT = Path("/kaggle/working/reports")
REPORTS_OUT.mkdir(parents=True, exist_ok=True)

if REFRESH_LIVE_DISCOVERY or DATA_DIR is None or EXTRA_MOVIES:
    MovieViralFinder().run(REPORTS_OUT, extra_movies=EXTRA_MOVIES)
    AnimeSeriesHunter().run(REPORTS_OUT, seed_title=ANIME_SEED, limit=12)
    CreatorScout().run(REPORTS_OUT, niches=DEFAULT_NICHES)
    ACTIVE_DIR = REPORTS_OUT
else:
    ACTIVE_DIR = DATA_DIR
    for f in ACTIVE_DIR.glob("*"):
        if f.is_file() and f.name != "dataset-metadata.json":
            shutil.copy2(f, REPORTS_OUT / f.name)

movies_cat = json.loads((ACTIVE_DIR / "movies_viral_scenes_catalog.json").read_text(encoding="utf-8"))
anime_cat = json.loads((ACTIVE_DIR / "anime_like_one_piece_discovered.json").read_text(encoding="utf-8"))
sakuga_cat = json.loads((ACTIVE_DIR / "anime_discovered_sakuga_clips.json").read_text(encoding="utf-8"))
creators_cat = json.loads((ACTIVE_DIR / "trending_creators_discovered.json").read_text(encoding="utf-8"))

dash_png = generate_omnitrend_dashboard(ACTIVE_DIR, REPORTS_OUT)
print(f"[+] Catalogues chargés : {len(movies_cat)} scènes films | {len(anime_cat)} séries anime | {len(creators_cat)} créateurs")
print(f"[+] Panorama généré : {dash_png}")
"""

    c4_clip = """# === CELLULE 4 : Extraction 1080p Films & Séries Type One Piece + Découpage 16:9 HD & 9:16 Vertical ===
import re
import shutil
from pathlib import Path

WORK_TMP = Path("/tmp/omnitrend_work")
shutil.rmtree(WORK_TMP, ignore_errors=True)
CLIPS_STAGE = WORK_TMP / "sliced_clips"
CLIPS_STAGE.mkdir(parents=True, exist_ok=True)

all_reports = []

with UniversalVideoExtractor() as extractor:
    # A. Films connus & récents 2026 (Flux officiels 1080p MP4 IMDb avec audio cinéma stéréo)
    direct_movies = [m for m in movies_cat if m.get("direct_mp4_1080p")]
    seen_tt = set()
    selected_movies = []
    for m in direct_movies:
        if m["movie_imdb_id"] not in seen_tt:
            seen_tt.add(m["movie_imdb_id"])
            selected_movies.append(m)
        if len(selected_movies) >= MAX_MOVIES_TO_CLIP:
            break

    for m in selected_movies:
        slug = re.sub(r"[^a-z0-9]+", "_", f"{m['movie_title']}_{m['release_year']}".lower()).strip("_")[:34]
        src_mp4 = WORK_TMP / "movies_raw" / f"{slug}.mp4"
        print(f"\\n[*] Téléchargement Film 1080p : {m['movie_title']} ({m['release_year']}) — {m['scene_title']}...")
        try:
            extractor.fetch_direct_mp4(m["direct_mp4_1080p"], src_mp4, referer=m["page_url"])
            rep = detect_and_slice_viral(
                src_mp4,
                CLIPS_STAGE / f"movie_{slug}",
                prefix=f"movie_{slug}",
                top_k=MOMENTS_PER_SOURCE,
                export_vertical_9x16=EXPORT_VERTICAL_9X16,
            )
            rep["category"] = "movie_1080p"
            rep["title"] = f"{m['movie_title']} ({m['release_year']})"
            rep["scene_title"] = m["scene_title"]
            all_reports.append(rep)
        except Exception as exc:
            print(f"    [!] Échec sur {m['movie_title']} : {exc}")

    # B. Séries Anime découvertes similaires à One Piece (Bandes composites 720p Sakuga)
    top_anime = sorted(
        [a for a in anime_cat if int(a.get("sakuga_total_posts") or 0) > 0],
        key=lambda x: int(x["sakuga_total_posts"]),
        reverse=True,
    )[:MAX_ANIME_TO_CLIP]

    for a in top_anime:
        skey = re.sub(r"[^a-z0-9]+", "_", a["title"].lower()).strip("_")[:32]
        print(f"\\n[*] Assemblage Série Similaire One Piece : {a['title']} (Top IMDb {a['top_episode_code']}={a['top_episode_imdb']})...")
        comp = extractor.fetch_sakuga_series_reel(skey, sakuga_cat, WORK_TMP / "anime_raw", max_clips=5)
        if comp:
            rep = detect_and_slice_viral(
                comp,
                CLIPS_STAGE / f"anime_{skey}",
                prefix=f"anime_{skey}",
                top_k=MOMENTS_PER_SOURCE,
                export_vertical_9x16=EXPORT_VERTICAL_9X16,
            )
            rep["category"] = "anime_like_one_piece"
            rep["title"] = a["title"]
            rep["top_episode"] = f"{a['top_episode_code']} ({a['top_episode_imdb']})"
            all_reports.append(rep)
"""

    c5_pack = """# === CELLULE 5 : Empaquetage ZIP_STORED sur Kaggle (/kaggle/working/clips) & Bilan JSON ===
import json
import shutil
import zipfile
from pathlib import Path

CLIPS_OUT = Path("/kaggle/working/clips")
CLIPS_OUT.mkdir(parents=True, exist_ok=True)

zip_16x9 = CLIPS_OUT / "omnitrend_viral_clips_16x9_hd.zip"
zip_9x16 = CLIPS_OUT / "omnitrend_viral_clips_9x16_vertical.zip"

n_16, n_9 = 0, 0
with zipfile.ZipFile(zip_16x9, "w", compression=zipfile.ZIP_STORED) as z16, \\
     zipfile.ZipFile(zip_9x16, "w", compression=zipfile.ZIP_STORED) as z9:
    for mp4 in sorted(CLIPS_STAGE.rglob("*_16x9_hd.mp4")):
        z16.write(mp4, arcname=f"{mp4.parent.name}/{mp4.name}")
        n_16 += 1
    for mp4 in sorted(CLIPS_STAGE.rglob("*_9x16_vertical.mp4")):
        z9.write(mp4, arcname=f"{mp4.parent.name}/{mp4.name}")
        n_9 += 1
    for png in sorted(CLIPS_STAGE.rglob("*.png")):
        shutil.copy2(png, REPORTS_OUT / png.name)

summary = {
    "sources_sliced": len(all_reports),
    "clips_16x9_hd_count": n_16,
    "clips_9x16_vertical_count": n_9,
    "archive_16x9_mb": round(zip_16x9.stat().st_size / (1024 * 1024), 2) if zip_16x9.exists() else 0.0,
    "archive_9x16_mb": round(zip_9x16.stat().st_size / (1024 * 1024), 2) if zip_9x16.exists() else 0.0,
    "details": all_reports,
}
(REPORTS_OUT / "omnitrend_highlights_report.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
shutil.rmtree(WORK_TMP, ignore_errors=True)
print(json.dumps({k: v for k, v in summary.items() if k != "details"}, indent=2, ensure_ascii=False))
"""

    return {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": lines(md_intro)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c1_install)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c2_config)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c3_load)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c4_clip)},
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

    ref_data = f"{username}/omnitrend-2026-dataset"
    ref_engine = f"{username}/omnitrend-engine"
    if not args.skip_datasets:
        ref_data, ref_engine = stage_and_push_datasets(env, username)
        print("[*] Attente de 10 secondes pour l'indexation des Datasets privés sur Kaggle...")
        time.sleep(10)

    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    kernel_ref = f"{username}/{args.slug}"
    meta = {
        "id": kernel_ref,
        "title": args.title,
        "code_file": "omnitrend_viral_clipper.ipynb",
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
    nb = build_omnitrend_notebook(
        moments_per_source=args.moments,
        max_movies_to_clip=args.max_movies,
        max_anime_to_clip=args.max_anime,
        refresh_live_discovery=args.refresh_live,
        extra_movies=args.movies,
        anime_seed=args.anime_seed,
    )
    (KERNEL_DIR / "kernel-metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (KERNEL_DIR / "omnitrend_viral_clipper.ipynb").write_text(json.dumps(nb, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[*] Déploiement et démarrage du Notebook privé '{kernel_ref}' sur Kaggle...")
    out = run_kaggle_cmd(["kernels", "push", "-p", str(KERNEL_DIR)], env)
    print(f"    {out}")
    print(f"\n[+] Suivi : https://www.kaggle.com/code/{kernel_ref}")


def cmd_status(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/omnitrendscrapling-viral-movies-anime-clipper"
    while True:
        out = run_kaggle_cmd(["kernels", "status", kernel_ref], env)
        print(f"[{time.strftime('%H:%M:%S')}] {out}")
        if not args.watch or any(s in out.lower() for s in ("complete", "error", "cancel")):
            break
        time.sleep(args.interval)


def cmd_reports(args: argparse.Namespace) -> None:
    """Rapatrie uniquement les rapports légers (.json / .png / .csv) en garantissant 0 .mp4/.zip en local."""
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/omnitrendscrapling-viral-movies-anime-clipper"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    for ext in ("*.json", "*.png", "*.csv"):
        api.kernels_output(kernel_ref, path=str(args.output_dir), file_pattern=ext, force=True, quiet=False)
    for heavy in list(args.output_dir.rglob("*.mp4")) + list(args.output_dir.rglob("*.zip")):
        heavy.unlink(missing_ok=True)
    print(f"[+] Rapports légers rapatriés dans {args.output_dir.resolve()} (0 fichier .mp4 en local).")


def main() -> None:
    p = argparse.ArgumentParser(description="Orchestrateur Kaggle Cloud pour OmniTrendScrapling.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_dep = sub.add_parser("deploy", help="Publie les Datasets privés + lance le Notebook de découpage sur Kaggle.")
    p_dep.add_argument("--slug", type=str, default="omnitrendscrapling-viral-movies-anime-clipper")
    p_dep.add_argument("--title", type=str, default="OmniTrendScrapling Viral Movies Anime Clipper")
    p_dep.add_argument("--moments", type=int, default=2)
    p_dep.add_argument("--max-movies", type=int, default=6)
    p_dep.add_argument("--max-anime", type=int, default=5)
    p_dep.add_argument("--movies", nargs="*", default=[])
    p_dep.add_argument("--anime-seed", type=str, default="One Piece")
    p_dep.add_argument("--refresh-live", action="store_true")
    p_dep.add_argument("--skip-datasets", action="store_true")

    p_st = sub.add_parser("status", help="Suit l'exécution du Notebook sur Kaggle.")
    p_st.add_argument("--kernel", type=str, default=None)
    p_st.add_argument("-w", "--watch", action="store_true")
    p_st.add_argument("--interval", type=int, default=15)

    p_rp = sub.add_parser("reports", help="Télécharge uniquement les JSON/PNG/CSV (0 .mp4 en local).")
    p_rp.add_argument("-o", "--output-dir", type=Path, default=Path("kaggle_reports"))
    p_rp.add_argument("--kernel", type=str, default=None)

    args = p.parse_args()
    if args.cmd == "deploy":
        cmd_deploy(args)
    elif args.cmd == "status":
        cmd_status(args)
    elif args.cmd == "reports":
        cmd_reports(args)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
kaggle_cli.py — Orchestrateur Kaggle gratuit haute capacité pour Instagrapling.

Permet de déployer le Dataset + Notebook privé sur Kaggle, de personnaliser les cibles
(Reels et Profils), de lancer l'exécution cloud gratuite sur Kaggle (4 workers HTTP parallèles,
stockage temporaire /tmp + archives ZIP_STORED par créateur jusqu'à 18,5 Go sans doublon disque
et sous la limite des 500 fichiers Kaggle), d'en suivre le statut en direct et de télécharger
soit les catalogues CSV/JSON, soit les archives vidéos complètes.

Sécurité : aucune clé API n'est stockée dans le code. Passez votre clé via la variable
d'environnement KAGGLE_API_TOKEN :
  export KAGGLE_API_TOKEN="KGAT_votre_token"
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
DATASET_DIR = PROJECT_ROOT / "kaggle" / "dataset"
KERNEL_DIR = PROJECT_ROOT / "kaggle" / "kernel"
NOTEBOOK_PATH = KERNEL_DIR / "instagrapling.ipynb"
KERNEL_META_PATH = KERNEL_DIR / "kernel-metadata.json"
DATASET_META_PATH = DATASET_DIR / "dataset-metadata.json"


def _load_dotenv_into(env: Dict[str, str]) -> None:
    for candidate in (Path("/home/user/.env"), PROJECT_ROOT / ".env", PROJECT_ROOT.parent / ".env"):
        if candidate.is_file():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                ln = line.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'").strip('"')
                if k and k not in env:
                    env[k] = v


def require_token_env() -> Dict[str, str]:
    env = os.environ.copy()
    if not env.get("KAGGLE_API_TOKEN", "").strip():
        _load_dotenv_into(env)
    token = env.get("KAGGLE_API_TOKEN", "").strip()
    if not token:
        sys.exit(
            "[!] Variable d'environnement KAGGLE_API_TOKEN manquante (ni dans l'environnement ni dans .env).\n"
            "    Exécutez : export KAGGLE_API_TOKEN='KGAT_...' ou placez-la dans /home/user/.env"
        )
    os.environ["KAGGLE_API_TOKEN"] = token
    return env


def get_kaggle_username(env: Dict[str, str]) -> str:
    from kaggle.api.kaggle_api_extended import KaggleApi

    os.environ["KAGGLE_API_TOKEN"] = env["KAGGLE_API_TOKEN"]
    api = KaggleApi()
    api.authenticate()
    username = api.config_values.get("username")
    if not username:
        sys.exit("[!] Impossible de déterminer votre nom d'utilisateur Kaggle via KAGGLE_API_TOKEN.")
    return str(username)


def run_kaggle_cmd(args: List[str], env: Dict[str, str]) -> str:
    proc = subprocess.run(
        ["kaggle", *args],
        env=env,
        text=True,
        capture_output=True,
    )
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    if proc.returncode != 0:
        raise RuntimeError(f"Commande 'kaggle {' '.join(args)}' échouée (code {proc.returncode}) :\n{out}")
    return out.strip()


def build_notebook_dict(
    reels: Optional[List[str]] = None,
    profiles: Optional[List[str]] = None,
    all_profile_videos: bool = False,
    profile_limit: int = 20,
    profile_offset: int = 0,
    workers: int = 4,
    max_total_gb: float = 18.5,
    max_run_minutes: float = 660.0,
    use_cached_index: bool = True,
) -> Dict[str, Any]:
    if reels is None:
        reels = []
    if profiles is None:
        profiles = []

    def lines(text: str) -> List[str]:
        return text.splitlines(keepends=True)

    intro_md = """# Instagrapling — Téléchargeur Instagram Cloud sur Kaggle (Gratuit)

Ce notebook exécute **Instagrapling** (propulsé par **[Scrapling](https://github.com/D4Vinci/Scrapling)** : `FetcherSession` + `StealthySession`) sur l'infrastructure cloud gratuite de Kaggle :
- **Mode CPU gratuit** : jusqu'à **12 heures** d'exécution continue en arrière-plan (*Save & Run All*), 0 h de quota GPU consommée.
- **Architecture Zéro-Doublon `/tmp` → `ZIP_STORED`** : les MP4 sont téléchargés en parallèle dans `/tmp` puis empaquetés par créateur dans `/kaggle/working/videos/<createur>_videos.zip` (jusqu'à **18,5 Go** réels par run sans saturer la limite des 500 fichiers de sortie Kaggle).
- **Double moteur furtif** : résolution parallèle ultra-rapide via l'embed Instagram (`FetcherSession`) + bascule furtive (`StealthySession` + résolution Cloudflare Turnstile) pour l'énumération intégrale des profils et les vidéos bloquées (`copyright_blocked`).
"""

    cell1_install = """# === CELLULE 1 : Installation automatique de Scrapling & Chromium sur Kaggle ===
import subprocess
import sys

print("[1/3] Installation du paquet Python scrapling[fetchers]...")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "scrapling[fetchers]>=0.5.1"], check=True)

print("[2/3] Installation des dépendances système du navigateur (scrapling install)...")
subprocess.run(["scrapling", "install"], check=True)

print("[3/3] Vérification du binaire Chromium furtif (patchright)...")
subprocess.run(["patchright", "install", "chromium"], check=True)

print("[+] Environnement Instagrapling prêt sur Kaggle !")
"""

    config_code = f"""# === CELLULE 2 : Configuration de votre Run Instagrapling ===
import os

# 1. Liste des Reels / Posts vidéo individuels à télécharger :
REELS = {json.dumps(reels, indent=4, ensure_ascii=False)}

# 2. Liste des Profils créateurs à indexer / télécharger :
PROFILES = {json.dumps(profiles, indent=4, ensure_ascii=False)}

# 3. Options de volume, parallélisme et quotas :
ALL_PROFILE_VIDEOS = {repr(all_profile_videos)}      # True = télécharger TOUTES les vidéos de chaque profil (jusqu'à MAX_TOTAL_GB)
PROFILE_LIMIT = {int(profile_limit)}              # Utilisé si ALL_PROFILE_VIDEOS = False (nombre de vidéos par profil)
PROFILE_OFFSET = {int(profile_offset)}              # Décalage de départ dans l'index d'un profil (pratique pour découper en lots)
DOWNLOAD_WORKERS = {int(workers)}            # Nombre de workers HTTP parallèles pour télécharger depuis le CDN Instagram
INDEX_ONLY = False             # True = générer uniquement les index JSON/CSV sans télécharger les MP4
USE_CACHED_INDEX = {repr(use_cached_index)}        # True = réutiliser l'index pré-calculé du dataset s'il existe déjà
MAX_TOTAL_GB = {float(max_total_gb)}            # Plafond de sécurité (< 20 Go max sur /kaggle/working/)
MAX_RUN_MINUTES = {float(max_run_minutes)}         # Garde-fou temporel en minutes avant empaquetage propre des archives ZIP

# 4. Optionnel : lecture automatique du secret Kaggle IG_SESSIONID (pour contenus soumis à limite d'âge)
IG_SESSIONID = os.environ.get("IG_SESSIONID")
if not IG_SESSIONID:
    try:
        from kaggle_secrets import UserSecretsClient
        IG_SESSIONID = UserSecretsClient().get_secret("IG_SESSIONID")
        print("[*] Secret Kaggle IG_SESSIONID détecté et activé.")
    except Exception:
        IG_SESSIONID = None
        print("[*] Mode anonyme sans compte activé (aucun secret IG_SESSIONID requis).")
"""

    cell3_loader = """# === CELLULE 3 : Chargement du moteur Instagrapling ===
import sys
from pathlib import Path

BUNDLE_CANDIDATES = [
    Path("/kaggle/input/instagrapling-bundle"),
]
for root in Path("/kaggle/input").glob("**/ig_scrapling.py"):
    BUNDLE_CANDIDATES.insert(0, root.parent)

BUNDLE_DIR = next((p for p in BUNDLE_CANDIDATES if (p / "ig_scrapling.py").exists()), None)
if BUNDLE_DIR is None:
    raise FileNotFoundError(
        "ig_scrapling.py introuvable dans /kaggle/input/. "
        "Vérifiez que le dataset 'instagrapling-bundle' est bien attaché au Notebook."
    )

sys.path.insert(0, str(BUNDLE_DIR))
import ig_scrapling
from ig_scrapling import (
    InstagramScraplingClient,
    export_profile_index,
    extract_shortcode,
    extract_username,
    item_to_dict,
)

print(f"[+] Moteur Instagrapling chargé depuis : {BUNDLE_DIR}")
"""

    cell4_run = """# === CELLULE 4 : Indexation intégrale & Téléchargement parallèle par vagues équitables ===
import csv
import json
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

START_TS = time.time()
WORK_TMP = Path("/tmp/instagrapling_work")
if WORK_TMP.exists():
    shutil.rmtree(WORK_TMP, ignore_errors=True)
WORK_TMP.mkdir(parents=True, exist_ok=True)

CATALOG_OUT = Path("/kaggle/working/catalogs")
VIDEOS_OUT = Path("/kaggle/working/videos")
CATALOG_OUT.mkdir(parents=True, exist_ok=True)
VIDEOS_OUT.mkdir(parents=True, exist_ok=True)
CACHED_CATALOGS_DIR = BUNDLE_DIR / "catalogs"

total_bytes_written = 0
bytes_lock = threading.Lock()
max_bytes = int(MAX_TOTAL_GB * (1024 ** 3))
run_report = {
    "reels": [],
    "profiles": [],
    "stopped_by_quota": False,
    "stopped_by_time": False,
}

def stop_requested() -> bool:
    if total_bytes_written >= max_bytes:
        run_report["stopped_by_quota"] = True
        return True
    elapsed_min = (time.time() - START_TS) / 60.0
    if elapsed_min >= MAX_RUN_MINUTES:
        run_report["stopped_by_time"] = True
        return True
    return False

profile_catalogs = {}
profile_stats = {}

with InstagramScraplingClient(sessionid=IG_SESSIONID) as client:
    # --- A. Reels individuels ---
    if REELS and not INDEX_ONLY:
        reels_tmp = WORK_TMP / "reels"
        reels_tmp.mkdir(parents=True, exist_ok=True)
        print(f"=== Téléchargement de {len(REELS)} Reel(s) individuel(s) ===")
        for idx, url in enumerate(REELS, start=1):
            if stop_requested():
                break
            try:
                sc = extract_shortcode(url)
                item = client.resolve_video(sc, fetch_og=True)
                paths = client.download_video_item(item, output_dir=reels_tmp)
                meta_txt = json.dumps(item_to_dict(item), indent=2, ensure_ascii=False)
                (reels_tmp / f"{sc}.json").write_text(meta_txt, encoding="utf-8")
                sz = sum(p.stat().st_size for p in paths)
                with bytes_lock:
                    total_bytes_written += sz
                print(f"  [{idx}/{len(REELS)}] [+] {sc} (@{item.owner}, via {item.source_method}) -> {sz/(1024*1024):.2f} Mo")
                run_report["reels"].append({"shortcode": sc, "owner": item.owner, "status": "ok", "size_mb": round(sz/(1024*1024), 2)})
            except Exception as exc:
                print(f"  [{idx}/{len(REELS)}] [!] {url} : {exc}")
                run_report["reels"].append({"target": url, "status": "error", "error": str(exc)})

    # --- B. Phase 1 : Énumération intégrale de tous les profils ---
    print(f"\\n=== Phase 1 : Indexation complète de {len(PROFILES)} profil(s) ===")
    for p_idx, prof in enumerate(PROFILES, start=1):
        username = extract_username(prof)
        cached_json = CACHED_CATALOGS_DIR / f"{username}_index.json"
        t0 = time.time()
        try:
            if USE_CACHED_INDEX and cached_json.exists():
                pdata = json.loads(cached_json.read_text(encoding="utf-8"))
                src_label = "cache"
            else:
                pdata = client.enumerate_profile_videos(username)
                src_label = "live"
            export_profile_index(
                pdata,
                CATALOG_OUT / f"{username}_index.json",
                CATALOG_OUT / f"{username}_index.csv",
            )
            vids = pdata.get("videos", [])
            profile_catalogs[username] = pdata
            profile_stats[username] = {
                "username": username,
                "full_name": pdata.get("full_name"),
                "is_private": bool(pdata.get("is_private", False)),
                "not_found": bool(pdata.get("not_found", False)),
                "total_indexed": len(vids),
                "downloaded": 0,
                "errors": 0,
                "size_mb": 0.0,
                "downloaded_codes": set(),
            }
            print(
                f"  [{p_idx}/{len(PROFILES)}] @{username:20s} -> {len(vids):4d} vidéo(s) "
                f"(nom={pdata.get('full_name')!r}, source={src_label}, {time.time()-t0:.1f}s)"
            )
        except Exception as exc:
            print(f"  [{p_idx}/{len(PROFILES)}] [!] Échec d'indexation @{username} : {exc}")
            profile_catalogs[username] = {"username": username, "videos": [], "error": str(exc)}
            profile_stats[username] = {
                "username": username,
                "full_name": None,
                "total_indexed": 0,
                "downloaded": 0,
                "errors": 1,
                "error_detail": str(exc),
                "size_mb": 0.0,
                "downloaded_codes": set(),
            }

    # --- C. Phase 2 : Téléchargement parallèle par vagues équitables entre tous les créateurs ---
    if not INDEX_ONLY and profile_catalogs:
        # Découpage en vagues pour garantir que chaque créateur reçoit ses vidéos même sur de très gros lots
        wave_bounds = [(0, 30), (30, 100), (100, 300), (300, 100000)] if ALL_PROFILE_VIDEOS else [(0, PROFILE_LIMIT)]

        def _dl_one(username: str, rank: int, shortcode: str) -> tuple[str, str, int, Optional[str]]:
            if stop_requested():
                return (username, shortcode, 0, "SKIPPED_STOP")
            p_tmp = WORK_TMP / username
            prefix = f"{rank:04d}_"
            try:
                v_item = client.resolve_video(shortcode)
                v_paths = client.download_video_item(v_item, output_dir=p_tmp, filename_prefix=prefix)
                sz = sum(p.stat().st_size for p in v_paths)
                with bytes_lock:
                    global total_bytes_written
                    total_bytes_written += sz
                return (username, shortcode, sz, None)
            except Exception as exc:
                return (username, shortcode, 0, str(exc))

        for w_idx, (w_start, w_end) in enumerate(wave_bounds, start=1):
            if stop_requested():
                break
            tasks = []
            for username, pdata in profile_catalogs.items():
                vids = pdata.get("videos", [])
                target_slice = vids[PROFILE_OFFSET:] if ALL_PROFILE_VIDEOS else vids[PROFILE_OFFSET : PROFILE_OFFSET + PROFILE_LIMIT]
                sub = target_slice[w_start:w_end]
                for local_i, v in enumerate(sub):
                    rank = PROFILE_OFFSET + w_start + local_i + 1
                    tasks.append((username, rank, v["shortcode"]))

            if not tasks:
                continue

            print(f"\\n=== Phase 2 (Vague {w_idx}) : Téléchargement parallèle de {len(tasks)} vidéo(s) ({DOWNLOAD_WORKERS} workers) ===")
            done_in_wave = 0
            with ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
                futures = [pool.submit(_dl_one, u, rnk, sc) for (u, rnk, sc) in tasks]
                for fut in as_completed(futures):
                    u, sc, sz, err = fut.result()
                    done_in_wave += 1
                    st = profile_stats[u]
                    if err is None:
                        st["downloaded"] += 1
                        st["size_mb"] += sz / (1024 * 1024)
                        st["downloaded_codes"].add(sc)
                    elif err != "SKIPPED_STOP":
                        st["errors"] += 1
                        print(f"    [!] @{u} / {sc} : {err}")

                    if done_in_wave % 25 == 0 or done_in_wave == len(tasks):
                        print(
                            f"    [*] Progression vague {w_idx} : {done_in_wave}/{len(tasks)} "
                            f"(cumul disque = {total_bytes_written/(1024*1024):.1f} Mo)"
                        )
"""

    cell5_pack = """# === CELLULE 5 : Empaquetage ZIP_STORED par créateur & Rapport consolidé ===
import csv
import json
import shutil
import zipfile
from pathlib import Path

# 1. Empaqueter les Reels individuels s'il y en a
reels_tmp = WORK_TMP / "reels"
if reels_tmp.exists() and any(reels_tmp.iterdir()):
    z_reels = VIDEOS_OUT / "individual_reels.zip"
    with zipfile.ZipFile(z_reels, "w", compression=zipfile.ZIP_STORED) as zf:
        for f in sorted(reels_tmp.iterdir()):
            zf.write(f, arcname=f.name)
    shutil.rmtree(reels_tmp, ignore_errors=True)
    print(f"[+] Archive Reels individuels : {z_reels} ({z_reels.stat().st_size/(1024*1024):.2f} Mo)")

# 2. Empaqueter chaque créateur dans /kaggle/working/videos/<username>_videos.zip et libérer /tmp immédiatement
master_rows = []
for username, pdata in profile_catalogs.items():
    st = profile_stats[username]
    dl_codes = st.pop("downloaded_codes", set())
    st["size_mb"] = round(st["size_mb"], 2)

    p_tmp = WORK_TMP / username
    zip_name = None
    if p_tmp.exists() and any(p_tmp.glob("*.mp4")):
        z_path = VIDEOS_OUT / f"{username}_videos.zip"
        with zipfile.ZipFile(z_path, "w", compression=zipfile.ZIP_STORED) as zf:
            # Inclure aussi les index du créateur dans son archive ZIP autonome
            for idx_ext in ("json", "csv"):
                idx_file = CATALOG_OUT / f"{username}_index.{idx_ext}"
                if idx_file.exists():
                    zf.write(idx_file, arcname=idx_file.name)
            for mp4 in sorted(p_tmp.glob("*.mp4")):
                zf.write(mp4, arcname=mp4.name)
        zip_name = f"videos/{z_path.name}"
        print(f"[+] Archive @{username:20s} : {z_path.name} ({st['downloaded']}/{st['total_indexed']} vidéos, {z_path.stat().st_size/(1024*1024):.2f} Mo)")
    shutil.rmtree(p_tmp, ignore_errors=True)

    st["archive"] = zip_name
    run_report["profiles"].append(st)

    for rank, v in enumerate(pdata.get("videos", []), start=1):
        master_rows.append({
            "creator": username,
            "full_name": pdata.get("full_name") or "",
            "rank": rank,
            "shortcode": v["shortcode"],
            "url": v["url"],
            "like_count": v.get("like_count"),
            "comment_count": v.get("comment_count"),
            "downloaded": v["shortcode"] in dl_codes,
        })

if master_rows:
    with (CATALOG_OUT / "master_index.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["creator", "full_name", "rank", "shortcode", "url", "like_count", "comment_count", "downloaded"],
        )
        w.writeheader()
        w.writerows(master_rows)

run_report["total_indexed_videos"] = len(master_rows)
run_report["total_downloaded_videos"] = sum(p["downloaded"] for p in run_report["profiles"])
run_report["total_size_mb"] = round(total_bytes_written / (1024 * 1024), 2)
run_report["elapsed_seconds"] = round(time.time() - START_TS, 1)

(CATALOG_OUT / "run_report.json").write_text(json.dumps(run_report, indent=2, ensure_ascii=False), encoding="utf-8")
print("\\n=== BILAN FINAL DU RUN KAGGLE ===")
print(json.dumps(run_report, indent=2, ensure_ascii=False))
"""

    return {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": lines(intro_md)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(cell1_install)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(config_code)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(cell3_loader)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(cell4_run)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(cell5_pack)},
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.10.12"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def stage_dataset_bundle(username: str) -> str:
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    catalogs_dir = DATASET_DIR / "catalogs"
    catalogs_dir.mkdir(parents=True, exist_ok=True)

    for fname in ["ig_scrapling.py", "download_reel.py", "download_profile.py", "download_batch.py", "targets.txt", "requirements.txt"]:
        src = PROJECT_ROOT / fname
        if src.exists():
            shutil.copy2(src, DATASET_DIR / fname)

    dl_root = PROJECT_ROOT.parent / "downloads"
    if dl_root.exists():
        for ext in ("*.json", "*.csv"):
            for f in dl_root.rglob(ext):
                if f.parent.name == "reels":
                    continue
                shutil.copy2(f, catalogs_dir / f.name)

    dataset_ref = f"{username}/instagrapling-bundle"
    meta = {
        "title": "Instagrapling Bundle",
        "id": dataset_ref,
        "licenses": [{"name": "MIT"}],
    }
    DATASET_META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return dataset_ref


def push_or_update_dataset(env: Dict[str, str], username: str) -> str:
    dataset_ref = stage_dataset_bundle(username)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    existing = [getattr(d, "ref", "") for d in api.dataset_list(user=username, search="instagrapling-bundle")]

    if dataset_ref in existing:
        print(f"[*] Mise à jour du Dataset privé existant '{dataset_ref}'...")
        out = run_kaggle_cmd(
            ["datasets", "version", "-p", str(DATASET_DIR), "-m", "Update Instagrapling bundle", "--dir-mode", "zip"],
            env,
        )
    else:
        print(f"[*] Création du Dataset privé '{dataset_ref}' sur Kaggle...")
        out = run_kaggle_cmd(
            ["datasets", "create", "-p", str(DATASET_DIR), "--dir-mode", "zip"],
            env,
        )
    print(f"    {out}")
    return dataset_ref


def write_kernel_files(
    username: str,
    dataset_ref: str,
    nb_dict: Dict[str, Any],
    slug: str = "instagrapling",
    title: str = "Instagrapling",
) -> str:
    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    kernel_ref = f"{username}/{slug}"
    meta = {
        "id": kernel_ref,
        "title": title,
        "code_file": "instagrapling.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [dataset_ref],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    KERNEL_META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    NOTEBOOK_PATH.write_text(json.dumps(nb_dict, indent=2, ensure_ascii=False), encoding="utf-8")
    return kernel_ref


def cmd_deploy_or_run(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    print(f"[+] Authentifié sur Kaggle : @{username}")

    dataset_ref = f"{username}/instagrapling-bundle"
    if not getattr(args, "skip_dataset", False):
        dataset_ref = push_or_update_dataset(env, username)
        print("[*] Attente de 8 secondes pour l'indexation du Dataset côté Kaggle...")
        time.sleep(8)

    reels = getattr(args, "reels", None)
    profiles = getattr(args, "profiles", None)
    nb_dict = build_notebook_dict(
        reels=reels,
        profiles=profiles,
        all_profile_videos=getattr(args, "all", False),
        profile_limit=getattr(args, "limit", 20),
        profile_offset=getattr(args, "offset", 0),
        workers=getattr(args, "workers", 4),
        max_total_gb=getattr(args, "max_gb", 18.5),
        max_run_minutes=getattr(args, "max_minutes", 660.0),
        use_cached_index=not getattr(args, "fresh_index", False),
    )

    slug = getattr(args, "slug", None) or "instagrapling"
    title = getattr(args, "title", None) or ("Instagrapling" if slug == "instagrapling" else slug.replace("-", " ").title())
    kernel_ref = write_kernel_files(username, dataset_ref, nb_dict, slug=slug, title=title)
    print(f"[*] Envoi et démarrage du Notebook privé '{kernel_ref}' sur Kaggle (CPU gratuit + Internet ON)...")
    out = run_kaggle_cmd(["kernels", "push", "-p", str(KERNEL_DIR)], env)
    print(f"    {out}")
    print(f"\n[+] Notebook en cours d'exécution : https://www.kaggle.com/code/{kernel_ref}")


def cmd_status(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/instagrapling"

    while True:
        out = run_kaggle_cmd(["kernels", "status", kernel_ref], env)
        ts = time.strftime("%H:%M:%S")
        print(f"[{ts}] {out}")
        if not args.watch:
            break
        low = out.lower()
        if any(state in low for state in ("complete", "error", "cancel")):
            break
        time.sleep(args.interval)


def cmd_download(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/instagrapling"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"[*] Téléchargement des résultats de '{kernel_ref}' vers {args.output_dir.resolve()}...")

    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    files, _ = api.kernels_output(
        kernel_ref,
        path=str(args.output_dir),
        file_pattern=args.pattern,
        force=True,
        quiet=False,
    )
    print(f"[+] {len(files)} fichier(s) récupéré(s) dans {args.output_dir.resolve()}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Orchestrateur CLI Kaggle pour Instagrapling.")
    sub = p.add_subparsers(dest="command", required=True)

    p_dep = sub.add_parser("deploy", help="Crée/met à jour le Dataset + pousse et lance le Notebook.")
    p_dep.add_argument("--limit", type=int, default=3)

    p_run = sub.add_parser("run", help="Configure les cibles, pousse le Notebook sur Kaggle et lance le téléchargement.")
    p_run.add_argument("--reels", nargs="*", default=[], help="Liste d'URLs de Reels/Posts.")
    p_run.add_argument("--profiles", nargs="*", default=[], help="Liste d'URLs ou @usernames de créateurs.")
    p_run.add_argument("--limit", type=int, default=20, help="Nombre max de vidéos par profil si --all absent.")
    p_run.add_argument("--offset", type=int, default=0, help="Indice de départ dans le catalogue du profil.")
    p_run.add_argument("--all", action="store_true", help="Télécharger toutes les vidéos de chaque profil.")
    p_run.add_argument("--workers", type=int, default=4, help="Workers HTTP parallèles CDN (défaut: 4).")
    p_run.add_argument("--max-gb", type=float, default=18.5, help="Plafond en Go sur /kaggle/working (défaut: 18.5).")
    p_run.add_argument("--max-minutes", type=float, default=660.0, help="Durée maximale en minutes avant clôture propre.")
    p_run.add_argument("--fresh-index", action="store_true", help="Forcer la ré-indexation live.")
    p_run.add_argument("--skip-dataset", action="store_true", help="Ne pas re-téléverser le dataset si inchangé.")
    p_run.add_argument("--slug", type=str, default="instagrapling", help="Slug du Notebook Kaggle (défaut: instagrapling).")
    p_run.add_argument("--title", type=str, default=None, help="Titre du Notebook Kaggle.")

    p_st = sub.add_parser("status", help="Affiche (ou surveille en direct) le statut du run Kaggle.")
    p_st.add_argument("--kernel", type=str, default=None)
    p_st.add_argument("-w", "--watch", action="store_true")
    p_st.add_argument("--interval", type=int, default=15)

    p_dl = sub.add_parser("download", help="Télécharge les fichiers produits par le dernier run Kaggle.")
    p_dl.add_argument("-o", "--output-dir", type=Path, default=Path("kaggle_output"))
    p_dl.add_argument("--pattern", type=str, default=None, help="Regex optionnelle de filtrage (ex: '\\.(csv|json)$').")
    p_dl.add_argument("--kernel", type=str, default=None)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command in ("deploy", "run"):
        cmd_deploy_or_run(args)
    elif args.command == "status":
        cmd_status(args)
    elif args.command == "download":
        cmd_download(args)


if __name__ == "__main__":
    main()

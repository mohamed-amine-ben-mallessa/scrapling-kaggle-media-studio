#!/usr/bin/env python3
"""
kaggle_forensics_cli.py (V2) — Orchestrateur Cloud Kaggle Privé (GPU T4) pour ReelForensics V2 :
  - Étape 1 (GPU) : Transcription mot-par-mot openai-whisper filtrée anti-hallucinations -> purge VRAM
  - Étape 2 (GPU) : Inspection cinématographique (Saillance, Bokeh, Harmonie HSV) + EasyOCR sur 100 % des plans -> purge VRAM
  - Étape 3 (GPU) : Vision-Langage Qwen2.5-VL-3B-Instruct sur la planche-contact des 8 frames clés -> purge VRAM
  - Étape 4 (CPU) : Rendu Pixel-Perfect UHD (3080x2940 px, Pillow + NotoSans + Arabe RTL) + Studio HTML V2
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
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent
DS_ENGINE_DIR = PROJECT_ROOT / "kaggle" / "dataset_engine"
KERNEL_DIR = PROJECT_ROOT / "kaggle" / "kernel"

DEFAULT_SOURCE_KERNELS: List[str] = []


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
        sys.exit("[!] Variable KAGGLE_API_TOKEN absente (ni dans l'environnement ni dans .env).")
    os.environ["KAGGLE_API_TOKEN"] = token
    return env


def get_kaggle_username(env: Dict[str, str]) -> str:
    if env.get("KAGGLE_USERNAME", "").strip():
        return env["KAGGLE_USERNAME"].strip()
    from kaggle.api.kaggle_api_extended import KaggleApi

    os.environ["KAGGLE_API_TOKEN"] = env["KAGGLE_API_TOKEN"]
    api = KaggleApi()
    api.authenticate()
    user = str(api.config_values.get("username") or "").strip()
    if not user:
        raise RuntimeError("Impossible de résoudre le nom d'utilisateur Kaggle (définissez KAGGLE_USERNAME dans .env).")
    return user


def run_kaggle_cmd(args: List[str], env: Dict[str, str]) -> str:
    proc = subprocess.run(["kaggle", *args], env=env, text=True, capture_output=True)
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    if proc.returncode != 0:
        raise RuntimeError(f"Échec 'kaggle {' '.join(args)}' :\n{out}")
    return out.strip()


def stage_and_push_engine(env: Dict[str, str], username: str) -> str:
    from kaggle.api.kaggle_api_extended import KaggleApi

    shutil.rmtree(DS_ENGINE_DIR, ignore_errors=True)
    DS_ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ["forensic_analyzer.py", "board_renderer.py", "html_frame_inspector.py"]:
        shutil.copy2(PROJECT_ROOT / fname, DS_ENGINE_DIR / fname)

    slug = "reelforensics-engine"
    ref = f"{username}/{slug}"
    meta = {"title": "ReelForensics DNA Engine", "id": ref, "licenses": [{"name": "MIT"}]}
    (DS_ENGINE_DIR / "dataset-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    api = KaggleApi()
    api.authenticate()
    existing = [getattr(d, "ref", "") for d in api.dataset_list(user=username, search=slug)]
    if ref in existing:
        print(f"[*] Mise à jour du Dataset privé '{ref}'...")
        out = run_kaggle_cmd(["datasets", "version", "-p", str(DS_ENGINE_DIR), "-m", "Update ReelForensics V2 engine", "--dir-mode", "zip"], env)
    else:
        print(f"[*] Création du Dataset privé '{ref}'...")
        out = run_kaggle_cmd(["datasets", "create", "-p", str(DS_ENGINE_DIR), "--dir-mode", "zip"], env)
    print(f"    {out}")
    shutil.rmtree(DS_ENGINE_DIR, ignore_errors=True)
    return ref


def build_forensics_notebook(
    creators: List[str],
    videos_per_creator: int = 1,
    whisper_model: str = "small",
    enable_ocr: bool = True,
    enable_vlm: bool = True,
    pinned_shortcodes: Dict[str, str] | None = None,
) -> Dict[str, Any]:
    def lines(txt: str) -> List[str]:
        return txt.splitlines(keepends=True)

    md_intro = """# ReelForensics V2 Studio — Planches UHD (3080px), Cinématographie Frame-par-Frame & Vision IA (Qwen2.5-VL)

Pipeline Cloud **100 % privé** sur Kaggle montant directement vos archives `.zip` Instagram existantes :
1. **Whisper GPU** (filtré anti-hallucinations) : transcription mot-par-mot & architecture du script.
2. **Computer Vision Cinématographique & EasyOCR** : saillance & point focal `(⊕)`, règle des tiers, profondeur de champ / Bokeh, couleurs `#HEX` Texte vs Boîte/Contour, harmonie chromatique HSV.
3. **Vision-Langage `Qwen2.5-VL-3B-Instruct` (GPU T4)** : lecture visuelle réelle des 8 plans clés, analyse du Hook, de l'Univers, des Fonts et de la mécanique de rétention.
4. **Rendu UHD Pillow (`3080 × 2940 px`)** : vraies frames `9:16` grand format sans marges perdues + support Unicode multilingue (FR/EN/AR).
"""

    c1_install = """# === CELLULE 1 : Installation des dépendances (Whisper, EasyOCR, Qwen2.5-VL, Polices Unicode Noto & Arabe RTL) ===
import shutil
import subprocess
import sys

subprocess.run(
    [
        sys.executable, "-m", "pip", "install", "-q",
        "openai-whisper", "easyocr", "opencv-python-headless<5", "imageio-ffmpeg",
        "matplotlib", "pillow", "arabic-reshaper", "python-bidi",
        "transformers>=4.49.0", "accelerate", "qwen-vl-utils",
    ],
    check=True,
)
subprocess.run(["apt-get", "update", "-qq"], check=False)
subprocess.run(["apt-get", "install", "-y", "-qq", "ffmpeg", "fonts-dejavu-core", "fonts-noto-core", "fonts-noto-extra"], check=False)

import torch
print(f"[+] Environnement ReelForensics V2 prêt | GPU CUDA = {torch.cuda.is_available()}")
"""

    c2_config = f"""# === CELLULE 2 : Paramètres d'Analyse V2 ===
TARGET_CREATORS = {json.dumps(creators, ensure_ascii=False)}
VIDEOS_PER_CREATOR = {int(videos_per_creator)}
PINNED_SHORTCODES = {json.dumps(pinned_shortcodes or {}, ensure_ascii=False)}
WHISPER_MODEL_SIZE = {repr(whisper_model)}
ENABLE_OCR = {repr(enable_ocr)}
ENABLE_QWEN_VLM = {repr(enable_vlm)}
"""

    c3_run = """# === CELLULE 3 : Exécution Séquentielle Optimisée VRAM (Whisper -> CV/EasyOCR -> Qwen2.5-VL -> Planches UHD) ===
import gc
import json
import shutil
import sys
import zipfile
from pathlib import Path
import cv2
import torch

ENGINE_DIR = next((p.parent for p in Path("/kaggle/input").glob("**/forensic_analyzer.py")), None)
if ENGINE_DIR is None:
    raise FileNotFoundError("Dataset 'reelforensics-engine' introuvable dans /kaggle/input/.")
sys.path.insert(0, str(ENGINE_DIR))

from forensic_analyzer import (
    DeepFrameInspector,
    analyze_video_visuals,
    enrich_with_qwen_vlm,
    synthesize_creator_dna,
    transcribe_batch_whisper,
)
from board_renderer import render_annotated_forensic_board
from html_frame_inspector import build_interactive_studio_html

OUT_BOARDS = Path("/kaggle/working/boards")
OUT_REPORTS = Path("/kaggle/working/reports")
WORK_TMP = Path("/tmp/forensics_v2_work")
OUT_BOARDS.mkdir(parents=True, exist_ok=True)
OUT_REPORTS.mkdir(parents=True, exist_ok=True)
shutil.rmtree(WORK_TMP, ignore_errors=True)
WORK_TMP.mkdir(parents=True, exist_ok=True)

def parse_k(val):
    if val is None:
        return 0.0
    s = str(val).strip().lower().replace(",", "")
    if s.endswith("m"):
        return float(s[:-1]) * 1_000_000.0
    if s.endswith("k"):
        return float(s[:-1]) * 1_000.0
    try:
        return float(s)
    except Exception:
        return 0.0

zip_map = {zp.name[: -len("_videos.zip")]: zp for zp in Path("/kaggle/input").rglob("*_videos.zip")}
idx_map = {jp.name[: -len("_index.json")]: jp for jp in Path("/kaggle/input").rglob("*_index.json")}
print(f"[+] Archives montées disponibles : {sorted(zip_map.keys())}")

# 1. Extraire les MP4 cibles dans /tmp
staged_jobs = []
for creator in TARGET_CREATORS:
    if creator not in zip_map:
        print(f"[!] Archive absente pour @{creator}, ignoré.")
        continue
    meta_by_code = {}
    full_name = creator
    if creator in idx_map:
        idx_obj = json.loads(idx_map[creator].read_text(encoding="utf-8"))
        full_name = idx_obj.get("full_name") or creator
        for v in idx_obj.get("videos", []):
            v["full_name"] = full_name
            meta_by_code[v["shortcode"]] = v

    with zipfile.ZipFile(zip_map[creator], "r") as zf:
        mp4_members = [m for m in zf.namelist() if m.lower().endswith(".mp4")]
        pin_sc = PINNED_SHORTCODES.get(creator)
        def member_score(m_name: str) -> float:
            stem = Path(m_name).stem
            parts = stem.split("_", 1)
            sc_cand = parts[1] if (len(parts) == 2 and parts[0].isdigit()) else stem
            if pin_sc and sc_cand == pin_sc:
                return 1e12
            return parse_k(meta_by_code.get(sc_cand, {}).get("like_count"))

        for m_name in sorted(mp4_members, key=member_score, reverse=True)[:VIDEOS_PER_CREATOR]:
            stem = Path(m_name).stem
            parts = stem.split("_", 1)
            shortcode = parts[1] if (len(parts) == 2 and parts[0].isdigit()) else stem
            local_mp4 = WORK_TMP / f"{creator}_{shortcode}.mp4"
            with zf.open(m_name) as src, local_mp4.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            cap = cv2.VideoCapture(str(local_mp4))
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            nfr = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 30)
            cap.release()
            m_item = dict(meta_by_code.get(shortcode, {"shortcode": shortcode, "full_name": full_name}))
            if not m_item.get("caption"):
                try:
                    import html as _html, re as _re, urllib.request as _ur
                    req = _ur.Request(
                        f"https://www.instagram.com/reel/{shortcode}/embed/captioned/",
                        headers={"User-Agent": "Mozilla/5.0"},
                    )
                    raw_h = _ur.urlopen(req, timeout=8).read().decode("utf-8", "ignore")
                    mc = _re.search(r'class="Caption"(.*?)</div>', raw_h, _re.S)
                    if mc:
                        txt_c = _re.sub(r"<[^>]+>", " ", mc.group(1))
                        txt_c = _html.unescape(_re.sub(r"\\s+", " ", txt_c)).strip()
                        if creator.lower() in txt_c[:len(creator)+6].lower():
                            txt_c = txt_c[len(creator):].strip()
                        m_item["caption"] = txt_c[:500]
                except Exception:
                    pass
            staged_jobs.append({
                "creator": creator,
                "shortcode": shortcode,
                "video_path": local_mp4,
                "duration_s": max(0.5, nfr / max(1.0, fps)),
                "meta": m_item,
            })

use_gpu = bool(torch.cuda.is_available())

# ÉTAPE A : Transcription Whisper sur l'ensemble du lot puis libération VRAM
print("\\n=== ÉTAPE 1/4 : Transcription Audio Horodatée (Whisper) ===")
transcripts_map = transcribe_batch_whisper(staged_jobs, model_size=WHISPER_MODEL_SIZE, use_gpu=use_gpu)

# ÉTAPE B : Inspection Cinématographique & EasyOCR sur 100 % des plans clés puis libération VRAM
print("\\n=== ÉTAPE 2/4 : Cinématographie Frame-par-Frame & Typographie EasyOCR ===")
inspector = DeepFrameInspector(enable_ocr=ENABLE_OCR, use_gpu=use_gpu)
raw_analyses = []
for job in staged_jobs:
    key = f"{job['creator']}:{job['shortcode']}"
    print(f"[*] Analyse visuelle approfondie : @{job['creator']} · #{job['shortcode']}...")
    res = analyze_video_visuals(
        video_path=job["video_path"],
        creator=job["creator"],
        shortcode=job["shortcode"],
        meta_item=job["meta"],
        script_info=transcripts_map[key],
        inspector=inspector,
        max_board_shots=8,
        max_interactive_frames=34,
    )
    raw_analyses.append(res)
    job["video_path"].unlink(missing_ok=True)

del inspector
gc.collect()
if use_gpu:
    torch.cuda.empty_cache()

# ÉTAPE C : Enrichissement Vision-Langage IA par Qwen2.5-VL-3B-Instruct sur les planches de 8 plans
if ENABLE_QWEN_VLM:
    print("\\n=== ÉTAPE 3/4 : Analyse Vision-Langage Qwen2.5-VL-3B-Instruct sur GPU ===")
    enrich_with_qwen_vlm(raw_analyses)

# ÉTAPE D : Synthèse ADN par créateur + Rendu UHD (3080x2940 px) des Planches + Studio HTML V2
print("\\n=== ÉTAPE 4/4 : Génération des Planches UHD Annotées & du Studio HTML V2 ===")
by_creator = {}
for r in raw_analyses:
    by_creator.setdefault(r["creator"], []).append(r)

creators_dna_summary = {c: synthesize_creator_dna(c, lst) for c, lst in by_creator.items()}

all_clean = []
for r in raw_analyses:
    dna = creators_dna_summary[r["creator"]]
    bpath = OUT_BOARDS / f"planche_v2_{r['creator']}_{r['shortcode']}.png"
    render_annotated_forensic_board(r, dna, bpath)
    print(f"    [+] Planche V2 UHD générée : {bpath.name}")
    for ks in r["key_shots"]:
        ks.pop("frame_bgr", None)
    all_clean.append(r)

studio_html = build_interactive_studio_html(
    all_clean,
    creators_dna_summary,
    OUT_REPORTS / "reelforensics_v2_interactive_studio.html",
)

json_report = {
    "creators_dna": creators_dna_summary,
    "videos_analyzed_count": len(all_clean),
    "videos_forensics": [{k: v for k, v in it.items() if k != "interactive_frames"} for it in all_clean],
}
(OUT_REPORTS / "creators_dna_and_scripts_v2_report.json").write_text(
    json.dumps(json_report, indent=2, ensure_ascii=False), encoding="utf-8"
)
shutil.rmtree(WORK_TMP, ignore_errors=True)
print(f"\\n[+] SUCCÈS TOTAL : {len(all_clean)} Planches UHD V2 + {studio_html.name} prêts !")
"""

    return {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": lines(md_intro)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c1_install)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c2_config)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(c3_run)},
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

    ref_engine = f"{username}/reelforensics-engine"
    if not args.skip_engine:
        ref_engine = stage_and_push_engine(env, username)
        print("[*] Attente de 10 secondes pour l'indexation du Dataset privé 'reelforensics-engine'...")
        time.sleep(10)

    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    kernel_ref = f"{username}/{args.slug}"
    src_kernels = [
        (sk if "/" in sk else f"{username}/{sk}")
        for sk in (args.source_kernels or [f"{username}/{s}" for s in DEFAULT_SOURCE_KERNEL_SLUGS])
    ]
    meta = {
        "id": kernel_ref,
        "title": args.title,
        "code_file": "reelforensics_studio.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": not args.cpu_only,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [ref_engine, f"{username}/instagrapling-bundle"],
        "competition_sources": [],
        "kernel_sources": src_kernels,
        "model_sources": [],
    }
    pin_map: Dict[str, str] = {}
    for kv in getattr(args, "pin_shortcodes", []) or []:
        if "=" in kv:
            k, v = kv.split("=", 1)
            pin_map[k.strip().lstrip("@")] = v.strip()

    nb = build_forensics_notebook(
        creators=args.creators,
        videos_per_creator=args.per_creator,
        whisper_model=args.whisper_model,
        enable_ocr=not args.no_ocr,
        enable_vlm=not args.no_vlm,
        pinned_shortcodes=pin_map,
    )
    (KERNEL_DIR / "kernel-metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (KERNEL_DIR / "reelforensics_studio.ipynb").write_text(json.dumps(nb, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[*] Déploiement et lancement du Notebook PRIVÉ '{kernel_ref}' (GPU={'ON' if not args.cpu_only else 'OFF'})...")
    out = run_kaggle_cmd(["kernels", "push", "-p", str(KERNEL_DIR)], env)
    print(f"    {out}")


def cmd_status(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/reelforensics-dna-studio"
    while True:
        out = run_kaggle_cmd(["kernels", "status", kernel_ref], env)
        print(f"[{time.strftime('%H:%M:%S')}] {out}", flush=True)
        if not args.watch or any(w in out.lower() for w in ("complete", "error", "cancel")):
            break
        time.sleep(args.interval)


def cmd_reports(args: argparse.Namespace) -> None:
    env = require_token_env()
    username = get_kaggle_username(env)
    kernel_ref = args.kernel or f"{username}/reelforensics-dna-studio"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    api.kernels_output(kernel_ref, path=str(args.output_dir), file_pattern=r".*\.(png|html|json)$", force=True, quiet=False)
    for heavy in list(args.output_dir.rglob("*.mp4")) + list(args.output_dir.rglob("*.zip")):
        heavy.unlink(missing_ok=True)
    print(f"[+] Planches UHD PNG, Studio HTML V2 & Rapports ADN JSON téléchargés dans {args.output_dir.resolve()} (0 .mp4 en local).")

    if args.pdf:
        from export_pdf import collect_boards, export_pdf

        boards = collect_boards(args.output_dir)
        target = args.pdf if isinstance(args.pdf, Path) else args.output_dir / "forensic_report.pdf"
        export_pdf(boards, target, title="ReelForensics V2 — Forensic Report")
        print(f"[+] Rapport PDF généré : {target.resolve()} ({len(boards)} planches)")


def main() -> None:
    p = argparse.ArgumentParser(description="Orchestrateur Cloud Kaggle Privé pour ReelForensics V2 Studio.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_dep = sub.add_parser("deploy")
    p_dep.add_argument("--creators", nargs="+", required=True, help="Liste des @handles créateurs à analyser")
    p_dep.add_argument("--pin-shortcodes", nargs="*", default=[], help="Forcer un shortcode précis (ex: createur=SHORTCODE)")
    p_dep.add_argument("--per-creator", type=int, default=1)
    p_dep.add_argument("--source-kernels", nargs="*", default=DEFAULT_SOURCE_KERNELS)
    p_dep.add_argument("--whisper-model", type=str, default="small")
    p_dep.add_argument("--cpu-only", action="store_true")
    p_dep.add_argument("--no-ocr", action="store_true")
    p_dep.add_argument("--no-vlm", action="store_true")
    p_dep.add_argument("--skip-engine", action="store_true")
    p_dep.add_argument("--slug", type=str, default="reelforensics-dna-studio")
    p_dep.add_argument("--title", type=str, default="ReelForensics DNA Studio")

    p_st = sub.add_parser("status")
    p_st.add_argument("--kernel", type=str, default=None)
    p_st.add_argument("-w", "--watch", action="store_true")
    p_st.add_argument("--interval", type=int, default=15)

    p_rp = sub.add_parser("reports")
    p_rp.add_argument("-o", "--output-dir", type=Path, default=Path("output_v2"))
    p_rp.add_argument("--kernel", type=str, default=None)
    p_rp.add_argument(
        "--pdf",
        type=Path,
        nargs="?",
        const=True,
        default=False,
        help="Also export the downloaded boards as a PDF (optional output path).",
    )

    args = p.parse_args()
    if args.cmd == "deploy":
        cmd_deploy(args)
    elif args.cmd == "status":
        cmd_status(args)
    elif args.cmd == "reports":
        cmd_reports(args)


if __name__ == "__main__":
    main()

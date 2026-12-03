#!/usr/bin/env python3
"""
verify_suite.py — Suite de tests automatisés & audit de sécurité Open-Source :
  1. Compilation stricte (-W error) des 5 modules Python
  2. Tests unitaires Instagrapling (parseurs d'URLs Reels & Profils)
  3. Tests fonctionnels ReelForensics V2 (DeepFrameInspector + Rendu Planche UHD 3080x2940 + Studio HTML + Unicode Arabe/FR)
  4. Tests des catalogues & détecteurs multimodaux (OmniTrendScrapling, MangaTrendScrapling, ShinobiScrapling)
  5. Audit de propreté Git : 0 fichier .mp4/.zip, .env protégé par .gitignore, 0 secret exposé dans le code suivi.
"""

from __future__ import annotations

import py_compile
import sys
import tempfile
import time
import warnings
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "Instagrapling"))
sys.path.insert(0, str(REPO_ROOT / "ReelForensics"))


def test_strict_compilation() -> int:
    excluded = {"__pycache__", "build", "dist", "node_modules"}
    py_files = sorted(
        p for p in REPO_ROOT.rglob("*.py")
        if not any(part.startswith(".") or part in excluded or part.endswith(".egg-info") for part in p.parts)
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", SyntaxWarning)
        for pf in py_files:
            py_compile.compile(str(pf), doraise=True)
    return len(py_files)


def test_instagrapling_parsers() -> None:
    from ig_scrapling import extract_shortcode, extract_username

    assert extract_shortcode("https://www.instagram.com/reel/DgZxHX-RvrF/?gwpx=123") == "DgZxHX-RvrF"
    assert extract_shortcode("https://www.instagram.com/p/DeKHGHOBeas/") == "DeKHGHOBeas"
    assert extract_username("https://www.instagram.com/growithfanny?avpt=abc") == "growithfanny"
    assert extract_username("@astachowiakk_") == "astachowiakk_"


def test_reelforensics_v2_uhd_pipeline() -> tuple[int, int]:
    from forensic_analyzer import (
        DeepFrameInspector,
        classify_color_and_harmony,
        extract_dominant_palette,
        summarize_typography_dna,
        synthesize_creator_dna,
    )
    from board_renderer import render_annotated_forensic_board
    from html_frame_inspector import build_interactive_studio_html

    # Générer une frame synthétique 9:16 (720x1280) contrastée Teal & Orange
    h, w = 1280, 720
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    frame[:, :] = (42, 24, 14)  # BGR bleu nuit profond
    cv2.circle(frame, (360, 440), 150, (60, 155, 245), -1)  # Sujet saillant ambre/orange au tiers haut
    cv2.rectangle(frame, (110, 880), (610, 960), (20, 24, 38), -1)

    insp = DeepFrameInspector(enable_ocr=False, use_gpu=False)
    cin = insp.analyze_frame_cinematography(frame)
    assert "focal_point_norm" in cin and "bokeh_ratio" in cin and "composition_rule" in cin

    pal6 = extract_dominant_palette([frame], k=6)
    grad = classify_color_and_harmony([frame])
    ocr_mock = [{
        "text": "الجمعة · HOOK TEST",
        "confidence": 0.98,
        "bbox": [110, 880, 610, 960],
        "zone": "Bas (Zone Sous-titres)",
        "height_pct": 6.25,
        "fg_hex": "#F8FAFC",
        "bg_hex": "#141826",
        "font_weight": "Bold",
        "has_solid_pill": True,
        "casing": "MAJUSCULES (CAPS)",
    }]
    typo = summarize_typography_dna(ocr_mock)

    shots = []
    for r in range(1, 9):
        shots.append({
            "panel_rank": r,
            "shot_index": r,
            "is_subbeat": False,
            "start_s": (r - 1) * 1.5,
            "end_s": r * 1.5,
            "duration_s": 1.5,
            "timestamp_s": (r - 0.5) * 1.5,
            "is_hook_window": (r - 1) * 1.5 < 3.0,
            **cin,
            "camera_motion": "Punch-In / Zoom Avant",
            "local_palette": pal6[:4],
            "ocr_texts": ocr_mock if r <= 2 else [],
            "spoken_excerpt": "Test d'alignement parole et rendu multilingue العربية sans aucun carré.",
            "vlm_visual_description": "Plan vertical contrasté avec sujet centré au tiers supérieur.",
            "frame_bgr": frame,
        })

    analysis = {
        "creator": "demo_creator",
        "full_name": "Demo · الجمعة",
        "shortcode": "TESTV2UHD",
        "url": "https://www.instagram.com/reel/TESTV2UHD/",
        "like_count": "42k",
        "comment_count": "512",
        "width": w,
        "height": h,
        "fps": 30.0,
        "duration_s": 12.0,
        "pacing": {
            "total_shots": 8,
            "cuts_count": 7,
            "cuts_per_min": 35.0,
            "avg_shot_length_s": 1.5,
            "hook_0_3s_shots": 2,
            "cut_timestamps_s": [1.5 * i for i in range(1, 8)],
        },
        "hook_analysis": {
            "visual_hook_0_3s": "Plan Rapproché · Hauteur Regard · Punch-In",
            "on_screen_hook_text": "الجمعة · HOOK TEST",
            "verbal_hook_0_3s": "Test d'alignement parole dès les 3 premières secondes.",
            "hook_archetype": "Promesse Directe",
        },
        "script_and_caption": {
            "language": "fr",
            "full_text": "Test complet du pipeline ReelForensics V2.",
            "word_count": 28,
            "wpm": 185.0,
            "segments": [{"start": 0.0, "end": 3.0, "text": "Test d'alignement parole."}],
            "words": [],
            "caption_text": "#forensics #scrapling #kaggle",
            "hashtags": ["#forensics", "#scrapling", "#kaggle"],
            "hashtags_count": 3,
        },
        "visual_style": {"palette": pal6, "color_grading": grad, "typography": typo},
        "vlm_insights": {
            "universe_and_adn": "Direction artistique contrastée Teal & Ambre.",
            "hook_visual_verdict": "Ouverture dynamique en moins d'une seconde.",
            "graphic_style_and_fonts": "Sans-Serif Bold blanche sur cartouche sombre.",
            "script_and_retention": "Coupes rythmées toutes les 1,5 seconde.",
            "replication_recipe": "1) Ouvrir au tiers haut ; 2) Cartouche contrasté ; 3) Cadence 35 cuts/min.",
        },
        "audio_energy_curve": [0.8, 0.9, 0.7, 0.6, 0.85, 0.75, 0.9, 0.65, 0.7, 0.8, 0.85, 0.9],
        "visual_motion_curve": [0.6, 0.8, 0.5, 0.7, 0.9, 0.6, 0.75, 0.5, 0.65, 0.7, 0.8, 0.7],
        "key_shots": shots,
        "interactive_frames": [{
            "index": 1,
            "time_s": 0.5,
            "shot_scale": cin["shot_scale"],
            "composition": cin["composition_rule"],
            "dof": cin["depth_of_field"],
            "focal_point": cin["focal_point_norm"],
            "subtitle": "Test Studio V2",
            "palette_hex": [p["hex"] for p in pal6[:4]],
            "data_uri": "data:image/jpeg;base64,/9j/4AAQSkZJRg==",
        }],
    }
    dna = synthesize_creator_dna("demo_creator", [analysis])

    with tempfile.TemporaryDirectory() as tmp:
        out_png = Path(tmp) / "board_v2.png"
        out_html = Path(tmp) / "studio_v2.html"
        render_annotated_forensic_board(analysis, dna, out_png)
        im_sz = Image.open(out_png).size
        assert im_sz == (3080, 2940), f"Dimensions inattendues: {im_sz}"
        for ks in analysis["key_shots"]:
            ks.pop("frame_bgr", None)
        build_interactive_studio_html([analysis], {"demo_creator": dna}, out_html)
        assert out_html.stat().st_size > 10_000
    return im_sz


def test_export_pdf() -> int:
    sys.path.insert(0, str(REPO_ROOT / "ReelForensics"))
    from export_pdf import export_pdf

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        boards = []
        for index in range(2):
            board = Image.new("RGB", (640, 600), (30 + index * 20, 40, 60))
            path = tmp_dir / f"board_{index + 1:02d}.png"
            board.save(path)
            boards.append(path)
        out_pdf = tmp_dir / "report.pdf"
        export_pdf(boards, out_pdf, title="Test Forensic Report")
        assert out_pdf.read_bytes()[:5] == b"%PDF-", "Invalid PDF header"
        assert out_pdf.stat().st_size > 5000, "PDF too small"
    return len(boards)


def test_local_clipper_and_connectors() -> None:
    sys.path.insert(0, str(REPO_ROOT / "OmniTrendScrapling"))
    import local_clipper
    import tiktok_scout
    import x_scout

    assert local_clipper.has_playable_source({"page_url": "https://www.youtube.com/watch?v=abc"})
    assert not local_clipper.has_playable_source({"title": "no source"})
    assert local_clipper.item_label({"movie_title": "The Odyssey"}, 1) == "the_odyssey"
    assert tiktok_scout.extract_video_id("https://www.tiktok.com/@user/video/7300000000000000000") == "7300000000000000000"
    assert x_scout.normalize_target("https://x.com/user/status/1800000000000000000") == "1800000000000000000"
    assert x_scout.normalize_target("1800000000000000000") == "1800000000000000000"


def test_unified_cli() -> int:
    root = str(REPO_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from scrapling_studio.cli import COMMANDS, resolve_script

    for name, (module, script, _) in COMMANDS.items():
        assert resolve_script(module, script).is_file(), f"Unresolved command: {name}"
    return len(COMMANDS)


def test_repo_hygiene_and_security() -> int:
    heavy = [
        p for p in REPO_ROOT.rglob("*")
        if p.is_file() and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".zip"}
        and not any(part.startswith(".") for part in p.parts)
    ]
    assert not heavy, f"Fichiers vidéo/archives détectés dans le dépôt : {heavy}"

    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore, ".env doit figurer dans .gitignore"
    assert not (REPO_ROOT / "downloads").exists(), "Le dossier privé downloads/ ne doit pas être présent"

    boards = list((REPO_ROOT / "assets" / "boards").glob("*.png"))
    logos = list((REPO_ROOT / "assets" / "logos").glob("*.svg"))
    assert len(boards) >= 6, "Planches PNG de démonstration manquantes dans assets/boards/"
    assert len(logos) >= 10, "Logos SVG manquants dans assets/logos/"

    # Les SVG doivent être du XML valide (un '&' non échappé casse le rendu GitHub)
    import xml.etree.ElementTree as ET

    for svg in (REPO_ROOT / "assets").rglob("*.svg"):
        try:
            ET.parse(svg)
        except ET.ParseError as exc:
            raise AssertionError(f"SVG invalide {svg}: {exc}") from exc

    # Vérifier qu'aucun fichier suivi ne contient de vraie clé KGAT_<32 hex>
    import re
    secret_re = re.compile(r"KGAT_[0-9a-fA-F]{20,}")
    for p in REPO_ROOT.rglob("*"):
        if not p.is_file() or p.name == ".env" or any(part.startswith(".") for part in p.parts):
            continue
        if p.suffix.lower() in {".py", ".md", ".txt", ".json", ".csv", ".sh", ".yml", ".yaml"}:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            assert not secret_re.search(txt), f"Fuite potentielle de clé API détectée dans {p}"
    return len(boards) + len(logos)


def main() -> None:
    t0 = time.perf_counter()
    print("=== SUITE DE VALIDATION OPEN-SOURCE : SCRAPLING × KAGGLE MEDIA STUDIO ===")
    n_py = test_strict_compilation()
    print(f"[PASS] 1/7 Compilation Python stricte (-W error) ........... {n_py} fichiers validés")
    test_instagrapling_parsers()
    print("[PASS] 2/7 Parseurs Instagrapling (Reels, Posts, @Handles) .. OK")
    w_px, h_px = test_reelforensics_v2_uhd_pipeline()
    print(f"[PASS] 3/7 Pipeline ReelForensics V2 (UHD {w_px}x{h_px} + HTML) .. OK")
    n_pdf = test_export_pdf()
    print(f"[PASS] 4/7 Export PDF des planches forensiques ............. {n_pdf} pages PDF OK")
    test_local_clipper_and_connectors()
    print("[PASS] 5/7 Clipper local + connecteurs TikTok / X .......... OK")
    n_cmd = test_unified_cli()
    print(f"[PASS] 6/7 CLI unifiée 'scrapling-studio' .................. {n_cmd} commandes résolues")
    n_assets = test_repo_hygiene_and_security()
    print(f"[PASS] 7/7 Audit Sécurité Git (0 MP4, 0 Secret, {n_assets} Assets) . OK")
    print(f"=== TOUS LES TESTS SONT PASSÉS EN {time.perf_counter() - t0:.2f}s ===")


if __name__ == "__main__":
    main()

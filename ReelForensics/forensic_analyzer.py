#!/usr/bin/env python3
"""
forensic_analyzer.py (V2) — Moteur Forensique Vidéo, Cinématographie Frame-par-Frame & Vision-Langage IA (GPU Kaggle) :
  1. Découpage précis des plans (HSV + Luminance + Edge change) & Courbe de mouvement visuel seconde par seconde
  2. Cinématographie profonde par Frame :
     - Saillance & Point Focal d'Attention (fx, fy) + Règle de Composition (Règle des Tiers, Symétrie, Split-Screen)
     - Profondeur de champ & Ratio Bokeh (Variance Laplacienne Centre/Périphérie : Bokeh f/1.8 vs Grand-Angle Smartphone)
     - Échelle de plan, Occupation visage (%), Angle caméra (Contre-plongée / Hauteur regard / Plongée) & Mouvement optique
     - Harmonie Chromatique HSV (Complémentaire Teal & Orange, Monochromatique, Analogue, Triadique) + Palette 6 HEX
  3. Typographie & Fonts Haute Précision (EasyOCR sur 100 % des plans clés + Segmentation Otsu Texte #HEX vs Fond/Contour #HEX + Épaisseur de trait Boldness)
  4. Transcription Audio Whisper filtrée anti-hallucinations (no_speech_prob + logprob) & Découpage narratif en 4 actes
  5. Analyse Vision-Langage par Qwen2.5-VL-3B-Instruct (GPU T4) : description concrète plan par plan, Hook visuel, Univers, Direction Artistique, Fonts & Recette réplicable.
"""

from __future__ import annotations

import base64
import gc
import io
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def resolve_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def extract_dominant_palette(bgr_images: List[np.ndarray], k: int = 6, iters: int = 14) -> List[Dict[str, Any]]:
    samples = []
    for img in bgr_images:
        small = cv2.resize(img, (72, 72), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).reshape(-1, 3)
        samples.append(rgb[::2])
    if not samples:
        return []
    pts = np.vstack(samples).astype(np.float32)
    if len(pts) < k:
        return [{"hex": "#1E293B", "rgb": [30, 41, 59], "share_pct": 100.0}]

    luma = 0.299 * pts[:, 0] + 0.587 * pts[:, 1] + 0.114 * pts[:, 2]
    order = np.argsort(luma)
    init_idx = [order[int(len(order) * (i + 0.5) / k)] for i in range(k)]
    centers = pts[init_idx].copy()
    rng = np.random.default_rng(42)

    labels = np.zeros(len(pts), dtype=np.int32)
    for _ in range(iters):
        dists = np.sum((pts[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        labels = np.argmin(dists, axis=1)
        for ci in range(k):
            mask = labels == ci
            if np.any(mask):
                centers[ci] = pts[mask].mean(axis=0)
            else:
                centers[ci] = pts[rng.integers(0, len(pts))]

    palette = []
    total = float(len(pts))
    for ci in range(k):
        cnt = int(np.sum(labels == ci))
        if cnt == 0:
            continue
        rgb_t = (int(round(centers[ci, 0])), int(round(centers[ci, 1])), int(round(centers[ci, 2])))
        palette.append({
            "hex": rgb_to_hex(rgb_t),
            "rgb": list(rgb_t),
            "share_pct": round(100.0 * cnt / total, 1),
        })
    palette.sort(key=lambda x: x["share_pct"], reverse=True)
    return palette


def classify_color_and_harmony(bgr_images: List[np.ndarray]) -> Dict[str, Any]:
    if not bgr_images:
        return {
            "mood": "Équilibré", "temperature": "Neutre", "saturation_style": "Modérée",
            "color_harmony": "Neutre", "mean_luma": 128.0, "contrast_std": 45.0, "mean_saturation": 80.0,
        }
    lumas, stds, sats, r_b_diffs = [], [], [], []
    hue_hist = np.zeros(36, dtype=np.float64)

    for img in bgr_images:
        small = cv2.resize(img, (120, 210), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        lumas.append(float(np.mean(gray)))
        stds.append(float(np.std(gray)))
        sats.append(float(np.mean(hsv[:, :, 1])))
        r_b_diffs.append(float(np.mean(small[:, :, 2])) - float(np.mean(small[:, :, 0])))

        # Histogramme des teintes uniquement sur les pixels suffisamment saturés et non noirs
        valid = (hsv[:, :, 1] > 42) & (hsv[:, :, 2] > 38)
        if np.any(valid):
            h_vals = hsv[:, :, 0][valid]  # 0..179 dans OpenCV
            hist, _ = np.histogram(h_vals, bins=36, range=(0, 180))
            hue_hist += hist

    m_luma = float(np.mean(lumas))
    m_std = float(np.mean(stds))
    m_sat = float(np.mean(sats))
    rb = float(np.mean(r_b_diffs))

    if m_luma < 85:
        mood = "Dark / Moody Cinématique (Low-Key)" if m_std >= 46 else "Sombre Minimaliste"
    elif m_luma > 168:
        mood = "Lumineux Studio / High-Key"
    elif m_std >= 60:
        mood = "Clair-Obscur Fort Contraste"
    else:
        mood = "Équilibré Naturel / Éditorial"

    temp = "Chaude / Dorée-Ambrée" if rb > 13 else ("Froide / Cyan-Bleutée" if rb < -11 else "Neutre Équilibrée")
    sat_lbl = "Vive / Pop Saturée" if m_sat > 112 else ("Désaturée / Filmique Mate" if m_sat < 58 else "Modérée Cinéma")

    # Harmonie chromatique sur le cercle de teintes (36 bins de 10 degrés réels)
    if hue_hist.sum() < 50 or m_sat < 35:
        harmony = "Achromatique / Monochrome Neutre"
    else:
        hue_prob = hue_hist / hue_hist.sum()
        top_bins = np.argsort(hue_prob)[::-1]
        b1 = int(top_bins[0])
        # Chercher un 2e pôle distant d'au moins 25 degrés
        b2 = next((int(b) for b in top_bins[1:] if min(abs(int(b) - b1), 36 - abs(int(b) - b1)) >= 3 and hue_prob[b] >= 0.06), None)
        if b2 is None:
            harmony = "Monochromatique / Camaïeu Unifié"
        else:
            diff_deg = min(abs(b2 - b1), 36 - abs(b2 - b1)) * 10
            if diff_deg >= 140:
                harmony = "Complémentaire Cinéma (ex. Teal & Orange)"
            elif diff_deg <= 65:
                harmony = "Analogue Harmonieuse (Teintes Proches)"
            elif 105 <= diff_deg <= 135:
                harmony = "Triadique / Contraste Dynamique"
            else:
                harmony = "Bicolore Contrastée"

    return {
        "mood": mood,
        "temperature": temp,
        "saturation_style": sat_lbl,
        "color_harmony": harmony,
        "mean_luma": round(m_luma, 1),
        "contrast_std": round(m_std, 1),
        "mean_saturation": round(m_sat, 1),
    }


class DeepFrameInspector:
    """Analyse cinématographique, géométrique et typographique (OCR) de chaque frame."""

    def __init__(self, enable_ocr: bool = True, use_gpu: bool = True) -> None:
        self.enable_ocr = enable_ocr
        self.use_gpu = use_gpu
        self.face_cascade = None
        if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data"):
            cascade_path = str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
            if Path(cascade_path).exists():
                self.face_cascade = cv2.CascadeClassifier(cascade_path)
        self.ocr_reader = None
        self.ocr_reader_ar = None
        if enable_ocr:
            try:
                import easyocr
                self.ocr_reader = easyocr.Reader(["fr", "en"], gpu=use_gpu, verbose=False)
            except Exception as exc:
                print(f"[!] EasyOCR non disponible ({exc}).")

    def _get_ocr_reader(self, prefer_arabic: bool = False):
        if not self.enable_ocr:
            return None
        if prefer_arabic:
            if self.ocr_reader_ar is None:
                try:
                    import easyocr
                    self.ocr_reader_ar = easyocr.Reader(["ar", "en"], gpu=self.use_gpu, verbose=False)
                except Exception as exc:
                    print(f"[!] EasyOCR Arabe non disponible ({exc}), repli Latin.")
                    return self.ocr_reader
            return self.ocr_reader_ar
        return self.ocr_reader

    def detect_split_screen(self, bgr: np.ndarray) -> Tuple[bool, Optional[float]]:
        h, w = bgr.shape[:2]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        y_start, y_end = int(h * 0.36), int(h * 0.64)
        band = gray[y_start:y_end, :]
        row_diffs = np.mean(np.abs(np.diff(band.astype(np.float32), axis=0)), axis=1)
        # Vérifier aussi que la ligne est peu variable horizontalement (vraie bordure droite)
        best_r = int(np.argmax(row_diffs))
        max_d = float(row_diffs[best_r])
        med_d = float(np.median(row_diffs)) + 1.0
        if max_d > 38.0 and max_d > 3.3 * med_d:
            line_grad = np.abs(gray[y_start + best_r + 1, :].astype(np.float32) - gray[y_start + best_r, :].astype(np.float32))
            horiz_coverage = float(np.mean(line_grad > 20.0))
            if horiz_coverage > 0.68:
                return True, round((y_start + best_r) / float(h), 3)
        return False, None

    def analyze_frame_cinematography(self, bgr: np.ndarray) -> Dict[str, Any]:
        h, w = bgr.shape[:2]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

        is_split, split_y = self.detect_split_screen(bgr)

        # 1. Détection Visages
        if self.face_cascade is not None:
            faces_raw = self.face_cascade.detectMultiScale(
                gray, scaleFactor=1.10, minNeighbors=5, minSize=(int(w * 0.075), int(w * 0.075))
            )
        else:
            faces_raw = []
        faces_boxes = []
        max_face_pct = 0.0
        primary_face_center = None
        for (fx, fy, fw, fh) in faces_raw:
            pct = (fw * fh) / float(w * h) * 100.0
            faces_boxes.append([int(fx), int(fy), int(fx + fw), int(fy + fh), round(pct, 1)])
            if pct > max_face_pct:
                max_face_pct = pct
                primary_face_center = ((fx + 0.5 * fw) / float(w), (fy + 0.5 * fh) / float(h))

        if is_split:
            shot_scale = "Split-Screen Vertical (2 Plans)"
        elif max_face_pct >= 15.5:
            shot_scale = "Très Gros Plan Visage (ECU)"
        elif max_face_pct >= 6.0:
            shot_scale = "Gros Plan Face-Cam (CU)"
        elif max_face_pct >= 2.2:
            shot_scale = "Plan Poitrine (MCU)"
        elif max_face_pct > 0.0:
            shot_scale = "Plan Moyen / Silhouette (MS)"
        else:
            shot_scale = "Plan Large / Insert B-Roll"

        # 2. Carte de Saillance & Point Focal d'Attention (fx, fy)
        small_g = cv2.resize(gray, (90, 160), interpolation=cv2.INTER_AREA).astype(np.float32)
        lap = np.abs(cv2.Laplacian(small_g, cv2.CV_32F))
        blur = cv2.GaussianBlur(small_g, (21, 21), 0)
        contrast_map = np.abs(small_g - blur)
        sal = cv2.GaussianBlur(0.6 * lap + 0.4 * contrast_map, (15, 15), 0)

        # Biais léger vers le centre (évite les artefacts de bordure UI)
        yy, xx = np.mgrid[0:160, 0:90].astype(np.float32)
        center_prior = np.exp(-(((xx - 45.0) / 38.0) ** 2 + ((yy - 80.0) / 68.0) ** 2))
        sal_weighted = sal * (0.55 + 0.45 * center_prior)

        if primary_face_center is not None:
            focal_x, focal_y = primary_face_center
        else:
            py, px = np.unravel_index(int(np.argmax(sal_weighted)), sal_weighted.shape)
            focal_x, focal_y = float(px) / 90.0, float(py) / 160.0

        # 3. Règle de Composition
        if is_split:
            comp_rule = f"Split-Screen Haut/Bas ({int((split_y or 0.5)*100)}%)"
        elif abs(focal_x - 0.5) < 0.11 and abs(focal_y - 0.5) < 0.12:
            comp_rule = "Centré Symétrique (Impact Direct)"
        elif abs(focal_y - 0.33) < 0.12 and (abs(focal_x - 0.33) < 0.14 or abs(focal_x - 0.67) < 0.14):
            comp_rule = "Point Fort Règle des Tiers Haut"
        elif focal_y > 0.58:
            comp_rule = "Sujet Bas + Espace Haut (Zone Titre Hook)"
        elif focal_y < 0.38:
            comp_rule = "Sujet Tiers Supérieur"
        else:
            comp_rule = "Équilibre Asymétrique Naturel"

        # 4. Profondeur de Champ / Ratio Bokeh (Netteté Centre Sujet vs Bordures Arrière-Plan)
        fx_i = int(np.clip(focal_x * w, w * 0.18, w * 0.82))
        fy_i = int(np.clip(focal_y * h, h * 0.18, h * 0.82))
        rw, rh = int(w * 0.16), int(h * 0.14)
        patch_fg = gray[max(0, fy_i - rh) : min(h, fy_i + rh), max(0, fx_i - rw) : min(w, fx_i + rw)]
        sharp_fg = float(cv2.Laplacian(patch_fg, cv2.CV_64F).var()) + 1.0

        # Coins supérieurs droit/gauche comme référence d'arrière-plan
        bg1 = gray[int(h * 0.04) : int(h * 0.18), int(w * 0.04) : int(w * 0.24)]
        bg2 = gray[int(h * 0.04) : int(h * 0.18), int(w * 0.76) : int(w * 0.96)]
        sharp_bg = 0.5 * (float(cv2.Laplacian(bg1, cv2.CV_64F).var()) + float(cv2.Laplacian(bg2, cv2.CV_64F).var())) + 5.0
        bokeh_ratio = round(sharp_fg / sharp_bg, 2)

        if bokeh_ratio >= 2.6:
            dof_label = f"Bokeh Cinéma Fort (x{bokeh_ratio})"
        elif bokeh_ratio >= 1.55:
            dof_label = f"Flou Arrière-Plan Doux (x{bokeh_ratio})"
        else:
            dof_label = "Tout Net Grand-Angle (Smartphone)"

        # 5. Angle de caméra estimé
        if primary_face_center is not None:
            if focal_y < 0.34:
                cam_angle = "Légère Contre-Plongée (Autorité)"
            elif focal_y > 0.62:
                cam_angle = "Cadrage Bas / Plongée Intime"
            else:
                cam_angle = "Hauteur Regard (Proximité)"
        else:
            cam_angle = "Axe Frontal / Insert"

        return {
            "shot_scale": shot_scale,
            "is_split_screen": is_split,
            "split_y_norm": split_y,
            "faces_boxes": faces_boxes,
            "face_area_pct": round(max_face_pct, 1),
            "focal_point_norm": [round(focal_x, 3), round(focal_y, 3)],
            "composition_rule": comp_rule,
            "bokeh_ratio": bokeh_ratio,
            "depth_of_field": dof_label,
            "camera_angle": cam_angle,
        }

    def estimate_camera_motion(self, bgr_start: np.ndarray, bgr_end: np.ndarray) -> str:
        g1 = cv2.cvtColor(cv2.resize(bgr_start, (180, 320)), cv2.COLOR_BGR2GRAY)
        g2 = cv2.cvtColor(cv2.resize(bgr_end, (180, 320)), cv2.COLOR_BGR2GRAY)
        flow = cv2.calcOpticalFlowFarneback(g1, g2, None, 0.5, 2, 15, 2, 5, 1.1, 0)
        mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        mean_mag = float(np.mean(mag))
        if mean_mag < 1.05:
            return "Fixe / Trépied"

        h, w = g1.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        rx, ry = xx - w / 2.0, yy - h / 2.0
        norm = np.sqrt(rx * rx + ry * ry) + 1e-5
        radial = float(np.mean((flow[..., 0] * rx + flow[..., 1] * ry) / norm))
        dx_med = float(np.median(flow[..., 0]))
        dy_med = float(np.median(flow[..., 1]))

        if radial > 0.80:
            return "Punch-In / Zoom Avant"
        if radial < -0.80:
            return "Pull-Back / Zoom Arrière"
        if abs(dx_med) > 1.7 and abs(dx_med) > abs(dy_med) * 1.35:
            return "Panoramique Latéral"
        if abs(dy_med) > 1.7 and abs(dy_med) > abs(dx_med) * 1.35:
            return "Tilt Vertical"
        if mean_mag > 4.0:
            return "Caméra Épaule Dynamique"
        return "Mouvement Organique Léger"

    def analyze_ocr_and_typography(self, bgr: np.ndarray, prefer_arabic: bool = False) -> List[Dict[str, Any]]:
        reader = self._get_ocr_reader(prefer_arabic=prefer_arabic)
        if reader is None:
            return []
        h, w = bgr.shape[:2]
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        ocr_scale = 1.0
        if not self.use_gpu and max(h, w) > 720:
            ocr_scale = 720.0 / float(max(h, w))
            rgb_in = cv2.resize(rgb, (max(16, int(round(w * ocr_scale))), max(16, int(round(h * ocr_scale)))), interpolation=cv2.INTER_AREA)
        else:
            rgb_in = rgb
        raw = reader.readtext(rgb_in, detail=1, paragraph=False)
        items = []
        inv_s = 1.0 / ocr_scale
        for bbox, text, conf in raw:
            txt = (text or "").strip()
            if conf < 0.36 or len(txt) < 2:
                continue
            xs = [int(round(p[0] * inv_s)) for p in bbox]
            ys = [int(round(p[1] * inv_s)) for p in bbox]
            x0, x1 = max(0, min(xs)), min(w, max(xs))
            y0, y1 = max(0, min(ys)), min(h, max(ys))
            if x1 <= x0 + 6 or y1 <= y0 + 6:
                continue

            yc_rel = 0.5 * (y0 + y1) / float(h)
            zone = "Haut (Hook Header)" if yc_rel < 0.34 else ("Centre (Impact)" if yc_rel < 0.66 else "Bas (Zone Sous-titres)")
            rel_h_pct = round(100.0 * (y1 - y0) / float(h), 2)

            # Segmentation Otsu sur la boîte pour séparer Couleur du Texte vs Couleur du Fond/Contour + Épaisseur (Boldness)
            crop = rgb[y0:y1, x0:x1]
            crop_gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
            _, mask_otsu = cv2.threshold(crop_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            # Le texte est généralement au centre de la boîte tandis que les 2px de bordure touchent le fond/pill
            border_vals = np.concatenate([mask_otsu[0, :], mask_otsu[-1, :], mask_otsu[:, 0], mask_otsu[:, -1]])
            text_is_white = float(np.mean(border_vals)) < 127.0
            fg_mask = (mask_otsu == 255) if text_is_white else (mask_otsu == 0)
            bg_mask = ~fg_mask

            fg_rgb = tuple(int(v) for v in np.median(crop[fg_mask], axis=0)) if np.any(fg_mask) else (255, 255, 255)
            bg_rgb = tuple(int(v) for v in np.median(crop[bg_mask], axis=0)) if np.any(bg_mask) else (0, 0, 0)

            # Transformée de distance pour mesurer l'épaisseur relative du trait (Boldness)
            fg_u8 = (fg_mask.astype(np.uint8)) * 255
            dist = cv2.distanceTransform(fg_u8, cv2.DIST_L2, 3)
            mean_stroke = float(np.percentile(dist[dist > 0], 75)) * 2.0 if np.any(dist > 0) else 2.0
            stroke_ratio_h = mean_stroke / max(8.0, float(y1 - y0))
            weight_lbl = "Ultra-Bold / Black" if stroke_ratio_h >= 0.20 else ("Bold" if stroke_ratio_h >= 0.13 else "Regular / Fine")

            # Détecter si boîte pleine colorée (pill/highlight) : faible variance du fond bg_mask
            bg_std = float(np.std(crop_gray[bg_mask])) if np.sum(bg_mask) > 12 else 45.0
            has_solid_pill = bg_std < 26.0

            alpha_chars = [c for c in txt if c.isalpha()]
            if alpha_chars:
                up_r = sum(1 for c in alpha_chars if c.isupper()) / float(len(alpha_chars))
                casing = "MAJUSCULES (CAPS)" if up_r > 0.78 else ("minuscules" if up_r < 0.08 else "Casse Mixte")
            else:
                casing = "Chiffres / Symboles"

            items.append({
                "text": txt,
                "confidence": round(float(conf), 2),
                "bbox": [x0, y0, x1, y1],
                "zone": zone,
                "height_pct": rel_h_pct,
                "fg_hex": rgb_to_hex(fg_rgb),
                "bg_hex": rgb_to_hex(bg_rgb),
                "font_weight": weight_lbl,
                "has_solid_pill": has_solid_pill,
                "casing": casing,
            })
        return items


def summarize_typography_dna(all_ocr: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not all_ocr:
        return {
            "presence": "Aucun texte brûlé détecté (Image pure / Clean Feed)",
            "estimated_font_style": "Clean Feed Sans Texte Incrusté",
            "font_weight": "N/A",
            "dominant_zone": "Aucune",
            "dominant_casing": "N/A",
            "text_fg_hex": "#FFFFFF",
            "text_bg_hex": "#000000",
            "effects": "Aucun sous-titre incrusté",
        }
    dom_zone = max(set(x["zone"] for x in all_ocr), key=lambda z: sum(1 for x in all_ocr if x["zone"] == z))
    weights = [x["font_weight"] for x in all_ocr]
    dom_weight = max(set(weights), key=weights.count)
    casings = [x["casing"] for x in all_ocr if x["casing"] != "Chiffres / Symboles"]
    dom_case = max(set(casings), key=casings.count) if casings else "MAJUSCULES (CAPS)"
    fg_hex = max(set(x["fg_hex"] for x in all_ocr), key=lambda h: sum(1 for x in all_ocr if x["fg_hex"] == h))
    bg_hex = max(set(x["bg_hex"] for x in all_ocr), key=lambda h: sum(1 for x in all_ocr if x["bg_hex"] == h))
    pill_share = sum(1 for x in all_ocr if x["has_solid_pill"]) / float(len(all_ocr))
    avg_h = float(np.mean([x["height_pct"] for x in all_ocr]))

    if dom_weight == "Ultra-Bold / Black" and dom_case == "MAJUSCULES (CAPS)":
        family = "Sans-Serif Condensée Impact / Anton / The Bold Font"
    elif pill_share >= 0.40:
        family = "Sans-Serif Géométrique sur Boîte Surlignée (Montserrat / Proxima Pill Instagram)"
    elif dom_weight == "Bold":
        family = "Sans-Serif Moderne Bold à Contour (CapCut Pro / Inter Bold)"
    elif avg_h < 3.1:
        family = "Éditoriale Fine Minimaliste (Helvetica Neue / Inter Regular)"
    else:
        family = "Display Contemporaine Haute Lisibilité"

    effects = (
        f"Cartouche / Surlignage plein ({bg_hex}) + Texte ({fg_hex})"
        if pill_share >= 0.35
        else f"Texte ({fg_hex}) + Contour / Ombre ({bg_hex})"
    )
    return {
        "presence": f"{len(all_ocr)} blocs détectés sur les plans clés",
        "estimated_font_style": family,
        "font_weight": dom_weight,
        "dominant_zone": dom_zone,
        "dominant_casing": dom_case,
        "avg_text_height_pct": round(avg_h, 2),
        "text_fg_hex": fg_hex,
        "text_bg_hex": bg_hex,
        "effects": effects,
    }


def transcribe_batch_whisper(
    video_jobs: List[Dict[str, Any]],
    model_size: str = "small",
    use_gpu: bool = True,
) -> Dict[str, Dict[str, Any]]:
    """Transcrit tout un lot de vidéos puis libère intégralement la VRAM GPU avant Qwen2.5-VL."""
    results: Dict[str, Dict[str, Any]] = {}
    model = None
    try:
        import whisper
        device = "cuda" if use_gpu else "cpu"
        try:
            model = whisper.load_model(model_size, device=device)
        except Exception:
            use_gpu = False
            model = whisper.load_model("base", device="cpu")
    except Exception as exc:
        print(f"[!] Whisper indisponible ({exc}).")

    ffmpeg = resolve_ffmpeg()
    for job in video_jobs:
        key = f"{job['creator']}:{job['shortcode']}"
        vpath: Path = job["video_path"]
        dur_s: float = job["duration_s"]
        empty_res = {
            "language": "none",
            "full_text": "",
            "word_count": 0,
            "wpm": 0.0,
            "hook_verbal_0_3s": "",
            "hook_type": "Hook Purement Visuel / Musical / ASMR (Sans Voix Off)",
            "has_explicit_cta": False,
            "narrative_acts": {"hook_0_3s": "", "setup_tension": "", "core_value": "", "climax_cta": ""},
            "segments": [],
            "words": [],
        }
        if model is None:
            results[key] = empty_res
            continue

        p_wav = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(vpath), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        if p_wav.returncode != 0 or len(p_wav.stdout) < 16000:
            results[key] = empty_res
            continue

        audio_np = np.frombuffer(p_wav.stdout, dtype=np.float32).copy()
        res_w = model.transcribe(
            audio_np,
            word_timestamps=True,
            fp16=use_gpu,
            condition_on_previous_text=False,
            no_speech_threshold=0.55,
            logprob_threshold=-1.0,
            verbose=False,
        )

        segs, words = [], []
        for s in res_w.get("segments", []):
            # Filtrage strict anti-hallucinations sur musique instrumentale / silence
            if float(s.get("no_speech_prob", 0.0)) > 0.58:
                continue
            if float(s.get("avg_logprob", -0.3)) < -1.15:
                continue
            txt = (s.get("text") or "").strip()
            if not txt:
                continue
            st, en = round(float(s.get("start", 0.0)), 2), round(float(s.get("end", 0.0)), 2)
            w_list = []
            for w in (s.get("words") or []):
                w_obj = {
                    "word": (w.get("word") or "").strip(),
                    "start": round(float(w.get("start", st)), 2),
                    "end": round(float(w.get("end", en)), 2),
                }
                if w_obj["word"]:
                    w_list.append(w_obj)
                    words.append(w_obj)
            segs.append({"start": st, "end": en, "text": txt, "words": w_list})

        full_text = " ".join(s["text"] for s in segs).strip()
        n_words = len(full_text.split())
        # Si moins de 3 mots sur toute la vidéo avec faible densité, c'est un jingle/bruit musical
        if n_words <= 2 and dur_s >= 7.0:
            results[key] = empty_res
            continue

        wpm = round((n_words / max(1.0, dur_s)) * 60.0, 1)
        detected_lang = str(res_w.get("language") or "fr")
        hook_words = [w["word"] for w in words if w["start"] <= 3.8]
        hook_verbal = " ".join(hook_words).strip() or (segs[0]["text"] if segs and segs[0]["start"] <= 4.5 else "")

        hl = hook_verbal.lower()
        if not hook_verbal:
            hook_type = "Hook Visuel d'Abord + Entrée Vocale Différée"
        elif "?" in hook_verbal or any(hl.startswith(q) for q in ("pourquoi", "comment", "est-ce", "tu sais", "what", "why", "how")):
            hook_type = "Question Curiosité / Boucle Cognitive Ouverte"
        elif any(k in hl for k in ("arrête", "erreur", "secret", "vérité", "jamais", "stop", "nobody", "never")):
            hook_type = "Rupture de Pattern / Affirmation Contre-Intuitive"
        elif re.search(r"\b(\d+|best of|top|astuce|outil)\b", hl):
            hook_type = "Promesse Directe / Best-Of / Sélection"
        else:
            hook_type = "Storytelling Direct / Immersion In Media Res"

        acts = {"hook_0_3s": [], "setup_tension": [], "core_value": [], "climax_cta": []}
        for s in segs:
            mid = 0.5 * (s["start"] + s["end"])
            if s["start"] < 3.5:
                acts["hook_0_3s"].append(s["text"])
            elif mid < dur_s * 0.32:
                acts["setup_tension"].append(s["text"])
            elif mid < dur_s * 0.80:
                acts["core_value"].append(s["text"])
            else:
                acts["climax_cta"].append(s["text"])

        cta_txt = " ".join(acts["climax_cta"]).lower()
        has_cta = any(k in cta_txt for k in ("abonne", "commente", "lien", "bio", "enregistre", "partage", "follow", "comment", "save", "link"))

        results[key] = {
            "language": detected_lang,
            "full_text": full_text,
            "word_count": n_words,
            "wpm": wpm,
            "hook_verbal_0_3s": hook_verbal,
            "hook_type": hook_type,
            "has_explicit_cta": has_cta,
            "narrative_acts": {k: " ".join(v).strip() for k, v in acts.items()},
            "segments": segs,
            "words": words,
        }

    del model
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    return results


def build_contact_grid_pil(key_shots: List[Dict[str, Any]], cell_w: int = 270, cell_h: int = 480) -> Image.Image:
    """Crée une planche-contact numérotée [Plan #1..#8] envoyée au modèle Vision-Langage Qwen2.5-VL."""
    cols = 4
    rows = max(1, math.ceil(len(key_shots) / cols))
    canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), (12, 18, 32))
    draw = ImageDraw.Draw(canvas)
    try:
        fnt = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    except Exception:
        fnt = ImageFont.load_default()

    for i, sh in enumerate(key_shots[:8]):
        r, c = divmod(i, cols)
        rgb = cv2.cvtColor(sh["frame_bgr"], cv2.COLOR_BGR2RGB)
        pil_im = Image.fromarray(rgb).resize((cell_w - 8, cell_h - 8), Image.Resampling.LANCZOS)
        x0, y0 = c * cell_w + 4, r * cell_h + 4
        canvas.paste(pil_im, (x0, y0))
        draw.rectangle([x0, y0, x0 + 165, y0 + 30], fill=(10, 15, 28))
        draw.text((x0 + 8, y0 + 4), f"PLAN #{i+1} ({sh['start_s']:.1f}s)", fill=(250, 204, 21), font=fnt)
    return canvas


def _translate_blip_scene_fr(en_cap: str) -> str:
    """Traduit / enrichit proprement la lecture neuronale BLIP en français cinématographique."""
    s = (en_cap or "").strip()
    if not s:
        return ""
    repl = [
        ("a close up of a person", "Gros plan d'une personne"),
        ("a close up of", "Gros plan sur"),
        ("a man in a blue shirt", "Homme en maillot/chemise bleue"),
        ("a man holding a microphone", "Homme tenant un micro"),
        ("a woman sitting at a desk", "Femme assise au bureau"),
        ("a woman with long hair", "Femme aux cheveux longs"),
        ("a man with a beard", "Homme barbu"),
        ("a man wearing glasses", "Homme portant des lunettes"),
        ("a man wearing", "Homme portant"),
        ("a woman wearing", "Femme portant"),
        ("a person holding", "Personne tenant"),
        ("looking at the camera", "regardant l'objectif"),
        ("talking on a cell phone", "parlant au téléphone"),
        ("standing in front of a", "debout devant"),
        ("sitting in front of a", "assis devant"),
        ("in a dark room", "dans une pièce sombre"),
        ("with a microphone", "avec micro"),
        ("on a table", "sur une table"),
        ("a man", "Homme"),
        ("a woman", "Femme"),
        ("a young man", "Jeune homme"),
        ("a young woman", "Jeune femme"),
        ("a person", "Sujet"),
        ("in a room", "en intérieur"),
        ("at night", "de nuit"),
        ("outside", "en extérieur"),
    ]
    low = s.lower()
    for k_en, v_fr in repl:
        if k_en in low:
            idx = low.find(k_en)
            s = s[:idx] + v_fr + s[idx + len(k_en):]
            low = s.lower()
    return s[0].upper() + s[1:] if s else ""


def _enrich_cpu_fast_blip(analyses: List[Dict[str, Any]]) -> None:
    """
    Mode CPU Haute Vitesse (float32 MKL natif, ~3.5s/vidéo) :
    Utilise Salesforce/blip-image-captioning-base en batch sur les 8 plans clés pour lire visuellement
    le contenu réel de chaque image, puis fusionne Vision IA + Cinématographie OpenCV + EasyOCR + Whisper.
    """
    import torch
    from transformers import BlipForConditionalGeneration, BlipProcessor

    torch.set_num_threads(max(4, os.cpu_count() or 4))
    blip_id = "Salesforce/blip-image-captioning-base"
    print(f"[*] Chargement Vision IA Rapide '{blip_id}' (float32 MKL natif, {torch.get_num_threads()} threads)...")
    proc = BlipProcessor.from_pretrained(blip_id)
    mdl = BlipForConditionalGeneration.from_pretrained(blip_id, torch_dtype=torch.float32)
    mdl.eval()

    for v in analyses:
        shots = v["key_shots"][:8]
        pil_batch = [
            Image.fromarray(cv2.cvtColor(sh["frame_bgr"], cv2.COLOR_BGR2RGB)).resize((384, 384), Image.Resampling.BILINEAR)
            for sh in shots
        ]
        try:
            inputs = proc(images=pil_batch, return_tensors="pt")
            with torch.no_grad():
                out = mdl.generate(**inputs, max_new_tokens=28)
            raw_caps = [proc.decode(o, skip_special_tokens=True).strip() for o in out]
        except Exception as exc:
            print(f"    [!] Erreur BLIP sur @{v['creator']} : {exc}")
            raw_caps = ["" for _ in shots]

        for sh, rc in zip(shots, raw_caps):
            vis_fr = _translate_blip_scene_fr(rc)
            ocr_part = f" Incrustation « {sh['ocr_texts'][0]['text']} » ({sh['ocr_texts'][0]['fg_hex']})." if sh.get("ocr_texts") else ""
            split_part = " Montage Split-Screen 50/50 actif." if sh.get("is_split_screen") else ""
            sh["vlm_visual_description"] = (
                f"Scène vue par Vision IA : {vis_fr}. Cadrage {sh['shot_scale'].lower()} ({sh['composition_rule'].lower()}), "
                f"{sh['depth_of_field'].lower()}.{split_part}{ocr_part}"
            ).strip()

        sh0 = shots[0]
        typo = v["visual_style"]["typography"]
        grad = v["visual_style"]["color_grading"]
        pac = v["pacing"]
        scr = v["script_and_caption"]
        hk = v["hook_analysis"]
        scene0_fr = _translate_blip_scene_fr(raw_caps[0]) if raw_caps else sh0["shot_scale"]

        v["vlm_insights"] = {
            "model": "BLIP-Vision + DeepCV V2",
            "shots_descriptions": [sh["vlm_visual_description"] for sh in shots],
            "hook_visual_verdict": (
                f"Ouverture 0-3s sur « {scene0_fr} » en {sh0['shot_scale']} ({sh0['camera_angle']}) avec {pac['hook_0_3s_shots']} plan(s) "
                f"et {('accroche texte « ' + hk['on_screen_hook_text'][:55] + ' »') if hk['on_screen_hook_text'] else 'impact visuel direct sans surcharge texte'}."
            ),
            "universe_and_adn": (
                f"Univers {grad['mood'].lower()} ({grad['color_harmony'].lower()}), mise en scène centrée sur « {scene0_fr} », "
                f"rythme de {pac['cuts_per_min']} coupes/min et débit de {scr['wpm']} mots/min ({(scr.get('language') or 'visuel').upper()})."
            ),
            "graphic_style_and_fonts": (
                f"{typo['estimated_font_style']} (graisse {typo['font_weight']}) positionnée en {typo['dominant_zone'].lower()} — "
                f"{typo['effects']}."
            ),
            "script_and_retention": (
                f"Architecture {hk['hook_archetype'].lower()} : plans moyens de {pac['avg_shot_length_s']}s maintenus par "
                f"{('une narration dense (' + str(scr['word_count']) + ' mots)') if scr['word_count'] > 8 else 'une tension visuelle et sonore pure'}."
            ),
            "replication_recipe": (
                f"1) Ouvrir en {sh0['shot_scale']} dès 0.0s ({sh0['composition_rule']}) ; "
                f"2) Appliquer {typo['estimated_font_style']} ({typo.get('text_fg_hex', '#FFFFFF')}) ; "
                f"3) Cadencer à ~{pac['cuts_per_min']} cuts/min avec dominante {v['visual_style']['palette'][0]['hex']}."
            ),
        }
        print(f"    [+] Vision IA (BLIP float32) terminée pour @{v['creator']} #{v['shortcode']}")

    del mdl, proc
    gc.collect()


def enrich_with_qwen_vlm(analyses: List[Dict[str, Any]], model_id: str = "Qwen/Qwen2.5-VL-3B-Instruct") -> None:
    """
    Sur GPU CUDA : Qwen2.5-VL-3B-Instruct FP16.
    Sur CPU : Vision IA neuronale rapide BLIP float32 MKL (évite la lenteur d'émulation BF16 CPU).
    """
    if not analyses:
        return
    try:
        import torch
    except Exception:
        return

    has_cuda = bool(torch.cuda.is_available())
    if not has_cuda:
        try:
            _enrich_cpu_fast_blip(analyses)
        except Exception as exc:
            print(f"[!] Vision IA CPU rapide indisponible ({exc}), repli CV.")
        return

    try:
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
    except Exception as exc:
        print(f"[!] Qwen2.5-VL non disponible ({exc}), poursuite avec l'analyse CV.")
        return

    dtype = torch.float16
    dmap: Any = "auto"
    min_px = 256 * 28 * 28
    max_px = 1024 * 28 * 28
    max_toks = 720
    grid_cw, grid_ch = 270, 480
    print(f"[*] Chargement Vision-Langage '{model_id}' sur GPU CUDA FP16...")

    try:
        load_kw: Dict[str, Any] = {"torch_dtype": dtype, "low_cpu_mem_usage": True, "device_map": dmap}
        model = Qwen2_5_VLForConditionalGeneration.from_pretrained(model_id, **load_kw)
        model.eval()
        processor = AutoProcessor.from_pretrained(model_id, min_pixels=min_px, max_pixels=max_px)
    except Exception as exc:
        print(f"[!] Échec chargement '{model_id}' ({exc}).")
        return

    for v in analyses:
        grid_img = build_contact_grid_pil(v["key_shots"], cell_w=grid_cw, cell_h=grid_ch)
        n_panels = len(v["key_shots"][:8])
        ocr_dump = " | ".join(
            f"Plan#{i+1}: {'/'.join(o['text'] for o in sh['ocr_texts'][:2])}"
            for i, sh in enumerate(v["key_shots"][:8]) if sh["ocr_texts"]
        ) or "Aucun texte OCR"
        transcript_short = (v["script_and_caption"]["full_text"] or "(Pas de voix off / Vidéo visuelle ou musicale)")[:700]
        pal_hex = ", ".join(p["hex"] for p in v["visual_style"]["palette"][:5])

        prompt = (
            f"Tu es un directeur artistique et analyste vidéo expert Instagram Reels. "
            f"Voici la planche numérotée de PLAN #1 à PLAN #{n_panels} du Reel @{v['creator']} (#{v['shortcode']}, durée {v['duration_s']}s, "
            f"{v['pacing']['cuts_per_min']} coupes/min, palette {pal_hex}).\n"
            f"- Textes incrustés lus par OCR : {ocr_dump}\n"
            f"- Transcription audio : {transcript_short}\n"
            f"- Légende Instagram : {(v['script_and_caption'].get('caption_text') or '')[:220]}\n\n"
            f"Réponds UNIQUEMENT avec un objet JSON valide (en français, sans markdown autour) respectant exactement ces clés :\n"
            f'{{\n'
            f'  "shots_descriptions": ["Description visuelle précise de ce qu\'on voit dans PLAN #1 (sujet, action, décor, lumière, incrustation)", "... jusqu\'à PLAN #{n_panels}"],\n'
            f'  "hook_visual_verdict": "Analyse concrète en 2 phrases du Hook visuel et psychologique des 3 premières secondes (PLAN #1-#2).",\n'
            f'  "universe_and_adn": "Analyse en 2-3 phrases de l\'ADN du créateur, son univers esthétique, décor, posture, énergie et cible.",\n'
            f'  "graphic_style_and_fonts": "Analyse en 2 phrases du style graphique, police/font visible, couleurs des textes/boîtes, effets de montage ou B-Roll.",\n'
            f'  "script_and_retention": "Analyse en 2 phrases de la mécanique narrative/script (ou rythmique sonore si muet) et de la boucle de rétention.",\n'
            f'  "replication_recipe": "Formule actionnable en 3 étapes courtes pour reproduire ce format avec succès."\n'
            f'}}'
        )

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": grid_img},
                    {"type": "text", "text": prompt},
                ],
            }
        ]
        try:
            text_in = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = processor(text=[text_in], images=[grid_img], padding=True, return_tensors="pt").to(model.device)
            with torch.no_grad():
                gen_ids = model.generate(**inputs, max_new_tokens=max_toks, do_sample=False)
            out_ids = [o[len(inp):] for inp, o in zip(inputs.input_ids, gen_ids)]
            raw_txt = processor.batch_decode(out_ids, skip_special_tokens=True)[0].strip()

            # Extraire le JSON proprement
            m_json = re.search(r"\{.*\}", raw_txt, flags=re.DOTALL)
            parsed = json.loads(m_json.group(0)) if m_json else {}
            v["vlm_insights"] = parsed
            descs = parsed.get("shots_descriptions") or []
            for idx_s, sh in enumerate(v["key_shots"][:8]):
                if idx_s < len(descs) and isinstance(descs[idx_s], str):
                    sh["vlm_visual_description"] = descs[idx_s].strip()
            print(f"    [+] Vision-Langage Qwen2.5-VL terminé pour @{v['creator']} #{v['shortcode']}")
        except Exception as exc:
            print(f"    [!] Erreur génération VLM sur @{v['creator']} #{v['shortcode']} : {exc}")

    del model, processor
    gc.collect()
    if has_cuda:
        torch.cuda.empty_cache()


def frame_to_data_uri(bgr: np.ndarray, target_height: int = 400, quality: int = 74) -> str:
    h, w = bgr.shape[:2]
    nw = max(32, int(round(w * (target_height / float(h)))))
    resized = cv2.resize(bgr, (nw, target_height), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="JPEG", quality=quality, optimize=True)
    return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"


def analyze_video_visuals(
    video_path: Path,
    creator: str,
    shortcode: str,
    meta_item: Dict[str, Any],
    script_info: Dict[str, Any],
    inspector: DeepFrameInspector,
    max_board_shots: int = 8,
    max_interactive_frames: int = 36,
) -> Dict[str, Any]:
    ffmpeg = resolve_ffmpeg()
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 720)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1280)
    duration_s = max(0.5, total_frames / max(1.0, fps))

    # 1. Échantillonnage à ~10 fps : détection coupes caméra + courbe de mouvement visuel par seconde
    step = max(1, int(round(fps / 10.0)))
    sampled_ts: List[float] = []
    sampled_hists: List[np.ndarray] = []
    sampled_gray: List[np.ndarray] = []

    frame_idx = 0
    while True:
        ret, frm = cap.read()
        if not ret:
            break
        if frame_idx % step == 0:
            small = cv2.resize(frm, (90, 160), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1, 2], None, [8, 8, 8], [0, 180, 0, 256, 0, 256])
            cv2.normalize(hist, hist)
            sampled_ts.append(frame_idx / fps)
            sampled_hists.append(hist.flatten())
            sampled_gray.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        frame_idx += 1

    if sampled_ts:
        duration_s = max(duration_s, sampled_ts[-1])

    cut_times = [0.0]
    frame_diffs_sec: Dict[int, List[float]] = {}
    for i in range(1, len(sampled_hists)):
        corr = float(cv2.compareHist(sampled_hists[i - 1], sampled_hists[i], cv2.HISTCMP_CORREL))
        mad = float(np.mean(np.abs(sampled_gray[i].astype(np.float32) - sampled_gray[i - 1].astype(np.float32))))
        sec_b = int(sampled_ts[i])
        frame_diffs_sec.setdefault(sec_b, []).append(min(mad, 45.0))
        if (corr < 0.73 or (corr < 0.82 and mad > 28.0)) and (sampled_ts[i] - cut_times[-1]) >= 0.35:
            cut_times.append(round(sampled_ts[i], 2))

    if duration_s - cut_times[-1] > 0.25:
        cut_times.append(round(duration_s, 2))
    elif len(cut_times) == 1:
        cut_times.append(round(duration_s, 2))

    n_secs = max(2, int(math.ceil(duration_s)))
    motion_curve = [round(float(np.mean(frame_diffs_sec.get(s, [0.0]))), 3) for s in range(n_secs)]
    mx_m = max(motion_curve) if motion_curve else 1.0
    if mx_m > 1e-4:
        motion_curve = [round(v / mx_m, 3) for v in motion_curve]

    raw_shots = [
        {"shot_index": i + 1, "start_s": cut_times[i], "end_s": cut_times[i + 1], "duration_s": round(cut_times[i + 1] - cut_times[i], 2)}
        for i in range(len(cut_times) - 1)
    ]

    # Toujours obtenir exactement 8 fenêtres chronologiques pour une planche 2x4 équilibrée et riche
    if len(raw_shots) < max_board_shots:
        grid = np.linspace(0.0, duration_s, max_board_shots + 1)
        analysis_windows = [
            {"shot_index": i + 1, "start_s": round(float(grid[i]), 2), "end_s": round(float(grid[i + 1]), 2), "is_subbeat": len(raw_shots) < 4}
            for i in range(max_board_shots)
        ]
    else:
        keep_idx = sorted(set([0, 1] + [int(round(x)) for x in np.linspace(2, len(raw_shots) - 1, max_board_shots - 2)]))
        analysis_windows = [raw_shots[i] for i in keep_idx[:max_board_shots]]

    # 2. Courbe Audio RMS
    sr = 8000
    p_aud = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(video_path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    audio_curve = []
    if p_aud.returncode == 0 and len(p_aud.stdout) >= sr * 2:
        pcm = np.frombuffer(p_aud.stdout, dtype=np.int16).astype(np.float32) / 32768.0
        for sec in range(n_secs):
            c = pcm[sec * sr : min(len(pcm), (sec + 1) * sr)]
            audio_curve.append(round(float(np.sqrt(np.mean(c * c))) if len(c) else 0.0, 4))
        mx_a = max(audio_curve) if audio_curve else 1.0
        if mx_a > 1e-5:
            audio_curve = [round(v / mx_a, 3) for v in audio_curve]
    else:
        audio_curve = [0.0] * n_secs

    def read_frame_at(t_sec: float) -> np.ndarray:
        idx = max(0, min(total_frames - 1, int(round(t_sec * fps))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, f = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            _, f = cap.read()
        return f

    # 3. Inspection approfondie des 8 Plans Clés (100 % OCR + Cinématographie + Optique)
    key_shots_analyzed = []
    key_bgr_frames: List[np.ndarray] = []
    all_ocr_items: List[Dict[str, Any]] = []

    has_ar_context = (
        str(script_info.get("language") or "").lower().startswith("ar")
        or bool(re.search(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]", f"{meta_item.get('full_name', '')} {meta_item.get('caption', '')} {script_info.get('full_text', '')}"))
    )

    for rank_i, win in enumerate(analysis_windows, start=1):
        st_s, en_s = float(win["start_s"]), float(win["end_s"])
        mid_s = round(st_s + 0.38 * (en_s - st_s), 2)
        f_start = read_frame_at(min(duration_s - 0.04, st_s + 0.06))
        f_mid = read_frame_at(mid_s)
        f_end = read_frame_at(max(st_s + 0.08, en_s - 0.06))

        cinema = inspector.analyze_frame_cinematography(f_mid)
        cam_motion = inspector.estimate_camera_motion(f_start, f_end)
        local_pal = extract_dominant_palette([f_mid], k=4)
        ocr_items = inspector.analyze_ocr_and_typography(f_mid, prefer_arabic=has_ar_context)
        all_ocr_items.extend(ocr_items)

        spoken_words = [
            w["word"] for w in script_info.get("words", [])
            if (w["start"] >= st_s - 0.12 and w["start"] <= en_s + 0.12)
        ]
        if not spoken_words:
            spoken_segs = [s["text"] for s in script_info.get("segments", []) if not (s["end"] < st_s or s["start"] > en_s)]
            spoken_txt = " ".join(spoken_segs).strip()
        else:
            spoken_txt = " ".join(spoken_words).strip()

        key_bgr_frames.append(f_mid)
        key_shots_analyzed.append({
            "panel_rank": rank_i,
            "shot_index": win["shot_index"],
            "is_subbeat": bool(win.get("is_subbeat", False)),
            "start_s": st_s,
            "end_s": en_s,
            "timestamp_s": mid_s,
            "is_hook_window": st_s < 3.0,
            **cinema,
            "camera_motion": cam_motion,
            "local_palette": local_pal,
            "ocr_texts": ocr_items,
            "spoken_excerpt": spoken_txt,
            "vlm_visual_description": f"{cinema['shot_scale']} ({cinema['composition_rule']}), {cam_motion}, {cinema['depth_of_field']}.",
            "frame_bgr": f_mid,
        })

    # 4. Bande Frame-par-Frame dense pour le Studio HTML Interactif
    n_dense = min(max_interactive_frames, max(16, int(round(duration_s * 1.6))))
    dense_times = np.linspace(0.05, max(0.2, duration_s - 0.08), n_dense)
    interactive_frames = []
    for idx_f, t_val in enumerate(dense_times, start=1):
        ts = round(float(t_val), 2)
        fbgr = read_frame_at(ts)
        cin_f = inspector.analyze_frame_cinematography(fbgr)
        active_sub = " ".join(
            s["text"] for s in script_info.get("segments", [])
            if s["start"] - 0.2 <= ts <= s["end"] + 0.25
        ).strip()
        pal_f = extract_dominant_palette([fbgr], k=4)
        interactive_frames.append({
            "index": idx_f,
            "time_s": ts,
            "shot_scale": cin_f["shot_scale"],
            "composition": cin_f["composition_rule"],
            "dof": cin_f["depth_of_field"],
            "focal_point": cin_f["focal_point_norm"],
            "subtitle": active_sub,
            "palette_hex": [p["hex"] for p in pal_f],
            "data_uri": frame_to_data_uri(fbgr, target_height=400, quality=74),
        })

    cap.release()

    global_palette = extract_dominant_palette(key_bgr_frames, k=6)
    grading = classify_color_and_harmony(key_bgr_frames)
    typo_dna = summarize_typography_dna(all_ocr_items)

    hook_cuts = sum(1 for c in cut_times[1:-1] if c <= 3.0)
    total_cuts = max(0, len(cut_times) - 2)
    cuts_per_min = round((total_cuts / max(1.0, duration_s)) * 60.0, 1)
    asl = round(duration_s / max(1, total_cuts + 1), 2)

    hook_ocr_texts = []
    for ks in key_shots_analyzed:
        if ks["is_hook_window"]:
            for o in ks["ocr_texts"]:
                if o["text"] not in hook_ocr_texts:
                    hook_ocr_texts.append(o["text"])

    hook_visual_summary = (
        f"{key_shots_analyzed[0]['shot_scale']} · {key_shots_analyzed[0]['camera_angle']} · "
        f"{key_shots_analyzed[0]['camera_motion']} ({hook_cuts + 1} plan(s) sur 0-3s)"
    )

    caption_raw = str(meta_item.get("caption") or meta_item.get("title") or "").strip()
    hashtags = re.findall(r"#\w+", caption_raw)

    return {
        "creator": creator,
        "full_name": meta_item.get("full_name") or creator,
        "shortcode": shortcode,
        "url": meta_item.get("url") or f"https://www.instagram.com/reel/{shortcode}/",
        "like_count": meta_item.get("like_count") or "N/A",
        "comment_count": meta_item.get("comment_count") or "N/A",
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "duration_s": round(duration_s, 2),
        "pacing": {
            "total_shots": total_cuts + 1,
            "cuts_count": total_cuts,
            "cuts_per_min": cuts_per_min,
            "avg_shot_length_s": asl,
            "hook_0_3s_shots": hook_cuts + 1,
            "cut_timestamps_s": cut_times[1:-1],
        },
        "hook_analysis": {
            "visual_hook_0_3s": hook_visual_summary,
            "on_screen_hook_text": " | ".join(hook_ocr_texts[:4]),
            "verbal_hook_0_3s": script_info["hook_verbal_0_3s"],
            "hook_archetype": script_info["hook_type"],
        },
        "script_and_caption": {
            **script_info,
            "caption_text": caption_raw,
            "hashtags": hashtags,
            "hashtags_count": len(hashtags),
        },
        "visual_style": {
            "palette": global_palette,
            "color_grading": grading,
            "typography": typo_dna,
        },
        "vlm_insights": {},
        "audio_energy_curve": audio_curve,
        "visual_motion_curve": motion_curve,
        "key_shots": key_shots_analyzed,
        "interactive_frames": interactive_frames,
    }


def synthesize_creator_dna(creator: str, video_analyses: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not video_analyses:
        return {}
    avg_dur = round(float(np.mean([v["duration_s"] for v in video_analyses])), 1)
    avg_cpm = round(float(np.mean([v["pacing"]["cuts_per_min"] for v in video_analyses])), 1)
    avg_wpm = round(float(np.mean([v["script_and_caption"]["wpm"] for v in video_analyses])), 1)

    scales = [ks["shot_scale"] for v in video_analyses for ks in v["key_shots"]]
    dom_scale = max(set(scales), key=scales.count) if scales else "Mixte"
    motions = [ks["camera_motion"] for v in video_analyses for ks in v["key_shots"]]
    dom_motion = max(set(motions), key=motions.count) if motions else "Fixe"
    dofs = [ks["depth_of_field"].split(" (")[0] for v in video_analyses for ks in v["key_shots"]]
    dom_dof = max(set(dofs), key=dofs.count) if dofs else "Standard"

    grad0 = video_analyses[0]["visual_style"]["color_grading"]
    typo0 = video_analyses[0]["visual_style"]["typography"]
    vlm0 = video_analyses[0].get("vlm_insights") or {}

    if vlm0.get("universe_and_adn"):
        universe = vlm0["universe_and_adn"]
    elif avg_wpm >= 130 and ("Face-Cam" in dom_scale or "Poitrine" in dom_scale or "Visage" in dom_scale):
        universe = "Storyteller / Expert Face-Cam Haute Rétention (Autorité, Rythme Verbal Rapide & Preuves Visuelles)"
    elif avg_wpm < 25:
        universe = "Direction Artistique Visuelle / Cinématique & Sonore (Impact Esthétique & Émotion Pure)"
    else:
        universe = "Narration Hybride Incarnée + Découpage Illustratif B-Roll"

    recipe = vlm0.get("replication_recipe") or (
        f"1) [0-3s] Attaque en {dom_scale} ({dom_motion}) avec {video_analyses[0]['hook_analysis']['hook_archetype']}. "
        f"2) Rythme ~{avg_cpm} cuts/min ({dom_dof}) en {grad0['mood']} ({grad0['color_harmony']}). "
        f"3) Habillage {typo0['estimated_font_style']} et bouclage vers ~{avg_dur}s."
    )

    all_hex = [p["hex"] for v in video_analyses for p in v["visual_style"]["palette"][:4]]
    return {
        "creator": f"@{creator}",
        "full_name": video_analyses[0].get("full_name", creator),
        "videos_analyzed": len(video_analyses),
        "universe_archetype": universe,
        "pacing_signature": f"~{avg_dur}s | {avg_cpm} cuts/min | ~{avg_wpm} mots/min",
        "dominant_shot_grammar": f"{dom_scale} · {dom_motion} · {dom_dof}",
        "color_and_lighting_dna": f"{grad0['mood']} · {grad0['temperature']} · {grad0['color_harmony']}",
        "signature_palette_hex": list(dict.fromkeys(all_hex))[:6],
        "typography_dna": f"{typo0['estimated_font_style']} ({typo0['effects']})",
        "hook_formula": vlm0.get("hook_visual_verdict") or video_analyses[0]["hook_analysis"]["hook_archetype"],
        "replicable_blueprint": recipe,
    }

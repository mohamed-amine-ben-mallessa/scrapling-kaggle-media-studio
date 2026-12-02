#!/usr/bin/env python3
"""
board_renderer.py (V2) — Générateur Pixel-Perfect UHD (3080 x 2920 px) de Planches Forensiques Vidéo :
  - Rendu natif Pillow Haute Précision (0 espace noir perdu, vraies frames 9:16 plein format 324x576 px)
  - Support Unicode multilingue complet (Français, Anglais, Arabe RTL via arabic_reshaper + bidi, Noto Sans)
  - Annotations non-intrusives sur chaque frame :
      * Grille des Tiers subtile
      * Réticule doré (⊕) du Point Focal d'Attention (Saillance / Regard)
      * Cadre émeraude autour des visages détectés (% d'occupation)
      * Boîtes cyan fines numérotées [T1], [T2] autour des textes OCR (sans masquer le texte !)
      * Barre chromatique locale (4 couleurs HEX) au pied de la frame
  - Fiche technique complète à droite de CHAQUE frame (Cadrage, Angle, Optique/Bokeh, Mouvement, Description Visuelle IA Qwen2.5-VL, OCR Texte/Fond HEX)
  - Bandeau Voix/Script horodaté sous chaque carte + 4 Cartes Stratégiques (Hook, Univers/ADN, Fonts/Graphisme, Script/Rétention)
  - Double Timeline Multimodale (Énergie Audio RMS + Intensité Mouvement Visuel + Coupes Caméra + Fenêtre Hook 0-3s)
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features as pil_features


# Palette Studio Dark Éditoriale
BG_CANVAS = (9, 13, 24)
BG_CARD = (18, 26, 45)
BG_CARD_ALT = (23, 33, 56)
BG_SUBBOX = (13, 19, 34)
BORDER_MUTED = (42, 59, 94)
ACCENT_GOLD = (245, 158, 11)
ACCENT_CYAN = (56, 189, 248)
ACCENT_GREEN = (16, 185, 129)
ACCENT_PURPLE = (168, 85, 247)
ACCENT_RED = (239, 68, 68)
TXT_WHITE = (248, 250, 252)
TXT_LIGHT = (203, 213, 225)
TXT_MUTED = (148, 163, 184)


def hex_to_rgb(hx: str) -> Tuple[int, int, int]:
    s = (hx or "#334155").lstrip("#")
    if len(s) != 6:
        return (51, 65, 85)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _has_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", text or ""))


_AR_RUN_RE = re.compile(r"([\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+)")


_HAS_RAQM = bool(pil_features.check("raqm"))


def shape_bidi_text(text: str) -> str:
    if not text:
        return ""
    clean = re.sub(r"\s+", " ", str(text)).strip()
    # Si Pillow possède libraqm (HarfBuzz + FriBidi), il gère nativement l'arabe connecté et le BiDi sans double inversion !
    if _has_arabic(clean) and not _HAS_RAQM:
        try:
            import arabic_reshaper
            from bidi.algorithm import get_display
            return get_display(arabic_reshaper.reshape(clean))
        except Exception:
            return clean
    return clean


class FontBank:
    def __init__(self) -> None:
        # DejaVuSans couvre nativement Latin + Accents FR + Arabe OpenType complet + Symboles (▸, ★, ⊕, →) sur la même ligne de base !
        self.reg_path = self._find_font([
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        ])
        self.bold_path = self._find_font([
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        ])
        self._cache: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}

    @staticmethod
    def _find_font(candidates: List[str]) -> Optional[str]:
        for p in candidates:
            if Path(p).exists():
                return p
        return None

    def get(self, size: int, bold: bool = False, arabic: bool = False) -> ImageFont.ImageFont:
        path = self.bold_path if bold else self.reg_path
        if not path:
            return ImageFont.load_default()
        key = (path, size)
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(path, size=size)
        return self._cache[key]


def measure_multilingual(draw: ImageDraw.ImageDraw, shaped_text: str, fonts: FontBank, size: int, bold: bool = False) -> float:
    fnt = fonts.get(size, bold=bold)
    bbox = draw.textbbox((0, 0), shaped_text, font=fnt)
    return float(bbox[2] - bbox[0])


def draw_multilingual(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    raw_or_shaped: str,
    fonts: FontBank,
    size: int,
    fill: Tuple[int, int, int],
    bold: bool = False,
    already_shaped: bool = False,
) -> None:
    shaped = raw_or_shaped if already_shaped else shape_bidi_text(raw_or_shaped)
    fnt = fonts.get(size, bold=bold)
    draw.text(xy, shaped, fill=fill, font=fnt)


def wrap_text_px(draw: ImageDraw.ImageDraw, text: str, fonts: FontBank, size: int, bold: bool, max_w: int, max_lines: int = 4) -> List[str]:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return ["—"]
    words = clean.split(" ")
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        cand_w = measure_multilingual(draw, shape_bidi_text(cand), fonts, size=size, bold=bold)
        if cand_w <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if len(lines) < max_lines and cur:
        lines.append(cur)
    elif len(lines) == max_lines and cur:
        last = lines[-1]
        while len(last) > 4:
            if measure_multilingual(draw, shape_bidi_text(last + "..."), fonts, size=size, bold=bold) <= max_w:
                break
            last = last[:-2].rstrip()
        lines[-1] = last + "..."
    return [shape_bidi_text(ln) for ln in lines]


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    fonts: FontBank,
    size: int,
    max_w: int,
    color: Tuple[int, int, int] = TXT_LIGHT,
    bold: bool = False,
    max_lines: int = 3,
    line_gap: int = 5,
) -> int:
    lines = wrap_text_px(draw, text, fonts, size=size, bold=bold, max_w=max_w, max_lines=max_lines)
    cur_y = y
    for ln in lines:
        draw_multilingual(draw, (x, cur_y), ln, fonts, size=size, fill=color, bold=bold, already_shaped=True)
        cur_y += size + line_gap
    return cur_y


def annotate_shot_frame_pil(sh: Dict[str, Any], fonts: FontBank, target_w: int = 324, target_h: int = 576) -> Image.Image:
    """Rendu haute netteté de la frame 9:16 avec Grille des Tiers, Réticule Point Focal, Visages, OCR [T1] et Barre HEX."""
    bgr = sh["frame_bgr"]
    h_orig, w_orig = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    # Redimensionner avec conservation du ratio dans target_w x (target_h - 24)
    img_h = target_h - 24
    scale = min(target_w / float(w_orig), img_h / float(h_orig))
    nw, nh = max(16, int(round(w_orig * scale))), max(16, int(round(h_orig * scale)))
    pil_frame = Image.fromarray(rgb).resize((nw, nh), Image.Resampling.LANCZOS)

    # Fond ambiant flouté subtil si format horizontal (16:9 / 1:1) pour éviter tout vide noir mort
    bg_blur_bgr = cv2.GaussianBlur(cv2.resize(bgr, (target_w, img_h)), (35, 35), 0)
    bg_blur_rgb = (cv2.cvtColor(bg_blur_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) * 0.28).astype(np.uint8)
    card_im = Image.new("RGBA", (target_w, target_h), (8, 12, 22, 255))
    card_im.paste(Image.fromarray(bg_blur_rgb), (0, 0))

    ox, oy = (target_w - nw) // 2, (img_h - nh) // 2
    card_im.paste(pil_frame, (ox, oy))

    overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # 1. Grille des Tiers très subtile
    for frac in (1.0 / 3.0, 2.0 / 3.0):
        gx = ox + int(round(nw * frac))
        gy = oy + int(round(nh * frac))
        odraw.line([(gx, oy), (gx, oy + nh)], fill=(255, 255, 255, 42), width=1)
        odraw.line([(ox, gy), (ox + nw, gy)], fill=(255, 255, 255, 42), width=1)

    # Ligne Split-Screen éventuelle
    if sh.get("is_split_screen") and sh.get("split_y_norm"):
        sy = oy + int(round(nh * float(sh["split_y_norm"])))
        odraw.line([(ox, sy), (ox + nw, sy)], fill=(168, 85, 247, 210), width=3)

    # 2. Cadres Visages (Vert Émeraude)
    for fb in sh.get("faces_boxes", [])[:3]:
        fx0 = ox + int(round(fb[0] * scale))
        fy0 = oy + int(round(fb[1] * scale))
        fx1 = ox + int(round(fb[2] * scale))
        fy1 = oy + int(round(fb[3] * scale))
        odraw.rounded_rectangle([fx0, fy0, fx1, fy1], radius=6, outline=(16, 185, 129, 215), width=2)

    # 3. Boîtes OCR fines numérotées [T1], [T2] (sans couvrir le texte !)
    f_tag = fonts.get(12, bold=True)
    for idx_o, ocr in enumerate(sh.get("ocr_texts", [])[:3], start=1):
        bx0, by0, bx1, by1 = ocr["bbox"]
        rx0 = ox + int(round(bx0 * scale))
        ry0 = oy + int(round(by0 * scale))
        rx1 = ox + int(round(bx1 * scale))
        ry1 = oy + int(round(by1 * scale))
        odraw.rectangle([rx0, ry0, rx1, ry1], outline=(56, 189, 248, 225), width=2)
        lbl_y = max(oy + 2, ry0 - 16)
        odraw.rectangle([rx0, lbl_y, rx0 + 28, lbl_y + 15], fill=(11, 17, 32, 215))
        odraw.text((rx0 + 3, lbl_y + 1), f"T{idx_o}", fill=ACCENT_CYAN, font=f_tag)

    # 4. Réticule doré du Point Focal d'Attention (⊕)
    fp = sh.get("focal_point_norm", [0.5, 0.5])
    cx = ox + int(round(fp[0] * nw))
    cy = oy + int(round(fp[1] * nh))
    r_c = 10
    odraw.ellipse([cx - r_c, cy - r_c, cx + r_c, cy + r_c], outline=(245, 158, 11, 235), width=2)
    odraw.line([(cx - 15, cy), (cx + 15, cy)], fill=(245, 158, 11, 235), width=2)
    odraw.line([(cx, cy - 15), (cx, cy + 15)], fill=(245, 158, 11, 235), width=2)

    # 5. Barre chromatique locale (4 couleurs HEX) sur les 24 px du bas
    pal = sh.get("local_palette", [])[:4]
    if pal:
        tot_sh = sum(p["share_pct"] for p in pal) or 100.0
        cur_x = 0
        for pi, p in enumerate(pal):
            pw = target_w - cur_x if pi == len(pal) - 1 else int(round(target_w * (p["share_pct"] / tot_sh)))
            odraw.rectangle([cur_x, img_h, cur_x + pw, target_h], fill=(*hex_to_rgb(p["hex"]), 255))
            cur_x += pw

    merged = Image.alpha_composite(card_im, overlay).convert("RGB")
    return merged


def render_timeline_strip(analysis: Dict[str, Any], width_px: int = 2992, height_px: int = 260) -> Image.Image:
    dpi = 100
    fig, ax = plt.subplots(figsize=(width_px / dpi, height_px / dpi), dpi=dpi, facecolor="#121A2D")
    ax.set_facecolor("#0D1322")
    for sp in ax.spines.values():
        sp.set_color("#2A3B5E")

    dur = max(1.0, float(analysis["duration_s"]))
    aud = analysis.get("audio_energy_curve") or [0.0, 0.0]
    mot = analysis.get("visual_motion_curve") or [0.0, 0.0]

    ta = np.linspace(0, dur, len(aud))
    tm = np.linspace(0, dur, len(mot))

    ax.axvspan(0, min(3.0, dur), color="#F59E0B", alpha=0.18, label="Fenêtre Critique du Hook (0.0s - 3.0s)")
    ax.fill_between(ta, aud, color="#38BDF8", alpha=0.22)
    ax.plot(ta, aud, color="#38BDF8", linewidth=2.2, label="Énergie Vocale & Audio (RMS)")
    ax.plot(tm, mot, color="#F59E0B", linewidth=2.0, alpha=0.9, label="Intensité Mouvement Visuel / Dynamique Frame")

    cuts = analysis["pacing"].get("cut_timestamps_s", [])
    for ci, ct in enumerate(cuts):
        ax.axvline(ct, color="#EF4444", linestyle="--", alpha=0.62, linewidth=1.1, label="Coupe Caméra (Shot Cut)" if ci == 0 else None)

    ax.set_xlim(0, dur)
    ax.set_ylim(0, 1.12)
    ax.set_xlabel("Chronologie exacte du Reel (secondes)", color="#94A3B8", fontsize=11)
    ax.set_ylabel("Intensité [0-1]", color="#94A3B8", fontsize=11)
    ax.tick_params(colors="#94A3B8", labelsize=10)
    ax.grid(True, alpha=0.15, color="#64748B")
    leg = ax.legend(loc="upper right", ncol=4, fontsize=10, facecolor="#121A2D", edgecolor="#2A3B5E")
    for t in leg.get_texts():
        t.set_color("#F8FAFC")
    fig.tight_layout(pad=1.0)

    buf = io.BytesIO()
    fig.savefig(buf, format="PNG", facecolor="#121A2D")
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGB").resize((width_px, height_px), Image.Resampling.LANCZOS)


def render_annotated_forensic_board(analysis: Dict[str, Any], creator_dna: Dict[str, Any], out_png: Path) -> Path:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fonts = FontBank()

    W, H = 3080, 2940
    board = Image.new("RGB", (W, H), BG_CANVAS)
    draw = ImageDraw.Draw(board)
    M = 44  # Marge extérieure

    creator = analysis["creator"]
    sc = analysis["shortcode"]
    dur = analysis["duration_s"]
    pac = analysis["pacing"]
    scr = analysis["script_and_caption"]
    vis = analysis["visual_style"]
    grad = vis["color_grading"]
    typo = vis["typography"]
    hk = analysis["hook_analysis"]
    vlm = analysis.get("vlm_insights") or {}

    # =========================================================================
    # 1. HEADER IDENTITÉ, MÉTRIQUES CINÉMA & PALETTE CHROMATIQUE 6 HEX (y=36..276)
    # =========================================================================
    hy0, hy1 = 36, 276
    draw.rounded_rectangle([M, hy0, W - M, hy1], radius=18, fill=BG_CARD, outline=BORDER_MUTED, width=2)

    pal6 = vis.get("palette", [])[:6]
    sw_x0 = W - M - (max(1, len(pal6)) * 124) - 16
    hdr_max_w = sw_x0 - (M + 56)

    draw_wrapped(
        draw, M + 32, hy0 + 20,
        f"PLANCHE FORENSIQUE V2 & ADN CRÉATEUR  —  @{creator}  ({analysis.get('full_name', creator)})  ·  Reel #{sc}",
        fonts, size=29, max_w=hdr_max_w, color=TXT_WHITE, bold=True, max_lines=1,
    )

    lang_tag = (scr.get("language") or "none").upper()
    kpi_line = (
        f"Likes : {analysis['like_count']}   ·   Commentaires : {analysis['comment_count']}   ·   "
        f"Format : {analysis['width']}x{analysis['height']} @ {analysis['fps']}fps ({dur}s)   ·   "
        f"Découpage : {pac['total_shots']} plans ({pac['cuts_per_min']} cuts/min · ASL {pac['avg_shot_length_s']}s)   ·   "
        f"Débit : {scr['wpm']} mots/min ({lang_tag})"
    )
    draw_wrapped(draw, M + 32, hy0 + 70, kpi_line, fonts, size=19, max_w=hdr_max_w, color=ACCENT_CYAN, bold=True, max_lines=1)

    grading_line = (
        f"Direction Photo & Couleurs : {grad['mood']}   |   Température : {grad['temperature']}   |   "
        f"Harmonie : {grad['color_harmony']}   |   Saturation : {grad['saturation_style']}"
    )
    draw_wrapped(draw, M + 32, hy0 + 112, grading_line, fonts, size=18, max_w=hdr_max_w, color=TXT_LIGHT, bold=False, max_lines=1)

    typo_line = (
        f"Typographie & Habillage : {typo['estimated_font_style']}   |   Graisse : {typo['font_weight']}   |   "
        f"Zone : {typo['dominant_zone']} ({typo['dominant_casing']})   |   {typo['effects']}"
    )
    draw_wrapped(draw, M + 32, hy0 + 154, typo_line, fonts, size=18, max_w=hdr_max_w, color=ACCENT_GOLD, bold=True, max_lines=2, line_gap=4)

    # Nuancier 6 Couleurs Dominantes HEX à droite
    draw.text((sw_x0, hy0 + 18), "PALETTE DOMINANTE & PROPORTIONS (HEX)", fill=TXT_MUTED, font=fonts.get(16, bold=True))
    for i_p, sw in enumerate(pal6):
        sx = sw_x0 + i_p * 124
        sy = hy0 + 48
        draw.rounded_rectangle([sx, sy, sx + 110, sy + 116], radius=12, fill=hex_to_rgb(sw["hex"]), outline=(255, 255, 255), width=2)
        draw.text((sx + 12, sy + 126), sw["hex"], fill=TXT_WHITE, font=fonts.get(17, bold=True))
        draw.text((sx + 26, sy + 150), f"{sw['share_pct']}%", fill=TXT_MUTED, font=fonts.get(15))

    # =========================================================================
    # 2. QUATRE CARTES STRATÉGIQUES (HOOK / UNIVERS & ADN / FONTS & GRAPHISME / SCRIPT) (y=302..668)
    # =========================================================================
    cy0, cy1 = 302, 672
    gap_c = 24
    cw = (W - 2 * M - 3 * gap_c) // 4

    cards_spec = [
        (
            "1. HOOK VISUEL & VERBAL (0.0s - 3.0s)",
            ACCENT_GOLD,
            [
                ("Archétype Hook", hk["hook_archetype"]),
                ("Mise en scène 0-3s", vlm.get("hook_visual_verdict") or hk["visual_hook_0_3s"]),
                ("Texte Écran (OCR)", hk["on_screen_hook_text"] or "Aucun texte brûlé sur l'ouverture"),
                ("Accroche Parlée", hk["verbal_hook_0_3s"] or "(Ouverture visuelle / sonore pure sans voix)"),
            ],
        ),
        (
            "2. ADN CRÉATEUR, UNIVERS & DIRECTION ARTISTIQUE",
            ACCENT_PURPLE,
            [
                ("Univers & Posture", vlm.get("universe_and_adn") or creator_dna.get("universe_archetype", "—")),
                ("Grammaire des Plans", creator_dna.get("dominant_shot_grammar", "—")),
                ("Ambiance & Lumière", f"{grad['mood']} · {grad['color_harmony']}"),
            ],
        ),
        (
            "3. STYLE GRAPHIQUE, FONTS & INCRUSTATIONS",
            ACCENT_CYAN,
            [
                ("Diagnostic Graphique", vlm.get("graphic_style_and_fonts") or typo["estimated_font_style"]),
                ("Police & Effets", f"{typo['estimated_font_style']} · {typo['effects']}"),
                ("Placement & Casse", f"{typo['dominant_zone']} · {typo['dominant_casing']} ({typo['presence']})"),
            ],
        ),
        (
            "4. SCRIPT, RÉTENTION & FORMULE RÉPLICABLE",
            ACCENT_GREEN,
            [
                ("Mécanique Rétention", vlm.get("script_and_retention") or f"Script en {scr['word_count']} mots ({scr['wpm']} wpm)"),
                ("Recette Réplicable", vlm.get("replication_recipe") or creator_dna.get("replicable_blueprint", "—")),
                ("Description / Tags", f"{scr['hashtags_count']} hashtags · {(scr.get('caption_text') or 'Pas de légende')[:110]}"),
            ],
        ),
    ]

    for idx_c, (c_title, c_col, rows_kv) in enumerate(cards_spec):
        cx0 = M + idx_c * (cw + gap_c)
        draw.rounded_rectangle([cx0, cy0, cx0 + cw, cy1], radius=16, fill=BG_CARD, outline=c_col, width=2)
        draw.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + 44], radius=16, fill=BG_CARD_ALT)
        draw.text((cx0 + 18, cy0 + 11), c_title, fill=c_col, font=fonts.get(18, bold=True))

        ry = cy0 + 58
        for k_lbl, v_txt in rows_kv:
            if ry > cy1 - 36:
                break
            draw.text((cx0 + 18, ry), f"▸ {k_lbl} :", fill=TXT_WHITE, font=fonts.get(16, bold=True))
            ry += 22
            max_l = 3 if len(rows_kv) <= 3 else 2
            ry = draw_wrapped(draw, cx0 + 26, ry, str(v_txt), fonts, size=15, max_w=cw - 44, color=TXT_LIGHT, max_lines=max_l, line_gap=4)
            ry += 8

    # =========================================================================
    # 3. GRILLE STORYBOARD DE 8 GRANDES CARTES FORENSIQUES (2 LIGNES x 4 CARTES) (y=700..2510)
    # =========================================================================
    sy0 = 700
    shot_gap_x = 24
    shot_gap_y = 28
    scard_w = (W - 2 * M - 3 * shot_gap_x) // 4   # ~730 px
    scard_h = 885                                  # 2 lignes -> 1798 px

    shots = analysis["key_shots"][:8]
    for idx_s, sh in enumerate(shots):
        r_i, c_i = divmod(idx_s, 4)
        sx0 = M + c_i * (scard_w + shot_gap_x)
        sy_top = sy0 + r_i * (scard_h + shot_gap_y)
        is_hk = bool(sh["is_hook_window"])
        b_col = ACCENT_GOLD if is_hk else BORDER_MUTED

        draw.rounded_rectangle([sx0, sy_top, sx0 + scard_w, sy_top + scard_h], radius=16, fill=BG_CARD, outline=b_col, width=3 if is_hk else 2)

        # Bandeau titre du plan (hauteur 48 px)
        draw.rounded_rectangle([sx0 + 2, sy_top + 2, sx0 + scard_w - 2, sy_top + 48], radius=14, fill=BG_CARD_ALT)
        kind_lbl = "JALON" if sh.get("is_subbeat") else "PLAN"
        hdr_txt = (
            f"{'★ HOOK · ' if is_hk else ''}{kind_lbl} #{sh['panel_rank']}  "
            f"[{sh['start_s']:.1f}s -> {sh['end_s']:.1f}s]  ·  {sh['shot_scale']}"
        )
        draw.text((sx0 + 16, sy_top + 13), hdr_txt, fill=ACCENT_GOLD if is_hk else TXT_WHITE, font=fonts.get(18, bold=True))

        # Colonne Gauche : Frame 9:16 Haute Définition Annotée (324 x 576 px)
        fx0, fy0 = sx0 + 16, sy_top + 62
        frame_pil = annotate_shot_frame_pil(sh, fonts, target_w=324, target_h=576)
        board.paste(frame_pil, (fx0, fy0))
        draw.rectangle([fx0 - 1, fy0 - 1, fx0 + 325, fy0 + 577], outline=b_col, width=2)

        # Colonne Droite : Fiche Cinématographique, VLM & OCR du Plan (x = fx0 + 340, w = scard_w - 372)
        rx0 = fx0 + 340
        rw = scard_w - 372
        ry = fy0 + 2

        specs_shot = [
            ("Angle & Visage", f"{sh['camera_angle']} · Visage {sh['face_area_pct']}%", ACCENT_CYAN),
            ("Mouvement Cam", sh["camera_motion"], TXT_WHITE),
            ("Optique / Bokeh", sh["depth_of_field"], TXT_LIGHT),
            ("Composition", sh["composition_rule"], TXT_LIGHT),
        ]
        for k_s, v_s, col_v in specs_shot:
            draw.text((rx0, ry), f"{k_s} :", fill=TXT_MUTED, font=fonts.get(14, bold=True))
            ry += 18
            ry = draw_wrapped(draw, rx0, ry, v_s, fonts, size=15, max_w=rw, color=col_v, bold=True, max_lines=2, line_gap=3)
            ry += 7

        # Description Visuelle IA (Qwen2.5-VL)
        draw.line([(rx0, ry + 2), (rx0 + rw, ry + 2)], fill=BORDER_MUTED, width=1)
        ry += 10
        draw.text((rx0, ry), "ANALYSE VISUELLE DE LA FRAME :", fill=ACCENT_PURPLE, font=fonts.get(14, bold=True))
        ry += 20
        ry = draw_wrapped(
            draw, rx0, ry,
            sh.get("vlm_visual_description") or "—",
            fonts, size=15, max_w=rw, color=TXT_WHITE, max_lines=6, line_gap=4,
        )
        ry += 8

        # Textes OCR [T1], [T2] avec pastilles couleurs Texte / Fond
        draw.line([(rx0, ry + 2), (rx0 + rw, ry + 2)], fill=BORDER_MUTED, width=1)
        ry += 10
        draw.text((rx0, ry), "TEXTES INCRUSTÉS DÉTECTÉS (OCR) :", fill=ACCENT_CYAN, font=fonts.get(14, bold=True))
        ry += 20
        if not sh.get("ocr_texts"):
            draw.text((rx0, ry), "Aucun texte brûlé sur cette frame", fill=TXT_MUTED, font=fonts.get(14))
        else:
            for ti, o in enumerate(sh["ocr_texts"][:3], start=1):
                if ry > fy0 + 558:
                    break
                # Pastille couleur texte et fond
                draw.rectangle([rx0, ry + 3, rx0 + 14, ry + 17], fill=hex_to_rgb(o["fg_hex"]), outline=(255, 255, 255))
                draw.rectangle([rx0 + 17, ry + 3, rx0 + 31, ry + 17], fill=hex_to_rgb(o["bg_hex"]), outline=(255, 255, 255))
                ry = draw_wrapped(
                    draw, rx0 + 38, ry,
                    f"[T{ti}] « {o['text']} » ({o['font_weight']}, {o['fg_hex']}/{o['bg_hex']})",
                    fonts, size=14, max_w=rw - 40, color=TXT_LIGHT, max_lines=2, line_gap=3,
                )
                ry += 4

        # Bas de la carte (pleine largeur scard_w - 32, hauteur ~215 px) : Paroles exactes alignées + Légende Réticule
        by0 = fy0 + 590
        by1 = sy_top + scard_h - 14
        draw.rounded_rectangle([sx0 + 14, by0, sx0 + scard_w - 14, by1], radius=12, fill=BG_SUBBOX, outline=BORDER_MUTED, width=1)
        pal_inline = " · ".join(p["hex"] for p in sh.get("local_palette", [])[:4])
        draw.text(
            (sx0 + 24, by0 + 10),
            f"VOIX / SCRIPT ALIGNÉ [{sh['start_s']:.1f}s-{sh['end_s']:.1f}s]   ·   Palette : {pal_inline}",
            fill=ACCENT_GREEN, font=fonts.get(14, bold=True),
        )
        spoken_txt = sh.get("spoken_excerpt") or "(Séquence musicale / visuelle sans paroles prononcées sur cet intervalle)"
        draw_wrapped(
            draw, sx0 + 26, by0 + 36,
            f"« {spoken_txt} »" if sh.get("spoken_excerpt") else spoken_txt,
            fonts, size=16, max_w=scard_w - 56,
            color=TXT_WHITE if sh.get("spoken_excerpt") else TXT_MUTED,
            max_lines=6, line_gap=5,
        )

    # =========================================================================
    # 4. DOUBLE TIMELINE MULTIMODALE SYNCHRONISÉE (y=2536..2904)
    # =========================================================================
    ty0 = 2536
    draw.rounded_rectangle([M, ty0, W - M, H - 32], radius=16, fill=BG_CARD, outline=BORDER_MUTED, width=2)
    draw.text(
        (M + 24, ty0 + 14),
        "COURBE MULTIMODALE SYNCHRONISÉE  —  ÉNERGIE AUDIO / VOIX (CYAN)  ×  DYNAMIQUE VISUELLE FRAME-PAR-FRAME (AMBRE)  ×  COUPES CAMÉRA (ROUGE)  ·  Légende Frame : ⊕ Point Focal | Vert=Visage | Cyan=OCR",
        fill=TXT_WHITE, font=fonts.get(18, bold=True),
    )
    tl_img = render_timeline_strip(analysis, width_px=W - 2 * M - 24, height_px=305)
    board.paste(tl_img, (M + 12, ty0 + 48))

    board.save(out_png, format="PNG", optimize=True)
    return out_png

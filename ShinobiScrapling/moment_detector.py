#!/usr/bin/env python3
"""
moment_detector.py — Détecteur Multimodal des Meilleurs Moments & Découpeur Automatique FFmpeg
pour épisodes complets (24 min) ou bandes d'animation Naruto / Shippuden / Boruto.

Signaux analysés seconde par seconde :
  1. Mouvement Visuel & Intensité Sakuga (flux inter-trames 160x90 @ 8 fps via FFmpeg -> NumPy)
  2. Densité de Coupes Caméra / Changements de Plans (détection exacte des shot boundaries)
  3. Énergie Audio RMS + Dynamique Transitoire (PCM 8 kHz mono via FFmpeg -> NumPy)
  4. Intensité Narrative & Mots-clés Shinobi via sous-titres (.srt / .vtt / .ass optionnels)

Découpage automatique :
  - Exclusion intelligente de l'Opening (0:00-1:30) et de l'Ending/Preview sur les épisodes complets (>15 min)
  - Non-Maximum Suppression (NMS) + recalage précis sur les coupes caméra
  - Export MP4 16:9 HD + Export optionnel 9:16 Vertical (Reels / TikTok / Shorts) + Graphique PNG de timeline
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from episode_fetcher import resolve_ffmpeg_bin

SHINOBI_ICONIC_KEYWORDS = {
    "rasengan", "chidori", "sharingan", "mangekyo", "rinnegan", "susanoo",
    "amaterasu", "tsukuyomi", "kamui", "shinra tensei", "chibaku tensei",
    "kurama", "kyuubi", "nine tails", "sage mode", "ermite", "hokage",
    "baryon", "karma", "momoshiki", "isshiki", "jigen", "kawaki",
    "madara", "obito", "pain", "itachi", "jiraiya", "minato", "hashirama",
    "naruto", "sasuke", "kakashi", "gaara", "eight gates", "hachimon",
}


@dataclass
class HighlightMoment:
    rank: int
    start_s: float
    end_s: float
    duration_s: float
    peak_s: float
    climax_score: float
    visual_motion_score: float
    cut_density_score: float
    audio_energy_score: float
    subtitle_score: float
    clip_16x9_path: Optional[str] = None
    clip_9x16_path: Optional[str] = None


def probe_duration_seconds(video_path: Path) -> float:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [ffmpeg, "-i", str(video_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not m:
        raise RuntimeError(f"Impossible de lire la durée vidéo de {video_path}")
    h, mn, sc = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600.0 + mn * 60.0 + sc


def _zscore_01(arr: np.ndarray) -> np.ndarray:
    if arr.size == 0:
        return arr
    std = float(np.std(arr))
    if std < 1e-8:
        return np.zeros_like(arr, dtype=np.float32)
    z = (arr - float(np.mean(arr))) / std
    # Sigmoïde douce ramenant [-2, +3] sur [0, 1]
    return (1.0 / (1.0 + np.exp(-0.9 * z))).astype(np.float32)


def extract_visual_signals(
    video_path: Path, n_secs: int, fps_sample: int = 8
) -> Tuple[np.ndarray, np.ndarray, List[float]]:
    """
    Décode la vidéo en miniature 160x90 niveaux de gris @ 8 fps vers NumPy :
      - motion_per_sec : mouvement moyen inter-images par seconde (Sakuga / combats)
      - cuts_per_sec   : densité de changements de plans par seconde
      - cut_timestamps : liste exacte des timestamps de coupes caméra (précision 0.125s)
    """
    ffmpeg = resolve_ffmpeg_bin()
    w, h = 160, 90
    cmd = [
        ffmpeg, "-v", "error",
        "-i", str(video_path),
        "-vf", f"fps={fps_sample},scale={w}:{h}",
        "-f", "rawvideo",
        "-pix_fmt", "gray",
        "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    frame_bytes = w * h
    total_frames = len(proc.stdout) // frame_bytes
    if total_frames < 2:
        return np.zeros(n_secs, dtype=np.float32), np.zeros(n_secs, dtype=np.float32), []

    frames = np.frombuffer(proc.stdout[: total_frames * frame_bytes], dtype=np.uint8).reshape(
        (total_frames, h, w)
    )
    diffs = np.mean(np.abs(frames[1:].astype(np.int16) - frames[:-1].astype(np.int16)), axis=(1, 2)).astype(np.float32)

    # Détection des coupes franches : saut brusque > médiane locale * 2.8 et > 18.0
    med = float(np.median(diffs)) if diffs.size else 0.0
    cut_thresh = max(18.0, med * 2.8)
    cut_indices = np.where(diffs >= cut_thresh)[0] + 1
    cut_timestamps = [round(float(idx) / fps_sample, 3) for idx in cut_indices]

    motion_per_sec = np.zeros(n_secs, dtype=np.float32)
    cuts_per_sec = np.zeros(n_secs, dtype=np.float32)

    for sec in range(n_secs):
        i0 = sec * fps_sample
        i1 = min(diffs.size, (sec + 1) * fps_sample)
        if i1 > i0:
            # On plafonne les sauts de coupe pure pour mesurer le vrai mouvement intra-plan
            clipped = np.minimum(diffs[i0:i1], cut_thresh)
            motion_per_sec[sec] = float(np.mean(clipped))
            cuts_per_sec[sec] = float(np.sum(diffs[i0:i1] >= cut_thresh))

    # Lissage léger (fenêtre 3s) sur la densité de coupes
    kernel = np.array([0.25, 0.5, 0.25], dtype=np.float32)
    cuts_smooth = np.convolve(cuts_per_sec, kernel, mode="same")
    return motion_per_sec, cuts_smooth, cut_timestamps


def extract_audio_signals(video_path: Path, n_secs: int, sr: int = 8000) -> Tuple[np.ndarray, bool]:
    """
    Extrait l'énergie acoustique RMS + flux transitoire (impacts, explosions, OST) à 8 kHz mono.
    Retourne (audio_energy_per_sec, has_meaningful_audio).
    """
    ffmpeg = resolve_ffmpeg_bin()
    cmd = [
        ffmpeg, "-v", "error",
        "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", str(sr),
        "-f", "s16le",
        "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0 or len(proc.stdout) < sr * 2:
        return np.zeros(n_secs, dtype=np.float32), False

    pcm = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    rms_sec = np.zeros(n_secs, dtype=np.float32)
    for sec in range(n_secs):
        s0 = sec * sr
        s1 = min(pcm.size, (sec + 1) * sr)
        if s1 > s0:
            chunk = pcm[s0:s1]
            rms_sec[sec] = float(np.sqrt(np.mean(chunk * chunk)))

    max_rms = float(np.max(rms_sec)) if rms_sec.size else 0.0
    if max_rms < 1e-4:
        return np.zeros(n_secs, dtype=np.float32), False

    # Combinaison RMS (volume OST/voix) + dérivée positive (impacts soudains)
    flux = np.maximum(0.0, np.diff(rms_sec, prepend=rms_sec[0]))
    combined = 0.72 * _zscore_01(rms_sec) + 0.28 * _zscore_01(flux)
    return combined.astype(np.float32), True


def parse_subtitle_excitement(sub_path: Optional[Path], n_secs: int) -> np.ndarray:
    """Analyse un fichier .srt / .vtt / .ass pour pondérer les répliques intenses et techniques Shinobi."""
    scores = np.zeros(n_secs, dtype=np.float32)
    if sub_path is None or not sub_path.exists():
        return scores

    txt = sub_path.read_text(encoding="utf-8", errors="ignore")
    pattern = re.compile(
        r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{2,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{2,3})\s*\n(.*?)(?=\n\n|\Z)",
        re.DOTALL,
    )
    for m in pattern.finditer(txt):
        t0 = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        t1 = int(m.group(5)) * 3600 + int(m.group(6)) * 60 + int(m.group(7))
        line = re.sub(r"<[^>]+>|\{[^}]+\}", "", m.group(9)).strip().lower()
        if not line:
            continue
        val = 0.25
        val += min(0.45, line.count("!") * 0.18)
        for kw in SHINOBI_ICONIC_KEYWORDS:
            if kw in line:
                val += 0.45
        for s in range(max(0, t0), min(n_secs, t1 + 1)):
            scores[s] = max(scores[s], min(1.0, val))
    return scores


def _snap_to_cut(target_s: float, cuts: List[float], max_shift: float = 2.0) -> float:
    if not cuts:
        return round(target_s, 2)
    nearest = min(cuts, key=lambda c: abs(c - target_s))
    if abs(nearest - target_s) <= max_shift:
        return round(nearest, 2)
    return round(target_s, 2)


def detect_best_moments(
    video_path: Path,
    subtitle_path: Optional[Path] = None,
    top_k: int = 3,
    clip_duration_s: Optional[float] = None,
    skip_op_ed_on_full_episode: bool = True,
) -> Dict[str, Any]:
    """
    Analyse une vidéo complète (épisode de 24 min ou compilation) et retourne les Top K meilleurs moments
    ainsi que les courbes temporelles complètes.
    """
    duration = probe_duration_seconds(video_path)
    n_secs = max(3, int(duration))

    # Ajustement intelligent de la durée d'extrait selon la durée source
    if clip_duration_s is None:
        if duration >= 900:       # Épisode complet (>= 15 min) -> extraits de 30s
            clip_len = 30.0
        elif duration >= 180:     # Séquence longue (3-15 min) -> extraits de 20s
            clip_len = 20.0
        else:                     # Séquence courte (< 3 min) -> extraits de 10s à 14s
            clip_len = max(5.0, min(14.0, round(duration * 0.28, 1)))
    else:
        clip_len = min(clip_duration_s, max(4.0, duration * 0.6))

    motion_raw, cuts_raw, cut_ts = extract_visual_signals(video_path, n_secs)
    motion_norm = _zscore_01(motion_raw)
    cuts_norm = _zscore_01(cuts_raw)

    audio_norm, has_audio = extract_audio_signals(video_path, n_secs)
    sub_norm = parse_subtitle_excitement(subtitle_path, n_secs)
    has_subs = bool(np.max(sub_norm) > 0)

    # Pondération adaptative selon la présence d'audio et de sous-titres
    if has_audio and has_subs:
        curve = 0.38 * motion_norm + 0.22 * cuts_norm + 0.28 * audio_norm + 0.12 * sub_norm
    elif has_audio:
        curve = 0.44 * motion_norm + 0.24 * cuts_norm + 0.32 * audio_norm
    else:
        curve = 0.62 * motion_norm + 0.38 * cuts_norm

    # Masque OP / ED automatique pour les vrais épisodes complets (>= 15 minutes)
    valid_mask = np.ones(n_secs, dtype=np.float32)
    if skip_op_ed_on_full_episode and duration >= 900:
        valid_mask[:90] = 0.15
        if n_secs > 150:
            valid_mask[max(0, n_secs - 105) :] = 0.15

    weighted_curve = curve * valid_mask

    # Fenêtre glissante de largeur clip_len pour trouver les segments maximisant l'intensité
    win = max(2, int(round(clip_len)))
    if win >= n_secs:
        moments = [
            HighlightMoment(
                rank=1,
                start_s=0.0,
                end_s=round(duration, 2),
                duration_s=round(duration, 2),
                peak_s=round(float(np.argmax(weighted_curve)), 2),
                climax_score=round(float(np.mean(curve)) * 100.0, 2),
                visual_motion_score=round(float(np.mean(motion_norm)) * 100.0, 2),
                cut_density_score=round(float(np.mean(cuts_norm)) * 100.0, 2),
                audio_energy_score=round(float(np.mean(audio_norm)) * 100.0, 2),
                subtitle_score=round(float(np.mean(sub_norm)) * 100.0, 2),
            )
        ]
    else:
        box = np.ones(win, dtype=np.float32) / float(win)
        window_scores = np.convolve(weighted_curve, box, mode="valid")
        work_scores = window_scores.copy()
        moments = []
        min_gap = max(3, int(round(clip_len * 0.85)))

        for rnk in range(1, top_k + 1):
            best_idx = int(np.argmax(work_scores))
            if work_scores[best_idx] <= 0.01:
                break
            raw_start = float(best_idx)
            raw_end = min(duration, raw_start + clip_len)

            # Recalage propre sur les coupes caméra les plus proches
            snapped_start = max(0.0, _snap_to_cut(raw_start, cut_ts, max_shift=1.8))
            snapped_end = min(duration, _snap_to_cut(raw_end, cut_ts, max_shift=1.8))
            if snapped_end - snapped_start < max(3.5, clip_len * 0.6):
                snapped_start, snapped_end = raw_start, raw_end

            s_i = int(snapped_start)
            e_i = max(s_i + 1, min(n_secs, int(round(snapped_end))))
            peak_local = s_i + int(np.argmax(curve[s_i:e_i]))

            moments.append(
                HighlightMoment(
                    rank=rnk,
                    start_s=round(snapped_start, 2),
                    end_s=round(snapped_end, 2),
                    duration_s=round(snapped_end - snapped_start, 2),
                    peak_s=float(peak_local),
                    climax_score=round(float(np.mean(curve[s_i:e_i])) * 100.0, 2),
                    visual_motion_score=round(float(np.mean(motion_norm[s_i:e_i])) * 100.0, 2),
                    cut_density_score=round(float(np.mean(cuts_norm[s_i:e_i])) * 100.0, 2),
                    audio_energy_score=round(float(np.mean(audio_norm[s_i:e_i])) * 100.0, 2),
                    subtitle_score=round(float(np.mean(sub_norm[s_i:e_i])) * 100.0, 2),
                )
            )
            # Non-Maximum Suppression (NMS) autour du moment sélectionné
            sup_0 = max(0, best_idx - min_gap)
            sup_1 = min(work_scores.size, best_idx + min_gap)
            work_scores[sup_0:sup_1] = -1.0

    return {
        "video_path": str(video_path),
        "duration_s": round(duration, 2),
        "has_audio": has_audio,
        "scene_cuts_detected": len(cut_ts),
        "moments": moments,
        "curves": {
            "combined": curve.tolist(),
            "motion": motion_norm.tolist(),
            "cuts": cuts_norm.tolist(),
            "audio": audio_norm.tolist(),
        },
    }


def slice_moments_and_plot(
    analysis: Dict[str, Any],
    out_dir: Path,
    prefix: str,
    export_vertical_9x16: bool = True,
) -> Dict[str, Any]:
    """
    Découpe chaque HighlightMoment en MP4 16:9 HD (+ version optionnelle 9:16 Verticale Reels/TikTok)
    et génère le graphique PNG de la timeline d'intensité.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = resolve_ffmpeg_bin()
    src_video = Path(analysis["video_path"])
    moments: List[HighlightMoment] = analysis["moments"]

    for m in moments:
        out_16x9 = out_dir / f"{prefix}_moment{m.rank:02d}_16x9_score{int(round(m.climax_score))}.mp4"
        cmd_16x9 = [
            ffmpeg, "-y", "-v", "error",
            "-ss", f"{m.start_s:.2f}",
            "-to", f"{m.end_s:.2f}",
            "-i", str(src_video),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart",
            str(out_16x9),
        ]
        subprocess.run(cmd_16x9, check=True)
        m.clip_16x9_path = str(out_16x9)

        if export_vertical_9x16:
            out_9x16 = out_dir / f"{prefix}_moment{m.rank:02d}_9x16_vertical.mp4"
            # Recadrage vertical centré 9:16 (720x1280) prêt pour Reels / Shorts / TikTok
            vf_9x16 = "scale=-2:1280,crop=720:1280:(in_w-720)/2:0,setsar=1"
            cmd_9x16 = [
                ffmpeg, "-y", "-v", "error",
                "-ss", f"{m.start_s:.2f}",
                "-to", f"{m.end_s:.2f}",
                "-i", str(src_video),
                "-vf", vf_9x16,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart",
                str(out_9x16),
            ]
            subprocess.run(cmd_9x16, check=True)
            m.clip_9x16_path = str(out_9x16)

    # Génération du graphique d'intensité temporelle si matplotlib est installé
    plot_path: Optional[Path] = None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        curves = analysis["curves"]
        t = np.arange(len(curves["combined"]))
        fig, ax = plt.subplots(figsize=(11, 3.8), dpi=140)
        ax.plot(t, curves["motion"], label="Mouvement Sakuga", alpha=0.55, linewidth=1.1, color="#f59e0b")
        ax.plot(t, curves["cuts"], label="Densité de coupes", alpha=0.55, linewidth=1.1, color="#10b981")
        if analysis["has_audio"]:
            ax.plot(t, curves["audio"], label="Énergie Audio / OST", alpha=0.55, linewidth=1.1, color="#3b82f6")
        ax.plot(t, curves["combined"], label="Score Climax Combiné", linewidth=2.0, color="#ef4444")

        for m in moments:
            ax.axvspan(m.start_s, m.end_s, color="#ef4444", alpha=0.22, label=f"Moment #{m.rank} ({m.start_s:.1f}s-{m.end_s:.1f}s)")

        ax.set_title(f"Détection Multimodale des Meilleurs Moments — {prefix}")
        ax.set_xlabel("Temps (secondes)")
        ax.set_ylabel("Intensité normalisée [0 - 1]")
        ax.set_ylim(0, 1.05)
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper right", fontsize=8, ncol=2)
        fig.tight_layout()
        plot_path = out_dir / f"{prefix}_timeline_peaks.png"
        fig.savefig(plot_path)
        plt.close(fig)
    except Exception:
        pass

    report = {
        "prefix": prefix,
        "source_video": str(src_video),
        "duration_s": analysis["duration_s"],
        "has_audio": analysis["has_audio"],
        "scene_cuts_detected": analysis["scene_cuts_detected"],
        "timeline_plot": str(plot_path) if plot_path else None,
        "highlights": [asdict(m) for m in moments],
    }
    (out_dir / f"{prefix}_highlights.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report

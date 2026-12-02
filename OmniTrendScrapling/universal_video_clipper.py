#!/usr/bin/env python3
"""
universal_video_clipper.py — Extracteur Vidéo Universel Multi-Sources & Découpeur Multimodal FFmpeg
pour Scènes Virales de Films Connus/Récents, Séries Anime Tendances et Créateurs Viraux.

Connecteurs intégrés :
  1. fetch_imdb_hd_stream       : Télécharge en 1080p/720p MP4 direct depuis IMDb Studio Streams (FetcherSession)
  2. fetch_sakuga_series_reel   : Télécharge & assemble en 720p les séquences clés d'une série anime découverte
  3. fetch_ytdlp_viral_section  : Télécharge une vidéo créateur/scène (ou uniquement la fenêtre virale 'Most Replayed')
  4. fetch_stealth_hls_or_mp4   : Sniffer navigateur furtif (.m3u8 HLS / .mp4) via StealthySession + FFmpeg
  5. detect_and_slice_viral     : Analyse seconde par seconde (Mouvement + Coupes caméra + Audio Cinéma/OST RMS + Sous-titres)
                                  et découpe automatiquement en 16:9 Cinema HD + 9:16 Vertical (Reels/TikTok/Shorts)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scrapling.fetchers import FetcherSession, StealthySession


def resolve_ffmpeg_bin() -> str:
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise RuntimeError(
            "FFmpeg introuvable. Installez 'ffmpeg' (apt-get install -y ffmpeg) ou 'pip install imageio-ffmpeg'."
        )


class _ThreadedStealthRunner:
    """Exécute StealthySession sur un thread dédié (100 % compatible boucle asyncio Jupyter / Kaggle)."""

    def __init__(self, **kwargs: Any) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="omnitrend-stealth")
        self._cm = StealthySession(**kwargs)
        self._sess = self._pool.submit(self._cm.__enter__).result()

    def fetch(self, *args: Any, **kwargs: Any) -> Any:
        return self._pool.submit(self._sess.fetch, *args, **kwargs).result()

    def close(self) -> None:
        try:
            self._pool.submit(self._cm.__exit__, None, None, None).result(timeout=20)
        finally:
            self._pool.shutdown(wait=True)


@dataclass
class ViralClipSegment:
    rank: int
    start_s: float
    end_s: float
    duration_s: float
    peak_s: float
    climax_score: float
    visual_motion_score: float
    cut_density_score: float
    audio_energy_score: float
    clip_16x9_path: Optional[str] = None
    clip_9x16_path: Optional[str] = None


class UniversalVideoExtractor:
    def __init__(self, cf_profile_dir: str = "/tmp/omnitrend_cf_profile", headless: bool = True) -> None:
        self.cf_profile_dir = cf_profile_dir
        self.headless = headless
        self._stealth: Optional[_ThreadedStealthRunner] = None

    def close(self) -> None:
        if self._stealth is not None:
            self._stealth.close()
            self._stealth = None

    def __enter__(self) -> "UniversalVideoExtractor":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def _get_stealth(self) -> _ThreadedStealthRunner:
        if self._stealth is None:
            is_root = hasattr(os, "geteuid") and os.geteuid() == 0
            extra_flags = ["--no-sandbox", "--disable-setuid-sandbox"] if is_root else None
            self._stealth = _ThreadedStealthRunner(
                headless=self.headless,
                solve_cloudflare=True,
                block_ads=True,
                user_data_dir=self.cf_profile_dir,
                extra_flags=extra_flags,
                timeout=120000,
            )
        return self._stealth

    def fetch_direct_mp4(self, url: str, out_path: Path, referer: str = "https://www.imdb.com/") -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists() and out_path.stat().st_size > 4096:
            return out_path
        headers = {"Referer": referer} if referer else {}
        with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=120) as sess:
            resp = sess.get(url, headers=headers)
            if resp.status in (429, 500, 502, 503, 504):
                time.sleep(2.0)
                resp = sess.get(url, headers=headers)
            if resp.status != 200:
                raise RuntimeError(f"Échec HTTP {resp.status} sur {url[:80]}")
            tmp = out_path.with_suffix(out_path.suffix + ".part")
            tmp.write_bytes(resp.body)
            tmp.replace(out_path)
        return out_path

    def fetch_sakuga_series_reel(
        self,
        series_key: str,
        sakuga_catalog: List[Dict[str, Any]],
        out_dir: Path,
        max_clips: int = 5,
    ) -> Optional[Path]:
        raw_dir = out_dir / series_key / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        matches = [
            p for p in sakuga_catalog
            if p.get("series_key") == series_key and str(p.get("file_url") or "").endswith(".mp4")
        ]
        matches.sort(key=lambda x: int(x.get("score") or 0), reverse=True)
        downloaded: List[Path] = []
        for idx, p in enumerate(matches[:max_clips], start=1):
            dest = raw_dir / f"{idx:02d}_post{p['post_id']}.mp4"
            try:
                self.fetch_direct_mp4(p["file_url"], dest, referer="https://www.sakugabooru.com/")
                downloaded.append(dest)
            except Exception as exc:
                print(f"    [!] Échec Sakuga {p.get('post_id')} : {exc}")

        if not downloaded:
            return None

        ffmpeg = resolve_ffmpeg_bin()
        norm_clips: List[Path] = []
        for idx, src in enumerate(downloaded, start=1):
            np_out = raw_dir / f"_norm_{idx:02d}.mp4"
            probe = subprocess.run([ffmpeg, "-i", str(src)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            has_audio = "Audio:" in (probe.stderr or "")
            vf = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24"
            if has_audio:
                cmd = [
                    ffmpeg, "-y", "-i", str(src), "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                    "-c:a", "aac", "-ar", "44100", "-ac", "2", str(np_out),
                ]
            else:
                cmd = [
                    ffmpeg, "-y", "-i", str(src),
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-shortest", "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                    "-c:a", "aac", "-ar", "44100", "-ac", "2", str(np_out),
                ]
            if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE).returncode == 0 and np_out.exists():
                norm_clips.append(np_out)

        if not norm_clips:
            return None
        concat_txt = raw_dir / "_concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in norm_clips) + "\n", encoding="utf-8")
        comp = out_dir / series_key / f"{series_key}_composite.mp4"
        subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(comp)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        return comp

    def fetch_ytdlp_viral_section(
        self,
        url: str,
        out_path: Path,
        start_s: Optional[float] = None,
        end_s: Optional[float] = None,
        max_height: int = 720,
    ) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ytdlp = shutil.which("yt-dlp")
        if not ytdlp:
            raise RuntimeError("yt-dlp non installé ('pip install yt-dlp').")
        ffmpeg = resolve_ffmpeg_bin()
        cmd = [
            ytdlp, "--no-playlist", "--ffmpeg-location", ffmpeg,
            "-f", f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={max_height}][ext=mp4]/best",
            "--merge-output-format", "mp4",
        ]
        if start_s is not None and end_s is not None and end_s > start_s:
            cmd.extend(["--download-sections", f"*{start_s:.2f}-{end_s:.2f}"])
        cmd.extend(["-o", str(out_path), url])
        subprocess.run(cmd, check=True)
        return out_path

    def fetch_stealth_hls_or_mp4(self, page_url: str, out_path: Path) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        stealth = self._get_stealth()

        def sniff_action(page) -> None:
            page.wait_for_timeout(3500)
            page.evaluate(
                """() => {
                    const urls = new Set();
                    document.querySelectorAll('video, video source').forEach(el => {
                        if (el.src) urls.add(el.src);
                        if (el.currentSrc) urls.add(el.currentSrc);
                    });
                    performance.getEntriesByType('resource').forEach(r => {
                        if (/\\.(m3u8|mp4)(\\?|$)/i.test(r.name)) urls.add(r.name);
                    });
                    const s = document.createElement('script');
                    s.id = 'omnitrend-streams';
                    s.type = 'application/json';
                    s.textContent = JSON.stringify(Array.from(urls));
                    document.body.appendChild(s);
                }"""
            )

        resp = stealth.fetch(page_url, page_action=sniff_action)
        raw = resp.css("#omnitrend-streams::text").get()
        cands = json.loads(raw) if raw else []
        mp4s = [u for u in cands if ".mp4" in u.lower()]
        m3u8s = [u for u in cands if ".m3u8" in u.lower()]
        if mp4s:
            return self.fetch_direct_mp4(mp4s[0], out_path, referer=page_url)
        if m3u8s:
            ffmpeg = resolve_ffmpeg_bin()
            subprocess.run(
                [ffmpeg, "-y", "-headers", f"Referer: {page_url}\r\n", "-i", m3u8s[0], "-c", "copy", "-bsf:a", "aac_adtstoasc", str(out_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            return out_path
        raise RuntimeError(f"Aucun flux .mp4/.m3u8 trouvé sur {page_url}")


def _probe_duration(video_path: Path) -> float:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run([ffmpeg, "-i", str(video_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not m:
        raise RuntimeError(f"Durée illisible pour {video_path}")
    return int(m.group(1)) * 3600.0 + int(m.group(2)) * 60.0 + float(m.group(3))


def _z01(arr: np.ndarray) -> np.ndarray:
    if arr.size == 0:
        return arr
    std = float(np.std(arr))
    if std < 1e-8:
        return np.zeros_like(arr, dtype=np.float32)
    z = (arr - float(np.mean(arr))) / std
    return (1.0 / (1.0 + np.exp(-0.9 * z))).astype(np.float32)


def detect_and_slice_viral(
    video_path: Path,
    out_dir: Path,
    prefix: str,
    top_k: int = 2,
    clip_duration_s: Optional[float] = None,
    export_vertical_9x16: bool = True,
) -> Dict[str, Any]:
    """
    Analyse seconde par seconde une scène de film 1080p, un épisode ou une bande d'animation
    (Mouvement + Densité de plans + Audio Cinéma/OST RMS) et découpe en 16:9 HD + 9:16 Vertical.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = resolve_ffmpeg_bin()
    duration = _probe_duration(video_path)
    n_secs = max(3, int(duration))

    if clip_duration_s is None:
        if duration >= 900:
            clip_len = 30.0
        elif duration >= 140:
            clip_len = 18.0
        else:
            clip_len = max(6.0, min(14.0, round(duration * 0.30, 1)))
    else:
        clip_len = min(clip_duration_s, max(4.0, duration * 0.6))

    # 1. Signaux visuels @ 8 fps (160x90 gray)
    w, h, fps_s = 160, 90, 8
    p_vis = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(video_path), "-vf", f"fps={fps_s},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    )
    f_bytes = w * h
    tot_f = len(p_vis.stdout) // f_bytes
    frames = np.frombuffer(p_vis.stdout[: tot_f * f_bytes], dtype=np.uint8).reshape((tot_f, h, w))
    diffs = np.mean(np.abs(frames[1:].astype(np.int16) - frames[:-1].astype(np.int16)), axis=(1, 2)).astype(np.float32)
    med = float(np.median(diffs)) if diffs.size else 0.0
    cut_thresh = max(18.0, med * 2.8)
    cut_ts = [round(float(idx + 1) / fps_s, 3) for idx in np.where(diffs >= cut_thresh)[0]]

    motion_sec = np.zeros(n_secs, dtype=np.float32)
    cuts_sec = np.zeros(n_secs, dtype=np.float32)
    for sec in range(n_secs):
        i0, i1 = sec * fps_s, min(diffs.size, (sec + 1) * fps_s)
        if i1 > i0:
            motion_sec[sec] = float(np.mean(np.minimum(diffs[i0:i1], cut_thresh)))
            cuts_sec[sec] = float(np.sum(diffs[i0:i1] >= cut_thresh))

    motion_n = _z01(motion_sec)
    cuts_n = _z01(np.convolve(cuts_sec, np.array([0.25, 0.5, 0.25], dtype=np.float32), mode="same"))

    # 2. Signaux acoustiques Cinéma / Dialogue / OST @ 8 kHz mono
    sr = 8000
    p_aud = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(video_path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    has_audio = False
    audio_n = np.zeros(n_secs, dtype=np.float32)
    if p_aud.returncode == 0 and len(p_aud.stdout) >= sr * 2:
        pcm = np.frombuffer(p_aud.stdout, dtype=np.int16).astype(np.float32) / 32768.0
        rms = np.zeros(n_secs, dtype=np.float32)
        for sec in range(n_secs):
            s0, s1 = sec * sr, min(pcm.size, (sec + 1) * sr)
            if s1 > s0:
                c = pcm[s0:s1]
                rms[sec] = float(np.sqrt(np.mean(c * c)))
        if float(np.max(rms)) > 1e-4:
            has_audio = True
            flux = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
            audio_n = (0.70 * _z01(rms) + 0.30 * _z01(flux)).astype(np.float32)

    curve = (0.42 * motion_n + 0.24 * cuts_n + 0.34 * audio_n) if has_audio else (0.62 * motion_n + 0.38 * cuts_n)

    # Éviter les cartons logos de début/fin sur les bandes-annonces et scènes de film (>60s)
    mask = np.ones(n_secs, dtype=np.float32)
    if duration >= 900:
        mask[:90] = 0.15
        mask[max(0, n_secs - 105) :] = 0.15
    elif duration >= 60:
        mask[:5] = 0.35
        mask[max(0, n_secs - 8) :] = 0.30

    weighted = curve * mask
    win = max(2, int(round(clip_len)))
    box = np.ones(win, dtype=np.float32) / float(win)
    w_scores = np.convolve(weighted, box, mode="valid") if win < n_secs else np.array([float(np.mean(weighted))])
    work = w_scores.copy()
    min_gap = max(3, int(round(clip_len * 0.85)))

    segments: List[ViralClipSegment] = []
    for rnk in range(1, top_k + 1):
        best_i = int(np.argmax(work))
        if work[best_i] <= 0.01:
            break
        raw_s = float(best_i)
        raw_e = min(duration, raw_s + clip_len)
        if cut_ts:
            near_s = min(cut_ts, key=lambda c: abs(c - raw_s))
            near_e = min(cut_ts, key=lambda c: abs(c - raw_e))
            s_snap = near_s if abs(near_s - raw_s) <= 1.8 else raw_s
            e_snap = near_e if abs(near_e - raw_e) <= 1.8 else raw_e
            if e_snap - s_snap < max(4.0, clip_len * 0.65):
                s_snap, e_snap = raw_s, raw_e
        else:
            s_snap, e_snap = raw_s, raw_e

        si, ei = int(s_snap), max(int(s_snap) + 1, min(n_secs, int(round(e_snap))))
        pk = si + int(np.argmax(curve[si:ei]))

        seg = ViralClipSegment(
            rank=rnk,
            start_s=round(s_snap, 2),
            end_s=round(e_snap, 2),
            duration_s=round(e_snap - s_snap, 2),
            peak_s=float(pk),
            climax_score=round(float(np.mean(curve[si:ei])) * 100.0, 2),
            visual_motion_score=round(float(np.mean(motion_n[si:ei])) * 100.0, 2),
            cut_density_score=round(float(np.mean(cuts_n[si:ei])) * 100.0, 2),
            audio_energy_score=round(float(np.mean(audio_n[si:ei])) * 100.0, 2),
        )

        out_16 = out_dir / f"{prefix}_moment{rnk:02d}_16x9_hd.mp4"
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-ss", f"{seg.start_s:.2f}", "-to", f"{seg.end_s:.2f}", "-i", str(video_path),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_16),
            ],
            check=True,
        )
        seg.clip_16x9_path = str(out_16)

        if export_vertical_9x16:
            out_9 = out_dir / f"{prefix}_moment{rnk:02d}_9x16_vertical.mp4"
            vf_9 = "scale=-2:1280,crop=720:1280:(in_w-720)/2:0,setsar=1"
            subprocess.run(
                [
                    ffmpeg, "-y", "-v", "error",
                    "-ss", f"{seg.start_s:.2f}", "-to", f"{seg.end_s:.2f}", "-i", str(video_path),
                    "-vf", vf_9, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_9),
                ],
                check=True,
            )
            seg.clip_9x16_path = str(out_9)

        segments.append(seg)
        work[max(0, best_i - min_gap) : min(work.size, best_i + min_gap)] = -1.0

    plot_p: Optional[Path] = None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        t = np.arange(len(curve))
        fig, ax = plt.subplots(figsize=(11, 3.8), dpi=140)
        ax.plot(t, motion_n, label="Mouvement Cinéma/Sakuga", alpha=0.55, linewidth=1.1, color="#f59e0b")
        ax.plot(t, cuts_n, label="Densité de coupes", alpha=0.55, linewidth=1.1, color="#10b981")
        if has_audio:
            ax.plot(t, audio_n, label="Audio Cinéma / OST / Impacts", alpha=0.60, linewidth=1.1, color="#3b82f6")
        ax.plot(t, curve, label="Score Climax Viral", linewidth=2.0, color="#ef4444")
        for seg in segments:
            ax.axvspan(seg.start_s, seg.end_s, color="#ef4444", alpha=0.22, label=f"Extrait #{seg.rank} ({seg.start_s:.1f}s-{seg.end_s:.1f}s)")
        ax.set_title(f"Détection Multimodale de Scène Virale — {prefix}")
        ax.set_xlabel("Temps (secondes)")
        ax.set_ylabel("Intensité [0 - 1]")
        ax.set_ylim(0, 1.05)
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper right", fontsize=8, ncol=2)
        fig.tight_layout()
        plot_p = out_dir / f"{prefix}_timeline_peaks.png"
        fig.savefig(plot_p)
        plt.close(fig)
    except Exception:
        pass

    rep = {
        "prefix": prefix,
        "duration_s": round(duration, 2),
        "has_audio": has_audio,
        "scene_cuts_detected": len(cut_ts),
        "timeline_plot": str(plot_p) if plot_p else None,
        "highlights": [asdict(s) for s in segments],
    }
    (out_dir / f"{prefix}_highlights.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    return rep

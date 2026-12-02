#!/usr/bin/env python3
"""
episode_fetcher.py — Extracteur Vidéo Universel Multi-Sources propulsé par Scrapling
(FetcherSession + StealthySession) + FFmpeg + yt-dlp pour Hunter x Hunter et tous
les Mangas/Animes tendances 2026 (Jujutsu Kaisen, Bleach TYBW, One Piece, Solo Leveling,
Dandadan, Frieren, Demon Slayer, Black Clover, Chainsaw Man, etc.).

Connecteurs diversifiés :
  1. DirectMP4Fetcher         : Téléchargement HTTP/TLS Chrome atomique via FetcherSession
  2. StealthStreamExtractor   : Détection DOM + Réseau (.m3u8 HLS / .mp4) via StealthySession + remux FFmpeg
  3. OfficialPlatformFetcher  : Extraction via yt-dlp (chaînes officielles YouTube / Crunchyroll / Dailymotion)
  4. SakugaEpisodeExtractor   : Extraction des séquences clés Sakugabooru par épisode + assemblage multi-scènes FFmpeg 720p
  5. DatasetFolderIngestor    : Ingestion automatique d'un dossier ou Dataset Kaggle d'épisodes complets (.mp4/.mkv/.webm)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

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
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mangatrend-stealth")
        self._cm = StealthySession(**kwargs)
        self._sess = self._pool.submit(self._cm.__enter__).result()

    def fetch(self, *args: Any, **kwargs: Any) -> Any:
        return self._pool.submit(self._sess.fetch, *args, **kwargs).result()

    def close(self) -> None:
        try:
            self._pool.submit(self._cm.__exit__, None, None, None).result(timeout=20)
        finally:
            self._pool.shutdown(wait=True)


class MangaTrendEpisodeFetcher:
    """Gestionnaire unifié d'extraction vidéo multi-sources pour épisodes complets et séquences clés."""

    def __init__(self, cf_profile_dir: str = "/tmp/mangatrend_cf_profile", headless: bool = True) -> None:
        self.cf_profile_dir = cf_profile_dir
        self.headless = headless
        self._stealth: Optional[_ThreadedStealthRunner] = None

    def close(self) -> None:
        if self._stealth is not None:
            self._stealth.close()
            self._stealth = None

    def __enter__(self) -> "MangaTrendEpisodeFetcher":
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

    # --- Connecteur 1 : Flux direct .mp4 / .webm via FetcherSession ---
    def fetch_direct_video(
        self,
        video_url: str,
        out_path: Path,
        referer: Optional[str] = None,
        skip_existing: bool = True,
    ) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if skip_existing and out_path.exists() and out_path.stat().st_size > 2048:
            return out_path

        headers = {"Referer": referer} if referer else {}
        with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=120) as sess:
            resp = sess.get(video_url, headers=headers)
            if resp.status in (429, 500, 502, 503, 504):
                time.sleep(2.0)
                resp = sess.get(video_url, headers=headers)
            if resp.status != 200:
                raise RuntimeError(f"Échec HTTP {resp.status} sur {video_url}")
            tmp = out_path.with_suffix(out_path.suffix + ".part")
            tmp.write_bytes(resp.body)
            tmp.replace(out_path)
        return out_path

    # --- Connecteur 2 : Inspection de lecteur Web (.m3u8 HLS / .mp4) via StealthySession + FFmpeg ---
    def fetch_via_stealth_stream_sniffer(self, page_url: str, out_path: Path) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        stealth = self._get_stealth()

        def sniff_streams_action(page) -> None:
            page.wait_for_timeout(3500)
            page.evaluate(
                """() => {
                    const urls = new Set();
                    document.querySelectorAll('video, video source').forEach(el => {
                        if (el.src) urls.add(el.src);
                        if (el.currentSrc) urls.add(el.currentSrc);
                    });
                    performance.getEntriesByType('resource').forEach(r => {
                        if (/\\.(m3u8|mp4|mpd)(\\?|$)/i.test(r.name)) {
                            urls.add(r.name);
                        }
                    });
                    const html = document.documentElement.innerHTML;
                    const matches = html.match(/https?:\\/\\/[^"'\\s<>]+\\.(?:m3u8|mp4)(?:\\?[^"'\\s<>]*)?/gi) || [];
                    matches.forEach(m => urls.add(m));

                    const s = document.createElement('script');
                    s.id = 'mangatrend-sniffed-streams';
                    s.type = 'application/json';
                    s.textContent = JSON.stringify(Array.from(urls));
                    document.body.appendChild(s);
                }"""
            )

        resp = stealth.fetch(page_url, page_action=sniff_streams_action)
        raw = resp.css("#mangatrend-sniffed-streams::text").get()
        candidates: List[str] = json.loads(raw) if raw else []
        if not candidates:
            raise RuntimeError(f"Aucun flux .m3u8 ou .mp4 détecté sur {page_url}")

        mp4s = [u for u in candidates if ".mp4" in u.lower()]
        m3u8s = [u for u in candidates if ".m3u8" in u.lower()]

        if mp4s:
            return self.fetch_direct_video(mp4s[0], out_path, referer=page_url)

        if m3u8s:
            ffmpeg = resolve_ffmpeg_bin()
            cmd = [
                ffmpeg, "-y",
                "-headers", f"Referer: {page_url}\r\n",
                "-i", m3u8s[0],
                "-c", "copy",
                "-bsf:a", "aac_adtstoasc",
                str(out_path),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            return out_path

        raise RuntimeError(f"Flux candidats non pris en charge : {candidates[:3]}")

    # --- Connecteur 3 : Plateformes officielles (YouTube / Crunchyroll / Dailymotion) via yt-dlp ---
    def fetch_via_ytdlp(self, url: str, out_path: Path, max_height: int = 720) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ytdlp_bin = shutil.which("yt-dlp")
        if not ytdlp_bin:
            raise RuntimeError("yt-dlp n'est pas installé ('pip install yt-dlp').")
        ffmpeg = resolve_ffmpeg_bin()
        cmd = [
            ytdlp_bin,
            "--no-playlist",
            "--ffmpeg-location", ffmpeg,
            "-f", f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={max_height}][ext=mp4]/best",
            "--merge-output-format", "mp4",
            "-o", str(out_path),
            url,
        ]
        subprocess.run(cmd, check=True)
        return out_path

    # --- Connecteur 4 : Séquences Sakugabooru d'un épisode classé + Assemblage multi-scènes 720p ---
    def fetch_episode_sakuga_reel(
        self,
        series_key: str,
        episode_num: int,
        sakuga_catalog: List[Dict[str, Any]],
        out_dir: Path,
        episode_in_season: Optional[int] = None,
        max_clips: int = 6,
        assemble_composite: bool = True,
    ) -> Dict[str, Any]:
        """
        Télécharge via FetcherSession les meilleures séquences vidéo Sakuga répertoriées
        pour un épisode donné (supporte la numérotation continue OU saisonnière) et les
        assemble en une bande normalisée 1280x720 prête pour la détection multimodale.
        """
        ep_dir = out_dir / f"{series_key}_ep{episode_num:04d}"
        raw_dir = ep_dir / "sakuga_raw"
        raw_dir.mkdir(parents=True, exist_ok=True)

        matches = [
            p for p in sakuga_catalog
            if p.get("series_key") == series_key
            and int(p.get("episode") or 0) == int(episode_num)
            and str(p.get("file_url") or "").endswith(".mp4")
        ]
        if not matches and episode_in_season is not None:
            matches = [
                p for p in sakuga_catalog
                if p.get("series_key") == series_key
                and int(p.get("episode") or 0) == int(episode_in_season)
                and str(p.get("file_url") or "").endswith(".mp4")
            ]

        matches.sort(key=lambda x: int(x.get("score") or 0), reverse=True)
        selected = matches[:max_clips]

        downloaded: List[Path] = []
        for rank, post in enumerate(selected, start=1):
            f_url = post["file_url"]
            pid = post["post_id"]
            dest = raw_dir / f"{rank:02d}_post{pid}_score{post['score']}.mp4"
            try:
                self.fetch_direct_video(f_url, dest, referer="https://www.sakugabooru.com/")
                downloaded.append(dest)
            except Exception as exc:
                print(f"    [!] Échec séquence Sakuga {pid} : {exc}")

        composite_path: Optional[Path] = None
        if assemble_composite and downloaded:
            ffmpeg = resolve_ffmpeg_bin()
            norm_clips: List[Path] = []
            for idx, src_mp4 in enumerate(downloaded, start=1):
                norm_p = raw_dir / f"_norm_{idx:02d}.mp4"
                probe = subprocess.run(
                    [ffmpeg, "-i", str(src_mp4)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                has_audio = "Audio:" in (probe.stderr or "")
                vf = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24"
                if has_audio:
                    cmd = [
                        ffmpeg, "-y", "-i", str(src_mp4),
                        "-vf", vf,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                        "-c:a", "aac", "-ar", "44100", "-ac", "2",
                        str(norm_p),
                    ]
                else:
                    cmd = [
                        ffmpeg, "-y",
                        "-i", str(src_mp4),
                        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                        "-shortest",
                        "-vf", vf,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                        "-c:a", "aac", "-ar", "44100", "-ac", "2",
                        str(norm_p),
                    ]
                r_norm = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                if r_norm.returncode == 0 and norm_p.exists():
                    norm_clips.append(norm_p)

            if norm_clips:
                concat_txt = raw_dir / "_concat.txt"
                concat_txt.write_text(
                    "\n".join(f"file '{p.resolve()}'" for p in norm_clips) + "\n",
                    encoding="utf-8",
                )
                composite_path = ep_dir / f"{series_key}_ep{episode_num:04d}_composite.mp4"
                subprocess.run(
                    [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(composite_path)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                for np_file in norm_clips:
                    np_file.unlink(missing_ok=True)
                concat_txt.unlink(missing_ok=True)

        return {
            "series_key": series_key,
            "episode": episode_num,
            "raw_clips": [str(p) for p in downloaded],
            "composite_video": str(composite_path) if composite_path else None,
        }

    # --- Connecteur 5 : Scan automatique d'un dossier local ou Dataset Kaggle d'épisodes complets ---
    @staticmethod
    def scan_local_episodes(folder: Path) -> List[Dict[str, Any]]:
        """Associe automatiquement des fichiers .mp4/.mkv/.webm à (series_key, episode_num)."""
        found: List[Dict[str, Any]] = []
        if not folder.exists():
            return found
        alias_map = [
            ("hunter", "hunter_x_hunter"),
            ("hxh", "hunter_x_hunter"),
            ("jujutsu", "jujutsu_kaisen"),
            ("jjk", "jujutsu_kaisen"),
            ("bleach", "bleach_tybw"),
            ("tybw", "bleach_tybw"),
            ("solo", "solo_leveling"),
            ("dandadan", "dandadan"),
            ("frieren", "frieren"),
            ("demon", "demon_slayer"),
            ("kimetsu", "demon_slayer"),
            ("clover", "black_clover"),
            ("one_piece", "one_piece_modern"),
            ("onepiece", "one_piece_modern"),
            ("chainsaw", "chainsaw_man"),
        ]
        for f in sorted(folder.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in {".mp4", ".mkv", ".webm"}:
                continue
            low = f.name.lower()
            skey = "hunter_x_hunter"
            for tok, mapped in alias_map:
                if tok in low:
                    skey = mapped
                    break
            m = re.search(r"(?:ep|episode|e|#|[-\s_])0*(\d{1,4})\b", low)
            ep_num = int(m.group(1)) if m else 0
            found.append({"series_key": skey, "episode": ep_num, "video_path": str(f)})
        return found

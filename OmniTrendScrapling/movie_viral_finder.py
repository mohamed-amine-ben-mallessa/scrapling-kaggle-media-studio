#!/usr/bin/env python3
"""
movie_viral_finder.py — Découverte Automatique de Films Connus & Récents (2024-2026 + Classiques)
et Extraction Multi-Sources de leurs Scènes Virales & Flux Vidéos propulsée par Scrapling.

Sources interrogées :
  1. IMDb Moviemeter Live (Top Films Récents & Tendances 2026) + Recherche libre par titre
  2. IMDb VideoGallery -> Flux directs officiels 1080p / 720p MP4 & HLS (.m3u8) de scènes / extraits / trailers
  3. YouTube Scènes Virales (Movieclips, IMAX, Studios) + Courbe "Most Replayed" (Heatmap 100 points)
     identifiant à la seconde près le passage le plus revisionné par des millions de spectateurs
  4. Dailymotion API & Internet Archive (sources vidéos publiques alternatives)
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scrapling.fetchers import FetcherSession

try:  # installed package / repo-root import
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger
except ModuleNotFoundError:  # flat-script execution: python OmniTrendScrapling/movie_viral_finder.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger

_LOG = get_logger("omnitrend.movie_viral_finder")
_LIMITER = RateLimiter(min_interval=1.0)

BOT_UA = "TelegramBot (like TwitterBot)"
YT_COOKIES = {"CONSENT": "YES+cb.20230531-07-p0.en+FX+999"}

DEFAULT_ICONIC_AND_RECENT_MOVIES: List[Tuple[str, str, int]] = [
    ("tt33764258", "The Odyssey", 2026),
    ("tt32558705", "The Hunger Games: Sunrise on the Reaping", 2026),
    ("tt15239678", "Dune: Part Two", 2024),
    ("tt6263850", "Deadpool & Wolverine", 2024),
    ("tt9218128", "Gladiator II", 2024),
    ("tt15398776", "Oppenheimer", 2023),
    ("tt9362722", "Spider-Man: Across the Spider-Verse", 2023),
    ("tt1877830", "The Batman", 2022),
    ("tt10366206", "John Wick: Chapter 4", 2023),
    ("tt0816692", "Interstellar", 2014),
]


@dataclass
class MovieViralScene:
    movie_imdb_id: str
    movie_title: str
    release_year: int
    imdb_rating: Optional[float]
    source_platform: str          # "imdb_direct_hd" | "youtube_viral_scene" | "dailymotion" | "archive_org"
    video_id: str
    scene_title: str
    channel_or_studio: str
    content_type: str             # "Scene Clip" | "Viral Scene" | "Trailer" | "Featurette"
    duration_s: int
    views_count: int
    page_url: str
    direct_mp4_1080p: str
    direct_mp4_720p: str
    hls_m3u8_url: str
    viral_peak_start_s: Optional[float]
    viral_peak_end_s: Optional[float]
    viral_replay_intensity: Optional[float]
    virality_score: float


def _parse_views(txt: str) -> int:
    if not txt:
        return 0
    clean = txt.lower().replace(",", "").replace("views", "").replace("vues", "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kmb])?", clean)
    if not m:
        return 0
    val = float(m.group(1))
    mult = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}.get(m.group(2) or "", 1)
    return int(val * mult)


def _parse_duration_str(txt: str) -> int:
    if not txt:
        return 0
    parts = [int(p) for p in txt.strip().split(":") if p.isdigit()]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] if len(parts) == 1 else 0


class MovieViralFinder:
    def __init__(self, pause_s: float = 0.15) -> None:
        self.pause_s = pause_s

    def discover_trending_movies_imdb(self, s_bot: Any, limit: int = 12) -> List[Dict[str, Any]]:
        """Récupère en direct les films les plus recherchés du moment (IMDb Moviemeter)."""
        resp = fetch_with_retry(
            s_bot,
            "https://www.imdb.com/chart/moviemeter/",
            timeout=25,
            limiter=_LIMITER,
            logger=_LOG,
        )
        if resp.status != 200:
            _LOG.debug("IMDb moviemeter returned HTTP %s", resp.status)
            return []
        nd_txt = resp.css("script#__NEXT_DATA__::text").get()
        if not nd_txt:
            return []
        nd = json.loads(nd_txt)
        edges = (
            nd.get("props", {})
            .get("pageProps", {})
            .get("pageData", {})
            .get("chartTitles", {})
            .get("edges", [])
        )
        out: List[Dict[str, Any]] = []
        for idx, e in enumerate(edges[:limit], start=1):
            node = e.get("node") or {}
            tid = node.get("id")
            title = (node.get("titleText") or {}).get("text")
            yr = int((node.get("releaseYear") or {}).get("year") or 2026)
            rt = (node.get("ratingsSummary") or {}).get("aggregateRating")
            votes = int((node.get("ratingsSummary") or {}).get("voteCount") or 0)
            if tid and title:
                out.append({
                    "moviemeter_rank": idx,
                    "imdb_id": tid,
                    "title": title,
                    "year": yr,
                    "imdb_rating": float(rt) if rt else None,
                    "imdb_votes": votes,
                })
        return out

    def search_movie_imdb_id(self, s_web: Any, query_title: str) -> Optional[Tuple[str, str, int, Optional[float]]]:
        """Résout n'importe quel nom de film via l'API publique d'autocomplétion IMDb."""
        q = query_title.strip()
        if not q:
            return None
        first_ch = re.sub(r"[^a-z0-9]", "", q.lower())[:1] or "a"
        slug = urllib.parse.quote(q.lower())
        r = fetch_with_retry(
            s_web,
            f"https://v3.sg.media-imdb.com/suggestion/{first_ch}/{slug}.json",
            timeout=20,
            limiter=_LIMITER,
            logger=_LOG,
        )
        if r.status != 200:
            _LOG.debug("IMDb suggestion API returned HTTP %s for %r", r.status, query_title)
            return None
        for item in r.json().get("d", []):
            tid = str(item.get("id") or "")
            qid = str(item.get("qid") or "")
            if tid.startswith("tt") and qid in {"movie", "feature", ""}:
                return (tid, item.get("l") or q, int(item.get("y") or 2025), None)
        return None

    def fetch_imdb_direct_hd_clips(
        self,
        s_bot: Any,
        imdb_id: str,
        movie_title: str,
        year: int,
        rating: Optional[float],
        max_streams: int = 2,
    ) -> List[MovieViralScene]:
        """Extrait les extraits officiels & bandes-annonces IMDb avec URLs directes 1080p/720p MP4 & HLS."""
        url = f"https://www.imdb.com/title/{imdb_id}/videogallery/?contentTypes=clip,trailer"
        r = fetch_with_retry(s_bot, url, timeout=25, limiter=_LIMITER, logger=_LOG)
        if r.status != 200:
            _LOG.debug("IMDb videogallery %s returned HTTP %s", imdb_id, r.status)
            return []
        nd_txt = r.css("script#__NEXT_DATA__::text").get()
        if not nd_txt:
            return []
        nd = json.loads(nd_txt)

        candidates: Dict[str, Tuple[str, str, int, str, int]] = {}

        def _walk(obj: Any) -> None:
            if isinstance(obj, dict):
                vid = str(obj.get("id") or "")
                if vid.startswith("vi") and "name" in obj:
                    nm = obj["name"].get("value") if isinstance(obj["name"], dict) else str(obj["name"] or "")
                    ct = ((obj.get("contentType") or {}).get("displayName") or {}).get("value") or "Clip"
                    dur = int((obj.get("runtime") or {}).get("value") or 0)
                    if nm and 20 <= dur <= 420:
                        # Pondération privilégiant les vraies scènes de film et trailers officiels
                        prio = 50
                        low = nm.lower()
                        if "clip" in low or "scene" in low:
                            prio += 40
                        if ct.lower() == "trailer":
                            prio += 30
                        if movie_title.lower().split(":")[0] in low or "imax" in low:
                            prio += 20
                        if any(bad in low for bad in ("oscars", "imdb", "red carpet", "nominees", "awards")):
                            prio -= 45
                        candidates[vid] = (vid, ct, dur, nm, prio)
                for v in obj.values():
                    _walk(v)
            elif isinstance(obj, list):
                for x in obj:
                    _walk(x)

        _walk(nd)
        ranked_vids = sorted(candidates.values(), key=lambda x: x[4], reverse=True)[: max_streams + 1]

        results: List[MovieViralScene] = []
        for vid, ct, dur, nm, prio in ranked_vids:
            if len(results) >= max_streams:
                break
            rv = fetch_with_retry(
                s_bot,
                f"https://www.imdb.com/video/{vid}/",
                timeout=25,
                limiter=_LIMITER,
                logger=_LOG,
            )
            time.sleep(self.pause_s)
            if rv.status != 200:
                _LOG.debug("IMDb video %s returned HTTP %s", vid, rv.status)
                continue
            vt = rv.css("script#__NEXT_DATA__::text").get()
            if not vt:
                continue
            vdata = (
                json.loads(vt)
                .get("props", {})
                .get("pageProps", {})
                .get("videoPlaybackData", {})
                .get("video", {})
            )
            urls = vdata.get("playbackURLs") or []
            mp4_1080 = next((u["url"] for u in urls if u.get("videoMimeType") == "MP4" and "1080" in str(u.get("videoDefinition"))), "")
            mp4_720 = next((u["url"] for u in urls if u.get("videoMimeType") == "MP4" and "720" in str(u.get("videoDefinition"))), "")
            mp4_any = next((u["url"] for u in urls if u.get("videoMimeType") == "MP4"), "")
            hls = next((u["url"] for u in urls if "M3U8" in str(u.get("videoMimeType") or "").upper()), "")
            if not (mp4_1080 or mp4_720 or mp4_any or hls):
                continue

            results.append(
                MovieViralScene(
                    movie_imdb_id=imdb_id,
                    movie_title=movie_title,
                    release_year=year,
                    imdb_rating=rating,
                    source_platform="imdb_direct_hd",
                    video_id=vid,
                    scene_title=nm,
                    channel_or_studio="IMDb Official Studio Stream",
                    content_type="Scene Clip" if ct.lower() == "clip" else ct,
                    duration_s=dur,
                    views_count=0,
                    page_url=f"https://www.imdb.com/video/{vid}/",
                    direct_mp4_1080p=mp4_1080 or mp4_any,
                    direct_mp4_720p=mp4_720 or mp4_any,
                    hls_m3u8_url=hls,
                    viral_peak_start_s=None,
                    viral_peak_end_s=None,
                    viral_replay_intensity=None,
                    virality_score=round(min(98.0, float(prio)), 2),
                )
            )
        return results

    def fetch_youtube_viral_scenes_with_heatmap(
        self,
        s_web: Any,
        imdb_id: str,
        movie_title: str,
        year: int,
        rating: Optional[float],
        max_scenes: int = 3,
    ) -> List[MovieViralScene]:
        """
        Trouve les scènes les plus virales d'un film sur YouTube (Movieclips, IMAX, Studios...)
        et extrait la courbe 'Most Replayed' (100 points) pour localiser le climax viral exact.
        """
        q = urllib.parse.quote(f"{movie_title} {year} scene clip")
        r = s_web.get(f"https://www.youtube.com/results?search_query={q}&hl=en&gl=US", cookies=YT_COOKIES)
        _LOG.debug("YouTube search %r -> HTTP %s", f"{movie_title} {year}", getattr(r, "status", "?"))
        if r.status != 200:
            return []
        raw = r.body.decode("utf-8", errors="replace")
        m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", raw, re.S)
        if not m:
            return []

        found: List[Dict[str, Any]] = []

        def _walk_yt(obj: Any) -> None:
            if isinstance(obj, dict):
                if "videoRenderer" in obj:
                    vr = obj["videoRenderer"]
                    vid = vr.get("videoId")
                    t_runs = (vr.get("title") or {}).get("runs") or []
                    title = "".join(x.get("text", "") for x in t_runs)
                    vw_txt = (vr.get("viewCountText") or {}).get("simpleText") or ""
                    dur_txt = (vr.get("lengthText") or {}).get("simpleText") or ""
                    ch_runs = ((vr.get("ownerText") or {}).get("runs") or [])
                    chan = "".join(x.get("text", "") for x in ch_runs)
                    dur_s = _parse_duration_str(dur_txt)
                    views = _parse_views(vw_txt)
                    if vid and title and 25 <= dur_s <= 900:
                        found.append({
                            "vid": vid,
                            "title": title,
                            "views": views,
                            "dur_s": dur_s,
                            "chan": chan,
                        })
                else:
                    for v in obj.values():
                        _walk_yt(v)
            elif isinstance(obj, list):
                for x in obj:
                    _walk_yt(x)

        _walk_yt(json.loads(m.group(1)))
        found.sort(key=lambda x: x["views"], reverse=True)

        scenes: List[MovieViralScene] = []
        for idx, item in enumerate(found[:max_scenes]):
            vid = item["vid"]
            peak_s0: Optional[float] = None
            peak_s1: Optional[float] = None
            peak_int: Optional[float] = None

            # Extraction de la Heatmap 'Most Replayed' sur les 2 scènes les plus vues
            if idx < 2:
                rw = s_web.get(f"https://www.youtube.com/watch?v={vid}&hl=en&gl=US", cookies=YT_COOKIES)
                if rw.status == 200:
                    raw_w = rw.body.decode("utf-8", errors="replace")
                    hm = re.findall(
                        r'"startMillis":"(\d+)","durationMillis":"(\d+)","intensityScoreNormalized":([0-9.]+)',
                        raw_w,
                    )
                    if hm:
                        # Ignorer les 8 premières secondes (biais de chargement initial à t=0s) si la vidéo > 25s
                        filtered_hm = [x for x in hm if int(x[0]) >= 8000] or hm
                        best = max(filtered_hm, key=lambda x: float(x[2]))
                        center_s = (int(best[0]) + int(best[1]) / 2.0) / 1000.0
                        peak_s0 = round(max(0.0, center_s - 10.0), 2)
                        peak_s1 = round(min(float(item["dur_s"]), center_s + 10.0), 2)
                        peak_int = round(float(best[2]), 3)
                time.sleep(self.pause_s)

            import math
            v_score = min(99.5, 45.0 + math.log10(max(10, item["views"])) * 7.2 + (5.0 if peak_int else 0.0))
            scenes.append(
                MovieViralScene(
                    movie_imdb_id=imdb_id,
                    movie_title=movie_title,
                    release_year=year,
                    imdb_rating=rating,
                    source_platform="youtube_viral_scene",
                    video_id=vid,
                    scene_title=item["title"],
                    channel_or_studio=item["chan"],
                    content_type="Viral Scene",
                    duration_s=item["dur_s"],
                    views_count=item["views"],
                    page_url=f"https://www.youtube.com/watch?v={vid}",
                    direct_mp4_1080p="",
                    direct_mp4_720p="",
                    hls_m3u8_url="",
                    viral_peak_start_s=peak_s0,
                    viral_peak_end_s=peak_s1,
                    viral_replay_intensity=peak_int,
                    virality_score=round(v_score, 2),
                )
            )
        return scenes

    def run(
        self,
        out_dir: Path,
        extra_movie_queries: Optional[List[str]] = None,
        include_moviemeter_top: int = 5,
    ) -> Dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        all_scenes: List[MovieViralScene] = []

        # 1. Session dédiée IMDb (Moviemeter + Flux directs 1080p/720p MP4 & HLS)
        targets: Dict[str, Tuple[str, str, int, Optional[float]]] = {}
        with FetcherSession(
            stealthy_headers=False,
            headers={"User-Agent": BOT_UA, "Accept-Language": "en-US,en;q=0.9"},
            timeout=25,
        ) as s_bot:
            moviemeter = self.discover_trending_movies_imdb(s_bot, limit=20)
            (out_dir / "imdb_moviemeter_live_2026.json").write_text(
                json.dumps(moviemeter, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            for tid, title, yr in DEFAULT_ICONIC_AND_RECENT_MOVIES:
                rt = next((m["imdb_rating"] for m in moviemeter if m["imdb_id"] == tid), None)
                targets[tid] = (tid, title, yr, rt)

            for m in moviemeter[:include_moviemeter_top]:
                if m["imdb_id"] not in targets:
                    targets[m["imdb_id"]] = (m["imdb_id"], m["title"], m["year"], m["imdb_rating"])

        # 2. Résolution éventuelle de titres libres via suggestion API
        if extra_movie_queries:
            with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=20) as s_q:
                for q in extra_movie_queries:
                    res = self.search_movie_imdb_id(s_q, q)
                    if res and res[0] not in targets:
                        targets[res[0]] = res

        # 3. Extraction IMDb Direct 1080p MP4
        with FetcherSession(
            stealthy_headers=False,
            headers={"User-Agent": BOT_UA, "Accept-Language": "en-US,en;q=0.9"},
            timeout=25,
        ) as s_bot:
            for tid, title, yr, rt in targets.values():
                imdb_clips = self.fetch_imdb_direct_hd_clips(s_bot, tid, title, yr, rt, max_streams=2)
                print(f"[*] IMDb Direct HD — {title} ({yr}) [{tid}] : {len(imdb_clips)} flux 1080p/720p MP4")
                all_scenes.extend(imdb_clips)

        # 4. Extraction YouTube Scènes Virales + Courbe 'Most Replayed' (Heatmap 100 points)
        with FetcherSession(
            impersonate="chrome",
            stealthy_headers=True,
            headers={"Accept-Language": "en-US,en;q=0.9"},
            timeout=25,
        ) as s_web:
            for tid, title, yr, rt in targets.values():
                yt_scenes = self.fetch_youtube_viral_scenes_with_heatmap(s_web, tid, title, yr, rt, max_scenes=3)
                hm_cnt = sum(1 for x in yt_scenes if x.viral_peak_start_s is not None)
                top_v = yt_scenes[0].views_count if yt_scenes else 0
                print(
                    f"[*] YouTube Scènes Virales — {title} ({yr}) : {len(yt_scenes)} scènes "
                    f"(Top={top_v:,} vues, Heatmaps Most-Replayed={hm_cnt})"
                )
                all_scenes.extend(yt_scenes)

        rows = [asdict(s) for s in sorted(all_scenes, key=lambda x: x.virality_score, reverse=True)]
        if rows:
            fields = list(MovieViralScene.__dataclass_fields__.keys())
            with (out_dir / "movies_viral_scenes_catalog.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)
            (out_dir / "movies_viral_scenes_catalog.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            direct_hd = [r for r in rows if r["direct_mp4_1080p"] or r["direct_mp4_720p"]]
            with (out_dir / "imdb_direct_1080p_streams.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                w.writerows(direct_hd)

        summary = {
            "moviemeter_live_count": len(moviemeter),
            "movies_analyzed": len(targets),
            "total_viral_scenes_and_sources": len(rows),
            "direct_1080p_mp4_streams": sum(1 for r in rows if r["direct_mp4_1080p"]),
            "youtube_most_replayed_peaks_found": sum(1 for r in rows if r["viral_peak_start_s"] is not None),
        }
        return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Découvre les scènes virales & flux 1080p de films connus et récents.")
    p.add_argument("--movies", nargs="*", default=[], help="Titres de films additionnels à analyser.")
    p.add_argument("--moviemeter-top", type=int, default=4, help="Inclure le Top N IMDb Moviemeter en direct.")
    p.add_argument("-o", "--out-dir", type=Path, default=Path(__file__).resolve().parent / "data")
    args = p.parse_args()

    finder = MovieViralFinder()
    res = finder.run(args.out_dir, extra_movie_queries=args.movies, include_moviemeter_top=args.moviemeter_top)
    print(json.dumps(res, indent=2, ensure_ascii=False))

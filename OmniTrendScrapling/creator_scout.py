#!/usr/bin/env python3
"""
creator_scout.py — Découverte Automatique de Créateurs Tendances Cross-Plateformes
(YouTube / Shorts, Instagram Reels, TikTok, Dailymotion) & Scraping de leur Contenu Viral
propulsé par Scrapling (FetcherSession + passerelle directe vers Instagrapling StealthySession).

Usage typique :
  python3 creator_scout.py --niches "one piece edit" "anime amv" "movie edits" "cinema scenes"
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from scrapling.fetchers import FetcherSession

YT_COOKIES = {"CONSENT": "YES+cb.20230531-07-p0.en+FX+999"}

DEFAULT_NICHES = [
    "one piece edit",
    "anime edits amv",
    "movie edits scenes",
    "viral cinema clips",
]

IG_STOPWORDS = {
    "reel", "reels", "p", "explore", "stories", "accounts", "tv",
    "about", "legal", "tags", "share", "www", "instagram", "http", "https", "tiktok",
    "direct", "inbox",
}


@dataclass
class DiscoveredCreator:
    niche: str
    platform: str                 # "youtube" | "dailymotion"
    creator_handle: str
    creator_name: str
    profile_url: str
    subscribers_text: str
    linked_instagram: str
    linked_tiktok: str
    sampled_videos_count: int
    top_video_title: str
    top_video_views: int
    top_video_url: str


@dataclass
class CreatorViralPost:
    creator_handle: str
    platform: str
    niche: str
    rank_in_creator: int
    video_id: str
    title: str
    views_count: int
    duration_s: int
    is_short_vertical: bool
    url: str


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


def _parse_dur(txt: str) -> int:
    if not txt:
        return 0
    parts = [int(p) for p in txt.strip().split(":") if p.isdigit()]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] if len(parts) == 1 else 0


class CreatorScout:
    def __init__(self, pause_s: float = 0.15) -> None:
        self.pause_s = pause_s

    def discover_youtube_and_social_creators(
        self, s_web: Any, niche: str, max_creators: int = 5
    ) -> Tuple[List[DiscoveredCreator], List[CreatorViralPost], List[str], List[str]]:
        """
        Découvre les créateurs les plus vus d'une niche sur YouTube/Shorts, extrait leurs
        comptes Instagram & TikTok liés depuis leurs descriptions, et scrape leurs meilleures vidéos.
        """
        creators_out: List[DiscoveredCreator] = []
        posts_out: List[CreatorViralPost] = []
        ig_handles_found: List[str] = []
        tt_handles_found: List[str] = []

        # Recherche combinant vidéos virales + mentions sociales pour maximiser le graphe cross-plateforme
        queries = [
            f"{niche}",
            f'{niche} "instagram"',
        ]
        candidate_channels: Dict[str, Dict[str, Any]] = {}
        seed_videos_by_handle: Dict[str, List[str]] = {}

        for q in queries:
            url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}&hl=en&gl=US"
            r = s_web.get(url, cookies=YT_COOKIES)
            if r.status != 200:
                continue
            raw = r.body.decode("utf-8", errors="replace")
            m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", raw, re.S)
            if not m:
                continue

            def _walk(obj: Any) -> None:
                if isinstance(obj, dict):
                    if "videoRenderer" in obj:
                        vr = obj["videoRenderer"]
                        vid = vr.get("videoId") or ""
                        owner_runs = ((vr.get("ownerText") or {}).get("runs") or [])
                        ch_name = "".join(x.get("text", "") for x in owner_runs)
                        nav = (owner_runs[0].get("navigationEndpoint") if owner_runs else {}) or {}
                        base_u = ((nav.get("browseEndpoint") or {}).get("canonicalBaseUrl") or "").strip()
                        vw = _parse_views((vr.get("viewCountText") or {}).get("simpleText") or "")
                        if base_u.startswith("/@") and vid:
                            handle = base_u.lstrip("/")
                            if handle not in candidate_channels or vw > candidate_channels[handle]["max_views"]:
                                candidate_channels[handle] = {
                                    "handle": handle,
                                    "name": ch_name or handle,
                                    "max_views": vw,
                                }
                            seed_videos_by_handle.setdefault(handle, []).append(vid)
                    else:
                        for v in obj.values():
                            _walk(v)
                elif isinstance(obj, list):
                    for x in obj:
                        _walk(x)

            _walk(json.loads(m.group(1)))
            time.sleep(self.pause_s)

        ranked_handles = sorted(
            candidate_channels.values(), key=lambda x: x["max_views"], reverse=True
        )[:max_creators]

        for ch in ranked_handles:
            handle = ch["handle"]
            ig_h = ""
            tt_h = ""

            # 1. Extraire les comptes Instagram / TikTok depuis une vidéo phare du créateur
            sample_vids = seed_videos_by_handle.get(handle, [])[:1]
            for svid in sample_vids:
                rw = s_web.get(f"https://www.youtube.com/watch?v={svid}&hl=en&gl=US", cookies=YT_COOKIES)
                if rw.status == 200:
                    raw_w = rw.body.decode("utf-8", errors="replace")
                    m_desc = re.search(r'"shortDescription":"((?:\\.|[^"\\])*)"', raw_w)
                    desc = json.loads('"' + m_desc.group(1) + '"') if m_desc else ""
                    igs = [
                        x for x in re.findall(r"(?:instagram\.com/|ig\s*[:@-]\s*@?)([A-Za-z0-9_.]{3,28})", desc, re.I)
                        if x.lower() not in IG_STOPWORDS
                    ]
                    tts = [
                        x for x in re.findall(r"(?:tiktok\.com/@|tiktok\s*[:@-]\s*@?)([A-Za-z0-9_.]{3,28})", desc, re.I)
                        if x.lower() not in IG_STOPWORDS
                    ]
                    if igs:
                        ig_h = igs[0]
                        if ig_h not in ig_handles_found:
                            ig_handles_found.append(ig_h)
                    if tts:
                        tt_h = tts[0]
                        if tt_h not in tt_handles_found:
                            tt_handles_found.append(tt_h)
                time.sleep(self.pause_s)

            # 2. Scraper le catalogue vidéo & Shorts du créateur (/@handle/videos) et classer par vues
            creator_posts, subs_txt = self.scrape_youtube_creator_posts(s_web, handle, niche, top_k=6)
            posts_out.extend(creator_posts)

            top_post = creator_posts[0] if creator_posts else None
            creators_out.append(
                DiscoveredCreator(
                    niche=niche,
                    platform="youtube",
                    creator_handle=handle,
                    creator_name=ch["name"],
                    profile_url=f"https://www.youtube.com/{handle}",
                    subscribers_text=subs_txt,
                    linked_instagram=f"https://www.instagram.com/{ig_h}/" if ig_h else "",
                    linked_tiktok=f"https://www.tiktok.com/@{tt_h}" if tt_h else "",
                    sampled_videos_count=len(creator_posts),
                    top_video_title=top_post.title if top_post else "",
                    top_video_views=top_post.views_count if top_post else ch["max_views"],
                    top_video_url=top_post.url if top_post else "",
                )
            )

        return creators_out, posts_out, ig_handles_found, tt_handles_found

    def scrape_youtube_creator_posts(
        self, s_web: Any, handle: str, niche: str, top_k: int = 6
    ) -> Tuple[List[CreatorViralPost], str]:
        """Scrape les vidéos et Shorts d'un créateur YouTube et les classe par nombre réel de vues."""
        clean_h = handle if handle.startswith("@") else f"@{handle}"
        collected: Dict[str, Dict[str, Any]] = {}
        subs_txt = ""

        for tab, is_short in [("videos", False), ("shorts", True)]:
            r = s_web.get(f"https://www.youtube.com/{clean_h}/{tab}?hl=en&gl=US", cookies=YT_COOKIES)
            if r.status != 200:
                continue
            raw = r.body.decode("utf-8", errors="replace")
            if not subs_txt:
                m_sub = re.search(r'"([0-9.,]+\s*[KMB]?\s*subscribers)"', raw, re.I)
                if m_sub:
                    subs_txt = m_sub.group(1)

            m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", raw, re.S)
            if not m:
                continue

            def _walk_tab(obj: Any) -> None:
                if isinstance(obj, dict):
                    if "videoRenderer" in obj:
                        vr = obj["videoRenderer"]
                        vid = vr.get("videoId") or ""
                        title = "".join(x.get("text", "") for x in ((vr.get("title") or {}).get("runs") or []))
                        vw = _parse_views((vr.get("viewCountText") or {}).get("simpleText") or "")
                        dur = _parse_dur((vr.get("lengthText") or {}).get("simpleText") or "")
                        if vid and title:
                            collected[vid] = {
                                "vid": vid,
                                "title": title,
                                "views": vw,
                                "dur": dur,
                                "short": is_short or (0 < dur <= 62),
                            }
                    elif "shortsLockupViewModel" in obj:
                        sl = obj["shortsLockupViewModel"]
                        ep = ((sl.get("onTap") or {}).get("innertubeCommand") or {}).get("reelWatchEndpoint") or {}
                        vid = ep.get("videoId") or ""
                        overlay = sl.get("overlayMetadata") or {}
                        title = ((overlay.get("primaryText") or {}).get("content")) or ""
                        vw_raw = ((overlay.get("secondaryText") or {}).get("content")) or ""
                        vw = _parse_views(vw_raw)
                        if vid:
                            collected[vid] = {
                                "vid": vid,
                                "title": title or f"Short {vid}",
                                "views": vw,
                                "dur": 30,
                                "short": True,
                            }
                    else:
                        for v in obj.values():
                            _walk_tab(v)
                elif isinstance(obj, list):
                    for x in obj:
                        _walk_tab(x)

            _walk_tab(json.loads(m.group(1)))
            time.sleep(self.pause_s)

        ranked = sorted(collected.values(), key=lambda x: x["views"], reverse=True)[:top_k]
        out: List[CreatorViralPost] = []
        for rnk, it in enumerate(ranked, start=1):
            vid = it["vid"]
            u = f"https://www.youtube.com/shorts/{vid}" if it["short"] else f"https://www.youtube.com/watch?v={vid}"
            out.append(
                CreatorViralPost(
                    creator_handle=clean_h,
                    platform="youtube",
                    niche=niche,
                    rank_in_creator=rnk,
                    video_id=vid,
                    title=it["title"],
                    views_count=it["views"],
                    duration_s=it["dur"],
                    is_short_vertical=it["short"],
                    url=u,
                )
            )
        return out, subs_txt

    def discover_dailymotion_creators(
        self, s_web: Any, niche: str, max_items: int = 4
    ) -> Tuple[List[DiscoveredCreator], List[CreatorViralPost]]:
        q = urllib.parse.quote(niche)
        url = (
            f"https://api.dailymotion.com/videos?search={q}"
            "&fields=id,title,url,views_total,duration,owner.username,owner.screenname&sort=relevance&limit=20"
        )
        r = s_web.get(url)
        if r.status != 200:
            return [], []
        tokens = [t for t in niche.lower().split() if len(t) >= 4]
        by_owner: Dict[str, List[Dict[str, Any]]] = {}
        for v in r.json().get("list", []):
            uname = v.get("owner.username") or ""
            t_low = str(v.get("title") or "").lower()
            if uname and (not tokens or any(tok in t_low for tok in tokens)):
                by_owner.setdefault(uname, []).append(v)

        creators_out: List[DiscoveredCreator] = []
        posts_out: List[CreatorViralPost] = []
        for uname, vids in list(by_owner.items())[:max_items]:
            vids.sort(key=lambda x: int(x.get("views_total") or 0), reverse=True)
            top = vids[0]
            creators_out.append(
                DiscoveredCreator(
                    niche=niche,
                    platform="dailymotion",
                    creator_handle=f"@{uname}",
                    creator_name=top.get("owner.screenname") or uname,
                    profile_url=f"https://www.dailymotion.com/{uname}",
                    subscribers_text="",
                    linked_instagram="",
                    linked_tiktok="",
                    sampled_videos_count=len(vids),
                    top_video_title=top.get("title") or "",
                    top_video_views=int(top.get("views_total") or 0),
                    top_video_url=top.get("url") or "",
                )
            )
            for rnk, v in enumerate(vids[:3], start=1):
                posts_out.append(
                    CreatorViralPost(
                        creator_handle=f"@{uname}",
                        platform="dailymotion",
                        niche=niche,
                        rank_in_creator=rnk,
                        video_id=str(v.get("id") or ""),
                        title=str(v.get("title") or ""),
                        views_count=int(v.get("views_total") or 0),
                        duration_s=int(v.get("duration") or 0),
                        is_short_vertical=int(v.get("duration") or 99) <= 60,
                        url=str(v.get("url") or ""),
                    )
                )
        return creators_out, posts_out

    def run(self, out_dir: Path, niches: List[str], creators_per_niche: int = 4) -> Dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        all_creators: List[DiscoveredCreator] = []
        all_posts: List[CreatorViralPost] = []
        all_igs: List[str] = []
        all_tts: List[str] = []

        with FetcherSession(
            impersonate="chrome",
            stealthy_headers=True,
            headers={"Accept-Language": "en-US,en;q=0.9"},
            timeout=25,
        ) as s_web:
            for niche in niches:
                print(f"[*] Découverte de créateurs tendances — Niche : '{niche}'...")
                yt_c, yt_p, igs, tts = self.discover_youtube_and_social_creators(
                    s_web, niche, max_creators=creators_per_niche
                )
                dm_c, dm_p = self.discover_dailymotion_creators(s_web, niche, max_items=2)
                all_creators.extend(yt_c + dm_c)
                all_posts.extend(yt_p + dm_p)
                for h in igs:
                    if h not in all_igs:
                        all_igs.append(h)
                for h in tts:
                    if h not in all_tts:
                        all_tts.append(h)
                print(
                    f"    -> Créateurs={len(yt_c) + len(dm_c)} | Vidéos/Shorts classés={len(yt_p) + len(dm_p)} | "
                    f"Comptes Instagram liés={len(igs)} | TikTok liés={len(tts)}"
                )

        c_rows = [asdict(c) for c in sorted(all_creators, key=lambda x: x.top_video_views, reverse=True)]
        p_rows = [asdict(p) for p in sorted(all_posts, key=lambda x: x.views_count, reverse=True)]

        if c_rows:
            with (out_dir / "trending_creators_discovered.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(DiscoveredCreator.__dataclass_fields__.keys()))
                w.writeheader()
                w.writerows(c_rows)
            (out_dir / "trending_creators_discovered.json").write_text(
                json.dumps(c_rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        if p_rows:
            with (out_dir / "creators_top_viral_posts.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(CreatorViralPost.__dataclass_fields__.keys()))
                w.writeheader()
                w.writerows(p_rows)
            (out_dir / "creators_top_viral_posts.json").write_text(
                json.dumps(p_rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        # Fichier urls.txt directement compatible avec Instagrapling (ig_scrapling.py / kaggle_cli.py) !
        ig_urls_txt = "\n".join(f"https://www.instagram.com/{h}/" for h in all_igs) + ("\n" if all_igs else "")
        (out_dir / "instagram_handles_for_instagrapling.txt").write_text(ig_urls_txt, encoding="utf-8")

        return {
            "niches_scanned": niches,
            "total_creators_discovered": len(c_rows),
            "total_creator_posts_ranked": len(p_rows),
            "linked_instagram_profiles": all_igs,
            "linked_tiktok_profiles": all_tts,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Découvre des créateurs tendances et scrape leurs vidéos les plus virales.")
    p.add_argument("--niches", nargs="*", default=DEFAULT_NICHES)
    p.add_argument("--per-niche", type=int, default=4)
    p.add_argument("-o", "--out-dir", type=Path, default=Path(__file__).resolve().parent / "data")
    args = p.parse_args()

    scout = CreatorScout()
    res = scout.run(args.out_dir, niches=args.niches, creators_per_niche=args.per_niche)
    print(json.dumps(res, indent=2, ensure_ascii=False))

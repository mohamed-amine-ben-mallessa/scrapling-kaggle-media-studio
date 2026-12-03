#!/usr/bin/env python3
"""
anime_series_hunter.py — Découverte Automatique de Séries Anime Tendances & Similaires à One Piece
et Scraping Multi-Sources de leurs Meilleurs Épisodes & Séquences Vidéos Sakuga (Scrapling).

Fonctionnalités :
  1. Graphe de similarité AniList autour d'une série graine (--seed "One Piece") + Top Airing 2026
  2. Résolution automatique des identifiants IMDb (TVMaze), MyAnimeList et Tags Sakugabooru (tag.json)
  3. Extraction automatique des Meilleurs Épisodes (IMDb Top + saisons clés) et Séquences Sakuga .mp4
     pour des séries majeures (Attack on Titan, Fullmetal Alchemist: Brotherhood, Dragon Ball Z / Super,
     My Hero Academia, Mob Psycho 100, Vinland Saga, Gintama, Steel Ball Run, One Piece Sagas)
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
from typing import Any, Dict, List, Optional, Tuple

from scrapling.fetchers import FetcherSession

BOT_UA = "TelegramBot (like TwitterBot)"


@dataclass
class DiscoveredAnimeSeries:
    rank: int
    seed_source: str
    title: str
    title_romaji: str
    mal_id: Optional[int]
    anilist_id: Optional[int]
    imdb_id: str
    episodes_total: Optional[int]
    status: str
    average_score: Optional[int]
    popularity: int
    recommendation_votes: int
    sakuga_tag: str
    sakuga_total_posts: int
    top_episode_code: str
    top_episode_title: str
    top_episode_imdb: Optional[float]
    top_sakuga_mp4: str
    top_sakuga_score: int


class AnimeSeriesHunter:
    def __init__(self, pause_s: float = 0.15) -> None:
        self.pause_s = pause_s

    def discover_similar_and_trending(
        self, s_web: Any, seed_title: str = "One Piece", limit: int = 16
    ) -> List[Dict[str, Any]]:
        gql = """
        query ($seed: String) {
          seedMedia: Media(search: $seed, type: ANIME) {
            id idMal title { romaji english }
            recommendations(sort: RATING_DESC, perPage: 20) {
              nodes {
                rating
                mediaRecommendation {
                  id idMal episodes status averageScore popularity trending
                  title { romaji english }
                }
              }
            }
          }
          trendingShonen: Page(page: 1, perPage: 15) {
            media(type: ANIME, genre_in: ["Action", "Adventure"], sort: TRENDING_DESC, isAdult: false) {
              id idMal episodes status averageScore popularity trending
              title { romaji english }
            }
          }
          allTimeAction: Page(page: 1, perPage: 15) {
            media(type: ANIME, genre_in: ["Action", "Adventure"], sort: SCORE_DESC, isAdult: false) {
              id idMal episodes status averageScore popularity trending
              title { romaji english }
            }
          }
        }
        """
        r = s_web.post("https://graphql.anilist.co", json={"query": gql, "variables": {"seed": seed_title}})
        if r.status != 200:
            return []
        data = r.json().get("data") or {}

        merged: Dict[int, Dict[str, Any]] = {}

        # 1. Recommandations directes liées à la série graine (ex: One Piece)
        recs = ((data.get("seedMedia") or {}).get("recommendations") or {}).get("nodes") or []
        for n in recs:
            mr = n.get("mediaRecommendation")
            if not mr or not mr.get("id"):
                continue
            aid = int(mr["id"])
            t = mr.get("title") or {}
            merged[aid] = {
                "source": f"Similaire à {seed_title}",
                "anilist_id": aid,
                "mal_id": mr.get("idMal"),
                "title": t.get("english") or t.get("romaji") or "",
                "title_romaji": t.get("romaji") or "",
                "episodes": mr.get("episodes"),
                "status": mr.get("status") or "",
                "average_score": mr.get("averageScore"),
                "popularity": int(mr.get("popularity") or 0),
                "rec_votes": int(n.get("rating") or 0),
            }

        # 2. Séries Action/Aventure en tendance temps réel & Chefs-d'oeuvre All-Time
        for bucket, label in [("trendingShonen", "Tendance Action 2026"), ("allTimeAction", "Top Score Shonen/Action")]:
            for mr in (data.get(bucket) or {}).get("media") or []:
                aid = int(mr.get("id") or 0)
                if not aid or aid in merged:
                    continue
                t = mr.get("title") or {}
                merged[aid] = {
                    "source": label,
                    "anilist_id": aid,
                    "mal_id": mr.get("idMal"),
                    "title": t.get("english") or t.get("romaji") or "",
                    "title_romaji": t.get("romaji") or "",
                    "episodes": mr.get("episodes"),
                    "status": mr.get("status") or "",
                    "average_score": mr.get("averageScore"),
                    "popularity": int(mr.get("popularity") or 0),
                    "rec_votes": int(mr.get("trending") or 0),
                }

        # Prioriser les nouvelles séries non encore couvertes dans ShinobiScrapling/MangaTrendScrapling
        already_done_mal = {20, 1735, 34566, 11061, 136, 40748, 41467, 52299, 57334, 52991, 38000, 34572}
        fresh = [v for v in merged.values() if v.get("mal_id") not in already_done_mal]
        fresh.sort(key=lambda x: (1 if "Similaire" in x["source"] else 0, x["popularity"]), reverse=True)
        return fresh[:limit]

    def resolve_imdb_and_top_episode(self, s_web: Any, s_bot: Any, title: str, romaji: str) -> Tuple[str, str, str, Optional[float]]:
        imdb_id = ""
        for candidate_q in [title, romaji]:
            if not candidate_q:
                continue
            q_clean = re.sub(r"\s*\(.*?\)", "", candidate_q).strip()
            r_tv = s_web.get(f"https://api.tvmaze.com/singlesearch/shows?q={urllib.parse.quote(q_clean)}")
            if r_tv.status == 200:
                ext = r_tv.json().get("externals") or {}
                if ext.get("imdb"):
                    imdb_id = str(ext["imdb"])
                    break

        if not imdb_id:
            first_ch = re.sub(r"[^a-z0-9]", "", title.lower())[:1] or "a"
            r_sg = s_web.get(f"https://v3.sg.media-imdb.com/suggestion/{first_ch}/{urllib.parse.quote(title.lower())}.json")
            if r_sg.status == 200:
                for it in r_sg.json().get("d", []):
                    if str(it.get("id", "")).startswith("tt") and "tv" in str(it.get("qid", "")).lower():
                        imdb_id = it["id"]
                        break

        if not imdb_id:
            return "", "", "", None

        best_code, best_title, best_rt = "", "", None
        r_ep = s_bot.get(f"https://www.imdb.com/title/{imdb_id}/episodes/")
        if r_ep.status == 200:
            nd_txt = r_ep.css("script#__NEXT_DATA__::text").get()
            if nd_txt:
                sec = json.loads(nd_txt).get("props", {}).get("pageProps", {}).get("contentData", {}).get("section", {})
                seasons = [str(x.get("value")) for x in sec.get("seasons", []) if str(x.get("value", "")).isdigit()]
                pool: List[Dict[str, Any]] = []
                for it in sec.get("topTen", []) + sec.get("episodes", {}).get("items", []):
                    if isinstance(it, dict) and it.get("aggregateRating"):
                        pool.append(it)
                # Scanner jusqu'aux 3 dernières saisons pour capter les climax (ex: AoT S3/S4, MHA S6/S7, Mob S2/S3)
                for sn in seasons[-3:]:
                    rs = s_bot.get(f"https://www.imdb.com/title/{imdb_id}/episodes/?season={sn}")
                    if rs.status == 200:
                        stxt = rs.css("script#__NEXT_DATA__::text").get()
                        if stxt:
                            items = (
                                json.loads(stxt)
                                .get("props", {})
                                .get("pageProps", {})
                                .get("contentData", {})
                                .get("section", {})
                                .get("episodes", {})
                                .get("items", [])
                            )
                            pool.extend([x for x in items if isinstance(x, dict) and x.get("aggregateRating")])
                    time.sleep(0.08)
                if pool:
                    top = max(pool, key=lambda x: (float(x.get("aggregateRating") or 0), int(x.get("voteCount") or 0)))
                    best_code = f"S{int(top.get('season') or 1):02d}E{int(top.get('episode') or 1):02d}"
                    best_title = str(top.get("titleText") or "")
                    best_rt = float(top["aggregateRating"])
        return imdb_id, best_code, best_title, best_rt

    def resolve_sakuga_clips(self, s_web: Any, title: str, romaji: str) -> Tuple[str, int, List[Dict[str, Any]]]:
        candidates = []
        for raw_name in [romaji, title]:
            base = re.sub(r"[^a-z0-9]+", "_", raw_name.lower()).strip("_")
            short = "_".join(base.split("_")[:3])
            for q in [base, short]:
                if len(q) >= 4 and q not in candidates:
                    candidates.append(q)

        best_tag = ""
        best_cnt = 0
        for q in candidates:
            r = s_web.get(f"https://www.sakugabooru.com/tag.json?name=*{q}*&order=count&limit=5")
            if r.status == 200:
                tags = r.json()
                for t in tags:
                    if int(t.get("count") or 0) > best_cnt and t.get("type") in {3, 0, None}:
                        # Vérifier que le tag retourne réellement des posts publics
                        rp = s_web.get(f"https://www.sakugabooru.com/post.json?limit=25&tags={t['name']}+order:score")
                        if rp.status == 200:
                            posts = [
                                p for p in rp.json()
                                if p.get("rating") == "s" and str(p.get("file_url") or "").endswith(".mp4")
                            ]
                            if posts:
                                best_tag = t["name"]
                                best_cnt = int(t["count"])
                                return best_tag, best_cnt, posts[:8]
            time.sleep(0.08)
        return best_tag, best_cnt, []

    def run(self, out_dir: Path, seed_title: str = "One Piece", limit: int = 12) -> Dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        discovered_series: List[DiscoveredAnimeSeries] = []
        clips_catalog: List[Dict[str, Any]] = []

        # Bloc 1 : AniList + TVMaze + Sakugabooru (Profil Chrome TLS)
        pre_items: List[Dict[str, Any]] = []
        with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=25) as s_web:
            raw_list = self.discover_similar_and_trending(s_web, seed_title=seed_title, limit=limit)
            for item in raw_list:
                imdb_id = self.resolve_imdb_id(s_web, item["title"], item["title_romaji"])
                sak_tag, sak_cnt, sak_posts = self.resolve_sakuga_clips(s_web, item["title"], item["title_romaji"])
                pre_items.append({"item": item, "imdb_id": imdb_id, "sak_tag": sak_tag, "sak_cnt": sak_cnt, "sak_posts": sak_posts})

        # Bloc 2 : IMDb Episodes (Profil Bot)
        with FetcherSession(
            stealthy_headers=False,
            headers={"User-Agent": BOT_UA, "Accept-Language": "en-US,en;q=0.9"},
            timeout=25,
        ) as s_bot:
            for idx, entry in enumerate(pre_items, start=1):
                item = entry["item"]
                title = item["title"]
                romaji = item["title_romaji"]
                imdb_id = entry["imdb_id"]
                sak_tag, sak_cnt, sak_posts = entry["sak_tag"], entry["sak_cnt"], entry["sak_posts"]
                print(f"[*] Série #{idx:02d} [{item['source']}] : {title}...")
                ep_code, ep_title, ep_rt = self.resolve_top_episode(s_bot, imdb_id)

                top_mp4 = sak_posts[0]["file_url"] if sak_posts else ""
                top_sc = int(sak_posts[0]["score"]) if sak_posts else 0

                series_key = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:32]
                for p in sak_posts:
                    m_ep = re.search(r"#0*(\d{1,4})\b", str(p.get("source") or ""))
                    clips_catalog.append({
                        "series_key": series_key,
                        "series_title": title,
                        "sakuga_tag": sak_tag,
                        "episode": int(m_ep.group(1)) if m_ep else 1,
                        "post_id": p.get("id"),
                        "score": int(p.get("score") or 0),
                        "source_note": p.get("source") or "",
                        "file_url": p.get("file_url") or "",
                    })

                print(
                    f"    -> IMDb={imdb_id or 'N/A'} (Top {ep_code} {ep_rt}) | "
                    f"Sakuga='{sak_tag}' ({sak_cnt} posts, {len(sak_posts)} MP4 prêts)"
                )
                discovered_series.append(
                    DiscoveredAnimeSeries(
                        rank=idx,
                        seed_source=item["source"],
                        title=title,
                        title_romaji=romaji,
                        mal_id=item["mal_id"],
                        anilist_id=item["anilist_id"],
                        imdb_id=imdb_id,
                        episodes_total=item["episodes"],
                        status=item["status"],
                        average_score=item["average_score"],
                        popularity=item["popularity"],
                        recommendation_votes=item["rec_votes"],
                        sakuga_tag=sak_tag,
                        sakuga_total_posts=sak_cnt,
                        top_episode_code=ep_code,
                        top_episode_title=ep_title,
                        top_episode_imdb=ep_rt,
                        top_sakuga_mp4=top_mp4,
                        top_sakuga_score=top_sc,
                    )
                )

        rows = [asdict(d) for d in discovered_series]
        if rows:
            fields = list(DiscoveredAnimeSeries.__dataclass_fields__.keys())
            with (out_dir / "anime_like_one_piece_discovered.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)
            (out_dir / "anime_like_one_piece_discovered.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        if clips_catalog:
            with (out_dir / "anime_discovered_sakuga_clips.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(clips_catalog[0].keys()))
                w.writeheader()
                w.writerows(clips_catalog)
            (out_dir / "anime_discovered_sakuga_clips.json").write_text(
                json.dumps(clips_catalog, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        return {
            "seed": seed_title,
            "series_discovered": len(rows),
            "series_with_direct_sakuga_mp4": sum(1 for r in rows if r["top_sakuga_mp4"]),
            "total_sakuga_mp4_indexed": len(clips_catalog),
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Découvre d'autres séries anime tendances comme One Piece et scrape leur contenu.")
    p.add_argument("--seed", type=str, default="One Piece", help="Série de référence (défaut: One Piece).")
    p.add_argument("--limit", type=int, default=12, help="Nombre de nouvelles séries à découvrir et scraper.")
    p.add_argument("-o", "--out-dir", type=Path, default=Path(__file__).resolve().parent / "data")
    args = p.parse_args()

    hunter = AnimeSeriesHunter()
    summary = hunter.run(args.out_dir, seed_title=args.seed, limit=args.limit)
    print(json.dumps(summary, indent=2, ensure_ascii=False))

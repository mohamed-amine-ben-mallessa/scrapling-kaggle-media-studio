#!/usr/bin/env python3
"""
trend_radar.py — Radar Temps Réel des Mangas & Animes les plus recherchés et tendances
propulsé par Scrapling (FetcherSession).

Sources interrogées en direct :
  1. AniList GraphQL (TRENDING_DESC & POPULARITY_DESC — Anime & Manga)
  2. MyAnimeList HTML (Top Airing Anime & Top Popular Manga via CSS)
  3. Sakugabooru (Franchises les plus animées / votées récemment)
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from scrapling.fetchers import FetcherSession


def fetch_live_trends(out_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    gql_query = """
    query {
      trendingAnime: Page(page: 1, perPage: 20) {
        media(type: ANIME, sort: TRENDING_DESC, isAdult: false) {
          id idMal title { romaji english } episodes status averageScore popularity trending season seasonYear
        }
      }
      popularAnime: Page(page: 1, perPage: 20) {
        media(type: ANIME, sort: POPULARITY_DESC, isAdult: false) {
          id idMal title { romaji english } episodes status averageScore popularity trending seasonYear
        }
      }
      trendingManga: Page(page: 1, perPage: 20) {
        media(type: MANGA, sort: TRENDING_DESC, isAdult: false) {
          id idMal title { romaji english } chapters volumes status averageScore popularity trending
        }
      }
      popularManga: Page(page: 1, perPage: 20) {
        media(type: MANGA, sort: POPULARITY_DESC, isAdult: false) {
          id idMal title { romaji english } chapters volumes status averageScore popularity trending
        }
      }
    }
    """

    mal_airing: List[Dict[str, Any]] = []
    sakuga_recent_hot: List[Dict[str, Any]] = []

    with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=25) as s:
        # 1. AniList Live GraphQL
        r_al = s.post("https://graphql.anilist.co", json={"query": gql_query})
        al_data = (r_al.json().get("data") or {}) if r_al.status == 200 else {}

        # 2. MyAnimeList Top Airing HTML via Scrapling CSS
        r_mal = s.get("https://myanimelist.net/topanime.php?type=airing")
        if r_mal.status == 200:
            for row in r_mal.css("tr.ranking-list")[:20]:
                rank_txt = (row.css("td.rank span::text").get() or "").strip()
                title = (row.css("h3.fl-l a::text, div.di-ib h3 a::text").get() or "").strip()
                href = row.css("h3.fl-l a::attr(href), div.di-ib h3 a::attr(href)").get() or ""
                score_txt = (row.css("td.score span::text").get() or "").strip()
                m_id = re.search(r"/anime/(\d+)/", href)
                if title:
                    mal_airing.append({
                        "rank": int(rank_txt) if rank_txt.isdigit() else len(mal_airing) + 1,
                        "mal_id": int(m_id.group(1)) if m_id else None,
                        "title": title,
                        "mal_score": float(score_txt) if re.match(r"^\d+(\.\d+)?$", score_txt) else None,
                        "url": href,
                    })

        # 3. Sakugabooru Hot Recent Clips (buzz animation en cours)
        r_sak = s.get("https://www.sakugabooru.com/post.json?limit=60&tags=order:score")
        if r_sak.status == 200:
            for p in r_sak.json()[:25]:
                if p.get("rating") == "s":
                    sakuga_recent_hot.append({
                        "post_id": p.get("id"),
                        "score": p.get("score"),
                        "source": p.get("source"),
                        "tags_head": " ".join(str(p.get("tags") or "").split()[:8]),
                    })

    def _norm_al(items: List[Dict[str, Any]], media_kind: str) -> List[Dict[str, Any]]:
        res = []
        for idx, m in enumerate(items, start=1):
            t = m.get("title") or {}
            res.append({
                "rank": idx,
                "kind": media_kind,
                "mal_id": m.get("idMal"),
                "anilist_id": m.get("id"),
                "title": t.get("english") or t.get("romaji") or "",
                "title_romaji": t.get("romaji") or "",
                "trending_velocity": m.get("trending") or 0,
                "popularity": m.get("popularity") or 0,
                "average_score": m.get("averageScore"),
                "status": m.get("status") or "",
                "season_year": m.get("seasonYear"),
            })
        return res

    trending_anime = _norm_al((al_data.get("trendingAnime") or {}).get("media") or [], "ANIME_TRENDING_NOW")
    popular_anime = _norm_al((al_data.get("popularAnime") or {}).get("media") or [], "ANIME_ALLTIME_POPULAR")
    trending_manga = _norm_al((al_data.get("trendingManga") or {}).get("media") or [], "MANGA_TRENDING_NOW")
    popular_manga = _norm_al((al_data.get("popularManga") or {}).get("media") or [], "MANGA_ALLTIME_POPULAR")

    combined_csv_rows = trending_anime + trending_manga + popular_anime[:10] + popular_manga[:10]
    if combined_csv_rows:
        with (out_dir / "live_trends_radar_2026.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(combined_csv_rows[0].keys()))
            w.writeheader()
            w.writerows(combined_csv_rows)

    payload = {
        "anilist_trending_anime_now": trending_anime,
        "mal_top_airing_now": mal_airing,
        "anilist_trending_manga_now": trending_manga,
        "anilist_alltime_popular_anime": popular_anime[:15],
        "anilist_alltime_popular_manga": popular_manga[:15],
        "sakugabooru_top_alltime_sample": sakuga_recent_hot[:10],
    }
    (out_dir / "live_trends_radar_2026.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return payload


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "data"
    res = fetch_live_trends(out)
    print(f"[+] Radar Tendances sauvegardé : {len(res['anilist_trending_anime_now'])} animes tendances + {len(res['mal_top_airing_now'])} Top Airing MAL.")

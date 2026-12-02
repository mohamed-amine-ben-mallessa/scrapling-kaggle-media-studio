#!/usr/bin/env python3
"""
shinobi_sources.py — Extracteur Multi-Sources propulsé par Scrapling (FetcherSession)
pour Naruto (220 ép.), Naruto Shippuden (500 ép.) et Boruto: Naruto Next Generations (293 ép.).

Sources diversifiées interrogées :
  1. IMDb (__NEXT_DATA__ par saison et par année via FetcherSession) -> Note /10 + Nombre de votes + Synopsis
  2. MyAnimeList (HTML episode polls via FetcherSession CSS)         -> Note sondage /5 + Discussions + Titres EN/JP
  3. AnimeFillerList (HTML EpisodeList via FetcherSession CSS)       -> Statut Canon / Mixed Canon / Anime Canon / Filler
  4. Sakugabooru (API JSON post.json via FetcherSession)             -> Séquences Sakuga par épisode, scores, animateurs & MP4
  5. TVMaze (API JSON /shows/{id}/episodes via FetcherSession)       -> Durée, note TVMaze, résumé & date de diffusion
  6. AniList GraphQL (POST graphql.anilist.co via FetcherSession)    -> Liens streaming officiels Crunchyroll & miniatures HD
"""

from __future__ import annotations

import csv
import html
import json
import math
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scrapling.fetchers import FetcherSession

BOT_UA = "TelegramBot (like TwitterBot)"


@dataclass
class SeriesConfig:
    key: str
    title: str
    imdb_id: str
    mal_id: int
    mal_slug: str
    afl_slug: str
    tvmaze_id: int
    sakuga_tag: str
    expected_episodes: int


NARUTO_UNIVERSE_SERIES: List[SeriesConfig] = [
    SeriesConfig(
        key="naruto",
        title="Naruto",
        imdb_id="tt0409591",
        mal_id=20,
        mal_slug="Naruto",
        afl_slug="naruto",
        tvmaze_id=495,
        sakuga_tag="naruto",
        expected_episodes=220,
    ),
    SeriesConfig(
        key="naruto_shippuden",
        title="Naruto: Shippuden",
        imdb_id="tt0988824",
        mal_id=1735,
        mal_slug="Naruto__Shippuuden",
        afl_slug="naruto-shippuden",
        tvmaze_id=488,
        sakuga_tag="naruto_shippuuden",
        expected_episodes=500,
    ),
    SeriesConfig(
        key="boruto",
        title="Boruto: Naruto Next Generations",
        imdb_id="tt6342474",
        mal_id=34566,
        mal_slug="Boruto__Naruto_Next_Generations",
        afl_slug="boruto-naruto-next-generations",
        tvmaze_id=23796,
        sakuga_tag="boruto:_naruto_next_generations",
        expected_episodes=293,
    ),
]


@dataclass
class EpisodeRecord:
    series_key: str
    series_title: str
    episode: int
    title_en: str = ""
    title_jp: str = ""
    air_date: str = ""
    canon_status: str = "Unknown"
    is_filler: bool = False
    # Source 1: IMDb
    imdb_episode_id: Optional[str] = None
    imdb_rating: Optional[float] = None
    imdb_votes: int = 0
    # Source 2: MyAnimeList
    mal_score_5: Optional[float] = None
    mal_comments: int = 0
    # Source 4: Sakugabooru
    sakuga_clips_count: int = 0
    sakuga_total_score: int = 0
    sakuga_max_score: int = 0
    sakuga_animators: str = ""
    sakuga_top_mp4: str = ""
    # Source 5: TVMaze
    tvmaze_rating: Optional[float] = None
    runtime_min: int = 24
    synopsis: str = ""
    # Source 6: AniList / Official link
    official_stream_url: str = ""
    thumbnail_url: str = ""
    # Composite ranking
    sources_count: int = 0
    shinobi_master_score: float = 0.0
    tier: str = "B"


class ShinobiMultiSourceScraper:
    """Agrégateur multi-sources utilisant exclusivement scrapling.fetchers.FetcherSession."""

    def __init__(self, pause_s: float = 0.15) -> None:
        self.pause_s = pause_s

    def fetch_animefillerlist(self, s: Any, cfg: SeriesConfig) -> Dict[int, Dict[str, Any]]:
        url = f"https://www.animefillerlist.com/shows/{cfg.afl_slug}"
        resp = s.get(url)
        out: Dict[int, Dict[str, Any]] = {}
        if resp.status != 200:
            return out
        for tr in resp.css("table.EpisodeList tbody tr"):
            tds = tr.css("td")
            if len(tds) < 4:
                continue
            ep_txt = "".join(tds[0].css("::text").getall()).strip()
            if not ep_txt.isdigit():
                continue
            ep_num = int(ep_txt)
            title = "".join(tds[1].css("::text").getall()).strip()
            canon_type = "".join(tds[2].css("::text").getall()).strip() or "Unknown"
            aired = "".join(tds[3].css("::text").getall()).strip()
            out[ep_num] = {
                "title_afl": title,
                "canon_status": canon_type,
                "is_filler": canon_type.lower() == "filler",
                "air_date_afl": aired,
            }
        return out

    def fetch_myanimelist_episodes(self, s: Any, cfg: SeriesConfig) -> Dict[int, Dict[str, Any]]:
        out: Dict[int, Dict[str, Any]] = {}
        offset = 0
        while offset < cfg.expected_episodes + 50:
            url = f"https://myanimelist.net/anime/{cfg.mal_id}/{cfg.mal_slug}/episode?offset={offset}"
            resp = s.get(url)
            if resp.status != 200:
                break
            rows = resp.css("tr.episode-list-data")
            if not rows:
                break
            for row in rows:
                ep_raw = row.css("td.episode-number::attr(data-raw)").get() or row.css("td.episode-number::text").get()
                if not ep_raw or not str(ep_raw).strip().isdigit():
                    continue
                ep_num = int(str(ep_raw).strip())
                title_en = (row.css("td.episode-title a.fw-b::text").get() or "").strip()
                title_jp = (row.css("td.episode-title span.di-ib::text").get() or "").strip()
                badge = (row.css("td.episode-title span.icon-episode-type-bg::text").get() or "").strip()
                aired = (row.css("td.episode-aired::text").get() or "").strip()
                poll_raw = row.css("td.episode-poll::attr(data-raw)").get()
                mal_score = None
                if poll_raw:
                    try:
                        val = float(poll_raw)
                        if val > 0:
                            mal_score = round(val, 2)
                    except ValueError:
                        pass
                disc_txt = "".join(row.css("td.episode-discussion a::text").getall()).strip()
                disc_m = re.search(r"(\d+)", disc_txt.replace(",", ""))
                comments = int(disc_m.group(1)) if disc_m else 0
                out[ep_num] = {
                    "title_en": title_en,
                    "title_jp": title_jp,
                    "mal_badge": badge,
                    "air_date_mal": aired,
                    "mal_score_5": mal_score,
                    "mal_comments": comments,
                }
            if len(rows) < 100:
                break
            offset += 100
            time.sleep(self.pause_s)
        return out

    def fetch_imdb_episodes(self, s_bot: Any, cfg: SeriesConfig) -> Dict[int, Dict[str, Any]]:
        out: Dict[int, Dict[str, Any]] = {}
        base_url = f"https://www.imdb.com/title/{cfg.imdb_id}/episodes/"

        def _parse_items(resp: Any) -> Tuple[List[str], List[str]]:
            nd_txt = resp.css("script#__NEXT_DATA__::text").get()
            if not nd_txt:
                return [], []
            nd = json.loads(nd_txt)
            sec = nd.get("props", {}).get("pageProps", {}).get("contentData", {}).get("section", {})
            seasons = [str(x.get("value")) for x in sec.get("seasons", []) if x.get("value")]
            years = [str(x.get("value")) for x in sec.get("years", []) if x.get("value")]
            items = list(sec.get("episodes", {}).get("items", []))
            top_ten = sec.get("topTen")
            if isinstance(top_ten, dict) and isinstance(top_ten.get("items"), list):
                items.extend(top_ten["items"])
            elif isinstance(top_ten, list):
                items.extend(top_ten)
            for it in items:
                if not isinstance(it, dict):
                    continue
                ep_str = str(it.get("episode") or "").strip()
                if not ep_str.isdigit():
                    continue
                ep_num = int(ep_str)
                rating = it.get("aggregateRating")
                votes = int(it.get("voteCount") or 0)
                # Garder l'entrée la mieux documentée en cas de doublon
                if ep_num not in out or votes >= out[ep_num].get("imdb_votes", 0):
                    out[ep_num] = {
                        "imdb_episode_id": it.get("id"),
                        "imdb_title": it.get("titleText") or "",
                        "imdb_rating": float(rating) if rating else None,
                        "imdb_votes": votes,
                        "imdb_plot": (it.get("plot") or "").strip(),
                        "imdb_img": (it.get("image") or {}).get("url") or "",
                    }
            return seasons, years

        r0 = s_bot.get(base_url)
        seasons, years = _parse_items(r0) if r0.status == 200 else ([], [])

        for season in seasons:
            if season.lower() == "unknown":
                continue
            rs = s_bot.get(f"{base_url}?season={season}")
            if rs.status == 200:
                _parse_items(rs)
            time.sleep(self.pause_s)

        for yr in years:
            if not yr.isdigit():
                continue
            ry = s_bot.get(f"{base_url}?year={yr}")
            if ry.status == 200:
                _parse_items(ry)
            time.sleep(self.pause_s)

        return out

    def fetch_tvmaze_episodes(self, s: Any, cfg: SeriesConfig) -> Dict[int, Dict[str, Any]]:
        out: Dict[int, Dict[str, Any]] = {}
        resp = s.get(f"https://api.tvmaze.com/shows/{cfg.tvmaze_id}/episodes")
        if resp.status != 200:
            return out
        data = resp.json()
        running_num = 0
        for idx, ep in enumerate(data, start=1):
            # TVMaze numérote parfois par saison; l'ordre chronologique correspond au numéro absolu sur Naruto/Shippuden/Boruto
            running_num = idx
            summary_html = ep.get("summary") or ""
            clean_summary = re.sub(r"<[^>]+>", "", html.unescape(summary_html)).strip()
            rt = (ep.get("rating") or {}).get("average")
            img = (ep.get("image") or {}).get("original") or (ep.get("image") or {}).get("medium") or ""
            out[running_num] = {
                "tvmaze_title": ep.get("name") or "",
                "tvmaze_airdate": ep.get("airdate") or "",
                "tvmaze_rating": float(rt) if rt else None,
                "runtime_min": int(ep.get("runtime") or 24),
                "synopsis": clean_summary,
                "tvmaze_img": img,
            }
        return out

    def fetch_anilist_streaming_map(self, s: Any, cfg: SeriesConfig) -> Dict[int, Dict[str, str]]:
        query = """
        query ($idMal: Int) {
          Media(idMal: $idMal, type: ANIME) {
            id
            averageScore
            popularity
            streamingEpisodes {
              title
              thumbnail
              url
              site
            }
          }
        }
        """
        out: Dict[int, Dict[str, str]] = {}
        try:
            resp = s.post("https://graphql.anilist.co", json={"query": query, "variables": {"idMal": cfg.mal_id}})
            if resp.status != 200:
                return out
            media = (resp.json().get("data") or {}).get("Media") or {}
            for item in media.get("streamingEpisodes") or []:
                t = item.get("title") or ""
                m = re.search(r"Episode\s+(\d+)", t, flags=re.IGNORECASE)
                if m:
                    ep_n = int(m.group(1))
                    out[ep_n] = {
                        "official_stream_url": item.get("url") or "",
                        "thumbnail_url": item.get("thumbnail") or "",
                    }
        except Exception:
            pass
        return out

    def fetch_sakugabooru_posts(
        self, s: Any, cfg: SeriesConfig, max_pages: int = 8
    ) -> Tuple[Dict[int, Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Extrait les séquences Sakuga (animation clé) par épisode sur Sakugabooru.
        Filtre strictement les posts SFW (rating == 's') et vidéos (.mp4 / .webm).
        """
        by_ep: Dict[int, List[Dict[str, Any]]] = {}
        flat_posts: List[Dict[str, Any]] = []
        meta_skip = {
            "animated", "naruto", "naruto_shippuuden", "boruto:_naruto_next_generations",
            "fighting", "effects", "debris", "smoke", "fire", "lightning", "water", "wind",
            "background_animation", "character_acting", "liquid", "explosions", "sparks",
            "smears", "impact_frames", "cgi", "3d_background", "creatures", "running",
            "weapons", "blood", "hair", "fabric", "beams", "presumed", "rotation",
        }

        for page in range(1, max_pages + 1):
            url = f"https://www.sakugabooru.com/post.json?limit=100&page={page}&tags={cfg.sakuga_tag}+order:score"
            resp = s.get(url)
            if resp.status != 200:
                break
            posts = resp.json()
            if not posts:
                break
            for p in posts:
                if p.get("rating") != "s":
                    continue
                f_url = p.get("file_url") or ""
                if not f_url.endswith((".mp4", ".webm")):
                    continue
                src = str(p.get("source") or "")
                tags_str = str(p.get("tags") or "")
                # Ignorer les films si taggés movie
                if "_movie" in tags_str or "ncop" in src.lower() or "nced" in src.lower():
                    continue
                m_ep = re.search(r"#0*(\d{1,3})\b", src)
                if not m_ep:
                    continue
                ep_num = int(m_ep.group(1))
                if not (1 <= ep_num <= cfg.expected_episodes):
                    continue

                tags_list = tags_str.split()
                animators = [t.replace("_", " ").title() for t in tags_list if t not in meta_skip and len(t) > 3][:4]
                entry = {
                    "series_key": cfg.key,
                    "series_title": cfg.title,
                    "episode": ep_num,
                    "post_id": p.get("id"),
                    "score": int(p.get("score") or 0),
                    "source_note": src,
                    "file_url": f_url,
                    "preview_url": p.get("preview_url") or "",
                    "width": p.get("width"),
                    "height": p.get("height"),
                    "animators": ", ".join(animators),
                    "tags": tags_str,
                }
                flat_posts.append(entry)
                by_ep.setdefault(ep_num, []).append(entry)
            if len(posts) < 100:
                break
            time.sleep(self.pause_s)

        agg: Dict[int, Dict[str, Any]] = {}
        for ep_num, items in by_ep.items():
            items_sorted = sorted(items, key=lambda x: x["score"], reverse=True)
            all_anim: List[str] = []
            for it in items_sorted:
                for a in [x.strip() for x in it["animators"].split(",") if x.strip()]:
                    if a not in all_anim:
                        all_anim.append(a)
            mp4_items = [it for it in items_sorted if it["file_url"].endswith(".mp4")]
            top_mp4 = mp4_items[0]["file_url"] if mp4_items else items_sorted[0]["file_url"]
            agg[ep_num] = {
                "sakuga_clips_count": len(items_sorted),
                "sakuga_total_score": sum(max(0, it["score"]) for it in items_sorted),
                "sakuga_max_score": max(0, items_sorted[0]["score"]),
                "sakuga_animators": ", ".join(all_anim[:5]),
                "sakuga_top_mp4": top_mp4,
            }
        return agg, flat_posts

    def collect_all(
        self, series_list: Optional[List[SeriesConfig]] = None, sakuga_pages: int = 8
    ) -> Tuple[List[EpisodeRecord], List[Dict[str, Any]]]:
        configs = series_list or NARUTO_UNIVERSE_SERIES
        all_records: List[EpisodeRecord] = []
        all_sakuga_posts: List[Dict[str, Any]] = []

        with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=25) as s_web, \
             FetcherSession(
                 stealthy_headers=False,
                 headers={"User-Agent": BOT_UA, "Accept-Language": "en-US,en;q=0.9"},
                 timeout=25,
             ) as s_bot:

            for cfg in configs:
                print(f"\n[*] Collecte multi-sources pour {cfg.title} ({cfg.expected_episodes} épisodes)...")
                afl = self.fetch_animefillerlist(s_web, cfg)
                print(f"    [1/6] AnimeFillerList : {len(afl)} épisodes classifiés (Canon/Filler)")

                mal = self.fetch_myanimelist_episodes(s_web, cfg)
                print(f"    [2/6] MyAnimeList     : {len(mal)} épisodes notés & commentés")

                imdb = self.fetch_imdb_episodes(s_bot, cfg)
                print(f"    [3/6] IMDb            : {len(imdb)} épisodes avec notes & votes")

                tvm = self.fetch_tvmaze_episodes(s_web, cfg)
                print(f"    [4/6] TVMaze          : {len(tvm)} résumés & durées")

                anilist = self.fetch_anilist_streaming_map(s_web, cfg)
                print(f"    [5/6] AniList GraphQL : {len(anilist)} métadonnées officielles")

                sak_agg, sak_posts = self.fetch_sakugabooru_posts(s_web, cfg, max_pages=sakuga_pages)
                all_sakuga_posts.extend(sak_posts)
                print(f"    [6/6] Sakugabooru     : {len(sak_posts)} séquences Sakuga sur {len(sak_agg)} épisodes")

                # Calcul de la moyenne IMDb de la série C pour la pondération bayésienne
                rated_vals = [v["imdb_rating"] for v in imdb.values() if v.get("imdb_rating")]
                series_imdb_mean = sum(rated_vals) / len(rated_vals) if rated_vals else 7.6
                m_prior = 450.0

                for ep_num in range(1, cfg.expected_episodes + 1):
                    d_afl = afl.get(ep_num, {})
                    d_mal = mal.get(ep_num, {})
                    d_imdb = imdb.get(ep_num, {})
                    d_tvm = tvm.get(ep_num, {})
                    d_al = anilist.get(ep_num, {})
                    d_sak = sak_agg.get(ep_num, {})

                    canon = d_afl.get("canon_status") or ("Filler" if d_mal.get("mal_badge") == "Filler" else "Unknown")
                    is_filler = canon.lower() == "filler" or d_mal.get("mal_badge") == "Filler"

                    title_en = (
                        d_mal.get("title_en")
                        or d_afl.get("title_afl")
                        or d_tvm.get("tvmaze_title")
                        or d_imdb.get("imdb_title")
                        or f"Episode {ep_num}"
                    )
                    air_date = d_afl.get("air_date_afl") or d_tvm.get("tvmaze_airdate") or d_mal.get("air_date_mal") or ""

                    rec = EpisodeRecord(
                        series_key=cfg.key,
                        series_title=cfg.title,
                        episode=ep_num,
                        title_en=title_en,
                        title_jp=d_mal.get("title_jp") or "",
                        air_date=air_date,
                        canon_status=canon,
                        is_filler=is_filler,
                        imdb_episode_id=d_imdb.get("imdb_episode_id"),
                        imdb_rating=d_imdb.get("imdb_rating"),
                        imdb_votes=int(d_imdb.get("imdb_votes") or 0),
                        mal_score_5=d_mal.get("mal_score_5"),
                        mal_comments=int(d_mal.get("mal_comments") or 0),
                        sakuga_clips_count=int(d_sak.get("sakuga_clips_count") or 0),
                        sakuga_total_score=int(d_sak.get("sakuga_total_score") or 0),
                        sakuga_max_score=int(d_sak.get("sakuga_max_score") or 0),
                        sakuga_animators=d_sak.get("sakuga_animators") or "",
                        sakuga_top_mp4=d_sak.get("sakuga_top_mp4") or "",
                        tvmaze_rating=d_tvm.get("tvmaze_rating"),
                        runtime_min=int(d_tvm.get("runtime_min") or 24),
                        synopsis=d_tvm.get("synopsis") or d_imdb.get("imdb_plot") or "",
                        official_stream_url=d_al.get("official_stream_url") or "",
                        thumbnail_url=d_al.get("thumbnail_url") or d_imdb.get("imdb_img") or d_tvm.get("tvmaze_img") or "",
                    )

                    # Comptage des sources distinctes renseignées
                    src_cnt = sum([
                        bool(d_afl),
                        bool(d_mal),
                        bool(d_imdb),
                        bool(d_tvm),
                        bool(d_al),
                        bool(d_sak),
                    ])
                    rec.sources_count = src_cnt
                    rec.shinobi_master_score, rec.tier = compute_shinobi_score(rec, series_imdb_mean, m_prior)
                    all_records.append(rec)

        return all_records, all_sakuga_posts


def compute_shinobi_score(rec: EpisodeRecord, series_imdb_mean: float, m_prior: float = 450.0) -> Tuple[float, str]:
    """
    Calcule le Shinobi Master Score (/100) en fusionnant :
      - IMDb Bayésien + volume de votes (50 pts max)
      - MyAnimeList Poll (/5) + discussions forum (22 pts max)
      - Excellence d'animation Sakugabooru (18 pts max)
      - Canon / Pertinence narrative + TVMaze (10 pts max)
    """
    # 1. Composante IMDb Bayésienne (0..50)
    if rec.imdb_rating is not None and rec.imdb_votes > 0:
        v = float(rec.imdb_votes)
        wr = (v / (v + m_prior)) * rec.imdb_rating + (m_prior / (v + m_prior)) * series_imdb_mean
        # Normalisation : 5.0 -> 10 pts, 9.9 -> 46 pts + bonus popularité votes (jusqu'à 4 pts)
        imdb_pts = max(0.0, min(46.0, ((wr - 4.5) / 5.4) * 46.0))
        vote_pop_bonus = min(4.0, math.log10(max(1.0, v)) * 0.95)
        comp_imdb = imdb_pts + vote_pop_bonus
    else:
        # Si IMDb est manquant sur une tranche de pagination, estimer fidèlement via MAL (/5) et TVMaze (/10)
        est_10 = (rec.mal_score_5 * 2.0) if rec.mal_score_5 is not None else (rec.tvmaze_rating or series_imdb_mean)
        comp_imdb = max(8.0, min(46.0, ((est_10 - 4.5) / 5.4) * 44.0)) + min(3.0, math.log10(rec.mal_comments + 10.0))

    # 2. Composante MyAnimeList Poll + Discussions (0..22)
    if rec.mal_score_5 is not None:
        mal_pts = max(0.0, min(18.0, ((rec.mal_score_5 - 2.0) / 3.0) * 18.0))
    else:
        # Estimation neutre calée sur IMDb si sondage absent sur anciens épisodes
        mal_pts = (comp_imdb / 50.0) * 15.0
    disc_bonus = min(4.0, math.log10(rec.mal_comments + 1.0) * 1.45)
    comp_mal = mal_pts + disc_bonus

    # 3. Composante Sakugabooru — Intensité d'animation & combats majeurs (0..18)
    if rec.sakuga_clips_count > 0:
        clip_pts = min(7.0, math.log2(rec.sakuga_clips_count + 1.0) * 2.4)
        score_pts = min(11.0, math.log10(rec.sakuga_total_score + 10.0) * 3.1)
        comp_sakuga = min(18.0, clip_pts + score_pts)
    else:
        comp_sakuga = 0.0

    # 4. Composante Canon & TVMaze (0..10)
    cs = rec.canon_status.lower()
    if "manga canon" in cs:
        canon_pts = 7.5
    elif "mixed" in cs:
        canon_pts = 5.5
    elif "anime canon" in cs:
        canon_pts = 4.5
    elif "filler" in cs:
        canon_pts = -4.0
    else:
        canon_pts = 3.0

    tvm_pts = min(2.5, ((rec.tvmaze_rating - 6.0) / 4.0) * 2.5) if rec.tvmaze_rating else 1.2
    comp_canon = canon_pts + tvm_pts

    raw_total = max(0.0, min(100.0, comp_imdb + comp_mal + comp_sakuga + comp_canon))
    score = round(raw_total, 2)

    if score >= 85.0:
        tier = "S+ (Chef-d'oeuvre Légendaire)"
    elif score >= 76.0:
        tier = "S (Incontournable)"
    elif score >= 66.0:
        tier = "A (Excellent)"
    elif score >= 52.0:
        tier = "B (Bon / Canon standard)"
    else:
        tier = "C (Secondaire / Filler)"

    return score, tier


def export_multisource_datasets(
    records: List[EpisodeRecord],
    sakuga_posts: List[Dict[str, Any]],
    out_dir: Path,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    dicts = [asdict(r) for r in records]
    fieldnames = list(EpisodeRecord.__dataclass_fields__.keys())

    # 1. Dataset intégral des 1 013 épisodes
    full_csv = out_dir / "all_1013_episodes_multisource.csv"
    with full_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(dicts)

    (out_dir / "all_1013_episodes_multisource.json").write_text(
        json.dumps(dicts, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # 2. Top 100 Global tous animes confondus
    ranked_all = sorted(dicts, key=lambda x: x["shinobi_master_score"], reverse=True)
    with (out_dir / "top_100_best_episodes_overall.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(ranked_all[:100])

    # 3. Top 30 par série
    per_series_top: Dict[str, List[Dict[str, Any]]] = {}
    for skey in ("naruto", "naruto_shippuden", "boruto"):
        sub = [d for d in ranked_all if d["series_key"] == skey]
        per_series_top[skey] = sub[:30]
        with (out_dir / f"top_30_{skey}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(sub[:30])

    # 4. Catalogue complet des séquences Sakuga (moments clés d'animation)
    sak_sorted = sorted(sakuga_posts, key=lambda x: x["score"], reverse=True)
    if sak_sorted:
        sak_fields = list(sak_sorted[0].keys())
        with (out_dir / "sakuga_key_moments_catalog.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=sak_fields)
            w.writeheader()
            w.writerows(sak_sorted)
        (out_dir / "sakuga_key_moments_catalog.json").write_text(
            json.dumps(sak_sorted, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    summary = {
        "total_episodes": len(dicts),
        "total_sakuga_sequences": len(sak_sorted),
        "series_breakdown": {
            skey: {
                "count": sum(1 for d in dicts if d["series_key"] == skey),
                "canon_count": sum(1 for d in dicts if d["series_key"] == skey and not d["is_filler"]),
                "filler_count": sum(1 for d in dicts if d["series_key"] == skey and d["is_filler"]),
                "top_5": [
                    {
                        "episode": x["episode"],
                        "title_en": x["title_en"],
                        "imdb_rating": x["imdb_rating"],
                        "imdb_votes": x["imdb_votes"],
                        "mal_score_5": x["mal_score_5"],
                        "sakuga_clips": x["sakuga_clips_count"],
                        "shinobi_master_score": x["shinobi_master_score"],
                        "tier": x["tier"],
                    }
                    for x in per_series_top[skey][:5]
                ],
            }
            for skey in ("naruto", "naruto_shippuden", "boruto")
        },
    }
    (out_dir / "dataset_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    scraper = ShinobiMultiSourceScraper()
    recs, sak_posts = scraper.collect_all(sakuga_pages=10)
    out = Path(__file__).resolve().parent / "data"
    summary = export_multisource_datasets(recs, sak_posts, out)
    print("\n[+] Dataset Multi-Sources exporté avec succès :")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

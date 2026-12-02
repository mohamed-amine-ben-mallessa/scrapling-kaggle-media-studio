#!/usr/bin/env python3
"""
multimanga_ranker.py — Moteur Universel Multi-Sources propulsé par Scrapling (FetcherSession)
pour Hunter x Hunter (2011) + les Mangas/Animes les plus recherchés et tendances de 2026
(Jujutsu Kaisen S1-S3, Bleach TYBW S1-S4, Solo Leveling, Dandadan, Frieren, Demon Slayer, Black Clover)
avec auto-découverte dynamique de n'importe quel autre anime (--discover "Titre").
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scrapling.fetchers import FetcherSession

BOT_UA = "TelegramBot (like TwitterBot)"


@dataclass
class AnimeTarget:
    key: str
    title: str
    imdb_id: str
    mal_id: Optional[int]
    mal_slug: str
    afl_slug: Optional[str]
    sakuga_tags: List[str]
    multi_season: bool = False
    only_years: Optional[List[str]] = None


CURATED_2026_TARGETS: List[AnimeTarget] = [
    AnimeTarget(
        key="hunter_x_hunter",
        title="Hunter x Hunter (2011)",
        imdb_id="tt2098220",
        mal_id=11061,
        mal_slug="Hunter_x_Hunter_2011",
        afl_slug="hunter-x-hunter",
        sakuga_tags=["hunter_x_hunter_2011"],
        multi_season=False,
    ),
    AnimeTarget(
        key="hunter_x_hunter_1999",
        title="Hunter x Hunter (1999 — Yorknew & Heaven's Arena)",
        imdb_id="tt0426719",
        mal_id=136,
        mal_slug="Hunter_x_Hunter",
        afl_slug=None,
        sakuga_tags=["hunter_x_hunter_1999", "hunter_x_hunter"],
        multi_season=False,
    ),
    AnimeTarget(
        key="one_piece_modern",
        title="One Piece (Wano Climax, Egghead & Elbaph 2022-2026)",
        imdb_id="tt0388629",
        mal_id=None,
        mal_slug="One_Piece",
        afl_slug="one-piece",
        sakuga_tags=["one_piece"],
        multi_season=False,
        only_years=["2022", "2023", "2024", "2025", "2026"],
    ),
    AnimeTarget(
        key="jujutsu_kaisen",
        title="Jujutsu Kaisen (S1-S3 Culling Game)",
        imdb_id="tt12343534",
        mal_id=40748,
        mal_slug="Jujutsu_Kaisen",
        afl_slug="jujutsu-kaisen",
        sakuga_tags=["jujutsu_kaisen_series"],
        multi_season=True,
    ),
    AnimeTarget(
        key="bleach_tybw",
        title="Bleach: Thousand-Year Blood War (Cours 1-4)",
        imdb_id="tt14986406",
        mal_id=41467,
        mal_slug="Bleach__Sennen_Kessen-hen",
        afl_slug=None,
        sakuga_tags=["bleach:_thousand_year_blood_war_arc", "bleach:_thousand_year_blood_war_arc_the_final_season"],
        multi_season=True,
    ),
    AnimeTarget(
        key="solo_leveling",
        title="Solo Leveling (S1-S2)",
        imdb_id="tt21209876",
        mal_id=52299,
        mal_slug="Ore_dake_Level_Up_na_Ken",
        afl_slug=None,
        sakuga_tags=["solo_leveling"],
        multi_season=True,
    ),
    AnimeTarget(
        key="dandadan",
        title="Dandadan",
        imdb_id="tt30217403",
        mal_id=57334,
        mal_slug="Dandadan",
        afl_slug="dandadan",
        sakuga_tags=["dandadan"],
        multi_season=True,
    ),
    AnimeTarget(
        key="frieren",
        title="Frieren: Beyond Journey's End (S1-S2)",
        imdb_id="tt22248376",
        mal_id=52991,
        mal_slug="Sousou_no_Frieren",
        afl_slug=None,
        sakuga_tags=["sousou_no_frieren_series"],
        multi_season=True,
    ),
    AnimeTarget(
        key="demon_slayer",
        title="Demon Slayer: Kimetsu no Yaiba",
        imdb_id="tt9335498",
        mal_id=38000,
        mal_slug="Kimetsu_no_Yaiba",
        afl_slug="demon-slayer-kimetsu-no-yaiba",
        sakuga_tags=["kimetsu_no_yaiba_series"],
        multi_season=True,
    ),
    AnimeTarget(
        key="black_clover",
        title="Black Clover",
        imdb_id="tt7441658",
        mal_id=34572,
        mal_slug="Black_Clover",
        afl_slug="black-clover",
        sakuga_tags=["black_clover"],
        multi_season=False,
    ),
]


@dataclass
class MultiAnimeEpisode:
    series_key: str
    series_title: str
    abs_episode: int
    season: int
    episode_in_season: int
    episode_code: str
    title: str
    air_year: str
    canon_status: str
    is_filler: bool
    imdb_episode_id: str
    imdb_rating: Optional[float]
    imdb_votes: int
    mal_score_5: Optional[float]
    mal_comments: int
    sakuga_clips_count: int
    sakuga_total_score: int
    sakuga_max_score: int
    sakuga_animators: str
    sakuga_top_mp4: str
    synopsis: str
    master_score: float
    tier: str


def auto_discover_target(query_name: str, s_web: Any) -> Optional[AnimeTarget]:
    """Découvre automatiquement l'ID IMDb, l'ID MAL et le tag Sakugabooru de n'importe quel anime."""
    q_enc = re.sub(r"\s+", "%20", query_name.strip())
    r_tv = s_web.get(f"https://api.tvmaze.com/singlesearch/shows?q={q_enc}")
    if r_tv.status != 200:
        return None
    tv = r_tv.json()
    imdb_id = (tv.get("externals") or {}).get("imdb")
    if not imdb_id:
        return None
    title = tv.get("name") or query_name

    # AniList -> MAL ID
    gql = """query ($q: String) { Media(search: $q, type: ANIME) { idMal title { romaji english } } }"""
    r_al = s_web.post("https://graphql.anilist.co", json={"query": gql, "variables": {"q": query_name}})
    mal_id = None
    romaji = query_name
    if r_al.status == 200:
        med = (r_al.json().get("data") or {}).get("Media") or {}
        mal_id = med.get("idMal")
        romaji = (med.get("title") or {}).get("romaji") or query_name

    slug_key = re.sub(r"[^a-z0-9]+", "_", query_name.lower()).strip("_")
    r_tag = s_web.get(f"https://www.sakugabooru.com/tag.json?name=*{slug_key}*&order=count&limit=3")
    sak_tags = [t["name"] for t in (r_tag.json() if r_tag.status == 200 else []) if t.get("count", 0) > 0][:2]
    if not sak_tags:
        sak_tags = [slug_key]

    return AnimeTarget(
        key=slug_key,
        title=title,
        imdb_id=imdb_id,
        mal_id=mal_id,
        mal_slug=re.sub(r"[^A-Za-z0-9]+", "_", romaji).strip("_"),
        afl_slug=slug_key.replace("_", "-"),
        sakuga_tags=sak_tags,
        multi_season=True,
    )


class MultiMangaScraper:
    def __init__(self, pause_s: float = 0.12) -> None:
        self.pause_s = pause_s

    def fetch_imdb_all_seasons(self, s_bot: Any, target: AnimeTarget) -> List[Dict[str, Any]]:
        base = f"https://www.imdb.com/title/{target.imdb_id}/episodes/"
        by_se: Dict[Tuple[int, int], Dict[str, Any]] = {}

        def _parse(resp: Any) -> Tuple[List[str], List[str]]:
            nd_txt = resp.css("script#__NEXT_DATA__::text").get()
            if not nd_txt:
                return [], []
            nd = json.loads(nd_txt)
            sec = nd.get("props", {}).get("pageProps", {}).get("contentData", {}).get("section", {})
            seasons = [str(x.get("value")) for x in sec.get("seasons", []) if x.get("value")]
            years = [str(x.get("value")) for x in sec.get("years", []) if x.get("value")]
            for it in sec.get("episodes", {}).get("items", []):
                if not isinstance(it, dict):
                    continue
                s_str = str(it.get("season") or "1").strip()
                e_str = str(it.get("episode") or "").strip()
                if not s_str.isdigit() or not e_str.isdigit():
                    continue
                sn, en = int(s_str), int(e_str)
                votes = int(it.get("voteCount") or 0)
                rt = it.get("aggregateRating")
                # Ignorer les futurs épisodes non diffusés sans note
                if rt is None and votes == 0:
                    continue
                key = (sn, en)
                if key not in by_se or votes >= by_se[key]["imdb_votes"]:
                    by_se[key] = {
                        "season": sn,
                        "episode_in_season": en,
                        "imdb_episode_id": it.get("id") or "",
                        "title": it.get("titleText") or f"Episode {en}",
                        "air_year": str(it.get("releaseYear") or ""),
                        "imdb_rating": float(rt) if rt else None,
                        "imdb_votes": votes,
                        "synopsis": (it.get("plot") or "").strip(),
                    }
            return seasons, years

        if target.only_years:
            for yr in target.only_years:
                ry = s_bot.get(f"{base}?year={yr}")
                if ry.status == 200:
                    _parse(ry)
                time.sleep(self.pause_s)
        else:
            r0 = s_bot.get(base)
            seasons, years = _parse(r0) if r0.status == 200 else ([], [])

            for sn in seasons:
                if not sn.isdigit():
                    continue
                rs = s_bot.get(f"{base}?season={sn}")
                if rs.status == 200:
                    _parse(rs)
                time.sleep(self.pause_s)

            # Pour les séries à saison unique très longue (>50 ép., ex: Hunter x Hunter 148 ép.), paginer aussi par année
            if len([s for s in seasons if s.isdigit()]) <= 2:
                for yr in years:
                    if not yr.isdigit():
                        continue
                    ry = s_bot.get(f"{base}?year={yr}")
                    if ry.status == 200:
                        _parse(ry)
                    time.sleep(self.pause_s)

        sorted_eps = [by_se[k] for k in sorted(by_se.keys())]
        # Si série à numérotation continue (ex: HxH 2011, HxH 1999, One Piece), respecter le numéro d'épisode réel
        distinct_seasons = {x["season"] for x in sorted_eps}
        for idx, item in enumerate(sorted_eps, start=1):
            if not target.multi_season and (len(distinct_seasons) == 1 or target.only_years):
                item["abs_episode"] = item["episode_in_season"]
                item["episode_code"] = f"E{item['episode_in_season']:03d}"
            elif not target.multi_season:
                item["abs_episode"] = idx
                item["episode_code"] = f"E{idx:03d}"
            else:
                item["abs_episode"] = idx
                item["episode_code"] = f"S{item['season']:02d}E{item['episode_in_season']:02d}"
        return sorted_eps

    def fetch_mal_polls(self, s_web: Any, target: AnimeTarget, max_eps: int = 200) -> Dict[int, Dict[str, Any]]:
        out: Dict[int, Dict[str, Any]] = {}
        if not target.mal_id:
            return out
        offset = 0
        while offset < max_eps:
            url = f"https://myanimelist.net/anime/{target.mal_id}/{target.mal_slug}/episode?offset={offset}"
            resp = s_web.get(url)
            if resp.status != 200:
                break
            rows = resp.css("tr.episode-list-data")
            if not rows:
                break
            for row in rows:
                ep_raw = row.css("td.episode-number::attr(data-raw)").get() or row.css("td.episode-number::text").get()
                if not ep_raw or not str(ep_raw).strip().isdigit():
                    continue
                ep_n = int(str(ep_raw).strip())
                poll_raw = row.css("td.episode-poll::attr(data-raw)").get()
                sc = float(poll_raw) if poll_raw and re.match(r"^\d+(\.\d+)?$", str(poll_raw)) and float(poll_raw) > 0 else None
                disc_txt = "".join(row.css("td.episode-discussion a::text").getall()).strip()
                dm = re.search(r"(\d+)", disc_txt.replace(",", ""))
                out[ep_n] = {
                    "mal_title": (row.css("td.episode-title a.fw-b::text").get() or "").strip(),
                    "mal_score_5": round(sc, 2) if sc else None,
                    "mal_comments": int(dm.group(1)) if dm else 0,
                }
            if len(rows) < 100:
                break
            offset += 100
            time.sleep(self.pause_s)
        return out

    def fetch_afl(self, s_web: Any, target: AnimeTarget) -> Dict[int, str]:
        out: Dict[int, str] = {}
        if not target.afl_slug:
            return out
        resp = s_web.get(f"https://www.animefillerlist.com/shows/{target.afl_slug}")
        if resp.status != 200:
            return out
        for tr in resp.css("table.EpisodeList tbody tr"):
            tds = tr.css("td")
            if len(tds) >= 3:
                ep_s = "".join(tds[0].css("::text").getall()).strip()
                if ep_s.isdigit():
                    out[int(ep_s)] = "".join(tds[2].css("::text").getall()).strip() or "Manga Canon"
        return out

    def fetch_sakuga(
        self, s_web: Any, target: AnimeTarget, max_pages_per_tag: int = 6
    ) -> Tuple[Dict[int, Dict[str, Any]], List[Dict[str, Any]]]:
        by_ep: Dict[int, List[Dict[str, Any]]] = {}
        flat: List[Dict[str, Any]] = []
        seen_ids: set[int] = set()
        meta_skip = {
            "animated", "fighting", "effects", "debris", "smoke", "fire", "lightning",
            "background_animation", "character_acting", "liquid", "explosions", "sparks",
            "smears", "impact_frames", "cgi", "3d_background", "creatures", "running",
            "weapons", "blood", "hair", "fabric", "beams", "presumed", "rotation",
            *[t.lower() for t in target.sakuga_tags],
        }

        for tag in target.sakuga_tags:
            for page in range(1, max_pages_per_tag + 1):
                resp = s_web.get(f"https://www.sakugabooru.com/post.json?limit=100&page={page}&tags={tag}+order:score")
                if resp.status != 200:
                    break
                posts = resp.json()
                if not posts:
                    break
                for p in posts:
                    pid = int(p.get("id") or 0)
                    if pid in seen_ids or p.get("rating") != "s":
                        continue
                    f_url = str(p.get("file_url") or "")
                    if not f_url.endswith((".mp4", ".webm")):
                        continue
                    src = str(p.get("source") or "")
                    tags_s = str(p.get("tags") or "")
                    if "_movie" in tags_s or "_0" in tags_s or "ncop" in src.lower() or "nced" in src.lower():
                        continue
                    m_ep = re.search(r"#0*(\d{1,4})\b", src)
                    if not m_ep:
                        continue
                    ep_n = int(m_ep.group(1))
                    seen_ids.add(pid)
                    anims = [
                        t.replace("_", " ").title()
                        for t in tags_s.split()
                        if t not in meta_skip and "kaisen" not in t and "hunter" not in t and "bleach" not in t and "frieren" not in t and "kimetsu" not in t and len(t) > 3
                    ][:4]
                    entry = {
                        "series_key": target.key,
                        "series_title": target.title,
                        "episode": ep_n,
                        "post_id": pid,
                        "score": int(p.get("score") or 0),
                        "source_note": src,
                        "file_url": f_url,
                        "animators": ", ".join(anims),
                    }
                    flat.append(entry)
                    by_ep.setdefault(ep_n, []).append(entry)
                if len(posts) < 100:
                    break
                time.sleep(self.pause_s)

        agg: Dict[int, Dict[str, Any]] = {}
        for ep_n, items in by_ep.items():
            items.sort(key=lambda x: x["score"], reverse=True)
            mp4s = [x["file_url"] for x in items if x["file_url"].endswith(".mp4")]
            anims_u: List[str] = []
            for it in items:
                for a in [z.strip() for z in it["animators"].split(",") if z.strip()]:
                    if a not in anims_u:
                        anims_u.append(a)
            agg[ep_n] = {
                "sakuga_clips_count": len(items),
                "sakuga_total_score": sum(max(0, x["score"]) for x in items),
                "sakuga_max_score": max(0, items[0]["score"]),
                "sakuga_animators": ", ".join(anims_u[:5]),
                "sakuga_top_mp4": mp4s[0] if mp4s else items[0]["file_url"],
            }
        return agg, flat

    def run(
        self,
        targets: List[AnimeTarget],
        extra_discover_names: Optional[List[str]] = None,
    ) -> Tuple[List[MultiAnimeEpisode], List[Dict[str, Any]]]:
        all_eps: List[MultiAnimeEpisode] = []
        all_sak: List[Dict[str, Any]] = []

        with FetcherSession(impersonate="chrome", stealthy_headers=True, timeout=25) as s_web, \
             FetcherSession(stealthy_headers=False, headers={"User-Agent": BOT_UA, "Accept-Language": "en-US,en;q=0.9"}, timeout=25) as s_bot:

            active_targets = list(targets)
            for q in extra_discover_names or []:
                disc = auto_discover_target(q, s_web)
                if disc:
                    print(f"[+] Auto-découvert : {disc.title} (IMDb={disc.imdb_id}, MAL={disc.mal_id}, Sakuga={disc.sakuga_tags})")
                    active_targets.append(disc)

            for tgt in active_targets:
                print(f"\n[*] Analyse Multi-Sources : {tgt.title} ({tgt.imdb_id})...")
                imdb_eps = self.fetch_imdb_all_seasons(s_bot, tgt)
                mal_map = self.fetch_mal_polls(s_web, tgt, max_eps=max(200, len(imdb_eps) + 20))
                afl_map = self.fetch_afl(s_web, tgt)
                sak_map, sak_posts = self.fetch_sakuga(s_web, tgt)
                all_sak.extend(sak_posts)

                print(
                    f"    IMDb={len(imdb_eps)} ép. | MAL={len(mal_map)} | AFL={len(afl_map)} | "
                    f"Sakugabooru={len(sak_posts)} séquences ({len(sak_map)} ép.)"
                )

                rated = [x["imdb_rating"] for x in imdb_eps if x.get("imdb_rating")]
                c_mean = sum(rated) / len(rated) if rated else 8.0
                m_prior = 600.0

                for ie in imdb_eps:
                    abs_n = ie["abs_episode"]
                    in_s = ie["episode_in_season"]
                    d_mal = mal_map.get(abs_n) or (mal_map.get(in_s) if ie["season"] == 1 else {}) or {}
                    canon = afl_map.get(abs_n) or "Manga Canon"
                    is_filler = canon.lower() == "filler"
                    # Correspondance Sakuga par numéro absolu, sinon par numéro de saison
                    d_sak = sak_map.get(abs_n) or sak_map.get(in_s) or {}

                    rt = ie.get("imdb_rating")
                    v = float(ie.get("imdb_votes") or 0)
                    if rt is not None and v > 0:
                        wr = (v / (v + m_prior)) * rt + (m_prior / (v + m_prior)) * c_mean
                        comp_imdb = max(0.0, min(52.0, ((wr - 4.5) / 5.4) * 52.0)) + min(5.0, math.log10(max(1.0, v)) * 1.1)
                    else:
                        comp_imdb = 30.0

                    ms5 = d_mal.get("mal_score_5")
                    if ms5:
                        comp_mal = max(0.0, min(16.0, ((ms5 - 2.0) / 3.0) * 16.0))
                    else:
                        comp_mal = (comp_imdb / 57.0) * 14.0
                    comp_mal += min(3.0, math.log10(int(d_mal.get("mal_comments") or 0) + 1.0))

                    sc_cnt = int(d_sak.get("sakuga_clips_count") or 0)
                    sc_tot = int(d_sak.get("sakuga_total_score") or 0)
                    comp_sak = min(18.0, math.log2(sc_cnt + 1.0) * 2.5 + math.log10(sc_tot + 10.0) * 2.8) if sc_cnt > 0 else 0.0

                    comp_canon = -5.0 if is_filler else 6.0
                    # Si Sakugabooru est masqué pour toute la série (ex: HxH 2011 sous restriction Nippon TV),
                    # renormaliser proprement les 18 pts Sakuga sur IMDb + MAL + Popularité des votes :
                    if len(sak_map) == 0:
                        base_crit = (comp_imdb + comp_mal) * (94.0 / 76.0)
                        score = round(max(0.0, min(100.0, base_crit + comp_canon)), 2)
                    else:
                        score = round(max(0.0, min(100.0, comp_imdb + comp_mal + comp_sak + comp_canon)), 2)

                    if score >= 86.0:
                        tier = "S+ (Chef-d'oeuvre Légendaire)"
                    elif score >= 77.0:
                        tier = "S (Incontournable)"
                    elif score >= 67.0:
                        tier = "A (Excellent)"
                    else:
                        tier = "B/C"

                    all_eps.append(
                        MultiAnimeEpisode(
                            series_key=tgt.key,
                            series_title=tgt.title,
                            abs_episode=abs_n,
                            season=ie["season"],
                            episode_in_season=in_s,
                            episode_code=ie["episode_code"],
                            title=d_mal.get("mal_title") or ie["title"],
                            air_year=ie["air_year"],
                            canon_status=canon,
                            is_filler=is_filler,
                            imdb_episode_id=ie["imdb_episode_id"],
                            imdb_rating=rt,
                            imdb_votes=int(v),
                            mal_score_5=ms5,
                            mal_comments=int(d_mal.get("mal_comments") or 0),
                            sakuga_clips_count=sc_cnt,
                            sakuga_total_score=sc_tot,
                            sakuga_max_score=int(d_sak.get("sakuga_max_score") or 0),
                            sakuga_animators=d_sak.get("sakuga_animators") or "",
                            sakuga_top_mp4=d_sak.get("sakuga_top_mp4") or "",
                            synopsis=ie["synopsis"],
                            master_score=score,
                            tier=tier,
                        )
                    )

        return all_eps, all_sak


def export_multimanga_data(
    episodes: List[MultiAnimeEpisode],
    sakuga_posts: List[Dict[str, Any]],
    out_dir: Path,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [asdict(e) for e in episodes]
    fields = list(MultiAnimeEpisode.__dataclass_fields__.keys())

    with (out_dir / "all_trending_mangas_episodes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    (out_dir / "all_trending_mangas_episodes.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    ranked = sorted(rows, key=lambda x: x["master_score"], reverse=True)
    with (out_dir / "top_100_trending_best_episodes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(ranked[:100])

    # Export dédié Hunter x Hunter (148 ép.)
    hxh = [r for r in ranked if r["series_key"] == "hunter_x_hunter"]
    with (out_dir / "top_hunter_x_hunter_episodes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(hxh)

    sak_sorted = sorted(sakuga_posts, key=lambda x: x["score"], reverse=True)
    if sak_sorted:
        with (out_dir / "sakuga_multimanga_catalog.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(sak_sorted[0].keys()))
            w.writeheader()
            w.writerows(sak_sorted)
        (out_dir / "sakuga_multimanga_catalog.json").write_text(
            json.dumps(sak_sorted, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    series_keys = list(dict.fromkeys(r["series_key"] for r in rows))
    summary = {
        "total_series": len(series_keys),
        "total_episodes_indexed": len(rows),
        "total_sakuga_sequences": len(sak_sorted),
        "top_by_series": {
            sk: [
                {
                    "code": x["episode_code"],
                    "abs_ep": x["abs_episode"],
                    "title": x["title"],
                    "imdb_rating": x["imdb_rating"],
                    "imdb_votes": x["imdb_votes"],
                    "sakuga_clips": x["sakuga_clips_count"],
                    "master_score": x["master_score"],
                }
                for x in [r for r in ranked if r["series_key"] == sk][:5]
            ]
            for sk in series_keys
        },
    }
    (out_dir / "multimanga_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--discover", nargs="*", default=[], help="Titres supplémentaires à auto-découvrir.")
    p.add_argument("-o", "--out-dir", type=Path, default=Path(__file__).resolve().parent / "data")
    args = p.parse_args()

    scraper = MultiMangaScraper()
    eps, saks = scraper.run(CURATED_2026_TARGETS, extra_discover_names=args.discover)
    summary = export_multimanga_data(eps, saks, args.out_dir)
    print("\n[+] Résumé Multi-Mangas exporté :")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

#!/usr/bin/env python3
"""
ig_scrapling.py — Bibliothèque réutilisable d'extraction et téléchargement Instagram
propulsée par Scrapling (FetcherSession + StealthySession).

Référence Scrapling : https://github.com/D4Vinci/Scrapling
"""

from __future__ import annotations

import csv
import html
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from scrapling.fetchers import FetcherSession, StealthySession

try:  # installed package / repo-root import
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger
except ModuleNotFoundError:  # flat-script execution: python Instagrapling/ig_scrapling.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scrapling_studio.http import RateLimiter, fetch_with_retry
    from scrapling_studio.logging_utils import get_logger

# Instagram tolère mal les rafales anonymes : minimum 2 s entre deux requêtes par hôte.
_IG_LIMITER = RateLimiter(min_interval=2.0)
_LOG = get_logger("instagrapling.ig_scrapling")

BOT_UA = "TelegramBot (like TwitterBot)"
CF_PROFILE_DIR = "/tmp/scrapling_cf_profile"

# Requêtes GraphQL Instagram (catalogue Polaris Nov 2026, utilisées si --sessionid fourni)
IG_APP_ID = "936619743392459"
DOC_ID_PROFILE_REELS_INIT = "28662115313489455"
DOC_ID_PROFILE_REELS_NEXT = "28937525862583478"


@dataclass
class VideoItem:
    shortcode: str
    url: str
    owner: Optional[str] = None
    title: Optional[str] = None
    caption: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    duration_s: Optional[float] = None
    view_count: Optional[int] = None
    like_count: Optional[int] = None
    comment_count: Optional[int] = None
    thumbnail_url: Optional[str] = None
    video_urls: List[str] = field(default_factory=list)
    source_method: str = "ig_embed"


def extract_shortcode(url_or_code: str) -> str:
    """Extrait le shortcode depuis une URL Instagram (/reel/, /reels/, /p/) ou un code brut."""
    s = url_or_code.strip()
    m = re.search(r"instagram\.com/(?:[^/?#]+/)?(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", s):
        return s
    raise ValueError(f"Impossible d'extraire un shortcode Instagram valide depuis : {url_or_code!r}")


def extract_username(url_or_handle: str) -> str:
    """Extrait le nom d'utilisateur depuis une URL de profil Instagram ou @handle."""
    s = url_or_handle.strip()
    if s.startswith("@"):
        return s[1:].strip("/")
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", s)
    if m:
        candidate = m.group(1)
        if candidate.lower() not in {"reel", "reels", "p", "tv", "stories", "explore", "accounts"}:
            return candidate
    if re.fullmatch(r"[A-Za-z0-9._]{1,40}", s):
        return s
    raise ValueError(f"Impossible d'extraire un nom de créateur valide depuis : {url_or_handle!r}")


def _decode_context_json(html_text: str) -> Optional[Dict[str, Any]]:
    marker = '"contextJSON":'
    idx = html_text.find(marker)
    if idx == -1:
        return None
    raw_str, _ = json.JSONDecoder().raw_decode(html_text, idx + len(marker))
    if not raw_str or not isinstance(raw_str, str):
        return None
    return json.loads(raw_str)


class _ThreadedStealthProxy:
    """Exécute StealthySession (Playwright Sync API) sur un thread dédié unique
    afin d'être 100 % compatible avec la boucle asyncio des Notebooks Jupyter / Kaggle / Colab."""

    def __init__(self, **session_kwargs: Any) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="instagrapling-stealth")
        self._cm = StealthySession(**session_kwargs)
        self._session = self._executor.submit(self._cm.__enter__).result()

    def fetch(self, *args: Any, **kwargs: Any) -> Any:
        return self._executor.submit(self._session.fetch, *args, **kwargs).result()

    def close(self) -> None:
        try:
            self._executor.submit(self._cm.__exit__, None, None, None).result(timeout=20)
        finally:
            self._executor.shutdown(wait=True)


class InstagramScraplingClient:
    """
    Client unifié utilisant :
    1) FetcherSession (HTTP rapide + empreinte TLS Chrome) pour les embeds Instagram et le CDN vidéo.
    2) StealthySession (navigateur furtif + résolution automatique Cloudflare Turnstile)
       pour l'énumération complète des profils sans login et le contournement des embeds bloqués (copyright_blocked).
    """

    def __init__(
        self,
        sessionid: Optional[str] = None,
        cf_profile_dir: str = CF_PROFILE_DIR,
        headless: bool = True,
    ) -> None:
        self.sessionid = sessionid
        self.cf_profile_dir = cf_profile_dir
        self.headless = headless
        self._stack = ExitStack()
        self._lock = threading.Lock()
        self._stealth_lock = threading.Lock()
        self._tls = threading.local()
        self._stealth_session: Any = None

    def __enter__(self) -> "InstagramScraplingClient":
        self._stack.__enter__()
        self._get_bot_session()
        self._get_cdn_session()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._stack.__exit__(exc_type, exc_val, exc_tb)
        self._stealth_session = None

    def _get_bot_session(self) -> Any:
        sess = getattr(self._tls, "bot_session", None)
        if sess is None:
            cm = FetcherSession(
                stealthy_headers=False,
                follow_redirects=False,
                headers={
                    "User-Agent": BOT_UA,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                },
                timeout=30,
            )
            with self._lock:
                sess = self._stack.enter_context(cm)
            self._tls.bot_session = sess
        return sess

    def _get_cdn_session(self) -> Any:
        sess = getattr(self._tls, "cdn_session", None)
        if sess is None:
            cm = FetcherSession(
                impersonate="chrome",
                stealthy_headers=True,
                timeout=60,
            )
            with self._lock:
                sess = self._stack.enter_context(cm)
            self._tls.cdn_session = sess
        return sess

    def _get_stealth_session(self) -> Any:
        with self._stealth_lock:
            if self._stealth_session is None:
                is_root = hasattr(os, "geteuid") and os.geteuid() == 0
                extra_flags = ["--no-sandbox", "--disable-setuid-sandbox"] if is_root else None
                kwargs: Dict[str, Any] = dict(
                    headless=self.headless,
                    solve_cloudflare=True,
                    block_ads=True,
                    user_data_dir=self.cf_profile_dir,
                    extra_flags=extra_flags,
                    timeout=180000,
                )
                proxy = _ThreadedStealthProxy(**kwargs)
                with self._lock:
                    self._stack.callback(proxy.close)
                self._stealth_session = proxy
            return self._stealth_session

    def _stealth_fetch_retry(self, url: str, page_action: Any = None) -> Any:
        stealth = self._get_stealth_session()
        last_exc: Optional[Exception] = None
        for attempt in range(2):
            try:
                if page_action is not None:
                    return stealth.fetch(url, page_action=page_action)
                return stealth.fetch(url)
            except Exception as exc:
                last_exc = exc
                if attempt == 0:
                    time.sleep(2.5)
        assert last_exc is not None
        raise last_exc

    def resolve_video(self, shortcode_or_url: str, fetch_og: bool = False) -> VideoItem:
        """
        Résout les métadonnées et l'URL directe du fichier MP4 d'un Reel ou Post vidéo.
        Tente d'abord la voie rapide (FetcherSession sur /embed/captioned/), puis bascule
        automatiquement sur StealthySession si l'embed est restreint (ex: copyright_blocked).
        """
        bot_sess = self._get_bot_session()
        shortcode = extract_shortcode(shortcode_or_url)
        canonical_url = f"https://www.instagram.com/reel/{shortcode}/"

        og_title: Optional[str] = None
        if fetch_og:
            try:
                main_page = fetch_with_retry(
                    bot_sess,
                    canonical_url,
                    timeout=30,
                    limiter=_IG_LIMITER,
                    logger=_LOG,
                )
                if main_page.status == 200:
                    og_title = main_page.css('meta[property="og:title"]::attr(content)').get()
            except Exception as exc:
                _LOG.debug("og:title lookup failed for %s: %s", shortcode, exc)

        embed_url = f"https://www.instagram.com/reel/{shortcode}/embed/captioned/"
        embed_resp = fetch_with_retry(
            bot_sess,
            embed_url,
            timeout=30,
            limiter=_IG_LIMITER,
            logger=_LOG,
        )

        item = VideoItem(shortcode=shortcode, url=canonical_url, title=og_title)

        if embed_resp.status == 200:
            html_text = embed_resp.body.decode("utf-8", errors="ignore")
            ctx = _decode_context_json(html_text) or {}
            gql = ctx.get("gql_data", {})
            media = gql.get("shortcode_media") or gql.get("xdt_shortcode_media") or {}

            if media:
                item.owner = media.get("owner", {}).get("username")
                dims = media.get("dimensions") or {}
                item.width = dims.get("width")
                item.height = dims.get("height")
                item.duration_s = media.get("video_duration")
                item.view_count = media.get("video_view_count")
                item.like_count = media.get("edge_liked_by", {}).get("count")
                item.comment_count = media.get("edge_media_to_comment", {}).get("count")
                item.thumbnail_url = media.get("display_url") or media.get("thumbnail_src")
                cap_edges = media.get("edge_media_to_caption", {}).get("edges", [])
                if cap_edges:
                    item.caption = cap_edges[0].get("node", {}).get("text")

                # Cas 1 : Vidéo directe
                if media.get("video_url"):
                    item.video_urls = [media["video_url"]]
                    item.source_method = "ig_embed"
                    return item

                # Cas 2 : Carrousel (Sidecar) contenant une ou plusieurs vidéos
                sidecar_edges = media.get("edge_sidecar_to_children", {}).get("edges", [])
                sidecar_vids = [
                    e["node"]["video_url"]
                    for e in sidecar_edges
                    if e.get("node", {}).get("is_video") and e.get("node", {}).get("video_url")
                ]
                if sidecar_vids:
                    item.video_urls = sidecar_vids
                    item.source_method = "ig_embed_sidecar"
                    return item

                # Si ce n'est pas une vidéo du tout (simple photo sans vidéo)
                if media.get("__typename") == "GraphImage" and not media.get("is_video"):
                    raise ValueError(f"La publication {shortcode} est une image fixe (GraphImage), pas une vidéo.")

        # Cas 3 : Fallback via StealthySession (ex: copyright_blocked sur l'embed Instagram)
        mirror_page = self._stealth_fetch_retry(f"https://imginn.com/p/{shortcode}/")
        if mirror_page.status == 200:
            srcs: List[str] = []
            for v_src in mirror_page.css("video::attr(src), video source::attr(src)").getall():
                if v_src and ".mp4" in v_src:
                    srcs.append(html.unescape(v_src))
            if not srcs:
                for dl_href in mirror_page.css("a.download::attr(href), .downloads a::attr(href)").getall():
                    if dl_href and ".mp4" in dl_href:
                        clean_href = re.sub(r"&dl=1$", "", html.unescape(dl_href))
                        srcs.append(clean_href)
            # Déduplication tout en gardant l'ordre
            unique_srcs = list(dict.fromkeys(srcs))
            if unique_srcs:
                item.video_urls = unique_srcs
                item.source_method = "stealth_cloudflare_fallback"
                return item
        elif mirror_page.status == 410:
            raise RuntimeError(
                f"Contenu restreint sur Instagram (limite d'âge / audience privée) ou supprimé pour {shortcode} "
                f"(fournir IG_SESSIONID / --sessionid d'un compte autorisé)."
            )

        raise RuntimeError(f"Impossible de récupérer le flux MP4 pour {shortcode}.")

    def download_video_item(
        self,
        item: VideoItem,
        output_dir: Path,
        filename_prefix: str = "",
        skip_existing: bool = True,
    ) -> List[Path]:
        """
        Télécharge le(s) fichier(s) MP4 d'un VideoItem vers output_dir via FetcherSession
        avec empreinte TLS Chrome et écriture atomique (.part -> .mp4).
        """
        cdn_sess = self._get_cdn_session()
        output_dir.mkdir(parents=True, exist_ok=True)
        saved_paths: List[Path] = []

        if not item.video_urls:
            item = self.resolve_video(item.shortcode)

        multi = len(item.video_urls) > 1
        for idx, v_url in enumerate(item.video_urls, start=1):
            suffix = f"_{idx}" if multi else ""
            fname = f"{filename_prefix}{item.shortcode}{suffix}.mp4"
            out_path = output_dir / fname

            if skip_existing and out_path.exists() and out_path.stat().st_size > 1024:
                saved_paths.append(out_path)
                continue

            resp = fetch_with_retry(
                cdn_sess,
                v_url,
                headers={"Referer": "https://www.instagram.com/"},
                timeout=60,
                limiter=_IG_LIMITER,
                logger=_LOG,
            )
            if resp.status != 200:
                raise RuntimeError(f"Échec HTTP {resp.status} lors du téléchargement CDN de {item.shortcode}")

            data = resp.body
            if len(data) < 1024 or b"ftyp" not in data[:64]:
                raise RuntimeError(f"Flux invalide (en-tête MP4 ftyp manquant) pour {item.shortcode}")

            tmp_path = out_path.with_suffix(".mp4.part")
            tmp_path.write_bytes(data)
            tmp_path.replace(out_path)
            saved_paths.append(out_path)

        return saved_paths

    def fetch_profile_summary(self, username: str) -> Dict[str, Any]:
        """Récupère les métadonnées publiques de base du créateur via l'embed de profil Instagram."""
        bot_sess = self._get_bot_session()
        resp = fetch_with_retry(
            bot_sess,
            f"https://www.instagram.com/{username}/embed/",
            timeout=30,
            limiter=_IG_LIMITER,
            logger=_LOG,
        )
        summary: Dict[str, Any] = {
            "username": username,
            "full_name": None,
            "owner_id": None,
            "followers_count": None,
            "posts_count": None,
            "embed_video_shortcodes": [],
        }
        if resp.status == 200:
            ctx = _decode_context_json(resp.body.decode("utf-8", errors="ignore")) or {}
            c = ctx.get("context", {})
            summary["full_name"] = c.get("full_name")
            summary["owner_id"] = str(c.get("owner_id")) if c.get("owner_id") else None
            summary["followers_count"] = c.get("followers_count")
            summary["posts_count"] = c.get("posts_count")
            embed_vids = []
            for entry in c.get("graphql_media", []):
                m = entry.get("shortcode_media", entry)
                if m.get("is_video") and m.get("shortcode"):
                    embed_vids.append(m["shortcode"])
            summary["embed_video_shortcodes"] = embed_vids
        return summary

    def _enumerate_via_authenticated_graphql(
        self, username: str, owner_id: str, max_videos: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Énumération directe via GraphQL Instagram si un cookie sessionid est fourni."""
        assert self.sessionid is not None
        results: List[Dict[str, Any]] = []
        seen: set[str] = set()

        with FetcherSession(impersonate="chrome", stealthy_headers=False, follow_redirects=False) as s:
            r0 = s.get(
                f"https://www.instagram.com/{username}/",
                cookies={"sessionid": self.sessionid},
            )
            html0 = r0.body.decode("utf-8", errors="ignore")
            csrf = r0.cookies.get("csrftoken", "missing")
            lsd_m = re.search(r'"LSD",\[\],\{"token":"([^"]+)"', html0)
            lsd = lsd_m.group(1) if lsd_m else "AVqbxe3J_YA"

            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Content-Type": "application/x-www-form-urlencoded",
                "X-IG-App-ID": IG_APP_ID,
                "X-CSRFToken": csrf,
                "X-FB-LSD": lsd,
                "X-ASBD-ID": "129477",
                "Sec-Fetch-Site": "same-origin",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Dest": "empty",
                "Origin": "https://www.instagram.com",
                "Referer": f"https://www.instagram.com/{username}/reels/",
            }
            cookies = {"sessionid": self.sessionid, "csrftoken": csrf}

            cursor: Optional[str] = None
            is_first = True
            while True:
                if is_first:
                    doc_id = DOC_ID_PROFILE_REELS_INIT
                    variables = {
                        "__relay_internal__pv__PolarisShortDramaEnabledrelayprovider": True,
                        "data": {"include_feed_video": True, "page_size": 12, "target_user_id": owner_id},
                        "user_id": owner_id,
                    }
                    is_first = False
                else:
                    doc_id = DOC_ID_PROFILE_REELS_NEXT
                    variables = {
                        "__relay_internal__pv__PolarisShortDramaEnabledrelayprovider": True,
                        "after": cursor,
                        "data": {"include_feed_video": True, "page_size": 12, "target_user_id": owner_id},
                        "first": 12,
                        "id": owner_id,
                    }

                resp = s.post(
                    "https://www.instagram.com/graphql/query",
                    headers=headers,
                    cookies=cookies,
                    data={"lsd": lsd, "variables": json.dumps(variables), "doc_id": doc_id},
                )
                if resp.status != 200:
                    break
                payload = json.loads(resp.body.decode("utf-8", errors="ignore"))
                conn = (
                    payload.get("data", {}).get("xdt_api__v1__clips__user__connection_v2")
                    or {}
                )
                for edge in conn.get("edges") or []:
                    media = (edge.get("node") or {}).get("media") or {}
                    code = media.get("code") or media.get("shortcode")
                    if code and code not in seen:
                        seen.add(code)
                        results.append(
                            {
                                "shortcode": code,
                                "url": f"https://www.instagram.com/reel/{code}/",
                                "like_count": media.get("like_count"),
                                "comment_count": media.get("comment_count"),
                                "view_count": media.get("play_count") or media.get("view_count"),
                            }
                        )
                        if max_videos and len(results) >= max_videos:
                            return results
                page_info = conn.get("page_info") or {}
                if not page_info.get("has_next_page") or not page_info.get("end_cursor"):
                    break
                cursor = page_info["end_cursor"]
                time.sleep(0.4)

        return results

    def enumerate_profile_videos(
        self,
        username_or_url: str,
        max_pages: int = 100,
    ) -> Dict[str, Any]:
        """
        Énumère l'ensemble des vidéos / Reels publics d'un créateur Instagram.
        Retourne un dictionnaire contenant les infos du profil et la liste complète `videos`.
        """
        username = extract_username(username_or_url)
        summary = self.fetch_profile_summary(username)

        # Mode authentifié optionnel si sessionid est fourni
        if self.sessionid and summary.get("owner_id"):
            gql_videos = self._enumerate_via_authenticated_graphql(username, summary["owner_id"])
            if gql_videos:
                summary["videos"] = gql_videos
                summary["total_videos_found"] = len(gql_videos)
                return summary

        # Mode anonyme par défaut : StealthySession + pagination complète /api/reels/
        self._get_stealth_session()

        def paginate_reels_action(page) -> None:
            page.evaluate(
                f"""async () => {{
                    const initialItems = Array.from(document.querySelectorAll('.items .item')).map(el => {{
                        const a = el.querySelector('a[href^="/p/"]');
                        const code = a ? a.getAttribute('href').split('/')[2] : null;
                        const img = el.querySelector('img');
                        const spans = el.querySelectorAll('.stats span');
                        return {{
                            code,
                            thumb: img ? img.getAttribute('src') : null,
                            likeCount: spans[0] ? spans[0].innerText.trim() : null,
                            commentCount: spans[1] ? spans[1].innerText.trim() : null
                        }};
                    }}).filter(x => x.code);

                    const btn = document.querySelector('.load-more');
                    let extraItems = [];
                    let pagesFetched = 0;
                    let hasMore = false;

                    if (btn && btn.dataset.cursor && btn.dataset.id) {{
                        const id = btn.dataset.id;
                        let cursor = btn.dataset.cursor;
                        while (cursor && pagesFetched < {int(max_pages)}) {{
                            await new Promise(r => setTimeout(r, 320));
                            let resp = await fetch('/api/reels/?id=' + encodeURIComponent(id) + '&cursor=' + encodeURIComponent(cursor));
                            if (resp.status === 429) {{
                                await new Promise(r => setTimeout(r, 2500));
                                resp = await fetch('/api/reels/?id=' + encodeURIComponent(id) + '&cursor=' + encodeURIComponent(cursor));
                            }}
                            if (resp.status !== 200) break;
                            const data = await resp.json();
                            pagesFetched++;
                            if (data.items && data.items.length) {{
                                extraItems.push(...data.items);
                            }}
                            hasMore = Boolean(data.hasNext && data.cursor);
                            if (!hasMore) break;
                            cursor = data.cursor;
                        }}
                    }}

                    const script = document.createElement('script');
                    script.id = 'scrapling-reels-payload';
                    script.type = 'application/json';
                    script.textContent = JSON.stringify({{
                        initialItems,
                        extraItems,
                        pagesFetched,
                        hasMore
                    }});
                    document.body.appendChild(script);
                }}"""
            )

        # 1) Ouvrir d'abord l'onglet principal /{username}/ pour résoudre Cloudflare proprement
        #    tout en récupérant les métadonnées de secours et les éventuelles vidéos épinglées.
        pinned_page = self._stealth_fetch_retry(f"https://imginn.com/{username}/")
        pinned_candidates: List[str] = []
        if pinned_page.status in (404, 410):
            summary["not_found"] = True
            summary["videos"] = []
            summary["total_videos_found"] = 0
            return summary
        if pinned_page.status == 200:
            body_low = (pinned_page.text or "").lower()
            if "this account is private" in body_low:
                summary["is_private"] = True
            if not summary.get("full_name"):
                name_txt = pinned_page.css(".userinfo .name::text, h1::text").get()
                if name_txt:
                    summary["full_name"] = name_txt.strip()
            for href in pinned_page.css('.items .item a[href^="/p/"]::attr(href)').getall()[:6]:
                parts = [p for p in href.split("/") if p]
                if len(parts) >= 2 and parts[0] == "p":
                    pinned_candidates.append(parts[1])

        # 2) Paginer l'intégralité de l'onglet Reels (/reels/{username}/) avec la session CF déjà validée
        reels_page = self._stealth_fetch_retry(
            f"https://imginn.com/reels/{username}/",
            page_action=paginate_reels_action,
        )
        raw_payload = reels_page.css("#scrapling-reels-payload::text").get()
        payload = json.loads(raw_payload) if raw_payload else {"initialItems": [], "extraItems": []}

        videos_list: List[Dict[str, Any]] = []
        seen_codes: set[str] = set()

        # 1. D'abord les vidéos de l'embed officiel Instagram (les plus fraîches)
        for sc in summary.get("embed_video_shortcodes", []):
            if sc and sc not in seen_codes:
                seen_codes.add(sc)
                videos_list.append(
                    {
                        "shortcode": sc,
                        "url": f"https://www.instagram.com/reel/{sc}/",
                        "owner": username,
                        "like_count": None,
                        "comment_count": None,
                        "thumbnail_url": None,
                    }
                )

        # 2. Puis l'ensemble des Reels paginés (du plus récent au plus ancien)
        for entry in payload.get("initialItems", []) + payload.get("extraItems", []):
            code = entry.get("code")
            if not code or code in seen_codes:
                continue
            seen_codes.add(code)
            videos_list.append(
                {
                    "shortcode": code,
                    "url": f"https://www.instagram.com/reel/{code}/",
                    "owner": username,
                    "like_count": entry.get("likeCount"),
                    "comment_count": entry.get("commentCount"),
                    "thumbnail_url": entry.get("thumb"),
                }
            )
            # Mettre à jour les compteurs si déjà ajouté via embed_video_shortcodes
        stats_by_code = {
            e.get("code"): e for e in (payload.get("initialItems", []) + payload.get("extraItems", [])) if e.get("code")
        }
        for v in videos_list:
            st = stats_by_code.get(v["shortcode"])
            if st:
                v["like_count"] = st.get("likeCount")
                v["comment_count"] = st.get("commentCount")
                v["thumbnail_url"] = st.get("thumb")

        # 3. Vérifier si des Reels épinglés anciens ne figuraient pas dans la liste
        bot_sess = self._get_bot_session()
        for cand in pinned_candidates:
            if cand in seen_codes:
                continue
            try:
                r_check = fetch_with_retry(
                    bot_sess,
                    f"https://www.instagram.com/p/{cand}/embed/captioned/",
                    timeout=30,
                    limiter=_IG_LIMITER,
                    logger=_LOG,
                )
                if r_check.status == 200:
                    ctx_c = _decode_context_json(r_check.body.decode("utf-8", errors="ignore")) or {}
                    m_c = ctx_c.get("gql_data", {}).get("shortcode_media") or {}
                    if m_c.get("is_video"):
                        seen_codes.add(cand)
                        videos_list.append(
                            {
                                "shortcode": cand,
                                "url": f"https://www.instagram.com/reel/{cand}/",
                                "owner": username,
                                "like_count": m_c.get("edge_liked_by", {}).get("count"),
                                "comment_count": m_c.get("edge_media_to_comment", {}).get("count"),
                                "thumbnail_url": m_c.get("display_url"),
                                "pinned": True,
                            }
                        )
            except Exception:
                pass

        # 4. Si aucune vidéo dans l'onglet Reels (ex: ancien compte pré-Reels comme @rabi3_bouden),
        #    inspecter aussi la pagination de l'onglet Publications (/api/posts/) pour les GraphVideo.
        if not videos_list:
            def paginate_legacy_posts_action(page) -> None:
                page.evaluate(
                    f"""async () => {{
                        const initVids = Array.from(document.querySelectorAll('.items .item')).filter(el => {{
                            return Boolean(el.querySelector('.icon-video, i.video:not(.none)'));
                        }}).map(el => {{
                            const a = el.querySelector('a[href^="/p/"]');
                            return {{ code: a ? a.getAttribute('href').split('/')[2] : null }};
                        }}).filter(x => x.code);

                        const btn = document.querySelector('.load-more');
                        let extraVids = [];
                        let pages = 0;
                        if (btn && btn.dataset.cursor && btn.dataset.id) {{
                            const id = btn.dataset.id;
                            let cur = btn.dataset.cursor;
                            const u = btn.dataset.username || '';
                            const v = btn.dataset.verified || '0';
                            while (cur && pages < {int(max_pages)}) {{
                                await new Promise(r => setTimeout(r, 300));
                                const url = '/api/posts/?id=' + encodeURIComponent(id) + '&cursor=' + encodeURIComponent(cur) + '&username=' + encodeURIComponent(u) + '&verified=' + encodeURIComponent(v) + '&hl=en';
                                const resp = await fetch(url);
                                if (resp.status !== 200) break;
                                const data = await resp.json();
                                pages++;
                                for (const it of (data.items || [])) {{
                                    if (it.isVideo || it.__typename === 'GraphVideo') {{
                                        extraVids.push(it);
                                    }}
                                }}
                                if (!data.hasNext || !data.cursor) break;
                                cur = data.cursor;
                            }}
                        }}
                        const s = document.createElement('script');
                        s.id = 'scrapling-legacy-vids';
                        s.type = 'application/json';
                        s.textContent = JSON.stringify([...initVids, ...extraVids]);
                        document.body.appendChild(s);
                    }}"""
                )

            legacy_page = self._stealth_fetch_retry(
                f"https://imginn.com/{username}/",
                page_action=paginate_legacy_posts_action,
            )
            raw_leg = legacy_page.css("#scrapling-legacy-vids::text").get()
            for entry in (json.loads(raw_leg) if raw_leg else []):
                code = entry.get("code")
                if code and code not in seen_codes:
                    seen_codes.add(code)
                    videos_list.append(
                        {
                            "shortcode": code,
                            "url": f"https://www.instagram.com/p/{code}/",
                            "owner": username,
                            "like_count": entry.get("likeCount"),
                            "comment_count": entry.get("commentCount"),
                            "thumbnail_url": entry.get("thumb"),
                        }
                    )

        summary["videos"] = videos_list
        summary["total_videos_found"] = len(videos_list)
        summary["api_pages_fetched"] = payload.get("pagesFetched", 0)
        _LOG.debug(
            "profile %s: %d video(s), %s api page(s), gql=%s",
            username,
            len(videos_list),
            summary["api_pages_fetched"],
            bool(self.sessionid),
        )
        return summary


def export_profile_index(profile_data: Dict[str, Any], json_path: Path, csv_path: Path) -> None:
    """Exporte le catalogue complet des vidéos d'un créateur aux formats JSON et CSV."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(profile_data, indent=2, ensure_ascii=False), encoding="utf-8")

    videos = profile_data.get("videos", [])
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["index", "shortcode", "url", "owner", "like_count", "comment_count", "pinned"],
        )
        writer.writeheader()
        for idx, v in enumerate(videos, start=1):
            writer.writerow(
                {
                    "index": idx,
                    "shortcode": v.get("shortcode"),
                    "url": v.get("url"),
                    "owner": v.get("owner") or profile_data.get("username"),
                    "like_count": v.get("like_count"),
                    "comment_count": v.get("comment_count"),
                    "pinned": v.get("pinned", False),
                }
            )


def item_to_dict(item: VideoItem) -> Dict[str, Any]:
    return asdict(item)

<div align="center">

<img src="../assets/logos/imdb.svg" width="48" height="48" alt="IMDb"/>
&nbsp;&nbsp;
<img src="../assets/logos/youtube.svg" width="48" height="48" alt="YouTube"/>
&nbsp;&nbsp;
<img src="../assets/logos/anilist.svg" width="48" height="48" alt="AniList"/>
&nbsp;&nbsp;
<img src="../assets/logos/sakugabooru.svg" width="48" height="48" alt="Sakugabooru"/>
&nbsp;&nbsp;
<img src="../assets/logos/dailymotion.svg" width="48" height="48" alt="Dailymotion"/>
&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="48" height="48" alt="Kaggle"/>

# OmniTrendScrapling — Viral Cinema, Anime & Creator Hunter (`16:9` + `9:16`)

**Multi-platform detection of the most-replayed video moments (IMDb Moviemeter, YouTube *Most Replayed*, AniList, Sakugabooru, Dailymotion) with automatic dual-format HD cutting on Kaggle Cloud.**

[Back to the main monorepo](../README.md) · [Français](../README.fr.md)

</div>

---

## Four-Brick Architecture

1. **`movie_viral_finder.py` (IMDb × YouTube Heatmap)**:
   - Live-scrapes the **IMDb Moviemeter Top 100** through `Scrapling` (`__NEXT_DATA__`).
   - Locates HD trailers and extracts on YouTube, then extracts the `100` intensity segments of the **Most Replayed** graph (`macroMarkersListEntity`).
2. **`anime_series_hunter.py` (AniList × Sakugabooru × Dailymotion)**:
   - Identifies high-velocity series and cross-references *sakuga* density to target the most spectacular episodes.
3. **`creator_scout.py` (Short-Form & Long-Form Creators)**:
   - Spots viral formats with a high engagement ratio without relying on private APIs.
4. **`universal_video_clipper.py` + `kaggle_omnitrend_cli.py`**:
   - Combines the audience heatmap (when available) or the multimodal `0.55 × Audio_RMS + 0.45 × Visual_Flow` curve to cut every climax on Kaggle Cloud into a **`16:9` master** and a **vertical `9:16` (`1080×1920`) master**.

---

## Visual Results & Climax Curves

<div align="center">
  <img src="../assets/charts/panorama_omnitrend.png" alt="OmniTrend panorama" width="100%"/>
  <br/><br/>
  <img src="../assets/charts/movie_the_odyssey_2026_peaks.png" alt="2026 Cinema peak detection" width="90%"/>
</div>

---

## Verified Runtime

- **End-to-end run on Kaggle Cloud**: **`1,005.7 s` (`16 min 46 s`)** for `7` complete long sources → **`28` HD clips** (`14` `16:9` clips `118.53 MB` + `14` `9:16` clips `71.86 MB`, `0` error, `0 MB` `.mp4` stored locally).

---

## CLI Commands

```bash
# 1. Multi-source discovery locally (produces lightweight CSV/JSON rankings)
python3 OmniTrendScrapling/omnitrend_cli.py --top-movies 5 --top-anime 3

# 2. Automatic 16:9 + 9:16 cutting on private Kaggle Cloud
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py deploy
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py status -w
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py reports
```

---

## Local FFmpeg mode (no Kaggle account)

`local_clipper.py` reads any collector catalog (movies, anime, Sakuga, Shinobi), downloads the source, runs the **same** multimodal detector (`0.42 × motion + 0.24 × cut density + 0.34 × audio energy`) and exports `16:9` + `9:16` masters with FFmpeg. Downloaded sources are deleted unless `--keep-source` is set.

```bash
python3 OmniTrendScrapling/local_clipper.py --dry-run --limit 3
python3 OmniTrendScrapling/local_clipper.py --limit 3 --top-k 2
python3 OmniTrendScrapling/local_clipper.py --catalog my_catalog.json --no-vertical -o clips
```

FFmpeg comes from `PATH` or `imageio-ffmpeg` (`pip install "scrapling-kaggle-studio[media]"`). yt-dlp is only needed for YouTube sources.

---

## TikTok & X/Twitter connectors

Both are key-free and read public payloads only. Outputs use the same lightweight catalog format as the other collectors.

```bash
# TikTok: oEmbed + hydrated page JSON (playCount, likes, comments, shares)
python3 OmniTrendScrapling/tiktok_scout.py --urls https://www.tiktok.com/@user/video/7300000000000000000
python3 OmniTrendScrapling/tiktok_scout.py --handle creator --limit 10

# X: public syndication JSON (text, author, engagement, hashtags, media)
python3 OmniTrendScrapling/x_scout.py --urls https://x.com/user/status/1800000000000000000
python3 OmniTrendScrapling/x_scout.py --from-file tweet_urls.txt
```

---

## Unified CLI

```bash
scrapling-studio omnitrend-scan --top-movies 5 --top-anime 3
scrapling-studio omnitrend-kaggle deploy
scrapling-studio omnitrend-local --limit 3
scrapling-studio tiktok --urls https://www.tiktok.com/@user/video/7300000000000000000
scrapling-studio x --ids 1800000000000000000
```
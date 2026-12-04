<div align="center">

<img src="./assets/logo.svg" alt="Scrapling Studio — stealth collection, Kaggle Cloud GPU, UHD video forensics" width="760"/>

<br/>

<img src="./assets/badges/python.svg?v=2" alt="Python 3.11-3.13" height="24"/>
<img src="./assets/badges/scrapling.svg?v=2" alt="Scrapling TLS + Stealth" height="24"/>
<img src="./assets/badges/kaggle_cloud.svg?v=2" alt="Kaggle Cloud CPU & GPU T4" height="24"/>
<img src="./assets/badges/multimodal.svg?v=2" alt="Whisper + Qwen2.5-VL + EasyOCR" height="24"/>
<img src="./assets/badges/zero_mp4.svg?v=2" alt="0 Local MP4" height="24"/>
<img src="./assets/badges/tests_passing.svg?v=2" alt="Tests 7/7 PASS" height="24"/>
<img src="./assets/badges/license_mit.svg?v=2" alt="MIT License" height="24"/>

<br/>

<a href="https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio/actions/workflows/ci.yml"><img src="https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio/actions/workflows/ci.yml/badge.svg" alt="CI status"/></a>
<a href="https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio/stargazers"><img src="https://img.shields.io/github/stars/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio?style=flat&logo=github&label=stars" alt="GitHub stars"/></a>
<a href="https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio/forks"><img src="https://img.shields.io/github/forks/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio?style=flat&logo=github&label=forks" alt="GitHub forks"/></a>

<br/><br/>

**The all-in-one open-source suite for stealth web collection (`Scrapling`), automatic video climax detection (`16:9` & `9:16`) and multimodal UHD video forensics (`3080 × 2940 px`) — fully orchestrated on Kaggle Cloud, with zero `.mp4` file stored locally.**

<p>
  <a href="#-architecture--zero-local-mp4-philosophy">Architecture</a> ·
  <a href="#-scraped-sources--cloud-engines">Sources</a> ·
  <a href="#-how-the-5-modules-work">Modules</a> ·
  <a href="#-uhd-forensic-boards--climax-curves-gallery">Gallery</a> ·
  <a href="#-benchmarks--real-world-runtimes">Benchmarks</a> ·
  <a href="#-test-proof--security-audit">Tests</a> ·
  <a href="#-installation--quickstart">Quickstart</a>
</p>

<p>
  <b>English</b> · <a href="./README.fr.md">Français</a>
</p>

</div>

---

> **Keywords:** web scraping · anti-bot bypass · TLS fingerprint impersonation · Instagram Reels scraper · Kaggle GPU · Whisper · EasyOCR · Qwen2.5-VL · OpenCV · video climax detection · 16:9 / 9:16 clipping · multimodal video forensics · anime sakuga · python.

## Table of Contents

- [Why this project?](#why-this-project)
- [Architecture & "Zero Local MP4" Philosophy](#-architecture--zero-local-mp4-philosophy)
- [Scraped Sources & Cloud Engines](#-scraped-sources--cloud-engines)
- [How the 5 Modules Work](#-how-the-5-modules-work)
- [UHD Forensic Boards & Climax Curves Gallery](#-uhd-forensic-boards--climax-curves-gallery)
- [Benchmarks & Real-World Runtimes](#-benchmarks--real-world-runtimes)
- [Test Proof & Security Audit](#-test-proof--security-audit)
- [Installation & Quickstart](#-installation--quickstart)
- [Unified CLI, Local Mode & Extras](#-unified-cli-local-mode--extras)
- [Monorepo Structure](#-monorepo-structure)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License & Responsible Use](#-license--responsible-use)

---

## Why this project?

Building a pipeline to analyze viral videos (Instagram Reels, blockbuster movies, anime sakuga, YouTube creators) usually hits **three technical walls**:

1. **Anti-bot defenses & TLS fingerprints** when extracting metadata, subtitles, heatmaps and CDN URLs.
2. **Local disk and bandwidth saturation** as soon as you archive thousands of Reels or dozens of HD episodes (`> 16 GB` of `.mp4` streams).
3. **Prohibitive GPU cost** to run `Whisper` (word-level alignment), `EasyOCR` (typography & `#HEX` colors), `OpenCV` saliency/bokeh analysis and a VLM (`Qwen2.5-VL-3B-Instruct`) at the same time.

**Scrapling × Kaggle Media Studio** solves all three by cleanly separating **lightweight indexing** (a few seconds via **Scrapling** with Chrome TLS impersonation) from **heavy video / GPU processing** (automatically offloaded to **private Kaggle Cloud Notebooks** through the official API):

- **Zero `.mp4` on your machine** — only lightweight JSON/CSV catalogs (`~500 KB` for `2,360` Reels), UHD `.png` analytics boards and the interactive `.html` studio ever land locally.
- **11 platforms scraped without paid API keys** — Instagram, IMDb, YouTube, Dailymotion, AniList, MyAnimeList, Sakugabooru, TVMaze, AnimeFillerList, TikTok and X/Twitter.
- **Proven at scale in real conditions** — **`2,360` Reels indexed & archived (`16.06 GB`)**, **`92` HD clips (`16:9` + `9:16`)** cut at the exact climax, and UHD `3080 × 2940 px` forensic boards generated with **`0` errors**.

---

## Architecture & "Zero Local MP4" Philosophy

<div align="center">
  <img src="./assets/architecture-flow.svg?v=2" alt="End-to-end architecture from Scrapling to Kaggle Cloud" width="100%"/>
</div>

### The data flow in 3 watertight stages

1. **Stage 1 — Multi-source collection & scoring (`Scrapling`)**:
   - Uses `FetcherSession(impersonate="chrome")` to reproduce a real Chrome TLS/HTTP2 fingerprint at high speed, with automatic fallback to `StealthySession` (headless stealth browser) on dynamic challenges.
   - Extracts **lightweight signals only**: shortcodes, signed CDN URLs, engagement counters, live rankings, *Most Replayed* heatmaps (`100` time segments) and *sakuga* tags.
2. **Stage 2 — Orchestration & private execution (`Kaggle Cloud`)**:
   - Every module ships a CLI orchestrator (`kaggle_*_cli.py`) that reads `KAGGLE_API_TOKEN` from `.env`, pushes the catalog to a **private Kaggle Dataset** (`is_private: true`) and starts a **private Kaggle Kernel** (4-vCPU high-bandwidth or **NVIDIA Tesla T4 16 GB GPU**).
   - Multi-threaded CDN download, dual-format `FFmpeg` cutting (`16:9` + `9:16` Smart Center-Crop) and AI inference run 100% on Kaggle infrastructure, then purge every temporary trace.
3. **Stage 3 — Visual deliverables & Git safety**:
   - `.mp4` files stay in your private Kaggle Datasets/Outputs (verified unreachable publicly: `HTTP 404` without authentication).
   - The Git repository keeps only clean source code, automated tests and **visual `.png` boards / climax charts**.

---

## Scraped Sources & Cloud Engines

Each monorepo connector uses **Scrapling** with specialized extractors and never depends on closed commercial APIs:

<table>
  <thead>
    <tr>
      <th align="center" width="70">Logo</th>
      <th width="165">Platform / Engine</th>
      <th width="210">Extraction Method</th>
      <th>Data & Signals Exploited</th>
      <th width="160">Modules</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center"><img src="./assets/logos/scrapling.svg" width="42" height="42" alt="Scrapling"/></td>
      <td><b>Scrapling Engine</b></td>
      <td><code>FetcherSession</code> (Chrome TLS) + <code>StealthySession</code></td>
      <td>JA3/HTTP2 TLS fingerprint impersonation, anti-bot bypass, persistent sessions and ultra-fast CSS/JSON selectors.</td>
      <td><b>All 5 modules</b></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/kaggle.svg" width="42" height="42" alt="Kaggle Cloud"/></td>
      <td><b>Kaggle Cloud</b></td>
      <td>REST API &amp; CLI <code>KAGGLE_API_TOKEN</code> (<code>is_private=True</code>)</td>
      <td>Offloaded execution on <b>4-vCPU</b> (CDN archiving &amp; FFmpeg) and <b>T4 16 GB GPU</b> (Whisper, EasyOCR, Qwen2.5-VL). Free private storage.</td>
      <td><b>All 5 modules</b></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/instagram.svg" width="42" height="42" alt="Instagram"/></td>
      <td><b>Instagram</b></td>
      <td>GraphQL <code>doc_id=26113585294995679</code> + JSON <code>&lt;script&gt;</code></td>
      <td>Full creator profile pagination (<code>12</code> Reels/cursor), HD <code>video_versions</code> <code>.mp4</code> extraction, views, likes, captions and audio.</td>
      <td><code>Instagrapling</code><br/><code>ReelForensics</code><br/><code>OmniTrend</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/tiktok.svg" width="42" height="42" alt="TikTok"/></td>
      <td><b>TikTok</b></td>
      <td>Public oEmbed + hydrated page JSON (<code>tiktok_scout.py</code>)</td>
      <td>Video title, author, thumbnail, <code>playCount</code>, likes, comments, shares and creation time — no API key or login.</td>
      <td><code>OmniTrendScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/x.svg" width="42" height="42" alt="X / Twitter"/></td>
      <td><b>X / Twitter</b></td>
      <td>Public syndication JSON (<code>x_scout.py</code>)</td>
      <td>Post text, author, engagement counters, hashtags, media URLs and creation date from public embed payloads.</td>
      <td><code>OmniTrendScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/imdb.svg" width="42" height="42" alt="IMDb"/></td>
      <td><b>IMDb</b></td>
      <td>Structured <code>__NEXT_DATA__</code> parsing on <code>/chart/moviemeter/</code></td>
      <td>Real-time global Top 100 of the most viral movies, velocity rank, weighted rating, vote count, genres and synopsis.</td>
      <td><code>OmniTrendScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/youtube.svg" width="42" height="42" alt="YouTube"/></td>
      <td><b>YouTube</b></td>
      <td><code>ytInitialData</code> + <code>macroMarkersListEntity</code></td>
      <td>Trailer/cult-scene search + <b>Most Replayed</b> curve extraction (<code>100</code> audience-intensity markers from <code>0.0</code> to <code>1.0</code>).</td>
      <td><code>OmniTrendScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/dailymotion.svg" width="42" height="42" alt="Dailymotion"/></td>
      <td><b>Dailymotion</b></td>
      <td>Public <code>/videos</code> API + multi-mirror HLS streams</td>
      <td>Automatic resolution of full VOSTFR/ENG episodes (&gt; 18 min), exact duration and HD video streams decoupled on Kaggle.</td>
      <td><code>OmniTrend</code><br/><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/anilist.svg" width="42" height="42" alt="AniList"/></td>
      <td><b>AniList</b></td>
      <td>GraphQL <code>Page / Media</code> queries via <code>FetcherSession</code></td>
      <td>Live radar of trending 2026 anime/manga, average score, popularity, airing status (<code>RELEASING</code>) and animation studio.</td>
      <td><code>OmniTrend</code><br/><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/myanimelist.svg" width="42" height="42" alt="MyAnimeList"/></td>
      <td><b>MyAnimeList</b></td>
      <td>Per-episode forum poll scraping (<code>5★ Poll</code>)</td>
      <td>Percentage of <code>5/5 star</code> community votes per episode, used to isolate anthology-grade episodes.</td>
      <td><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/sakugabooru.svg" width="42" height="42" alt="Sakugabooru"/></td>
      <td><b>Sakugabooru</b></td>
      <td><code>/post.json</code> JSON index per series &amp; episode number</td>
      <td>Density of key animation sequences (<i>sakuga</i>), star animator scores, fight tags and visual-climax spotting.</td>
      <td><code>OmniTrend</code><br/><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/tvmaze.svg" width="42" height="42" alt="TVMaze"/></td>
      <td><b>TVMaze</b></td>
      <td>Canonical multi-season JSON catalog</td>
      <td>Continuous numbering across <code>1,013+</code> episodes (<i>Naruto</i>, <i>Shippuden</i>, <i>Boruto</i>), official titles, air dates and public ratings.</td>
      <td><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/animefillerlist.svg" width="42" height="42" alt="AnimeFillerList"/></td>
      <td><b>AnimeFillerList</b></td>
      <td>DOM extraction with <code>Scrapling</code> CSS selectors</td>
      <td>Strict <code>Manga Canon</code> / <code>Mixed Canon</code> / <code>Filler</code> classification to automatically drop off-canon episodes.</td>
      <td><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/whisper_vlm.svg" width="42" height="42" alt="Whisper VLM OpenCV"/></td>
      <td><b>Whisper · VLM · OpenCV</b></td>
      <td>T4 GPU / MKL CPU multimodal pipeline</td>
      <td>Word-timestamped <code>Whisper</code> transcription (WPM), typography &amp; <code>#HEX</code> via <code>EasyOCR</code>, spectral saliency/bokeh <code>OpenCV</code>, and <code>Qwen2.5-VL-3B</code> / <code>BLIP</code> vision.</td>
      <td><code>ReelForensics V2</code></td>
    </tr>
  </tbody>
</table>

---

## How the 5 Modules Work

### 1. `Instagrapling/` — Stealth Instagram Indexer & 4-Worker Cloud Archiver
> Dedicated docs: [`Instagrapling/README.md`](./Instagrapling/README.md)

- **How it works**:
  1. **TLS session bootstrap**: `ig_scrapling.py` opens a `FetcherSession(impersonate="chrome")` on the profile page to dynamically grab the `csrftoken`, `lsd` token and numeric `user_id` — no Instagram account required.
  2. **Full GraphQL pagination**: queries `doc_id=26113585294995679` (`xdt_api__v1__clips__user__connection_v2`) in batches of `12` Reels until `more_available == false`, extracting the highest-resolution `video_versions` CDN `.mp4` URL, views, likes and duration for every Reel.
  3. **Offloaded Kaggle download (`kaggle_cli.py`)**: packages the JSON catalog into a private Kaggle Dataset, then launches a Kaggle Notebook with a `ThreadPoolExecutor(max_workers=4)` that downloads every `.mp4` straight from the Instagram CDN to Kaggle storage (`> 2 Reels/second`, `0 MB` written locally).

---

### 2. `ReelForensics/` — Multimodal Reverse Engineering & UHD "Creator DNA" Boards V2
> Dedicated docs: [`ReelForensics/README.md`](./ReelForensics/README.md)

- **How it works**:
  1. **Cut segmentation & camera dynamics (`OpenCV`)**: computes inter-frame HSV histogram difference + Farnebäck dense optical flow to detect every hard cut, measure pacing (`cuts/min`, `ASL` in seconds), isolate the `0–3 s` Hook and classify camera motion (*Static/Tripod*, *Punch-In*, *Pan*, *Handheld*).
  2. **Deep cinematography (`DeepFrameInspector`)**: for every key shot, evaluates spectral saliency centroid `(x, y)`, composition rule (*Rule of Thirds*, *Symmetrical Centering*, *Vertical 50/50 Split-Screen*), subject/background Laplacian sharpness (Bokeh ratio), shot scale (`Haar Cascades`) and 36-bin HSV color harmony (*Teal & Orange*, *Monochrome*, *Complementary*) + K-Means dominant palette with `6` `#HEX` codes.
  3. **On-screen typography & subtitles (`EasyOCR` + morphology)**: detects multilingual text overlays (`FR`, `EN`, `AR` with bidirectional shaping via `raqm`), extracts exact font color (`fg_hex`), background plaque (`bg_hex`), weight (*Regular / Bold / Extra-Bold*), casing (*CAPS* vs *Mixed*) and vertical zone.
  4. **Audio, speech rate & AI vision (`Whisper` + `Qwen2.5-VL-3B` / `BLIP`)**: transcribes the script with word-level timestamps to compute words-per-minute (`WPM`), aligns speech under each storyboard thumbnail, then renders a **UHD Forensic Board `3080 × 2940 px`** (`.png`) and an **interactive HTML5 frame-by-frame studio** (`html_frame_inspector.py`).

---

### 3. `OmniTrendScrapling/` — Viral Cinema, Anime & Creator Hunter (`16:9` + `9:16`)
> Dedicated docs: [`OmniTrendScrapling/README.md`](./OmniTrendScrapling/README.md)

- **How it works**:
  1. **`movie_viral_finder.py`**: scrapes the *IMDb Moviemeter Top 100*, cross-references each movie with its trailers and extracts on YouTube via Scrapling, then decodes the `macroMarkersListEntity` graph (*Most Replayed*) to pinpoint the global attention peak to the second.
  2. **`anime_series_hunter.py` & `creator_scout.py`**: combines *AniList* + *Sakugabooru* trends for animated series and spots short-form formats with a high engagement ratio among video creators.
  3. **`universal_video_clipper.py` on Kaggle Cloud**: when no external heatmap exists, computes an internal `0.55 × Audio_RMS + 0.45 × Visual_Flow` score per sliding window, selects the best non-overlapping climaxes (temporal NMS) and exports each scene as a **dual HD master**: original `16:9` + vertical `9:16` `1080×1920` intelligently cropped around the action center.

---

### 4. `MangaTrendScrapling/` — Live Multi-Manga Radar & Sakuga Climax Cutter
> Dedicated docs: [`MangaTrendScrapling/README.md`](./MangaTrendScrapling/README.md)

- **How it works**:
  1. **`trend_radar.py`**: live-queries *AniList* Trending and Popular rankings to build the Top franchises of the moment (*One Piece*, *Jujutsu Kaisen*, *Solo Leveling*, *Demon Slayer*, *Chainsaw Man*, *Bleach TYBW*, *Dandadan*, *Sakamoto Days*, etc.).
  2. **`multimanga_ranker.py`**: cross-references `5★` votes from *MyAnimeList* episode discussions with key-animation post counts on *Sakugabooru* to elect the most explosive episode of each franchise.
  3. **`moment_detector.py` + `kaggle_mangatrend_cli.py`**: resolves the full episode on *Dailymotion*, analyzes audio/visual spectral energy on Kaggle Cloud (skipping Opening and Ending), and extracts `2` climaxes per episode in `16:9` and `9:16` (`40` HD clips in a single run).

---

### 5. `ShinobiScrapling/` — Historical Benchmark on `1,013` Episodes (*Naruto* / *Shippuden* / *Boruto*)
> Dedicated docs: [`ShinobiScrapling/README.md`](./ShinobiScrapling/README.md)

- **How it works**:
  1. **`shinobi_sources.py`**: merges **4 complementary sources** via Scrapling across all `1,013` episodes of the saga (`220` *Naruto* + `500` *Shippuden* + `293` *Boruto*): canonical *TVMaze* catalog, *AnimeFillerList* anti-filler filter, *MyAnimeList* polls and *Sakugabooru* animation density.
  2. **Composite ranking formula (`0–100`)**: weights public rating, *sakuga* intensity, pure *Manga Canon* status and community consensus — putting legendary fights on top (*Shippuden Ep. 477 Naruto vs Sasuke*, *Boruto Ep. 65*, *Shippuden Ep. 167 Pain*, *Ep. 375 Kakashi vs Obito*).
  3. **Cloud cutting (`kaggle_shinobi_cli.py`)**: automatically locates the `2` fight peaks per episode and renders `16:9` + `9:16` masters directly on Kaggle Cloud.

---

## UHD Forensic Boards & Climax Curves Gallery

Every board below is a **real, unretouched output** generated automatically by `ReelForensics V2` (`3080 × 2940 px`) and by the `OmniTrend` / `MangaTrend` / `Shinobi` climax detectors on Kaggle Cloud.

> **Image credits.** Boards are generated from **public** Reels and keep the original creator handle visible. All rights remain with the creators. If you own a Reel shown here and want it removed, open an issue with its shortcode and it will be deleted.

### `ReelForensics V2` Forensic Boards (`3080 × 2940 px`)

#### 1. *Storytelling Split-Screen & Ultra-Fast Pacing* archetype (`270.2 words/min` · `Split-Screen 50/50`)
<div align="center">
  <img src="./assets/boards/board_storytelling_splitscreen_v2.png" alt="ReelForensics V2 board — Storytelling Split-Screen" width="100%"/>
</div>

#### 2. *Tech Editorial & High-Visibility Plaques* archetype (`217.7 words/min` · Cyan `#075F9A` & Yellow `#E1C21F` palette)
<div align="center">
  <img src="./assets/boards/board_tech_editorial_v2.png" alt="ReelForensics V2 board — Tech Editorial" width="100%"/>
</div>

#### 3. *23.98 fps Cinema Hyper-Cut* archetype (`65.8 cuts/min` · `ASL 0.81 s` · Macro Eye Close-Up)
<div align="center">
  <img src="./assets/boards/board_cinema_hypercut_v2.png" alt="ReelForensics V2 board — Cinema Hyper-Cut" width="100%"/>
</div>

<details>
<summary><b>Show the 4 other UHD V2 Forensic Boards (Minimalist Arabic RTL, Silent Luxury B-Roll, Motivational CAPS, Clean-Feed Moody)</b></summary>
<br/>

#### 4. *Dark Minimalist & Arabic RTL / French Multilingual Render* archetype (`121.5 words/min` · `Luma 6.5` · CAPS `#FBFBFF`)
<img src="./assets/boards/board_dark_minimal_arabic_v2.png" alt="ReelForensics V2 board — Dark Minimalist Arabic FR" width="100%"/>

#### 5. *Silent Luxury B-Roll & Pure Visual Hook* archetype (`0 words/min` · `6.2 s` · Cream `#FFF7E9` & Earth `#A58D79` palette)
<img src="./assets/boards/board_broll_luxury_hook_v2.png" alt="ReelForensics V2 board — Luxury B-Roll Hook" width="100%"/>

#### 6. *Face-Cam Reflection & Impact Typography* archetype (`228.1 words/min` · English · Gaze Framing)
<img src="./assets/boards/board_motivational_caps_v2.png" alt="ReelForensics V2 board — Face-Cam Impact" width="100%"/>

#### 7. *Aesthetic Clean-Feed Fast-Cut* archetype (`39.7 cuts/min` · No Burned-In Subtitles)
<img src="./assets/boards/board_cleanfeed_fastcut_v2.png" alt="ReelForensics V2 board — Clean-Feed Fast-Cut" width="100%"/>

#### 8. *Motion Design & After Effects Breakdown* archetype (`38.5 cuts/min` · Split-Screen UI · Cobalt accent `#1410F3`)
<img src="./assets/boards/board_motion_design_dvebqccescx_v2.png" alt="ReelForensics V2 board — Motion Design Breakdown" width="100%"/>

#### 9. *Kinetic Typography & Continuous OLED Loop* archetype (`8.0 s` without cut · `483` OCR blocks · Lilac accent `#A381C8` on `#020003`)
<img src="./assets/boards/board_motion_design_dgcvtzeyvck_v2.png" alt="ReelForensics V2 board — Kinetic Typography Loop" width="100%"/>

</details>

---

### Multi-Source Panoramas & Climax Detection Curves (`OmniTrend` · `MangaTrend` · `Shinobi`)

<table>
  <tr>
    <td width="50%" align="center">
      <b>Viral Cinema, Anime & Creator Panorama (OmniTrend)</b><br/><br/>
      <img src="./assets/charts/panorama_omnitrend.png" alt="OmniTrend panorama" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>Audio/Visual Peak Detection — 2026 Cinema</b><br/><br/>
      <img src="./assets/charts/movie_the_odyssey_2026_peaks.png" alt="Movie climax peaks" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>2026 Trending Manga Radar (AniList × MAL × Sakuga)</b><br/><br/>
      <img src="./assets/charts/panorama_2026_trending_mangas.png" alt="2026 Trending mangas panorama" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>Sakuga Intensity Curve — One Piece Ep. 1015</b><br/><br/>
      <img src="./assets/charts/one_piece_E1015_peaks.png" alt="One Piece Ep 1015 climax peaks" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>Full Ranking of 1,013 Naruto / Shippuden / Boruto Episodes</b><br/><br/>
      <img src="./assets/charts/panorama_1013_naruto_episodes.png" alt="1,013 Naruto episodes panorama" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>Detected Climaxes — Shippuden Ep. 477 (Naruto vs Sasuke)</b><br/><br/>
      <img src="./assets/charts/naruto_shippuden_ep477_peaks.png" alt="Naruto Shippuden Ep 477 peaks" width="100%"/>
    </td>
  </tr>
</table>

---

## Benchmarks & Real-World Runtimes

Every timing below was measured **end-to-end** on real Kaggle Cloud runs, including dependency installation inside the isolated container, media processing and artifact export:

| Pipeline / Module | Execution Environment | Real Workload | Total Measured Time | Throughput | Local `.mp4` Footprint | Status |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **`Instagrapling`** *(single profile)* | Local Scrapling + Kaggle 4-vCPU (`4 workers`) | `72 / 72` HD Reels (`281.42 MB`) | **`34.0 s`** | **`2.12 Reels / s`** (`0.47 s/Reel`) | **`0 MB`** | `0 errors` |
| **`Instagrapling`** *(multi-profile batch)* | Local Scrapling + Kaggle 4-vCPU (`4 workers`) | `427 / 427` HD Reels (`1,338.18 MB`) | **`857.4 s`** *(14m 17s)* | **`~30 Reels / min`** | **`0 MB`** | `0 errors` |
| **`Instagrapling`** *(Motion Design profile)* | Stealth Scrapling + Kaggle 4-vCPU (`4 workers`) | `21 / 21` HD Reels (`48.44 MB`) | **`113.0 s`** *(CDN dl)* | **`100%` CDN completion** | **`0 MB`** | `0 errors` |
| **`Instagrapling`** *(Batches 1→10 campaign)* | Local Scrapling + `10` private Kaggle runs | **`2,381` Reels** across `30` creators (**`16.11 GB`**) | **Cumulative over 10 batches** | **`100%` CDN completion** | **`0 MB`** | `0 errors` |
| **`ReelForensics V2`** *(T4 GPU mode)* | Kaggle **Tesla T4 16 GB GPU** (`Qwen2.5-VL-3B` FP16 + `Whisper` + `EasyOCR`) | `5` full Reels → `5` UHD boards + HTML studio | **`216.3 s`** *(3m 36s)* | **`43.3 s / Reel`** *(all included)* | **`0 MB`** | `0 errors` |
| **`ReelForensics V2`** *(CPU Express mode)* | Kaggle **4-vCPU MKL** (batched `BLIP` float32 + 720p `EasyOCR` + `Whisper base`) | `7` multilingual Reels → `7` `3080×2940` boards + HTML | **`586.1 s`** *(9m 46s)* | **`83.7 s / Reel`** *(no GPU)* | **`0 MB`** | `0 errors` |
| **`OmniTrendScrapling`** | Scrapling (IMDb + AniList + YT) + Kaggle Clipper | `7` long sources → **`28` HD clips** (`14` `16:9` + `14` `9:16`, `190.4 MB`) | **`1,005.7 s`** *(16m 46s)* | **`35.9 s / HD clip`** | **`0 MB`** | `0 errors` |
| **`MangaTrendScrapling`** | Scrapling (AniList + MAL + Sakuga) + Kaggle Clipper | `10` full episodes → **`40` HD clips** (`20` `16:9` + `20` `9:16`, `263.9 MB`) | **`1,474.5 s`** *(24m 35s)* | **`36.9 s / HD clip`** | **`0 MB`** | `0 errors` |
| **`ShinobiScrapling`** | Scrapling (`1,013` episodes indexed) + Kaggle Clipper | `6` cult episodes → **`24` HD clips** (`12` `16:9` + `12` `9:16`, `125.6 MB`) | **`839.4 s`** *(13m 59s)* | **`35.0 s / HD clip`** | **`0 MB`** | `0 errors` |

---

## Test Proof & Security Audit

The repository ships an automated validation suite ([`tests/verify_suite.py`](./tests/verify_suite.py)) that runs in a few seconds and checks:

1. **Strict Python compilation (`-W error`)** of every script across the 5 modules and the packaging package (zero `SyntaxWarning`, zero broken import).
2. **`Instagrapling` URL and identifier parsers** (Reels, `/p/` posts, tracking parameters, `@handles`).
3. **A full cold run of the `ReelForensics V2` engine**: `DeepFrameInspector` cinematographic analysis (saliency, rule of thirds, bokeh, `#HEX` palette), multilingual typographic shaping (`French` + `Arabic RTL` + Unicode symbols) and effective generation of a `3080 × 2940 px` UHD board + interactive HTML5 studio.
4. **PDF report export**: multi-page A4 rendering with cover, valid `%PDF-` header.
5. **Local clipper & new connectors**: catalog helpers, TikTok video-ID parser and X post-ID parser (no network).
6. **Unified CLI resolution**: all `scrapling-studio` commands map to existing scripts.
7. **Git security & hygiene audit**: guaranteed absence of any `.mp4`/`.mkv`/`.zip` file, `.env` protection in `.gitignore`, and anti-leak scan for `KGAT_` tokens.

On top of this smoke suite, `pytest tests` runs **51 unit tests** covering the shared Kaggle layer, HTTP retry/rate-limit logic, structured logging and the `doctor` probes — all offline, in under 10 seconds.

### Actual test suite output

```text
$ python3 tests/verify_suite.py
=== OPEN-SOURCE VALIDATION SUITE: SCRAPLING × KAGGLE MEDIA STUDIO ===
[PASS] 1/7 Strict Python compilation (-W error) ........... 47 files validated
[PASS] 2/7 Instagrapling parsers (Reels, Posts, @Handles) .. OK
[PASS] 3/7 ReelForensics V2 pipeline (UHD 3080x2940 + HTML) .. OK
[PASS] 4/7 PDF export of forensic boards ................... 2 PDF pages OK
[PASS] 5/7 Local clipper + TikTok / X connectors ........... OK
[PASS] 6/7 Unified 'scrapling-studio' CLI .................. 17 commands resolved
[PASS] 7/7 Git security audit (0 MP4, 0 secret, 23 assets) . OK
=== ALL TESTS PASSED IN 1.79s ===
```

### Verified cloud privacy guarantees
- **Kaggle visibility forced private**: every Dataset and Kernel created by the 5 orchestrators sets `"is_private": true` and is verified unreachable without authentication (`HTTP 404` on the public Kaggle URL).
- **Clean secret handling**: your `KAGGLE_API_TOKEN` lives only in `.env` (`chmod 600`, ignored by `.gitignore`) and `~/.kaggle` caches can be wiped at any time.

---

## Installation & Quickstart

### 1. Clone the repository & set up the environment

```bash
git clone https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio.git
cd scrapling-kaggle-media-studio

# Recommended: reproducible install (uv.lock is committed)
uv sync --extra media

# Or with pip
pip install -r requirements.txt
pip install -e ".[media]"
scrapling install
```

### 2. Configure your Kaggle Cloud key (`.env`)

```bash
cp .env.example .env
chmod 600 .env
# Edit .env and set: KAGGLE_API_TOKEN=KGAT_your_kaggle_key_here
```

> Generate a token at [kaggle.com/settings](https://www.kaggle.com/settings) → **API** → **Generate New Token**.

### 3. Run any of the 5 pipelines

```bash
# 1) Index an Instagram profile locally (lightweight JSON/CSV) then archive MP4s on Kaggle Cloud
python3 Instagrapling/download_profile.py https://www.instagram.com/creator_handle/ --index-only
python3 Instagrapling/kaggle_cli.py deploy
python3 Instagrapling/kaggle_cli.py status -w

# 2) Generate UHD Forensic Boards (3080x2940) + HTML5 Studio on Kaggle T4 GPU (or --cpu-only)
python3 ReelForensics/kaggle_forensics_cli.py deploy --creators creator_1 creator_2
python3 ReelForensics/kaggle_forensics_cli.py status -w
python3 ReelForensics/kaggle_forensics_cli.py reports -o ReelForensics/output_v2

# 3) Discover and cut Cinema (IMDb) + Anime + Creator climaxes in 16:9 & 9:16 on Kaggle
python3 OmniTrendScrapling/omnitrend_cli.py --top-movies 5 --top-anime 3
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py deploy
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py status -w

# 4) Scan trending manga of the year and extract 40 HD Sakuga clips on Kaggle
python3 MangaTrendScrapling/mangatrend_pipeline.py --discover-only
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py deploy
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py status -w

# 5) Rank 1,013 Naruto/Shippuden/Boruto episodes and cut climaxes on Kaggle
python3 ShinobiScrapling/shinobi_pipeline.py --rank-only
python3 ShinobiScrapling/kaggle_shinobi_cli.py deploy
python3 ShinobiScrapling/kaggle_shinobi_cli.py status -w
```

### 4. Validate your setup

```bash
python3 tests/verify_suite.py
```

---

## Unified CLI, Local Mode & Extras

### One installable entry point

Every module is also exposed through a single console script, so you no longer need to remember folder paths:

```bash
pip install -e .            # or: uv sync
scrapling-studio list       # 17 pipeline commands + doctor + serve
scrapling-studio verify     # full test suite + security audit
```

| Group | Command | What it does |
| :--- | :--- | :--- |
| Instagram | `instagram-index`, `instagram-reel`, `instagram-batch`, `instagram-kaggle` | Index profiles/Reels locally, archive MP4s on Kaggle |
| Forensics | `forensics-kaggle`, `forensics-pdf` | UHD multimodal analysis on Kaggle, PDF export |
| OmniTrend | `omnitrend-scan`, `omnitrend-kaggle`, `omnitrend-local`, `tiktok`, `x` | Discovery, Kaggle cutting, local cutting, TikTok/X metadata |
| MangaTrend | `mangatrend-scan`, `mangatrend-kaggle` | Trending manga radar and sakuga climax cutting |
| Shinobi | `shinobi-rank`, `shinobi-kaggle`, `shinobi-publish` | 1,013-episode ranking, cloud cutting, dataset publication |
| Diagnostics | `doctor` | Environment, credentials and tooling health check |
| Web UI | `serve` | Local FastAPI + HTMX dashboard for runs, boards and reports |

Example:

```bash
scrapling-studio omnitrend-local --limit 3 --top-k 2
scrapling-studio forensics-pdf -i ReelForensics/output_v2 -o report.pdf
```

The dispatcher never duplicates logic: it locates the module folder (repository checkout **or** installed wheel) and executes the original script with its full CLI.

### Doctor

`scrapling-studio doctor` audits the current machine in one pass and prints an aligned `[OK]` / `[WARN]` / `[FAIL]` report with a hint for every problem. It never touches the network unless asked, and never prints credential values (the Kaggle token is shown as a short prefix and its length only).

```bash
scrapling-studio doctor            # offline: Python, package, token presence, FFmpeg, yt-dlp, Scrapling, disk, git
scrapling-studio doctor --online   # also authenticates against Kaggle (8 s timeout)
scrapling-studio doctor --json     # machine-readable output for CI
scrapling-studio doctor --strict   # warnings become failures (exit code 1)
```

Exit code is `0` when no check fails and `1` otherwise (`--strict` also fails on warnings).

### Web UI

`scrapling-studio serve` starts a local **FastAPI + HTMX** dashboard. HTMX is vendored (no build step, no external request) and nothing leaves the machine.

- Thumbnail grid of every run found under `assets/`, `ReelForensics/output*`, `local_clips/` — or any `--root` you add.
- Full-resolution UHD boards, climax charts, PDF exports and HTML studios served straight from disk.
- `doctor` panel with re-run and optional online mode.
- Two fixed, loopback-only actions: the validation suite and the clipper dry-run.
- JSON API at `/api/runs` for scripting.

```bash
pip install -e ".[web]"        # or: uv sync --extra web
scrapling-studio serve --open  # http://127.0.0.1:8000
scrapling-studio serve --port 9000 --root D:\runs\batch10
```

<img src="./assets/webui.png" alt="Scrapling Studio local web UI" width="100%"/>

### Local FFmpeg fallback (no Kaggle account)

`OmniTrendScrapling/local_clipper.py` runs the exact same multimodal climax detector (`0.42 × motion + 0.24 × cuts + 0.34 × audio`) locally and exports `16:9` + `9:16` masters with FFmpeg. It reads any collector catalog (movies, anime, Sakuga, Shinobi) and removes the downloaded sources afterwards unless `--keep-source` is passed.

```bash
python3 OmniTrendScrapling/local_clipper.py --catalog OmniTrendScrapling/data/movies_viral_scenes_catalog.json --limit 3
python3 OmniTrendScrapling/local_clipper.py --dry-run          # list playable entries
python3 OmniTrendScrapling/local_clipper.py --no-vertical -o clips
```

FFmpeg is resolved from `PATH` or the `imageio-ffmpeg` wheel (`pip install "scrapling-kaggle-studio[media]"`). yt-dlp is only required for YouTube sources.

### PDF forensic reports

`ReelForensics/export_pdf.py` bundles every UHD board into a paginated A4 PDF with a cover page and footers — Pillow only, no extra dependency.

```bash
python3 ReelForensics/export_pdf.py -i ReelForensics/output_v2 -o forensic_report.pdf
python3 ReelForensics/kaggle_forensics_cli.py reports -o output_v2 --pdf report.pdf
```

### TikTok & X/Twitter connectors

Both connectors are key-free and read public payloads only (TikTok oEmbed/hydrated JSON, X syndication JSON):

```bash
python3 OmniTrendScrapling/tiktok_scout.py --urls https://www.tiktok.com/@user/video/7300000000000000000
python3 OmniTrendScrapling/tiktok_scout.py --handle creator --limit 10
python3 OmniTrendScrapling/x_scout.py --urls https://x.com/user/status/1800000000000000000
```

They write `tiktok_catalog.json|csv` and `x_catalog.json|csv` with the same lightweight-catalog philosophy as the other collectors.

### Public Kaggle dataset

The 1,013-episode compilation can be published (or versioned) as a public Kaggle Dataset with metadata, license and description:

```bash
python3 ShinobiScrapling/publish_dataset.py --dry-run   # build staging + metadata only
python3 ShinobiScrapling/publish_dataset.py             # public
python3 ShinobiScrapling/publish_dataset.py --private   # private copy
```

---

## Monorepo Structure

```text
.
├── assets/
│   ├── logo.svg / logo-mark.svg    # Typographic identity (see assets/LOGO.md)
│   ├── social-preview.png          # 1280x640 social card
│   ├── banner-hero.svg             # Project vector banner
│   ├── architecture-flow.svg       # Scrapling -> Kaggle Cloud architecture diagram
│   ├── badges/                     # Self-contained SVG badges
│   ├── logos/                      # SVG logos of the 11 scraped platforms & AI engines
│   ├── boards/                     # 7 UHD Forensic Boards (3080x2940 .png)
│   └── charts/                     # 6 panoramas & climax-detection curves (.png)
├── scrapling_studio/               # Installable package: unified `scrapling-studio` CLI dispatcher
├── Instagrapling/                  # Module 1: Instagram GraphQL indexer & 4-worker Kaggle archiver
├── ReelForensics/                  # Module 2: V2 multimodal analyzer + export_pdf.py report builder
├── OmniTrendScrapling/             # Module 3: IMDb / AniList / YouTube / TikTok / X hunter, local_clipper.py
├── MangaTrendScrapling/            # Module 4: live multi-manga radar & sakuga climax detector
├── ShinobiScrapling/               # Module 5: 1,013-episode ranking, cloud cutter & dataset publisher
├── tests/
│   └── verify_suite.py             # 7-stage validation: compile, parsers, UHD render, PDF, connectors, CLI, Git audit
├── .github/                        # CI workflow, issue/PR templates
├── .env.example                    # Configuration template for KAGGLE_API_TOKEN
├── .gitignore                      # Strict protection (.env, *.mp4, *.zip, downloads/)
├── CONTRIBUTING.md                 # Open-source contribution guide
├── LICENSE                         # MIT License
├── pyproject.toml                  # Packaging, console script, ruff & pytest configuration
├── requirements.txt                # Unified Python dependencies (pip fallback)
└── uv.lock                         # Reproducible dependency lockfile
```

---

## Roadmap

- [x] Package each module as an installable CLI (`pip install scrapling-kaggle-studio`)
- [x] Add a `uv` / `pixi` lockfile for reproducible installs (`uv.lock`)
- [x] Optional local FFmpeg fallback (no Kaggle account required) — `OmniTrendScrapling/local_clipper.py`
- [x] Export forensic boards as PDF reports — `ReelForensics/export_pdf.py`
- [x] Add TikTok & X/Twitter connectors — `tiktok_scout.py`, `x_scout.py`
- [x] Publish the 1,013-episode ranking as a Kaggle public dataset — `shinobi-publish`
- [ ] Native async connectors (asyncio) for 10× faster batch indexing
- [x] Web UI (FastAPI + HTMX) to browse catalogs and boards — `scrapling-studio serve`
- [ ] PyPI release (`pip install scrapling-kaggle-studio` from the index)

---

## Contributing

Contributions are welcome — new **Scrapling** connectors, extractors and pipeline improvements especially. Read [`CONTRIBUTING.md`](./CONTRIBUTING.md) and run `python3 tests/verify_suite.py` before opening a PR.

If this project saves you time, **a ⭐ helps others discover it**.

---

## License & Responsible Use

Distributed under the **MIT** license (see [`LICENSE`](./LICENSE)). This software is built for computer-vision research, editorial analysis and statistical study of public media. Always respect the terms of service of the platforms you query and the rights of content creators.
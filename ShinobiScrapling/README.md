<div align="center">

<img src="../assets/logos/tvmaze.svg" width="48" height="48" alt="TVMaze"/>
&nbsp;&nbsp;
<img src="../assets/logos/animefillerlist.svg" width="48" height="48" alt="AnimeFillerList"/>
&nbsp;&nbsp;
<img src="../assets/logos/myanimelist.svg" width="48" height="48" alt="MyAnimeList"/>
&nbsp;&nbsp;
<img src="../assets/logos/sakugabooru.svg" width="48" height="48" alt="Sakugabooru"/>
&nbsp;&nbsp;
<img src="../assets/logos/dailymotion.svg" width="48" height="48" alt="Dailymotion"/>
&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="48" height="48" alt="Kaggle"/>

# ShinobiScrapling — Multi-Source Ranking of `1,013` Episodes (*Naruto* · *Shippuden* · *Boruto*)

**Automatic aggregation of 4 public sources through `Scrapling`, strict off-canon (*Filler*) filtering and cloud cutting of the most iconic fights in `16:9` and `9:16`.**

[Back to the main monorepo](../README.md) · [Français](../README.fr.md)

</div>

---

## How Are the `1,013` Episodes Ranked & Cut?

1. **`shinobi_sources.py` — Merging 4 `Scrapling` Sources**:
   - **TVMaze**: complete indexing of `220` *Naruto* episodes, `500` *Naruto Shippuden* and `293` *Boruto* (`1,013` episodes in total).
   - **AnimeFillerList**: precise *Manga Canon* vs *Filler* labeling to automatically discard off-canon episodes.
   - **MyAnimeList Forum Polls**: extraction of the community `5★` vote rate per episode.
   - **Sakugabooru**: counting of *sakuga* animation cuts and their scores per episode number.
2. **Audio + Motion Climax Detection (`moment_detector.py`)**:
   - On every Top episode (e.g. *Shippuden Ep. 477 Naruto vs Sasuke*, *Boruto Ep. 65*, *Shippuden Ep. 167*, *Ep. 375*), analyzes audio RMS energy (`FFmpeg`) and frame-by-frame visual dynamics (`OpenCV`) to extract `2` non-overlapping peak sequences.
3. **Cloud Orchestration (`kaggle_shinobi_cli.py`)**:
   - Runs the entire **Dailymotion** download and `16:9` + `9:16` encoding inside a private Kaggle Notebook (`0` video file stored locally).

---

## The `1,013`-Episode Panorama & Climax Curve

<div align="center">
  <img src="../assets/charts/panorama_1013_naruto_episodes.png" alt="Full panorama of 1,013 Naruto episodes" width="100%"/>
  <br/><br/>
  <img src="../assets/charts/naruto_shippuden_ep477_peaks.png" alt="Detected climaxes Naruto Shippuden Ep 477" width="90%"/>
</div>

---

## Verified Runtime

- **End-to-end run on Kaggle Cloud**: **`839.4 s` (`13 min 59 s`)** for the Top `6` legendary episodes → **`24` HD clips** (`12` `16:9` masters `68.12 MB` + `12` `9:16` masters `57.52 MB`, `0` error, `0` `.mp4` stored locally).

---

## CLI Commands

```bash
# 1. Compute the multi-source ranking of the 1,013 episodes locally
python3 ShinobiScrapling/shinobi_pipeline.py --rank-only

# 2. Automatically cut the Top episodes on private Kaggle Cloud (16:9 + 9:16)
python3 ShinobiScrapling/kaggle_shinobi_cli.py deploy
python3 ShinobiScrapling/kaggle_shinobi_cli.py status -w
```

---

## Publish the Dataset on Kaggle

`publish_dataset.py` stages the multi-source compilation (episodes, rankings, Sakuga moments) with proper metadata, license and description, then creates or versions a **public** Kaggle Dataset (no video, no personal data).

```bash
python3 ShinobiScrapling/publish_dataset.py --dry-run   # staging + metadata only
python3 ShinobiScrapling/publish_dataset.py             # public dataset
python3 ShinobiScrapling/publish_dataset.py --private   # private copy
python3 ShinobiScrapling/publish_dataset.py --slug my-ranking --title "My Ranking"
```

Output: `https://www.kaggle.com/datasets/<username>/naruto-1013-episodes-multisource-ranking`

The unified CLI exposes it as `scrapling-studio shinobi-publish`.
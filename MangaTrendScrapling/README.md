<div align="center">

<img src="../assets/logos/anilist.svg" width="50" height="50" alt="AniList"/>
&nbsp;&nbsp;
<img src="../assets/logos/myanimelist.svg" width="50" height="50" alt="MyAnimeList"/>
&nbsp;&nbsp;
<img src="../assets/logos/sakugabooru.svg" width="50" height="50" alt="Sakugabooru"/>
&nbsp;&nbsp;
<img src="../assets/logos/dailymotion.svg" width="50" height="50" alt="Dailymotion"/>
&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="50" height="50" alt="Kaggle"/>

# MangaTrendScrapling — Live Multi-Manga Radar & Sakuga Climax Cutter

**Automatic discovery of globally trending manga/anime franchises (`AniList` × `MyAnimeList` × `Sakugabooru`) and cloud extraction of peak fight scenes in `16:9` and `9:16`.**

[Back to the main monorepo](../README.md) · [Français](../README.fr.md)

</div>

---

## Pipeline Walkthrough

1. **`trend_radar.py`**: live-queries the **AniList** GraphQL API through `Scrapling` to rank the most-followed and highest-rated animated series of the year (*One Piece*, *Jujutsu Kaisen*, *Solo Leveling*, *Demon Slayer*, *Bleach TYBW*, *Chainsaw Man*, *Dandadan*, *Sakamoto Days*, etc.).
2. **`multimanga_ranker.py`**: for each franchise, cross-references `5★` episode polls on **MyAnimeList** with the volume of key sequences referenced on **Sakugabooru** to isolate the most intense episode.
3. **`episode_fetcher.py` & `moment_detector.py`**: resolves the full episode on **Dailymotion**, automatically excludes opening/ending sequences (`OP`/`ED`), computes the joint sound-impact and optical-motion curve, then cuts on **Kaggle Cloud** the `2` best climaxes per episode in `16:9` + `9:16`.

---

## Generated Panorama & Peak Detection

<div align="center">
  <img src="../assets/charts/panorama_2026_trending_mangas.png" alt="2026 Trending Mangas panorama" width="100%"/>
  <br/><br/>
  <img src="../assets/charts/one_piece_E1015_peaks.png" alt="One Piece Episode 1015 peaks" width="90%"/>
</div>

---

## Verified Runtime

- **End-to-end run on Kaggle Cloud**: **`1,474.5 s` (`24 min 35 s`)** for **`10` manga franchises** → **`40` HD clips** (`20` `16:9` masters `147.86 MB` + `20` `9:16` masters `116.06 MB`, `0` error, `0` `.mp4` stored locally).

---

## CLI Commands

```bash
# 1. Scan manga trends and elect the best episodes locally
python3 MangaTrendScrapling/mangatrend_pipeline.py --discover-only

# 2. Launch the extraction of the 40 HD clips (16:9 + 9:16) on private Kaggle Cloud
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py deploy
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py status -w
```
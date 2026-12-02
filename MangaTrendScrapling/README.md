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

# MangaTrendScrapling — Radar Multi-Mangas Live & Découpeur de Climax Sakuga

**Découverte automatique des franchises mangas/animes en tendance mondiale (`AniList` × `MyAnimeList` × `Sakugabooru`) et extraction Cloud des scènes de combat culminantes en `16:9` et `9:16`.**

[Retour au Monorepo Principal](../README.md)

</div>

---

## Fonctionnement du Pipeline

1. **`trend_radar.py`** : interroge en direct l'API GraphQL d'**AniList** via `Scrapling` pour classer les séries animées les plus suivies et les mieux notées de l'année (*One Piece*, *Jujutsu Kaisen*, *Solo Leveling*, *Demon Slayer*, *Bleach TYBW*, *Chainsaw Man*, *Dandadan*, *Sakamoto Days*, etc.).
2. **`multimanga_ranker.py`** : croise pour chaque franchise les sondages d'épisodes `5★` sur **MyAnimeList** et le volume de séquences clés référencées sur **Sakugabooru** afin d'isoler l'épisode le plus intense.
3. **`episode_fetcher.py` & `moment_detector.py`** : résout l'épisode complet sur **Dailymotion**, exclut automatiquement les génériques d'ouverture/fin (`OP`/`ED`), calcule la courbe conjointe d'impact sonore et de mouvement optique, puis découpe sur **Kaggle Cloud** les `2` meilleurs climax par épisode en `16:9` + `9:16`.

---

## Panorama & Détection de Pics Générés

<div align="center">
  <img src="../assets/charts/panorama_2026_trending_mangas.png" alt="Panorama Trending Mangas 2026" width="100%"/>
  <br/><br/>
  <img src="../assets/charts/one_piece_E1015_peaks.png" alt="One Piece Episode 1015 Peaks" width="90%"/>
</div>

---

## Temps d'Exécution Vérifié

- **Run End-to-End sur Kaggle Cloud** : **`1 474,5 s` (`24 min 35 s`)** pour **`10` franchises mangas** → **`40` clips HD** (`20` masters `16:9` `147,86 Mo` + `20` masters `9:16` `116,06 Mo`, `0` erreur, `0` `.mp4` en local).

---

## Commandes CLI

```bash
# 1. Scanner les tendances mangas et élire les meilleurs épisodes en local
python3 MangaTrendScrapling/mangatrend_pipeline.py --discover-only

# 2. Lancer l'extraction des 40 clips HD (16:9 + 9:16) sur Kaggle Cloud privé
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py deploy
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py status -w
```

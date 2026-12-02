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

# OmniTrendScrapling — Chasseur Viral Cinéma, Anime & Créateurs (`16:9` + `9:16`)

**Détection multi-plateformes des moments vidéo les plus rejoués (IMDb Moviemeter, YouTube *Most Replayed*, AniList, Sakugabooru, Dailymotion) et découpage automatique double format HD sur Kaggle Cloud.**

[Retour au Monorepo Principal](../README.md)

</div>

---

## Architecture en 4 Briques

1. **`movie_viral_finder.py` (IMDb × YouTube Heatmap)** :
   - Scrape en direct le **Top 100 IMDb Moviemeter** via `Scrapling` (`__NEXT_DATA__`).
   - Localise les bandes-annonces et extraits HD sur YouTube et extrait les `100` segments d'intensité du graphe **Most Replayed** (`macroMarkersListEntity`).
2. **`anime_series_hunter.py` (AniList × Sakugabooru × Dailymotion)** :
   - Identifie les séries à forte vélocité et croise la densité *sakuga* pour cibler les épisodes les plus spectaculaires.
3. **`creator_scout.py` (Créateurs Short-Form & Long-Form)** :
   - Repère les formats viraux à fort ratio d'engagement sans dépendre d'APIs privées.
4. **`universal_video_clipper.py` + `kaggle_omnitrend_cli.py`** :
   - Combine la heatmap d'audience (quand disponible) ou la courbe multimodale `0.55 × RMS_Audio + 0.45 × Flux_Visuel` pour découper sur Kaggle Cloud chaque climax en **master `16:9`** et **master vertical `9:16` (`1080×1920`)**.

---

## Résultats Visuels & Courbes de Climax

<div align="center">
  <img src="../assets/charts/panorama_omnitrend.png" alt="Panorama OmniTrend" width="100%"/>
  <br/><br/>
  <img src="../assets/charts/movie_the_odyssey_2026_peaks.png" alt="Détection de Pics Cinéma 2026" width="90%"/>
</div>

---

## Temps d'Exécution Vérifié

- **Run End-to-End sur Kaggle Cloud** : **`1 005,7 s` (`16 min 46 s`)** pour `7` sources longues complètes → **`28` clips HD** (`14` clips `16:9` `118,53 Mo` + `14` clips `9:16` `71,86 Mo`, `0` erreur, `0 Mo` `.mp4` en local).

---

## Commandes CLI

```bash
# 1. Découverte multi-sources en local (génère les classements CSV/JSON légers)
python3 OmniTrendScrapling/omnitrend_cli.py --top-movies 5 --top-anime 3

# 2. Découpage automatique 16:9 + 9:16 sur Kaggle Cloud privé
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py deploy
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py status -w
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py reports
```

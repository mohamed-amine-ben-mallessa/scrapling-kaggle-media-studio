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

# ShinobiScrapling — Classement Multi-Sources des `1 013` Épisodes (*Naruto* · *Shippuden* · *Boruto*)

**Agrégation automatique de 4 sources publiques via `Scrapling`, filtrage strict des épisodes hors-série (*Fillers*) et découpage Cloud des combats les plus iconiques en `16:9` et `9:16`.**

[Retour au Monorepo Principal](../README.md)

</div>

---

## Comment les `1 013` Épisodes sont Classés & Découpés ?

1. **`shinobi_sources.py` — Fusion de 4 Sources `Scrapling`** :
   - **TVMaze** : indexation complète des `220` épisodes *Naruto*, `500` *Naruto Shippuden* et `293` *Boruto* (`1 013` épisodes au total).
   - **AnimeFillerList** : étiquetage précis *Manga Canon* vs *Filler* pour écarter automatiquement les hors-série.
   - **MyAnimeList Forum Polls** : extraction du taux de votes `5★` de la communauté par épisode.
   - **Sakugabooru** : comptage des coupes d'animation *sakuga* et de leurs scores par numéro d'épisode.
2. **Détection de Climax Audio + Mouvement (`moment_detector.py`)** :
   - Sur chaque épisode du Top (ex. *Shippuden Ép. 477 Naruto vs Sasuke*, *Boruto Ép. 65*, *Shippuden Ép. 167*, *Ép. 375*), analyse l'énergie RMS audio (`FFmpeg`) et la dynamique visuelle image par image (`OpenCV`) pour extraire `2` séquences culminantes sans chevauchement.
3. **Orchestration Cloud (`kaggle_shinobi_cli.py`)** :
   - Exécute l'intégralité du téléchargement **Dailymotion** et de l'encodage `16:9` + `9:16` dans un Notebook Kaggle privé (`0` fichier vidéo stocké en local).

---

## Panorama des `1 013` Épisodes & Courbe de Climax

<div align="center">
  <img src="../assets/charts/panorama_1013_naruto_episodes.png" alt="Panorama complet des 1013 épisodes Naruto" width="100%"/>
  <br/><br/>
  <img src="../assets/charts/naruto_shippuden_ep477_peaks.png" alt="Climax détectés Naruto Shippuden Ep 477" width="90%"/>
</div>

---

## Temps d'Exécution Vérifié

- **Run End-to-End sur Kaggle Cloud** : **`839,4 s` (`13 min 59 s`)** pour le Top `6` des épisodes légendaires → **`24` clips HD** (`12` masters `16:9` `68,12 Mo` + `12` masters `9:16` `57,52 Mo`, `0` erreur, `0` `.mp4` en local).

---

## Commandes CLI

```bash
# 1. Calculer le classement multi-sources des 1 013 épisodes en local
python3 ShinobiScrapling/shinobi_pipeline.py --rank-only

# 2. Découper automatiquement le Top des épisodes sur Kaggle Cloud privé (16:9 + 9:16)
python3 ShinobiScrapling/kaggle_shinobi_cli.py deploy
python3 ShinobiScrapling/kaggle_shinobi_cli.py status -w
```

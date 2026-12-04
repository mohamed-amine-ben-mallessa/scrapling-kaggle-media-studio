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

<br/><br/>

<p>
  <a href="./README.md">English</a> · <b>Français</b>
</p>

**La suite Open-Source tout-en-un de collecte Web furtive (`Scrapling`), de détection automatique de climax vidéo (`16:9` & `9:16`) et d'analyse forensique multimodale UHD (`3080 × 2940 px`) orchestrée à 100 % sur Kaggle Cloud — avec zéro fichier `.mp4` stocké en local.**

[**Architecture**](#-architecture--philosophie-zéro-mp4-local) · [**Sources Scrapées (9 Plateformes)**](#-les-9-sources-scrapées--moteurs-cloud) · [**Les 5 Modules**](#-fonctionnement-détaillé-des-5-modules) · [**Galerie UHD (.png)**](#-galerie-des-planches-forensiques-uhd--courbes-de-climax) · [**Temps d'Exécution**](#-benchmarks--temps-dexécution-réels) · [**Preuves de Tests**](#-preuves-de-tests--audit-de-sécurité) · [**Quickstart**](#-installation--démarrage-rapide)

</div>

---

## Pourquoi ce projet ?

Construire un pipeline d'analyse de vidéos virales (Reels Instagram, blockbusters cinéma, anime sakuga, créateurs YouTube) se heurte habituellement à **trois murs techniques** :
1. **Blocages anti-bots & empreintes TLS** lors de l'extraction des métadonnées, sous-titres, heatmaps et URLs CDN.
2. **Saturation du disque local et de la bande passante** dès que l'on archive des milliers de Reels ou des dizaines d'épisodes HD (`> 16 Go` de flux `.mp4`).
3. **Coût GPU prohibitif** pour exécuter simultanément `Whisper` (alignement mot-à-mot), `EasyOCR` (typographie & couleurs `#HEX`), l'analyse de saillance/bokeh `OpenCV` et un VLM (`Qwen2.5-VL-3B-Instruct`).

**Scrapling × Kaggle Media Studio** résout ces trois défis en séparant chirurgicalement **l'indexation légère** (exécutée en quelques secondes via **Scrapling** avec usurpation TLS Chrome) et **le traitement vidéo lourd / GPU** (déporté automatiquement vers des **Notebooks Kaggle Cloud privés** via l'API officielle) :

- **Zéro `.mp4` sur votre machine** : seuls des catalogues JSON/CSV légers (`~500 Ko` pour `2 360` Reels), des planches analytiques `.png` UHD et le studio interactif `.html` reviennent en local si vous les demandez.
- **11 plateformes scrapées sans clé API payante** : Instagram, IMDb, YouTube, Dailymotion, AniList, MyAnimeList, Sakugabooru, TVMaze, AnimeFillerList, TikTok et X/Twitter.
- **Testé en conditions réelles à grande échelle** : **`2 360` Reels indexés & archivés (`16,06 Go`)**, **`92` clips HD (`16:9` + `9:16`)** découpés au climax exact, et **planches forensiques UHD `3080 × 2940 px`** générées avec **`0` erreur**.

---

## Architecture & Philosophie « Zéro MP4 Local »

<div align="center">
  <img src="./assets/architecture-flow.svg?v=2" alt="Architecture End-to-End Scrapling vers Kaggle Cloud" width="100%"/>
</div>

### Le flux de données en 3 étages étanches

1. **Étage 1 — Collecte & Scoring Multi-Sources (`Scrapling`)** :
   - Utilise `FetcherSession(impersonate="chrome")` pour reproduire l'empreinte TLS/HTTP2 d'un vrai navigateur Chrome à haute vitesse, avec bascule automatique vers `StealthySession` (navigateur furtif sans tête) en cas de challenge dynamique.
   - Extrait uniquement les **signaux légers** : shortcodes, URLs CDN signées, compteurs d'engagement, classements live, heatmaps *Most Replayed* (`100` segments temporels) et tags *sakuga*.
2. **Étage 2 — Orchestration & Exécution Privée (`Kaggle Cloud`)** :
   - Chaque module embarque un orchestrateur CLI (`kaggle_*_cli.py`) qui lit automatiquement `KAGGLE_API_TOKEN` depuis `.env`, pousse le catalogue dans un **Dataset Kaggle privé** (`is_private: true`) et démarre un **Kernel Kaggle privé** (4-vCPU haute bande passante ou **GPU NVIDIA Tesla T4 16 Go**).
   - Le téléchargement CDN multi-thread, le découpage `FFmpeg` double format (`16:9` + `9:16` Smart Center-Crop) et l'inférence IA tournent à 100 % sur l'infrastructure Kaggle, puis purgent toute trace temporaire.
3. **Étage 3 — Livrables Visuels & Sécurité Git** :
   - Les vidéos `.mp4` restent stockées sur vos Datasets/Outputs Kaggle privés (vérifiés inaccessibles publiquement : `HTTP 404` hors authentification).
   - Le dépôt Git ne conserve que le code source propre, les tests automatisés et les **planches visuelles `.png` / graphiques de pics**.

---

## Les 9 Sources Scrapées & Moteurs Cloud

Chaque connecteur du monorepo utilise **Scrapling** avec des extracteurs spécialisés sans dépendre d'APIs commerciales fermées :

<table>
  <thead>
    <tr>
      <th align="center" width="70">Logo</th>
      <th width="165">Plateforme / Moteur</th>
      <th width="210">Méthode d'Extraction</th>
      <th>Données & Signaux Exploités</th>
      <th width="160">Modules Utilisateurs</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center"><img src="./assets/logos/scrapling.svg" width="42" height="42" alt="Scrapling"/></td>
      <td><b>Scrapling Engine</b></td>
      <td><code>FetcherSession</code> (TLS Chrome) + <code>StealthySession</code></td>
      <td>Usurpation d'empreinte TLS JA3/HTTP2, contournement anti-bot, sessions persistantes et sélecteurs CSS/JSON ultra-rapides.</td>
      <td><b>Tous les 5 modules</b></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/kaggle.svg" width="42" height="42" alt="Kaggle Cloud"/></td>
      <td><b>Kaggle Cloud</b></td>
      <td>API REST & CLI <code>KAGGLE_API_TOKEN</code> (<code>is_private=True</code>)</td>
      <td>Exécution déportée sur <b>4-vCPU</b> (archivage CDN & FFmpeg) et <b>GPU T4 16 Go</b> (Whisper, EasyOCR, Qwen2.5-VL). Stockage privé gratuit.</td>
      <td><b>Tous les 5 modules</b></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/instagram.svg" width="42" height="42" alt="Instagram"/></td>
      <td><b>Instagram</b></td>
      <td>GraphQL <code>doc_id=26113585294995679</code> + JSON <code>&lt;script&gt;</code></td>
      <td>Pagination intégrale des profils créateurs (<code>12</code> Reels/curseur), extraction <code>video_versions</code> HD <code>.mp4</code>, vues, likes, légendes et audio.</td>
      <td><code>Instagrapling</code><br/><code>ReelForensics</code><br/><code>OmniTrend</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/imdb.svg" width="42" height="42" alt="IMDb"/></td>
      <td><b>IMDb</b></td>
      <td>Parsing structuré <code>__NEXT_DATA__</code> sur <code>/chart/moviemeter/</code></td>
      <td>Top 100 mondial des films les plus viraux en temps réel, rang de vélocité, note pondérée, nombre de votes, genres et synopsis.</td>
      <td><code>OmniTrendScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/youtube.svg" width="42" height="42" alt="YouTube"/></td>
      <td><b>YouTube</b></td>
      <td><code>ytInitialData</code> + <code>macroMarkersListEntity</code></td>
      <td>Recherche de trailers/scènes cultes + extraction de la courbe <b>Most Replayed</b> (<code>100</code> marqueurs d'intensité d'audience de <code>0.0</code> à <code>1.0</code>).</td>
      <td><code>OmniTrendScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/dailymotion.svg" width="42" height="42" alt="Dailymotion"/></td>
      <td><b>Dailymotion</b></td>
      <td>API publique <code>/videos</code> + flux HLS multi-miroirs</td>
      <td>Résolution automatique d'épisodes complets VOSTFR/ENG (> 18 min), durée exacte et flux vidéo haute définition découplés sur Kaggle.</td>
      <td><code>OmniTrend</code><br/><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/anilist.svg" width="42" height="42" alt="AniList"/></td>
      <td><b>AniList</b></td>
      <td>Requêtes GraphQL <code>Page / Media</code> via <code>FetcherSession</code></td>
      <td>Radar live des animes/mangas en tendance 2026, score moyen, popularité, statut de diffusion (<code>RELEASING</code>) et studio d'animation.</td>
      <td><code>OmniTrend</code><br/><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/myanimelist.svg" width="42" height="42" alt="MyAnimeList"/></td>
      <td><b>MyAnimeList</b></td>
      <td>Scraping des sondages forums par épisode (<code>Poll 5★</code>)</td>
      <td>Pourcentage de votes <code>5/5 étoiles</code> attribués par la communauté sur chaque épisode pour isoler les épisodes d'anthologie.</td>
      <td><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/sakugabooru.svg" width="42" height="42" alt="Sakugabooru"/></td>
      <td><b>Sakugabooru</b></td>
      <td>Index JSON <code>/post.json</code> par série & numéro d'épisode</td>
      <td>Densité de séquences d'animation clés (<i>sakuga</i>), score des animateurs vedettes, tags de combat et repérage des climax visuels.</td>
      <td><code>OmniTrend</code><br/><code>MangaTrend</code><br/><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/tvmaze.svg" width="42" height="42" alt="TVMaze"/></td>
      <td><b>TVMaze</b></td>
      <td>Catalogue canonique multi-saisons JSON</td>
      <td>Numérotation continue sur <code>1 013+</code> épisodes (<i>Naruto</i>, <i>Shippuden</i>, <i>Boruto</i>), titres officiels, dates de diffusion et notes publiques.</td>
      <td><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/animefillerlist.svg" width="42" height="42" alt="AnimeFillerList"/></td>
      <td><b>AnimeFillerList</b></td>
      <td>Extraction DOM par sélecteurs CSS <code>Scrapling</code></td>
      <td>Classification stricte <code>Manga Canon</code> / <code>Mixed Canon</code> / <code>Filler</code> afin d'éliminer automatiquement les épisodes hors-série.</td>
      <td><code>ShinobiScrapling</code></td>
    </tr>
    <tr>
      <td align="center"><img src="./assets/logos/whisper_vlm.svg" width="42" height="42" alt="Whisper VLM OpenCV"/></td>
      <td><b>Whisper · VLM · OpenCV</b></td>
      <td>Pipeline Multimodal GPU T4 / CPU MKL</td>
      <td>Transcription <code>Whisper</code> horodatée au mot (WPM), typographie & <code>#HEX</code> via <code>EasyOCR</code>, saillance spectrale/bokeh <code>OpenCV</code> et vision <code>Qwen2.5-VL-3B</code> / <code>BLIP</code>.</td>
      <td><code>ReelForensics V2</code></td>
    </tr>
  </tbody>
</table>

---

## Fonctionnement Détaillé des 5 Modules

### 1. `Instagrapling/` — Indexeur Furtif Instagram & Archiveur Cloud 4-Workers
> Documentation dédiée : [`Instagrapling/README.md`](./Instagrapling/README.md)

- **Comment ça marche** :
  1. **Amorçage de session TLS** : `ig_scrapling.py` ouvre une `FetcherSession(impersonate="chrome")` sur la page profil pour récupérer dynamiquement le `csrftoken`, le `lsd` token et l'`user_id` numérique sans compte Instagram requis.
  2. **Pagination GraphQL intégrale** : interroge le `doc_id=26113585294995679` (`xdt_api__v1__clips__user__connection_v2`) par tranches de `12` Reels jusqu'à `more_available == false`, en extrayant pour chaque Reel l'URL CDN `.mp4` de plus haute résolution (`width × height`), les vues, les likes et la durée.
  3. **Téléchargement déporté sur Kaggle (`kaggle_cli.py`)** : empaquette le catalogue JSON dans un Dataset Kaggle privé, puis lance un Notebook Kaggle doté d'un `ThreadPoolExecutor(max_workers=4)` qui télécharge tous les `.mp4` directement entre le CDN Instagram et le stockage Kaggle (`> 2 Reels/seconde`, `0 Mo` écrit en local).

---

### 2. `ReelForensics/` — Rétro-Ingénierie Multimodale & Planches « ADN Créateur » UHD V2
> Documentation dédiée : [`ReelForensics/README.md`](./ReelForensics/README.md)

- **Comment ça marche** :
  1. **Segmentation des coupes & dynamique caméra (`OpenCV`)** : calcule la différence d'histogrammes HSV inter-frames + le flux optique dense de Farnebäck pour détecter chaque cut franc, mesurer la cadence (`cuts/min`, `ASL` en secondes), isoler le Hook `0–3 s` et classifier les mouvements caméra (*Fixe / Trépied*, *Punch-In*, *Panoramique*, *Handheld*).
  2. **Cinématographie profonde (`DeepFrameInspector`)** : évalue sur chaque plan clé le centre de gravité de saillance spectrale `(x, y)`, la règle de composition (*Règle des Tiers*, *Centrage Symétrique*, *Split-Screen Vertical 50/50*), la netteté Laplacienne sujet/fond (ratio de *Bokeh*), l'échelle de plan (`Haar Cascades`) et l'harmonie chromatique sur `36` bins HSV (*Teal & Orange*, *Monochrome*, *Complémentaire*) + palette dominante K-Means à `6` codes `#HEX`.
  3. **Typographie & Sous-titres à l'écran (`EasyOCR` + morphologie)** : détecte les incrustations texte multilingues (`FR`, `EN`, `AR` avec façonnage bidirectionnel `raqm`), extrait la couleur exacte de police (`fg_hex`), le cartouche de fond (`bg_hex`), la graisse (*Regular / Bold / Extra-Bold*), la casse (*CAPS* vs *Mixte*) et la zone verticale.
  4. **Audio, Débit de Parole & Vision IA (`Whisper` + `Qwen2.5-VL-3B` / `BLIP`)** : transcrit le script avec horodatage au mot près pour calculer les mots/minute (`WPM`), aligne les paroles sous chaque vignette du storyboard, puis génère une **Planche Forensique UHD `3080 × 2940 px`** (`.png`) et un **Studio HTML5 interactif image par image** (`html_frame_inspector.py`).

---

### 3. `OmniTrendScrapling/` — Chasseur Viral Cinéma, Anime & Créateurs (`16:9` + `9:16`)
> Documentation dédiée : [`OmniTrendScrapling/README.md`](./OmniTrendScrapling/README.md)

- **Comment ça marche** :
  1. **`movie_viral_finder.py`** : scrape le *IMDb Moviemeter Top 100*, croise chaque film avec ses bandes-annonces et extraits sur YouTube via Scrapling, puis décode le graphe `macroMarkersListEntity` (*Most Replayed*) afin de localiser à la seconde près le pic d'attention mondial.
  2. **`anime_series_hunter.py` & `creator_scout.py`** : combine les tendances *AniList* + *Sakugabooru* pour les séries animées et repère les formats courts à fort ratio d'engagement chez les créateurs vidéo.
  3. **`universal_video_clipper.py` sur Kaggle Cloud** : si aucune heatmap externe n'est présente, calcule un score interne `0.55 × RMS_Audio + 0.45 × Flux_Visuel` par fenêtre glissante, sélectionne les meilleurs climax sans chevauchement (NMS temporel) et exporte chaque scène en **double master HD** : `16:9` original + `9:16` vertical `1080×1920` recadré intelligemment sur le centre d'action.

---

### 4. `MangaTrendScrapling/` — Radar Multi-Mangas Live & Découpeur de Climax Sakuga
> Documentation dédiée : [`MangaTrendScrapling/README.md`](./MangaTrendScrapling/README.md)

- **Comment ça marche** :
  1. **`trend_radar.py`** : interroge en direct les classements *Trending* et *Popular* d'AniList pour établir le Top des franchises mangas/animes du moment (*One Piece*, *Jujutsu Kaisen*, *Solo Leveling*, *Demon Slayer*, *Chainsaw Man*, *Bleach TYBW*, *Dandadan*, *Sakamoto Days*, etc.).
  2. **`multimanga_ranker.py`** : croise les votes `5★` des discussions d'épisodes *MyAnimeList* avec le nombre de posts d'animation clé sur *Sakugabooru* pour élire l'épisode le plus explosif de chaque franchise.
  3. **`moment_detector.py` + `kaggle_mangatrend_cli.py`** : résout l'épisode complet sur *Dailymotion*, analyse l'énergie spectrale audio/mouvement sur Kaggle Cloud (en ignorant l'Opening et l'Ending) et extrait `2` climax par épisode en `16:9` et `9:16` (`40` clips HD générés en un seul run).

---

### 5. `ShinobiScrapling/` — Le Benchmark Historique sur `1 013` Épisodes (*Naruto* / *Shippuden* / *Boruto*)
> Documentation dédiée : [`ShinobiScrapling/README.md`](./ShinobiScrapling/README.md)

- **Comment ça marche** :
  1. **`shinobi_sources.py`** : fusionne **4 sources complémentaires** via Scrapling sur l'intégralité des `1 013` épisodes de la saga (`220` *Naruto* + `500` *Shippuden* + `293` *Boruto*) : catalogue canonique *TVMaze*, filtre anti-hors-série *AnimeFillerList*, sondages *MyAnimeList* et densité d'animation *Sakugabooru*.
  2. **Formule de classement composite (`0–100`)** : pondère note publique, intensité *sakuga*, pureté *Manga Canon* et consensus communautaire — plaçant en tête les combats légendaires (*Shippuden Ép. 477 Naruto vs Sasuke*, *Boruto Ép. 65*, *Shippuden Ép. 167 Pain*, *Ép. 375 Kakashi vs Obito*).
  3. **Découpage Cloud (`kaggle_shinobi_cli.py`)** : localise automatiquement les `2` pics de combat par épisode et génère les masters `16:9` + `9:16` directement sur Kaggle Cloud.

---

## Galerie des Planches Forensiques UHD & Courbes de Climax

Toutes les planches ci-dessous sont des **sorties réelles non retouchées** générées automatiquement par `ReelForensics V2` (`3080 × 2940 px`) et par les détecteurs de climax `OmniTrend` / `MangaTrend` / `Shinobi` sur Kaggle Cloud.

> **Crédits images.** Les planches sont générées à partir de Reels **publics** et conservent le handle du créateur d'origine. Tous les droits restent ceux des créateurs. Si vous êtes propriétaire d'un Reel affiché et souhaitez son retrait, ouvrez une issue avec son shortcode : il sera supprimé.

### Planches Forensiques `ReelForensics V2` (`3080 × 2940 px`)

#### 1. Archétype *Storytelling Split-Screen & Pacing Ultra-Rapide* (`270,2 mots/min` · `Split-Screen 50/50`)
<div align="center">
  <img src="./assets/boards/board_storytelling_splitscreen_v2.png" alt="Planche Forensique V2 — Storytelling Split-Screen" width="100%"/>
</div>

#### 2. Archétype *Tech Editorial & Cartouches Haute Visibilité* (`217,7 mots/min` · Palette Cyan `#075F9A` & Jaune `#E1C21F`)
<div align="center">
  <img src="./assets/boards/board_tech_editorial_v2.png" alt="Planche Forensique V2 — Tech Editorial" width="100%"/>
</div>

#### 3. Archétype *Cinéma Hyper-Cut 23.98 fps* (`65,8 cuts/min` · `ASL 0,81 s` · Gros Plan Macro Regard)
<div align="center">
  <img src="./assets/boards/board_cinema_hypercut_v2.png" alt="Planche Forensique V2 — Cinema Hyper-Cut" width="100%"/>
</div>

<details>
<summary><b>Afficher les 4 autres Planches Forensiques UHD V2 (Arabe RTL Minimaliste, Luxury B-Roll Silencieux, Motivational CAPS, Clean-Feed Moody)</b></summary>
<br/>

#### 4. Archétype *Dark Minimalist & Rendu Multilingue Arabe RTL / Français* (`121,5 mots/min` · `Luma 6.5` · CAPS `#FBFBFF`)
<img src="./assets/boards/board_dark_minimal_arabic_v2.png" alt="Planche Forensique V2 — Dark Minimalist Arabic FR" width="100%"/>

#### 5. Archétype *B-Roll Luxe Silencieux & Hook Visuel Pur* (`0 mot/min` · `6,2 s` · Palette Crème `#FFF7E9` & Terre `#A58D79`)
<img src="./assets/boards/board_broll_luxury_hook_v2.png" alt="Planche Forensique V2 — Luxury B-Roll Hook" width="100%"/>

#### 6. Archétype *Face-Cam Réflexion & Typographie Impact* (`228,1 mots/min` · Anglais · Cadrage Regard)
<img src="./assets/boards/board_motivational_caps_v2.png" alt="Planche Forensique V2 — Face-Cam Impact" width="100%"/>

#### 7. Archétype *Clean-Feed Fast-Cut Esthétique* (`39,7 cuts/min` · Sans Sous-Titres Incrustés)
<img src="./assets/boards/board_cleanfeed_fastcut_v2.png" alt="Planche Forensique V2 — Clean-Feed Fast-Cut" width="100%"/>

#### 8. Archétype *Motion Design & Breakdown After Effects* (`38,5 cuts/min` · Split-Screen UI · Accent Cobalt `#1410F3`)
<img src="./assets/boards/board_motion_design_dvebqccescx_v2.png" alt="Planche Forensique V2 — Motion Design Breakdown" width="100%"/>

#### 9. Archétype *Kinetic Typography & Boucle OLED Continue* (`8,0 s` Sans Cut · `483` Blocs OCR · Accent Lilas `#A381C8` sur `#020003`)
<img src="./assets/boards/board_motion_design_dgcvtzeyvck_v2.png" alt="Planche Forensique V2 — Kinetic Typography Loop" width="100%"/>

</details>

---

### Panoramas Multi-Sources & Courbes de Détection de Climax (`OmniTrend` · `MangaTrend` · `Shinobi`)

<table>
  <tr>
    <td width="50%" align="center">
      <b>Panorama Viral Cinéma, Anime & Créateurs (OmniTrend)</b><br/><br/>
      <img src="./assets/charts/panorama_omnitrend.png" alt="Panorama OmniTrend" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>Détection de Pics Audio/Visuels — Cinéma 2026</b><br/><br/>
      <img src="./assets/charts/movie_the_odyssey_2026_peaks.png" alt="Movie Climax Peaks" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>Radar Multi-Mangas Tendances 2026 (AniList × MAL × Sakuga)</b><br/><br/>
      <img src="./assets/charts/panorama_2026_trending_mangas.png" alt="Panorama Trending Mangas 2026" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>Courbe d'Intensité Sakuga — One Piece Ép. 1015</b><br/><br/>
      <img src="./assets/charts/one_piece_E1015_peaks.png" alt="One Piece Ep 1015 Climax Peaks" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b> Classement Complet des 1 013 Épisodes Naruto / Shippuden / Boruto</b><br/><br/>
      <img src="./assets/charts/panorama_1013_naruto_episodes.png" alt="Panorama 1013 Episodes Naruto" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>Climax Détectés — Shippuden Ép. 477 (Naruto vs Sasuke)</b><br/><br/>
      <img src="./assets/charts/naruto_shippuden_ep477_peaks.png" alt="Naruto Shippuden Ep 477 Peaks" width="100%"/>
    </td>
  </tr>
</table>

---

## Benchmarks & Temps d'Exécution Réels

Tous les chronométrages ci-dessous ont été mesurés **de bout en bout (End-to-End)** lors d'exécutions réelles sur Kaggle Cloud, incluant l'installation des dépendances dans le conteneur isolé, le traitement média et l'export des artefacts :

| Pipeline / Module | Environnement d'Exécution | Charge Réelle Traitée | Temps Total Mesuré | Débit / Cadence Moyenne | Empreinte `.mp4` Locale | Statut |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **`Instagrapling`** *(Profil unitaire)* | Scrapling Local + Kaggle 4-vCPU (`4 workers`) | `72 / 72` Reels HD (`281,42 Mo`) | **`34,0 s`** | **`2,12 Reels / s`** (`0,47 s/Reel`) | **`0 Mo`** | `0 erreur` |
| **`Instagrapling`** *(Batch multi-profils)* | Scrapling Local + Kaggle 4-vCPU (`4 workers`) | `427 / 427` Reels HD (`1 338,18 Mo`) | **`857,4 s`** *(14m 17s)* | **`~30 Reels / min`** | **`0 Mo`** | `0 erreur` |
| **`Instagrapling`** *(Profil Motion Design)* | Scrapling Stealth + Kaggle 4-vCPU (`4 workers`) | `21 / 21` Reels HD (`48,44 Mo`) | **`113,0 s`** *(dl CDN)* | **`100 %` complétion CDN** | **`0 Mo`** | `0 erreur` |
| **`Instagrapling`** *(Campagne Lots 1→10)* | Scrapling Local + `10` Runs Kaggle Privés | **`2 381` Reels** sur `30` créateurs (**`16,11 Go`**) | **Cumulé sur 10 lots** | **`100 %` complétion CDN** | **`0 Mo`** | `0 erreur` |
| **`ReelForensics V2`** *(Mode GPU T4)* | Kaggle **GPU Tesla T4 16 Go** (`Qwen2.5-VL-3B` FP16 + `Whisper` + `EasyOCR`) | `5` Reels complets → `5` Planches UHD + Studio HTML | **`216,3 s`** *(3m 36s)* | **`43,3 s / Reel`** *(tout inclus)* | **`0 Mo`** | `0 erreur` |
| **`ReelForensics V2`** *(Mode CPU Express)* | Kaggle **4-vCPU MKL** (`BLIP` float32 batché + `EasyOCR` 720p + `Whisper base`) | `7` Reels multilingues → `7` Planches `3080×2940` + HTML | **`586,1 s`** *(9m 46s)* | **`83,7 s / Reel`** *(sans GPU)* | **`0 Mo`** | `0 erreur` |
| **`OmniTrendScrapling`** | Scrapling (IMDb + AniList + YT) + Kaggle Clipper | `7` sources longues → **`28` clips HD** (`14` `16:9` + `14` `9:16`, `190,4 Mo`) | **`1 005,7 s`** *(16m 46s)* | **`35,9 s / clip HD`** | **`0 Mo`** | `0 erreur` |
| **`MangaTrendScrapling`** | Scrapling (AniList + MAL + Sakuga) + Kaggle Clipper | `10` épisodes complets → **`40` clips HD** (`20` `16:9` + `20` `9:16`, `263,9 Mo`) | **`1 474,5 s`** *(24m 35s)* | **`36,9 s / clip HD`** | **`0 Mo`** | `0 erreur` |
| **`ShinobiScrapling`** | Scrapling (`1 013` éps. indexés) + Kaggle Clipper | `6` épisodes cultes → **`24` clips HD** (`12` `16:9` + `12` `9:16`, `125,6 Mo`) | **`839,4 s`** *(13m 59s)* | **`35,0 s / clip HD`** | **`0 Mo`** | `0 erreur` |

---

## Preuves de Tests & Audit de Sécurité

Le dépôt intègre une suite de validation automatisée ([`tests/verify_suite.py`](./tests/verify_suite.py)) qui s'exécute en quelques secondes :
1. **La compilation Python stricte (`-W error`)** de tous les scripts des 5 modules et du package d'installation.
2. **Les parseurs d'URLs et d'identifiants `Instagrapling`** (Reels, Posts `/p/`, paramètres de tracking, `@handles`).
3. **L'exécution complète à froid du moteur `ReelForensics V2`** : analyse cinématographique `DeepFrameInspector`, façonnage typographique multilingue et génération effective d'une planche UHD `3080 × 2940 px` + Studio HTML5.
4. **L'export PDF** multi-pages (en-tête `%PDF-` valide).
5. **Le clipper local et les connecteurs TikTok / X** (parseurs d'identifiants, sans réseau).
6. **La résolution de la CLI unifiée** `scrapling-studio` (17 commandes).
7. **L'audit de sécurité et d'hygiène Git** : zéro `.mp4`/`.mkv`/`.zip`, `.env` protégé, zéro fuite de token `KGAT_`.

En complément, `pytest tests` exécute **51 tests unitaires** sur la couche Kaggle partagée, la logique de retry/rate-limit, le logging structuré et les sondes `doctor` — entièrement hors-ligne, en moins de 10 secondes.

### Sortie réelle de la suite de tests

```text
$ python3 tests/verify_suite.py
=== SUITE DE VALIDATION OPEN-SOURCE : SCRAPLING × KAGGLE MEDIA STUDIO ===
[PASS] 1/7 Compilation Python stricte (-W error) ........... 47 fichiers validés
[PASS] 2/7 Parseurs Instagrapling (Reels, Posts, @Handles) .. OK
[PASS] 3/7 Pipeline ReelForensics V2 (UHD 3080x2940 + HTML) .. OK
[PASS] 4/7 Export PDF des planches forensiques ............. 2 pages PDF OK
[PASS] 5/7 Clipper local + connecteurs TikTok / X .......... OK
[PASS] 6/7 CLI unifiée 'scrapling-studio' .................. 17 commandes résolues
[PASS] 7/7 Audit Sécurité Git (0 MP4, 0 Secret, 23 Assets) . OK
=== TOUS LES TESTS SONT PASSÉS EN 1.79s ===
```

### Garanties de confidentialité Cloud vérifiées
- **Visibilité Kaggle forcée sur privé** : tous les Datasets et Kernels créés par les 5 orchestrateurs définissent `"is_private": true` et sont vérifiés inaccessibles sans authentification (`HTTP 404` sur l'URL publique Kaggle).
- **Gestion propre des secrets** : votre jeton `KAGGLE_API_TOKEN` réside uniquement dans `.env` (`chmod 600`, ignoré par `.gitignore`) et les caches `~/.kaggle` sont nettoyables à tout moment.

---

## Installation & Démarrage Rapide

### 1. Cloner le dépôt & installer l'environnement

```bash
git clone https://github.com/mohamed-amine-ben-mallessa/scrapling-kaggle-media-studio.git
cd scrapling-kaggle-media-studio

# Recommandé : installation reproductible (uv.lock versionné)
uv sync --extra media

# Ou avec pip
pip install -r requirements.txt
pip install -e ".[media]"
scrapling install
```

### 2. Configurer votre clé Kaggle Cloud (`.env`)

```bash
cp .env.example .env
chmod 600 .env
# Éditez .env et renseignez : KAGGLE_API_TOKEN=KGAT_votre_cle_ici
```

### 3. Lancer n'importe lequel des 5 pipelines

```bash
# 1) Indexer un profil Instagram en local (JSON/CSV léger) puis archiver les MP4 sur Kaggle Cloud
python3 Instagrapling/download_profile.py https://www.instagram.com/nom_du_createur/ --index-only
python3 Instagrapling/kaggle_cli.py deploy
python3 Instagrapling/kaggle_cli.py status -w

# 2) Générer des Planches Forensiques UHD (3080x2940) + Studio HTML5 sur Kaggle GPU T4 (ou --cpu-only)
python3 ReelForensics/kaggle_forensics_cli.py deploy --creators createur_1 createur_2
python3 ReelForensics/kaggle_forensics_cli.py status -w
python3 ReelForensics/kaggle_forensics_cli.py reports -o ReelForensics/output_v2

# 3) Découvrir et découper les climax Cinéma (IMDb) + Anime + Créateurs en 16:9 & 9:16 sur Kaggle
python3 OmniTrendScrapling/omnitrend_cli.py --top-movies 5 --top-anime 3
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py deploy
python3 OmniTrendScrapling/kaggle_omnitrend_cli.py status -w

# 4) Scanner les mangas tendances de l'année et extraire 40 clips Sakuga HD sur Kaggle
python3 MangaTrendScrapling/mangatrend_pipeline.py --discover-only
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py deploy
python3 MangaTrendScrapling/kaggle_mangatrend_cli.py status -w

# 5) Classer les 1 013 épisodes de Naruto/Shippuden/Boruto et découper les climax sur Kaggle
python3 ShinobiScrapling/shinobi_pipeline.py --rank-only
python3 ShinobiScrapling/kaggle_shinobi_cli.py deploy
python3 ShinobiScrapling/kaggle_shinobi_cli.py status -w
```

---

## CLI Unifiée, Mode Local & Extras

### Une seule commande

```bash
pip install -e .            # ou : uv sync
scrapling-studio list       # 17 commandes pipeline + doctor + serve
scrapling-studio verify     # suite de tests + audit sécurité
```

| Groupe | Commandes | Rôle |
| :--- | :--- | :--- |
| Instagram | `instagram-index`, `instagram-reel`, `instagram-batch`, `instagram-kaggle` | Indexation locale puis archivage Kaggle |
| Forensics | `forensics-kaggle`, `forensics-pdf` | Analyse UHD sur Kaggle, export PDF |
| OmniTrend | `omnitrend-scan`, `omnitrend-kaggle`, `omnitrend-local`, `tiktok`, `x` | Découverte, découpe Kaggle/locale, TikTok et X |
| MangaTrend | `mangatrend-scan`, `mangatrend-kaggle` | Radar mangas et découpe sakuga |
| Shinobi | `shinobi-rank`, `shinobi-kaggle`, `shinobi-publish` | Classement, découpe cloud, publication dataset |
| Diagnostic | `doctor` | Vérification de l'environnement, des identifiants et de l'outillage |
| Interface web | `serve` | Dashboard local FastAPI + HTMX des runs, planches et rapports |

### Docteur (`doctor`)

`scrapling-studio doctor` audite la machine en une passe et affiche un rapport aligné `[OK]` / `[WARN]` / `[FAIL]` avec une piste de correction pour chaque anomalie. Aucun accès réseau par défaut, et aucune valeur secrète n'est affichée (le token Kaggle se limite à un préfixe court et à sa longueur).

```bash
scrapling-studio doctor            # hors-ligne : Python, paquet, présence du token, FFmpeg, yt-dlp, Scrapling, disque, git
scrapling-studio doctor --online   # authentifie aussi le compte Kaggle (timeout de 8 s)
scrapling-studio doctor --json     # sortie JSON exploitable en CI
scrapling-studio doctor --strict   # les avertissements deviennent bloquants (code de sortie 1)
```

Le code de sortie vaut `0` si aucun contrôle n'échoue, `1` sinon (`--strict` échoue aussi sur les avertissements).

### Interface web

`scrapling-studio serve` lance un **dashboard local FastAPI + HTMX**. HTMX est embarqué (aucun build, aucune requête externe) et rien ne quitte la machine.

- Grille de vignettes de tous les runs trouvés dans `assets/`, `ReelForensics/output*`, `local_clips/` — ou tout `--root` ajouté.
- Planches UHD, courbes, PDF et studios HTML servis en pleine résolution depuis le disque.
- Panneau `doctor` avec relance et mode en ligne optionnel.
- Deux actions fixes, limitées au loopback : suite de validation et dry-run du clipper.
- API JSON sur `/api/runs`.

```bash
pip install -e ".[web]"        # ou : uv sync --extra web
scrapling-studio serve --open  # http://127.0.0.1:8000
scrapling-studio serve --port 9000 --root D:\runs\batch10
```

<img src="./assets/webui.png" alt="Interface web locale Scrapling Studio" width="100%"/>

### Découpe locale sans compte Kaggle

`OmniTrendScrapling/local_clipper.py` applique le même détecteur multimodal (`0,42 × mouvement + 0,24 × coupes + 0,34 × audio`) et exporte les masters `16:9` + `9:16` avec FFmpeg. Les sources téléchargées sont supprimées sauf avec `--keep-source`.

```bash
python3 OmniTrendScrapling/local_clipper.py --dry-run --limit 3
python3 OmniTrendScrapling/local_clipper.py --limit 3 --top-k 2
```

### Rapports PDF

```bash
python3 ReelForensics/export_pdf.py -i ReelForensics/output_v2 -o forensic_report.pdf
python3 ReelForensics/kaggle_forensics_cli.py reports -o output_v2 --pdf report.pdf
```

### Connecteurs TikTok & X

```bash
python3 OmniTrendScrapling/tiktok_scout.py --urls https://www.tiktok.com/@user/video/7300000000000000000
python3 OmniTrendScrapling/x_scout.py --ids 1800000000000000000
```

### Publication du dataset Kaggle

```bash
python3 ShinobiScrapling/publish_dataset.py --dry-run
python3 ShinobiScrapling/publish_dataset.py             # public
python3 ShinobiScrapling/publish_dataset.py --private   # privé
```

---

## Structure du Monorepo

```text
.
├── assets/
│   ├── logo.svg / logo-mark.svg    # Identité typographique (voir assets/LOGO.md)
│   ├── social-preview.png          # Carte sociale 1280x640
│   ├── banner-hero.svg             # Bannière vectorielle du projet
│   ├── architecture-flow.svg       # Schéma d'architecture Scrapling -> Kaggle Cloud
│   ├── badges/                     # Badges SVG vectoriels autonomes
│   ├── logos/                      # Logos SVG des 11 plateformes scrapées & moteurs IA
│   ├── boards/                     # 7 Planches Forensiques UHD (3080x2940 .png)
│   └── charts/                     # 6 Panoramas & Courbes de détection de climax (.png)
├── scrapling_studio/               # Package installable : CLI unifiée `scrapling-studio`
├── Instagrapling/                  # Module 1 : Indexeur Instagram GraphQL & Archiveur Kaggle 4-workers
├── ReelForensics/                  # Module 2 : Analyseur Multimodal V2 + export_pdf.py
├── OmniTrendScrapling/             # Module 3 : Chasseur IMDb / AniList / YouTube / TikTok / X + local_clipper.py
├── MangaTrendScrapling/            # Module 4 : Radar Live Multi-Mangas & Détecteur de Climax Sakuga
├── ShinobiScrapling/               # Module 5 : Classement 1 013 épisodes, découpeur cloud & publication dataset
├── tests/
│   └── verify_suite.py             # Validation 7 étapes : compile, parseurs, UHD, PDF, connecteurs, CLI, audit Git
├── .github/                        # Workflow CI, templates issues/PR
├── .env.example                    # Modèle de configuration pour KAGGLE_API_TOKEN
├── .gitignore                      # Protection stricte (.env, *.mp4, *.zip, downloads/)
├── CONTRIBUTING.md                 # Guide de contribution Open-Source
├── LICENSE                         # Licence MIT
├── pyproject.toml                  # Packaging, console script, configuration ruff/pytest
├── requirements.txt                # Dépendances Python unifiées (fallback pip)
└── uv.lock                         # Lockfile reproductible
```

---

## Licence & Usage Responsable

Distribué sous licence **MIT** (voir [`LICENSE`](./LICENSE)). Ce logiciel est conçu pour la recherche en vision par ordinateur, l'analyse éditoriale et l'étude statistique des médias publics. Respectez toujours les conditions d'utilisation des plateformes interrogées et les droits des créateurs de contenu.

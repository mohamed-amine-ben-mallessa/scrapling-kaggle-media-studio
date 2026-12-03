<div align="center">

<img src="../assets/logos/instagram.svg" width="52" height="52" alt="Instagram"/>
&nbsp;&nbsp;
<img src="../assets/logos/whisper_vlm.svg" width="52" height="52" alt="Whisper VLM OpenCV"/>
&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="52" height="52" alt="Kaggle GPU T4"/>

# ReelForensics V2 — Rétro-Ingénierie Multimodale & Planches « ADN Créateur » UHD

**Déconstruction image par image (`OpenCV` saillance/bokeh + `EasyOCR` typographie `#HEX` + `Whisper` WPM + `Qwen2.5-VL-3B` / `BLIP`) et génération automatique de planches analytiques `3080 × 2940 px` + Studio HTML5 interactif.**

[Retour au Monorepo Principal](../README.md)

</div>

---

## Anatomie du Pipeline Forensique V2

1. **`forensic_analyzer.py` — Moteur Cinématographique & Audio** :
   - **Détection de coupes & dynamique caméra** : histogrammes HSV inter-frames + flux optique dense de Farnebäck (`cuts/min`, durée moyenne de plan `ASL`, densité de coupes dans le Hook `0–3 s`, classification *Fixe / Punch-In / Panoramique / Handheld*).
   - **`DeepFrameInspector` (Cadrage, Saillance & Bokeh)** : carte de saillance spectrale normalisée `(fx, fy)`, détection de visages multi-échelle, règle de composition (*Règle des Tiers*, *Centrage Symétrique*, *Split-Screen Vertical 50/50*) et ratio de netteté Laplacienne sujet/arrière-plan (*Bokeh prononcé* vs *Deep Focus*).
   - **Colorimétrie & Harmonie HSV (36 bins)** : extraction K-Means des `6` couleurs dominantes `#HEX` + classification automatique (*Teal & Orange*, *Complémentaire*, *Analogue*, *Monochrome*).
   - **Typographie & Couleurs des Sous-Titres (`EasyOCR`)** : support natif `Français`, `Anglais` et `Arabe RTL` (`raqm` / `python-bidi`), mesure de l'épaisseur du trait (*Regular / Bold / Extra-Bold*), détection des cartouches pleins (*Solid Pill*) et extraction des codes `#HEX` texte/fond.
   - **Script & Débit de Parole (`Whisper`)** : transcription horodatée au mot près, calcul précis du débit (`mots/min`) et alignement temporel sous chaque vignette du storyboard.
2. **`board_renderer.py` — Rendu Graphique UHD (`3080 × 2940 px`)** :
   - Génère une planche éditoriale haute densité comprenant KPIs de rythme, double courbe Énergie Audio + Mouvement Optique avec marqueurs de cuts, Storyboard `8` plans annotés (réticule de saillance + grille des tiers + nuancier `#HEX` local + extrait parlé), ADN Couleur/Typo et Recette de Réplication IA.
3. **`html_frame_inspector.py` — Studio HTML5 Interactif** :
   - Application autonome sans dépendance réseau permettant d'inspecter chaque plan, filtrer par créateur et copier les codes `#HEX` en un clic.

---

## Exemples de Planches Générées (`3080 × 2940 px`)

<div align="center">
  <img src="../assets/boards/board_tech_editorial_v2.png" alt="Planche Forensique Tech Editorial V2" width="100%"/>
  <br/><br/>
  <img src="../assets/boards/board_cinema_hypercut_v2.png" alt="Planche Forensique Cinema Hypercut V2" width="100%"/>
  <br/><br/>
  <img src="../assets/boards/board_dark_minimal_arabic_v2.png" alt="Planche Forensique Dark Minimal Arabic V2" width="100%"/>
  <br/><br/>
  <img src="../assets/boards/board_motion_design_dvebqccescx_v2.png" alt="Planche Forensique Motion Design Breakdown V2" width="100%"/>
</div>

---

## Benchmarks & Temps d'Exécution sur Kaggle Cloud

| Mode d'Exécution | Modèle Vision Actif | Échantillon | Temps Total Mesuré | Cadence par Reel | Sorties Générées |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Kaggle GPU Tesla T4 (16 Go)** | `Qwen/Qwen2.5-VL-3B-Instruct` (FP16) | `5` Reels | **`216,3 s`** *(3m 36s)* | **`43,3 s / Reel`** | Planches UHD `.png` + `index.html` + JSON |
| **Kaggle 4-vCPU Express (`--cpu-only`)** | `Salesforce/blip-image-captioning-base` (MKL batché) | `7` Reels | **`586,1 s`** *(9m 46s)* | **`83,7 s / Reel`** | `7` Planches `3080×2940` + `index.html` + JSON |

---

## Utilisation

```bash
# Exécution sur Kaggle GPU T4 (recommandé : active Qwen2.5-VL-3B-Instruct)
python3 ReelForensics/kaggle_forensics_cli.py deploy --creators createur_1 createur_2 --per-creator 2
python3 ReelForensics/kaggle_forensics_cli.py status -w
python3 ReelForensics/kaggle_forensics_cli.py reports -o ReelForensics/output_v2

# Exécution Express sans quota GPU (4-vCPU MKL)
python3 ReelForensics/kaggle_forensics_cli.py deploy --creators createur_1 createur_2 --cpu-only
python3 ReelForensics/kaggle_forensics_cli.py status -w
```

<div align="center">

<img src="../assets/logos/instagram.svg" width="56" height="56" alt="Instagram"/>
&nbsp;&nbsp;&nbsp;
<img src="../assets/logos/scrapling.svg" width="56" height="56" alt="Scrapling"/>
&nbsp;&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="56" height="56" alt="Kaggle Cloud"/>

# Instagrapling — Indexeur Furtif Instagram & Archiveur Cloud 4-Workers

**Pagination intégrale des Reels Instagram via `Scrapling` (TLS Chrome + GraphQL) et téléchargement parallèle déporté à 100 % sur Kaggle Cloud privé (`0 Mo` de `.mp4` en local).**

[Retour au Monorepo Principal](../README.md)

</div>

---

## Comment ça fonctionne ?

1. **Amorçage furtif TLS (`ig_scrapling.py`)** :
   - Ouvre une `FetcherSession(impersonate="chrome")` vers la page publique du profil ou du Reel.
   - Extrait à la volée les jetons de sécurité `csrftoken`, `lsd` (`LSD`) et l'`user_id` numérique sans nécessiter d'identifiants de connexion Instagram.
   - En cas de restriction d'IP ou de challenge dynamique, bascule automatiquement sur `StealthySession` (navigateur sans tête furtif).
2. **Pagination GraphQL complète (`doc_id = 26113585294995679`)** :
   - Parcourt l'endpoint `xdt_api__v1__clips__user__connection_v2` par pages de `12` Reels via curseur `max_id` jusqu'à épuisement complet du profil.
   - Pour chaque vidéo, sélectionne dans `video_versions` le flux CDN `.mp4` de plus haute définition (`width × height`) et sauvegarde un catalogue léger (`catalog.json` + `catalog.csv`).
3. **Archivage Cloud multi-thread (`kaggle_cli.py`)** :
   - Envoie uniquement `catalog.json` vers un **Dataset Kaggle privé** (`is_private: true`).
   - Lance un **Kernel Kaggle privé** équipé de `4` workers concurrents qui téléchargent directement les `.mp4` entre le CDN d'Instagram et le disque haute vitesse de Kaggle (`> 2 Reels / seconde`).

---

## Temps d'Exécution & Preuves de Tests Réels

| Scénario Testé | Volume Traité | Temps d'Exécution | Débit Mesuré | Stockage `.mp4` Local | Résultat |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Profil créateur complet (unitaire)** | `72 / 72` Reels (`281,42 Mo`) | **`34,0 s`** | **`2,12 Reels / s`** | `0 Mo` | `100 %` (`0` erreur) |
| **Lot multi-créateurs (`download_batch.py`)** | `427 / 427` Reels (`1 338,18 Mo`) | **`857,4 s`** *(14m 17s)* | **`~30 Reels / min`** | `0 Mo` | `100 %` (`0` erreur) |
| **Validation cumulée (Lots 1 à 9)** | **`2 360` Reels** (`29` profils · **`16,06 Go`**) | `9` exécutions Kaggle | `100 %` complétion CDN | `0 Mo` | `100 %` (`0` erreur) |

---

## Commandes CLI

```bash
# 1. Indexer un profil entier en local sans télécharger aucun fichier .mp4 (~3 à 8 s)
python3 Instagrapling/download_profile.py https://www.instagram.com/nom_du_createur/ --index-only

# 2. Indexer une liste mixte de profils et de Reels depuis targets.txt
cp Instagrapling/targets.example.txt Instagrapling/targets.txt
python3 Instagrapling/download_batch.py --targets Instagrapling/targets.txt --index-only

# 3. Déclencher l'archivage parallèle 4-workers sur votre compte Kaggle privé
python3 Instagrapling/kaggle_cli.py deploy
python3 Instagrapling/kaggle_cli.py status -w
```

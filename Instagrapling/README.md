<div align="center">

<img src="../assets/logos/instagram.svg" width="56" height="56" alt="Instagram"/>
&nbsp;&nbsp;&nbsp;
<img src="../assets/logos/scrapling.svg" width="56" height="56" alt="Scrapling"/>
&nbsp;&nbsp;&nbsp;
<img src="../assets/logos/kaggle.svg" width="56" height="56" alt="Kaggle Cloud"/>

# Instagrapling — Stealth Instagram Indexer & 4-Worker Cloud Archiver

**Full Instagram Reels pagination through `Scrapling` (Chrome TLS + GraphQL) with parallel download fully offloaded to a private Kaggle Cloud account (`0 MB` of `.mp4` stored locally).**

[Back to the main monorepo](../README.md) · [Français](../README.fr.md)

</div>

---

## How does it work?

1. **Stealth TLS bootstrap (`ig_scrapling.py`)**:
   - Opens a `FetcherSession(impersonate="chrome")` against the public profile or Reel page.
   - Extracts on the fly the `csrftoken`, `lsd` (`LSD`) security tokens and the numeric `user_id` without any Instagram login credentials.
   - If the IP gets rate-limited or hit by a dynamic challenge, automatically falls back to `StealthySession` (a stealth headless browser).
2. **Complete GraphQL pagination (`doc_id = 26113585294995679`)**:
   - Walks the `xdt_api__v1__clips__user__connection_v2` endpoint in pages of `12` Reels using the `max_id` cursor until the profile is fully exhausted.
   - For every video, selects the highest-definition CDN `.mp4` stream (`width × height`) from `video_versions` and saves a lightweight catalog (`catalog.json` + `catalog.csv`).
3. **Multi-threaded cloud archiving (`kaggle_cli.py`)**:
   - Uploads only `catalog.json` to a **private Kaggle Dataset** (`is_private: true`).
   - Starts a **private Kaggle Kernel** with `4` concurrent workers that download the `.mp4` files straight from the Instagram CDN to Kaggle's high-speed disk (`> 2 Reels / second`).

---

## Runtime & Real Test Evidence

| Tested Scenario | Processed Volume | Runtime | Measured Throughput | Local `.mp4` Storage | Result |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Full creator profile (single)** | `72 / 72` Reels (`281.42 MB`) | **`34.0 s`** | **`2.12 Reels / s`** | `0 MB` | `100%` (`0` error) |
| **Multi-creator batch (`download_batch.py`)** | `427 / 427` Reels (`1,338.18 MB`) | **`857.4 s`** *(14m 17s)* | **`~30 Reels / min`** | `0 MB` | `100%` (`0` error) |
| **Cumulative validation (Batches 1 to 9)** | **`2,360` Reels** (`29` profiles · **`16.06 GB`**) | `9` Kaggle runs | `100%` CDN completion | `0 MB` | `100%` (`0` error) |

---

## CLI Commands

```bash
# 1. Index a full profile locally without downloading any .mp4 (~3 to 8 s)
python3 Instagrapling/download_profile.py https://www.instagram.com/creator_handle/ --index-only

# 2. Index a mixed list of profiles and Reels from targets.txt
cp Instagrapling/targets.example.txt Instagrapling/targets.txt
python3 Instagrapling/download_batch.py --targets Instagrapling/targets.txt --index-only

# 3. Trigger the 4-worker parallel archiving on your private Kaggle account
python3 Instagrapling/kaggle_cli.py deploy
python3 Instagrapling/kaggle_cli.py status -w
```
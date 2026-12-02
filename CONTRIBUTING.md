# Contribuer à Scrapling × Kaggle Media Studio

Merci pour votre intérêt pour le projet ! Les *Pull Requests*, *Issues* et ajouts de nouveaux connecteurs **Scrapling** sont les bienvenus.

## Règles d'architecture du dépôt

1. **100 % Scrapling pour la collecte Web** : utilisez `FetcherSession(impersonate="chrome")` pour les requêtes HTTP rapides et `StealthySession` uniquement en repli anti-bot (Cloudflare Turnstile).
2. **Zéro fichier vidéo lourd (`.mp4`, `.mkv`, `.zip`) dans Git** : le téléchargement massif, le découpage `FFmpeg` et l'inférence GPU lourde (`Whisper`, `EasyOCR`, `Qwen2.5-VL`) s'exécutent dans des Notebooks Kaggle **privés** (`is_private: true`).
3. **Zéro secret en dur** : la clé `KAGGLE_API_TOKEN` est lue exclusivement depuis l'environnement ou `.env` (ignoré par Git).
4. **Validation obligatoire avant PR** :
   ```bash
   python3 tests/verify_suite.py
   ```

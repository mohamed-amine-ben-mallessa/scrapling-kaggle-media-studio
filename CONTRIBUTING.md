# Contributing to Scrapling × Kaggle Media Studio

Thanks for your interest in the project! *Pull Requests*, *Issues* and new **Scrapling** connectors are welcome.

## Repository architecture rules

1. **100% Scrapling for web collection**: use `FetcherSession(impersonate="chrome")` for fast HTTP requests and `StealthySession` only as an anti-bot fallback (Cloudflare Turnstile).
2. **Zero heavy video files (`.mp4`, `.mkv`, `.zip`) in Git**: bulk downloading, `FFmpeg` cutting and heavy GPU inference (`Whisper`, `EasyOCR`, `Qwen2.5-VL`) run inside **private** Kaggle Notebooks (`is_private: true`).
3. **Zero hard-coded secrets**: the `KAGGLE_API_TOKEN` key is read exclusively from the environment or `.env` (ignored by Git).
4. **Mandatory validation before a PR**:
   ```bash
   python3 tests/verify_suite.py
   ```

## Adding a new source connector

1. Create a dedicated extractor in the relevant module (or a new module folder).
2. Reuse the existing `FetcherSession` / `StealthySession` pattern — do not introduce `requests`, `httpx` or Selenium.
3. Keep the output schema consistent: a lightweight `catalog.json` + `catalog.csv`.
4. Add at least one parser test in `tests/verify_suite.py` and register the script in `scrapling_studio/cli.py`.
5. Document the connector in the module `README.md` (English) and in the root source table.

## Packaging rules

- New runnable scripts must be reachable through the unified CLI: add an entry to `COMMANDS` in `scrapling_studio/cli.py`.
- Keep `pyproject.toml` dependencies in sync with `requirements.txt`, then refresh the lockfile:

  ```bash
  uv lock
  ```

- Build and smoke-test the wheel before submitting:

  ```bash
  pip wheel . --no-deps -w dist
  ```

## Commit convention

We follow [Conventional Commits](https://www.conventionalcommits.org/):

```text
feat(instagram): add Reels cursor fallback
fix(forensics): handle empty OCR frames
docs(readme): add benchmark for CPU mode
```

## Code style

- Python ≥ 3.11, standard library first.
- No `SyntaxWarning` and no unused imports (`python -W error -m compileall`).
- Type hints on public functions.
- Comments and docstrings in English.

## Reporting bugs

Open an issue with the reproduction command, the full traceback, your OS/Python version and whether you ran locally or on Kaggle.
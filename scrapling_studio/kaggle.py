#!/usr/bin/env python3
"""Shared Kaggle orchestration helpers for the five studio pipelines.

Every pipeline CLI (Instagrapling, ReelForensics, OmniTrendScrapling,
MangaTrendScrapling and ShinobiScrapling) used to carry its own copy of the
same `.env` loader, token guard, ``kaggle`` subprocess wrapper, dataset
upsert logic, status polling loop and output downloader.  This module holds
the single implementation so the CLIs only keep their pipeline-specific
notebook builders and argparse layouts.

The helpers never read or write credentials on disk: they only forward the
``KAGGLE_API_TOKEN`` environment variable (or the token found in a local
``.env`` file) to the official ``kaggle`` CLI and Python API.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

#: Repository root (``<repo>/scrapling_studio/kaggle.py`` -> ``<repo>``).
REPO_ROOT = Path(__file__).resolve().parent.parent

#: Error shown when ``KAGGLE_API_TOKEN`` cannot be resolved anywhere.
DEFAULT_TOKEN_MISSING_MESSAGE = (
    "[!] Variable d'environnement KAGGLE_API_TOKEN manquante (ni dans l'environnement ni dans .env).\n"
    "    Exécutez : export KAGGLE_API_TOKEN='KGAT_...' ou placez-la dans un fichier .env."
)

#: Error shown when the Kaggle username cannot be resolved.
DEFAULT_USERNAME_MISSING_MESSAGE = "[!] Impossible d'identifier l'utilisateur Kaggle."

#: Status fragments that mean a kernel reached a final state.
TERMINAL_STATUS_MARKERS: tuple[str, ...] = ("complete", "error", "cancel")


def env_candidates() -> List[Path]:
    """Return the ``.env`` files to probe, de-duplicated and ordered.

    The list starts with ``/home/user/.env`` (historical Kaggle layout), then
    the current working directory, the repository root and its parent.  It is
    exposed as a function so tests can monkeypatch the probe list.
    """
    raw = [
        Path("/home/user/.env"),
        Path.cwd() / ".env",
        REPO_ROOT / ".env",
        REPO_ROOT.parent / ".env",
    ]
    seen: set[str] = set()
    candidates: List[Path] = []
    for candidate in raw:
        key = os.path.normcase(str(candidate))
        if key in seen:
            continue
        seen.add(key)
        candidates.append(candidate)
    return candidates


def load_dotenv_into(env: Dict[str, str]) -> None:
    """Merge ``KEY=VALUE`` pairs from the first available ``.env`` files.

    Blank lines, comments (``# ...``) and lines without ``=`` are ignored.
    Values may be wrapped in single or double quotes, which are stripped.
    Existing keys in ``env`` are never overridden (``setdefault`` semantics).
    """
    for candidate in env_candidates():
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            value = value.strip().strip("'").strip('"')
            if key and key not in env:
                env[key] = value


def require_token_env(missing_message: Optional[str] = None) -> Dict[str, str]:
    """Return an environment copy containing a non-empty ``KAGGLE_API_TOKEN``.

    ``os.environ`` is only consulted if the variable is present there; the
    local ``.env`` files are used as a fallback.  Once resolved, the token is
    exported back into ``os.environ`` so the official ``kaggle`` CLI and API
    pick it up transparently.  Exits with a clear message when no token can be
    found.
    """
    env = os.environ.copy()
    if not env.get("KAGGLE_API_TOKEN", "").strip():
        load_dotenv_into(env)
    token = env.get("KAGGLE_API_TOKEN", "").strip()
    if not token:
        sys.exit(missing_message or DEFAULT_TOKEN_MISSING_MESSAGE)
    os.environ["KAGGLE_API_TOKEN"] = token
    return env


def _make_kaggle_api() -> Any:
    """Build an unauthenticated :class:`KaggleApi` instance (lazy import)."""
    from kaggle.api.kaggle_api_extended import KaggleApi

    return KaggleApi()


def get_kaggle_username(env: Dict[str, str], missing_message: Optional[str] = None) -> str:
    """Resolve the Kaggle account name owning the pushed assets.

    ``KAGGLE_USERNAME`` wins when set; otherwise the authenticated
    :class:`KaggleApi` configuration is read.  Exits when neither source yields
    a username.
    """
    username = env.get("KAGGLE_USERNAME", "").strip()
    if username:
        return username

    token = env.get("KAGGLE_API_TOKEN", "").strip()
    if token:
        os.environ["KAGGLE_API_TOKEN"] = token
    api = _make_kaggle_api()
    api.authenticate()
    username = str(api.config_values.get("username") or "").strip()
    if not username:
        sys.exit(missing_message or DEFAULT_USERNAME_MISSING_MESSAGE)
    return username


def run_kaggle_cmd(args: List[str], env: Dict[str, str]) -> str:
    """Run ``kaggle <args>`` and return its combined stdout/stderr.

    Raises :class:`RuntimeError` carrying the captured output when the CLI
    exits with a non-zero status.
    """
    proc = subprocess.run(
        ["kaggle", *args],
        env=env,
        text=True,
        capture_output=True,
    )
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    if proc.returncode != 0:
        raise RuntimeError(f"Commande 'kaggle {' '.join(args)}' échouée (code {proc.returncode}) :\n{out}")
    return out.strip()


def build_dataset_metadata(
    username: str,
    slug: str,
    title: str,
    *,
    private: bool = True,
    license_name: str = "MIT",
    subtitle: Optional[str] = None,
    description: Optional[str] = None,
    keywords: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Build the ``dataset-metadata.json`` payload for a Kaggle dataset."""
    metadata: Dict[str, Any] = {
        "title": title,
        "id": f"{username}/{slug}",
        "licenses": [{"name": license_name}],
        "isPrivate": bool(private),
    }
    if subtitle:
        metadata["subtitle"] = subtitle
    if description:
        metadata["description"] = description
    if keywords:
        metadata["keywords"] = list(keywords)
    return metadata


def ensure_dataset(
    env: Dict[str, str],
    username: str,
    slug: str,
    title: str,
    folder: Path,
    *,
    private: bool = True,
    license_name: str = "MIT",
    subtitle: Optional[str] = None,
    description: Optional[str] = None,
    keywords: Optional[Sequence[str]] = None,
    version_message: Optional[str] = None,
    update_notice: Optional[str] = None,
    create_notice: Optional[str] = None,
) -> str:
    """Create or version the Kaggle dataset materialised in ``folder``.

    Writes ``dataset-metadata.json`` (with the ``isPrivate`` flag) inside
    ``folder``, then detects an existing dataset via
    ``api.dataset_list(user=..., search=slug)`` and calls either
    ``kaggle datasets version`` or ``kaggle datasets create``.  Returns the
    ``"<username>/<slug>"`` reference.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ref = f"{username}/{slug}"
    metadata = build_dataset_metadata(
        username,
        slug,
        title,
        private=private,
        license_name=license_name,
        subtitle=subtitle,
        description=description,
        keywords=keywords,
    )
    (folder / "dataset-metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    api = _make_kaggle_api()
    api.authenticate()
    existing = [getattr(dataset, "ref", "") for dataset in api.dataset_list(user=username, search=slug)]

    if ref in existing:
        print(update_notice or f"[*] Mise à jour du Dataset privé '{ref}'...")
        out = run_kaggle_cmd(
            [
                "datasets",
                "version",
                "-p",
                str(folder),
                "-m",
                version_message or f"Update {slug}",
                "--dir-mode",
                "zip",
            ],
            env,
        )
    else:
        print(create_notice or f"[*] Création du Dataset privé '{ref}'...")
        out = run_kaggle_cmd(
            ["datasets", "create", "-p", str(folder), "--dir-mode", "zip"],
            env,
        )
    print(f"    {out}")
    return ref


def push_kernel(env: Dict[str, str], kernel_dir: Path) -> str:
    """Push the notebook stored in ``kernel_dir`` and return the CLI output."""
    return run_kaggle_cmd(["kernels", "push", "-p", str(kernel_dir)], env)


def _is_terminal_status(status: str) -> bool:
    """Return whether ``status`` denotes a finished Kaggle kernel run."""
    low = status.lower()
    return any(marker in low for marker in TERMINAL_STATUS_MARKERS)


def wait_for_kernel(
    kernel_ref: str,
    env: Dict[str, str],
    *,
    watch: bool = True,
    interval: float = 15,
    timeout_s: float = 7200,
    log: Callable[[str], None] = print,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Poll ``kaggle kernels status`` until the kernel reaches a final state.

    When ``watch`` is false a single status line is emitted and returned.
    Otherwise polls repeat with an exponential-ish backoff (``interval``,
    multiplied by 1.5 each step, capped at 60 seconds) until the status
    contains ``complete``/``error``/``cancel`` or ``timeout_s`` elapses.
    Returns the last raw status string.  ``log`` and ``sleep`` are injectable
    so the loop can be tested without a network or real waiting.
    """
    status = ""
    elapsed = 0.0
    step = 0
    while True:
        status = run_kaggle_cmd(["kernels", "status", kernel_ref], env)
        log(f"[{time.strftime('%H:%M:%S')}] {status}")
        if not watch:
            return status
        if _is_terminal_status(status):
            return status

        delay = max(1.0, min(float(interval) * (1.5**step), 60.0))
        step += 1
        if elapsed + delay >= timeout_s:
            log(f"[!] Délai d'attente dépassé ({timeout_s:.0f}s) pour '{kernel_ref}'.")
            return status

        sleep(delay)
        elapsed += delay


def download_kernel_output(
    kernel_ref: str,
    env: Dict[str, str],
    output_dir: Path,
    file_pattern: Optional[str],
    *,
    force: bool = True,
    remove_heavy: bool = True,
) -> int:
    """Download a kernel's output files and return how many were fetched.

    ``file_pattern`` is forwarded to :meth:`KaggleApi.kernels_output` (a regex
    or glob, ``None`` downloads everything).  When ``remove_heavy`` is true,
    any ``*.mp4``/``*.zip`` file left in ``output_dir`` is deleted so the
    caller keeps a zero-local-video footprint.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    api = _make_kaggle_api()
    api.authenticate()
    result = api.kernels_output(
        kernel_ref,
        path=str(output_dir),
        file_pattern=file_pattern,
        force=force,
        quiet=False,
    )
    files = result[0] if isinstance(result, tuple) else result
    files = list(files or [])

    if remove_heavy:
        for pattern in ("*.mp4", "*.zip"):
            for heavy in output_dir.rglob(pattern):
                heavy.unlink(missing_ok=True)

    return len(files)

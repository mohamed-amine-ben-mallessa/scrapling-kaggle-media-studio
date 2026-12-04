#!/usr/bin/env python3
"""scrapling_studio.doctor — environment, credential and tooling diagnostics.

The doctor is deliberately defensive: every probe is isolated so a missing
dependency, a broken configuration file or an offline machine can never raise.
It performs **no network access by default**; the single online probe
(``--online``) authenticates against Kaggle and is time-boxed.

Usage
-----
    scrapling-studio doctor
    scrapling-studio doctor --online
    scrapling-studio doctor --json
    scrapling-studio doctor --strict

Secrets are never printed: the Kaggle token is reported as a short prefix and
its length only.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:  # optional dependency: only used as an FFmpeg fallback
    import imageio_ffmpeg as _imageio_ffmpeg
except Exception:  # pragma: no cover - depends on the environment
    _imageio_ffmpeg = None

STATUS_OK = "ok"
STATUS_WARN = "warn"
STATUS_FAIL = "fail"

MIN_PYTHON = (3, 11)
MIN_FREE_BYTES = 2 * 1024**3
ONLINE_TIMEOUT_S = 8.0
PROBE_TIMEOUT_S = 5.0

CHECK_NAMES: tuple[str, ...] = (
    "python",
    "package",
    "kaggle-token",
    "kaggle-credentials",
    "ffmpeg",
    "yt-dlp",
    "scrapling",
    "disk",
    "git",
)

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent

# Files inspected for Kaggle credentials, in priority order. Overridable so
# tests can neutralise the real ``.env`` sitting in the repository.
ENV_FILES: tuple[Path, ...] = (
    Path.cwd() / ".env",
    PROJECT_ROOT / ".env",
    Path.home() / ".env",
)


@dataclass
class Check:
    """Result of a single diagnostic probe."""

    name: str
    status: str
    detail: str
    hint: str = ""

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _run(cmd: list[str], timeout: float = PROBE_TIMEOUT_S) -> tuple[int, str]:
    """Run a short-lived command and return ``(returncode, combined_output)``."""
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    output = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    return proc.returncode, output.strip()


def _mask(secret: str) -> str:
    """Return a non-reversible-enough prefix for display purposes."""
    visible = 4 if len(secret) > 8 else 2
    return secret[:visible] + "…"


def _redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret and len(secret) >= 6:
            text = text.replace(secret, _mask(secret))
    return text


def _dotenv_values() -> dict[str, str]:
    """Parse ``KEY=VALUE`` lines from the known ``.env`` locations.

    Values from the process environment always win; this only supplies
    fallbacks. Never mutates ``os.environ``.
    """
    values: dict[str, str] = {}
    for path in ENV_FILES:
        try:
            if not path.is_file():
                continue
            for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key.startswith("export "):
                    key = key[len("export ") :].strip()
                if key and key not in values:
                    values[key] = value.strip().strip("'").strip('"')
        except Exception:
            continue
    return values


def _lookup(env: dict[str, str], name: str) -> tuple[str, str]:
    """Return ``(value, source)`` for an environment/.env key."""
    value = os.environ.get(name, "").strip()
    if value:
        return value, "environment"
    value = env.get(name, "").strip()
    if value:
        return value, ".env"
    return "", ""


def _kaggle_config_username() -> tuple[str, str]:
    """Read the Kaggle username from the active credentials (no network).

    The environment token (``KAGGLE_API_TOKEN``) takes precedence over a stale
    ``~/.kaggle/kaggle.json``, so we authenticate first and only then fall back
    to the raw config file.
    """
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi
    except Exception:
        return "", "kaggle package unavailable"

    api: Any = None
    try:
        api = KaggleApi()
        api.authenticate()
        values = getattr(api, "config_values", {}) or {}
        username = str(values.get("username") or "").strip()
        if username:
            return username, "active credentials"
    except Exception:
        pass

    try:  # offline fallback when no token is configured
        if api is None:
            api = KaggleApi()
        config = api.read_config_file(quiet=True)
        if isinstance(config, dict):
            username = str(config.get("username") or "").strip()
            if username:
                return username, "kaggle config file"
    except Exception:
        pass
    return "", "not configured"


def _apply_strict(checks: list[Check], strict: bool) -> list[Check]:
    if not strict:
        return checks
    return [
        Check(c.name, STATUS_FAIL, c.detail, c.hint) if c.status == STATUS_WARN else c
        for c in checks
    ]


# --------------------------------------------------------------------------- #
# Individual probes — every one of them is total (never raises)
# --------------------------------------------------------------------------- #
def _check_python() -> Check:
    try:
        info = sys.version_info
        detail = f"{info.major}.{info.minor}.{info.micro} ({platform.python_implementation()})"
        if (info.major, info.minor) >= MIN_PYTHON:
            return Check("python", STATUS_OK, detail)
        return Check(
            "python",
            STATUS_FAIL,
            detail,
            "Install Python 3.11+ (https://www.python.org/downloads/).",
        )
    except Exception as exc:  # pragma: no cover - defensive
        return Check("python", STATUS_FAIL, f"probe error: {type(exc).__name__}")


def _check_package() -> Check:
    try:
        import scrapling_studio

        version = str(getattr(scrapling_studio, "__version__", "unknown"))
        return Check("package", STATUS_OK, f"scrapling_studio {version}")
    except Exception as exc:
        return Check(
            "package",
            STATUS_FAIL,
            f"import failed: {type(exc).__name__}: {exc}",
            "Reinstall with `pip install -e .`.",
        )


def _check_kaggle_token(env: dict[str, str]) -> Check:
    try:
        token, source = _lookup(env, "KAGGLE_API_TOKEN")
        if token:
            return Check(
                "kaggle-token",
                STATUS_OK,
                f"set from {source} (prefix {_mask(token)}, {len(token)} chars)",
            )
        return Check(
            "kaggle-token",
            STATUS_FAIL,
            "KAGGLE_API_TOKEN not found in the environment or .env",
            "Add KAGGLE_API_TOKEN=KGAT_... to .env (see .env.example).",
        )
    except Exception as exc:  # pragma: no cover - defensive
        return Check("kaggle-token", STATUS_FAIL, f"probe error: {type(exc).__name__}")


def _kaggle_authenticate(token: str) -> tuple[bool, str, str]:
    """Authenticate with Kaggle in a daemon thread with a hard timeout.

    Returns ``(authenticated, username, message)``. Output produced by the
    Kaggle client is captured so it can never corrupt ``--json`` output.
    """
    results: queue.Queue[tuple[bool, str, str]] = queue.Queue()

    def worker() -> None:
        buffer = io.StringIO()
        previous = os.environ.get("KAGGLE_API_TOKEN")
        try:
            os.environ["KAGGLE_API_TOKEN"] = token
            from kaggle.api.kaggle_api_extended import KaggleApi

            with redirect_stdout(buffer), redirect_stderr(buffer):
                api = KaggleApi()
                api.authenticate()
                username = str((getattr(api, "config_values", {}) or {}).get("username") or "").strip()
            captured = buffer.getvalue().strip()
            if username:
                results.put((True, username, captured))
            else:
                results.put((False, "", captured or "authenticated but no username available"))
        except BaseException as exc:  # SystemExit/KeyboardInterrupt included on purpose
            results.put((False, "", f"{type(exc).__name__}: {exc} {buffer.getvalue()}".strip()))
        finally:
            if previous is None:
                os.environ.pop("KAGGLE_API_TOKEN", None)
            else:
                os.environ["KAGGLE_API_TOKEN"] = previous

    thread = threading.Thread(target=worker, name="doctor-kaggle-auth", daemon=True)
    thread.start()
    thread.join(ONLINE_TIMEOUT_S)
    if thread.is_alive():
        return False, "", f"timed out after {ONLINE_TIMEOUT_S:.0f}s"
    try:
        return results.get_nowait()
    except queue.Empty:  # pragma: no cover - defensive
        return False, "", "no result returned"


def _check_kaggle_credentials(env: dict[str, str], online: bool) -> Check:
    try:
        username, source = _lookup(env, "KAGGLE_USERNAME")
        if not username:
            username, source = _kaggle_config_username()

        if not online:
            if username:
                return Check(
                    "kaggle-credentials",
                    STATUS_OK,
                    f"configured as {username} ({source}); offline check only",
                    "Run `scrapling-studio doctor --online` to authenticate.",
                )
            return Check(
                "kaggle-credentials",
                STATUS_WARN,
                "no Kaggle username found (KAGGLE_USERNAME or kaggle.json)",
                "Place a kaggle.json in ~/.kaggle or export KAGGLE_USERNAME.",
            )

        token, token_source = _lookup(env, "KAGGLE_API_TOKEN")
        if not token:
            return Check(
                "kaggle-credentials",
                STATUS_FAIL,
                "authentication requested but no KAGGLE_API_TOKEN is available",
                "Export KAGGLE_API_TOKEN or add it to .env.",
            )
        authenticated, online_user, message = _kaggle_authenticate(token)
        message = _redact(message, [token])
        if authenticated:
            who = online_user or username or "unknown user"
            return Check(
                "kaggle-credentials",
                STATUS_OK,
                f"authenticated as {who} (token from {token_source}, timeout {ONLINE_TIMEOUT_S:.0f}s)",
            )
        return Check(
            "kaggle-credentials",
            STATUS_FAIL,
            f"authentication failed: {message[:300] or 'unknown error'}",
            "Regenerate the API token at https://www.kaggle.com/settings -> API.",
        )
    except Exception as exc:  # pragma: no cover - defensive
        return Check("kaggle-credentials", STATUS_FAIL, f"probe error: {type(exc).__name__}")


def _check_ffmpeg() -> Check:
    try:
        path = shutil.which("ffmpeg")
        source = "PATH"
        if not path and _imageio_ffmpeg is not None:
            try:
                candidate = _imageio_ffmpeg.get_ffmpeg_exe()
                if candidate and Path(candidate).is_file():
                    path, source = candidate, "imageio-ffmpeg"
            except Exception:
                path = None

        if not path:
            return Check(
                "ffmpeg",
                STATUS_FAIL,
                "ffmpeg not found on PATH and imageio-ffmpeg is unavailable",
                'Install FFmpeg or `pip install "scrapling-kaggle-studio[media]"`.',
            )

        version = ""
        try:
            _, output = _run([path, "-version"])
            first = output.splitlines()[0] if output else ""
            version = first.split("Copyright")[0].strip()
        except Exception:
            version = "version unavailable"

        detail = f"{path} ({source})"
        if version:
            detail += f" — {version}"
        return Check("ffmpeg", STATUS_OK, detail)
    except Exception as exc:  # pragma: no cover - defensive
        return Check("ffmpeg", STATUS_FAIL, f"probe error: {type(exc).__name__}")


def _check_ytdlp() -> Check:
    try:
        path = shutil.which("yt-dlp")
        if path:
            return Check("yt-dlp", STATUS_OK, path)
        return Check(
            "yt-dlp",
            STATUS_WARN,
            "yt-dlp not found on PATH",
            'Only required for YouTube sources: `pip install "scrapling-kaggle-studio[media]"`.',
        )
    except Exception as exc:  # pragma: no cover - defensive
        return Check("yt-dlp", STATUS_FAIL, f"probe error: {type(exc).__name__}")


def _check_scrapling() -> Check:
    try:
        import scrapling

        version = str(getattr(scrapling, "__version__", "unknown"))
        return Check(
            "scrapling",
            STATUS_OK,
            f"scrapling {version}",
            "Run `scrapling install` to download the stealth browsers.",
        )
    except Exception as exc:
        return Check(
            "scrapling",
            STATUS_FAIL,
            f"import failed: {type(exc).__name__}: {exc}",
            'Install the collectors with `pip install "scrapling[fetchers]"`.',
        )


def _check_disk() -> Check:
    try:
        cwd = Path.cwd()
        usage = shutil.disk_usage(str(cwd))
        free_gb = usage.free / 1024**3
        try:
            with tempfile.NamedTemporaryFile(dir=cwd, prefix=".doctor-", suffix=".tmp", delete=True) as handle:
                handle.write(b"doctor")
                handle.flush()
            writable = True
        except Exception:
            writable = False

        detail = f"{free_gb:.1f} GB free in {cwd}"
        if not writable:
            return Check(
                "disk",
                STATUS_FAIL,
                detail + " — directory is not writable",
                "Run the doctor from a writable directory or fix permissions.",
            )
        if usage.free < MIN_FREE_BYTES:
            return Check(
                "disk",
                STATUS_WARN,
                detail + " — below the 2 GB recommended minimum",
                "Free up disk space before running cloud uploads or clip cutting.",
            )
        return Check("disk", STATUS_OK, detail)
    except Exception as exc:  # pragma: no cover - defensive
        return Check("disk", STATUS_FAIL, f"probe error: {type(exc).__name__}")


def _check_git() -> Check:
    try:
        if not shutil.which("git"):
            return Check(
                "git",
                STATUS_WARN,
                "git executable not found",
                "Install git to track changes (optional).",
            )
        code, output = _run(["git", "rev-parse", "--is-inside-work-tree"])
        if code != 0 or output.strip().lower() != "true":
            return Check(
                "git",
                STATUS_WARN,
                "not inside a git repository",
                "Optional: initialise a repository with `git init`.",
            )
        code, status = _run(["git", "status", "--porcelain"])
        if code != 0:
            return Check("git", STATUS_WARN, "git repository detected but status failed", status[:200])
        changed = [line for line in status.splitlines() if line.strip()]
        if changed:
            return Check(
                "git",
                STATUS_WARN,
                f"git repository detected — {len(changed)} uncommitted change(s)",
                "Commit or stash your work before packaging.",
            )
        return Check("git", STATUS_OK, "git repository detected — working tree clean")
    except Exception as exc:  # pragma: no cover - defensive
        return Check("git", STATUS_WARN, f"probe error: {type(exc).__name__}")


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def run_checks(*, online: bool = False) -> list[Check]:
    """Run every diagnostic probe, in a stable order, without raising."""
    env = _dotenv_values() if ENV_FILES else {}
    probes: list[tuple[str, Callable[[], Check]]] = [
        ("python", _check_python),
        ("package", _check_package),
        ("kaggle-token", lambda: _check_kaggle_token(env)),
        ("kaggle-credentials", lambda: _check_kaggle_credentials(env, online)),
        ("ffmpeg", _check_ffmpeg),
        ("yt-dlp", _check_ytdlp),
        ("scrapling", _check_scrapling),
        ("disk", _check_disk),
        ("git", _check_git),
    ]
    checks: list[Check] = []
    secrets = [value for key, value in env.items() if "TOKEN" in key.upper() or "KEY" in key.upper()]
    secrets.append(os.environ.get("KAGGLE_API_TOKEN", ""))
    for name, probe in probes:
        try:
            check = probe()
        except BaseException as exc:  # never let the doctor crash
            check = Check(name, STATUS_FAIL, f"probe crashed: {type(exc).__name__}: {exc}")
        check.detail = _redact(check.detail, secrets)
        check.hint = _redact(check.hint, secrets)
        checks.append(check)
    return checks


def summarize(checks: list[Check]) -> dict[str, int]:
    summary = {STATUS_OK: 0, STATUS_WARN: 0, STATUS_FAIL: 0}
    for check in checks:
        summary[check.status] = summary.get(check.status, 0) + 1
    return summary


def exit_code(checks: list[Check], *, strict: bool = False) -> int:
    fails = sum(1 for check in checks if check.status == STATUS_FAIL)
    warns = sum(1 for check in checks if check.status == STATUS_WARN)
    if fails or (strict and warns):
        return 1
    return 0


_MARKERS = {STATUS_OK: "[OK]", STATUS_WARN: "[WARN]", STATUS_FAIL: "[FAIL]"}


def render_table(checks: list[Check], *, stream: Any = None) -> None:
    stream = stream or sys.stdout
    try:
        from scrapling_studio import __version__ as version
    except Exception:  # pragma: no cover - defensive
        version = "unknown"
    print(f"Scrapling Studio doctor — v{version} — {platform.platform()}", file=stream)
    print("", file=stream)
    width = max((len(check.name) for check in checks), default=4)
    for check in checks:
        marker = _MARKERS.get(check.status, "[?]")
        print(f"  {check.name.ljust(width)}  {marker:<6}  {check.detail}", file=stream)
        if check.hint and check.status != STATUS_OK:
            print(f"  {' ' * width}  {'':<6}  -> {check.hint}", file=stream)
    summary = summarize(checks)
    print("", file=stream)
    print(
        f"  Summary: {summary[STATUS_OK]} ok · {summary[STATUS_WARN]} warn · {summary[STATUS_FAIL]} fail",
        file=stream,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scrapling-studio doctor",
        description="Check Python, package, Kaggle credentials and media tooling.",
    )
    parser.add_argument(
        "--online",
        action="store_true",
        help="authenticate against Kaggle (network access, time-boxed)",
    )
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat warnings as failures for the exit code",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    checks = _apply_strict(run_checks(online=bool(args.online)), strict=bool(args.strict))
    code = exit_code(checks, strict=bool(args.strict))

    if args.json:
        payload = {
            "version": _package_version(),
            "platform": platform.platform(),
            "python": platform.python_version(),
            "online": bool(args.online),
            "strict": bool(args.strict),
            "summary": summarize(checks),
            "exit_code": code,
            "checks": [asdict(check) for check in checks],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return code

    render_table(checks)
    return code


def _package_version() -> str:
    try:
        from scrapling_studio import __version__

        return str(__version__)
    except Exception:  # pragma: no cover - defensive
        return "unknown"


if __name__ == "__main__":
    raise SystemExit(main())

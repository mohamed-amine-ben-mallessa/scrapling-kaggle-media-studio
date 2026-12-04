#!/usr/bin/env python3
"""
scrapling_studio.cli — Unified entry point for every pipeline in the monorepo.

The five modules stay self-contained: this dispatcher locates the module directory
(repository checkout or installed wheel), prepends it to ``sys.path`` so the flat
imports keep working, then executes the exact script as ``__main__``. No logic is
duplicated and every existing CLI flag is preserved.

Examples
--------
    scrapling-studio list
    scrapling-studio instagram-index https://www.instagram.com/<handle>/ --index-only
    scrapling-studio omnitrend-local --catalog data.json --limit 3
    scrapling-studio forensics-pdf -i output_v2 -o report.pdf
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from scrapling_studio import __version__

# alias -> (module folder, script, one-line help)
COMMANDS: Dict[str, Tuple[str, str, str]] = {
    "instagram-index": ("Instagrapling", "download_profile.py", "Index an Instagram profile to a lightweight catalog"),
    "instagram-reel": ("Instagrapling", "download_reel.py", "Index a single Reel/Post URL"),
    "instagram-batch": ("Instagrapling", "download_batch.py", "Index a mixed list of profiles and Reels"),
    "instagram-kaggle": ("Instagrapling", "kaggle_cli.py", "Archive indexed MP4s on private Kaggle Cloud"),
    "forensics-kaggle": ("ReelForensics", "kaggle_forensics_cli.py", "Run UHD multimodal forensics on Kaggle"),
    "forensics-pdf": ("ReelForensics", "export_pdf.py", "Export forensic boards as a PDF report"),
    "omnitrend-scan": ("OmniTrendScrapling", "omnitrend_cli.py", "Discover viral cinema/anime/creator climaxes"),
    "omnitrend-kaggle": ("OmniTrendScrapling", "kaggle_omnitrend_cli.py", "Cut 16:9 + 9:16 clips on Kaggle Cloud"),
    "omnitrend-local": ("OmniTrendScrapling", "local_clipper.py", "Cut 16:9 + 9:16 clips locally with FFmpeg"),
    "mangatrend-scan": ("MangaTrendScrapling", "mangatrend_pipeline.py", "Scan trending manga and rank episodes"),
    "mangatrend-kaggle": ("MangaTrendScrapling", "kaggle_mangatrend_cli.py", "Cut sakuga climaxes on Kaggle Cloud"),
    "shinobi-rank": ("ShinobiScrapling", "shinobi_pipeline.py", "Rank the 1,013 Naruto/Shippuden/Boruto episodes"),
    "shinobi-kaggle": ("ShinobiScrapling", "kaggle_shinobi_cli.py", "Cut Top episodes on Kaggle Cloud"),
    "shinobi-publish": ("ShinobiScrapling", "publish_dataset.py", "Publish the 1,013-episode dataset on Kaggle"),
    "tiktok": ("OmniTrendScrapling", "tiktok_scout.py", "Extract public TikTok video metadata"),
    "x": ("OmniTrendScrapling", "x_scout.py", "Extract public X/Twitter post metadata"),
    "verify": ("tests", "verify_suite.py", "Run the full validation suite + security audit"),
}

# Commands handled in-process: alias -> (module, function, one-line help).
DIRECT_COMMANDS: Dict[str, Tuple[str, str, str]] = {
    "doctor": ("scrapling_studio.doctor", "main", "Check environment, credentials and tooling"),
    "serve": ("scrapling_studio.web.app", "main", "Browse runs, UHD boards and reports in a local web UI"),
}

ENV_ALIASES = {
    "instagram": "instagram-index",
    "forensics": "forensics-kaggle",
    "omnitrend": "omnitrend-scan",
    "mangatrend": "mangatrend-scan",
    "shinobi": "shinobi-rank",
    "twitter": "x",
}


def module_root() -> Path:
    """Return the directory containing the five module folders."""
    package_dir = Path(__file__).resolve().parent
    # Repository checkout: <repo>/scrapling_studio/cli.py -> <repo>/
    repo_candidate = package_dir.parent
    if (repo_candidate / "Instagrapling").is_dir():
        return repo_candidate
    # Installed wheel: <site-packages>/scrapling_studio/modules/<folder>/
    modules = package_dir / "modules"
    if modules.is_dir():
        return modules
    raise SystemExit("[!] Cannot locate the pipeline modules (expected Instagrapling/, ReelForensics/, ...).")


def resolve_script(module: str, script: str) -> Path:
    root = module_root()
    candidates = [root / module]
    candidates.extend(child for child in root.iterdir() if child.is_dir() and child.name.lower() == module.lower())
    for folder in candidates:
        target = folder / script
        if target.is_file():
            return target
    raise SystemExit(f"[!] Script not found: {module}/{script}")


def print_help(stream=sys.stdout) -> None:
    print("Scrapling × Kaggle Media Studio — unified CLI", file=stream)
    print(f"version {__version__}\n", file=stream)
    print("Usage: scrapling-studio <command> [script arguments...]\n", file=stream)
    width = max(len(name) for name in COMMANDS)
    for name in sorted(COMMANDS):
        _, _, summary = COMMANDS[name]
        print(f"  {name.ljust(width)}  {summary}", file=stream)
    direct_width = max(len(name) for name in DIRECT_COMMANDS)
    print("\nDiagnostics & UI:", file=stream)
    for name in sorted(DIRECT_COMMANDS):
        print(f"  {name.ljust(direct_width)}  {DIRECT_COMMANDS[name][2]}", file=stream)
    print("\nAliases: " + ", ".join(f"{k} -> {v}" for k, v in sorted(ENV_ALIASES.items())), file=stream)
    print("\nRun 'scrapling-studio <command> --help' for the original CLI help.", file=stream)


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help", "help", "list", "commands"}:
        print_help()
        return 0
    if args[0] in {"-V", "--version", "version"}:
        print(__version__)
        return 0

    command = args.pop(0)
    command = ENV_ALIASES.get(command, command)
    if command in DIRECT_COMMANDS:
        import importlib

        module_name, func_name, _ = DIRECT_COMMANDS[command]
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if module_name.startswith("scrapling_studio.web"):
                sys.exit('[!] Web UI dependencies missing: pip install "scrapling-kaggle-studio[web]"')
            raise exc
        return int(getattr(module, func_name)(args) or 0)

    entry = COMMANDS.get(command)
    if entry is None:
        print(f"[!] Unknown command: {command}\n", file=sys.stderr)
        print_help(stream=sys.stderr)
        return 2

    module, script, _ = entry
    target = resolve_script(module, script)
    sys.path.insert(0, str(target.parent))
    sys.argv = [str(target), *args]
    runpy.run_path(str(target), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
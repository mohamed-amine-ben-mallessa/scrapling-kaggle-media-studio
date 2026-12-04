"""Discovery of local pipeline outputs for the web UI.

A *run* is any directory that directly contains at least one image, report or
studio page produced by the pipelines (UHD boards, climax curves, highlight
JSON, PDF export, HTML studio).  Discovery is depth-limited and read-only: it
never writes next to the scanned directories.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional, Sequence

from PIL import Image

MEDIA_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
REPORT_SUFFIXES = {".json", ".pdf", ".html", ".csv"}
SKIP_DIRS = {
    ".git", ".github", ".venv", "venv", "node_modules", "__pycache__",
    "build", "dist", "kaggle", ".cache", ".config", ".pytest_cache",
}
MAX_DEPTH = 4
MAX_RUNS = 300

DEFAULT_ROOTS: tuple[Path, ...] = (
    Path("assets") / "boards",
    Path("assets") / "charts",
    Path("ReelForensics") / "output_v2",
    Path("ReelForensics") / "output",
    Path("local_clips"),
    Path("OmniTrendScrapling") / "downloads",
    Path("MangaTrendScrapling") / "downloads",
    Path("ShinobiScrapling") / "downloads",
)


@dataclass(frozen=True)
class Run:
    """A directory of generated artefacts."""

    id: str
    path: Path
    rel: str
    title: str
    kind: str
    boards: tuple[Path, ...] = field(default_factory=tuple)
    charts: tuple[Path, ...] = field(default_factory=tuple)
    reports: tuple[Path, ...] = field(default_factory=tuple)
    size_bytes: int = 0
    mtime: float = 0.0

    @property
    def images(self) -> tuple[Path, ...]:
        return self.boards + self.charts

    @property
    def preview(self) -> Optional[Path]:
        return self.boards[0] if self.boards else (self.charts[0] if self.charts else None)


def _is_board(path: Path) -> bool:
    name = path.stem.lower()
    return "board" in name or "planche" in name or "dna" in name


def _run_id(path: Path) -> str:
    return hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:12]


def _title_for(path: Path, rel: str) -> str:
    known = {
        "assets/boards": "UHD forensic boards",
        "assets/charts": "Climax detection charts",
        "ReelForensics/output_v2": "ReelForensics V2 output",
        "ReelForensics/output": "ReelForensics output",
        "local_clips": "Local clips",
    }
    key = rel.replace("\\", "/").rstrip("/")
    for suffix, title in known.items():
        if key.endswith(suffix):
            return title
    return path.name.replace("_", " ").strip() or key


def _scan_dir(path: Path) -> Optional[Run]:
    try:
        files = [p for p in path.iterdir() if p.is_file()]
    except OSError:
        return None
    if not files:
        return None

    images = [p for p in files if p.suffix.lower() in MEDIA_SUFFIXES]
    reports = [p for p in files if p.suffix.lower() in REPORT_SUFFIXES]
    if not images and not reports:
        return None

    boards = tuple(sorted((p for p in images if _is_board(p)), key=lambda p: p.name.lower()))
    charts = tuple(sorted((p for p in images if p not in boards), key=lambda p: p.name.lower()))
    reports = tuple(sorted(reports, key=lambda p: p.name.lower()))
    size = 0
    for p in files:
        try:
            size += p.stat().st_size
        except OSError:
            pass
    try:
        mtime = max(p.stat().st_mtime for p in files)
    except (OSError, ValueError):
        mtime = 0.0

    if boards:
        kind = "forensic"
    elif charts:
        kind = "charts"
    else:
        kind = "report"

    rel = str(path)
    return Run(
        id=_run_id(path),
        path=path,
        rel=rel,
        title=_title_for(path, rel),
        kind=kind,
        boards=boards,
        charts=charts,
        reports=reports,
        size_bytes=size,
        mtime=mtime,
    )


def discover_runs(roots: Optional[Sequence[Path]] = None, *, cwd: Optional[Path] = None) -> list[Run]:
    """Return the runs found under ``roots`` (defaults to :data:`DEFAULT_ROOTS`)."""
    base = Path(cwd) if cwd is not None else Path.cwd()
    selected: list[Path] = []
    for root in roots or DEFAULT_ROOTS:
        candidate = root if Path(root).is_absolute() else base / root
        if candidate.exists():
            selected.append(candidate)

    runs: dict[str, Run] = {}
    for root in selected:
        if root.is_file():
            run = _scan_dir(root.parent)
            if run:
                runs[run.id] = run
            continue
        if not root.is_dir():
            continue
        for current, dirnames, _ in _walk(root):
            dirnames[:] = [
                d for d in dirnames
                if d not in SKIP_DIRS and not d.startswith(".")
            ]
            run = _scan_dir(current)
            if run:
                runs.setdefault(run.id, run)
                if len(runs) >= MAX_RUNS:
                    break
    return sorted(runs.values(), key=lambda r: (r.kind != "forensic", -r.mtime, r.title.lower()))


def _walk(root: Path) -> Iterable[tuple[Path, list[str], list[str]]]:
    """``os.walk`` variant with a depth limit, without importing os.walk state."""
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        try:
            entries = list(current.iterdir())
        except OSError:
            continue
        dirnames = [p.name for p in entries if p.is_dir()]
        filenames = [p.name for p in entries if p.is_file()]
        yield current, dirnames, filenames
        if depth >= MAX_DEPTH:
            continue
        for name in dirnames:
            if name in SKIP_DIRS or name.startswith("."):
                continue
            stack.append((current / name, depth + 1))


def get_run(runs: Iterable[Run], run_id: str) -> Optional[Run]:
    for run in runs:
        if run.id == run_id:
            return run
    return None


def safe_child(base: Path, name: str) -> Optional[Path]:
    """Resolve ``base / name`` only when ``name`` is a plain file name inside ``base``."""
    if not name or Path(name).name != name or name in {".", ".."}:
        return None
    candidate = (base / name).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


@lru_cache(maxsize=512)
def _thumbnail_cached(path_str: str, mtime_ns: int, width: int) -> bytes:
    del mtime_ns  # part of the cache key only
    with Image.open(path_str) as image:
        image = image.convert("RGB")
        image.thumbnail((width, width * 4), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=82, optimize=True)
        return buffer.getvalue()


def thumbnail_bytes(path: Path, width: int = 560) -> bytes:
    """Return a cached JPEG thumbnail for ``path`` (width clamped to 80..1600)."""
    width = max(80, min(1600, int(width)))
    stat = path.stat()
    return _thumbnail_cached(str(path.resolve()), stat.st_mtime_ns, width)


def human_size(size: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"
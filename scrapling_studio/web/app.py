"""Local web UI for browsing pipeline outputs.

Read-only dashboard built with FastAPI + HTMX (vendored, no build step, no
external network).  It lists discovered runs, serves thumbnails and full-size
boards, exposes the latest PDF/HTML/JSON reports, renders the ``doctor`` report
and can launch two fixed, allow-listed local commands (the validation suite and
the clipper dry-run).

Security posture:
- binds ``127.0.0.1`` by default and warns when asked to bind elsewhere;
- every file request is resolved through :func:`runs.safe_child` (no traversal);
- only fixed argument lists are executed, never user-provided input.
"""

from __future__ import annotations

import argparse
import mimetypes
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from scrapling_studio import __version__
from scrapling_studio import doctor
from scrapling_studio.web import runs as runs_mod

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent.parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
STATIC_DIR = PACKAGE_DIR / "static"
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["human_size"] = runs_mod.human_size
    templates.env.filters["basename"] = lambda value: Path(str(value)).name
    return templates


def _require_local(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host not in LOOPBACK_HOSTS:
        raise HTTPException(status_code=403, detail="Command endpoints are restricted to loopback clients.")


def _run_command(command: List[str], *, timeout: float = 180, cwd: Optional[Path] = None) -> Dict[str, Any]:
    """Execute a fixed allow-listed command and capture its output."""
    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd or REPO_ROOT),
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": -1, "output": f"Command timed out after {timeout:.0f}s: {' '.join(command)}"}
    except OSError as exc:
        return {"ok": False, "code": -1, "output": f"Could not execute {' '.join(command)}: {exc}"}
    output = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return {"ok": proc.returncode == 0, "code": proc.returncode, "output": output.strip()}


def create_app(roots: Optional[Sequence[Path]] = None, *, cwd: Optional[Path] = None) -> FastAPI:
    """Build the FastAPI application for the given output roots."""
    app = FastAPI(title="Scrapling Studio", version=__version__, docs_url=None, redoc_url=None)
    templates = _templates()
    app.state.roots = list(roots) if roots else None
    app.state.cwd = Path(cwd) if cwd else Path.cwd()
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def discovered() -> List[runs_mod.Run]:
        return runs_mod.discover_runs(app.state.roots, cwd=app.state.cwd)

    def find(run_id: str) -> runs_mod.Run:
        run = runs_mod.get_run(discovered(), run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Unknown run")
        return run

    def context(request: Request, **extra: Any) -> Dict[str, Any]:
        return {"request": request, "version": __version__, **extra}

    @app.get("/healthz", response_class=JSONResponse)
    def healthz() -> Dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        runs = discovered()
        stats = {
            "runs": len(runs),
            "boards": sum(len(r.boards) for r in runs),
            "charts": sum(len(r.charts) for r in runs),
            "size": runs_mod.human_size(sum(r.size_bytes for r in runs)),
        }
        return templates.TemplateResponse(
            request,
            "index.html",
            context(request, runs=runs, stats=stats, roots=app.state.roots or runs_mod.DEFAULT_ROOTS),
        )

    @app.get("/api/runs", response_class=JSONResponse)
    def api_runs() -> Dict[str, Any]:
        runs = discovered()
        return {
            "version": __version__,
            "runs": [
                {
                    "id": run.id,
                    "title": run.title,
                    "path": str(run.path),
                    "kind": run.kind,
                    "boards": len(run.boards),
                    "charts": len(run.charts),
                    "reports": len(run.reports),
                    "size_bytes": run.size_bytes,
                }
                for run in runs
            ],
        }

    @app.get("/runs/{run_id}", response_class=HTMLResponse)
    def run_detail(request: Request, run_id: str) -> HTMLResponse:
        run = find(run_id)
        return templates.TemplateResponse(request, "run.html", context(request, run=run))

    @app.get("/media/{run_id}/{name}")
    def media(run_id: str, name: str, w: Optional[int] = Query(default=None, ge=80, le=1600)) -> Response:
        run = find(run_id)
        image = runs_mod.safe_child(run.path, name)
        if image is None or image.suffix.lower() not in runs_mod.MEDIA_SUFFIXES:
            raise HTTPException(status_code=404, detail="Unknown media")
        if w:
            try:
                payload = runs_mod.thumbnail_bytes(image, w)
            except Exception as exc:  # pragma: no cover - corrupt image
                raise HTTPException(status_code=500, detail=f"Thumbnail failed: {exc}") from exc
            return Response(payload, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=300"})
        media_type = mimetypes.guess_type(image.name)[0] or "application/octet-stream"
        return Response(image.read_bytes(), media_type=media_type, headers={"Cache-Control": "public, max-age=300"})

    @app.get("/reports/{run_id}/{name}")
    def report(run_id: str, name: str) -> Response:
        run = find(run_id)
        target = runs_mod.safe_child(run.path, name)
        if target is None or target.suffix.lower() not in runs_mod.REPORT_SUFFIXES:
            raise HTTPException(status_code=404, detail="Unknown report")
        media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        headers = {"Content-Disposition": f'inline; filename="{quote(target.name)}"'}
        return Response(target.read_bytes(), media_type=media_type, headers=headers)

    @app.get("/doctor", response_class=HTMLResponse)
    def doctor_page(request: Request) -> HTMLResponse:
        checks = doctor.run_checks(online=False)
        return templates.TemplateResponse(
            request,
            "doctor.html",
            context(request, checks=checks, online=False, strict=False, summary=doctor.summarize(checks)),
        )

    @app.post("/doctor/run", response_class=HTMLResponse)
    def doctor_run(
        request: Request,
        online: bool = Query(default=False),
        strict: bool = Query(default=False),
    ) -> HTMLResponse:
        _require_local(request)
        checks = doctor._apply_strict(doctor.run_checks(online=online), strict)  # noqa: SLF001
        return templates.TemplateResponse(
            request,
            "_doctor_table.html",
            context(request, checks=checks, online=online, strict=strict, summary=doctor.summarize(checks)),
        )

    @app.post("/actions/verify", response_class=HTMLResponse)
    def action_verify(request: Request) -> HTMLResponse:
        _require_local(request)
        result = _run_command([sys.executable, "tests/verify_suite.py"], timeout=180)
        return templates.TemplateResponse(request, "_action.html", context(request, title="Validation suite", result=result))

    @app.post("/actions/dry-run", response_class=HTMLResponse)
    def action_dry_run(request: Request) -> HTMLResponse:
        _require_local(request)
        result = _run_command(
            [sys.executable, str(REPO_ROOT / "OmniTrendScrapling" / "local_clipper.py"), "--dry-run", "--limit", "5"],
            timeout=90,
        )
        return templates.TemplateResponse(request, "_action.html", context(request, title="Clipper dry-run", result=result))

    return app


app = create_app()


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        prog="scrapling-studio serve",
        description="Local web UI to browse runs, UHD boards, charts and reports.",
    )
    p.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    p.add_argument(
        "--root",
        action="append",
        type=Path,
        default=None,
        help="Extra output directory to scan (repeatable). Defaults to assets/ and ReelForensics/.",
    )
    p.add_argument("--open", action="store_true", help="Open the browser once the server is ready")
    args = p.parse_args(argv)

    try:
        import uvicorn
    except ImportError:
        sys.exit('[!] Web UI dependencies missing: pip install "scrapling-kaggle-studio[web]"')

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(f"[!] Warning: binding to {args.host} exposes the UI (and its local actions) beyond this machine.")

    application = create_app(args.root)
    url = f"http://{'127.0.0.1' if args.host in {'0.0.0.0', '::'} else args.host}:{args.port}/"
    print(f"[+] Scrapling Studio UI: {url}")
    if args.open:
        webbrowser.open(url)
    uvicorn.run(application, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""Unit tests for the shared Kaggle orchestration helpers (no network)."""

from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scrapling_studio import kaggle as kg  # noqa: E402


class FakeKaggleApi:
    """Minimal stand-in for ``KaggleApi`` used by the dataset/output helpers."""

    def __init__(
        self,
        existing_refs: list[str] | None = None,
        output_files: list[str] | None = None,
    ) -> None:
        self.existing_refs = list(existing_refs or [])
        self.output_files = list(output_files or [])
        self.config_values: dict[str, str] = {}
        self.authenticated = False
        self.dataset_list_calls: list[tuple[str | None, str | None]] = []
        self.kernels_output_calls: list[dict[str, object]] = []

    def authenticate(self) -> None:
        self.authenticated = True

    def dataset_list(self, user: str | None = None, search: str | None = None) -> list[types.SimpleNamespace]:
        self.dataset_list_calls.append((user, search))
        return [types.SimpleNamespace(ref=ref) for ref in self.existing_refs]

    def kernels_output(
        self,
        kernel_ref: str,
        path: str | None = None,
        file_pattern: str | None = None,
        force: bool = False,
        quiet: bool = False,
    ) -> tuple[list[str], list[str]]:
        self.kernels_output_calls.append(
            {"kernel_ref": kernel_ref, "path": path, "file_pattern": file_pattern, "force": force, "quiet": quiet}
        )
        target = Path(path) if path else Path(".")
        target.mkdir(parents=True, exist_ok=True)
        for name in self.output_files:
            (target / name).write_text("payload", encoding="utf-8")
        return (list(self.output_files), [])


def test_load_dotenv_parses_comments_quotes_and_keeps_existing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# a comment\n"
        "\n"
        "KAGGLE_API_TOKEN='KGAT_from_file'\n"
        'KAGGLE_USERNAME="alice"\n'
        "PLAIN=value with spaces \n"
        "NO_EQUALS\n"
        "  SPACED =  padded  \n"
        "EXISTING=from_file\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kg, "env_candidates", lambda: [env_file])

    env = {"EXISTING": "keep-me"}
    kg.load_dotenv_into(env)

    assert env["KAGGLE_API_TOKEN"] == "KGAT_from_file"
    assert env["KAGGLE_USERNAME"] == "alice"
    assert env["PLAIN"] == "value with spaces"
    assert env["SPACED"] == "padded"
    assert env["EXISTING"] == "keep-me"
    assert "NO_EQUALS" not in env


def test_load_dotenv_ignores_missing_candidates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(kg, "env_candidates", lambda: [tmp_path / "absent.env"])
    env: dict[str, str] = {}
    kg.load_dotenv_into(env)
    assert env == {}


def test_require_token_env_exits_when_token_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
    monkeypatch.setattr(kg, "load_dotenv_into", lambda env: None)

    with pytest.raises(SystemExit):
        kg.require_token_env()


def test_require_token_env_returns_env_and_exports(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KAGGLE_API_TOKEN", "KGAT_test_token")

    env = kg.require_token_env()

    assert env["KAGGLE_API_TOKEN"] == "KGAT_test_token"
    assert os.environ["KAGGLE_API_TOKEN"] == "KGAT_test_token"


def test_get_kaggle_username_prefers_env() -> None:
    assert kg.get_kaggle_username({"KAGGLE_USERNAME": "  bob  "}) == "bob"


def test_get_kaggle_username_falls_back_to_api(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeKaggleApi()
    fake.config_values = {"username": "carol"}
    monkeypatch.setattr(kg, "_make_kaggle_api", lambda: fake)

    assert kg.get_kaggle_username({"KAGGLE_API_TOKEN": "token"}) == "carol"
    assert fake.authenticated is True


def test_build_dataset_metadata_defaults() -> None:
    metadata = kg.build_dataset_metadata("bob", "demo", "Demo")

    assert metadata == {
        "title": "Demo",
        "id": "bob/demo",
        "licenses": [{"name": "MIT"}],
        "isPrivate": True,
    }


def test_build_dataset_metadata_optional_fields() -> None:
    metadata = kg.build_dataset_metadata(
        "bob",
        "demo",
        "Demo",
        private=False,
        license_name="Apache-2.0",
        subtitle="Sub",
        description="Desc",
        keywords=["a", "b"],
    )

    assert metadata["isPrivate"] is False
    assert metadata["licenses"] == [{"name": "Apache-2.0"}]
    assert metadata["subtitle"] == "Sub"
    assert metadata["description"] == "Desc"
    assert metadata["keywords"] == ["a", "b"]


def test_ensure_dataset_creates_metadata_and_new_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeKaggleApi(existing_refs=[])
    monkeypatch.setattr(kg, "_make_kaggle_api", lambda: fake)
    calls: list[list[str]] = []
    monkeypatch.setattr(kg, "run_kaggle_cmd", lambda args, env: calls.append(list(args)) or "created")

    folder = tmp_path / "dataset"
    ref = kg.ensure_dataset({}, "bob", "demo", "Demo Title", folder, subtitle="Sub")

    assert ref == "bob/demo"
    metadata = json.loads((folder / "dataset-metadata.json").read_text(encoding="utf-8"))
    assert metadata["id"] == "bob/demo"
    assert metadata["title"] == "Demo Title"
    assert metadata["isPrivate"] is True
    assert metadata["subtitle"] == "Sub"
    assert fake.dataset_list_calls == [("bob", "demo")]
    assert calls == [["datasets", "create", "-p", str(folder), "--dir-mode", "zip"]]


def test_ensure_dataset_versions_existing_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeKaggleApi(existing_refs=["bob/demo"])
    monkeypatch.setattr(kg, "_make_kaggle_api", lambda: fake)
    calls: list[list[str]] = []
    monkeypatch.setattr(kg, "run_kaggle_cmd", lambda args, env: calls.append(list(args)) or "versioned")

    folder = tmp_path / "dataset"
    ref = kg.ensure_dataset({}, "bob", "demo", "Demo", folder, version_message="Update demo v2")

    assert ref == "bob/demo"
    assert calls == [
        ["datasets", "version", "-p", str(folder), "-m", "Update demo v2", "--dir-mode", "zip"],
    ]


def test_wait_for_kernel_polls_with_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    statuses = iter(["KernelWorkerStatus.RUNNING", "KernelWorkerStatus.RUNNING", "KernelWorkerStatus.COMPLETE"])
    monkeypatch.setattr(kg, "run_kaggle_cmd", lambda args, env: next(statuses))
    delays: list[float] = []
    logs: list[str] = []

    result = kg.wait_for_kernel(
        "bob/demo",
        {},
        watch=True,
        interval=10,
        sleep=delays.append,
        log=logs.append,
    )

    assert "complete" in result.lower()
    assert delays == [10.0, 15.0]
    assert len(logs) == 3
    assert logs[0].endswith("KernelWorkerStatus.RUNNING")


def test_wait_for_kernel_without_watch_polls_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run(args: list[str], env: dict[str, str]) -> str:
        calls.append(list(args))
        return "KernelWorkerStatus.RUNNING"

    monkeypatch.setattr(kg, "run_kaggle_cmd", fake_run)
    delays: list[float] = []

    result = kg.wait_for_kernel("bob/demo", {}, watch=False, sleep=delays.append)

    assert result == "KernelWorkerStatus.RUNNING"
    assert calls == [["kernels", "status", "bob/demo"]]
    assert delays == []


def test_wait_for_kernel_stops_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(kg, "run_kaggle_cmd", lambda args, env: "KernelWorkerStatus.ERROR")
    delays: list[float] = []

    result = kg.wait_for_kernel("bob/demo", {}, watch=True, sleep=delays.append, log=lambda line: None)

    assert result == "KernelWorkerStatus.ERROR"
    assert delays == []


def test_push_kernel_delegates(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(args: list[str], env: dict[str, str]) -> str:
        seen.append((list(args), env))
        return "pushed"

    monkeypatch.setattr(kg, "run_kaggle_cmd", fake_run)

    assert kg.push_kernel({}, Path("kernel_dir")) == "pushed"
    assert seen == [(["kernels", "push", "-p", "kernel_dir"], {})]


def test_download_kernel_output_counts_and_removes_heavy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeKaggleApi(output_files=["report.json", "clip.mp4", "bundle.zip"])
    monkeypatch.setattr(kg, "_make_kaggle_api", lambda: fake)
    output_dir = tmp_path / "out"

    count = kg.download_kernel_output("bob/demo", {}, output_dir, ".*", force=True)

    assert count == 3
    assert (output_dir / "report.json").exists()
    assert not (output_dir / "clip.mp4").exists()
    assert not (output_dir / "bundle.zip").exists()
    assert fake.kernels_output_calls[0]["file_pattern"] == ".*"
    assert fake.kernels_output_calls[0]["force"] is True


def test_download_kernel_output_can_keep_heavy_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeKaggleApi(output_files=["report.json", "clip.mp4", "bundle.zip"])
    monkeypatch.setattr(kg, "_make_kaggle_api", lambda: fake)
    output_dir = tmp_path / "out"

    count = kg.download_kernel_output("bob/demo", {}, output_dir, None, remove_heavy=False)

    assert count == 3
    assert (output_dir / "clip.mp4").exists()
    assert (output_dir / "bundle.zip").exists()
    assert fake.kernels_output_calls[0]["file_pattern"] is None

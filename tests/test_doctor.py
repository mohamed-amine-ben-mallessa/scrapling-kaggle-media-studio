"""Tests for ``scrapling_studio.doctor`` — offline only, no network access."""

from __future__ import annotations

import json

import pytest

from scrapling_studio import doctor

TOKEN = "KGAT_testtoken0123456789abcdef"


def _by_name(checks):
    return {check.name: check for check in checks}


def test_run_checks_offline_returns_expected_names_and_statuses():
    checks = doctor.run_checks(online=False)
    assert [check.name for check in checks] == list(doctor.CHECK_NAMES)
    assert {check.status for check in checks} <= {doctor.STATUS_OK, doctor.STATUS_WARN, doctor.STATUS_FAIL}
    for check in checks:
        assert isinstance(check.detail, str)
        assert isinstance(check.hint, str)


def test_token_check_fails_without_token(monkeypatch):
    monkeypatch.setattr(doctor, "ENV_FILES", ())
    monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)

    token_check = _by_name(doctor.run_checks(online=False))["kaggle-token"]
    assert token_check.status == doctor.STATUS_FAIL
    assert token_check.hint


def test_token_check_ok_and_never_leaks_value(monkeypatch):
    monkeypatch.setattr(doctor, "ENV_FILES", ())
    monkeypatch.setenv("KAGGLE_API_TOKEN", TOKEN)

    token_check = _by_name(doctor.run_checks(online=False))["kaggle-token"]
    assert token_check.status == doctor.STATUS_OK
    assert TOKEN not in token_check.detail
    assert TOKEN not in token_check.hint
    assert str(len(TOKEN)) in token_check.detail


def test_missing_media_tooling_degrades_gracefully(monkeypatch):
    monkeypatch.setattr(doctor, "ENV_FILES", ())
    monkeypatch.setattr(doctor.shutil, "which", lambda _name: None)
    monkeypatch.setattr(doctor, "_imageio_ffmpeg", None)

    checks = _by_name(doctor.run_checks(online=False))
    assert checks["ffmpeg"].status == doctor.STATUS_FAIL
    assert checks["yt-dlp"].status == doctor.STATUS_WARN
    # a missing binary must never raise nor become a stack trace
    assert "Traceback" not in checks["ffmpeg"].detail


def test_main_json_is_valid_and_returns_int(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "ENV_FILES", ())
    monkeypatch.setenv("KAGGLE_API_TOKEN", TOKEN)

    code = doctor.main(["--json"])
    assert isinstance(code, int)

    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["ok"] >= 1
    assert "checks" in payload and payload["checks"]
    assert {entry["name"] for entry in payload["checks"]} == set(doctor.CHECK_NAMES)
    assert TOKEN not in json.dumps(payload)


def test_main_table_output_is_readable(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "ENV_FILES", ())
    monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)

    code = doctor.main([])
    output = capsys.readouterr().out
    assert isinstance(code, int)
    assert "[OK]" in output or "[WARN]" in output or "[FAIL]" in output
    assert "Summary:" in output
    assert "Traceback" not in output


def test_strict_turns_warnings_into_failures(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "ENV_FILES", ())
    monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
    monkeypatch.setattr(doctor.shutil, "which", lambda _name: None)
    monkeypatch.setattr(doctor, "_imageio_ffmpeg", None)

    code = doctor.main(["--json", "--strict"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["strict"] is True
    assert payload["summary"]["warn"] == 0
    assert code == 1


def test_exit_code_helper():
    ok = [doctor.Check("a", doctor.STATUS_OK, "")]
    warn = [doctor.Check("b", doctor.STATUS_WARN, "")]
    fail = [doctor.Check("c", doctor.STATUS_FAIL, "")]

    assert doctor.exit_code(ok) == 0
    assert doctor.exit_code(warn) == 0
    assert doctor.exit_code(warn, strict=True) == 1
    assert doctor.exit_code(fail) == 1


@pytest.mark.parametrize("secret", [TOKEN, "short"])
def test_mask_keeps_prefix_only(secret):
    masked = doctor._mask(secret)
    assert masked.endswith("…")
    assert secret not in masked or len(secret) <= 2

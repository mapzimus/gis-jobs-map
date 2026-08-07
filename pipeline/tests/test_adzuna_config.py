"""Adzuna credential loading — combined one-secret and separate halves."""

from __future__ import annotations

import importlib

import gisjobs.config as config


def _reload_with_env(monkeypatch, **env: str):
    for key in (
        "ADZUNA_CREDENTIALS",
        "ADZUNA_APP_ID",
        "ADZUNA_APPID",
        "ADZUNA_APP_KEY",
        "ADZUNA_API_KEY",
        "ADZUNA_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return importlib.reload(config)


def test_combined_colon_in_app_id(monkeypatch):
    cfg = _reload_with_env(monkeypatch, ADZUNA_APP_ID="abc123:deadbeefkey")
    assert cfg.ADZUNA_APP_ID == "abc123"
    assert cfg.ADZUNA_APP_KEY == "deadbeefkey"


def test_combined_pipe_in_credentials(monkeypatch):
    cfg = _reload_with_env(monkeypatch, ADZUNA_CREDENTIALS="id|keyvalue")
    assert cfg.ADZUNA_APP_ID == "id"
    assert cfg.ADZUNA_APP_KEY == "keyvalue"


def test_separate_halves_still_work(monkeypatch):
    cfg = _reload_with_env(
        monkeypatch,
        ADZUNA_APP_ID="onlyid",
        ADZUNA_APP_KEY="onlykey",
    )
    assert cfg.ADZUNA_APP_ID == "onlyid"
    assert cfg.ADZUNA_APP_KEY == "onlykey"


def test_api_key_alias(monkeypatch):
    cfg = _reload_with_env(
        monkeypatch,
        ADZUNA_APP_ID="onlyid",
        ADZUNA_API_KEY="aliaskey",
    )
    assert cfg.ADZUNA_APP_KEY == "aliaskey"

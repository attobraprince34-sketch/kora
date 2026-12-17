import logging

import pytest
from django.core.checks.registry import registry

from kora import bootstrap
from kora.checks import check_installed_apps, check_settings


def test_checks_are_registered() -> None:
    registered: list[object] = list(registry.get_checks())
    assert check_installed_apps in registered
    assert check_settings in registered


def test_run_is_idempotent() -> None:
    before = len(registry.get_checks())
    bootstrap.run()
    assert len(registry.get_checks()) == before


def test_run_never_raises(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode() -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(bootstrap, "get_settings", explode)
    with caplog.at_level(logging.ERROR, logger="kora"):
        bootstrap.run()
    assert "Kora failed to start" in caplog.text

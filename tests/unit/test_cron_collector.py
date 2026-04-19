from __future__ import annotations

import importlib

from _pytest.monkeypatch import MonkeyPatch


def test_cron_collector_defaults_news_interval_off(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv("WARROOM_ENABLE_NEWS_INTERVAL", raising=False)
    monkeypatch.delenv("WARROOM_MACRO_INTERVAL_SECONDS", raising=False)
    monkeypatch.delenv("WARROOM_NEWS_INTERVAL_SECONDS", raising=False)

    module = importlib.import_module("warroom.scheduler.cron_collector")
    module = importlib.reload(module)

    assert module.INTERVAL_SECONDS == 12 * 60 * 60
    assert module.NEWS_INTERVAL_SECONDS == 15 * 60
    assert module.NEWS_COLLECTION_ENABLED is True


def test_cron_collector_reads_optional_interval_overrides(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("WARROOM_ENABLE_NEWS_INTERVAL", "1")
    monkeypatch.setenv("WARROOM_MACRO_INTERVAL_SECONDS", "7200")
    monkeypatch.setenv("WARROOM_NEWS_INTERVAL_SECONDS", "900")

    module = importlib.import_module("warroom.scheduler.cron_collector")
    module = importlib.reload(module)

    assert module.INTERVAL_SECONDS == 7200
    assert module.NEWS_INTERVAL_SECONDS == 900
    assert module.NEWS_COLLECTION_ENABLED is True

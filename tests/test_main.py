"""Start (`qslcards/main.py`): wann ein Protokoll geschrieben wird."""

from __future__ import annotations

from unittest import mock

import pytest

from qslcards import main as mainmod


@pytest.mark.parametrize(("value", "expected"), [("1", 1), ("", 0)])
def test_source_start_logs_only_when_the_launcher_asks(monkeypatch, value, expected):
    monkeypatch.setenv(mainmod.LOG_ENV, value)
    with (
        mock.patch.object(mainmod, "_prepare_windowed_runtime") as prepare,
        mock.patch("qslcards.gui.app.App"),
    ):
        mainmod.main()
    assert prepare.call_count == expected

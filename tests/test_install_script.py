"""Schutzabfragen von packaging/linux/install-from-source.sh (ohne Netz und venv)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "packaging/linux/install-from-source.sh"

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux") or not shutil.which("bash"), reason="nur Linux"
)


def _run(tmp_path, *args, answer="j\n", **env):
    """Ruft das Skript mit eigenem HOME auf; nichts davon trifft den echten Benutzer."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    full = {**os.environ, "HOME": str(home), "XDG_DATA_HOME": str(home / "share"), **env}
    return subprocess.run(
        ["bash", str(SCRIPT), *args], input=answer, env=full, capture_output=True, text=True
    )


def _fake_install(target: Path) -> None:
    (target / "app/qslcards").mkdir(parents=True)
    (target / "venv").mkdir()
    (target / "app/pyproject.toml").write_text('[project]\nname = "qslcards"\n')
    (target / "app/config.yaml").write_text("x: 1\n")


def test_uninstall_refuses_a_foreign_folder(tmp_path):
    foreign = tmp_path / "fremd"
    (foreign / "app").mkdir(parents=True)
    (foreign / "app/wichtig.txt").write_text("x")
    result = _run(tmp_path, "--uninstall", INSTALL_DIR=str(foreign))
    assert result.returncode == 1 and "INSTALL_DIR" in result.stderr
    assert (foreign / "app/wichtig.txt").exists()


def test_uninstall_removes_only_its_own_folders(tmp_path):
    target = tmp_path / "ziel"
    _fake_install(target)
    (target / "fremd.txt").write_text("x")
    assert _run(tmp_path, "--uninstall", INSTALL_DIR=str(target)).returncode == 0
    assert [p.name for p in target.iterdir()] == ["fremd.txt"]


def test_uninstall_keeps_the_data_without_a_yes(tmp_path):
    target = tmp_path / "ziel"
    _fake_install(target)
    assert _run(tmp_path, "--uninstall", answer="", INSTALL_DIR=str(target)).returncode == 0
    assert (target / "app/config.yaml").exists()
    assert not (target / "app/qslcards").exists()


@pytest.mark.skipif(not shutil.which("rsync"), reason="rsync fehlt")
def test_install_refuses_old_python_and_foreign_app_folder(tmp_path):
    old = tmp_path / "python-alt"
    old.write_text('#!/bin/sh\n[ "$1" = --version ] && echo "Python 3.10.12"\nexit 1\n')
    old.chmod(0o755)
    result = _run(tmp_path, PYTHON=str(old), INSTALL_DIR=str(tmp_path / "neu"))
    assert result.returncode == 1 and "3.10.12" in result.stderr

    ok = tmp_path / "python-ok"
    ok.write_text("#!/bin/sh\nexit 0\n")
    ok.chmod(0o755)
    foreign = tmp_path / "fremd"
    (foreign / "app").mkdir(parents=True)
    (foreign / "app/wichtig.txt").write_text("x")
    result = _run(tmp_path, PYTHON=str(ok), INSTALL_DIR=str(foreign))
    assert result.returncode == 1 and "nicht leer" in result.stderr
    assert (foreign / "app/wichtig.txt").exists()

"""Das Verteilen der Releases (`scripts/distribute.py`).

Geprüft wird gegen nachgebaute Server für GitLab und GitHub/Forgejo, die sich
nur merken, was ankommt. Worauf es ankommt:

* GitHub sieht das Release erst, wenn alle Dateien da sind — das Veröffentlichen
  startet dort den Mac-Bau und die Paketquelle,
* ein neu gestarteter Job macht nichts doppelt und nichts kaputt,
* fremde Änderungen am Ziel werden nie überschrieben,
* das Token taucht in keiner Meldung auf.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import distribute  # noqa: E402

TOKEN = "geheimes-token"
TAG = "v1.2.3"
PACKAGES = {
    "QSL-1.2.3-windows-x64-setup.exe": b"exe",
    "QSL-1.2.3-x86_64.AppImage": b"appimage",
    "qsl_1.2.3_amd64.deb": b"deb",
    "qsl-1.2.3-1.x86_64.rpm": b"rpm",
    "QSL-1.2.3-linux-x86_64.tar.gz": b"tar",
}
MAC = {"QSL-1.2.3-macos-arm64.dmg": b"dmg", "QSL-1.2.3-macos-arm64.zip": b"zip"}


class FakeForge:
    """Paketablage, Releases und Dateien von GitLab und GitHub in einem."""

    def __init__(self) -> None:
        self.releases: list[dict[str, Any]] = []
        self.content: dict[str, bytes] = {}  # Pfad -> Inhalt
        self.links: list[dict[str, Any]] = []
        self.events: list[str] = []
        self.url = ""
        self.next_id = 1

    def handle(self, method: str, path: str, body: bytes, authorized: bool) -> tuple[int, Any]:
        path, _, query = path.partition("?")
        if method == "GET" and path in self.content:
            return 200, self.content[path]
        if method != "GET" and not authorized:
            return 401, {"message": "Unauthorized"}
        if "/packages/generic/" in path:
            if method == "GET":
                return 404, {}
            self.content[path] = body
            return 201, {}
        if path.endswith("/assets/links"):
            if method == "POST":
                self.links.append(json.loads(body))
            return 200, self.links
        if path.startswith("/projects/"):  # GitLab-Release
            if method == "POST" and self.releases:
                return 409, {"message": "Release already exists"}
            self.releases = [json.loads(body)]
            return 201, self.releases[0]
        return self._github(method, path, query, body)

    def _github(self, method: str, path: str, query: str, body: bytes) -> tuple[int, Any]:
        if method == "GET" and "/releases/tags/" in path:
            found = [r for r in self.releases if not r["draft"]]
            return (200, found[0]) if found else (404, {})
        if method == "GET":
            return 200, self.releases
        if method == "DELETE":
            asset_id = int(path.rsplit("/", 1)[1])
            for release in self.releases:
                release["assets"] = [a for a in release["assets"] if a["id"] != asset_id]
            return 204, None
        if path.startswith("/upload/"):
            name = query.removeprefix("name=")
            self.add_asset(self.releases[0], name, body)
            self.events.append(f"datei {name}")
            return 201, {}
        if method == "PATCH":
            self.releases[0].update(json.loads(body))
            self.events.append("veröffentlicht")
            return 200, self.releases[0]
        self.releases.append(
            {**json.loads(body), "id": 7, "assets": [], "upload_url": f"{self.url}/upload/7{{?x}}"}
        )
        return 201, self.releases[-1]

    def add_asset(self, release: dict[str, Any], name: str, content: bytes) -> None:
        self.next_id += 1
        path = f"/dl/{self.next_id}/{name}"
        self.content[path] = content
        release["assets"].append(
            {"name": name, "id": self.next_id, "browser_download_url": self.url + path}
        )

    def assets(self) -> dict[str, bytes]:
        return {
            a["name"]: self.content[a["browser_download_url"].removeprefix(self.url)]
            for a in self.releases[0]["assets"]
        }


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeForge]:
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, "127.0.0.1")
    fake = FakeForge()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            allowed = TOKEN in (self.headers.get("Authorization") or "") or (
                self.headers.get("JOB-TOKEN") == TOKEN
            )
            status, answer = fake.handle(self.command, self.path, body, allowed)
            data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
            if status == 204:
                data = b""
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _answer

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield fake
    server.shutdown()
    server.server_close()


def git(cwd: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    done = subprocess.run(
        ["git", *identity, *args], cwd=cwd, check=True, text=True, capture_output=True
    )
    return done.stdout.strip()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ein kleines Projekt mit Version 1.2.3 und ein leeres Ziel daneben."""
    root = tmp_path / "projekt"
    (root / "qslcards").mkdir(parents=True)
    (root / "qslcards" / "__init__.py").write_text('__version__ = "1.2.3"\n', encoding="utf-8")
    (root / "CHANGELOG.md").write_text(
        "# Änderungen\n\n## [1.2.3] – heute\n\n### Neu\n- Größer\n\n## [1.2.2]\n- alt\n",
        encoding="utf-8",
    )
    git(root, "init", "-q", "-b", "main")
    git(root, "add", ".")
    git(root, "commit", "-qm", "eins")
    (tmp_path / "ziel").mkdir()
    git(tmp_path / "ziel", "init", "-q", "--bare", "-b", "main", "owner/repo.git")
    monkeypatch.setattr(distribute, "ROOT", root)
    return root


def make_env(project: Path, forge: FakeForge) -> dict[str, str]:
    return {
        "CI_API_V4_URL": forge.url,
        "CI_PROJECT_ID": "42",
        "CI_JOB_TOKEN": TOKEN,
        "CI_COMMIT_TAG": TAG,
        "CI_COMMIT_SHA": git(project, "rev-parse", "HEAD"),
        "GITHUB_API": forge.url,
        "GITHUB_URL": f"file://{project.parent / 'ziel'}",
        "GITHUB_REPO": "owner/repo",
        "GITHUB_RELEASE_TOKEN": TOKEN,
    }


@pytest.fixture
def files(tmp_path: Path) -> list[str]:
    folder = tmp_path / "pakete"
    folder.mkdir()
    for name, content in PACKAGES.items():
        (folder / name).write_bytes(content)
    return [str(folder / name) for name in PACKAGES]


def target_sha(project: Path, ref: str) -> str:
    return git(project.parent / "ziel" / "owner" / "repo.git", "rev-parse", ref)


# --- GitHub --------------------------------------------------------------------
def test_github_release_becomes_visible_last(
    forge: FakeForge, project: Path, files: list[str]
) -> None:
    env = make_env(project, forge)
    assert distribute.main(["release", "github", *files], env) == 0
    assert forge.events[-1] == "veröffentlicht"
    assert len(forge.events) == len(PACKAGES) + 2  # + SHA256SUMS + veröffentlicht
    release = forge.releases[0]
    assert release["draft"] is False
    assert release["body"] == "### Neu\n- Größer"
    assert target_sha(project, f"refs/tags/{TAG}") == env["CI_COMMIT_SHA"]
    sums = distribute.parse_sums(forge.assets()["SHA256SUMS.txt"].decode())
    assert sums == {n: hashlib.sha256(c).hexdigest() for n, c in PACKAGES.items()}


def test_restarted_github_job_keeps_mac_checksums(
    forge: FakeForge, project: Path, files: list[str]
) -> None:
    env = make_env(project, forge)
    assert distribute.main(["release", "github", *files], env) == 0
    finish_mac_build(forge)
    assert distribute.main(["release", "github", *files], env) == 0
    assert len(forge.releases) == 1
    assert set(forge.assets()) == {*PACKAGES, *MAC, "SHA256SUMS.txt"}
    sums = distribute.parse_sums(forge.assets()["SHA256SUMS.txt"].decode())
    assert set(sums) == {*PACKAGES, *MAC}


def finish_mac_build(forge: FakeForge) -> None:
    """Was der GitHub-Ablauf tut: Mac-Dateien und neue Prüfsummen anhängen."""
    release = forge.releases[0]
    for name, content in MAC.items():
        forge.add_asset(release, name, content)
    release["assets"] = [a for a in release["assets"] if a["name"] != "SHA256SUMS.txt"]
    forge.add_asset(release, "SHA256SUMS.txt", distribute.sums_text({**PACKAGES, **MAC}).encode())


# --- GitLab und die Mac-Dateien ----------------------------------------------------
def test_gitlab_release_and_mac_files(
    forge: FakeForge, project: Path, files: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_env(project, forge)
    assert distribute.main(["release", "gitlab", *files], env) == 0
    assert distribute.main(["release", "gitlab", *files], env) == 0  # Neustart
    assert sorted(link["name"] for link in forge.links) == sorted([*PACKAGES, "SHA256SUMS.txt"])

    monkeypatch.setattr(distribute, "mac_files", lambda env, tag: dict(MAC))
    assert distribute.main(["mac", "gitlab"], env) == 0
    names = [link["name"] for link in forge.links]
    assert len(names) == len(set(names)) == len(PACKAGES) + len(MAC) + 1
    sums_path = "/projects/42/packages/generic/qsl-karten-generator/1.2.3/SHA256SUMS.txt"
    sums = distribute.parse_sums(forge.content[sums_path].decode())
    assert set(sums) == {*PACKAGES, *MAC}


def test_mac_files_wait_for_the_checksums(
    forge: FakeForge, project: Path, files: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    env = make_env(project, forge)
    assert distribute.main(["release", "github", *files], env) == 0
    # Das .dmg liegt schon da, die Prüfsummen fehlen noch: der Bau läuft noch.
    forge.add_asset(forge.releases[0], "QSL-1.2.3-macos-arm64.dmg", b"dmg")
    assert distribute.main(["mac", "gitlab"], env) == 1
    assert "noch nicht" in capsys.readouterr().err
    forge.releases[0]["assets"].pop()
    finish_mac_build(forge)
    assert distribute.mac_files(env, TAG) == MAC


def test_damaged_mac_file_is_refused(forge: FakeForge, project: Path, files: list[str]) -> None:
    env = make_env(project, forge)
    assert distribute.main(["release", "github", *files], env) == 0
    finish_mac_build(forge)
    for path in forge.content:
        if path.endswith(".dmg"):
            forge.content[path] = b"kaputt"
    with pytest.raises(distribute.DistributeError, match="Prüfsumme"):
        distribute.mac_files(env, TAG)


# --- Zweig kopieren ------------------------------------------------------------------
def test_branch_is_copied_and_never_forced(
    forge: FakeForge, project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = make_env(project, forge)
    first = env["CI_COMMIT_SHA"]
    assert distribute.main(["branch", "github"], env) == 0
    assert target_sha(project, "main") == first

    # Der spätere Lauf war schneller: der alte ist dann einfach fertig.
    git(project, "commit", "-q", "--allow-empty", "-m", "zwei")
    second = git(project, "rev-parse", "HEAD")
    assert distribute.main(["branch", "github"], {**env, "CI_COMMIT_SHA": second}) == 0
    assert distribute.main(["branch", "github"], env) == 0
    assert target_sha(project, "main") == second

    # Jemand hat direkt am Ziel gearbeitet: ablehnen statt überschreiben.
    other = tmp_path / "anderer"
    git(tmp_path, "clone", "-q", str(tmp_path / "ziel" / "owner" / "repo.git"), str(other))
    git(other, "commit", "-q", "--allow-empty", "-m", "fremd")
    git(other, "push", "-q", "origin", "main")
    foreign = target_sha(project, "main")
    git(project, "commit", "-q", "--allow-empty", "-m", "drei")
    third = git(project, "rev-parse", "HEAD")
    assert distribute.main(["branch", "github"], {**env, "CI_COMMIT_SHA": third}) == 1
    assert target_sha(project, "main") == foreign
    assert TOKEN not in capsys.readouterr().err


# --- Abbruch, bevor etwas veröffentlicht wird -------------------------------------------
@pytest.mark.parametrize("target", ["gitlab", "github"])
def test_nothing_is_published_when_something_is_wrong(
    forge: FakeForge,
    project: Path,
    files: list[str],
    target: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = make_env(project, forge)
    wrong_tag = {**env, "CI_COMMIT_TAG": "v9.9.9"}
    assert distribute.main(["release", target, *files], wrong_tag) == 1
    without_installer = [name for name in files if not name.endswith("-setup.exe")]
    assert distribute.main(["release", target, *without_installer], env) == 1
    assert "-setup.exe" in capsys.readouterr().err
    assert forge.releases == []


def test_missing_token_explains_protected_variables(
    forge: FakeForge, project: Path, files: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    env = {**make_env(project, forge), "GITHUB_RELEASE_TOKEN": ""}
    assert distribute.main(["release", "github", *files], env) == 1
    assert "geschützt" in capsys.readouterr().err


def test_rejected_token_is_not_printed(
    forge: FakeForge, project: Path, files: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    env = {**make_env(project, forge), "GITHUB_RELEASE_TOKEN": "falsches-token"}
    assert distribute.main(["release", "github", *files], env) == 1
    error = capsys.readouterr().err
    assert "401" in error
    assert "falsches-token" not in error


# --- Die Ablauf-Dateien ------------------------------------------------------------------
REPO = Path(__file__).resolve().parent.parent


def test_changelog_has_notes_for_the_current_version() -> None:
    version = distribute.project_version((REPO / "qslcards" / "__init__.py").read_text("utf-8"))
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    assert distribute.release_notes(changelog, version)


def test_darc_never_runs_the_github_workflows() -> None:
    """Forgejo nimmt `.github/workflows`, sobald `.forgejo/workflows` fehlt."""
    folder = REPO / ".forgejo" / "workflows"
    assert folder.is_dir()
    assert [path.name for path in folder.iterdir()] == ["README.md"]


def test_github_does_not_build_on_a_tag() -> None:
    """Der Tag kommt von GitLab; baute GitHub auch, gäbe es zwei Releases."""
    text = (REPO / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    trigger = text.split("\non:\n")[1].split("\npermissions:")[0]
    assert "types: [published]" in trigger
    assert not re.search(r"^\s+push:", trigger, re.M)

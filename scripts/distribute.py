#!/usr/bin/env python3
"""Verteilt Code und Releases von GitLab auf GitHub und git.darc.de.

    python scripts/distribute.py branch  github|darc
    python scripts/distribute.py release gitlab|github|darc DATEI ...
    python scripts/distribute.py mac     gitlab|darc

Läuft in den Jobs von `.gitlab-ci.yml`, nicht von Hand. Nur Standardbibliothek
und `git`, damit der Job ohne Installation auskommt.

* **branch** schiebt den gerade geprüften Stand auf den Hauptzweig des Ziels —
  nie mit Gewalt. Hat dort jemand direkt etwas geändert, scheitert der Job,
  statt es zu überschreiben.
* **release** bringt den Tag ans Ziel und legt dort das Release mit allen
  Dateien, `SHA256SUMS.txt` und dem Abschnitt aus dem CHANGELOG an. Auf GitHub
  entsteht es erst als Entwurf und wird sichtbar, wenn alle Dateien da sind:
  das Veröffentlichen startet dort den Mac-Bau und die apt-/dnf-Paketquelle,
  und die brauchen die fertigen Pakete.
* **mac** holt die auf GitHub gebauten Mac-Dateien nach.

Alles lässt sich gefahrlos wiederholen: vorhandene Dateien werden ersetzt, ein
vorhandenes Release wird weiterbenutzt.

Zugangstoken kommen aus den CI-Variablen `GITHUB_RELEASE_TOKEN` und
`DARC_RELEASE_TOKEN`; für GitLab selbst genügt das `CI_JOB_TOKEN` des Jobs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

APP_NAME = "QSL-Karten-Generator"
PACKAGE = "qsl-karten-generator"
SUMS = "SHA256SUMS.txt"
MAC_SUFFIXES = (".dmg", "-macos-arm64.zip")

GITHUB_REPO = "da6ic/qsl-card-generator"
DARC_REPO = "da6ic/qsl-card-generator"
TIMEOUT_S = 300


class DistributeError(Exception):
    """Etwas stimmt nicht — die Meldung erklärt, was zu tun ist."""


class HttpError(DistributeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


# --- HTTP -----------------------------------------------------------------------
def request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    data: bytes | None = None,
    payload: Any = None,
) -> Any:
    """Eine Anfrage; liefert das JSON der Antwort (oder None).

    Fehlermeldungen nennen Adresse und Antworttext, nie die Kopfzeilen — darin
    steht das Token.
    """
    head = {"User-Agent": PACKAGE, "Accept": "application/json", **(headers or {})}
    if payload is not None:
        data = json.dumps(payload).encode()
        head["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=head, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")[:500]
        raise HttpError(exc.code, f"{method} {url}: HTTP {exc.code} {text}") from exc
    except OSError as exc:
        raise DistributeError(f"{method} {url}: {exc}") from exc
    return json.loads(body) if body.strip() else None


def download(url: str, headers: Mapping[str, str] | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": PACKAGE, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as response:
            return bytes(response.read())
    except urllib.error.HTTPError as exc:
        raise HttpError(exc.code, f"GET {url}: HTTP {exc.code}") from exc
    except OSError as exc:
        raise DistributeError(f"{url}: {exc}") from exc


# --- Dateien, Prüfsummen, Text ----------------------------------------------------
def sums_text(files: Mapping[str, bytes], previous: str = "") -> str:
    """Inhalt von SHA256SUMS.txt (Format von `sha256sum`).

    Zeilen aus `previous` für andere Dateien bleiben stehen: ein neu gestarteter
    Job kennt die später dazugekommenen Mac-Dateien nicht.
    """
    sums = parse_sums(previous)
    sums.update({name: hashlib.sha256(content).hexdigest() for name, content in files.items()})
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(sums.items()))


def parse_sums(text: str) -> dict[str, str]:
    pairs = (line.split(maxsplit=1) for line in text.splitlines() if line.strip())
    return {name.lstrip("*"): digest for digest, name in pairs}


def release_notes(changelog: str, version: str) -> str:
    """Der Abschnitt dieser Version aus dem CHANGELOG."""
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## |\Z)", changelog, re.M | re.S
    )
    if not match or not match.group(1).strip():
        raise DistributeError(f"CHANGELOG.md hat keinen Abschnitt für {version}")
    return match.group(1).strip()


def project_version(init_text: str) -> str:
    match = re.search(r'^__version__ = "([^"]+)"', init_text, re.M)
    if not match:
        raise DistributeError("__version__ fehlt in qslcards/__init__.py")
    return match.group(1)


def check_tag(tag: str, version: str) -> None:
    if tag != f"v{version}":
        raise DistributeError(f"Tag {tag} passt nicht zur Version {version} im Programm")


# --- git --------------------------------------------------------------------------
class Remote:
    """Ein fremdes Repository. Das Token geht nur über die Umgebung an git."""

    HELPER = '!f() { echo username=token; echo "password=$DISTRIBUTE_TOKEN"; }; f'

    def __init__(self, url: str, token: str) -> None:
        self.url = url
        self.token = token

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "DISTRIBUTE_TOKEN": self.token, "GIT_TERMINAL_PROMPT": "0"}
        config = ["-c", "credential.helper=", "-c", f"credential.helper={self.HELPER}"]
        return subprocess.run(
            ["git", *config, *args], cwd=ROOT, env=env, text=True, capture_output=True
        )

    def sha(self, ref: str) -> str | None:
        result = self.git("ls-remote", self.url, ref, f"{ref}^{{}}")
        if result.returncode != 0:
            raise DistributeError(f"{self.url} nicht lesbar: {result.stderr.strip()}")
        lines = [line.split() for line in result.stdout.splitlines()]
        # Bei einem Tag mit Beschreibung zeigt „^{}" auf den Commit dahinter.
        return lines[-1][0] if lines else None

    def push(self, commit: str, ref: str) -> None:
        """Bringt `commit` nach `ref`; überschreibt nie etwas Fremdes."""
        current = self.sha(ref)
        if current == commit:
            print(f"{self.url} {ref}: schon aktuell")
            return
        result = self.git("push", self.url, f"{commit}:{ref}")
        if result.returncode == 0:
            print(f"{self.url} {ref}: {commit[:10]}")
            return
        # Ein späterer Lauf war schneller: dann enthält das Ziel den Commit schon.
        if current and ref.startswith("refs/heads/"):
            self.git("fetch", "--quiet", self.url, ref)
            if self.git("merge-base", "--is-ancestor", commit, current).returncode == 0:
                print(f"{self.url} {ref}: schon weiter als {commit[:10]}")
                return
        raise DistributeError(f"push nach {self.url} abgelehnt:\n{result.stderr.strip()}")


# --- Die drei Ziele -----------------------------------------------------------------
class GitLab:
    """Das eigene Projekt: Dateien in die Paketablage, Verweise ans Release."""

    def __init__(self, env: Mapping[str, str]) -> None:
        self.api = f"{env['CI_API_V4_URL']}/projects/{env['CI_PROJECT_ID']}"
        self.headers = {"JOB-TOKEN": env["CI_JOB_TOKEN"]}

    def publish(self, tag: str, commit: str, notes: str, files: Mapping[str, bytes]) -> None:
        self._upload(tag, files)
        body = {"name": f"{APP_NAME} {tag[1:]}", "description": notes}
        try:
            request(
                "POST",
                f"{self.api}/releases",
                headers=self.headers,
                payload={"tag_name": tag, **body},
            )
        except HttpError as exc:
            if exc.status != 409:  # 409 = gibt es schon
                raise
            request("PUT", f"{self.api}/releases/{tag}", headers=self.headers, payload=body)
        self._link(tag, files)

    def add(self, tag: str, files: Mapping[str, bytes]) -> None:
        self._upload(tag, files)
        self._link(tag, files)

    def existing_sums(self, tag: str) -> str:
        try:
            return download(self._package_url(tag, SUMS), self.headers).decode()
        except HttpError as exc:
            if exc.status == 404:
                return ""
            raise

    def _package_url(self, tag: str, name: str) -> str:
        return f"{self.api}/packages/generic/{PACKAGE}/{tag[1:]}/{urllib.parse.quote(name)}"

    def _upload(self, tag: str, files: Mapping[str, bytes]) -> None:
        # Eine zweite Datei gleichen Namens ersetzt die erste beim Abruf.
        for name, content in files.items():
            print(f"GitLab: {name}")
            request("PUT", self._package_url(tag, name), headers=self.headers, data=content)

    def _link(self, tag: str, files: Mapping[str, bytes]) -> None:
        url = f"{self.api}/releases/{tag}/assets/links"
        present = {link["name"] for link in request("GET", url, headers=self.headers) or []}
        for name in files:
            if name not in present:
                link = {
                    "name": name,
                    "url": self._package_url(tag, name),
                    "direct_asset_path": f"/{name}",
                    "link_type": "other" if name == SUMS else "package",
                }
                request("POST", url, headers=self.headers, payload=link)


class GitHubLike:
    """GitHub und Forgejo (git.darc.de): fast dieselbe Schnittstelle."""

    label = ""

    def __init__(self, api: str, git_url: str, token: str) -> None:
        self.api = api
        self.remote = Remote(git_url, token)
        self.headers = {"Authorization": f"token {token}"}

    def publish(self, tag: str, commit: str, notes: str, files: Mapping[str, bytes]) -> None:
        self.remote.push(commit, f"refs/tags/{tag}")
        release = self._find(tag)
        body = {"tag_name": tag, "name": f"{APP_NAME} {tag[1:]}", "body": notes}
        if release is None:
            release = request(
                "POST",
                f"{self.api}/releases",
                headers=self.headers,
                payload={**body, "draft": True},
            )
        self._upload(release, files)
        request(
            "PATCH",
            f"{self.api}/releases/{release['id']}",
            headers=self.headers,
            payload={**body, "draft": False},
        )

    def add(self, tag: str, files: Mapping[str, bytes]) -> None:
        self._upload(self._published(tag), files)

    def existing_sums(self, tag: str) -> str:
        release = self._find(tag)
        if release is None or release["draft"]:
            return ""
        for asset in release["assets"]:
            if asset["name"] == SUMS:
                return download(asset["browser_download_url"]).decode()
        return ""

    def _find(self, tag: str) -> dict[str, Any] | None:
        # Die Abfrage „nach Tag" kennt keine Entwürfe, die Liste schon.
        releases = request("GET", f"{self.api}/releases?per_page=50&limit=50", headers=self.headers)
        found: list[dict[str, Any]] = [r for r in releases if r["tag_name"] == tag]
        return found[0] if found else None

    def _published(self, tag: str) -> dict[str, Any]:
        release = self._find(tag)
        if release is None:
            raise DistributeError(f"{self.label}: Release {tag} gibt es dort (noch) nicht")
        return release

    def _upload(self, release: dict[str, Any], files: Mapping[str, bytes]) -> None:
        present = {asset["name"]: asset["id"] for asset in release.get("assets") or []}
        for name, content in files.items():
            if name in present:
                self._delete_asset(release, present[name])
            print(f"{self.label}: {name}")
            self._upload_asset(release, name, content)

    def _delete_asset(self, release: dict[str, Any], asset_id: int) -> None:
        raise NotImplementedError

    def _upload_asset(self, release: dict[str, Any], name: str, content: bytes) -> None:
        raise NotImplementedError


class GitHub(GitHubLike):
    label = "GitHub"

    def _delete_asset(self, release: dict[str, Any], asset_id: int) -> None:
        request("DELETE", f"{self.api}/releases/assets/{asset_id}", headers=self.headers)

    def _upload_asset(self, release: dict[str, Any], name: str, content: bytes) -> None:
        url = release["upload_url"].split("{")[0]
        headers = {**self.headers, "Content-Type": "application/octet-stream"}
        request("POST", f"{url}?name={urllib.parse.quote(name)}", headers=headers, data=content)


class Forgejo(GitHubLike):
    label = "git.darc.de"

    def _delete_asset(self, release: dict[str, Any], asset_id: int) -> None:
        url = f"{self.api}/releases/{release['id']}/assets/{asset_id}"
        request("DELETE", url, headers=self.headers)

    def _upload_asset(self, release: dict[str, Any], name: str, content: bytes) -> None:
        boundary = uuid.uuid4().hex
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="attachment"; filename="{name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        body += content + f"\r\n--{boundary}--\r\n".encode()
        headers = {**self.headers, "Content-Type": f"multipart/form-data; boundary={boundary}"}
        url = f"{self.api}/releases/{release['id']}/assets?name={urllib.parse.quote(name)}"
        request("POST", url, headers=headers, data=body)


def token_from(env: Mapping[str, str], name: str) -> str:
    token = env.get(name, "")
    if not token:
        raise DistributeError(
            f"Die CI-Variable {name} fehlt. Entweder ist sie nicht angelegt, oder der Tag "
            "bzw. Zweig ist nicht geschützt (geschützte Variablen gibt GitLab nur dort heraus). "
            "Siehe packaging/repo/README.md."
        )
    return token


def github(env: Mapping[str, str]) -> GitHub:
    repo = env.get("GITHUB_REPO", GITHUB_REPO)
    return GitHub(
        f"{env.get('GITHUB_API', 'https://api.github.com')}/repos/{repo}",
        f"{env.get('GITHUB_URL', 'https://github.com')}/{repo}.git",
        token_from(env, "GITHUB_RELEASE_TOKEN"),
    )


def darc(env: Mapping[str, str]) -> Forgejo:
    base = env.get("DARC_URL", "https://git.darc.de")
    repo = env.get("DARC_REPO", DARC_REPO)
    return Forgejo(
        f"{base}/api/v1/repos/{repo}", f"{base}/{repo}.git", token_from(env, "DARC_RELEASE_TOKEN")
    )


# --- Die drei Befehle -----------------------------------------------------------------
def run_branch(target: str, env: Mapping[str, str]) -> None:
    remote = (github(env) if target == "github" else darc(env)).remote
    remote.push(env["CI_COMMIT_SHA"], f"refs/heads/{env.get('CI_DEFAULT_BRANCH', 'main')}")


def read_files(paths: Iterable[Path]) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in paths:
        if not path.is_file():
            raise DistributeError(f"Datei fehlt: {path}")
        files[path.name] = path.read_bytes()
    return files


def run_release(target: str, paths: list[Path], env: Mapping[str, str]) -> None:
    tag = env["CI_COMMIT_TAG"]
    version = project_version((ROOT / "qslcards" / "__init__.py").read_text(encoding="utf-8"))
    check_tag(tag, version)
    notes = release_notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    files = read_files(paths)
    for ending in ("-setup.exe", ".AppImage", ".deb", ".rpm", ".tar.gz"):
        if not any(name.endswith(ending) for name in files):
            raise DistributeError(f"Unter den Dateien fehlt {ending} — Release abgebrochen")
    forge = GitLab(env) if target == "gitlab" else github(env) if target == "github" else darc(env)
    files[SUMS] = sums_text(files, forge.existing_sums(tag)).encode()
    forge.publish(tag, env["CI_COMMIT_SHA"], notes, files)
    print(f"Release {tag} auf {target} fertig")


def mac_files(env: Mapping[str, str], tag: str) -> dict[str, bytes]:
    """Die Mac-Dateien vom GitHub-Release, gegen dessen Prüfsummen geprüft."""
    api = env.get("GITHUB_API", "https://api.github.com")
    repo = env.get("GITHUB_REPO", GITHUB_REPO)
    token = env.get("GITHUB_RELEASE_TOKEN")
    headers = {"Authorization": f"token {token}"} if token else {}
    release = request("GET", f"{api}/repos/{repo}/releases/tags/{tag}", headers=headers)
    urls = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}
    sums = parse_sums(download(urls[SUMS]).decode()) if SUMS in urls else {}
    names = [name for name in urls if name.endswith(MAC_SUFFIXES)]
    # Die Prüfsummen schreibt GitHub zuletzt: erst dann ist der Mac-Bau durch.
    if not names or any(name not in sums for name in names):
        raise DistributeError(
            f"Die Mac-Dateien liegen noch nicht (vollständig) am GitHub-Release {tag}. "
            f"Mac-Bau ansehen: https://github.com/{repo}/actions — danach diesen Job neu starten."
        )
    files = {name: download(urls[name]) for name in names}
    for name, content in files.items():
        if hashlib.sha256(content).hexdigest() != sums[name]:
            raise DistributeError(f"Prüfsumme von {name} stimmt nicht")
    return files


def run_mac(target: str, env: Mapping[str, str]) -> None:
    tag = env["CI_COMMIT_TAG"]
    forge = GitLab(env) if target == "gitlab" else darc(env)
    files = mac_files(env, tag)
    files[SUMS] = sums_text(files, forge.existing_sums(tag)).encode()
    forge.add(tag, files)
    print(f"Mac-Dateien für {tag} auf {target} ergänzt")


def main(argv: list[str] | None = None, env: Mapping[str, str] = os.environ) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("branch").add_argument("target", choices=["github", "darc"])
    release = commands.add_parser("release")
    release.add_argument("target", choices=["gitlab", "github", "darc"])
    release.add_argument("files", nargs="+", type=Path)
    commands.add_parser("mac").add_argument("target", choices=["gitlab", "darc"])
    args = parser.parse_args(argv)
    try:
        if args.command == "branch":
            run_branch(args.target, env)
        elif args.command == "release":
            run_release(args.target, args.files, env)
        else:
            run_mac(args.target, env)
    except DistributeError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

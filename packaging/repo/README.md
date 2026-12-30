# Releases und Paketquellen (apt/dnf)

GitLab ist die Hauptstelle. Ein Tag `vX.Y.Z` startet dort `.gitlab-ci.yml`:

1. GitLab lässt die Tests laufen und baut die Linux-Pakete und den
   Windows-Installer.
2. `scripts/distribute.py` legt das Release auf GitLab, GitHub und git.darc.de an.
3. Das neue Release auf GitHub startet dort `.github/workflows/release.yml`: es
   baut das Mac-Programm und aktualisiert die signierte Paketquelle auf
   **GitHub Pages** (Adresse unten). Sie bleibt dort, weil sie bei allen
   Anwendern eingetragen ist, und nur dort liegt der Signierschlüssel.
4. Nach 30 Minuten holt GitLab die Mac-Dateien ab und ergänzt sie bei sich und
   auf git.darc.de.

    https://da6ic.github.io/qsl-card-generator/

Die Startseite dort ([index.html](index.html)) erklärt den Anwendern die
Installation.

| Datei | für |
|---|---|
| `…-windows-x64-setup.exe` | Windows 10/11, 64 Bit (Installer) |
| `…-macos-arm64.dmg` / `.zip` | macOS 11+ auf Apple Silicon |
| `…-x86_64.AppImage` | jedes Linux (x86_64, glibc ≥ 2.35) ohne Installation |
| `qsl-karten-generator_…_amd64.deb` | Debian 12+, Ubuntu 22.04+ (auch über apt) |
| `qsl-karten-generator-…x86_64.rpm` | Fedora (auch über dnf) |
| `…-linux-x86_64.tar.gz` | Linux-Ordner mit `install.sh` (wie bisher) |

Überall steckt Tcl/Tk 9 mit drin. Linux wird mit einem Python aus
python-build-standalone (über `uv`) auf Ubuntu 22.04 gebaut: Tk und X11 sind
darin enthalten, vom System braucht das Programm nur die glibc. Geprüft in
nackten Containern: Debian 12 und 13, Fedora 42 und 45 (Installation aus dem
Repository, Start, Fenster).

## Einmal einrichten: GitLab und die Kopien

1. **GitLab**: *New project ▸ Import project ▸ Repository by URL* mit
   `https://github.com/da6ic/qsl-card-generator.git`, Sichtbarkeit *Public*.
2. **git.darc.de**: ein leeres Repository `da6ic/qsl-card-generator` anlegen
   (ohne README, Hauptzweig `main`). Heißt es anders, auf GitLab zusätzlich die
   Variable `DARC_REPO` = `name/repository` setzen.
3. **Tags schützen** (GitLab ▸ Settings ▸ Repository ▸ Protected tags): Muster
   `v*`, erlaubt für *Maintainers*. Ohne das bekommen die Release-Jobs die Token
   nicht zu sehen.
4. **Zwei Zugangstoken** anlegen und auf GitLab unter *Settings ▸ CI/CD ▸
   Variables* eintragen, jeweils mit *Protected* und *Masked*:

   | Variable | Woher | Rechte |
   |---|---|---|
   | `GITHUB_RELEASE_TOKEN` | GitHub ▸ Settings ▸ Developer settings ▸ Fine-grained tokens, nur dieses Repository | *Contents* und *Workflows*: Read and write |
   | `DARC_RELEASE_TOKEN` | git.darc.de ▸ Einstellungen ▸ Anwendungen | `repository`: Lesen und Schreiben |

   Läuft ein Token ab, scheitern `github` bzw. `darc` mit „HTTP 401". Dann ein
   neues eintragen und den Job neu starten.

Ab dann wird nur noch auf GitLab geändert. Der Job `kopie` überschreibt auf
GitHub und git.darc.de nichts: Wurde dort direkt etwas geändert, scheitert er,
und die Änderung muss erst nach GitLab.

Auf git.darc.de laufen keine Abläufe. Forgejo würde sonst die aus
`.github/workflows` ausführen; der Ordner `.forgejo/workflows` verhindert das.

## Einmal einrichten: Paketquelle auf GitHub

1. **Signierschlüssel anlegen** (auf dem eigenen Rechner, nicht in der Cloud):

       gpg --quick-gen-key "QSL-Karten-Generator Pakete <361695662+da6ic@users.noreply.github.com>" rsa4096 sign never

   Eine Passphrase ist erlaubt (dann Schritt 2b). Fingerabdruck anzeigen:
   `gpg --list-secret-keys --keyid-format long`.

2. **Secrets hinterlegen** — Repository ▸ Settings ▸ Secrets and variables ▸
   Actions ▸ *New repository secret*:

   a. `REPO_GPG_PRIVATE_KEY` = Ausgabe von
      `gpg --armor --export-secret-keys <FINGERABDRUCK>`
   b. `REPO_GPG_PASSPHRASE` = die Passphrase (nur wenn eine gesetzt ist)

   Den privaten Schlüssel zusätzlich sicher aufheben (z. B. USB-Stick). Geht er
   verloren, braucht es einen neuen, und jeder Anwender muss den neuen
   öffentlichen Schlüssel einmal neu holen.

3. **Pages einschalten** — Settings ▸ Pages ▸ *Build and deployment* ▸ Source:
   **GitHub Actions**. (Bei einem privaten Repository geht Pages nur mit einem
   bezahlten GitHub-Plan.)

## Eine Version ausliefern

    python scripts/release.py 0.5.0     # Version, Tests, Commit, Tag (lokal)
    git push origin main v0.5.0         # nach GitLab -> der Ablauf startet

Passt der Tag nicht zur Version in `qslcards/__init__.py`, wird nichts
veröffentlicht. Zum Ausprobieren ohne Release: GitLab ▸ Build ▸ Pipelines ▸ *New
pipeline*, die fertigen Dateien hängen dann an den Jobs.

Scheitert ein Job, kann man ihn einfach neu starten, auch mehrfach. Meldet
`mac-dateien`, dass noch nichts da ist, war der Mac-Bau auf GitHub noch nicht
fertig.

**Notweg, falls GitLab ausfällt**: GitHub ▸ Actions ▸ release ▸ *Run workflow*
baut alles auf GitHub. Mit `release_tag` hängt es die Dateien an ein Release, mit
`publish_repo` aktualisiert es die Paketquelle.

Das Repository enthält immer nur die **neueste** Fassung; ältere bleiben unter
Releases.

## Was bewusst nicht dabei ist

* **Launchpad-PPA / Fedora-Copr**: beide bauen aus Quellpaketen auf eigenen
  Servern ohne Netz — für ein PyInstaller-Bündel mit Tk 9 passt das nicht, und
  Tk 9 fehlt Debian (8.6) ohnehin. Ein eigenes Repository auf Pages ist hier
  einfacher und braucht keinen fremden Dienst.
* **Notarisierung (macOS) und Code-Signatur (Windows)**: kosten ein
  Entwicklerkonto bzw. ein Zertifikat. Ohne sie fragt das System beim ersten
  Start nach (siehe `packaging/macos/LIESMICH.txt`, `packaging/windows/LIESMICH.txt`).
* **Intel-Macs, Windows-ARM, Linux-ARM**: nicht gebaut.

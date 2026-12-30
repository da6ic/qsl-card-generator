#!/usr/bin/env bash
# Baut alle Linux-Pakete in einem nackten ubuntu:22.04 — der Linux-Teil des
# Release-Ablaufs auf GitLab (.gitlab-ci.yml, Job „linux").
#
#   docker run --rm -v "$PWD:/src" -w /src ubuntu:22.04 packaging/linux/ci_build.sh
#
# Ergebnis in dist/pakete/: AppImage, .deb, .rpm, tar.gz.
#
# Dieselben Schritte wie der Job „linux" in .github/workflows/release.yml, nur
# ohne dessen vorinstallierte Werkzeuge: läuft als root und holt alles selbst.
# Ubuntu 22.04 = glibc 2.35; PyInstaller bündelt keine glibc, das Ergebnis läuft
# also ab Debian 12, Ubuntu 22.04 und auf jedem unterstützten Fedora.
#
# Das .rpm bleibt hier unsigniert. Der Signierschlüssel liegt nur bei GitHub;
# dort wird das .rpm beim Einstellen in die Paketquelle signiert.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

UV_VERSION=0.14.0
UV_SHA256=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9
APPIMAGETOOL_VERSION=1.9.1
APPIMAGETOOL_SHA256=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
# Startteil des AppImage. appimagetool lädt sonst selbst das jeweils neueste.
RUNTIME_VERSION=20251108
RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
# binutils: PyInstaller ruft objdump auf. file: braucht appimagetool.
apt-get install -y -qq --no-install-recommends \
    ca-certificates curl git gcc make libc6-dev binutils file xz-utils rpm \
    libx11-dev libxft-dev libfontconfig-dev >/dev/null

TOOLS="$(mktemp -d)"
trap 'rm -rf "$TOOLS"' EXIT
curl -fsSL --retry 3 -o "$TOOLS/uv.tar.gz" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
curl -fsSL --retry 3 -o "$TOOLS/appimagetool" \
    "https://github.com/AppImage/appimagetool/releases/download/$APPIMAGETOOL_VERSION/appimagetool-x86_64.AppImage"
curl -fsSL --retry 3 -o "$TOOLS/runtime" \
    "https://github.com/AppImage/type2-runtime/releases/download/$RUNTIME_VERSION/runtime-x86_64"
sha256sum -c - <<SUMS
$UV_SHA256  $TOOLS/uv.tar.gz
$APPIMAGETOOL_SHA256  $TOOLS/appimagetool
$RUNTIME_SHA256  $TOOLS/runtime
SUMS
tar -xzf "$TOOLS/uv.tar.gz" -C "$TOOLS" --strip-components=1
chmod +x "$TOOLS/appimagetool"
export PATH="$TOOLS:$PATH"

# Python von python-build-standalone: bringt Tcl/Tk 9 mit.
VENV="$TOOLS/venv"
PY="$VENV/bin/python"
uv python install 3.14
uv venv -p 3.14 --python-preference only-managed "$VENV"
uv pip install -p "$VENV" --require-hashes -r packaging/requirements-lock.txt
uv pip install -p "$VENV" --no-deps -e .
"$PY" -c "import tkinter; print('Tk', tkinter.TkVersion); assert tkinter.TkVersion >= 9.0"

"$PY" scripts/build_app.py --clean
packaging/linux/tk_xft.sh dist/QSL-Karten-Generator
# build_app.py packt das tar.gz VOR dem Tausch des Tk — darum neu packen.
"$PY" -c "import sys; sys.path.insert(0, 'scripts'); import build_app as b; print(b.package_tar(b.DIST_DIR / 'QSL-Karten-Generator'))"

VERSION="$("$PY" -c 'import qslcards; print(qslcards.__version__)')"
APPIMAGETOOL="$TOOLS/appimagetool" APPIMAGE_RUNTIME="$TOOLS/runtime" \
    packaging/linux/build_packages.sh dist/QSL-Karten-Generator "$VERSION" dist/pakete
mv dist/*.tar.gz dist/pakete/
ls -l dist/pakete

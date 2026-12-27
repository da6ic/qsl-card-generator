"""Dateien absturzsicher schreiben.

Gemeinsam für `config.yaml` und `wavelog_sent.json` (Bewertung 1.2/1.3): beide
wurden direkt überschrieben, ein Absturz oder Stromausfall hinterließ eine
leere oder halbe Datei.
"""

from __future__ import annotations

import errno
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def staged_output(path: str | Path) -> Iterator[Path]:
    """Für Dateien, die eine Bibliothek selbst schreibt (PDF): liefert einen
    Zwischenpfad im selben Ordner und setzt ihn erst nach Erfolg an die Stelle
    von `path`. Bei einem Fehler bleibt die bisherige Datei unberührt."""
    target = Path(path)
    tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        yield tmp
        try:
            os.replace(tmp, target)
        except PermissionError as exc:
            raise PermissionError(
                f"{target.name} lässt sich nicht überschreiben. "
                "Ist die Datei noch in einem anderen Programm geöffnet?"
            ) from exc
    except OSError as exc:
        if exc.filename != str(tmp):
            raise
        # Der Anwender kennt nur Ordner und Zielnamen, nicht die Zwischendatei.
        if not target.parent.is_dir():
            raise FileNotFoundError(f"Den Ordner „{target.parent}“ gibt es nicht.") from exc
        if isinstance(exc, PermissionError):
            raise PermissionError(
                f"Im Ordner „{target.parent}“ darf nicht geschrieben werden."
            ) from exc
        exc.filename = str(target)
        raise
    finally:
        tmp.unlink(missing_ok=True)


def atomic_write_text(path: str | Path, text: str) -> None:
    """Schreibt `text` (UTF-8) so, dass `path` nie halb geschrieben zurückbleibt.

    Erst in eine temporäre Datei im **selben** Ordner (sonst ist `os.replace`
    kein atomarer Umbenenner), `fsync`, dann ersetzen. Fällt mittendrin der
    Strom aus, liegt am Ziel entweder die alte oder die neue Fassung.
    """
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_bytes(path: str | Path, data: bytes) -> None:
    """Wie `atomic_write_text`, für fertige Bytes."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        try:  # Rechte der bisherigen Datei übernehmen (mkstemp legt 0600 an)
            os.chmod(tmp, path.stat().st_mode & 0o777)
        except OSError:
            pass
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def describe_os_error(exc: OSError) -> str:
    """Dateifehler in Worten statt „[Errno 2] No such file or directory: …"."""
    name = f"„{exc.filename}“" if exc.filename else "Die Datei"
    if exc.errno is None:  # eigene, schon deutsche Meldung (siehe `staged_output`)
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return f"{name} gibt es nicht."
    if isinstance(exc, IsADirectoryError):
        return f"{name} ist ein Ordner."
    if isinstance(exc, PermissionError):
        return f"{name}: keine Zugriffsrechte."
    if exc.errno == errno.ENOSPC:
        return "Der Datenträger ist voll."
    return str(exc)

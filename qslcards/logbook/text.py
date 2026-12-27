"""Logdateien einlesen: Bytes -> Text, mit dem richtigen Zeichensatz.

Viele Windows-Logger schreiben Windows-1252 statt UTF-8. Mit
`errors="replace"` gelesen, gingen die Umlaute verloren, und weil das
Ersatzzeichen drei Bytes lang ist, passten auch die ADIF-Längen nicht mehr.
"""

from __future__ import annotations

import codecs
from pathlib import Path

_REPLACEMENT = "\ufffd"


def decode_log(data: bytes) -> tuple[str, str]:
    """(Text, Zeichensatz, in dem die ADIF-Feldlängen zu zählen sind)."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace"), "utf-8"
    data = data.removeprefix(codecs.BOM_UTF8)
    text = data.decode("utf-8", errors="replace")
    broken = text.count(_REPLACEMENT)
    # Überwiegen gültige Umlaute, ist es UTF-8 mit einzelnen kaputten Stellen
    # (z. B. mitten im Zeichen gekürzte Bemerkung), sonst Windows-1252.
    valid = sum(1 for char in text if char > "\x7f") - broken
    if broken <= valid:
        return text, "utf-8"
    return data.decode("cp1252", errors="replace"), "cp1252"


def read_log(path: str | Path) -> tuple[str, str]:
    """Liest eine Logdatei, siehe `decode_log`. Wirft `OSError`."""
    return decode_log(Path(path).read_bytes())

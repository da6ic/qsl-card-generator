"""ADIF-Tokenizer und Record-Parser.

Algorithmus siehe docs/SPECIFICATION.md §4. ADIF ist byteorientiert: die Länge
im Feld-Specifier `<NAME:LÄNGE[:TYP]>` zählt Bytes des Werts. Daher wird
auf Byte-Ebene tokenisiert und der Wert anschließend dekodiert.
"""

from __future__ import annotations

from pathlib import Path

from .models import QSO
from .text import read_log


def parse_file(path: str | Path) -> list[QSO]:
    """Liest eine ADIF-Datei und liefert die enthaltenen QSOs."""
    return parse_text(*read_log(path))


def parse_text(text: str, encoding: str = "utf-8") -> list[QSO]:
    """Parst ADIF-Text und liefert die enthaltenen QSOs. `encoding` ist der
    Zeichensatz der Datei: in ihm zählen die Feldlängen."""
    records = _tokenize(text, encoding)
    qsos: list[QSO] = []
    for record in records:
        qso = _record_to_qso(record)
        if qso is not None:
            qsos.append(qso)
    return qsos


def _tokenize(text: str, encoding: str = "utf-8") -> list[dict[str, str]]:
    """Zerlegt den ADIF-Text in Roh-Records (Dicts mit kleingeschriebenen Keys).

    Header-Felder vor `<EOH>` werden verworfen. Ein fehlendes letztes `<EOR>`
    wird toleriert.
    """
    data = text.encode(encoding, errors="replace")
    n = len(data)
    cursor = 0

    records: list[dict[str, str]] = []
    current: dict[str, str] = {}

    while cursor < n:
        start = data.find(b"<", cursor)
        if start == -1:
            break  # kein Tag mehr -> Rest ist loser Text, verwerfen

        end = data.find(b">", start + 1)
        if end == -1:
            break  # unvollständiges Tag am Ende

        tag = data[start + 1 : end].decode(encoding, errors="replace")
        parts = tag.split(":")
        name = parts[0].strip().lower()

        cursor = end + 1  # hinter das '>'

        if name == "eor":
            if current:
                records.append(current)
                current = {}
            continue
        if name == "eoh":
            current = {}  # alles vor <EOH> ist Header -> verwerfen
            continue
        if not name:
            continue

        length = 0
        if len(parts) >= 2:
            try:
                # Nie negativ: der Cursor spränge zurück und das Einlesen
                # liefe endlos (`<X:-9>` fror das Programm ein).
                length = max(0, int(parts[1].strip()))
            except ValueError:
                length = 0

        raw_value = data[cursor : cursor + length]
        # Robustheit gegen zu groß angegebene Feldlängen: Manche Logger (z.B.
        # HAMRS) zählen kurze Werte falsch und schließen Zeilenumbruch bzw. den
        # Beginn des nächsten Tags mit ein (etwa `<RST_SENT:3>0` für den Wert
        # "0"). Ein `<` innerhalb des gelesenen Werts markiert den Start des
        # nächsten Feld-Specifiers -> Wert dort abschneiden und den Cursor dorthin
        # zurücksetzen, damit das folgende Tag nicht verschluckt wird.
        lt = raw_value.find(b"<")
        if lt != -1:
            value = raw_value[:lt].decode(encoding, errors="replace")
            cursor += lt
        else:
            value = raw_value.decode(encoding, errors="replace")
            cursor += length
        # Abschließenden Leerraum abschneiden — die einzige bewusste Abweichung
        # von „die Länge ist maßgeblich". Dieselben Logger, die Längen zu groß
        # angeben, zählen auch den Zeilenumbruch mit: HAMRS schreibt für den Wert
        # „+9" ein `<RST_SENT:3>+9\n`. Das sind formal korrekte drei Bytes, der
        # Umbruch steht also **nicht** im Wiederherstellungszweig oben, sondern im
        # Normalfall — und landete bisher in `qso.rst_sent` und in `raw`. Auf der
        # Karte fiel das nicht auf (`builder._make_row` macht `.strip()`), im
        # Datenmodell schon. Führender Leerraum bleibt unangetastet: er kann nur
        # im Wert stehen, direkt hinter dem `>` beginnt dieser ja.
        current[name] = value.rstrip()

    if current:  # fehlendes letztes <EOR>
        records.append(current)

    return records


def _record_to_qso(record: dict[str, str]) -> QSO | None:
    """Bildet einen Roh-Record auf ein QSO ab. Records ohne `call` -> None.

    Das Rufzeichen wird großgeschrieben — wie in `cabrillo._to_qso`, damit beide
    Formate dasselbe liefern. Rufzeichen sind fachlich Großbuchstaben; ohne die
    Normalisierung stünde die Kleinschreibung auf der Karte, und „dl2sct" wäre
    im Modus „pro Station" eine *andere* Station als „DL2SCT" (der Lookup
    normalisiert längst, die Gruppierung tat es nicht). Der Rohwert bleibt in
    `raw` erhalten.
    """
    call = record.get("call", "").strip().upper()
    if not call:
        return None

    return QSO(
        call=call,
        qso_date=record.get("qso_date", ""),
        time_on=record.get("time_on", ""),
        band=record.get("band"),
        freq=record.get("freq"),
        mode=record.get("mode"),
        rst_sent=record.get("rst_sent"),
        rst_rcvd=record.get("rst_rcvd"),
        # Rohwert; rein informativ. Die Versandart (Via) kommt aus dem Lookup,
        # nicht aus dem Log (siehe docs/SPECIFICATION.md §6).
        qsl_sent_via=(record.get("qsl_sent_via") or "").strip() or None,
        qsl_via=record.get("qsl_via"),
        name=record.get("name"),
        gridsquare=record.get("gridsquare"),
        qth=record.get("qth"),
        country=record.get("country"),
        dxcc=(record.get("dxcc") or "").strip() or None,
        raw=dict(record),
    )

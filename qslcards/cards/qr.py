"""Text des DARC-QR-Codes einer Karte.

Das Format folgt DM2PF/QSL_QR_Label (https://github.com/DM2PF/QSL_QR_Label),
das nach eigener Angabe die QR-Spezifikation der DARC-QSL-Vermittlung umsetzt.
Nachgebaut, nicht übernommen (das Repository hat keine Lizenz). Aufbau:

    From: DL1ABC Via: DL9MGR To: DK2XYZ
    Date: 18.10.26 Time: 14:05 Band: 20m Mode: SSB RST: 59 QSL: PSE
    …je QSO eine Zeile

`Via:` entfällt ohne Manager. `QSL:` kommt aus der globalen PSE/TNX-Markierung
(`TNX` bzw. `PSE`, sonst `-|-`). Das Band wird aus der Frequenz der Kartenzeile
bestimmt; liegt sie in keinem Amateurfunkband, bleibt das Feld leer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from qslcards.logbook.cabrillo import BAND_EDGES

if TYPE_CHECKING:
    from .models import Card

# (untere Kante, obere Kante in MHz, ADIF-Bandname): dieselbe Tabelle wie beim
# Cabrillo-Import, dazu die Bänder unter 1,8 MHz.
_BANDS: tuple[tuple[float, float, str], ...] = (
    (0.1357, 0.1378, "2190m"),
    (0.472, 0.479, "630m"),
    *BAND_EDGES,
)

_QSL_TEXTS = {"tnx": "TNX", "pse": "PSE"}


def band_of(freq_mhz: str | None) -> str:
    """Bandname (`"20m"`) zu einer Frequenz in MHz; leer, wenn unbekannt."""
    try:
        freq = float((freq_mhz or "").replace(",", "."))
    except ValueError:
        return ""
    return next((band for low, high, band in _BANDS if low <= freq <= high), "")


def qr_text(card: Card, own_call: str) -> str:
    """Der komplette QR-Text der Karte (eine Kopfzeile, dann je QSO eine Zeile)."""
    head = f"From: {own_call.strip().upper()} "
    if card.via_text:
        head += f"Via: {card.via_text} "
    head += f"To: {card.recipient_call}"
    qsl = _QSL_TEXTS.get(card.qsl_mark, "-|-")
    lines = [head]
    for row in card.rows:
        lines.append(
            f"Date: {row.date_d}.{row.date_m}.{row.date_y[-2:]} Time: {row.utc} "
            f"Band: {band_of(row.freq_mhz)} Mode: {row.mode} "
            f"RST: {(row.rst_sent or '').strip()} QSL: {qsl}"
        )
    return "\n".join(lines)

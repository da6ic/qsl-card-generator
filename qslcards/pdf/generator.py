"""Orchestriert die Gesamt-PDF aller Karten (docs/SPECIFICATION.md §7).

Zwei Druckmodi (config.generation.print_mode):

- ``"duplex"``: **eine** PDF, pro Karte zuerst Vorderseite (Frontbild), dann
  Rückseite, mit `showPage()` dazwischen. So ergibt sich Seite 1=Front(Karte1),
  2=Back(Karte1), 3=Front(Karte2), … — passend für Duplexdruck (lange Kante).
- ``"separate"``: **zwei** PDFs für Drucker ohne beidseitigen Druck – eine mit
  allen Vorderseiten (`…_vorderseiten.pdf`), eine mit allen Rückseiten
  (`…_rueckseiten.pdf`). Erst die Vorderseiten drucken, das Papier umgedreht neu
  einlegen, dann die Rückseiten drucken. Weil projektbedingt **ein** Frontbild
  für alle Karten gilt, sind alle Vorderseiten identisch; die Blattzuordnung ist
  daher egal (keine Umkehrung der Rückseiten-Reihenfolge nötig).

Quer dazu steht der **Bogenmodus** (config.generation.sheet_mode): mit
``"a4_4up"`` liegen vier Karten auf einem A4-Bogen (quer) statt einer je A6-Seite.
Beide Druckmodi funktionieren damit unverändert — nur trägt eine „Seite" dann
bis zu vier Karten. Die Aufteilung selbst steht in `layout_sheet.py`.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from reportlab.pdfgen import canvas

from qslcards.cards.builder import effective_via, regroup_card_by_remarks
from qslcards.fileio import staged_output
from qslcards.lookup import active_via_priority

from .layout_back import draw_back
from .layout_front import draw_front, upright_image
from .layout_sheet import chunk_pages, draw_page, page_size

if TYPE_CHECKING:
    from qslcards.cards.models import Card
    from qslcards.config import AppConfig

logger = logging.getLogger(__name__)

# progress_cb(done, total): wird nach jeder fertigen Karte aufgerufen.
ProgressCb = Callable[[int, int], None]


def generate(
    cards: list[Card],
    config: AppConfig,
    front_image_path: str | Path,
    output_path: str | Path,
    progress_cb: ProgressCb | None = None,
    warn_cb: Callable[[str], None] | None = None,
) -> list[Path]:
    """Erzeugt die PDF(s) je nach Druckmodus und optional den Adress-Export.

    Scheitert nur der Adress-Export, bleibt die PDF gültig; `warn_cb(meldung)`
    sagt es dem Aufrufer.

    Liefert die Liste der erzeugten PDF-Pfade zurück (eine im Duplex-, zwei im
    getrennten Modus), damit der Aufrufer sie z. B. öffnen kann.
    """
    # Sicherstellen (pro Karte): keine Karte bekommt mehr Zeilen, als je nach
    # Remarks-Zustand Platz haben — sonst Aufteilung in Folge-Karten. So kann der
    # Grenzfall „viele Zeilen + Remarks" gar nicht in die PDF gelangen, egal wie
    # die Remarks auf die Karte kamen (global, Vorschau, direkte API).
    cards = [part for card in cards for part in regroup_card_by_remarks(card)]

    separate = config.generation.print_mode == "separate"
    build = _generate_separate if separate else _generate_duplex
    with upright_image(front_image_path) as front:
        outputs = build(cards, config, front, output_path, progress_cb)

    # Optionaler Adress-/Label-Export (nur wenn aktiviert). Fehler dabei dürfen
    # die bereits erzeugte PDF nicht entwerten -> defensiv, aber schlicht. An den
    # Basis-Ausgabepfad gekoppelt (unabhängig vom Druckmodus).
    if config.lookup.address_export:
        gen = config.generation
        active = active_via_priority(gen.via_priority, gen.via_cut)
        try:
            _export_addresses(cards, output_path, active)
        except OSError as exc:
            # Die PDF ist zu diesem Zeitpunkt fertig geschrieben. Scheitert
            # danach nur die CSV (Schreibrechte, Datei im Tabellenprogramm
            # geöffnet), darf das nicht als „PDF-Erzeugung fehlgeschlagen"
            # beim Anwender ankommen — loggen und weitermachen.
            logger.warning("Adress-/Label-Export fehlgeschlagen: %s", exc)
            if warn_cb is not None:
                warn_cb(f"Die Adressliste (CSV) konnte nicht gespeichert werden:\n{exc}")

    return outputs


def _draw_front_page(
    c: canvas.Canvas,
    config: AppConfig,
    page: list[Card],
    front_image_path: str | Path,
) -> None:
    """Eine Vorderseiten-Seite: ohne Bogenmodus eine A6-Seite, sonst ein A4-Bogen
    mit bis zu vier (identischen) Frontbildern.

    Schnittlinien stehen bewusst **nur** auf den Rückseiten: das Frontbild füllt
    seine Zelle randlos, ein Strich darüber bliebe bei einem leicht schiefen
    Schnitt am Bildrand sichtbar (die Rückseite hat dort ihren 3-mm-Weißrand).
    """
    draw_page(c, config, page, lambda _card: draw_front(c, str(front_image_path), config))
    c.showPage()


def _draw_back_page(c: canvas.Canvas, config: AppConfig, page: list[Card]) -> None:
    """Eine Rückseiten-Seite (im Bogenmodus samt Schnitt-Hilfslinien)."""
    draw_page(c, config, page, lambda card: draw_back(c, card, config), cut_guides=True)
    c.showPage()


def _generate_duplex(
    cards: list[Card],
    config: AppConfig,
    front_image_path: str | Path,
    output_path: str | Path,
    progress_cb: ProgressCb | None,
) -> list[Path]:
    """Eine PDF, abwechselnd Vorder- und Rückseite (Duplexdruck).

    Im Bogenmodus wird abwechselnd ein Bogen mit vier Vorderseiten und ein Bogen
    mit den zugehörigen vier Rückseiten geschrieben.
    """
    total = len(cards)
    done = 0
    with staged_output(output_path) as tmp:
        c = canvas.Canvas(str(tmp), pagesize=page_size(config))
        for page in chunk_pages(cards, config):
            _draw_front_page(c, config, page, front_image_path)
            _draw_back_page(c, config, page)
            done += len(page)
            if progress_cb is not None:
                progress_cb(done, total)
        c.save()
    return [Path(output_path)]


def _generate_separate(
    cards: list[Card],
    config: AppConfig,
    front_image_path: str | Path,
    output_path: str | Path,
    progress_cb: ProgressCb | None,
) -> list[Path]:
    """Zwei PDFs: erst alle Vorderseiten, dann alle Rückseiten (einfache Drucker).

    Fortschritt über beide Durchläufe (total = 2 × Kartenzahl).
    """
    out = Path(output_path)
    front_path = out.with_name(f"{out.stem}_vorderseiten{out.suffix}")
    back_path = out.with_name(f"{out.stem}_rueckseiten{out.suffix}")
    pages = chunk_pages(cards, config)
    total = 2 * len(cards)
    done = 0

    # Ineinander: ersetzt wird erst, wenn beide Dateien fertig sind.
    with staged_output(front_path) as front_tmp, staged_output(back_path) as back_tmp:
        cf = canvas.Canvas(str(front_tmp), pagesize=page_size(config))
        for page in pages:
            _draw_front_page(cf, config, page, front_image_path)
            done += len(page)
            if progress_cb is not None:
                progress_cb(done, total)
        cf.save()

        cb = canvas.Canvas(str(back_tmp), pagesize=page_size(config))
        for page in pages:
            _draw_back_page(cb, config, page)
            done += len(page)
            if progress_cb is not None:
                progress_cb(done, total)
        cb.save()

    return [front_path, back_path]


def _export_addresses(
    cards: list[Card], output_path: str | Path, active_priority: list[str]
) -> Path:
    """Schreibt eine simple CSV mit den Empfängeradressen der **gedruckten**
    Karten (dedupliziert pro Rufzeichen).

    Bewusst nicht „alle nachgeschlagenen Stationen": `cards` ist dieselbe Liste,
    aus der gerade die PDF entstanden ist — die CSV liefert also die Etiketten zu
    genau diesem Stapel. Genutzt werden die per Lookup gefüllten
    `card.recipient`-Daten; Stationen ohne jegliche Adressdaten werden
    übersprungen. Die Datei liegt neben der PDF.
    """
    out = Path(output_path)
    export_path = out.with_name(f"{out.stem}_addresses.csv")

    with open(export_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["call", "name", "street", "zip", "city", "country", "via"])
        seen: set[str] = set()
        for card in cards:
            call = card.recipient_call
            if call in seen:
                continue
            r = card.recipient
            fields = [
                getattr(r, "name", "") or "",
                getattr(r, "street", "") or "",
                getattr(r, "zip", "") or "",
                getattr(r, "city", "") or "",
                getattr(r, "country", "") or "",
            ]
            if not any(fields):  # keine Adressdaten -> nicht exportieren
                continue
            seen.add(call)
            via = effective_via(card, active_priority) or ""
            writer.writerow([call, *fields, via])
    return export_path

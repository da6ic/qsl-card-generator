"""Dateien per Drag & Drop annehmen (Paket `tkinterdnd2`).

Tk selbst kennt kein Ablegen aus dem Dateimanager; `tkinterdnd2` bringt die
Tcl-Erweiterung tkdnd für alle drei Plattformen mit (Tk 8.6 und 9). Lässt sie
sich nicht laden, läuft das Programm ohne Drag & Drop weiter — „Bild wählen…"
gibt es immer.
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable

logger = logging.getLogger(__name__)


def accept_files(widget: tk.Misc, on_drop: Callable[[list[str]], None]) -> bool:
    """Nimmt auf `widget` (samt Inhalt) abgelegte Dateien an; False = geht hier nicht."""
    try:
        from tkinterdnd2 import COPY, DND_FILES, TkinterDnD

        TkinterDnD.require(widget.winfo_toplevel())
        widget.drop_target_register(DND_FILES)  # type: ignore[attr-defined]

        def dropped(event) -> str:
            paths = [str(p) for p in widget.tk.splitlist(event.data)]
            # Erst dem Dateimanager antworten: er wartet, bis das Ablegen fertig ist.
            widget.after_idle(on_drop, paths)
            return COPY

        widget.dnd_bind("<<Drop>>", dropped)  # type: ignore[attr-defined]
    except (ImportError, RuntimeError, tk.TclError) as exc:
        logger.warning("Drag & Drop nicht verfügbar: %s", exc)
        return False
    return True

"""Vertikal scrollbarer Seitenbereich des Assistenten.

Aus `gui/app.py` herausgelöst (Bewertung 3.1). Neu: `set_fill` — Seiten mit
eigenem Scrollbereich (Vorschau) füllen das Fenster, der Außen-Scroll ruht.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .scrolling import bind_wheel, wheel_step

SEE_MARGIN = 12  # Luft um ein per Tab angesprungenes Feld (px)


class ScrollableFrame:
    """Vertikal scrollbarer Container (Canvas + inneres Frame + Scrollbar).

    Bei kleinem Fenster kann so der gesamte Inhalt gescrollt werden, nichts wird
    abgeschnitten. `inner` ist das Elternelement für die eigentlichen Abschnitte.
    """

    def __init__(self, parent: tk.Misc) -> None:
        self.outer = ttk.Frame(parent)
        self.canvas = tk.Canvas(self.outer, highlightthickness=0)
        self.vscroll = ttk.Scrollbar(self.outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vscroll.set)
        self.vscroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.inner = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.fill = False
        self.overflow = False  # füllende Seite passt nicht ins Fenster
        self._height = 1
        self._refit_id: str | None = None
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        # Mausrad überall im Fenster (bind_all) -> Seite scrollen. Welche
        # Ereignisse die Plattform dafür liefert, entscheidet `bind_wheel`.
        bind_wheel(self.canvas, self._on_mousewheel, everywhere=True)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._refit_later()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        # Inneres Frame auf Canvas-Breite ziehen (horizontal füllen).
        self.canvas.itemconfigure(self._window, width=event.width)
        self._height = event.height
        if self.fill:
            # Nur die Höhe sofort; ob gescrollt werden muss, steht erst fest, wenn
            # der Inhalt umgebrochen ist (sonst blitzt der Balken kurz auf).
            need = self.inner.winfo_reqheight() if self.overflow else 1
            self.canvas.itemconfigure(self._window, height=max(1, self._height, need))
        self._refit_later()

    def _refit_later(self) -> None:
        """Prüfen, sobald der Inhalt fertig umgebrochen ist."""
        if self.fill and self._refit_id is None:
            self._refit_id = self.canvas.after(30, self._refit)

    def _refit(self) -> None:
        """Füllende Seite: Fensterhöhe, aber nie weniger, als der Inhalt braucht —
        in einem niedrigen Fenster scrollt dann doch die Seite."""
        if self._refit_id is not None:
            self.canvas.after_cancel(self._refit_id)
            self._refit_id = None
        if not self.fill:
            return
        need = self.inner.winfo_reqheight()
        self.canvas.itemconfigure(self._window, height=max(1, self._height, need))
        self.overflow = need > self._height
        if self.overflow and not self.vscroll.winfo_manager():
            self.vscroll.pack(side="right", fill="y", before=self.canvas)
        elif not self.overflow and self.vscroll.winfo_manager():
            self.vscroll.pack_forget()
            self.canvas.yview_moveto(0.0)

    def see(self, widget: tk.Misc | None) -> None:
        """Seite so weit scrollen, dass `widget` ganz zu sehen ist (Tab-Taste)."""
        if widget is None or not str(widget).startswith(f"{self.inner}."):
            return
        total = self.inner.winfo_height()
        top = widget.winfo_rooty() - self.inner.winfo_rooty()
        bottom = top + widget.winfo_height()
        first = self.canvas.canvasy(0)
        if top < first:
            self.canvas.yview_moveto(max(0, top - SEE_MARGIN) / total)
        elif bottom > first + self.canvas.winfo_height():
            offset = bottom + SEE_MARGIN - self.canvas.winfo_height()
            self.canvas.yview_moveto(offset / total)

    def set_fill(self, fill: bool) -> None:
        """Seite auf genau Fensterhöhe ziehen und den Außen-Scroll abschalten.

        Für Seiten mit eigenem Scrollbereich (Vorschautabelle): zwei
        verschachtelte Scrollbalken ließen sich mit dem Mausrad schlecht
        bedienen (Bewertung 2.5).
        """
        if fill == self.fill:
            return
        self.fill = fill
        if fill:
            self.canvas.yview_moveto(0.0)
            self.canvas.itemconfigure(self._window, height=max(1, self._height))
            self.vscroll.pack_forget()
            self._refit_later()
        else:
            self.overflow = False
            self.canvas.itemconfigure(self._window, height=0)  # 0 = natürliche Höhe
            if not self.vscroll.winfo_manager():
                self.vscroll.pack(side="right", fill="y", before=self.canvas)

    def _on_mousewheel(self, event: tk.Event) -> None:
        """Mausrad/Trackpad -> Seite scrollen (Schrittweite siehe `scrolling`)."""
        if self.fill and not self.overflow:
            return
        step = wheel_step(event)
        if step:
            self.canvas.yview_scroll(step, "units")

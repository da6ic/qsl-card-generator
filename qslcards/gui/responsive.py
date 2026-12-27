"""Bausteine, mit denen sich die Oberfläche an die Fensterbreite anpasst.

Regel für die ganze GUI: **kein Text und kein Bedienelement darf abgeschnitten
werden**, nur weil das Fenster kleiner ist. Tk bricht von sich aus nichts um —
was nicht passt, fällt rechts aus dem Fenster. Deshalb:

* `wrap_label`        Text bricht auf die Breite um, die er bekommt
* `wrap_button_text`  dasselbe für Häkchen/Radioknöpfe (ttk kann es dort nicht)
* `Flow`              Elemente nebeneinander; was nicht passt, rutscht darunter
* `Columns`           zwei Blöcke nebeneinander, bei Platzmangel untereinander

Alle entscheiden nur nach der **Breite** und ändern nur die **Höhe** — sonst
schaukelten sich zwei Bausteine gegenseitig auf.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Sequence
from tkinter import font as tkfont
from tkinter import ttk

from .theme import GAP_COL, GAP_ROW

# Platz für das Kästchen samt Abstand neben dem Text eines Häkchens.
INDICATOR_WIDTH = 30
# Innenrand eines Labels: `wraplength` zählt nur den Text, nicht diesen Rand.
LABEL_INSET = 6


def wrap_label(label: ttk.Label) -> ttk.Label:
    """Bricht den Text auf die zugewiesene Breite um. Das Label muss seine Zelle
    füllen (`sticky="we"` bzw. `fill="x"`).

    `width=1`: das Label selbst fordert keine Breite an, sonst drückte ein langer
    Text den ganzen Abschnitt auseinander.
    """
    label.configure(width=1)

    def on_configure(event: tk.Event) -> None:
        limit = max(1, event.width - LABEL_INSET)
        if event.width > 1 and str(label.cget("wraplength")) != str(limit):
            label.configure(wraplength=limit)

    label.bind("<Configure>", on_configure, add="+")
    return label


def break_lines(text: str, max_width: int, measure) -> str:
    """Setzt Zeilenumbrüche zwischen Wörter, sodass jede Zeile passt."""
    lines: list[str] = []
    for word in text.split():
        if lines and measure(f"{lines[-1]} {word}") <= max_width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return "\n".join(lines)


def wrap_button_text(button: ttk.Checkbutton, container: tk.Misc, padding: int) -> None:
    """Bricht die Beschriftung eines Häkchens auf die Breite von `container` um."""
    text = str(button.cget("text"))
    font = tkfont.nametofont("TkDefaultFont")

    def on_configure(event: tk.Event) -> None:
        wrapped = break_lines(text, event.width - padding - INDICATOR_WIDTH, font.measure)
        if str(button.cget("text")) != wrapped:
            button.configure(text=wrapped)

    container.bind("<Configure>", on_configure, add="+")


class Flow:
    """Reiht `left` und (rechtsbündig) `right` in einer Zeile auf. Reicht die
    Breite nicht, fließen alle der Reihe nach in weitere Zeilen.

    `frame` gehört dem Flow allein: er platziert die Kinder und setzt die Höhe.
    """

    def __init__(
        self,
        frame: ttk.Frame,
        left: Sequence[tk.Misc],
        right: Sequence[tk.Misc] = (),
        gap: int = GAP_COL,
    ) -> None:
        self.frame = frame
        self.left = list(left)
        self.right = list(right)
        self.gap = gap
        self.rows = 1
        frame.bind("<Configure>", lambda _e: self.layout(), add="+")
        for child in (*self.left, *self.right):
            # Anderer Text -> andere Größe -> neu verteilen.
            child.bind("<Configure>", lambda _e: self.layout(), add="+")
        self._request()

    def _request(self) -> None:
        children = [*self.left, *self.right]
        self.frame.configure(
            width=max(c.winfo_reqwidth() for c in children if not isinstance(c, ttk.Label)),
            height=max(c.winfo_reqheight() for c in children),
        )

    def layout(self) -> None:
        width = self.frame.winfo_width()
        if width <= 1:
            return
        children = [*self.left, *self.right]
        for child in children:
            if isinstance(child, ttk.Label):
                child.configure(wraplength=max(1, width - LABEL_INSET))
        sizes = {c: (c.winfo_reqwidth(), c.winfo_reqheight()) for c in children}
        total = sum(w for w, _h in sizes.values()) + self.gap * (len(children) - 1)

        lines: list[list[tk.Misc]] = [[]]
        used = 0
        for child in children:
            w = sizes[child][0]
            if lines[-1] and used + self.gap + w > width:
                lines.append([])
                used = 0
            used += w + (self.gap if lines[-1] else 0)
            lines[-1].append(child)

        y = 0
        for line in lines:
            height = max(sizes[c][1] for c in line)
            x = 0
            for child in line:
                if total <= width and self.right and child is self.right[0]:
                    x = width - sum(sizes[c][0] + self.gap for c in self.right) + self.gap
                w, h = sizes[child]
                child.place(x=x, y=y + (height - h) // 2)
                x += w + self.gap
            y += height + GAP_ROW
        self.rows = len(lines)
        self.frame.configure(height=y - GAP_ROW)


class Columns:
    """Zwei Blöcke nebeneinander — oder untereinander, sobald sie nicht mehr
    beide in ihrer angeforderten Breite Platz haben."""

    def __init__(
        self,
        container: tk.Misc,
        left: tk.Misc,
        right: tk.Misc,
        *,
        gap: int,
        padding: int = 0,
        weights: tuple[int, int] = (1, 1),
        sticky: str = "nsew",
    ) -> None:
        self.container = container
        self.left = left
        self.right = right
        self.gap = gap
        self.padding = padding
        self.weights = weights
        self.sticky = sticky
        self.stacked: bool | None = None
        self._arrange(False)
        for widget in (container, left, right):
            widget.bind("<Configure>", lambda _e: self.layout(), add="+")

    def layout(self) -> None:
        width = self.container.winfo_width() - self.padding
        if width > 1:
            need = self.left.winfo_reqwidth() + self.gap + self.right.winfo_reqwidth()
            self._arrange(need > width)

    def _arrange(self, stacked: bool) -> None:
        if stacked == self.stacked:
            return
        self.stacked = stacked
        # Untereinander füllt jeder Block die ganze Breite.
        sticky = "we" if stacked else self.sticky
        self.left.grid(row=0, column=0, sticky=sticky)
        self.right.grid(
            row=1 if stacked else 0,
            column=0 if stacked else 1,
            sticky=sticky,
            padx=(0 if stacked else self.gap, 0),
            pady=(self.gap if stacked else 0, 0),
        )
        self.container.columnconfigure(0, weight=1 if stacked else self.weights[0])
        self.container.columnconfigure(1, weight=0 if stacked else self.weights[1])


def fit_to_screen(window: tk.Misc, width: int, height: int) -> str:
    """Startgröße, die auch auf einem kleinen Bildschirm ganz zu sehen ist (mit
    etwas Luft für Fensterrahmen und Taskleiste)."""
    return (
        f"{min(width, window.winfo_screenwidth() - 40)}"
        f"x{min(height, window.winfo_screenheight() - 100)}"
    )

"""Die Oberfläche passt sich jeder Fenstergröße an: nichts wird abgeschnitten.

Geprüft wird das echte Fenster: jedes sichtbare Element muss ganz in seinem
Elternelement liegen und so groß sein, wie sein Inhalt es verlangt.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import pytest
from test_gui import _load, app  # noqa: F401

from qslcards.gui import app as appmod
from qslcards.gui.responsive import break_lines

SIZES = [appmod.WINDOW_MIN, (560, 420), (720, 480), (860, 600), (1000, 780), (1250, 850)]
LONG_PATH = "/home/anwender/Dokumente/Amateurfunk/Logbuecher/2026/" + "sehr_langer_name" * 6


def _settle(window: tk.Misc) -> None:
    for _ in range(3):
        window.update()
        window.after(35)
    window.update()


def _descendants(widget: tk.Misc):
    for child in widget.winfo_children():
        if not isinstance(child, tk.Toplevel | tk.Menu):
            yield child
            yield from _descendants(child)


def clipped(window: tk.Misc) -> list[str]:
    """Alle sichtbaren Elemente, die nicht ganz zu sehen sind."""
    problems = []
    for widget in _descendants(window):
        if not widget.winfo_ismapped() or widget.winfo_class() == "Treeview":
            continue
        parent = widget.master
        if isinstance(parent, ttk.Treeview):
            continue  # Symbole in der Tabelle, sie scrollen mit
        name = f"{widget.winfo_class()} {widget}"
        if "text" in widget.keys():
            name += f" {str(widget.cget('text'))[:30]!r}"
        right = widget.winfo_x() + widget.winfo_width()
        bottom = widget.winfo_y() + widget.winfo_height()
        if right > parent.winfo_width() + 1:
            problems.append(f"{name}: rechts abgeschnitten {right}>{parent.winfo_width()}")
        # Die Seite selbst ist höher als ihr Canvas: dafür ist der Scrollbalken da.
        if not isinstance(parent, tk.Canvas) and bottom > parent.winfo_height() + 1:
            problems.append(f"{name}: unten abgeschnitten {bottom}>{parent.winfo_height()}")
        if isinstance(widget, ttk.Entry) and not isinstance(widget, ttk.Combobox | ttk.Spinbox):
            if widget.winfo_width() < 60:
                problems.append(f"{name}: Feld zu schmal {widget.winfo_width()}")
        elif isinstance(widget, ttk.Button | ttk.Checkbutton | ttk.Radiobutton | ttk.Spinbox):
            if widget.winfo_width() < widget.winfo_reqwidth():
                problems.append(f"{name}: zu schmal")
        elif isinstance(widget, ttk.Combobox) and widget.winfo_width() < 120:
            problems.append(f"{name}: Auswahl zu schmal {widget.winfo_width()}")
        elif isinstance(widget, ttk.Label):
            if int(str(widget.cget("width") or 0)) != 1:
                if widget.winfo_width() < widget.winfo_reqwidth():
                    problems.append(f"{name}: Text zu breit")
            elif int(str(widget.cget("wraplength") or 0)) > widget.winfo_width() - 4:
                problems.append(f"{name}: nicht umgebrochen")
            if widget.winfo_height() < widget.winfo_reqheight():
                problems.append(f"{name}: Text zu hoch")
    return problems


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
def test_nothing_is_cut_off(app, tmp_path, size):  # noqa: F811
    _load(app, tmp_path)
    app.geometry(f"{size[0]}x{size[1]}")
    app.printmode_section.advanced.set(True)
    app.printmode_section.update_advanced_visibility()
    app.wavelog_section.set_warning("Achtung: Diese Instanz meldet den Versandstatus nicht. " * 4)
    app.wavelog_mark_section.show_summary(1, ["QSO 1: Wavelog nicht erreichbar. " * 4])
    app.mostwanted_section.set_status("Abruf fehlgeschlagen, alte Liste gilt weiter: GDXF 2025")
    app.preview.set_status("Schlage Stationen nach… 120/3500, noch ca. 14 Minuten")
    app.file_section.count_var.set(f"341 QSOs geladen aus {LONG_PATH}")
    app.status.set(f"Fehler: {LONG_PATH}", "error")
    app.status.set_info("341 QSOs · cqww26.adi")
    problems = {}
    for kind in ("file", "wavelog"):
        app.source_section.kind.set(kind)
        for step in range(6):
            app.wizard.go(step, check=False)
            app.wizard.show_problem("Pflichtfelder fehlen: Rufzeichen, Name, Locator, DOK, CQ-Zone")
            _settle(app)
            if found := clipped(app):
                problems[kind, step + 1] = found
    assert not problems


def test_layout_returns_to_side_by_side_when_enlarged(app):  # noqa: F811
    app.geometry("460x500")
    app.wizard.go(2, check=False)
    _settle(app)
    assert app.lookup_columns.stacked
    assert [tab.label.cget("text") for tab in app.wizard.tabs][1:3] == ["2", "3  Abfrage"]
    app.geometry("1000x780")
    _settle(app)
    assert not app.lookup_columns.stacked
    assert app.wizard.tabs[1].label.cget("text") == "2  Absender"


def test_low_window_keeps_the_preview_reachable(app, tmp_path):  # noqa: F811
    """Schritt 5 füllt sonst genau das Fenster; niedrig muss die Seite scrollen."""
    _load(app, tmp_path)
    app.wizard.go(4, check=False)
    app.geometry("1000x780")
    _settle(app)
    assert not app.body.vscroll.winfo_ismapped()
    app.geometry("700x380")
    _settle(app)
    assert app.body.vscroll.winfo_ismapped()
    assert app.preview.tree.winfo_height() >= app.preview.tree.winfo_reqheight()
    assert app.preview.hscroll.winfo_ismapped()
    app.geometry("1000x780")
    _settle(app)
    assert not app.body.vscroll.winfo_ismapped()
    assert not app.preview.hscroll.winfo_ismapped()


def test_tab_key_scrolls_the_field_into_view(app):  # noqa: F811
    app.geometry("500x400")
    app.wizard.go(1, check=False)
    _settle(app)
    entry = app.sender_section.entries["receiver"]
    app.body.see(entry)
    app.update()
    top = entry.winfo_rooty() - app.body.canvas.winfo_rooty()
    assert 0 <= top <= app.body.canvas.winfo_height() - entry.winfo_height()


def test_help_window_drops_the_chapter_list_when_narrow(app):  # noqa: F811
    app._show_help()
    window = app._help
    window.geometry("400x400")
    _settle(window)
    assert not window.sidebar.winfo_ismapped()
    window.geometry("880x640")
    _settle(window)
    assert window.sidebar.winfo_ismapped()


def test_break_lines():
    assert break_lines("aaa bbb ccc", 7, len) == "aaa bbb\nccc"
    assert break_lines("langeswort b", 4, len) == "langeswort\nb"


def test_scrollbar_only_when_there_is_something_to_scroll(app):  # noqa: F811
    app.geometry("1000x780")
    app.wizard.go(0, check=False)
    _settle(app)
    width = app.body.canvas.winfo_width()
    assert not app.body.vscroll.winfo_ismapped()
    app.geometry("1000x380")
    app.wizard.go(1, check=False)
    _settle(app)
    assert app.body.vscroll.winfo_ismapped()
    assert app.body.canvas.winfo_width() == width  # nichts springt zur Seite
    app.body.canvas.yview_moveto(1.0)
    app.geometry("1000x780")
    app.wizard.go(0, check=False)
    _settle(app)
    assert not app.body.vscroll.winfo_ismapped()
    assert app.body.canvas.canvasy(0) == 0


def test_missing_keyring_label_needs_no_extra_room(app):  # noqa: F811
    """Rechner ohne Schlüsselbund (CI): der Hinweis darf nicht breiter sein."""
    from tkinter import font

    from qslcards.gui.sections import KEYRING_LABEL, KEYRING_MISSING

    measure = font.nametofont("TkDefaultFont", root=app).measure
    assert measure(KEYRING_MISSING) <= measure(KEYRING_LABEL)

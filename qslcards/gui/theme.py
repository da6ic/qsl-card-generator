"""Farbthema der Oberfläche („Funk-Cyan", hell + dunkel, aus einer Grundfarbe abgeleitet).

Eine zentrale Stelle für **alle** Farben und Schriftgrößen der GUI — analog zu
`pdf/geometry.py` für die Karte. Kein Widget setzt Farben selbst; die Abschnitte
verwenden benannte ttk-Styles (`Accent.TButton`, `Section.TLabelframe`, …).

Warum `clam` statt `aqua`/`vista`: nur die von Tk mitgelieferten „klassischen"
Themes lassen sich vollständig einfärben. Damit sieht die App auf macOS,
Windows und Linux identisch aus (bewusst so abgestimmt).

Der Modus kommt aus der Config (`appearance.theme`): `system` (Default, folgt
dem Betriebssystem), `light` oder `dark`.
"""

from __future__ import annotations

import subprocess
import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk

from qslcards import paths

# Modi, die `appearance.theme` annehmen darf.
THEME_MODES = ("system", "light", "dark")
THEME_LABELS = {"system": "System", "light": "Hell", "dark": "Dunkel"}


@dataclass(frozen=True)
class Palette:
    """Alle Farben eines Modus. Namen beschreiben die Rolle, nicht den Farbton."""

    name: str  # "light" | "dark"
    bg: str  # Fensterhintergrund (hinter den Abschnitten)
    surface: str  # Eingabefelder, Tabelle, Karten-/Abschnittsflächen
    surface_alt: str  # Zebrastreifen / getönte Kopfzeilen
    text: str  # Fließtext
    text_muted: str  # Sekundärtext (Status, Spaltentitel, Hinweise)
    text_disabled: str  # deaktivierte Widgets
    border: str  # Rahmen, Trennlinien
    accent: str  # Primärfarbe (Aktionsbutton, Fokus, Auswahl, Icon-Wellen)
    accent_hover: str  # Primärfarbe im Hover/Active-Zustand
    accent_text: str  # Text auf Akzentfläche
    select_bg: str  # Auswahlhintergrund (Tabelle, Listbox, Textmarkierung)
    success: str  # Statuspunkt „fertig"
    warning: str  # Statuspunkt „läuft/Achtung"
    danger: str  # Statuspunkt „Fehler"


# --- Farbharmonie --------------------------------------------------------
# Alle Farben werden aus EINER Grundfarbe im HSL-Farbkreis abgeleitet, statt
# einzeln ausgesucht zu sein — so passen sie rechnerisch zueinander. Vorbild ist
# der ruhige, dunkle Look typischer RTTY-/Digimode-Software (Wasserfall in
# Cyan/Türkis auf fast schwarzem Grund, Signale in Grün/Bernstein).
#
#   Grundton  H0            -> Akzent (Fokus, Auswahl, Primärbutton)
#   analog    H0 - 60°      -> Erfolg („fertig", erledigte Schritte)
#   split-komplementär H0 + 150° / H0 + 210°
#                           -> Gefahr (Fehler, Pflichtfeld) / Warnung (läuft)
#   Neutraltöne             -> derselbe Grundton H0, kaum gesättigt; die
#                              Helligkeiten bilden eine feste Stufenleiter.
#
# Wer das Farbschema ändern will, dreht nur an BASE_HUE — alles andere folgt.
BASE_HUE = 190.0  # Funk-Cyan
HUE_SUCCESS = (BASE_HUE - 60.0) % 360  # analog
HUE_DANGER = (BASE_HUE + 150.0) % 360  # split-komplementär 1
HUE_WARNING = (BASE_HUE + 210.0) % 360  # split-komplementär 2


def hsl(hue: float, saturation: float, lightness: float) -> str:
    """HSL (Grad, Prozent, Prozent) -> „#RRGGBB"."""
    import colorsys

    r, g, b = colorsys.hls_to_rgb((hue % 360) / 360.0, lightness / 100.0, saturation / 100.0)
    return f"#{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"


def build_palette(name: str, base_hue: float = BASE_HUE) -> Palette:
    """Erzeugt die Palette eines Modus aus dem Grundton (siehe oben)."""
    h0 = base_hue
    success, danger, warning = (h0 - 60.0, h0 + 150.0, h0 + 210.0)
    if name == "dark":
        # Stufenleiter der Neutraltöne: 8 · 12 · 16 · 24 … 50 · 64 · 90 % Helligkeit.
        return Palette(
            name="dark",
            bg=hsl(h0, 30, 8),
            surface=hsl(h0, 28, 12),
            surface_alt=hsl(h0, 24, 16),
            text=hsl(h0, 15, 90),
            text_muted=hsl(h0, 12, 64),
            text_disabled=hsl(h0, 10, 50),
            border=hsl(h0, 20, 24),
            accent=hsl(h0, 85, 55),
            accent_hover=hsl(h0, 85, 63),
            accent_text=hsl(h0, 30, 8),
            select_bg=hsl(h0, 45, 22),
            success=hsl(success, 55, 55),
            warning=hsl(warning, 90, 58),
            danger=hsl(danger, 80, 64),
        )
    # Hell: dieselbe Leiter gespiegelt (96 · 100 · 92 · 82 … 52 · 38 · 12 %).
    return Palette(
        name="light",
        bg=hsl(h0, 25, 96),
        surface=hsl(h0, 0, 100),
        surface_alt=hsl(h0, 25, 92),
        text=hsl(h0, 30, 12),
        text_muted=hsl(h0, 12, 38),
        text_disabled=hsl(h0, 8, 52),
        border=hsl(h0, 18, 82),
        accent=hsl(h0, 90, 30),
        accent_hover=hsl(h0, 90, 24),
        accent_text=hsl(h0, 0, 100),
        select_bg=hsl(h0, 60, 88),
        success=hsl(success, 60, 30),
        warning=hsl(warning, 85, 38),
        danger=hsl(danger, 70, 42),
    )


LIGHT = build_palette("light")
DARK = build_palette("dark")

PALETTES = {"light": LIGHT, "dark": DARK}

# --- Maße (eine Quelle der Wahrheit für Abstände/Größen) -------------------
PAD_SECTION = 8  # Außenabstand zwischen zwei Abschnitten
PAD_INNER = 8  # Innenabstand eines Abschnitts
MENU_ITEM_PAD = 3  # Luft um die Einträge aufgeklappter Menüs
GAP_ROW = 3  # vertikaler Abstand zweier Eingabezeilen
GAP_COL = 6  # horizontaler Abstand Label -> Eingabefeld
ROW_HEIGHT = 24  # Zeilenhöhe der Vorschau-Tabelle
LISTBOX_PAD = 4  # Innenabstand der Zustellwege-Liste (Text <-> Rahmen)
FONT_SIZE_SMALL = -11  # negative Größe = Pixel (plattformunabhängig)
FONT_SIZE_BASE = -12
FONT_SIZE_HEADING = -13
FONT_SIZE_TITLE = -16  # Seitentitel des Assistenten


def detect_system_theme() -> str:
    """Liefert `"dark"` oder `"light"` gemäß Betriebssystem-Einstellung.

    Jede Erkennung ist „best effort": schlägt sie fehl (kein Tool, andere
    Desktop-Umgebung, Timeout), wird `"light"` angenommen — nie fatal.
    """
    try:
        if sys.platform == "darwin":
            out = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True,
                text=True,
                timeout=2,
                env=paths.subprocess_env(),
            )
            # Im hellen Modus existiert der Schlüssel nicht (returncode != 0).
            return "dark" if "dark" in out.stdout.strip().lower() else "light"
        if sys.platform.startswith("win"):
            import winreg  # nur unter Windows vorhanden

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            with key:
                # AppsUseLightTheme: 0 = dunkel, 1 = hell
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(value) else "dark"
        # Linux (GNOME/Fedora, Debian): color-scheme, sonst der Theme-Name.
        for args in (
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
        ):
            out = subprocess.run(
                args, capture_output=True, text=True, timeout=2, env=paths.subprocess_env()
            )
            value = out.stdout.strip().strip("'\"").lower()
            if value and value not in ("default", "prefer-light"):
                return "dark" if "dark" in value else "light"
    except Exception:  # bewusst breit: Themenerkennung darf nie den Start kippen
        return "light"
    return "light"


def resolve_mode(mode: str | None) -> str:
    """Übersetzt den Config-Wert (`system`/`light`/`dark`) in `light`/`dark`."""
    mode = (mode or "system").strip().lower()
    if mode in ("light", "dark"):
        return mode
    return detect_system_theme()


def palette_for(mode: str | None) -> Palette:
    return PALETTES[resolve_mode(mode)]


def _configure_fonts(root: tk.Misc) -> None:
    """Setzt die benannten Tk-Standardschriften auf einheitliche Größen.

    Die Familie bleibt die des Systems (auf jeder Plattform die passende);
    nur die Größen werden vereinheitlicht, damit die Abschnitte auf allen
    Plattformen gleich hoch sind.
    """
    for name, size in (
        ("TkDefaultFont", FONT_SIZE_BASE),
        ("TkTextFont", FONT_SIZE_BASE),
        ("TkHeadingFont", FONT_SIZE_HEADING),
        ("TkMenuFont", FONT_SIZE_BASE),
        ("TkSmallCaptionFont", FONT_SIZE_SMALL),
    ):
        try:
            tkfont.nametofont(name).configure(size=size)
        except tk.TclError:  # Schrift auf dieser Plattform unbekannt
            continue
    # Eigene benannte Schriften des Assistenten. Festbreite für Rufzeichen,
    # Schrittleiste und Tabelle — der typische Look von Digimode-Software.
    fixed = tkfont.nametofont("TkFixedFont").actual("family")
    preferred = {"win32": "Consolas", "darwin": "Menlo"}.get(sys.platform)
    if preferred and preferred in tkfont.families():
        fixed = preferred  # klarer als Courier New
    base = tkfont.nametofont("TkDefaultFont").actual("family")
    for name, family, size, weight in (
        ("QslMono", fixed, FONT_SIZE_BASE, "normal"),
        ("QslMonoBold", fixed, FONT_SIZE_BASE, "bold"),
        ("QslMonoTitle", fixed, FONT_SIZE_TITLE, "bold"),
        ("QslTitle", base, FONT_SIZE_TITLE, "bold"),
        ("QslHeadingBold", base, FONT_SIZE_HEADING, "bold"),
    ):
        # Direkt über Tcl, nicht über `tkfont.Font(name=…, exists=False)`: das
        # Python-Objekt löscht die benannte Schrift in seinem `__del__`, sobald
        # es nicht mehr referenziert wird — also sofort. Dann gab es „QslMono"
        # & Co. nie, Tk las den Namen als Familie und nahm eine Ersatzschrift
        # in Standardgröße (unter Linux eine große Noto Sans in Tabelle und
        # Schrittleiste statt Festbreite).
        options = ("-family", family, "-size", size, "-weight", weight)
        if name in root.tk.splitlist(root.tk.call("font", "names")):
            root.tk.call("font", "configure", name, *options)
        else:
            root.tk.call("font", "create", name, *options)


def apply(root: tk.Misc, mode: str | None) -> Palette:
    """Wendet das Farbthema auf `root` und alle künftigen Widgets an.

    Gibt die aktive Palette zurück. Gefärbt werden dabei nur die ttk-Styles und
    die Optionsdatenbank (Vorgabe für *künftige* klassische Widgets) — **kein**
    bereits bestehendes Widget. Nach einem Wechsel zur Laufzeit muss der
    Aufrufer deshalb zusätzlich `restyle_tree(root, palette)` rufen, damit auch
    die klassischen tk-Widgets (Listbox, Canvas, Menü) die neuen Farben bekommen.
    """
    pal = palette_for(mode)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")  # einzige Basis, die sich voll einfärben lässt
    except tk.TclError:  # pragma: no cover - clam gehört zum Tk-Lieferumfang
        pass
    _configure_fonts(root)

    # Vorgabefarben in der Optionsdatenbank — sie gelten für später erzeugte
    # klassische tk-Widgets (die Toplevel der Dialoge, Listbox, Canvas, Menü).
    #
    # Bewusst NICHT `tk_setPalette`: das setzt nicht nur diese Vorgaben, sondern
    # läuft zusätzlich über den kompletten Widget-Baum und schreibt
    # `-foreground`/`-background` als *Instanz*-Option auf jedes Widget, das die
    # Optionen kennt — und `ttk::label`/`entry`/`combobox`/`spinbox` kennen sie.
    # Eine Instanz-Option schlägt den ttk-Style: nach dem ersten Themenwechsel
    # wäre der rote `*` der Pflichtfelder textfarben, der Abschnittstitel nicht
    # mehr blau und die Statusleiste ohne ihre eigene Fläche. Ab dem zweiten
    # Wechsel blieben die Widgets sogar auf den Farben des alten Themas stehen
    # (Tk ersetzt dort nur noch, was dem alten Vorgabewert entspricht).
    # Die Optionsdatenbank lässt ttk-Widgets in Ruhe und folgt jedem Wechsel.
    root.option_add("*Background", pal.bg)
    root.option_add("*Foreground", pal.text)
    root.option_add("*TCombobox*Listbox.background", pal.surface)
    root.option_add("*TCombobox*Listbox.foreground", pal.text)
    root.option_add("*TCombobox*Listbox.selectBackground", pal.accent)
    root.option_add("*TCombobox*Listbox.selectForeground", pal.accent_text)

    _configure_styles(style, pal)
    return pal


def rule(parent: tk.Misc) -> ttk.Frame:
    """Waagerechte 1-px-Trennlinie in der Rahmenfarbe des Themas."""
    return ttk.Frame(parent, style="Rule.TFrame", height=1)


def _configure_styles(style: ttk.Style, pal: Palette) -> None:
    """Alle ttk-Styles der App. Reihenfolge: Basis -> Widgets -> Sonderstyles."""
    style.configure(
        ".",
        background=pal.bg,
        foreground=pal.text,
        fieldbackground=pal.surface,
        troughcolor=pal.surface_alt,
        bordercolor=pal.border,
        lightcolor=pal.bg,
        darkcolor=pal.bg,
        focuscolor=pal.accent,
        selectbackground=pal.select_bg,
        selectforeground=pal.text,
        insertcolor=pal.text,
    )
    style.map(".", foreground=[("disabled", pal.text_disabled)])

    style.configure("TFrame", background=pal.bg)
    style.configure("TLabel", background=pal.bg, foreground=pal.text)
    style.configure("Muted.TLabel", foreground=pal.text_muted)
    style.configure("Heading.TLabel", foreground=pal.text, font="TkHeadingFont")
    # Titel eines Abschnitts als eigenes Widget (LabelFrame mit `labelwidget`,
    # siehe ImageSection) — sieht aus wie „TLabelframe.Label".
    style.configure("SectionTitle.TLabel", foreground=pal.accent, font="TkHeadingFont")
    # Der `*` an Pflichtfeldern (Abschnitte 2 und 3).
    style.configure("Required.TLabel", foreground=pal.danger)
    # Eine Statuszeile in einem Abschnitt, die einen Fehler meldet (Abschnitt 7:
    # Most-Wanted-Liste nicht abrufbar). Gleiche Farbe, eigene Bedeutung.
    style.configure("Danger.TLabel", foreground=pal.danger)
    # Das „?" im Abschnittstitel (öffnet das Handbuch): zurückhaltend, erst beim
    # Überfahren in Akzentfarbe. Ein `style.map` reicht nicht — ein Label kennt
    # keinen Hover-Zustand, deshalb tauscht `sections.add_section_help` den Style.
    style.configure("SectionHelp.TLabel", foreground=pal.text_muted, font="TkHeadingFont")
    style.configure("SectionHelpHover.TLabel", foreground=pal.accent, font="TkHeadingFont")
    for role, color in (
        ("Success", pal.success),
        ("Warning", pal.warning),
        ("Danger", pal.danger),
        ("Accent", pal.accent),
    ):
        style.configure(f"{role}.TLabel", foreground=color, background=pal.bg)

    # Abschnitte: 1px-Rahmen in Randfarbe, Titel in Akzentfarbe.
    style.configure(
        "TLabelframe",
        background=pal.bg,
        bordercolor=pal.border,
        lightcolor=pal.border,
        darkcolor=pal.border,
        relief="solid",
        borderwidth=1,
        padding=PAD_INNER,
    )
    style.configure(
        "TLabelframe.Label",
        background=pal.bg,
        foreground=pal.accent,
        font="TkHeadingFont",
    )

    # Buttons: flach, 1px-Rahmen; der Primärbutton („PDF erzeugen") in Akzentfarbe.
    style.configure(
        "TButton",
        background=pal.surface,
        foreground=pal.text,
        bordercolor=pal.border,
        lightcolor=pal.surface,
        darkcolor=pal.surface,
        # Nicht „flat": damit zeichnet clam gar keinen Rahmen, und weiße Knöpfe
        # verschwinden auf der weißen Navigationsleiste.
        relief="raised",
        padding=(10, 4),
        anchor="center",
    )
    style.map(
        "TButton",
        background=[
            ("disabled", pal.bg),
            ("pressed", pal.surface_alt),
            ("active", pal.surface_alt),
        ],
        bordercolor=[("focus", pal.accent), ("active", pal.accent)],
        foreground=[("disabled", pal.text_disabled)],
    )
    style.configure(
        "Accent.TButton",
        background=pal.accent,
        foreground=pal.accent_text,
        bordercolor=pal.accent,
        lightcolor=pal.accent,
        darkcolor=pal.accent,
        padding=(14, 5),
    )
    style.map(
        "Accent.TButton",
        background=[
            ("disabled", pal.border),
            ("pressed", pal.accent_hover),
            ("active", pal.accent_hover),
        ],
        bordercolor=[("disabled", pal.border), ("active", pal.accent_hover)],
        foreground=[("disabled", pal.text_disabled)],
    )
    # Schmale Buttons (▲/▼ der Prioritätsliste): ohne die breite Polsterung.
    style.configure("Icon.TButton", padding=(2, 0))

    # Eingaben: Rahmen wechselt bei Fokus auf die Akzentfarbe.
    for widget in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(
            widget,
            fieldbackground=pal.surface,
            background=pal.surface,
            foreground=pal.text,
            bordercolor=pal.border,
            lightcolor=pal.border,
            darkcolor=pal.border,
            insertcolor=pal.text,
            arrowcolor=pal.text_muted,
            padding=(5, 3),
        )
        style.map(
            widget,
            bordercolor=[("focus", pal.accent), ("hover", pal.accent)],
            lightcolor=[("focus", pal.accent)],
            darkcolor=[("focus", pal.accent)],
            fieldbackground=[("disabled", pal.bg), ("readonly", pal.surface)],
            foreground=[("disabled", pal.text_disabled)],
            arrowcolor=[("disabled", pal.text_disabled)],
        )
    style.map(
        "TCombobox",
        selectbackground=[("readonly", pal.surface)],
        selectforeground=[("readonly", pal.text)],
    )

    # Leer gebliebenes Pflichtfeld (nach einem Druckversuch, siehe sections.py):
    # roter Rahmen. Die `map` muss sein — ohne sie zieht die geerbte TEntry-Map
    # den Rahmen bei Fokus/Hover wieder auf die Akzentfarbe, und ausgerechnet im
    # Feld, das der Nutzer gerade ausfüllen soll, wäre die Markierung weg.
    style.configure(
        "Invalid.TEntry",
        bordercolor=pal.danger,
        lightcolor=pal.danger,
        darkcolor=pal.danger,
    )
    style.map(
        "Invalid.TEntry",
        bordercolor=[("focus", pal.danger), ("hover", pal.danger)],
        lightcolor=[("focus", pal.danger)],
        darkcolor=[("focus", pal.danger)],
    )

    # Achtung: `clam` kennt KEIN `indicatorcolor` (das ist die Option der
    # alten Tk-Widgets). Das Kästchen/der Kreis wird über
    # `indicatorbackground` (Fläche) und `indicatorforeground` (Haken/Punkt)
    # gefärbt — angewählt in der Akzentfarbe, wie die Auswahl in Eingabefeldern.
    for widget in ("TCheckbutton", "TRadiobutton"):
        style.configure(
            widget,
            background=pal.bg,
            foreground=pal.text,
            indicatorbackground=pal.surface,
            indicatorforeground=pal.accent_text,
            # Kräftiger als `border`: das leere Kästchen besteht nur aus Rahmen.
            upperbordercolor=pal.text_disabled,
            lowerbordercolor=pal.text_disabled,
            focuscolor=pal.accent,
            padding=2,
        )
        style.map(
            widget,
            background=[("active", pal.bg)],
            foreground=[("disabled", pal.text_disabled)],
            indicatorbackground=[
                ("disabled", pal.bg),
                ("selected", pal.accent),
                ("pressed", pal.surface_alt),
                ("active", pal.surface_alt),
            ],
            indicatorforeground=[
                ("disabled", pal.text_disabled),
                ("selected", pal.accent_text),
            ],
            upperbordercolor=[("selected", pal.accent), ("active", pal.accent)],
            lowerbordercolor=[("selected", pal.accent), ("active", pal.accent)],
        )

    # Trennlinien (`rule`): ttk.Separator leitet seine beiden Linien selbst aus der
    # Farbe ab — im hellen Thema fast schwarz, im dunklen fast weiß.
    style.configure("Rule.TFrame", background=pal.border)
    style.configure(
        "TProgressbar",
        background=pal.accent,
        troughcolor=pal.surface_alt,
        bordercolor=pal.border,
        lightcolor=pal.accent,
        darkcolor=pal.accent,
        thickness=6,
    )
    style.configure(
        "TScrollbar",
        background=pal.border,
        troughcolor=pal.bg,
        bordercolor=pal.bg,
        arrowcolor=pal.text_muted,
        relief="flat",
        # Die Griffrillen zeichnet clam in lightcolor/darkcolor — hier der
        # Fensterfarbe: der Balken sah aus wie in zwei Teile zerschnitten.
        gripcount=0,  # Tk 8.6
        gripsize=0,  # Tk 9
    )
    style.map("TScrollbar", background=[("active", pal.text_disabled)])

    # Vorschau-Tabelle: Fläche in `surface`, getönter Kopf, Zebra über Tags
    # (die Tag-Farben setzt preview.py aus derselben Palette).
    style.configure(
        "Treeview",
        background=pal.surface,
        fieldbackground=pal.surface,
        foreground=pal.text,
        bordercolor=pal.border,
        lightcolor=pal.border,
        darkcolor=pal.border,
        rowheight=ROW_HEIGHT,
        borderwidth=1,
        relief="solid",
    )
    style.map(
        "Treeview",
        background=[("selected", pal.select_bg)],
        foreground=[("selected", pal.text)],
    )
    style.configure(
        "Treeview.Heading",
        background=pal.surface_alt,
        foreground=pal.text_muted,
        bordercolor=pal.border,
        relief="flat",
        padding=(4, 4),
        font="TkSmallCaptionFont",
    )
    style.map(
        "Treeview.Heading",
        background=[("active", pal.border)],
        foreground=[("active", pal.text)],
    )

    # Icon-Overlays IN der Vorschau-Tabelle (Stift im Spaltenkopf, Hover-Icon in
    # der Zelle). Die SVG-Icons sind transparent, Tk mischt sie aber gegen den
    # Hintergrund des *Labels* — steht der auf der Fensterfarbe, sitzt sichtbar
    # ein Kästchen auf der Tabellenzeile. Deshalb je ein Style pro möglichem
    # Untergrund; preview.py wählt ihn anhand der Zeile aus.
    for name, color in (
        ("TreeIconHead", pal.surface_alt),  # Spaltenkopf
        ("TreeIconOdd", pal.surface),  # Zeile ohne Zebra-Tönung
        ("TreeIconEven", pal.surface_alt),  # getönte Zebra-Zeile
        ("TreeIconSelected", pal.select_bg),  # markierte Zeile
    ):
        style.configure(f"{name}.TLabel", background=color, borderwidth=0, padding=0, relief="flat")

    # Statusleiste am Fensterfuß (eigene Fläche, oben abgesetzt).
    style.configure("Status.TFrame", background=pal.surface_alt)
    style.configure("Status.TLabel", background=pal.surface_alt, foreground=pal.text_muted)
    style.configure("StatusAccent.TLabel", background=pal.surface_alt, foreground=pal.text)
    for role, color in (
        ("StatusSuccess", pal.success),
        ("StatusWarning", pal.warning),
        ("StatusDanger", pal.danger),
    ):
        style.configure(f"{role}.TLabel", background=pal.surface_alt, foreground=color)

    # Bildvorschau: abgesetzte Fläche mit Rahmen, damit das Thumbnail „sitzt".
    style.configure(
        "Thumb.TLabel",
        background=pal.surface,
        foreground=pal.text_muted,
        bordercolor=pal.border,
        relief="solid",
        borderwidth=1,
        anchor="center",
        padding=6,
    )
    # Fehlendes Frontbild: derselbe Rahmen in Rot. Der Name erbt über ttk die
    # übrigen Optionen von `Thumb.TLabel` — nur die Rahmenfarbe wird ersetzt.
    style.configure(
        "Invalid.Thumb.TLabel",
        bordercolor=pal.danger,
        lightcolor=pal.danger,
        darkcolor=pal.danger,
    )

    _configure_wizard_styles(style, pal)


def _configure_wizard_styles(style: ttk.Style, pal: Palette) -> None:
    """Styles des Schritt-Assistenten (gui/wizard.py): Kopfleiste mit den
    Schritten, Seitentitel, Navigationsleiste unten."""
    style.configure("WizardHead.TFrame", background=pal.surface)
    style.configure("WizardNav.TFrame", background=pal.surface)
    style.configure(
        "WizardBrand.TLabel", background=pal.surface, foreground=pal.accent, font="QslMonoTitle"
    )
    style.configure(
        "WizardCount.TLabel", background=pal.surface, foreground=pal.text_muted, font="QslMono"
    )
    # Ein Schritt der Kopfleiste: Nummer + Name, darunter ein 3-px-Balken.
    for state, fg in (("Todo", pal.text_disabled), ("Current", pal.accent), ("Done", pal.success)):
        style.configure(f"Step{state}.TFrame", background=pal.surface)
        style.configure(
            f"Step{state}.TLabel",
            background=pal.surface,
            foreground=fg,
            font="QslMonoBold" if state == "Current" else "QslMono",
        )
    style.configure("StepBarTodo.TFrame", background=pal.border)
    style.configure("StepBarCurrent.TFrame", background=pal.accent)
    style.configure("StepBarDone.TFrame", background=pal.success)
    style.configure("PageTitle.TLabel", foreground=pal.text, font="QslTitle")
    style.configure("PageHint.TLabel", foreground=pal.text_muted)
    style.configure("NavHint.TLabel", background=pal.surface, foreground=pal.text_muted)
    style.configure("NavDanger.TLabel", background=pal.surface, foreground=pal.danger)
    style.configure("NavRequired.TLabel", background=pal.surface, foreground=pal.danger)
    # Nicht gewählte Wavelog-Station (Schritt 1): Rahmen wie Invalid.TEntry.
    style.configure(
        "Invalid.TCombobox", bordercolor=pal.danger, lightcolor=pal.danger, darkcolor=pal.danger
    )
    style.map("Invalid.TCombobox", bordercolor=[("focus", pal.danger), ("hover", pal.danger)])
    # Auswahl der Datenquelle (Schritt 1): zwei große Umschalter.
    style.configure("Source.TRadiobutton", font="QslHeadingBold", padding=(4, 4))
    # Datenzeilen im Funk-Stil: Vorschau-Tabelle in Festbreitenschrift.
    style.configure("Treeview", font="QslMono")


# Klassische (nicht-ttk) Widgets: ttk-Styles greifen hier nicht, deshalb werden
# die Farben pro Widget-Klasse gesetzt. Wird beim Start und bei jedem
# Themenwechsel über den kompletten Widget-Baum angewandt.
def _options_for(widget: tk.Misc, pal: Palette) -> dict[str, str]:
    if isinstance(widget, tk.Listbox):
        return {
            "background": pal.surface,
            "foreground": pal.text,
            "selectbackground": pal.select_bg,
            "selectforeground": pal.text,
            "highlightbackground": pal.border,
            "highlightcolor": pal.accent,
            # Rahmen = 1 px Fokusring (wie die Eingabefelder). Der Rand in
            # Flächenfarbe hält den Text von der Linie fern. `relief="solid"`
            # zeichnete unter X11 einen schwarzen Rand zusätzlich zum Ring.
            "highlightthickness": 1,
            "borderwidth": LISTBOX_PAD,
            "relief": "flat",
        }
    if isinstance(widget, tk.Canvas):
        return {"background": pal.bg, "highlightthickness": 0}
    if isinstance(widget, tk.Menu):
        # Auf macOS zeichnet das System die Menüs selbst und ignoriert Farben.
        if sys.platform == "darwin":
            return {}
        return {
            "background": pal.surface,
            "foreground": pal.text,
            "activebackground": pal.accent,
            "activeforeground": pal.accent_text,
            "selectcolor": pal.accent,
            # Aufgeklappte Menüs brauchen eine Kante (sonst fließen sie in die
            # gleichfarbige Kopfleiste) und etwas Luft um die Einträge.
            "borderwidth": 1 if isinstance(widget.master, tk.Menu) else 0,
            "activeborderwidth": MENU_ITEM_PAD if isinstance(widget.master, tk.Menu) else 0,
        }
    if isinstance(widget, tk.Text):
        return {
            "background": pal.surface,
            "foreground": pal.text,
            "insertbackground": pal.text,
            "selectbackground": pal.select_bg,
            "selectforeground": pal.text,
            # Markierung ohne Fokus (Tk-Vorgabe: helles Grau, im dunklen Schema
            # unlesbar).
            "inactiveselectbackground": pal.select_bg,
            "highlightbackground": pal.border,
            "highlightcolor": pal.accent,
        }
    if isinstance(widget, tk.Toplevel | tk.Tk):
        return {"background": pal.bg}
    return {}


def restyle_tree(widget: tk.Misc, pal: Palette) -> None:
    """Färbt `widget` und alle Kinder (klassische tk-Widgets) neu ein."""
    options = _options_for(widget, pal)
    if options:
        try:
            widget.configure(**options)
        except tk.TclError:  # Widget kennt eine Option nicht -> überspringen
            pass
    for child in widget.winfo_children():
        restyle_tree(child, pal)

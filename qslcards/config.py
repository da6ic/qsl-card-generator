"""Config-Datenmodell und YAML-Persistenz.

Siehe docs/SPECIFICATION.md §3. Fehlende YAML-Felder werden mit den dort
genannten Defaults aufgefüllt, unbekannte Felder ignoriert.
"""

from __future__ import annotations

import logging
import math
import shutil
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, TypeVar

import yaml

from qslcards.fileio import atomic_write_text

logger = logging.getLogger(__name__)


class ConfigError(ValueError):
    """Die Config-Datei ist da, aber unbrauchbar (leer, halb geschrieben, kein YAML).

    Unterklasse von `ValueError`, damit ältere `except ValueError` weiter greifen.
    `yaml.YAMLError` selbst ist **keine** `ValueError` — ohne diese Übersetzung
    brachte eine halb geschriebene Datei den Programmstart zum Absturz.
    """


@dataclass
class SenderConfig:
    callsign: str = ""
    name: str = ""
    street: str = ""
    zip: str = ""
    city: str = ""
    country: str = ""
    locator: str = ""
    dok: str = ""
    waz: str = ""
    itu: str = ""
    # Funk-Ausrüstung: erscheint dynamisch auf der Karte, sobald mindestens eins
    # der Felder gefüllt ist — als kleine Tabelle mit den Spaltenköpfen
    # RIG/ANT/PWR. Alle leer -> der Block wird gar nicht gezeichnet.
    receiver: str = ""  # Empfänger/TRX
    antenna: str = ""  # Antenne
    power: str = ""  # Sendeleistung (Watt)


@dataclass
class LookupConfig:
    program_id: str = "qslcards"  # HamQTH verlangt prg-Kennung
    address_export: bool = False  # Adress-/Label-CSV zu den gedruckten Karten
    # Kein `lookup_addresses` mehr: der Lookup läuft automatisch beim Log-Laden,
    # sobald Zugangsdaten eingegeben sind (siehe docs/SPECIFICATION.md §6).
    #
    # Die Zugangsdaten (HamQTH-/QRZ-Benutzer und -Passwort) stehen bewusst NICHT
    # hier: `save` schriebe sie im Klartext in die config.yaml. Sie leben nur zur
    # Laufzeit in `lookup.LookupCredentials` und werden in jeder Sitzung neu
    # eingegeben. `program_id` bleibt die einzige konfigurierte Angabe; die GUI
    # kopiert sie beim Lookup in die Credentials.
    #
    # Seit 0.4.0 optional: `remember` legt Benutzer/Passwort in den Schlüsselbund
    # des Systems (lookup/secret.py) — hier steht nur der Schalter.
    remember: bool = False


@dataclass
class GenerationConfig:
    card_mode: str = "per_qso"  # "per_qso" | "per_station"
    # Zustellwege in Prioritätsreihenfolge (oben = höchste Priorität):
    # B=Büro (inkl. Manager), D=Direkt, Q=eQSL, L=LOTW. `via_cut` ist die
    # Trennlinie: die ersten `via_cut` Wege sind aktiv (werden gedruckt), der
    # Rest steht unter der Linie und wird nicht gedruckt.
    via_priority: list[str] = field(default_factory=lambda: ["B", "D", "Q", "L"])
    via_cut: int = 2  # Default: Büro + Direkt aktiv, eQSL/LOTW unter der Linie
    default_via: str = "B"  # Fallback, wenn der Lookup nichts/"?" liefert
    #   -> nur hier in der Config, kein GUI-Widget. Via kommt sonst aus dem Lookup.
    page_orientation: str = "landscape"  # A6, siehe CARD_LAYOUT.md
    # Wie die PDF(s) erzeugt werden:
    #   "duplex"   -> eine PDF, pro Karte Vorder-/Rückseite abwechselnd (Duplexdruck).
    #   "separate" -> zwei PDFs (alle Vorderseiten, alle Rückseiten) für Drucker
    #                 ohne beidseitigen Druck: erst Vorderseiten drucken, Papier
    #                 umgedreht neu einlegen, dann Rückseiten drucken.
    print_mode: str = "duplex"  # "duplex" | "separate"
    # Bogendruck (quer zum Druckmodus, GUI-Abschnitt 10):
    #   "single" -> eine Karte je PDF-Seite (A6 quer), wie bisher.
    #   "a4_4up" -> vier Karten je PDF-Seite (A4 quer, 2×2) mit gestrichelten
    #               Schnitt-Hilfslinien zwischen den Karten (nur auf den
    #               Rückseiten). Der Druckrand gilt weiterhin **je Karte**.
    sheet_mode: str = "single"  # "single" | "a4_4up"
    # Druckrand („Erweiterte Einstellungen" in GUI-Abschnitt 10): viele Drucker
    # drucken nicht bis zur Blattkante und beschneiden sonst den Inhalt. Ist
    # print_margin_enabled aktiv, wird die Karte proportional so verkleinert,
    # dass diese Ränder (in **mm**, je Kante) frei bleiben; der dabei auf einer
    # Achse übrige Platz fließt ins Layout (siehe pdf/geometry.page_layout).
    # Aus -> unverändert randlos wie bisher. Im Bogenmodus („a4_4up") gelten die
    # Werte je Karte (also je Zelle des 2×2-Rasters), damit jede geschnittene
    # Karte denselben Rand ringsum hat.
    print_margin_enabled: bool = False
    print_margin_top: float = 0.0
    print_margin_bottom: float = 0.0
    print_margin_left: float = 0.0
    print_margin_right: float = 0.0
    static_footer: str = "TNX FR NICE CONTACT, 73"
    remarks: str = ""  # globaler REMARKS-Text (alle Karten); leer -> kein Kasten
    qsl_mark: str = "none"  # "pse" | "tnx" | "none" (global)
    # Die Portabel-Kennung hatte hier bis Version 0.1 ein eigenes Feld samt
    # Dropdown. Sie steht jetzt einfach im Rufzeichen (`F/DL0MT/P`) — ein Feld
    # weniger, und Gastrufzeichen, `/QRP`, `/MM` oder `/4` brauchen keine
    # Sonderbehandlung mehr.
    confirm_mark: str = "none"  # "qso" | "swl" | "none" (global)
    # DARC-QR-Code rechts unten auf der Rückseite (GUI-Abschnitt 10). Der Text
    # folgt dem Format von DM2PF/QSL_QR_Label (siehe `cards/qr.py`). Der Code
    # braucht den Platz unter der Tabelle: an -> höchstens
    # MAX_ROWS_WITH_REMARKS QSO-Zeilen je Karte, wie mit Remarks.
    qr_code: bool = False


@dataclass
class MostWantedConfig:
    """Most-Wanted-Filter (GUI-Abschnitt 7): nur Karten an gesuchte DXCC-Gebiete.

    Die Rangliste ist die der GDXF (https://gdxf.de/mostwanted/, aus Sicht
    Mitteleuropas). Ist der Filter an, wird eine Karte nur gedruckt, wenn ihr
    DXCC-Gebiet unter den ersten `top` Rängen liegt — zusätzlich zur
    Trennlinie der Zustellwege. Ein unbekanntes Gebiet wird dann nicht gedruckt.
    """

    enabled: bool = False
    top: int = 100  # 1..340 (Zahl der aktuellen DXCC-Gebiete)
    # "auto" = Rangliste nach dem Mode des QSOs (CW/Phone/Digital);
    # sonst fest "mixed" | "cw" | "phone" | "digital".
    category: str = "auto"


@dataclass
class AppearanceConfig:
    """Aussehen der Oberfläche (nicht der Karte!).

    `theme`: "system" folgt der Betriebssystem-Einstellung (hell/dunkel),
    "light"/"dark" erzwingen einen Modus. Umschaltbar über Menü „Ansicht".
    """

    theme: str = "system"  # "system" | "light" | "dark"


@dataclass
class WavelogConfig:
    """Wavelog als Datenquelle (Assistent, Schritt 1).

    Der API-Key steht bewusst NICHT hier (Klartext in der config.yaml). Ist
    `remember_key` an, liegt er im Schlüsselbund des Systems (wavelog/secret.py).
    """

    url: str = ""
    station_id: int = 0  # zuletzt gewählter Stationsstandort (0 = keiner)
    remember_key: bool = False
    qso_since: str = ""  # optionaler Zeitraum, „JJJJ-MM-TT"
    qso_until: str = ""
    mark_sent: bool = True  # nach dem PDF „Papier-QSL gesendet" setzen (mit Rückfrage)


@dataclass
class SourceConfig:
    """Woher die QSOs kommen: "file" (ADIF/Cabrillo) oder "wavelog"."""

    kind: str = "file"


# Wie viele Einträge die Menüs „Zuletzt verwendet" höchstens führen.
MAX_RECENT = 8


@dataclass
class RecentConfig:
    """Zuletzt geöffnete Dateien für das Menü „Datei" (neueste zuerst)."""

    logs: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)


@dataclass
class AppConfig:
    sender: SenderConfig = field(default_factory=SenderConfig)
    lookup: LookupConfig = field(default_factory=LookupConfig)
    generation: GenerationConfig = field(default_factory=GenerationConfig)
    mostwanted: MostWantedConfig = field(default_factory=MostWantedConfig)
    appearance: AppearanceConfig = field(default_factory=AppearanceConfig)
    recent: RecentConfig = field(default_factory=RecentConfig)
    source: SourceConfig = field(default_factory=SourceConfig)
    wavelog: WavelogConfig = field(default_factory=WavelogConfig)


def push_recent(entries: list[str], path: str, limit: int = MAX_RECENT) -> list[str]:
    """Setzt `path` an die Spitze der Liste (ohne Duplikate) und kürzt auf `limit`.

    Rein (ohne Seiteneffekt): liefert die neue Liste zurück. Leere Pfade werden
    ignoriert, damit kein Leereintrag ins Menü rutscht.
    """
    path = (path or "").strip()
    if not path:
        return list(entries)
    rest = [p for p in entries if p != path]
    return [path, *rest][:limit]


T = TypeVar("T")


def _from_dict(cls: type[T], data: Any) -> T:
    """Baut eine Dataclass aus einem Dict: unbekannte Felder ignorieren,
    fehlende Felder über die Dataclass-Defaults auffüllen."""
    if not isinstance(data, dict):
        return cls()
    known = {f.name for f in fields(cls)}
    defaults = cls()
    kwargs = {
        key: _coerce(value, getattr(defaults, key)) for key, value in data.items() if key in known
    }
    return cls(**kwargs)


def _coerce(value: Any, default: Any) -> Any:
    """Bringt einen gelesenen Wert auf den Typ des Defaults; geht das nicht, gilt
    der Default. Sonst stünde nach `callsign: null` „None" auf der Karte, und ein
    Text in einem Zahlenfeld kippte den Programmstart."""
    if value is None:
        return default
    if isinstance(default, bool):  # vor int: bool ist eine Unterklasse davon
        return value if isinstance(value, bool) else default
    if isinstance(default, (int, float)):
        try:
            number = type(default)(value)
        except (TypeError, ValueError, OverflowError):
            return default
        return number if math.isfinite(number) else default
    if isinstance(default, str):
        return default if isinstance(value, (dict, list)) else str(value)
    if isinstance(default, list):
        return [str(item) for item in value] if isinstance(value, list) else default
    return value


def _recent_from_dict(data: Any) -> RecentConfig:
    """Baut `RecentConfig` defensiv: nur nicht-leere Strings, auf MAX_RECENT gekürzt.

    Die Listen werden von der App geschrieben, können aber von Hand editiert
    worden sein — kaputte Einträge dürfen den Start nicht kippen.
    """

    def clean(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [item.strip() for item in value if isinstance(item, str) and item.strip()][
            :MAX_RECENT
        ]

    if not isinstance(data, dict):
        return RecentConfig()
    return RecentConfig(logs=clean(data.get("logs")), images=clean(data.get("images")))


# Erste Zeile jeder geschriebenen Config. Sie steht in `save` und nicht bloß in
# `config.example.yaml`, weil `yaml.safe_dump` die Datei beim Auto-Save komplett
# neu schreibt: ein nur in der Vorlage stehender Hinweis wäre nach der ersten
# Änderung im Programm verschwunden — also genau dann, wenn er noch gilt.
#
# Vier Werte haben deshalb bewusst gar keinen Weg mehr, geändert zu werden:
# `default_via`, `page_orientation`, `static_footer` und `program_id` besitzen
# kein Eingabefeld (siehe `gui/app._gather_config`, das sie aus der geladenen
# Config übernimmt). Sie gelten als Programmkonstanten, die zufällig hier liegen
# — vom Nutzer so entschieden. Wer einen davon bedienbar machen will, braucht ein
# Widget; ihn „einfach in der Datei zu ändern" widerspricht der Zeile darüber.
CONFIG_HEADER = "# Diese Datei verwaltet das Programm selbst — bitte nicht von Hand bearbeiten.\n"


def load(path: str | Path) -> AppConfig:
    """Lädt die YAML-Config und füllt fehlende Felder mit Defaults auf.

    Wirft `OSError` (nicht lesbar) oder `ConfigError` (leer/kein YAML/keine
    Zuordnung). Eine **leere** Datei ist ein Fehler, kein „alles Standard":
    `save` schreibt nie eine leere Datei, eine leere ist also abgebrochen
    geschrieben — und still als Standard gelesen, hätte der nächste Auto-Save
    Rufzeichen und Adresse endgültig gelöscht.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path} ist nicht in UTF-8 gespeichert: {exc}") from exc
    if not text.strip():
        raise ConfigError(f"{path} ist leer")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} ist kein gültiges YAML: {exc}") from exc
    if data is None:  # nur Kommentare, z. B. bloß die Kopfzeile
        raise ConfigError(f"{path} enthält keine Einstellungen")
    if not isinstance(data, dict):
        raise ConfigError(f"{path} hat ein unerwartetes Format")

    return AppConfig(
        sender=_from_dict(SenderConfig, data.get("sender")),
        lookup=_from_dict(LookupConfig, data.get("lookup")),
        generation=_from_dict(GenerationConfig, data.get("generation")),
        mostwanted=_from_dict(MostWantedConfig, data.get("mostwanted")),
        appearance=_from_dict(AppearanceConfig, data.get("appearance")),
        recent=_recent_from_dict(data.get("recent")),
        source=_from_dict(SourceConfig, data.get("source")),
        wavelog=_from_dict(WavelogConfig, data.get("wavelog")),
    )


def backup_path(path: str | Path) -> Path:
    """`config.yaml` -> `config.yaml.bak` (die letzte gute Fassung)."""
    path = Path(path)
    return path.with_name(path.name + ".bak")


def damaged_path(path: str | Path) -> Path:
    """`config.yaml` -> `config.yaml.defekt` (Kopie einer unlesbaren Datei)."""
    path = Path(path)
    return path.with_name(path.name + ".defekt")


@dataclass
class LoadResult:
    """Ergebnis von `load_safely`: was geladen wurde und was dabei schiefging."""

    config: AppConfig
    # Für den Anwender formuliert; None = alles in Ordnung.
    problem: str | None = None
    from_backup: bool = False


def load_safely(path: str | Path, fallback: str | Path | None = None) -> LoadResult:
    """Lädt `path`, bei Defekt die Sicherung `.bak`, sonst `fallback`/Defaults.

    Nie eine Ausnahme: der Programmstart darf an einer Datei nicht scheitern.
    Eine defekte Datei wird vorher nach `.defekt` kopiert — der nächste
    Auto-Save überschreibt sie, und so bleibt nachvollziehbar, was drin stand.
    """
    path = Path(path)
    if not path.exists():
        if fallback is not None and Path(fallback).exists():
            try:
                return LoadResult(load(fallback))
            except (OSError, ConfigError) as exc:
                logger.warning("Beispiel-Config nicht lesbar: %s", exc)
        return LoadResult(AppConfig())

    try:
        return LoadResult(load(path))
    except (OSError, ConfigError) as exc:
        reason = str(exc)
    logger.warning("Config nicht lesbar: %s", reason)
    try:
        shutil.copy2(path, damaged_path(path))
    except OSError:
        pass

    bak = backup_path(path)
    if bak.exists():
        try:
            config = load(bak)
        except (OSError, ConfigError) as exc:
            logger.warning("Auch die Sicherung ist nicht lesbar: %s", exc)
        else:
            return LoadResult(
                config,
                problem=(
                    f"Die Einstellungen ({path.name}) waren beschädigt. Die letzte "
                    f"Sicherung ({bak.name}) wurde geladen. Die beschädigte Datei "
                    f"liegt als {damaged_path(path).name} daneben."
                ),
                from_backup=True,
            )
    return LoadResult(
        AppConfig(),
        problem=(
            f"Die Einstellungen ({path.name}) waren beschädigt und es gibt keine "
            f"lesbare Sicherung. Das Programm startet mit leeren Angaben. Die "
            f"beschädigte Datei liegt als {damaged_path(path).name} daneben."
        ),
    )


def save(config: AppConfig, path: str | Path) -> None:
    """Schreibt die Config als YAML, mit der Warnung als erster Zeile.

    Atomar (`atomic_write_text`). Vorher wird die bisherige Datei als `.bak`
    gesichert — aber nur, wenn sie selbst lesbar ist: eine kaputte Datei darf
    die letzte gute Sicherung nicht überschreiben.
    """
    text = CONFIG_HEADER + yaml.safe_dump(asdict(config), allow_unicode=True, sort_keys=False)
    path = Path(path)
    if path.exists():
        try:
            load(path)
        except (OSError, ConfigError):
            pass
        else:
            try:
                shutil.copy2(path, backup_path(path))
            except OSError as exc:  # Sicherung ist Kür, Speichern Pflicht
                logger.warning("Config-Sicherung nicht angelegt: %s", exc)
    atomic_write_text(path, text)

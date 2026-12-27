"""Fehler aus der Gesamtprüfung vom 27.12.2026: je Fund ein Test (ohne Tk)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import requests
from PIL import Image

from qslcards import config as cfg
from qslcards.controllers.wavelog_flow import WavelogFlow
from qslcards.fileio import staged_output
from qslcards.logbook import adif, parse_file
from qslcards.logbook.text import decode_log
from qslcards.lookup import ChainedLookup, HamQTHClient, LookupCache, LookupResult
from qslcards.pdf import generator, layout_back, layout_front
from qslcards.wavelog.client import (
    MAX_NETWORK_ERRORS,
    PaperQslMark,
    WavelogClient,
    WavelogError,
)

ADIF = "<eoh><call:6>DL1ABC<qso_date:8>20260101<time_on:4>1200<name:6>Müller<qth:4>Köln<eor>"


# ------------------------------------------------------------ Logdateien
def test_negative_field_length_does_not_hang(monkeypatch):
    """`<X:-9>` setzte den Cursor zurück: Endlosschleife, Fenster eingefroren."""

    class Limited(bytes):
        calls = 0

        def find(self, *args):
            Limited.calls += 1
            assert Limited.calls < 100, "Endlosschleife"
            return super().find(*args)

    class Text(str):
        def encode(self, *args, **kwargs):
            return Limited(super().encode(*args, **kwargs))

    qsos = adif.parse_text(Text("<eoh><call:6>DL1ABC<x:-9>abc<eor>"))
    assert [q.call for q in qsos] == ["DL1ABC"]


@pytest.mark.parametrize("encoding", ["cp1252", "utf-16"])
def test_logs_in_other_encodings_keep_their_umlauts(tmp_path: Path, encoding):
    path = tmp_path / "log.adi"
    path.write_bytes(
        ADIF.replace("6>Mü", "7>Mü" if encoding == "utf-16" else "6>Mü").encode(encoding)
    )
    (qso,) = parse_file(path)
    assert qso.name == "Müller"


def test_utf8_with_one_broken_character_stays_utf8():
    text, encoding = decode_log("Köln Müller ".encode() + b"\xc3 Ende")
    assert encoding == "utf-8" and "Köln Müller" in text


# ------------------------------------------------------------ Einstellungen
def test_config_in_wrong_encoding_falls_back_instead_of_crashing(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_bytes("sender:\n  name: Müller\n".encode("latin-1"))
    assert "beschädigt" in (cfg.load_safely(path).problem or "")


def test_config_values_get_the_expected_type(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text(
        "sender:\n  callsign: null\n  waz: 14\n"
        "generation:\n  via_cut: abc\n  via_priority: B\n  qr_code: ja\n"
        "  print_margin_top: .inf\n"
        "mostwanted:\n  top: '50'\n",
        encoding="utf-8",
    )
    config = cfg.load(path)
    assert config.sender.callsign == "" and config.sender.waz == "14"
    assert config.generation.via_cut == 2
    assert config.generation.via_priority == ["B", "D", "Q", "L"]
    assert config.generation.qr_code is False
    assert config.generation.print_margin_top == 0.0
    assert config.mostwanted.top == 50


# ------------------------------------------------------------ Lookup
class _Offline:
    def get(self, *_args, **_kwargs):
        raise requests.ConnectionError("weg")


def test_network_failure_is_not_cached_as_not_found(tmp_path: Path):
    """Ein kurzer Netzausfall galt sonst 180 Tage lang als „nicht gefunden"."""
    cache = LookupCache(tmp_path / "cache.json")
    chain = ChainedLookup([HamQTHClient("u", "p", http=_Offline())], cache)
    assert chain.lookup("DL1ABC") is None
    assert chain.last_failed
    assert cache.get("DL1ABC") is None


def test_forced_refresh_without_network_keeps_the_known_result(tmp_path: Path):
    cache = LookupCache(tmp_path / "cache.json")
    cache.set("DL1ABC", LookupResult(call="DL1ABC", name="Hans", source="qrz"))
    chain = ChainedLookup([HamQTHClient("u", "p", http=_Offline())], cache)
    result = chain.lookup("DL1ABC", force=True)
    assert result is not None and result.name == "Hans"
    assert cache.get("DL1ABC") is not None


# ------------------------------------------------------------ Wavelog
def test_marking_stops_when_the_server_is_gone(monkeypatch):
    client = WavelogClient("https://log.example.org", "token", sleep=lambda _s: None)
    asked: list[str] = []

    def gone(mark, _date=""):
        asked.append(mark.qso_id)
        raise WavelogError("nicht erreichbar")

    monkeypatch.setattr(client, "mark_paper_sent", gone)
    done, errors = client.mark_many([PaperQslMark(str(i)) for i in range(50)])
    assert done == [] and len(asked) == MAX_NETWORK_ERRORS
    assert "Abgebrochen" in errors[-1]


def test_loaded_qsos_belong_to_one_instance(tmp_path: Path):
    flow = WavelogFlow(lambda fn, *a: fn(*a), lambda: str(tmp_path / "sent.json"))
    assert flow.same_instance("https://a.example.org")  # noch nichts geladen
    flow.prepare_load([], "https://a.example.org")
    assert flow.same_instance("a.example.org/")
    assert not flow.same_instance("https://b.example.org")


# ------------------------------------------------------------ PDF und Bild
def test_failed_output_keeps_the_previous_file(tmp_path: Path):
    target = tmp_path / "karten.pdf"
    target.write_text("alt")
    with pytest.raises(RuntimeError), staged_output(target) as tmp:
        tmp.write_text("halb")
        raise RuntimeError
    assert target.read_text() == "alt"
    assert os.listdir(tmp_path) == ["karten.pdf"]


def test_generate_reports_a_failed_address_export(tmp_path: Path, monkeypatch):
    def locked(*_args):
        raise PermissionError("gesperrt")

    monkeypatch.setattr(generator, "_export_addresses", locked)
    front = tmp_path / "front.png"
    Image.new("RGB", (20, 10)).save(front)
    config = cfg.AppConfig()
    config.lookup.address_export = True
    warnings: list[str] = []
    (pdf,) = generator.generate([], config, front, tmp_path / "k.pdf", warn_cb=warnings.append)
    assert pdf.exists() and "gesperrt" in warnings[0]


def test_phone_photo_is_turned_upright(tmp_path: Path):
    path = tmp_path / "handy.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # gespeichert liegend, anzuzeigen um 90° gedreht
    Image.new("RGB", (40, 20)).save(path, exif=exif)
    with layout_front.upright_image(path) as turned:
        assert Image.open(turned).size == (20, 40)
    assert not Path(turned).exists()


def test_normal_photo_is_passed_through_unchanged(tmp_path: Path):
    path = tmp_path / "bild.jpg"
    Image.new("RGB", (40, 20)).save(path)
    with layout_front.upright_image(path) as same:
        assert same == str(path)


def test_replaced_image_gets_its_new_size(tmp_path: Path):
    path = tmp_path / "bild.png"
    Image.new("RGB", (40, 20)).save(path)
    assert layout_front._image_size(str(path)) == (40, 20)
    Image.new("RGB", (300, 500)).save(path)
    assert layout_front._image_size(str(path)) == (300, 500)


def test_unwritable_target_names_the_target_not_the_temp_file(tmp_path: Path):
    target = tmp_path / "gibtsnicht" / "karten.pdf"
    with pytest.raises(OSError) as info, staged_output(target) as tmp:
        tmp.write_text("x")
    assert str(info.value) == f"Den Ordner „{target.parent}“ gibt es nicht."


def test_qr_modules_are_complete():
    modules = layout_back._qr_modules("From: DL1ABC To: DK2XYZ")
    assert {len(row) for row in modules} == {len(modules)}
    assert modules[0][:7] == [True] * 7 and modules[0][7] is False  # Suchmuster oben links

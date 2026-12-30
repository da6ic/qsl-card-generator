# Änderungen

Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/).
Versionsnummern setzt `scripts/release.py`, nie die Hand.

## [0.4.4] – 2026-12-30

### Neu
- **Frontbild per Drag & Drop**: die Bilddatei einfach auf den Bereich „Frontbild"
  ziehen. Was kein lesbares Bild ist, wird gemeldet und ersetzt das bisherige nicht.
- **„PDF erzeugen" unten rechts** in der Leiste, an der Stelle von „Weiter" —
  im letzten Schritt muss man nicht mehr danach suchen.
- **Die Oberfläche passt sich der Fenstergröße an**: Texte brechen um, Bereiche
  rücken untereinander, auch im kleinsten Fenster (440 × 360) wird nichts
  abgeschnitten.

### Behoben
- **Handbuch im dunklen Farbschema lesbar.** Markierter Text wurde ohne Fokus
  auf hellgrauem Grund mit heller Schrift gezeigt, also unsichtbar: nach einem
  Klick ins Handbuch stand dort eine helle Fläche nur mit Überschriften und
  Verweisen. Die Markierung hat jetzt in beiden Schemata die Auswahlfarbe.
- **Handbuch springt nicht mehr nach oben.** Zog man beim Anklicken die Maus
  ein Stück über den Rand, scrollte das Handbuch von selbst bis zum Anfang und
  markierte dabei alles.
- Release: `SHA256SUMS.txt` enthält jetzt auch die macOS-Dateien (`.dmg`, `.zip`).
- **Abgebrochener Lookup**: nicht mehr abgefragte Stationen standen still auf
  „Büro, Drucken: Ja". Jetzt zeigen sie Via „offen" und werden erst gedruckt,
  wenn sie nachgeholt oder von Hand freigegeben sind.
- QSOs mit `QSL_SENT = I` („ignorieren") bekommen keine Karte mehr. `N` wird
  weiter gedruckt, weil Wavelog es bei jedem neuen QSO setzt.
- Menüleiste unter Tk 8.6: kein leerer Abreiß-Eintrag mehr.
- Installation aus der Quelle (`install-from-source.sh`): löscht nur noch, was sie
  selbst angelegt hat (ein falsches `INSTALL_DIR` konnte fremde Ordner treffen),
  prüft rsync und Python ≥ 3.11 vorab, behält `config.yaml.defekt` beim Update und
  schreibt ein Protokoll („Hilfe ▸ Protokoll anzeigen").
- Wavelog: Frequenzen im 630-m- und 2200-m-Band standen in Hz auf der Karte.
- **Wavelog: Markieren in der falschen Instanz.** Wurde die Adresse nach dem Laden
  geändert, gingen die Markierungen an die neue Adresse und trafen dort fremde
  QSOs. Jetzt wird das abgelehnt, bis die QSOs neu geladen sind.
- **Netzausfall beim Lookup**: die betroffenen Stationen galten 180 Tage lang als
  „nicht gefunden". Jetzt werden sie nicht gemerkt, die Statuszeile nennt ihre
  Zahl und „Neu abrufen" versucht es noch einmal; schon Bekanntes bleibt dabei.
- Ein fehlerhaftes ADIF mit negativer Feldlänge fror das Programm ein.
- Logs in Windows-1252 oder UTF-16: Umlaute und Feldlängen stimmen jetzt.
- Eine `config.yaml` in falschem Zeichensatz oder mit unpassenden Werten bringt
  den Start nicht mehr zum Absturz.
- Schließen direkt nach einer Eingabe verlor diese Eingabe.
- PDF: scheitert das Erzeugen, bleibt die bisherige Datei erhalten statt einer
  halben. Ist sie noch in einem anderen Programm geöffnet, sagt die Meldung das.
- Frontbild: Handyfotos mit vermerkter Drehung liegen nicht mehr auf der Seite;
  ein unter demselben Namen ersetztes Bild bekommt die richtigen Maße.
- Konnte die Adressliste (CSV) nicht gespeichert werden, erscheint ein Hinweis.
- Markieren bricht nach drei Netzfehlern in Folge ab, statt je QSO 20 s zu warten.
- **Vorschau: Änderungen von Hand gingen verloren**, sobald man danach QR-Code,
  Kartenmodus, PSE/TNX oder „Schon gesendete anzeigen" umschaltete oder „Neu
  abrufen" drückte — abgewählte Karten wurden wieder mitgedruckt. Jetzt bleiben
  Drucken, Via, Manager und Remarks erhalten, bis ein Log neu geladen wird.
- Ohne Schlüsselbund war der Text neben dem Häkchen im schmalen Fenster
  abgeschnitten; dort steht jetzt kurz „Kein Schlüsselbund".
- Zwei schnelle Klicks auf „Drucken" schalten zweimal um statt nur einmal.
- Mikrowellenbänder (auch QO-100): das Band fehlte im QR-Code, und bei Logs ohne
  Frequenz blieb die Spalte FREQ leer.
- Schritt 4: der Auswahlpfeil der Most-Wanted-Kategorie war abgeschnitten.
- **Optik**: Knöpfe haben wieder einen sichtbaren Rand (im hellen Thema waren
  „Zurück" und „Durchsuchen…" weiß auf weiß), leere Kästchen und ausgegraute Zeilen
  sind besser zu erkennen, Trennlinien und Handbuch-Rahmen nicht mehr schwarz bzw.
  weiß, aufgeklappte Menüs heben sich vom Fenster ab. Scrollbalken erscheinen nur
  noch, wenn etwas zu scrollen ist, und sehen nicht mehr zweigeteilt aus.
- Menü unter Windows/Linux: „Strg+Umschalt+R" statt „Ctrl+Shift+R". Fehlende oder
  gesperrte Dateien werden auf Deutsch gemeldet statt mit „[Errno 2] …".
- „Config automatisch gespeichert" verdeckt keine Fehlermeldung mehr; der Hinweis
  neben „Weiter" verschwindet, sobald das Fehlende eingetragen ist.
- Linux: Strg+A wählt im Eingabefeld alles aus (sprang nur an den Zeilenanfang).
- Gibt es den Zielordner nicht oder ist er schreibgeschützt, sagt die Meldung das
  auf Deutsch.
- Eine zu lang eingefügte Bemerkung wird auf 80 Zeichen gekürzt statt verworfen.

### Geändert
- Gebaut wird jetzt auf GitLab; die Releases erscheinen auch auf GitHub und
  git.darc.de. Das Mac-Programm und die Paketquelle für apt/dnf kommen weiter von
  GitHub, für Anwender ändert sich nichts.
- **„PDF erzeugen" steht im letzten Schritt unten rechts**, an derselben Stelle wie
  sonst „Weiter".
- **Die Oberfläche passt sich der Fenstergröße an**: Texte brechen um, Blöcke
  rutschen bei wenig Breite untereinander, die Vorschautabelle bekommt bei Bedarf
  einen waagerechten Scrollbalken. Das Fenster lässt sich bis 440 × 360
  verkleinern und startet nie größer als der Bildschirm.
- PDF mit QR-Code entsteht etwa dreimal so schnell.
- Rückfrage vor dem Markieren in Wavelog nennt bei vielen QSOs die Dauer.
- Lizenztext der DejaVu-Schriften liegt bei.
- Intern: mypy in der CI, feste Versionen für die Release-Builds
  (`packaging/requirements-lock.txt`), CLAUDE.md bereinigt.

## [0.4.3] – 2026-11-29

### Behoben
- **AppImage startet auf Fedora Kinoite** (und anderen schlanken Systemen):
  libXft und libXrender liegen jetzt im AppImage. Vorher brach es dort ohne
  Fenster und ohne Meldung ab.
- **Tabelle, Schrittleiste und Titel in der richtigen Schrift.** Die eigenen
  Schriften des Assistenten wurden gleich nach dem Anlegen wieder gelöscht;
  unter Linux stand dort deshalb eine große Proportionalschrift statt der
  Festbreite.
- Zustellwege-Liste: kein schwarzer Doppelrand mehr, Text mit Abstand zum Rand.
- Handbuch: *kursiv* wird dargestellt statt mit Sternchen.
- Frontbild: ein von Hand eingetippter Pfad zeigt jetzt auch die Vorschau.
- Vorschau: die Spalte „Remarks" wächst mit dem Fenster, Bemerkungen werden
  nicht mehr nach 20 Zeichen abgeschnitten.
- Hinweis „PDF erzeugt" (wenn die PDF nicht von selbst aufgeht): Ordner und
  Dateinamen stehen auf eigenen Zeilen statt mitten im Namen umbrochen, ohne
  technische Fehlermeldung.
- Linux-tar.gz: enthielt noch das Tk ohne Xft (Pixelschrift), weil es vor dem
  Tausch gepackt wurde. Der Release-Workflow packt es danach neu.

## [0.4.2] – 2026-11-27

### Behoben
- **Linux: keine Pixelschrift mehr.** Das mitgelieferte Tk war ohne Xft gebaut,
  unter X11 gab es nur Kern-Schriften ohne Kantenglättung. Der Release-Workflow
  baut Tk 9.0.4 jetzt mit Xft (`packaging/linux/tk_xft.sh`); .deb und .rpm
  hängen dafür von libX11, libXft und fontconfig ab.

## [0.4.1] – 2026-11-27

### Neu
- **Windows-Installer** (`…-windows-x64-setup.exe`, Inno Setup,
  `packaging/windows/installer.iss`): ohne Adminrechte, Startmenü-Eintrag,
  Deinstallation über *Apps*, Update über die alte Fassung. Er **ersetzt** das
  Windows-ZIP im Release: herunterladen, doppelklicken, fertig.

### Doku
- README: Abschnitt „Installation" mit Installer, apt-/dnf-Befehlen, AppImage
  und macOS; Release-Workflow und die Dateien eines Releases beschrieben.
- Handbuch, Kapitel „Installieren und weitergeben": Installer, apt, dnf, AppImage.
- `packaging/windows/README.md`: PyInstaller ≥ 6.22 statt `develop`.

## [0.4.0] – 2026-11-26

Freigegeben nach dem Test gegen eine echte Wavelog-Instanz. Erste Fassung, die
der Release-Workflow für Windows, macOS und Linux baut.

### Neu
- **Release-Workflow** (`.github/workflows/release.yml`): ein Tag `vX.Y.Z`
  baut Windows (ZIP), macOS (DMG + ZIP), Linux (AppImage, .deb, .rpm, tar.gz)
  mit Tcl/Tk 9 und legt sie als GitHub-Release ab. Dazu ein signiertes
  **APT-/DNF-Repository auf GitHub Pages** (`packaging/repo/`), Installation per
  `apt install`/`dnf install qsl-karten-generator`.
- **Schritt-Assistent** statt einer langen Seite, sechs Schritte: Quelle,
  Absender, Abfrage, Gestalten, Prüfen, Druck. Farbschema aus einer Grundfarbe
  abgeleitet, hell und dunkel.
- **Wavelog als Quelle** (API v2): Stationen laden, QSOs eines Standorts holen,
  nach dem Druck „Papier-QSL gesendet" setzen (mit Rückfrage, auch später über
  „Jetzt markieren", auch nach Neustart). API-Key optional im Schlüsselbund.
- **DARC-QR-Code** auf der Rückseite (Schalter beim Druckmodus).
- **Schon gesendete QSLs** (`QSL_SENT = Y`, auch aus ADIF) bekommen keine Karte;
  „Schon gesendete anzeigen" in der Vorschau erlaubt einen bewussten Nachdruck.
- Lookup: **Abbrechen**-Knopf, Fortschritt mit Restzeit.
- QRZ-/HamQTH-Zugänge optional **im Schlüsselbund** merken (Standard: aus).
- `scripts/wavelog_check.py`: prüft eine echte Wavelog-Instanz (Felder,
  `qsl_sent`), markiert auf Wunsch genau ein QSO.
- CI für GitLab und GitHub (Tk 9, ruff, black, pytest unter Xvfb).

### Behoben
- Gebündeltes Programm startete nicht mehr („No module named
  'reportlab.graphics.barcode.code128'"): der QR-Code zieht alle Barcode-Module
  dynamisch nach, die Spec nimmt sie jetzt mit. Linux-Bündel mit einem Python
  aus python-build-standalone (uv) bekommen `libtcl9.0.so`/`libtcl9tk9.0.so`
  ausdrücklich mit — PyInstaller fand sie dort nicht.
- HamQTH-/QRZ-**Passwörter standen bei Netzfehlern im Protokoll** (aus der URL
  in der Fehlermeldung). Jetzt maskiert; ein Filter am Protokoll fängt den Rest.
  Wer eine alte `qslcards.log` hat, sollte sie löschen.
- **Kaputte `config.yaml`** brachte den Start zum Absturz, eine leere löschte
  beim nächsten Speichern alle Absenderdaten. Jetzt: atomar speichern,
  `config.yaml.bak`, beim Laden Rückfall auf die Sicherung mit Hinweis.
- **Log-Wechsel während eines Lookups**: das neue Log wurde nie nachgeschlagen
  und bekam Ergebnisse des alten. Jetzt wird der alte Lauf abgebrochen und das
  neue Log nachgeschlagen.
- `wavelog_sent.json` und Lookup-Cache werden atomar geschrieben; eine kaputte
  Liste wird gemeldet und nie still durch eine leere ersetzt.
- Karten über **eQSL/LoTW** wurden in Wavelog als Papier-QSL markiert.
- Wavelog: bei **429** wird gewartet statt abgebrochen, Abstand zwischen den
  Markierungen, Statuscodes statt Textsuche, abgelaufener Token wird benannt,
  Seitenlimit gegen Endlosschleife, `index.php` optional, Warnung bei `http://`
  ins Internet, Datumsfelder werden lokal geprüft.

### Geändert
- Die Vorschau hat einen eigenen Schritt und nutzt die ganze Höhe (kein
  doppelter Scrollbalken mehr).
- Fehlende Pflichtangaben: kein Popup mehr, die Leiste unten nennt sie.
- `Bild.jpg` (3,2 MB) aus dem Repository entfernt, kleines Beispielbild unter
  `docs/`.
- Intern: `gui/app.py` aufgeteilt (1.943 -> ~950 Zeilen). Zustand, Lookup,
  Most Wanted, Wavelog, Druck und config.yaml laufen ohne Tk
  (`qslcards/controllers/`, eigene Tests ohne Xvfb); Feld<->Config-Abbildung in
  `gui/config_form.py`; die Fensterteile in `gui/app_cards.py`,
  `app_lookup.py`, `app_wavelog.py`, `app_print.py`; dazu `gui/desktop.py`,
  `gui/scrollframe.py`, `gui/steps.py`.

## [0.3.1]
Stand vor QR-Code, Assistent und Wavelog (Commit `2f9936f`).

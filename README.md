# Linux Virenscanner

ClamAV-basierte PyQt6-GUI für Linux. Diese Version ist in ein Python-Paket
und unterstützt Deutsch/Englisch mit Sprachumschaltung direkt in der App.

📖 **Ausführliche Bedienungsanleitung:** [ANLEITUNG.md](ANLEITUNG.md) (Deutsch) · [MANUAL.md](MANUAL.md) (English)

Dieselbe Anleitung ist auch **direkt in der App** über den Tab **HILFE**
abrufbar – automatisch in der gerade aktiven Sprache.

Dieses README beschreibt den technischen Aufbau des Codes; die
Anleitung/Manual richtet sich an Anwender und erklärt jede Funktion im
Detail.

## 🖼️ Screenshots

![Virenscanner Deutsch](screenshots/virenscan-de.webp)

![Virenscanner englisch](screenshots/virenscan-en.webp)

---

## Starten

```bash
python3 virenscan.py
```

Voraussetzung: der Ordner `virenscan_app/` liegt im selben Verzeichnis wie
`virenscan.py`. Alternativ direkt als Modul:

```bash
python3 -m virenscan_app
```

Abhängigkeit: `PyQt6` (`pip install PyQt6 --break-system-packages`) sowie
`PyQt6-Qt6`/`PyQt6-sip` werden automatisch mitinstalliert.
Für den Ordner-Auswahl-Icon-Rendering wird zusätzlich `PyQt6-SVG` genutzt
falls separat paketiert (auf den meisten Systemen bereits Teil von PyQt6).

## Kommandozeile und Dateimanager

```bash
virenscanner PFAD…                 # SCAN-Tab öffnen und Pfad eintragen
virenscanner --scan PFAD…          # sofort scannen
virenscanner --headless-scan PFAD… # Scan ohne Fenster (so laufen geplante Scans; Exit 0/1/2)
virenscanner --install-integration # Rechtsklick-Menü einrichten (Dolphin, Nemo, Nautilus, Caja)
virenscanner --remove-integration
```

Das Rechtsklick-Menü „Mit Virenscanner prüfen“ ruft `virenscanner --scan %F`
auf. Die Vorlagen liegen in `virenscan_app/resources/filemanager/`; das
Makefile installiert die Einträge für Dolphin und Nemo systemweit
(`share/kio/servicemenus`, `share/nemo/actions`), für Nautilus und Caja
(Skripte, kein systemweiter Ordner) und für Einzelbenutzer sorgt
`virenscanner --install-integration` bzw. der Button im Tab EINSTELLUNGEN.
Für Thunar: *Bearbeiten → Benutzerdefinierte Aktionen* mit dem Befehl
`virenscanner --scan %F`.

## Installation

```bash
python3 -m pip install .            # installiert den Befehl "virenscanner" (PyQt6 wird mitgezogen)
sudo make install-data              # Menüeintrag + Icon (data/virenscanner.desktop, hicolor-Icon)
```

Für Distributionspakete (PKGBUILD, `.deb`, `.spec`) gibt es ein Makefile mit
`PREFIX` und `DESTDIR`:

```bash
make install DESTDIR="$pkgdir" PREFIX=/usr
```

Voraussetzung ist Python ≥ 3.10 (der Code nutzt `X | None` in Signaturen).
Auf Distributionen mit PyQt6 aus den Paketquellen kann statt pip das
Distributionspaket verwendet werden; `pip install --no-deps .` lässt es dann
unberührt.

Der Menüeintrag verweist auf den Befehl `virenscanner`
(`[project.gui-scripts]` in `pyproject.toml`). Die Version steht nur an einer
Stelle: `virenscan_app/__init__.py`.

### Arch Linux (PKGBUILD)

```bash
make sdist                                   # erzeugt dist/virenscanner-<Version>.tar.gz
cp dist/virenscanner-*.tar.gz packaging/arch/
cd packaging/arch && updpkgsums              # trägt die Prüfsumme ein
makepkg -si                                  # baut und installiert das Paket
```

Die PKGBUILD baut mit `python-build`/`python-installer`, führt im Schritt
`check()` nur die Logik-Tests aus (`VIRENSCAN_TEST_STUBS=1`, ohne GUI) und
installiert zusätzlich Menüeintrag, Icon und AppStream-Metainfo. Als
Abhängigkeiten stehen `python-pyqt6`, `qt6-svg` und `clamav` drin;
`polkit`, `libnotify`, `xdg-utils` und `cronie` sind optional. Für das AUR
muss unter `source=` eine feste Download-URL eingetragen werden (siehe
Kommentar in der Datei) und `makepkg --printsrcinfo > .SRCINFO` laufen.

## Tests

```bash
python3 -m unittest discover -s tests -t .     # braucht nur die Standardbibliothek
python3 -m pytest                               # alternativ, falls pytest installiert ist
```

Die Suite (rund 300 Tests) läuft **ohne** PyQt6 und ohne Display: Fehlt PyQt6,
setzt `tests/__init__.py` Attrappen ein. Getestet werden Pfade und Befehle,
Quarantäne, Zeitpläne, Distributionserkennung, Layout-Rechnung,
Übersetzungen (de/en deckungsgleich) und die Paketierung. Ist PyQt6
installiert, laufen zusätzlich die GUI-Smoke-Tests (`test_gui_smoke.py`,
`QT_QPA_PLATFORM=offscreen`). Die Befehle werden dabei nie wirklich als Root
ausgeführt; Systemprogramme wie `systemctl`, `crontab` oder `pkexec` werden
durch Attrappen ersetzt.

Eine GitHub-Actions-Konfiguration (`.github/workflows/tests.yml`) führt die
Logik-Tests in Containern von Debian, Fedora, Arch und openSUSE aus, die
GUI-Tests mit echtem PyQt6 sowie einen Paket-Build.

## Struktur

```
virenscan.py              Dünner Launcher (wie gewohnt aufrufbar)
pyproject.toml            Paket-Metadaten, Befehl "virenscanner"
Makefile                  install / install-data / uninstall / test (PREFIX, DESTDIR)
data/virenscanner.desktop Menüeintrag
tests/                    Test-Suite (unittest, auch unter pytest lauffähig)
virenscan_app/
├── __init__.py
├── __main__.py           ermöglicht `python3 -m virenscan_app`
├── main.py                Einstiegspunkt: Sprache laden, Setup-Check, MainWindow
├── config.py              ~/.config/virenscan/config.json
├── i18n.py                Übersetzungssystem – tr(key, **kwargs)
├── lang/
│   ├── de.json            alle deutschen UI-Texte
│   └── en.json            alle englischen UI-Texte
├── theme.py                Design-Tokens (hell/dunkel, zur Laufzeit umschaltbar) & Stylesheet
├── icons.py                Ordner-Icon (SVG) für Browse-Buttons
├── system_utils.py         sudo/pkexec, Pfad-Validierung, Log-Rotation, …
├── distro.py                Distributions-Erkennung, Paket-Tabellen, Tool-Check
├── workers.py               QThread-Hintergrundarbeiter (Scan, Cache)
├── dialogs.py                SetupDialog (Ersteinrichtung), UsbSelectDialog
├── widgets.py                TerminalWidget
├── cache_defs.py             Cache-Verzeichnis-Definitionen (nur echte Caches löschen)
├── quarantine.py             Quarantäne: Metadaten, Rechte, Wiederherstellen, Umzug
scan_result.py            Ergebnis eines Scans (Zusammenfassung, Funde, Meldungstext)
headless.py               Scan ohne Fenster für geplante Scans (Quarantäne, Meldungen)
onaccess.py               Echtzeitschutz (clamonacc): Prüfung, Konfiguration, Dienst, Status, Funde
notify.py                 Meldungen per Webhook und E-Mail
exclusions.py             Ausschlüsse: Ordnernamen (abschaltbar), Prüfung von Whitelist-Einträgen
window_state.py           Gespeicherter Fensterzustand, Tastenkürzel
cli.py / integration.py   Kommandozeile und Rechtsklick-Menü der Dateimanager
├── diagnose.py               Diagnose-Bericht (Fakten sammeln, Hinweise ableiten)
├── resources/
│   └── virenscanner.svg      Programm-Icon
├── help/
│   ├── de.md                 Bedienungsanleitung (Deutsch) für den Tab HILFE
│   └── en.md                 User manual (English) für den Tab HILFE
└── ui/
    ├── main_window.py        MainWindow: Fensterrahmen, Terminal, Sprachwechsel
    ├── tab_scan.py            Tab SCAN + kompletter Scan-Motor
    ├── tab_cache.py           Tab CACHE
    ├── tab_update.py          Tab UPDATE (Signaturen, Daemon, Tool-Status, Diagnose)
    ├── tab_infected.py        Tab QUARANTÄNE (inkl. Wiederherstellen)
    ├── tab_history.py         Tab VERLAUF
    ├── tab_schedule.py        Tab ZEITPLAN (systemd-Timer, ohne systemd: cron)
    ├── onaccess_ui.py         Echtzeitschutz: Einstellungen, Statusanzeige, Überwachung
    ├── tab_whitelist.py       Tab WHITELIST
    ├── tab_settings.py        Tab EINSTELLUNGEN (inkl. Sprachauswahl)
    ├── tab_help.py            Tab HILFE (rendert help/de.md bzw. en.md)
    └── tab_about.py           Tab ÜBER (Version, Autor, Website)
```

`MainWindow` erbt von je einer Mixin-Klasse pro Tab-Datei
(`ScanTabMixin`, `CacheTabMixin`, …). Jede Mixin-Datei ist eigenständig
lesbar und enthält sowohl den UI-Aufbau als auch die zugehörigen
Aktionen des jeweiligen Tabs.

## Sprachsystem

Alle sichtbaren Texte laufen über `tr("schlüssel", **platzhalter)` aus
`virenscan_app/i18n.py`. Die eigentlichen Texte liegen in
`virenscan_app/lang/de.json` und `en.json` – neue Sprachen lassen sich
hinzufügen, indem man eine weitere Datei nach diesem Schema anlegt und
sie in `AVAILABLE_LANGUAGES` in `i18n.py` einträgt.

Die Sprache wird im Tab EINSTELLUNGEN umgeschaltet und sofort wirksam:
Beim Wechsel wird die komplette Oberfläche neu aufgebaut (`MainWindow._rebuild_ui()`),
sodass alle Tabs, Buttons und Meldungen ohne Neustart in der neuen Sprache
erscheinen. Die Wahl wird in `~/.config/virenscan/config.json` unter
`"language"` gespeichert und beim nächsten Start automatisch geladen.

ClamAV selbst liefert seine Ausgaben (OK/FOUND/ERROR) immer auf Englisch –
das Terminal-Widget erkennt daher bewusst sowohl deutsche als auch
englische Schlüsselwörter für die Farbmarkierung.

## Bekannte Absicht bei der Aufteilung

Cache-Einträge (Firefox, Chrome, VS Code, …) und deren Pfade sind in
`cache_defs.py` bewusst **nicht** übersetzt, da es sich um Eigennamen und
technische Pfadangaben handelt, die in beiden Sprachen identisch sind.
Übersetzt werden nur die Gruppenüberschriften (Allgemein/General,
Browser, Entwickler/Developer, …).

## Lizenz

Copyright © Jürg Rechsteiner

Dieses Programm ist freie Software: Sie können es unter den Bedingungen der
**GNU General Public License, Version 3** (SPDX: `GPL-3.0-only`), wie von der
Free Software Foundation veröffentlicht, weitergeben und/oder ändern.

Dieses Programm wird in der Hoffnung verteilt, dass es nützlich ist, aber
**ohne jede Gewährleistung**, auch ohne die implizite Gewährleistung der
Marktgängigkeit oder der Eignung für einen bestimmten Zweck. Details stehen in
der Datei [LICENSE](LICENSE).

Jede Quelldatei trägt eine SPDX-Kennung (`SPDX-License-Identifier:
GPL-3.0-only`); das Python-Paket und die AppStream-Metainfo geben dieselbe
Lizenz an. ClamAV selbst steht unter eigener Lizenz (GPL-2.0) und ist nicht Teil
dieses Pakets.

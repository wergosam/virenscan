# Linux Virenscanner

ClamAV-basierte PyQt6-GUI für Linux. Diese Version ist in ein Python-Paket
aufgeteilt (statt eines einzelnen ~3270-Zeilen-Skripts) und unterstützt
Deutsch/Englisch mit Sprachumschaltung direkt in der App.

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

## Struktur

```
virenscan.py              Dünner Launcher (wie gewohnt aufrufbar)
virenscan_app/
├── __init__.py
├── __main__.py           ermöglicht `python3 -m virenscan_app`
├── main.py                Einstiegspunkt: Sprache laden, Setup-Check, MainWindow
├── config.py              ~/.config/virenscan/config.json
├── i18n.py                Übersetzungssystem – tr(key, **kwargs)
├── lang/
│   ├── de.json            alle deutschen UI-Texte
│   └── en.json            alle englischen UI-Texte
├── theme.py                Design-Token & globales Stylesheet
├── icons.py                Ordner-Icon (SVG) für Browse-Buttons
├── system_utils.py         sudo/pkexec, Pfad-Validierung, Log-Rotation, …
├── distro.py                Distributions-Erkennung, Paket-Tabellen, Tool-Check
├── workers.py               QThread-Hintergrundarbeiter (Scan, Cache)
├── dialogs.py                SetupDialog (Ersteinrichtung), UsbSelectDialog
├── widgets.py                TerminalWidget
├── cache_defs.py             Cache-Verzeichnis-Definitionen
├── help/
│   ├── de.md                 Bedienungsanleitung (Deutsch) für den Tab HILFE
│   └── en.md                 User manual (English) für den Tab HILFE
└── ui/
    ├── main_window.py        MainWindow: Fensterrahmen, Terminal, Sprachwechsel
    ├── tab_scan.py            Tab SCAN + kompletter Scan-Motor
    ├── tab_cache.py           Tab CACHE
    ├── tab_update.py          Tab UPDATE (Signaturen, Daemon, Tool-Status)
    ├── tab_infected.py        Tab QUARANTÄNE
    ├── tab_history.py         Tab VERLAUF
    ├── tab_schedule.py        Tab ZEITPLAN (systemd-Timer)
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

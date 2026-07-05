# Linux Virenscanner – Anleitung

Eine ClamAV-basierte Antiviren-Oberfläche für Linux. Diese Anleitung
beschreibt alle Funktionen im Detail.

*[Read this guide in English → MANUAL.md](MANUAL.md)*

---

## Inhalt

1. [Voraussetzungen](#1-voraussetzungen)
2. [Start](#2-start)
3. [Ersteinrichtung](#3-ersteinrichtung)
4. [Aufbau der Oberfläche](#4-aufbau-der-oberfläche)
5. [Tab UPDATE](#5-tab-update)
6. [Tab CACHE](#6-tab-cache)
7. [Tab SCAN](#7-tab-scan)
8. [Tab QUARANTÄNE](#8-tab-quarantäne)
9. [Tab VERLAUF](#9-tab-verlauf)
10. [Tab ZEITPLAN](#10-tab-zeitplan)
11. [Tab WHITELIST](#11-tab-whitelist)
12. [Tab EINSTELLUNGEN](#12-tab-einstellungen)
13. [Tab ÜBER](#13-tab-über)
14. [Terminal-Ausgabe verstehen](#14-terminal-ausgabe-verstehen)
15. [Sicherheitshinweise](#15-sicherheitshinweise)
16. [Dateien & Speicherorte](#16-dateien--speicherorte)
17. [Problembehandlung](#17-problembehandlung)

---

## 1. Voraussetzungen

- Ein Linux-System (getestet auf Arch/Manjaro, Debian/Ubuntu, Fedora, openSUSE)
- Python 3.10 oder neuer
- PyQt6 (`pip install PyQt6 --break-system-packages`)
- ClamAV (`clamscan`, `freshclam`, optional `clamd`/`clamdscan` für den Daemon-Modus)

Fehlende Programme erkennt die App selbst und bietet im Tab UPDATE bzw.
in der Ersteinrichtung an, sie automatisch über den Paketmanager deiner
Distribution (apt/pacman/dnf/zypper) nachzuinstallieren.

## 2. Start

```bash
python3 virenscan.py
```

oder als Modul:

```bash
python3 -m virenscan_app
```

Der Ordner `virenscan_app/` muss dabei im selben Verzeichnis wie
`virenscan.py` liegen.

## 3. Ersteinrichtung

Beim allerersten Start – oder solange ein **Pflichtprogramm** fehlt
(`clamscan` oder `freshclam`) – erscheint zuerst ein Einrichtungsfenster:

- Es zeigt die erkannte Distribution und den Paketmanager an.
- Alle relevanten Werkzeuge werden mit ✓ (installiert) oder ✗ (fehlt) aufgelistet.
- Über **„Fehlende Pakete installieren"** werden alle fehlenden Programme
  auf einmal per `sudo`/`pkexec` installiert (Passwortabfrage erscheint
  normal über deinen Anmeldedienst).
- **„Überspringen"** öffnet die App auch ohne vollständige Installation –
  Scans funktionieren dann allerdings erst, sobald ClamAV vorhanden ist.
- Sobald alles installiert ist, wechselt der Button zu
  **„Weiter zur App"**.

## 4. Aufbau der Oberfläche

Von oben nach unten:

- **Kopfbereich**: Programmname, Version, sowie rechts der aktuelle
  Scanner-Status (grün = ClamAV gefunden, rot = nicht gefunden).
- **Info-Kacheln**: vier kurze Tipps (Signaturen aktualisieren, Cache
  zuerst leeren, Schnell- vs. Vollscan, Infizierte Dateien).
- **Tab-Leiste**: die neun Arbeitsbereiche (siehe unten).
- **Terminal**: zeigt die Rohausgabe von `clamscan`/`freshclam` in
  Echtzeit, farbcodiert. Erscheint nur bei den Tabs SCAN und CACHE,
  jeweils mit eigenem Terminal-Inhalt.
- **Statusleiste**: aktueller Quarantäne-Pfad (links) und Scan-Status
  (rechts, z. B. BEREIT / LÄUFT / SAUBER / INFIZIERT).

## 5. Tab UPDATE

| Bereich | Funktion |
|---|---|
| **Virensignaturen** | Zeigt das Alter der ClamAV-Datenbank an und aktualisiert sie per `freshclam` über den **„Viren Signaturen jetzt aktualisieren"**-Button. Ein Scan mit veralteten Signaturen erkennt neue Schädlinge nicht – deshalb vor jedem wichtigen Scan einmal aktualisieren. |
| **ClamAV Daemon** | `clamd` läuft als Hintergrunddienst und macht wiederholte Scans deutlich schneller (Signaturen bleiben im Speicher geladen). „Daemon-Status prüfen" zeigt den aktuellen Zustand, „Daemon starten" aktiviert ihn per `systemctl`. |
| **Autostart** | Erstellt einen Eintrag unter `~/.config/autostart/`, damit der Virenscanner beim Login automatisch startet (öffnet sich, scannt aber nicht automatisch – es sei denn, „automatisch aktualisieren" ist in den Einstellungen aktiviert). |
| **Installation prüfen** | Listet alle vom Scanner genutzten Programme (ClamAV, Netzwerk-Tools, Paketmanager, Systemwerkzeuge) mit Status, Pfad und Version. Fehlt ein Programm, erscheint ein **„Reparieren"**-Button, der es gezielt nachinstalliert. Pflichtprogramme (fett markiert als „fehlt!") verhindern den Scan-Betrieb; optionale nicht. |

## 6. Tab CACHE

Zeigt alle auf dem System **tatsächlich vorhandenen** Zwischenspeicher
(Browser, Entwicklertools, Paketmanager, Kommunikations-Apps, Spiele)
mit ihrer aktuellen Grösse. Nicht installierte Programme tauchen gar
nicht erst auf.

- **Alle auswählen / Keine**: markiert alle bzw. keine Checkboxen.
- **Größen aktualisieren**: berechnet die Grössen neu (läuft im
  Hintergrund, blockiert die Oberfläche nicht).
- **Ausgewählte löschen**: fragt vor dem Löschen noch einmal nach und
  leert dann die markierten Ordner. Der allgemeine `~/.cache`-Eintrag
  überspringt bekannte Browser-/App-Unterordner, damit diese nur über
  ihren eigenen, expliziten Eintrag gelöscht werden.

**Warum zuerst Cache leeren?** Browser- und Thumbnail-Caches enthalten
oft zehntausende kleiner Dateien. Ihre Bereinigung vor einem Vollscan
verkürzt die Scandauer spürbar.

## 7. Tab SCAN

Neun vordefinierte Scan-Arten plus ein freier Pfad:

| Button | Was wird gescannt |
|---|---|
| ⚡ Schnellscan | `~/Downloads` |
| 🖥 Downloads + Desktop | beide Ordner in einem Durchgang |
| 📄 Dokumente | `~/Documents` bzw. `~/Dokumente` |
| 🔄 Inkrementell | nur Dateien, die sich seit dem letzten Scan geändert haben (spart bei wiederholten Scans viel Zeit) |
| 🏠 Vollscan Home (parallel) | das komplette Home-Verzeichnis, auf mehrere `clamscan`-Prozesse verteilt (ein Prozess je Unterordner) für deutlich kürzere Laufzeit auf Mehrkern-Systemen |
| 🕐 Letzte 7 Tage | alle Dateien mit Änderungsdatum der letzten Woche |
| ⚙ Ausführbare Dateien | `.sh`, `.exe`, `.msi`, `.deb`, `.rpm`, `.AppImage`, `.jar` sowie alle Dateien mit Ausführungsrecht |
| 📂 Einzelne Datei | Dateiauswahl-Dialog für eine bestimmte Datei |
| 💾 Wechseldatenträger / USB | alles unter `/media` bzw. `/run/media`; bei mehreren Laufwerken erscheint eine Auswahl mit Checkboxen |
| **Benutzerdefinierter Pfad** | eigener Pfad, eingetippt oder per Ordner-Symbol ausgewählt |

**Während des Scans:**
- Der Fortschrittsbalken zeigt den Prozentsatz gescannter Dateien.
- **STOP** bricht den laufenden Scan sofort ab.
- **LOG** speichert die komplette Terminal-Ausgabe als Textdatei.
- **LÖSCHEN** leert nur die Anzeige (keine Auswirkung auf Logs auf der Platte).

Am Ende erscheint eine Zusammenfassung (gescannte Dateien, infizierte
Dateien, Fehler, Dauer) sowie – falls in den Einstellungen aktiviert –
eine Desktop-Benachrichtigung. Infizierte Dateien werden automatisch in
den Quarantäne-Ordner verschoben, nicht gelöscht.

**Root-Rechte:** Der Scanner fordert `sudo`/`pkexec` **nur dann** an,
wenn der aktuelle Benutzer den gewählten Pfad nicht lesen kann (z. B.
Systemordner wie `/etc` oder `/var`). Für das eigene Home-Verzeichnis
ist das nie nötig.

## 8. Tab QUARANTÄNE

Zeigt alle Dateien, die ein Scan als infiziert erkannt und verschoben
hat, mit Grösse und ursprünglichem Ordner.

- **Ordner öffnen**: öffnet den Quarantäne-Ordner im Dateimanager.
- **Ausgewählte löschen** / **Alle löschen**: entfernt die Dateien
  endgültig (mit Sicherheitsabfrage). Es gibt keinen Papierkorb dafür –
  einmal gelöscht ist unwiderruflich weg.

## 9. Tab VERLAUF

Listet alle vergangenen Scan-Protokolle (Datum, Uhrzeit, Dateigrösse).
Ein Klick zeigt den vollen Log-Inhalt im unteren Bereich an, bei
Mehrfachauswahl werden alle gewählten Logs nacheinander angezeigt.
Über die Buttons lassen sich einzelne oder alle Logs löschen.

## 10. Tab ZEITPLAN

Richtet automatische, wiederkehrende Scans über **systemd User-Timer**
ein – läuft auch dann, wenn die App selbst geschlossen ist (sofern die
grafische Sitzung bzw. der Benutzer angemeldet ist).

1. Ziel-Ordner wählen (Textfeld oder Ordner-Symbol).
2. Intervall wählen: Täglich, Wöchentlich (Montag), Wöchentlich
   (Sonntag) oder Stündlich.
3. Uhrzeit festlegen (bei „Stündlich" ohne Bedeutung).
4. **„Timer erstellen"** legt eine `.service`- und `.timer`-Datei unter
   `~/.config/systemd/user/` an und aktiviert sie sofort
   (`systemctl --user enable --now`).

Ergebnisse der geplanten Scans landen automatisch im Tab VERLAUF.
Über die Liste **„Aktive Timer"** lässt sich der Status prüfen
(aktiv/inaktiv) und ein Timer wieder löschen.

## 11. Tab WHITELIST

Trägt Pfade oder Dateimuster ein, die bei **jedem** Scan übersprungen
werden – nützlich bei bekannten Fehlalarmen (z. B. Wine-Präfixe,
virtuelle Maschinen, bestimmte Spiele-Installationsordner).

- Ein vollständiger **Ordnerpfad** wird als `--exclude-dir` übergeben.
- Ein **Muster** wie `*.tmp` wird als `--exclude` übergeben.

Änderungen werden sofort in `~/.config/virenscan/whitelist.txt`
gespeichert und ab dem nächsten Scan berücksichtigt.

## 12. Tab EINSTELLUNGEN

| Bereich | Beschreibung |
|---|---|
| **Pfade** | Speicherort des Quarantäne-Ordners (Standard: `~/Downloads/infected_files`). |
| **Verhalten** | Desktop-Benachrichtigung nach Scan ein-/ausschalten; automatisches Signatur-Update beim Start, wenn die Datenbank älter als X Tage ist; Schwellenwert für die Signatur-Alterswarnung im Tab UPDATE. |
| **Sprache** | Wechselt die komplette Oberfläche sofort zwischen Deutsch und Englisch – ohne Neustart. Die Wahl wird gespeichert und beim nächsten Start automatisch geladen. |
| **Log-Rotation** | Scan-Logs, die älter als die eingestellte Anzahl Tage sind, werden automatisch beim Start gelöscht (Standard: 30 Tage). Über den Button lässt sich die Bereinigung auch sofort auslösen. |

Änderungen an Pfaden/Verhalten/Log-Rotation werden erst nach Klick auf
**„Einstellungen speichern"** übernommen. Die Sprache wechselt hingegen
sofort beim Auswählen.

## 13. Tab ÜBER

Zeigt Programmname, Versionsnummer, eine Kurzbeschreibung, den Autor
(Jürg Rechsteiner) mit anklickbarem Link zu computer-experte.ch sowie
die Lizenz (GNU GPL v3).

## 14. Terminal-Ausgabe verstehen

Die Terminalausgabe ist farblich markiert:

- 🔴 **Rot**: infizierte Datei gefunden (`FOUND` / `INFIZIERT` / `INFECTED` / `VIRUS`)
- 🟠 **Orange**: Fehler oder Warnung (`ERROR` / `FEHLER` / `[!]`)
- 🟢 **Grün**: erfolgreicher Abschluss (`OK` / `CLEAN` / `SAUBER` / `UPDATED` / `✓`)

ClamAV selbst gibt seine Meldungen immer auf Englisch aus (`OK`,
`FOUND`, `ERROR`) – das Terminal erkennt deshalb bewusst sowohl
deutsche als auch englische Schlüsselwörter.

## 15. Sicherheitshinweise

- **Symlinks**: Wird ein Symlink als Scan-Ziel erkannt, fragt die App
  vor dem Scan extra nach, da Symlinks auf unerwartete Orte zeigen
  können.
- **sudo/pkexec**: wird ausschliesslich dann verwendet, wenn der
  aktuelle Benutzer den Zielpfad selbst nicht lesen kann. Für Scans im
  eigenen Home-Verzeichnis ist nie eine Passwortabfrage nötig.
- **Quarantäne statt Löschen**: infizierte Dateien werden verschoben,
  nicht sofort gelöscht – so lässt sich ein Fehlalarm noch prüfen,
  bevor eine Datei endgültig entfernt wird.
- **Pfad-Validierung**: eingegebene Pfade werden auf Existenz und
  (sofern nicht explizit ausserhalb erlaubt) auf Lage innerhalb des
  Home-Verzeichnisses geprüft, um Fehleingaben abzufangen.

## 16. Dateien & Speicherorte

| Inhalt | Pfad |
|---|---|
| Konfiguration | `~/.config/virenscan/config.json` |
| Whitelist | `~/.config/virenscan/whitelist.txt` |
| Scan-Logs | `~/.local/share/virenscan_*.log` |
| Quarantäne (Standard) | `~/Downloads/infected_files/` |
| Autostart-Eintrag | `~/.config/autostart/linux-virenscanner.desktop` |
| Geplante Scans (systemd) | `~/.config/systemd/user/virenscan-*.timer` / `.service` |
| Sprachdateien | `virenscan_app/lang/de.json`, `en.json` |

## 17. Problembehandlung

**„ClamAV nicht gefunden!" im Kopfbereich**
→ Tab UPDATE öffnen, „Installation prüfen" → fehlende Pflichtprogramme
per „Reparieren" nachinstallieren, oder die Ersteinrichtung erneut
durchlaufen lassen (App neu starten).

**Scan bricht sofort mit Fehlercode 127 ab**
→ `clamscan` ist nicht installiert oder nicht im `PATH`. Siehe oben.

**„Signaturen sind X Tage alt"-Warnung**
→ Im Tab UPDATE auf „Viren Signaturen jetzt aktualisieren" klicken.

**Root-Rechte-Abfrage erscheint unerwartet**
→ Der gewählte Pfad liegt ausserhalb dessen, was der aktuelle Benutzer
lesen kann (z. B. ein Systemordner oder eine Datei mit fremdem
Besitzer). Das ist normal und kein Fehler der App.

**Geplanter Scan läuft nicht**
→ Prüfen, ob der Timer aktiv ist (Tab ZEITPLAN, Spalte „aktiv"/
„inaktiv"), sowie ob die systemd User-Instanz beim Abmelden erhalten
bleibt (`loginctl enable-linger $USER`, falls Scans auch ohne aktive
Sitzung laufen sollen).

**Sprache springt nach Neustart zurück auf Deutsch**
→ Sprache wird nur gespeichert, wenn sie über den Tab EINSTELLUNGEN
gewechselt wurde (nicht bei manuellem Löschen der Konfigurationsdatei).

---

*Bei Fragen oder Feedback: Jürg Rechsteiner, [computer-experte.ch](https://computer-experte.ch)*

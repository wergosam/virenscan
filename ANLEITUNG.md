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
`virenscan.py` liegen. Ist das Programm installiert (`pip install .` oder als
Paket), genügt der Befehl `virenscanner`.

**Kommandozeile:**

| Aufruf | Wirkung |
|---|---|
| `virenscanner` | normaler Start |
| `virenscanner PFAD…` | startet, öffnet den Tab SCAN und trägt den Pfad ein |
| `virenscanner --scan PFAD…` | scannt die Dateien und Ordner sofort (so arbeitet das Rechtsklick-Menü) |
| `virenscanner --scan -- -komisch.txt` | `--` beendet die Optionen, für Dateinamen mit führendem `-` |
| `virenscanner --headless-scan PFAD…` | scannt ohne Fenster (so arbeiten die geplanten Scans); Exit-Code 0 = sauber, 1 = Funde, 2 = Fehler |
| `virenscanner --install-integration` | richtet das Rechtsklick-Menü ein (siehe Tab EINSTELLUNGEN) |
| `virenscanner --remove-integration` | entfernt es wieder |
| `virenscanner --version` | zeigt die Version |

Pfade dürfen auch als `file://`-Adresse übergeben werden. Entfernte Adressen
(`smb://`, `sftp://` …) werden abgelehnt, weil nur lokale Dateien gescannt werden
können. Ausdrücklich übergebene Pfade dürfen auch ausserhalb des Home-Ordners
liegen (z. B. ein USB-Stick unter `/run/media/…`). Qt-eigene Optionen wie
`-platform xcb` werden an Qt weitergereicht.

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

- **Kopfbereich**: Programmname sowie rechts der aktuelle
  Scanner-Status (grün = ClamAV gefunden, rot = nicht gefunden). Die
  Version steht im Tab ÜBER.
- **Tab-Leiste**: die zehn Arbeitsbereiche (siehe unten). Wer mit der Maus
  über einen Tab fährt, sieht eine kurze Erklärung und das Tastenkürzel;
  auch alle Schaltflächen und Eingabefelder haben solche Hinweise.
- **Terminal**: zeigt die Rohausgabe von `clamscan`/`freshclam` in
  Echtzeit, farbcodiert. Erscheint nur bei den Tabs SCAN und CACHE,
  jeweils mit eigenem Terminal-Inhalt. Zwischen Tab-Bereich und Terminal
  liegt ein Trenner (Punkte): Er lässt sich mit der Maus ziehen, um mehr
  Platz für die Ausgabe oder für den Tab zu schaffen. Das Programm merkt
  sich die Aufteilung für SCAN und CACHE getrennt.
- **Statusleiste**: aktueller Quarantäne-Pfad (links) und Scan-Status
  (rechts, z. B. BEREIT / LÄUFT / SAUBER / INFIZIERT).

**Tastenkürzel:**

| Kürzel | Aktion |
|---|---|
| `Strg+1` … `Strg+9` | Tab 1 bis 9 (UPDATE, CACHE, SCAN, QUARANTÄNE, VERLAUF, ZEITPLAN, WHITELIST, EINSTELLUNGEN, HILFE) |
| `Strg+0` | Tab ÜBER |
| `F1` | Hilfe |
| `Strg+Q` | Programm beenden |

Beim Beenden speichert das Programm Fenstergrösse, den zuletzt geöffneten Tab
und die Trenner-Position; beim nächsten Start ist alles wie zuvor.

## 5. Tab UPDATE

| Bereich | Funktion |
|---|---|
| **Virensignaturen** | Zeigt das Alter der ClamAV-Datenbank an und aktualisiert sie per `freshclam` über den **„Viren Signaturen jetzt aktualisieren"**-Button. Ein Scan mit veralteten Signaturen erkennt neue Schädlinge nicht – deshalb vor jedem wichtigen Scan einmal aktualisieren. |
| **ClamAV Daemon** | `clamd` läuft als Hintergrunddienst und macht wiederholte Scans deutlich schneller (Signaturen bleiben im Speicher geladen). „Daemon-Status prüfen" zeigt den aktuellen Zustand, „Daemon starten" aktiviert ihn per `systemctl`. |
| **Autostart** | Erstellt einen Eintrag unter `~/.config/autostart/`, damit der Virenscanner beim Login automatisch startet (öffnet sich, scannt aber nicht automatisch – es sei denn, „automatisch aktualisieren" ist in den Einstellungen aktiviert). |
| **Diagnose** | Erstellt einen Bericht über System, ClamAV-Werkzeuge, Signaturen, Konfiguration, Dienste, Rechte (pkexec/sudo/Polkit), SELinux/AppArmor, Zeitpläne und Quarantäne und nennt typische Probleme. Der Bericht enthält keine Benutzernamen und lässt sich mit einem Klick in die Zwischenablage kopieren – praktisch für Fehlermeldungen. |
| **Installation prüfen** | Listet alle vom Scanner genutzten Programme (ClamAV, Netzwerk-Tools, Paketmanager, Systemwerkzeuge) mit Status, Pfad und Version. Fehlt ein Programm, erscheint ein **„Reparieren"**-Button, der es gezielt nachinstalliert. Pflichtprogramme (fett markiert als „fehlt!") verhindern den Scan-Betrieb; optionale nicht. |

Beim Signatur-Update hält das Programm einen laufenden freshclam-Dienst kurz an (er sperrt sonst die Datenbank), übernimmt den Besitzer des Datenbank-Ordners vom Ordner selbst und lässt einen laufenden Daemon die neuen Signaturen automatisch neu laden.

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
eine Meldung. Infizierte Dateien werden automatisch in den Quarantäne-Ordner
verschoben, nicht gelöscht.

Werden infizierte Dateien gefunden, öffnet sich ein **Ergebnis-Fenster** mit der
Anzahl, der Dauer und einer Liste der Funde (Datei, Erkennungsname, neuer Ort in
der Quarantäne). Der Knopf „Quarantäne öffnen“ springt direkt in den
Quarantäne-Tab. Die **Meldung** erscheint als Tray-Nachricht, wenn der Desktop ein
Tray-Symbol unterstützt, sonst als normale Desktop-Benachrichtigung.
Im Tray-Menü (Rechtsklick auf das Symbol) lassen sich das Fenster anzeigen und ein
Schnellscan der Downloads starten.

**Root-Rechte:** Der Scanner fordert `sudo`/`pkexec` **nur dann** an,
wenn der aktuelle Benutzer den gewählten Pfad nicht lesen kann (z. B.
Systemordner wie `/etc` oder `/var`). Für das eigene Home-Verzeichnis
ist das nie nötig.

## 8. Tab QUARANTÄNE

Zeigt alle Dateien, die ein Scan als infiziert erkannt und verschoben
hat, mit Grösse, Erkennungsname und ursprünglichem Ort. Die Dateien sind
nur für dich lesbar und nicht ausführbar; der Ordner liegt bewusst nicht in
Downloads und wird nie mitgescannt.

- **Wiederherstellen**: schiebt die Datei an ihren ursprünglichen Ort
  zurück (bei einem Fehlalarm). Bestehende Dateien werden nie überschrieben.
  Danach kannst du die Datei zur Whitelist hinzufügen.
- **Wiederherstellen nach…**: stellt in einen Ordner deiner Wahl wieder her
  (auch für Dateien ohne bekannte Herkunft, z. B. aus älteren Versionen).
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

Der Timer startet **`virenscanner --headless-scan`**, also den Scan ohne Fenster – mit
denselben Regeln wie in der Oberfläche: Ausschlüsse und Whitelist gelten, Funde
landen mit allen Angaben in der Quarantäne (und lassen sich dort wiederherstellen),
und es werden nie Root-Rechte angefordert. Das Ergebnis steht als Log
(`virenscan_sched_…`) im Tab VERLAUF. Optional meldet das Programm es per
Desktop-Meldung, **Webhook** oder **E-Mail** (Tab EINSTELLUNGEN); standardmässig nur
bei Funden oder Fehlern.

**Ohne systemd** (z. B. Artix, Devuan, Void) legt das Programm stattdessen einen Eintrag
in der **Crontab** des Benutzers an (Markierung `# virenscan:`; fremde Einträge bleiben
unberührt). Dort wird ein verpasster Lauf nicht nachgeholt, und der cron-Dienst muss
laufen.

Zeitpläne aus älteren Versionen rufen noch `clamscan` direkt auf; dort gelten
Ausschlüsse und Quarantäne-Angaben nicht. Löschen und neu anlegen stellt auf den neuen
Ablauf um.

Über die Liste **„Aktive Timer"** lässt sich der Status prüfen
(aktiv/inaktiv) und ein Timer wieder löschen.

## 11. Tab WHITELIST

Trägt Pfade oder Dateimuster ein, die bei **jedem** Scan übersprungen
werden – nützlich bei bekannten Fehlalarmen (z. B. Wine-Präfixe,
virtuelle Maschinen, bestimmte Spiele-Installationsordner).

Drei Arten von Einträgen:

| Eintrag | Beispiel | Wirkung |
|---|---|---|
| **Ordner** | `/home/ich/VMs` | der Ordner samt allem darunter wird übersprungen (nicht aber gleichnamige Nachbarn wie `VMs2`) |
| **Datei** | `/home/ich/gross.iso` | genau diese Datei wird übersprungen |
| **Muster** | `\.iso$` | reguläre Ausdrücke, die auf den Pfad passen |

Platzhalter wie `*.iso` versteht ClamAV **nicht** – das Programm lehnt sie ab und
nennt die richtige Schreibweise (`\.iso$`). Ein Pfad, der gerade nicht existiert
(z. B. ein ausgesteckter Datenträger), wird mit Warnung gespeichert und abgeblendet
angezeigt. Ein Tooltip pro Eintrag nennt dessen Art.

**Ordnernamen überall überspringen:** Darunter steht eine Liste von Ordnernamen,
die bei jedem Scan übersprungen werden, wo auch immer sie liegen (z. B.
`node_modules`, `.git`, `venv`, `dist`, `build`). Das beschleunigt Scans, weil
solche Entwickler-Ordner riesig sind und selten Schadsoftware enthalten. Ein Haken
bedeutet „wird übersprungen“. **Haken entfernen** lässt den Namen wieder scannen
– sinnvoll etwa für `dist` oder `build`, denn auch dort kann sich Schadsoftware
verstecken. Eigene Namen (auch Teilpfade wie `Downloads/alt`) lassen sich
hinzufügen und wieder entfernen; Platzhalter sind bei Ordnernamen nicht erlaubt.
Ein Name trifft nur Ordner, die **genau** so heissen (`env` überspringt nicht
`environment`).

Die Whitelist wird sofort in `~/.config/virenscan/whitelist.txt` gespeichert, die
Ordnernamen in `config.json`; beides gilt ab dem nächsten Scan.

## 12. Tab EINSTELLUNGEN

| Bereich | Beschreibung |
|---|---|
| **Pfade** | Speicherort des Quarantäne-Ordners (Standard: `~/.local/share/virenscan/quarantine`). |
| **Verhalten** | Meldung nach Scan ein-/ausschalten; Tray-Symbol anzeigen oder ausblenden; automatisches Signatur-Update beim Start, wenn die Datenbank älter als X Tage ist; Schwellenwert für die Signatur-Alterswarnung im Tab UPDATE. |
| **Sprache** | Wechselt die komplette Oberfläche sofort zwischen Deutsch und Englisch – ohne Neustart. Die Wahl wird gespeichert und beim nächsten Start automatisch geladen. |
| **Design** | Hell, Dunkel oder passend zum Desktop („System“, Standard). Die Änderung gilt sofort, ein Neustart ist nicht nötig. |
| **Meldung geplanter Scans** | Webhook-URL (JSON per POST, z. B. Gotify, Slack, Mattermost, Discord, Home Assistant), E-Mail-Empfänger (Versand über das Programm `sendmail`, z. B. msmtp oder postfix) und die Option, nur bei Funden oder Fehlern zu melden. „Testmeldung senden“ prüft die Eingaben sofort; ungültige Eingaben werden beim Speichern abgelehnt. |
| **Dateimanager** | Richtet den Rechtsklick-Eintrag „Mit Virenscanner prüfen“ für Dolphin (KDE), Nemo (Cinnamon), Nautilus (GNOME) und Caja (MATE) ein bzw. entfernt ihn. Es werden nur die tatsächlich installierten Dateimanager berücksichtigt. Der Eintrag scannt die markierten Dateien und Ordner sofort. Nautilus und Caja kennen nur lokale Dateien und brauchen ggf. einen Neustart (`nautilus -q`). Für Thunar und andere: benutzerdefinierte Aktion mit dem Befehl `virenscanner --scan %F` anlegen. |
| **Log-Rotation** | Scan-Logs, die älter als die eingestellte Anzahl Tage sind, werden automatisch beim Start gelöscht (Standard: 30 Tage). Über den Button lässt sich die Bereinigung auch sofort auslösen. |

Änderungen an Pfaden/Verhalten/Log-Rotation werden erst nach Klick auf
**„Einstellungen speichern"** übernommen. Die Sprache wechselt hingegen
sofort beim Auswählen.

### Echtzeitschutz

Der Echtzeitschutz prüft Dateien, sobald sie in überwachten Ordnern angelegt oder
geöffnet werden – nicht erst bei einem Scan. Er nutzt ClamAVs On-Access-Scanner
`clamonacc`, den das Programm als eigenen Systemdienst `virenscanner-onaccess`
einrichtet. Der Dienst läuft mit Root-Rechten (das verlangt die
Dateiüberwachung des Kernels) und braucht den ClamAV-Daemon `clamd`.

**Statusanzeige:** In der Statusleiste unten steht „🛡 Echtzeitschutz ist aktiv“
(grün), „… ist aus“, „… nicht eingerichtet“, „… startet“ oder „… Fehler“ (rot).
Dieselbe Anzeige steht oben im Bereich ECHTZEITSCHUTZ der Einstellungen. Sie
wird alle 20 Sekunden aktualisiert.

**Einschalten:** Haken „Echtzeitschutz aktivieren“. Das Programm prüft zuerst, ob
systemd, `clamonacc` und ein laufender `clamd` mit Eintrag `LocalSocket` vorhanden
sind, und nennt sonst, was fehlt. Dann zeigt es die zwei Dateien, die es anlegt
(`/etc/virenscanner/onaccess.conf` und die Dienstdatei) – erst nach deiner
Bestätigung und der Passwortabfrage wird geschrieben. Deine `clamd.conf` bleibt
unberührt. Wird die Passwortabfrage abgebrochen, ändert sich nichts.

**Ausschalten:** Haken entfernen. Der Dienst wird angehalten und beim Start nicht mehr
gestartet; seine Dateien bleiben für später. „Dienst entfernen“ löscht auch sie.

**Konfigurieren** (Bereich ECHTZEITSCHUTZ):

| Einstellung | Bedeutung |
|---|---|
| **Überwachte Ordner** | samt Unterordnern. Standard ist der Downloads-Ordner. Das ganze System („/“) wird abgelehnt, die Quarantäne ebenfalls. Whitelist-Ordner unter überwachten Ordnern werden ausgenommen. |
| **Bei einem Fund** | „In die Quarantäne verschieben“ (wiederherstellbar) oder „Nur melden“ (die Datei bleibt liegen; es wird nie gelöscht). |
| **Größte geprüfte Datei** | größere Dateien werden nicht geprüft (Standard 25 MB). |
| **Zusätzliche Optionen** | für Fortgeschrittene, eine Zeile pro Option. Erlaubt sind nur bekannte `OnAccess…`-Optionen mit passendem Wert (z. B. `OnAccessMaxThreads 8`); alles andere wird abgelehnt. |

„Übernehmen“ speichert die Einstellungen; läuft der Dienst, wird er mit der neuen
Konfiguration neu gestartet. „Konfiguration anzeigen“ zeigt die Dateien, ohne etwas
zu verändern.

**Funde:** Erkennt der Dienst eine Datei, erscheint eine Meldung (Tray oder
Desktop), und – beim Verschieben – ein Eintrag in der Quarantäne mit Herkunft und
Erkennungsname, sodass sich die Datei bei einem Fehlalarm wiederherstellen lässt.
Das Log liegt in `~/.local/share/virenscan/onaccess.log`.

**Gut zu wissen:**

- Der Dienst gilt für den Benutzer, der ihn eingerichtet hat (Quarantäne und Log liegen in
  dessen Home-Ordner).
- Das **Blockieren des Zugriffs** bis zum Ende der Prüfung („Prevention“) gibt es
  absichtlich nicht als Haken: Fällt der Daemon aus, kann das den Zugriff auf Dateien
  hängen lassen. Wer es will, trägt im Feld „Zusätzliche Optionen“ bewusst
  `OnAccessPrevention yes` ein (ClamAV verlangt dafür je nach Version eine andere
  Überwachungsart, siehe dessen Dokumentation).
- Wähle nur Ordner, in denen es wirklich auf Schutz ankommt. Der gesamte Home-Ordner
  oder Systemordner bremsen den Rechner spürbar.
- Bei SELinux oder AppArmor kann der Zugriff blockiert sein; der Diagnose-Bericht (Tab
  UPDATE) nennt dann den Zustand des Dienstes, die Ursache steht in
  `journalctl -u virenscanner-onaccess`.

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
| Konfiguration (inkl. Fensterzustand) | `~/.config/virenscan/config.json` |
| Whitelist | `~/.config/virenscan/whitelist.txt` |
| Scan-Logs | `~/.local/share/virenscan_*.log` (geplante Scans: `virenscan_sched_*.log`) |
| Quarantäne (Standard) | `~/.local/share/virenscan/quarantine/` |
| Autostart-Eintrag | `~/.config/autostart/linux-virenscanner.desktop` |
| Echtzeitschutz | `/etc/virenscanner/onaccess.conf`, `/etc/systemd/system/virenscanner-onaccess.service`, Log: `~/.local/share/virenscan/onaccess.log` |
| Rechtsklick-Menü | `~/.local/share/kio/servicemenus/virenscanner-scan.desktop` (Dolphin), `~/.local/share/nemo/actions/virenscanner.nemo_action`, `~/.local/share/nautilus/scripts/Mit Virenscanner prüfen`, `~/.config/caja/scripts/…` |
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

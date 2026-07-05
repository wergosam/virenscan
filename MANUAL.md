# Linux Virus Scanner – User Manual

A ClamAV-based antivirus interface for Linux. This manual describes
every feature in detail.

*[Diese Anleitung auf Deutsch lesen → ANLEITUNG.md](ANLEITUNG.md)*

---

## Contents

1. [Requirements](#1-requirements)
2. [Starting the App](#2-starting-the-app)
3. [First-Time Setup](#3-first-time-setup)
4. [Interface Overview](#4-interface-overview)
5. [UPDATE Tab](#5-update-tab)
6. [CACHE Tab](#6-cache-tab)
7. [SCAN Tab](#7-scan-tab)
8. [QUARANTINE Tab](#8-quarantine-tab)
9. [HISTORY Tab](#9-history-tab)
10. [SCHEDULE Tab](#10-schedule-tab)
11. [WHITELIST Tab](#11-whitelist-tab)
12. [SETTINGS Tab](#12-settings-tab)
13. [ABOUT Tab](#13-about-tab)
14. [Reading the Terminal Output](#14-reading-the-terminal-output)
15. [Security Notes](#15-security-notes)
16. [Files & Locations](#16-files--locations)
17. [Troubleshooting](#17-troubleshooting)

---

## 1. Requirements

- A Linux system (tested on Arch/Manjaro, Debian/Ubuntu, Fedora, openSUSE)
- Python 3.10 or newer
- PyQt6 (`pip install PyQt6 --break-system-packages`)
- ClamAV (`clamscan`, `freshclam`, optionally `clamd`/`clamdscan` for daemon mode)

The app detects missing programs itself and offers to install them
automatically through your distribution's package manager
(apt/pacman/dnf/zypper), either during first-time setup or from the
UPDATE tab.

## 2. Starting the App

```bash
python3 virenscan.py
```

or as a module:

```bash
python3 -m virenscan_app
```

The `virenscan_app/` folder must be in the same directory as
`virenscan.py`.

## 3. First-Time Setup

On the very first launch – or whenever a **required program** is
missing (`clamscan` or `freshclam`) – a setup window appears first:

- It shows the detected distribution and package manager.
- All relevant tools are listed with ✓ (installed) or ✗ (missing).
- **"Install missing packages"** installs everything at once via
  `sudo`/`pkexec` (a normal password prompt appears through your login
  service).
- **"Skip"** opens the app even without a complete installation –
  scanning will only work once ClamAV is present, though.
- Once everything is installed, the button switches to
  **"Continue to app"**.

## 4. Interface Overview

From top to bottom:

- **Header**: app name, version, and on the right the current scanner
  status (green = ClamAV found, red = not found).
- **Info tiles**: four short tips (update signatures, clear cache
  first, quick vs. full scan, infected files).
- **Tab bar**: the nine work areas (see below).
- **Terminal**: shows the raw output of `clamscan`/`freshclam` in
  real time, colour-coded. Only visible on the SCAN and CACHE tabs,
  each with its own separate terminal content.
- **Status bar**: current quarantine path (left) and scan status
  (right, e.g. READY / RUNNING / CLEAN / INFECTED).

## 5. UPDATE Tab

| Area | Function |
|---|---|
| **Virus signatures** | Shows the age of the ClamAV database and updates it via `freshclam` through the **"Update virus signatures now"** button. A scan with outdated signatures won't catch new malware – update before every important scan. |
| **ClamAV Daemon** | `clamd` runs as a background service and makes repeated scans significantly faster (signatures stay loaded in memory). "Check daemon status" shows the current state, "Start daemon" enables it via `systemctl`. |
| **Autostart** | Creates an entry under `~/.config/autostart/` so the scanner launches automatically at login (it opens, but does not scan automatically unless "auto-update on start" is enabled in Settings). |
| **Check installation** | Lists every program the scanner uses (ClamAV, network tools, package managers, system tools) with status, path, and version. If something is missing, a **"Repair"** button appears to install it specifically. Required programs (shown in bold as "missing!") block scanning; optional ones don't. |

## 6. CACHE Tab

Shows every cache directory **actually present** on the system
(browsers, developer tools, package managers, communication apps,
games) along with its current size. Programs that aren't installed
simply don't show up.

- **Select all / None**: checks or unchecks every box.
- **Refresh sizes**: recalculates the sizes (runs in the background,
  doesn't block the UI).
- **Delete selected**: asks for confirmation once more, then empties
  the checked folders. The general `~/.cache` entry skips known
  browser/app subfolders so they're only deleted via their own,
  explicit entry.

**Why clear the cache first?** Browser and thumbnail caches often
contain tens of thousands of small files. Clearing them before a full
scan noticeably shortens the scan time.

## 7. SCAN Tab

Nine predefined scan types plus a custom path:

| Button | What gets scanned |
|---|---|
| ⚡ Quick Scan | `~/Downloads` |
| 🖥 Downloads + Desktop | both folders in one pass |
| 📄 Documents | `~/Documents` or `~/Dokumente` |
| 🔄 Incremental | only files changed since the last scan (saves a lot of time on repeated scans) |
| 🏠 Full Home Scan (parallel) | the entire home directory, split across several `clamscan` processes (one per subfolder) for significantly shorter run times on multi-core systems |
| 🕐 Last 7 days | all files modified within the past week |
| ⚙ Executable files | `.sh`, `.exe`, `.msi`, `.deb`, `.rpm`, `.AppImage`, `.jar` as well as any file with the executable bit set |
| 📂 Single file | file picker for one specific file |
| 💾 Removable media / USB | everything under `/media` or `/run/media`; if multiple drives are mounted, a selection dialog with checkboxes appears |
| **Custom path** | your own path, typed in or picked via the folder icon |

**While scanning:**
- The progress bar shows the percentage of files scanned.
- **STOP** immediately cancels the running scan.
- **LOG** saves the complete terminal output as a text file.
- **CLEAR** only clears the display (has no effect on logs on disk).

At the end a summary appears (files scanned, infected files, errors,
duration), plus – if enabled in Settings – a desktop notification.
Infected files are automatically moved to the quarantine folder, not
deleted.

**Root privileges:** the scanner only requests `sudo`/`pkexec` **when**
the current user cannot read the chosen path (e.g. system folders like
`/etc` or `/var`). For your own home directory this is never needed.

## 8. QUARANTINE Tab

Shows every file a scan has identified as infected and moved, along
with its size and original folder.

- **Open folder**: opens the quarantine folder in your file manager.
- **Delete selected** / **Delete all**: permanently removes the files
  (with a confirmation prompt). There's no trash bin for this – once
  deleted, it's gone for good.

## 9. HISTORY Tab

Lists every past scan log (date, time, file size). Clicking one shows
the full log content below; with multiple logs selected, all of them
are shown one after another. The buttons let you delete individual or
all logs.

## 10. SCHEDULE Tab

Sets up automatic, recurring scans via **systemd user timers** – these
keep running even when the app itself is closed (as long as the
graphical session / the user is logged in).

1. Choose a target folder (text field or folder icon).
2. Choose an interval: Daily, Weekly (Monday), Weekly (Sunday), or
   Hourly.
3. Set the time (irrelevant for "Hourly").
4. **"Create timer"** creates a `.service` and `.timer` file under
   `~/.config/systemd/user/` and enables it immediately
   (`systemctl --user enable --now`).

Results of scheduled scans automatically show up in the HISTORY tab.
The **"Active timers"** list lets you check the status
(active/inactive) and delete a timer again.

## 11. WHITELIST Tab

Add paths or file patterns that get skipped on **every** scan – useful
for known false positives (e.g. Wine prefixes, virtual machines,
certain game installation folders).

- A full **folder path** is passed as `--exclude-dir`.
- A **pattern** like `*.tmp` is passed as `--exclude`.

Changes are saved immediately to `~/.config/virenscan/whitelist.txt`
and take effect from the next scan onward.

## 12. SETTINGS Tab

| Area | Description |
|---|---|
| **Paths** | Location of the quarantine folder (default: `~/Downloads/infected_files`). |
| **Behavior** | Toggle the desktop notification after a scan; auto-update signatures on startup if the database is older than X days; threshold for the signature-age warning shown in the UPDATE tab. |
| **Language** | Switches the entire interface between German and English immediately – no restart needed. The choice is saved and loaded automatically next time. |
| **Log rotation** | Scan logs older than the configured number of days are automatically deleted on startup (default: 30 days). The button also triggers cleanup immediately. |

Changes to paths/behavior/log rotation only take effect after clicking
**"Save settings"**. The language, however, switches instantly on
selection.

## 13. ABOUT Tab

Shows the app name, version number, a short description, the author
(Jürg Rechsteiner) with a clickable link to computer-experte.ch, and
the license (GNU GPL v3).

## 14. Reading the Terminal Output

The terminal output is colour-coded:

- 🔴 **Red**: infected file found (`FOUND` / `INFIZIERT` / `INFECTED` / `VIRUS`)
- 🟠 **Orange**: error or warning (`ERROR` / `FEHLER` / `[!]`)
- 🟢 **Green**: completed successfully (`OK` / `CLEAN` / `SAUBER` / `UPDATED` / `✓`)

ClamAV itself always reports in English (`OK`, `FOUND`, `ERROR`) – the
terminal therefore deliberately recognizes both German and English
keywords.

## 15. Security Notes

- **Symlinks**: if a scan target is detected as a symlink, the app asks
  for confirmation before scanning, since symlinks can point to
  unexpected locations.
- **sudo/pkexec**: only used when the current user cannot read the
  target path themselves. Scanning inside your own home directory
  never triggers a password prompt.
- **Quarantine instead of deletion**: infected files are moved, not
  immediately deleted – so a false positive can still be reviewed
  before a file is permanently removed.
- **Path validation**: entered paths are checked for existence and
  (unless explicitly allowed otherwise) for being located inside the
  home directory, to catch typos and mistakes.

## 16. Files & Locations

| Content | Path |
|---|---|
| Configuration | `~/.config/virenscan/config.json` |
| Whitelist | `~/.config/virenscan/whitelist.txt` |
| Scan logs | `~/.local/share/virenscan_*.log` |
| Quarantine (default) | `~/Downloads/infected_files/` |
| Autostart entry | `~/.config/autostart/linux-virenscanner.desktop` |
| Scheduled scans (systemd) | `~/.config/systemd/user/virenscan-*.timer` / `.service` |
| Language files | `virenscan_app/lang/de.json`, `en.json` |

## 17. Troubleshooting

**"ClamAV not found!" in the header**
→ Open the UPDATE tab, "Check installation" → install missing
required programs via "Repair", or re-run first-time setup by
restarting the app.

**Scan aborts immediately with exit code 127**
→ `clamscan` isn't installed or isn't on the `PATH`. See above.

**"Signatures are X days old" warning**
→ Click "Update virus signatures now" in the UPDATE tab.

**Root privilege prompt appears unexpectedly**
→ The chosen path is outside what the current user can read (e.g. a
system folder or a file owned by someone else). This is expected
behaviour, not a bug.

**Scheduled scan doesn't run**
→ Check whether the timer is active (SCHEDULE tab, "active"/"inactive"
column), and whether the systemd user instance is kept alive after
logout (`loginctl enable-linger $USER`, if scans should also run
without an active session).

**Language reverts to German after restart**
→ The language is only saved when changed via the SETTINGS tab (not
when the configuration file is manually deleted).

---

*Questions or feedback: Jürg Rechsteiner, [computer-experte.ch](https://computer-experte.ch)*

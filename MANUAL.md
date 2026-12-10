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
`virenscan.py`. If the program is installed (`pip install .` or as a
package), the command `virenscanner` is enough.

**Command line:**

| Call | Effect |
|---|---|
| `virenscanner` | normal start |
| `virenscanner PATH…` | starts, opens the SCAN tab and fills in the path |
| `virenscanner --scan PATH…` | scans the files and folders immediately (this is how the right-click menu works) |
| `virenscanner --scan -- -odd.txt` | `--` ends the options, for file names starting with `-` |
| `virenscanner --headless-scan PATH…` | scans without a window (this is how scheduled scans work); exit code 0 = clean, 1 = findings, 2 = error |
| `virenscanner --install-integration` | sets up the right-click menu (see SETTINGS tab) |
| `virenscanner --remove-integration` | removes it again |
| `virenscanner --version` | shows the version |

Paths may also be given as `file://` addresses. Remote addresses (`smb://`,
`sftp://` …) are rejected because only local files can be scanned. Paths given
explicitly may be outside the home folder (e.g. a USB stick under
`/run/media/…`). Qt's own options such as `-platform xcb` are passed on to Qt.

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

- **Header**: app name and, on the right, the current scanner status
  (green = ClamAV found, red = not found). The version is shown in the
  ABOUT tab.
- **Tab bar**: the ten work areas (see below). Hovering over a tab shows a
  short explanation and its keyboard shortcut; every button and input
  field has such a hint as well.
- **Terminal**: shows the raw output of `clamscan`/`freshclam` in
  real time, colour-coded. Only visible on the SCAN and CACHE tabs,
  each with its own separate terminal content. A divider (dots) between
  the tab area and the terminal can be dragged with the mouse to give
  more room to the output or to the tab. The program remembers the split
  separately for SCAN and CACHE.
- **Status bar**: current quarantine path (left) and scan status
  (right, e.g. READY / RUNNING / CLEAN / INFECTED).

**Keyboard shortcuts:**

| Shortcut | Action |
|---|---|
| `Ctrl+1` … `Ctrl+9` | Tabs 1 to 9 (UPDATE, CACHE, SCAN, QUARANTINE, HISTORY, SCHEDULE, WHITELIST, SETTINGS, HELP) |
| `Ctrl+0` | ABOUT tab |
| `F1` | Help |
| `Ctrl+Q` | Quit |

On exit the program saves the window size, the last opened tab and the
divider position; the next start looks exactly as you left it.

## 5. UPDATE Tab

| Area | Function |
|---|---|
| **Virus signatures** | Shows the age of the ClamAV database and updates it via `freshclam` through the **"Update virus signatures now"** button. A scan with outdated signatures won't catch new malware – update before every important scan. |
| **ClamAV Daemon** | `clamd` runs as a background service and makes repeated scans significantly faster (signatures stay loaded in memory). "Check daemon status" shows the current state, "Start daemon" enables it via `systemctl`. |
| **Autostart** | Creates an entry under `~/.config/autostart/` so the scanner launches automatically at login (it opens, but does not scan automatically unless "auto-update on start" is enabled in Settings). |
| **Diagnostics** | Creates a report about system, ClamAV tools, signatures, configuration, services, privileges (pkexec/sudo/polkit), SELinux/AppArmor, schedules and quarantine and points out typical problems. The report contains no user names and can be copied to the clipboard with one click – handy for bug reports. |
| **Check installation** | Lists every program the scanner uses (ClamAV, network tools, package managers, system tools) with status, path, and version. If something is missing, a **"Repair"** button appears to install it specifically. Required programs (shown in bold as "missing!") block scanning; optional ones don't. |

During a signature update the program briefly stops a running freshclam service (it would otherwise lock the database), takes the database folder's owner from the folder itself and lets a running daemon reload the new signatures automatically.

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
duration), plus – if enabled in Settings – a message. Infected files are
automatically moved to the quarantine folder, not deleted.

If infected files are found, a **result window** opens with the count, the duration
and a list of findings (file, detection name, new location in quarantine). The
“Open quarantine” button jumps straight to the QUARANTINE tab. The **message**
appears as a tray message if the desktop supports a tray icon, otherwise as a
normal desktop notification. The tray menu (right-click the icon) shows the window
and starts a quick scan of the downloads.

**Root privileges:** the scanner only requests `sudo`/`pkexec` **when**
the current user cannot read the chosen path (e.g. system folders like
`/etc` or `/var`). For your own home directory this is never needed.

## 8. QUARANTINE Tab

Shows every file a scan has identified as infected and moved, along
with its size, detection name and original location. The files are
readable only by you and not executable; the folder deliberately lives
outside Downloads and is never scanned.

- **Restore**: moves the file back to its original location (for false
  positives). Existing files are never overwritten. Afterwards you can add
  the file to the whitelist.
- **Restore to…**: restores into a folder of your choice (also for files
  with unknown origin, e.g. from older versions).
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

The timer starts **`virenscanner --headless-scan`**, i.e. the scan without a window – with
the same rules as in the interface: exclusions and the whitelist apply, findings go to
quarantine with all details (and can be restored there), and root privileges are never
requested. The result is saved as a log (`virenscan_sched_…`) in the HISTORY tab.
Optionally the program reports it by desktop message, **webhook** or **e-mail**
(SETTINGS tab); by default only for findings or errors.

**Without systemd** (e.g. Artix, Devuan, Void) the program adds an entry to the user's
**crontab** instead (marked `# virenscan:`; other entries are left untouched). A missed
run is not made up for there, and the cron service has to be running.

Schedules created with older versions still call `clamscan` directly; exclusions and
quarantine details do not apply to them. Deleting and recreating them switches to the
new procedure.

The **"Active timers"** list lets you check the status
(active/inactive) and delete a timer again.

## 11. WHITELIST Tab

Add paths or file patterns that get skipped on **every** scan – useful
for known false positives (e.g. Wine prefixes, virtual machines,
certain game installation folders).

Three kinds of entries:

| Entry | Example | Effect |
|---|---|---|
| **Folder** | `/home/me/VMs` | the folder and everything below it is skipped (but not look-alike neighbours such as `VMs2`) |
| **File** | `/home/me/big.iso` | exactly this file is skipped |
| **Pattern** | `\.iso$` | regular expressions matched against the path |

ClamAV does **not** understand wildcards like `*.iso` – the program refuses them and
shows the correct notation (`\.iso$`). A path that does not exist right now (e.g. an
unplugged drive) is saved with a warning and shown dimmed. A tooltip on each entry
tells what kind it is.

**Skip folder names everywhere:** below it is a list of folder names that are skipped
in every scan, wherever they are (e.g. `node_modules`, `.git`, `venv`, `dist`,
`build`). This speeds up scans because such developer folders are huge and rarely
contain malware. A tick means “is skipped”. **Unticking** makes the name get scanned
again – sensible for `dist` or `build`, for example, since malware can hide there
too. Your own names (also partial paths such as `Downloads/old`) can be added and
removed again; wildcards are not allowed in folder names. A name only matches
folders called **exactly** that (`env` does not skip `environment`).

The whitelist is saved immediately to `~/.config/virenscan/whitelist.txt`, the folder
names to `config.json`; both apply from the next scan onward.

## 12. SETTINGS Tab

| Area | Description |
|---|---|
| **Paths** | Location of the quarantine folder (default: `~/.local/share/virenscan/quarantine`). |
| **Behavior** | Toggle the message after a scan; show or hide the tray icon; auto-update signatures on startup if the database is older than X days; threshold for the signature-age warning shown in the UPDATE tab. |
| **Language** | Switches the entire interface between German and English immediately – no restart needed. The choice is saved and loaded automatically next time. |
| **Theme** | Light, dark or matching the desktop (“System”, default). The change applies immediately, no restart needed. |
| **Notifications for scheduled scans** | Webhook URL (JSON via POST, e.g. Gotify, Slack, Mattermost, Discord, Home Assistant), e-mail recipients (sent through the `sendmail` program, e.g. msmtp or postfix) and the option to report only findings or errors. “Send test message” checks the entries immediately; invalid entries are rejected on saving. |
| **File manager** | Sets up or removes the right-click entry “Scan with Virus Scanner” for Dolphin (KDE), Nemo (Cinnamon), Nautilus (GNOME) and Caja (MATE). Only file managers that are actually installed are considered. The entry scans the selected files and folders immediately. Nautilus and Caja only know local files and may need a restart (`nautilus -q`). For Thunar and others: create a custom action with the command `virenscanner --scan %F`. |
| **Log rotation** | Scan logs older than the configured number of days are automatically deleted on startup (default: 30 days). The button also triggers cleanup immediately. |

Changes to paths/behavior/log rotation only take effect after clicking
**"Save settings"**. The language, however, switches instantly on
selection.

### Real-time protection

Real-time protection checks files as soon as they are created or opened in watched
folders – not only during a scan. It uses ClamAV's on-access scanner `clamonacc`,
which the program sets up as a system service of its own, `virenscanner-onaccess`.
The service runs with root privileges (the kernel's file monitoring requires that)
and needs the ClamAV daemon `clamd`.

**Status display:** The status bar at the bottom shows “🛡 Real-time protection is
active” (green), “… is off”, “… not set up”, “… is starting” or “… error” (red). The
same display is at the top of the REAL-TIME PROTECTION area in the settings. It is
refreshed every 20 seconds.

**Turning on:** tick “Enable real-time protection”. The program first checks that
systemd, `clamonacc` and a running `clamd` with a `LocalSocket` entry exist and
otherwise names what is missing. Then it shows the two files it creates
(`/etc/virenscanner/onaccess.conf` and the service file) – only after your
confirmation and the password prompt is anything written. Your `clamd.conf` is left
untouched. If the password prompt is cancelled, nothing changes.

**Turning off:** untick it. The service is stopped and no longer started at boot; its
files stay for later. “Remove service” deletes them too.

**Configuring** (REAL-TIME PROTECTION area):

| Setting | Meaning |
|---|---|
| **Watched folders** | including subfolders. Default is the Downloads folder. The whole system (“/”) is refused, as is the quarantine. Whitelist folders below watched folders are excluded. |
| **On a detection** | “Move to quarantine” (restorable) or “Only report” (the file stays; nothing is ever deleted). |
| **Largest file checked** | larger files are not checked (default 25 MB). |
| **Additional options** | for advanced users, one line per option. Only known `OnAccess…` options with a fitting value are allowed (e.g. `OnAccessMaxThreads 8`); everything else is rejected. |

“Apply” saves the settings; if the service is running it is restarted with the new
configuration. “Show configuration” shows the files without changing anything.

**Detections:** When the service detects a file, a message appears (tray or desktop)
and – when moving – an entry in quarantine with origin and detection name, so the
file can be restored in case of a false positive. The log is in
`~/.local/share/virenscan/onaccess.log`.

**Good to know:**

- The service applies to the user who set it up (quarantine and log live in that
  user's home folder).
- **Blocking access** until the check is finished (“prevention”) is deliberately not a
  checkbox: if the daemon fails, it can leave file access hanging. If you want it,
  deliberately enter `OnAccessPrevention yes` in “Additional options” (depending on the
  version, ClamAV requires a different kind of monitoring for it; see its
  documentation).
- Choose only folders where protection really matters. The whole home folder or
  system folders slow the computer down noticeably.
- With SELinux or AppArmor, access may be blocked; the diagnostics report (UPDATE tab)
  then shows the service state, and the cause is in
  `journalctl -u virenscanner-onaccess`.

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
| Scan logs | `~/.local/share/virenscan_*.log` (scheduled scans: `virenscan_sched_*.log`) |
| Quarantine (default) | `~/.local/share/virenscan/quarantine/` |
| Autostart entry | `~/.config/autostart/linux-virenscanner.desktop` |
| Real-time protection | `/etc/virenscanner/onaccess.conf`, `/etc/systemd/system/virenscanner-onaccess.service`, Log: `~/.local/share/virenscan/onaccess.log` |
| Right-click menu | `~/.local/share/kio/servicemenus/virenscanner-scan.desktop` (Dolphin), `~/.local/share/nemo/actions/virenscanner.nemo_action`, `~/.local/share/nautilus/scripts/Scan with Virus Scanner`, `~/.config/caja/scripts/…` |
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

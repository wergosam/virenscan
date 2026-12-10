#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Quarantäne-Verwaltung (ohne Qt, daher einfach testbar).

- Standardordner liegt ausserhalb von Downloads (sonst würde der Schnellscan
  die Quarantäne immer wieder mitscannen).
- Verschobene Dateien verlieren alle Ausführungsrechte (0400), der Ordner ist
  nur für den Benutzer zugänglich (0700).
- Zu jeder Datei wird gespeichert, woher sie kam und was erkannt wurde; damit
  lässt sich eine Datei bei einem Fehlalarm wiederherstellen.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

INDEX_NAME = ".virenscan-index.json"
HASH_LIMIT = 64 * 1024 * 1024          # grössere Dateien werden nicht gehasht


def default_quarantine_dir() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return base / "virenscan" / "quarantine"


def legacy_quarantine_dir() -> Path:
    """Alter Standardordner früherer Versionen (lag in Downloads)."""
    return Path.home() / "Downloads" / "infected_files"


# ──────────────────────────────────────────────────────────────
# Ausgabe von clamscan/clamdscan auswerten
# ──────────────────────────────────────────────────────────────

def parse_found(line: str) -> tuple[str, str] | None:
    """'/pfad/x.exe: Win.Test.EICAR FOUND' -> ('/pfad/x.exe', 'Win.Test.EICAR')."""
    line = line.rstrip()
    if not line.endswith(" FOUND"):
        return None
    body = line[:-len(" FOUND")]
    if ": " not in body:
        return None
    path, sig = body.rsplit(": ", 1)
    return path, sig


def parse_moved(line: str) -> tuple[str, str] | None:
    """"/pfad/x.exe: moved to '/quarantaene/x.exe'" -> (Ursprung, Ziel)."""
    line = line.rstrip()
    marker = ": moved to '"
    if marker not in line or not line.endswith("'"):
        return None
    path, rest = line.split(marker, 1)
    return path, rest[:-1]


# ──────────────────────────────────────────────────────────────
# Rechte
# ──────────────────────────────────────────────────────────────

def ensure_dir(directory: Path) -> None:
    """Legt den Quarantäne-Ordner an und beschränkt ihn auf den Benutzer."""
    directory.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass


def harden_file(path: Path) -> None:
    """Nur lesbar für den Besitzer, nicht ausführbar. Gehört die Datei nach einem
    Scan mit Root-Rechten root, schlägt chmod fehl – das ist unkritisch."""
    try:
        os.chmod(path, 0o400)
    except OSError:
        pass


def _sha256(path: Path) -> str | None:
    try:
        if path.stat().st_size > HASH_LIMIT:
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


# ──────────────────────────────────────────────────────────────
# Speicher
# ──────────────────────────────────────────────────────────────

class QuarantineStore:
    def __init__(self, directory: Path | str):
        self.dir = Path(directory)

    # --- Index ------------------------------------------------
    @property
    def _index_path(self) -> Path:
        return self.dir / INDEX_NAME

    def _load(self) -> dict:
        try:
            data = json.loads(self._index_path.read_text(encoding="utf-8"))
            entries = data.get("entries")
            return entries if isinstance(entries, dict) else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def _save(self, entries: dict) -> None:
        ensure_dir(self.dir)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".idx-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "entries": entries}, f, indent=2, ensure_ascii=False)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self._index_path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # --- Sicherheit gegen Pfadtricks --------------------------
    def _file(self, name: str) -> Path:
        """Datei in der Quarantäne; verhindert Zugriff ausserhalb des Ordners."""
        base = self.dir.resolve()
        p = (self.dir / name)
        if p.parent.resolve() != base and base not in p.resolve().parents:
            raise ValueError(f"ungültiger Name: {name}")
        return p

    # --- Eintragen --------------------------------------------
    def record(self, original: str, signature: str, dest: str | Path) -> str | None:
        """Hält eine soeben verschobene Datei fest und sperrt sie.
        Gibt den Namen innerhalb der Quarantäne zurück (None, wenn Datei fehlt)."""
        dest = Path(dest)
        try:
            name = str(dest.resolve().relative_to(self.dir.resolve()))
        except (ValueError, OSError):
            return None
        if not dest.is_file():
            return None
        try:
            st = dest.stat()
            meta = {
                "original": original,
                "signature": signature,
                "time": datetime.now().isoformat(timespec="seconds"),
                "size": st.st_size,
                "mode": st.st_mode & 0o7777,
                "mtime": st.st_mtime,
                "sha256": _sha256(dest),
            }
        except OSError:
            return None
        entries = self._load()
        entries[name] = meta
        self._save(entries)
        harden_file(dest)
        return name

    # --- Auflisten --------------------------------------------
    def list_entries(self) -> list[dict]:
        """Alle Dateien in der Quarantäne (neueste zuerst) mit Metadaten.
        Dateien ohne Eintrag (z. B. von älteren Versionen) erscheinen ohne
        Herkunft; Einträge ohne Datei werden aufgeräumt."""
        if not self.dir.is_dir():
            return []
        entries = self._load()
        result, present = [], set()
        for f in self.dir.rglob("*"):
            if not f.is_file() or f.is_symlink() or f.name.startswith("."):
                continue
            name = str(f.relative_to(self.dir))
            present.add(name)
            meta = entries.get(name, {})
            try:
                st = f.stat()
            except OSError:
                continue
            result.append({
                "name": name,
                "path": str(f),
                "size": st.st_size,
                "original": meta.get("original"),
                "signature": meta.get("signature"),
                "time": meta.get("time") or datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "sha256": meta.get("sha256"),
                "mode": meta.get("mode"),
                "known": bool(meta),
            })
        stale = [n for n in entries if n not in present]
        if stale:
            for n in stale:
                entries.pop(n, None)
            try:
                self._save(entries)
            except OSError:
                pass
        result.sort(key=lambda e: e["time"], reverse=True)
        return result

    # --- Wiederherstellen / Löschen ---------------------------
    def restore(self, name: str, target_dir: Path | None = None) -> Path:
        """Stellt eine Datei wieder her (an den Ursprungsort oder in ``target_dir``).
        Eine vorhandene Datei wird nie überschrieben (FileExistsError)."""
        src = self._file(name)
        if not src.is_file():
            raise FileNotFoundError(name)
        entries = self._load()
        meta = entries.get(name, {})
        original = meta.get("original")
        if target_dir is not None:
            dest = Path(target_dir) / (Path(original).name if original else src.name)
        elif original:
            dest = Path(original)
        else:
            raise LookupError("Ursprungsort unbekannt")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(str(dest))
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        try:
            os.chmod(dest, meta.get("mode") or 0o644)
        except OSError:
            pass
        entries.pop(name, None)
        self._save(entries)
        return dest

    def delete(self, name: str) -> None:
        self._file(name).unlink()
        entries = self._load()
        if entries.pop(name, None) is not None:
            self._save(entries)

    def delete_all(self) -> int:
        """Löscht alle Dateien in der Quarantäne und leert den Index."""
        count = 0
        for e in self.list_entries():
            try:
                Path(e["path"]).unlink()
                count += 1
            except OSError:
                pass
        if self._index_path.exists():
            self._save({})
        return count


# ──────────────────────────────────────────────────────────────
# Umzug vom alten Standardordner
# ──────────────────────────────────────────────────────────────

def migrate_default_quarantine(config: dict) -> str | None:
    """Verschiebt die Quarantäne vom alten Standardordner (Downloads/infected_files)
    in den neuen. Nur wenn der Benutzer den alten Standard verwendet; ein selbst
    gewählter Ordner bleibt unberührt. Schlägt das Verschieben fehl, wird alles
    zurückgesetzt und der alte Ordner weiterverwendet.

    Rückgabe: Meldung für das Terminal (oder None, wenn nichts zu tun war)."""
    legacy, new = legacy_quarantine_dir(), default_quarantine_dir()
    if Path(config.get("infected_dir", "")) != legacy:
        return None

    files = [f for f in legacy.rglob("*") if f.is_file()] if legacy.is_dir() else []
    ensure_dir(new)
    moved: list[tuple[Path, Path]] = []
    try:
        for f in files:
            target = new / f.relative_to(legacy)
            if target.exists():
                target = new / f"{f.stem}.migriert{f.suffix}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(target))
            moved.append((f, target))
    except Exception:
        for src, dst in reversed(moved):          # zurückrollen
            try:
                shutil.move(str(dst), str(src))
            except Exception:
                pass
        return None                                # alter Ordner bleibt aktiv

    for _src, dst in moved:
        harden_file(dst)
    try:                                           # leere alte Ordner entfernen
        for d in sorted((p for p in legacy.rglob("*") if p.is_dir()), reverse=True):
            d.rmdir()
        legacy.rmdir()
    except OSError:
        pass
    config["infected_dir"] = str(new)
    return str(new)

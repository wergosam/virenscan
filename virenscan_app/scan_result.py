#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Ergebnis eines Scans (ohne Qt, daher testbar): Zusammenfassung, Funde, Meldungstext."""
from __future__ import annotations

from dataclasses import dataclass, field

from .quarantine import parse_found, parse_moved
from .system_utils import _parse_scan_summary


@dataclass
class Detection:
    path: str
    signature: str
    moved_to: str | None = None


@dataclass
class ScanResult:
    label: str
    returncode: int
    scanned: int | None = None
    infected: int | None = None
    errors: int | None = None
    duration_s: int = 0
    detections: list[Detection] = field(default_factory=list)

    @property
    def status(self) -> str:
        """clean | infected | error  (clamscan: 0 sauber, 1 Funde, sonst Fehler)"""
        return {0: "clean", 1: "infected"}.get(self.returncode, "error")

    @property
    def infected_count(self) -> int:
        """Anzahl Funde: bevorzugt die Zahl von ClamAV, sonst die gezählten Zeilen."""
        return self.infected if self.infected is not None else len(self.detections)

    @property
    def duration_text(self) -> str:
        m, s = divmod(max(0, int(self.duration_s)), 60)
        return f"{m}m {s}s"


def build_result(label: str, returncode: int, lines: list[str], duration_s: float = 0) -> ScanResult:
    """Wertet die Ausgabe eines Scans aus (Zusammenfassung + Fund-Zeilen)."""
    summary = _parse_scan_summary("\n".join(lines))
    found: dict[str, Detection] = {}
    for line in lines:
        hit = parse_found(line)
        if hit:
            found[hit[0]] = Detection(hit[0], hit[1])
            continue
        moved = parse_moved(line)
        if moved and moved[0] in found:
            found[moved[0]].moved_to = moved[1]
    return ScanResult(label=label, returncode=returncode, scanned=summary["scanned"],
                      infected=summary["infected"], errors=summary["errors"],
                      duration_s=int(duration_s), detections=list(found.values()))


def notification(result: ScanResult, tr) -> tuple[str, str, str]:
    """(Titel, Text, Stufe) für Tray-/Desktop-Meldung; Stufe: info | warning | critical."""
    if result.status == "clean":
        return (tr("scan.notify_done_title"), tr("scan.notify_done_body", duration=result.duration_text), "info")
    if result.status == "infected":
        body = tr("scan.notify_infected_body", count=result.infected_count)
        if result.detections:
            first = result.detections[0]
            body += "\n" + f"{first.path.rsplit('/', 1)[-1]}: {first.signature}"
            if len(result.detections) > 1:
                body += "\n" + tr("scan.notify_and_more", count=len(result.detections) - 1)
        return (tr("scan.notify_infected_title"), body, "critical")
    return (tr("scan.notify_error_title"), tr("scan.notify_error_body", code=result.returncode), "warning")

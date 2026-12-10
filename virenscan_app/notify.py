#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Meldungen über Scan-Ergebnisse an Webhook und E-Mail (ohne Qt, daher testbar).

Gedacht für geplante Scans, die ohne Fenster laufen. Alle Funktionen geben statt
Ausnahmen eine Fehlermeldung zurück (oder None bei Erfolg) – ein nicht erreichbarer
Server darf einen Scan nie scheitern lassen.

Konfiguration:
    remote_webhook_url     http(s)-Adresse; bekommt eine JSON-Nachricht per POST
    remote_mail_to         Empfänger (Komma/Semikolon/Leerzeichen getrennt); Versand über "sendmail"
    scheduled_only_problems  True (Standard): sauberer Scan = keine Meldung
"""
from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import urllib.error
import urllib.request
from email.message import EmailMessage
from urllib.parse import urlparse

MAIL_RE = re.compile(r"^[^@\s,;<>\"'()\[\]\\]+@[^@\s,;<>\"'()\[\]\\]+\.[^@\s,;<>\"'()\[\]\\]+$")
MAX_DETECTIONS = 20
PRIORITY = {"info": 2, "warning": 5, "critical": 8}      # Gotify-Skala


def validate_webhook(url) -> str | None:
    """None = in Ordnung, sonst Fehlerschlüssel."""
    if not isinstance(url, str) or not url.strip():
        return "remote.err_url"
    url = url.strip()                       # beim Einfügen bleibt oft ein Leerzeichen am Rand
    if any(c in url for c in "\r\n\0 "):
        return "remote.err_url"
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return "remote.err_url"
    return None


def parse_recipients(text) -> tuple[list[str], list[str]]:
    """Text -> (gültige Adressen, ungültige Eingaben). Trennzeichen: Komma, Semikolon, Leerraum."""
    valid, invalid = [], []
    for item in re.split(r"[,;\s]+", text or ""):
        if not item:
            continue
        if not MAIL_RE.match(item):
            invalid.append(item)
        elif item not in valid:
            valid.append(item)
    return valid, invalid


def should_send(result, only_problems: bool) -> bool:
    return not only_problems or result.status != "clean"


def build_payload(result, title: str, body: str, level: str, host: str) -> dict:
    """JSON für den Webhook. Die Felder title/message (Gotify), text (Slack, Mattermost) und
    content (Discord) decken die gängigen Dienste ab; der Rest ist für eigene Empfänger."""
    return {
        "title": title, "message": body, "text": f"{title}\n{body}", "content": f"**{title}**\n{body}",
        "priority": PRIORITY.get(level, 2), "status": result.status, "label": result.label,
        "scanned": result.scanned, "infected": result.infected_count, "errors": result.errors,
        "duration_seconds": result.duration_s, "host": host,
        "detections": [{"path": d.path, "signature": d.signature, "moved_to": d.moved_to}
                       for d in result.detections[:MAX_DETECTIONS]],
    }


def send_webhook(url: str, data: dict, timeout: float = 10, opener=urllib.request.urlopen) -> str | None:
    """Sendet JSON per POST. Rückgabe: Fehlertext oder None."""
    if validate_webhook(url):
        return "invalid URL"
    request = urllib.request.Request(
        url.strip(), data=json.dumps(data, ensure_ascii=False).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "virenscanner"})
    try:
        with opener(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
        return None if 200 <= status < 300 else f"HTTP {status}"
    except urllib.error.HTTPError as ex:
        return f"HTTP {ex.code}"
    except (urllib.error.URLError, OSError, ValueError) as ex:
        return str(getattr(ex, "reason", ex))


def _one_line(text: str) -> str:
    return re.sub(r"[\r\n]+", " ", text).strip()


def build_mail(recipients: list[str], subject: str, body: str, host: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"virenscanner@{host}"
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = _one_line(f"[Virenscanner] {subject}")          # nie Zeilenumbrüche in Kopfzeilen
    msg.set_content(body, charset="utf-8")
    return msg


def send_mail(recipients: list[str], subject: str, body: str, host: str = "localhost",
              sendmail: str | None = None, runner=subprocess.run) -> str | None:
    """Versand über das Programm "sendmail" (postfix, exim, msmtp, … liefern es mit)."""
    if not recipients:
        return "no recipients"
    program = sendmail or shutil.which("sendmail")
    if not program:
        return "sendmail not found"
    msg = build_mail(recipients, subject, body, host)
    try:
        r = runner([program, "-t", "-oi"], input=msg.as_bytes(), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as ex:
        return str(ex)
    if r.returncode != 0:
        return (r.stderr or b"").decode("utf-8", "replace").strip() or f"exit code {r.returncode}"
    return None


def notify_remote(result, cfg: dict, title: str, body: str, level: str,
                  host: str | None = None, webhook=send_webhook, mail=send_mail) -> list[str]:
    """Meldet das Ergebnis an die konfigurierten Ziele. Rückgabe: Liste von Fehlermeldungen."""
    if not should_send(result, cfg.get("scheduled_only_problems", True)):
        return []
    host = host or socket.gethostname()
    errors: list[str] = []
    url = (cfg.get("remote_webhook_url") or "").strip()
    if url:
        err = webhook(url, build_payload(result, title, body, level, host))
        if err:
            errors.append(f"webhook: {err}")
    recipients, _bad = parse_recipients(cfg.get("remote_mail_to") or "")
    if recipients:
        err = mail(recipients, title, f"{body}\n\n{result.label}\nHost: {host}", host)
        if err:
            errors.append(f"mail: {err}")
    return errors

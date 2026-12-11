# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Meldungen an Webhook und E-Mail: Prüfung der Eingaben, echter HTTP-Empfang, sendmail-Ersatz."""
import email
import json
import tempfile
import threading
import time
import unittest
from email import policy
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from tests import stub_commands
from virenscan_app import notify, scan_result as sr

INFECTED = sr.build_result("Geplanter Scan: /home/u", 1, [
    "/home/u/a.exe: Win.Test.EICAR FOUND", "/home/u/a.exe: moved to '/q/a.exe'",
    "Scanned files: 40", "Infected files: 1", "Total errors: 0"], 75)
CLEAN = sr.build_result("Geplanter Scan: /home/u", 0, ["Scanned files: 40", "Infected files: 0"], 10)


class Receiver:
    """Kleiner HTTP-Server, der Anfragen aufzeichnet."""

    def __init__(self, status=200, delay=0.0):
        outer = self
        self.requests, self.status, self.delay = [], status, delay

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                time.sleep(outer.delay)
                try:
                    self.send_response(outer.status); self.end_headers()
                except OSError:
                    pass

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/hook"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown(); self.server.server_close()


class Validation(unittest.TestCase):
    def test_webhook_urls(self):
        for ok in ("http://localhost:8080/x", "https://example.org/hook?token=abc", " https://example.org/a "):
            with self.subTest(ok):
                self.assertIsNone(notify.validate_webhook(ok))
        for bad in ("", "   ", None, 5, "ftp://x/y", "http://", "javascript:alert(1)", "file:///etc/passwd",
                    "http://a b/c", "http://x/\nHost: evil", "https:///nohost"):
            with self.subTest(repr(bad)):
                self.assertEqual(notify.validate_webhook(bad), "remote.err_url")

    def test_recipients(self):
        self.assertEqual(notify.parse_recipients("a@b.ch, c@d.org;a@b.ch  e@f.io"),
                         (["a@b.ch", "c@d.org", "e@f.io"], []))
        self.assertEqual(notify.parse_recipients("kaputt, x@y, <a@b.ch>"), ([], ["kaputt", "x@y", "<a@b.ch>"]))
        self.assertEqual(notify.parse_recipients(""), ([], []))
        self.assertEqual(notify.parse_recipients(None), ([], []))

    def test_no_header_injection_through_addresses(self):
        valid, invalid = notify.parse_recipients('a@b.ch\nBcc: evil@x.org')
        for addr in valid:
            self.assertNotIn("\n", addr)
        self.assertIn("Bcc:", invalid)

    def test_should_send(self):
        self.assertFalse(notify.should_send(CLEAN, True))
        self.assertTrue(notify.should_send(CLEAN, False))
        self.assertTrue(notify.should_send(INFECTED, True))
        self.assertTrue(notify.should_send(sr.ScanResult("x", 2), True))


class Payload(unittest.TestCase):
    def test_fields_for_common_services(self):
        p = notify.build_payload(INFECTED, "Titel", "Text", "critical", "rechner")
        self.assertEqual((p["title"], p["message"], p["priority"]), ("Titel", "Text", 8))
        self.assertEqual(p["text"], "Titel\nText")
        self.assertIn("Titel", p["content"])
        self.assertEqual((p["status"], p["infected"], p["scanned"], p["host"]), ("infected", 1, 40, "rechner"))
        self.assertEqual(p["detections"], [{"path": "/home/u/a.exe", "signature": "Win.Test.EICAR", "moved_to": "/q/a.exe"}])

    def test_detections_are_capped(self):
        many = sr.build_result("x", 1, [f"/f/{i}: S FOUND" for i in range(100)], 1)
        self.assertEqual(len(notify.build_payload(many, "t", "b", "critical", "h")["detections"]), notify.MAX_DETECTIONS)

    def test_priorities(self):
        self.assertEqual([notify.build_payload(CLEAN, "t", "b", l, "h")["priority"] for l in ("info", "warning", "critical")], [2, 5, 8])


class Webhook(unittest.TestCase):
    def test_delivers_json_with_unicode(self):
        srv = Receiver(); self.addCleanup(srv.close)
        data = notify.build_payload(INFECTED, "⚠ Infiziert!", "Größe & Mühe", "critical", "h")
        self.assertIsNone(notify.send_webhook(srv.url, data))
        [req] = srv.requests
        self.assertEqual(req["path"], "/hook")
        self.assertIn("application/json", req["headers"]["Content-Type"])
        self.assertEqual(json.loads(req["body"].decode("utf-8"))["message"], "Größe & Mühe")

    def test_http_errors_are_reported_not_raised(self):
        srv = Receiver(status=500); self.addCleanup(srv.close)
        self.assertEqual(notify.send_webhook(srv.url, {}), "HTTP 500")

    def test_unreachable_server(self):
        err = notify.send_webhook("http://127.0.0.1:9/x", {}, timeout=2)
        self.assertTrue(err)

    def test_timeout_returns_quickly(self):
        srv = Receiver(delay=2.0); self.addCleanup(srv.close)
        started = time.monotonic()
        self.assertTrue(notify.send_webhook(srv.url, {}, timeout=0.3))
        self.assertLess(time.monotonic() - started, 1.5)

    def test_invalid_url_never_connects(self):
        self.assertEqual(notify.send_webhook("file:///etc/passwd", {}), "invalid URL")


class Mail(unittest.TestCase):
    def setUp(self):
        bin_dir, self.log = stub_commands(("sendmail",), 'cat > "$(dirname "$0")/mail.txt"')
        self.sendmail = str(bin_dir / "sendmail")
        self.mail = bin_dir / "mail.txt"

    def sent(self):
        return email.message_from_bytes(self.mail.read_bytes(), policy=policy.default)

    def test_message(self):
        self.assertIsNone(notify.send_mail(["a@b.ch", "c@d.org"], "⚠ Infiziert!", "Zeile 1\nZeile 2 ä", "rechner", self.sendmail))
        msg = self.sent()
        self.assertEqual(msg["To"], "a@b.ch, c@d.org")
        self.assertEqual(msg["From"], "virenscanner@rechner")
        self.assertEqual(msg["Subject"], "[Virenscanner] ⚠ Infiziert!")
        self.assertIn("Zeile 2 ä", msg.get_content())
        self.assertIn("-t -oi", self.log.read_text())            # Empfänger aus den Kopfzeilen, Punkt-Zeilen sicher

    def test_newlines_in_the_subject_cannot_inject_headers(self):
        notify.send_mail(["a@b.ch"], "Hallo\nBcc: evil@x.org", "Text", "h", self.sendmail)
        msg = self.sent()
        self.assertIsNone(msg["Bcc"])
        self.assertNotIn("\n", str(msg["Subject"]))

    def test_failure_text_is_returned(self):
        bin_dir, _ = stub_commands(("sendmail",), 'echo "queue full" >&2; exit 75')
        err = notify.send_mail(["a@b.ch"], "t", "b", "h", str(bin_dir / "sendmail"))
        self.assertEqual(err, "queue full")

    def test_missing_sendmail_and_no_recipients(self):
        with mock.patch.object(notify.shutil, "which", lambda n: None):
            self.assertEqual(notify.send_mail(["a@b.ch"], "t", "b"), "sendmail not found")
        self.assertEqual(notify.send_mail([], "t", "b", sendmail=self.sendmail), "no recipients")

    def test_unusable_program(self):
        self.assertTrue(notify.send_mail(["a@b.ch"], "t", "b", sendmail="/gibt/es/nicht"))


class Dispatch(unittest.TestCase):
    CFG = {"remote_webhook_url": "http://x/y", "remote_mail_to": "a@b.ch, bad", "scheduled_only_problems": True}

    def run_(self, result, cfg=None, webhook_err=None, mail_err=None):
        calls = {"webhook": [], "mail": []}
        errors = notify.notify_remote(
            result, cfg or self.CFG, "Titel", "Text", "critical", host="h",
            webhook=lambda url, data: calls["webhook"].append((url, data)) or webhook_err,
            mail=lambda to, subj, body, host: calls["mail"].append((to, subj, body, host)) or mail_err)
        return errors, calls

    def test_problem_is_sent_to_both_channels(self):
        errors, calls = self.run_(INFECTED)
        self.assertEqual(errors, [])
        self.assertEqual(calls["webhook"][0][0], "http://x/y")
        self.assertEqual(calls["mail"][0][0], ["a@b.ch"])          # ungültige Adresse wird ausgelassen
        self.assertIn("Geplanter Scan", calls["mail"][0][2])

    def test_clean_scan_is_silent_by_default(self):
        _, calls = self.run_(CLEAN)
        self.assertEqual(calls, {"webhook": [], "mail": []})

    def test_clean_scan_can_be_reported(self):
        _, calls = self.run_(CLEAN, {**self.CFG, "scheduled_only_problems": False})
        self.assertEqual((len(calls["webhook"]), len(calls["mail"])), (1, 1))

    def test_nothing_configured_nothing_sent(self):
        errors, calls = self.run_(INFECTED, {"scheduled_only_problems": True})
        self.assertEqual((errors, calls), ([], {"webhook": [], "mail": []}))

    def test_a_failing_webhook_does_not_block_the_mail(self):
        errors, calls = self.run_(INFECTED, webhook_err="HTTP 502")
        self.assertEqual(errors, ["webhook: HTTP 502"])
        self.assertEqual(len(calls["mail"]), 1)

    def test_both_failures_are_collected(self):
        errors, _ = self.run_(INFECTED, webhook_err="a", mail_err="b")
        self.assertEqual(errors, ["webhook: a", "mail: b"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""
MiMo Mail API — serves OTP data from SQLite for the account generator.

Usage:
    python mail_api.py
    python mail_api.py 0.0.0.0 8080

Endpoints:
    GET /otp?recipient=mimo_xxx@mimo.cepanpesan.web.id
    GET /emails?recipient=mimo_xxx@mimo.cepanpesan.web.id
    GET /health
"""

import json
import os
import re
import sqlite3
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

DB_PATH = os.environ.get("MIMO_MAIL_DB", "/opt/mimo/mails.db")


class MailAPIHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/health":
            self._json_response(200, {"status": "ok"})

        elif path == "/otp":
            recipient = params.get("recipient", [""])[0].lower()
            if not recipient:
                self._json_response(400, {"error": "missing recipient param"})
                return
            otp = self._get_otp(recipient)
            if otp:
                self._json_response(200, {"otp": otp, "recipient": recipient})
            else:
                self._json_response(404, {"error": "otp not found", "recipient": recipient})

        elif path == "/emails":
            recipient = params.get("recipient", [""])[0].lower()
            if not recipient:
                self._json_response(400, {"error": "missing recipient param"})
                return
            emails = self._get_emails(recipient)
            self._json_response(200, {"recipient": recipient, "emails": emails})

        else:
            self._json_response(404, {"error": "not found"})

    def _get_otp(self, recipient: str) -> str:
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.execute(
                "SELECT body FROM emails WHERE recipient = ? "
                "ORDER BY received_at DESC LIMIT 10",
                (recipient,),
            )
            rows = cursor.fetchall()
            conn.close()

            for row in rows:
                body = row[0] or ""
                clean = re.sub(r"<[^>]+>", " ", body)
                clean = re.sub(r"\s+", " ", clean)

                match = re.search(
                    r"verification code is\s*(\d{6})", clean, re.IGNORECASE
                )
                if match:
                    return match.group(1)

                match = re.search(r"\b(\d{6})\b", clean)
                if match:
                    return match.group(1)

            return ""
        except Exception:
            return ""

    def _get_emails(self, recipient: str) -> list:
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.execute(
                "SELECT id, sender, subject, body, received_at "
                "FROM emails WHERE recipient = ? "
                "ORDER BY received_at DESC LIMIT 20",
                (recipient,),
            )
            rows = cursor.fetchall()
            conn.close()

            return [
                {
                    "id": row[0],
                    "sender": row[1],
                    "subject": row[2],
                    "body": row[3],
                    "received_at": row[4],
                }
                for row in rows
            ]
        except Exception:
            return []

    def _json_response(self, code: int, data: dict) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def log_message(self, format, *args):
        print(f"  [api] {args[0]}")


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8080

    db_path = os.environ.get("MIMO_MAIL_DB", DB_PATH)
    print(f"  [api] Listening on {host}:{port}")
    print(f"  [api] DB: {db_path}")

    server = HTTPServer((host, port), MailAPIHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
        print("\n  [api] Stopped")


if __name__ == "__main__":
    main()

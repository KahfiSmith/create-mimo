#!/usr/bin/env python3
"""
MiMo SMTP Receiver — listens on port 25, stores incoming emails in SQLite.

    Usage:
        python smtp_server.py mimo.cepanpesan.web.id
        python smtp_server.py mimo.cepanpesan.web.id 0.0.0.0 1025

Environment:
    MIMO_MAIL_DB — path to SQLite database (default: /var/lib/mimo/mails.db)
"""

import asyncio
import email
import email.message
import os
import re
import sqlite3
import sys

from aiosmtpd.controller import Controller


DB_PATH = os.environ.get("MIMO_MAIL_DB", "/opt/mimo/mails.db")


def init_db(path: str = DB_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS emails (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient   TEXT    NOT NULL,
            sender      TEXT    NOT NULL,
            subject     TEXT    DEFAULT '',
            body        TEXT    DEFAULT '',
            received_at TEXT    DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_recipient ON emails(recipient)"
    )
    conn.commit()
    conn.close()


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        text_body = ""
        html_body = ""
        for part in msg.walk():
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            if ctype == "text/plain":
                text_body = payload.decode("utf-8", errors="replace")
            elif ctype == "text/html":
                html_body = payload.decode("utf-8", errors="replace")
        if text_body:
            return text_body
        if html_body:
            return re.sub(r"<[^>]+>", " ", html_body)
        return ""

    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    text = payload.decode("utf-8", errors="replace")
    if msg.get_content_type() == "text/html":
        return re.sub(r"<[^>]+>", " ", text)
    return text


class MimoMailHandler:
    def __init__(self, domain: str, db_path: str = DB_PATH) -> None:
        self.domain = domain.lower()
        self.db_path = db_path

    async def handle_RCPT(
        self, server, session, envelope, address, rcpt_options
    ):
        if not address.lower().endswith(f"@{self.domain}"):
            return "550 Not relaying to that domain"
        envelope.rcpt_tos.append(address)
        return "250 OK"

    async def handle_DATA(self, server, session, envelope):
        msg = email.message_from_bytes(envelope.content)
        for recipient in envelope.rcpt_tos:
            recipient = recipient.lower()
            sender = envelope.mail_from
            subject = msg.get("subject", "")
            body = _extract_body(msg)

            conn = sqlite3.connect(self.db_path)
            conn.execute(
                "INSERT INTO emails (recipient, sender, subject, body) "
                "VALUES (?, ?, ?, ?)",
                (recipient, sender, subject, body),
            )
            conn.commit()
            conn.close()

            print(f"  [smtp] {sender} -> {recipient}")

        return "250 Message accepted"


def main() -> None:
    domain = sys.argv[1] if len(sys.argv) > 1 else "mimodomain.com"
    host = sys.argv[2] if len(sys.argv) > 2 else "0.0.0.0"
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 25

    db_path = os.environ.get("MIMO_MAIL_DB", DB_PATH)
    init_db(db_path)

    handler = MimoMailHandler(domain=domain, db_path=db_path)
    controller = Controller(handler, hostname=host, port=port)

    print(f"  [smtp] Listening on {host}:{port} for @{domain}")
    print(f"  [smtp] DB: {db_path}")

    controller.start()
    try:
        while True:
            pass
    except KeyboardInterrupt:
        controller.stop()
        print("\n  [smtp] Stopped")


if __name__ == "__main__":
    main()

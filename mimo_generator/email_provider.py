import asyncio
import re
import secrets
import sqlite3
import string
from datetime import datetime, timezone
from typing import Any, Optional

import httpx


TEMP_MAIL_BASE = "https://tinyhost.shop"
FALLBACK_DOMAINS = ["graphiclens.site", "sewink.my.id", "nexorabio.pro.vn"]

DEFAULT_DB_PATH = "/opt/mimo/mails.db"


class TempMail:
    def __init__(self) -> None:
        self.address: str = ""
        self._domain: str = ""
        self._local: str = ""

    async def create_inbox(self) -> str:
        alphabet = string.ascii_lowercase + string.digits
        length = secrets.randbelow(3) + 8
        self._local = "mimo" + "".join(secrets.choice(alphabet) for _ in range(length))
        self._domain = await self._get_domain()
        self.address = f"{self._local}@{self._domain}"
        return self.address

    async def _get_domain(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{TEMP_MAIL_BASE}/api/random-domains/?limit=10",
                    headers={"Accept": "application/json"},
                )
                if resp.is_success:
                    data: Any = resp.json()
                    domains = data.get("domains", []) if isinstance(data, dict) else data
                    if domains and isinstance(domains, list):
                        valid = [d for d in domains if d]
                        if valid:
                            return secrets.choice(valid)
        except Exception:
            pass
        return secrets.choice(FALLBACK_DOMAINS)

    async def poll_otp(
        self,
        max_retries: int = 30,
        poll_seconds: int = 3,
        newer_than: Optional[datetime] = None,
    ) -> str:
        if newer_than is None:
            newer_than = datetime.now(timezone.utc)

        url = (
            f"{TEMP_MAIL_BASE}/api/email"
            f"/{self._domain}/{self._local}/?page=1&limit=100"
        )

        for attempt in range(1, max_retries + 1):
            await asyncio.sleep(poll_seconds)

            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    resp = await client.get(url, headers={"Accept": "application/json"})
                    if not resp.is_success:
                        continue

                    data: Any = resp.json()
                    emails = []
                    if isinstance(data, dict):
                        emails = data.get("emails") or data.get("messages") or []
                    elif isinstance(data, list):
                        emails = data

                    if not emails:
                        continue

                    for mail in emails:
                        body = " ".join(
                            str(mail.get(k, ""))
                            for k in ("subject", "body", "html_body", "text", "intro")
                        )
                        clean = re.sub(r"<[^>]+>", " ", body)
                        clean = re.sub(r"\s+", " ", clean)

                        match = re.search(
                            r"verification code is\s*(\d{6})", clean, re.IGNORECASE
                        )
                        if match:
                            return match.group(1)

            except (httpx.HTTPError, httpx.TimeoutException):
                continue

        raise TimeoutError(
            f"OTP not found after {max_retries} polls at {self.address}"
        )

    async def close(self) -> None:
        pass


class LocalMail:
    def __init__(self, domain: str, db_path: str = DEFAULT_DB_PATH) -> None:
        self.domain = domain.lower()
        self.db_path = db_path
        self.address: str = ""
        self._local: str = ""

    async def create_inbox(self) -> str:
        alphabet = string.ascii_lowercase + string.digits
        length = secrets.randbelow(3) + 8
        self._local = "mimo" + "".join(secrets.choice(alphabet) for _ in range(length))
        self.address = f"{self._local}@{self.domain}"
        return self.address

    async def poll_otp(
        self,
        max_retries: int = 30,
        poll_seconds: int = 3,
        newer_than: Optional[datetime] = None,
    ) -> str:
        if newer_than is None:
            newer_than = datetime.now(timezone.utc)

        for attempt in range(1, max_retries + 1):
            await asyncio.sleep(poll_seconds)
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.execute(
                    "SELECT body FROM emails WHERE recipient = ? "
                    "ORDER BY received_at DESC LIMIT 5",
                    (self.address.lower(),),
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
            except Exception:
                continue

        raise TimeoutError(
            f"OTP not found after {max_retries} polls for {self.address}"
        )

    async def close(self) -> None:
        pass


class APIMail:
    def __init__(self, domain: str, api_url: str = "http://43.156.164.17:8080") -> None:
        self.domain = domain.lower()
        self.api_url = api_url.rstrip("/")
        self.address: str = ""
        self._local: str = ""

    async def create_inbox(self) -> str:
        alphabet = string.ascii_lowercase + string.digits
        length = secrets.randbelow(3) + 8
        self._local = "mimo" + "".join(secrets.choice(alphabet) for _ in range(length))
        self.address = f"{self._local}@{self.domain}"
        return self.address

    async def poll_otp(
        self,
        max_retries: int = 30,
        poll_seconds: int = 3,
        newer_than: Optional[datetime] = None,
    ) -> str:
        if newer_than is None:
            newer_than = datetime.now(timezone.utc)

        url = f"{self.api_url}/otp?recipient={self.address.lower()}"

        for attempt in range(1, max_retries + 1):
            await asyncio.sleep(poll_seconds)
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    resp = await client.get(url)
                    if resp.is_success:
                        data = resp.json()
                        otp = data.get("otp", "")
                        if otp:
                            return otp
            except Exception:
                continue

        raise TimeoutError(
            f"OTP not found after {max_retries} polls for {self.address}"
        )

    async def close(self) -> None:
        pass

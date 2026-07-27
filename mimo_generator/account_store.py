import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class AccountStore:
    def __init__(self, output_dir: str = "output") -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._accounts_file = self.output_dir / "accounts.json"
        self._keys_file = self.output_dir / "success_keys.txt"
        self._failed_file = self.output_dir / "failed_accounts.csv"
        self._accounts: list[dict[str, Any]] = self._load_existing()

    def _load_existing(self) -> list[dict[str, Any]]:
        if self._accounts_file.exists():
            try:
                with open(self._accounts_file) as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return []
        return []

    def save_account(
        self,
        email: str,
        password: str,
        region: str,
        api_key: Optional[str],
        invite_redeemed: bool,
        status: str,
        elapsed_seconds: int,
        error: Optional[str] = None,
    ) -> None:
        record = {
            "email": email,
            "password": password,
            "region": region,
            "api_key": api_key,
            "invite_redeemed": invite_redeemed,
            "status": status,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "elapsed_seconds": elapsed_seconds,
        }
        if error:
            record["error"] = error

        self._accounts.append(record)
        self._flush_json()

        if api_key and status == "success":
            self._append_key(api_key)

        if status == "failed" and error:
            self._append_failed(email, error)

        self._print_summary(record)

    def _flush_json(self) -> None:
        with open(self._accounts_file, "w") as f:
            json.dump(self._accounts, f, indent=2)

    def _append_key(self, api_key: str) -> None:
        count = 0
        if self._keys_file.exists():
            with open(self._keys_file) as f:
                count = len([l for l in f.read().split("\n") if l.strip()])

        with open(self._keys_file, "a") as f:
            f.write(f"{count + 1}. {api_key}\n")

    def _append_failed(self, email: str, error: str) -> None:
        exists = self._failed_file.exists()
        with open(self._failed_file, "a") as f:
            if not exists:
                f.write("email,error\n")
            escaped = error.replace('"', '""')
            f.write(f'{email},"{escaped}"\n')

    def _print_summary(self, record: dict[str, Any]) -> None:
        status_icon = "✓" if record["status"] == "success" else "✗"
        print(f"\n  [{status_icon}] {record['email']}")
        print(f"      Status:   {record['status']}")
        print(f"      Region:   {record['region']}")
        if record.get("api_key"):
            key = record["api_key"]
            print(f"      API Key:  {key[:16]}...{key[-4:]}")
        print(f"      Invite:   {'Redeemed' if record['invite_redeemed'] else 'Skipped'}")
        print(f"      Elapsed:  {record['elapsed_seconds']}s")
        if record.get("error"):
            print(f"      Error:    {record['error']}")

    def get_summary(self) -> dict[str, int]:
        total = len(self._accounts)
        success = sum(1 for a in self._accounts if a["status"] == "success")
        failed = total - success
        keys = sum(1 for a in self._accounts if a.get("api_key"))
        invites = sum(1 for a in self._accounts if a.get("invite_redeemed"))
        return {
            "total": total,
            "success": success,
            "failed": failed,
            "api_keys": keys,
            "invites_redeemed": invites,
        }

    @property
    def accounts_json_path(self) -> Path:
        return self._accounts_file

    @property
    def keys_txt_path(self) -> Path:
        return self._keys_file

#!/usr/bin/env python3
"""
MiMo Account Generator — E2E Automation

Creates Xiaomi MiMo accounts, redeems invite codes, and extracts API keys.

Usage:
    python run_mimo.py --count 5
    python run_mimo.py --count 10 --headless --invite XFEH6J
    python run_mimo.py --count 3 --proxy proxies.txt
"""

import argparse
import asyncio
import sys

from mimo_generator.config import Config
from mimo_generator.orchestrator import Orchestrator


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MiMo Account Generator — bulk create Xiaomi MiMo accounts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "-n", "--count",
        type=int,
        default=1,
        help="Number of accounts to create (default: 1)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser in headless mode (not recommended for captcha)",
    )
    parser.add_argument(
        "--invite",
        type=str,
        default="XFEH6J",
        help="MiMo invite code to redeem (default: XFEH6J)",
    )
    parser.add_argument(
        "--no-invite",
        action="store_true",
        help="Skip invite code redemption",
    )
    parser.add_argument(
        "--proxy",
        type=str,
        help="Path to proxy list file (one per line)",
    )
    parser.add_argument(
        "--slow-mo",
        type=int,
        default=50,
        help="Browser slow-mo delay in ms (default: 50)",
    )
    parser.add_argument(
        "--typing-delay",
        type=int,
        default=80,
        help="Typing delay per character in ms (default: 80)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="output",
        help="Output directory for results (default: output)",
    )
    parser.add_argument(
        "--domain",
        type=str,
        default="",
        help="Custom domain for email receiving (uses local SMTP + SQLite)",
    )
    parser.add_argument(
        "--mail-db",
        type=str,
        default="/opt/mimo/mails.db",
        help="Path to mail SQLite database (default: /opt/mimo/mails.db)",
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="",
        help="API URL for OTP polling (e.g. http://43.156.164.17:8080)",
    )
    parser.add_argument(
        "--auto-captcha",
        action="store_true",
        help="Attempt automatic captcha solving via audio bypass",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    config = Config(
        account_count=args.count,
        headless=args.headless,
        invite_code="" if args.no_invite else args.invite,
        proxy_file=args.proxy,
        slow_mo_ms=args.slow_mo,
        typing_delay_ms=args.typing_delay,
        output_dir=args.output,
        screenshot_dir=args.output,
        custom_domain=args.domain,
        mail_db_path=args.mail_db,
        api_url=args.api_url,
        auto_captcha=args.auto_captcha,
    )

    orchestrator = Orchestrator(config)

    try:
        asyncio.run(orchestrator.run_all())
    except KeyboardInterrupt:
        print("\n\nInterrupted by user. Exiting...")
        summary = orchestrator.store.get_summary()
        if summary["total"] > 0:
            print(f"Partial results: {summary['success']}/{summary['total']} accounts")
        sys.exit(1)


if __name__ == "__main__":
    main()

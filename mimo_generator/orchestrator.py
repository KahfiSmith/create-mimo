import asyncio
import time
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Playwright, async_playwright

from .account_store import AccountStore
from .config import Config
from .email_provider import TempMail, LocalMail, APIMail
from .mimo_onboard import MimoOnboard
from .xiaomi_register import XiaomiRegister

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class Orchestrator:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.store = AccountStore(output_dir=config.output_dir)

    async def run_all(self) -> None:
        print("=" * 60)
        print("  MiMo Account Generator — Phase 1")
        print(f"  Accounts to create: {self.config.account_count}")
        print(f"  Invite code:        {self.config.invite_code or '(none)'}")
        print(f"  Headless:           {self.config.headless}")
        print("=" * 60)

        async with async_playwright() as playwright:
            for i in range(1, self.config.account_count + 1):
                print(f"\n{'─' * 40}")
                print(f"  Account {i}/{self.config.account_count}")
                print(f"{'─' * 40}")
                await self._run_single(playwright, i)

        summary = self.store.get_summary()
        print(f"\n{'=' * 60}")
        print(f"  Done! {summary['success']}/{summary['total']} accounts created")
        print(f"  API keys:  {summary['api_keys']}")
        print(f"  Invites:   {summary['invites_redeemed']}")
        print(f"  Failures:  {summary['failed']}")
        print(f"  Data saved to:")
        print(f"    {self.store.accounts_json_path}")
        print(f"    {self.store.keys_txt_path}")
        print(f"{'=' * 60}")

    async def _run_single(self, playwright: Playwright, index: int) -> None:
        start = time.time()
        browser: Optional[Browser] = None
        temp_mail: Optional[TempMail] = None

        try:
            if self.config.api_url:
                temp_mail = APIMail(
                    domain=self.config.custom_domain,
                    api_url=self.config.api_url,
                )
            elif self.config.custom_domain:
                temp_mail = LocalMail(
                    domain=self.config.custom_domain,
                    db_path=self.config.mail_db_path,
                )
            else:
                temp_mail = TempMail()
            register = XiaomiRegister(self.config, temp_mail)

            browser = await playwright.chromium.launch(
                headless=self.config.headless,
                slow_mo=self.config.slow_mo_ms,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--disable-infobars",
                    "--disable-background-timer-throttling",
                    "--disable-popup-blocking",
                    "--disable-extensions",
                    "--disable-gpu",
                    "--window-size=1280,900",
                ],
            )

            context = await browser.new_context(
                viewport={"width": 1280, "height": 900},
                user_agent=USER_AGENT,
                locale="en-US",
                permissions=["clipboard-read", "clipboard-write"],
                java_script_enabled=True,
                bypass_csp=True,
            )
            context.set_default_timeout(self.config.timeout_ms)
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                window.chrome = {runtime: {}};
                Object.defineProperty(navigator, 'platform', {get: () => 'Win32'});
            """)

            page = await context.new_page()
            
            email, otp = await register.run(page)
            
            onboard = MimoOnboard(self.config, email, register.password)
            api_key = await onboard.run(page)
            
            await page.close()
            await context.close()

            elapsed = int(time.time() - start)
            self.store.save_account(
                email=email,
                password=register.password,
                region=register.region,
                api_key=api_key,
                invite_redeemed=onboard.invite_redeemed,
                status="success",
                elapsed_seconds=elapsed,
            )

        except Exception as e:
            elapsed = int(time.time() - start)
            error_msg = str(e)[:200]
            print(f"  [ERROR] {error_msg}")

            self.store.save_account(
                email=getattr(register, "email", "unknown"),
                password=getattr(register, "password", "unknown"),
                region=getattr(register, "region", "unknown"),
                api_key=None,
                invite_redeemed=False,
                status="failed",
                elapsed_seconds=elapsed,
                error=error_msg,
            )

        finally:
            if browser:
                await browser.close()
            if temp_mail:
                await temp_mail.close()

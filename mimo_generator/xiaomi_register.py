import asyncio
import re
import secrets

from playwright.async_api import BrowserContext, Page

from .captcha_solver import solve_recaptcha_v2
from .config import XIAOMI_REGISTER_URL, REGIONS, Config
from .email_provider import TempMail


async def _is_visible(locator) -> bool:
    try:
        return await locator.is_visible()
    except Exception:
        return False


class XiaomiRegister:
    def __init__(self, config: Config, temp_mail: TempMail) -> None:
        self.config = config
        self.temp_mail = temp_mail
        self.email: str = ""
        self.password: str = ""
        self.region: str = ""

    async def run(self, page: Page) -> tuple[str, str]:
        self.email = await self.temp_mail.create_inbox()
        self.password = self.config.generate_password()
        self.region = secrets.choice(REGIONS)

        print(f"  Email:    {self.email}")
        print(f"  Region:   {self.region}")
        print(f"  Password: {self.password}")

        await self._navigate(page)
        await self._select_region(page)
        await self._fill_form(page)
        otp = await self._submit_and_otp(page)

        return self.email, otp

    async def _navigate(self, page: Page) -> None:
        await page.goto(
            XIAOMI_REGISTER_URL,
            wait_until="domcontentloaded",
            timeout=self.config.timeout_ms,
        )

        accept = page.get_by_role("button", name="Accept Cookies")
        if await accept.count():
            await accept.first.click()

    async def _select_region(self, page: Page) -> None:
        sign_up = page.get_by_role("button", name="Sign up")
        if await sign_up.count():
            await sign_up.click()

        region_btn = page.get_by_role("button").filter(has_text="Region")
        if await region_btn.count():
            await region_btn.click()

        search = page.get_by_role("textbox", name="Search for country or region")
        if await search.count():
            await search.fill(self.region[:5])

        option = page.get_by_text(self.region, exact=True)
        if await option.count():
            await option.click()

    async def _fill_form(self, page: Page) -> None:
        email_input = page.get_by_role("textbox", name="Email")
        await email_input.wait_for(state="visible", timeout=self.config.timeout_ms)
        await email_input.fill(self.email)

        pass_input = page.get_by_role("textbox", name="Enter your new password")
        await pass_input.fill(self.password)

        confirm_input = page.get_by_role("textbox", name="Confirm new password")
        await confirm_input.fill(self.password)

        agree = page.get_by_role("checkbox", name="I've read and agreed")
        if await agree.count():
            await agree.check(force=True)

        await page.wait_for_timeout(500)

    async def _submit_and_otp(self, page: Page) -> str:
        next_btn = page.get_by_role("button", name="Next")
        await next_btn.wait_for(state="attached", timeout=self.config.timeout_ms)

        await page.wait_for_timeout(1_000)

        try:
            await next_btn.click(force=True, timeout=10_000)
        except Exception:
            await page.wait_for_timeout(500)
            await next_btn.click(force=True, timeout=10_000)

        await asyncio.sleep(2)

        page_text = await page.locator("body").inner_text()
        for keyword in ["not safe", "invalid email", "already registered", "error"]:
            if keyword in page_text.lower():
                raise RuntimeError(
                    f"Xiaomi rejected form: '{keyword}' found on page"
                )

        # Click "I'm not a robot" checkbox if it appears
        print("  [captcha] Looking for 'I'm not a robot' checkbox...")
        checkbox_frame = page.frame_locator(
            'iframe[src*="recaptcha"], iframe[title*="recaptcha"]'
        ).first
        cb = checkbox_frame.get_by_role("checkbox", name="not a robot")

        for _ in range(15):
            if await cb.count():
                print("  [captcha] Found checkbox, clicking...")
                await cb.click(force=True, timeout=5_000)
                await asyncio.sleep(2)
                break
            await asyncio.sleep(1)

        # Check if verified after checkbox click
        body_text = await page.locator("body").inner_text()
        if "verified" in body_text.lower():
            print("  [captcha] Passed without challenge!")
        else:
            # Challenge appeared, solve it
            if self.config.auto_captcha:
                print("  [captcha] Auto-captcha enabled, attempting audio bypass...")
                await solve_recaptcha_v2(page, checkbox_clicked=True)
            else:
                print("  [captcha] Waiting for manual captcha solve in browser...")
                await asyncio.to_thread(input, "  [captcha] Solve captcha in browser, then press Enter here: ")

        otp = await self._wait_and_poll_otp(page)
        return otp

    async def _wait_and_poll_otp(self, page: Page) -> str:
        otp_label = page.get_by_text(re.compile(r"enter code", re.IGNORECASE)).first
        captcha_iframe = page.frame_locator("iframe").get_by_role(
            "checkbox", name="not a robot"
        ).first

        for _ in range(180):
            if await _is_visible(otp_label):
                break
            if await _is_visible(captcha_iframe):
                print("  [captcha] Solve the puzzle in the browser, then wait...")
            await asyncio.sleep(1)

        print("  Polling temp mail for OTP...")
        otp = await self.temp_mail.poll_otp(
            max_retries=self.config.otp_max_retries,
            poll_seconds=self.config.otp_poll_s,
        )
        print(f"  OTP received: {otp}")

        otp_heading = page.get_by_text(re.compile(r"enter code", re.IGNORECASE)).first
        await otp_heading.wait_for(state="visible", timeout=30_000)

        await otp_heading.click()
        await page.keyboard.type(otp, delay=25)

        submit_btn = page.get_by_role("button", name="Submit").first
        if await _is_visible(submit_btn):
            await submit_btn.click(force=True)
            await asyncio.sleep(0.15)
            if await _is_visible(submit_btn):
                await page.keyboard.press("Enter")

        await page.wait_for_load_state("domcontentloaded", timeout=20_000)

        return otp

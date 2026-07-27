import asyncio
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from playwright.async_api import BrowserContext, Page

from .config import MIMO_CONSOLE_URL, MIMO_API_KEYS_URL, Config


async def _screenshot(page: Page, name: str) -> None:
    path = Path("output") / f"onboard_{name}_{datetime.now().strftime('%H%M%S')}.png"
    try:
        await page.screenshot(path=str(path))
        print(f"  [onboard] Screenshot: {path.name}")
    except Exception:
        pass


class MimoOnboard:
    def __init__(self, config: Config, email: str, password: str) -> None:
        self.config = config
        self.email = email
        self.password = password
        self.api_key: Optional[str] = None
        self.invite_redeemed: bool = False

    async def run(self, page: Page) -> str:
        await self._navigate_and_login(page)
        await self._accept_agreement(page)
        await self._redeem_invite(page)
        self.api_key = await self._create_api_key(page)
        return self.api_key

    async def _navigate_and_login(self, page: Page) -> None:
        try:
            await page.wait_for_url("**/console/**", timeout=20_000)
        except Exception:
            try:
                await page.goto(
                    MIMO_CONSOLE_URL,
                    wait_until="domcontentloaded",
                    timeout=self.config.timeout_ms,
                )
                await page.wait_for_url("**/console/**", timeout=15_000)
            except Exception:
                pass

        await page.wait_for_timeout(3_000)
        await _screenshot(page, "after_login")

    async def _accept_agreement(self, page: Page) -> None:
        try:
            print("  [onboard] Checking for User Agreement modal...")
            await page.wait_for_timeout(3_000)
            
            # Match exactly the same way MimoAuto does
            cb = page.get_by_role("checkbox", name=re.compile(r"I agree to use the model", re.I)).first
            if not await cb.count() or not await cb.is_visible():
                # Fallback: match exact text
                cb = page.locator('label:has-text("I agree to use the model")').first
            
            if await cb.count() and await cb.is_visible():
                await cb.check(force=True)
                print("  [onboard] Agreement checkbox checked")
                await page.wait_for_timeout(500)
                
                # Click the Confirm button
                confirm = page.get_by_role("button", name=re.compile(r"^confirm$", re.I)).first
                if not await confirm.count():
                    confirm = page.locator('button:has-text("Confirm")').first
                    
                if await confirm.count() and await confirm.is_visible():
                    await confirm.click(force=True)
                    print("  [onboard] Agreement confirmed")
                    await page.wait_for_timeout(2_000)
                    
                    # Wait for modal to actually disappear
                    for _ in range(30):
                        visible = False
                        try:
                            visible = await cb.is_visible()
                        except Exception:
                            pass
                        if not visible:
                            break
                        await page.wait_for_timeout(1_000)
                    print("  [onboard] Agreement modal closed")
            else:
                print("  [onboard] No agreement modal found")
                
        except Exception as e:
            print(f"  [onboard] Agreement check: {e}")

    async def _redeem_invite(self, page: Page) -> None:
        code = self.config.invite_code
        if not code:
            return

        try:
            await _screenshot(page, "before_invite")

            invite_btn = page.locator('text=Enter invite code').first
            if not await invite_btn.count():
                invite_btn = page.get_by_text(re.compile(r"enter invite code", re.I)).first
                
            for _ in range(30):
                if await invite_btn.count() and await invite_btn.is_visible():
                    break
                await page.wait_for_timeout(1_000)
                
            if not await invite_btn.is_visible():
                raise TimeoutError("Enter invite code button not visible after 30s")
                
            print(f"  [onboard] Redeeming invite code: {code}")
            await invite_btn.click(force=True)
            await page.wait_for_timeout(2_000)

            await _screenshot(page, "invite_modal")

            await page.wait_for_timeout(2_000)
            await _screenshot(page, "invite_modal")
            
            # Find the modal/dialog container
            modal = page.locator('[role="dialog"], [role="modal"], .modal, .dialog, .MuiDialog-root').first
            if not await modal.count():
                modal = page.locator("body")
            
            # Get all text inputs inside the modal
            inputs = modal.locator('input[type="text"], input:not([type])')
            
            for _ in range(10):
                if await inputs.count() >= 1:
                    break
                await page.wait_for_timeout(500)
            
            # If there are character inputs, fill them one by one
            count = await inputs.count()
            if count >= len(code):
                for i, char in enumerate(code):
                    await inputs.nth(i).fill(char)
                    await page.wait_for_timeout(100)
            elif count == 1:
                await inputs.first.fill(code)
            else:
                # Fallback: try any text inputs on page
                all_inputs = page.locator('input[type="text"]')
                if await all_inputs.count() >= len(code):
                    for i, char in enumerate(code):
                        await all_inputs.nth(i).fill(char)
                elif await all_inputs.count() > 0:
                    await all_inputs.first.fill(code)

            await page.wait_for_timeout(300)
            await _screenshot(page, "invite_filled")

            redeem = page.get_by_role("button", name=re.compile(r"redeem", re.I))
            if await redeem.count():
                await redeem.click()
            else:
                submit_all = page.get_by_role("button", name=re.compile(r"submit|confirm", re.I))
                if await submit_all.count():
                    await submit_all.first.click()

            await page.wait_for_timeout(3_000)
            await _screenshot(page, "after_redeem_click")

            # Check for success/error messages
            body_text = await page.locator("body").inner_text()
            body_lower = body_text.lower()

            if "success" in body_lower or "redeemed" in body_lower:
                print("  [onboard] Invite code redeemed successfully!")
                self.invite_redeemed = True
            elif "invalid" in body_lower or "expired" in body_lower or "used" in body_lower:
                print(f"  [onboard] Invite code failed: {body_text[:100]}")
                self.invite_redeemed = False
            else:
                # No clear message, assume success if no error
                print("  [onboard] Invite code submitted (no confirmation message)")
                self.invite_redeemed = True

            close_btn = page.get_by_role("button", name=re.compile(r"close", re.I))
            if await close_btn.count():
                await close_btn.first.click()
                await page.wait_for_timeout(500)
        except Exception as e:
            print(f"  [onboard] Invite redeem skipped: {e}")

    async def _create_api_key(self, page: Page) -> str:
        await _screenshot(page, "before_apikey")

        print("  [onboard] Navigating to API Keys page...")
        try:
            await page.goto(
                MIMO_API_KEYS_URL,
                wait_until="domcontentloaded",
                timeout=self.config.timeout_ms,
            )
        except Exception:
            pass
            
        await page.wait_for_timeout(3_000)
        await _screenshot(page, "apikey_page")

        # Try to find the Create button
        create_btn = page.get_by_text(re.compile(r"create api.?key", re.I)).first
        
        if not await create_btn.count() or not await create_btn.is_visible():
            print("  [onboard] 'Create API Key' text not found! Trying fallbacks...")
            create_btn = page.locator('text=Create API Key').first
            if not await create_btn.count():
                 create_btn = page.locator('button:has-text("Create")').first

        await create_btn.wait_for(state="visible", timeout=10_000)
        await create_btn.click(force=True)
        await page.wait_for_timeout(1_000)

        name_input = page.get_by_role("textbox", name=re.compile(r"api.?key.?name|name", re.I)).first
        if not await name_input.count():
            name_input = page.locator('input[type="text"]').first
            
        await name_input.wait_for(state="visible", timeout=5_000)
        key_name = f"MimoAuto-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        await name_input.fill(key_name)

        confirm = page.get_by_role("button", name=re.compile(r"confirm|submit|create|ok", re.I)).first
        if await confirm.count():
            await confirm.click(force=True)

        await page.wait_for_timeout(3_000)
        await _screenshot(page, "after_create_key")

        # Read the API key from the page text directly (safer than clipboard)
        body_text = await page.locator("body").inner_text()
        
        key = ""
        for pattern in [
            r"(?:sk|ak|mi|mimo)[-_A-Za-z0-9]{16,}",
            r"[A-Za-z0-9_-]{32,}",
        ]:
            match = re.search(pattern, body_text)
            if match:
                key = match.group(0)
                break

        if key:
            print(f"  [onboard] API Key from page: {key[:12]}...{key[-4:]}")
            return key

        # Fallback: try clipboard with permission
        try:
            key = await page.evaluate("navigator.clipboard.readText()")
            if key and len(key) >= 16:
                print(f"  [onboard] API Key from clipboard: {key[:12]}...{key[-4:]}")
                return key
        except Exception:
            pass

        await _screenshot(page, "apikey_not_found")
        raise RuntimeError("Could not extract API Key from page")

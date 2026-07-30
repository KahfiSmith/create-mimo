"""
reCAPTCHA v2 audio bypass — free, zero-cost captcha solving.

Strategy:
  1. Click "I'm not a robot" checkbox
  2. Switch challenge to audio mode (headphone icon)
  3. Download audio prompt
  4. Transcribe with Google Speech Recognition (free)
  5. Submit answer
"""

import asyncio
import io
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from playwright.async_api import FrameLocator, Page


async def _screenshot(page: Page, name: str) -> None:
    path = Path("output") / f"captcha_{name}_{datetime.now().strftime('%H%M%S')}.png"
    try:
        await page.screenshot(path=str(path))
        print(f"  [captcha] Screenshot: {path.name}")
    except Exception:
        pass


async def _frame_text(f: FrameLocator) -> str:
    try:
        return await f.locator("body").inner_text(timeout=3_000)
    except Exception:
        return ""


def _extract_audio_url(text: str) -> Optional[str]:
    m = re.search(r'https?://[^\s"\']+\.(?:mp3|wav)[^\s"\']*', text)
    if m:
        return m.group(0)
    m = re.search(r'https?://[^\s"\']+audio[^\s"\']+', text)
    if m:
        return m.group(0)
    return None


async def _download_audio(url: str) -> bytes:
    import httpx
    async with httpx.AsyncClient(follow_redirects=True) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.content


async def _transcribe_audio(data: bytes) -> str:
    import speech_recognition as sr
    from pydub import AudioSegment
    AudioSegment.converter = "ffmpeg"
    audio = AudioSegment.from_file(io.BytesIO(data))
    buf = io.BytesIO()
    audio.export(buf, format="wav")
    buf.seek(0)
    r = sr.Recognizer()
    with sr.AudioFile(buf) as src:
        d = r.record(src)
    try:
        return r.recognize_google(d).strip()
    except sr.UnknownValueError:
        raise RuntimeError("Google STT could not understand audio")
    except sr.RequestError as e:
        raise RuntimeError(f"Google STT request failed: {e}")


async def _wait_manual(prompt: str = "Press Enter when done: ") -> None:
    await asyncio.to_thread(input, f"  [captcha] {prompt}")


async def solve_recaptcha_v2(page: Page, timeout_s: int = 60, checkbox_clicked: bool = True) -> None:
    print("  [captcha] Detecting reCAPTCHA v2...")
    print(f"  [captcha] Auto-solve timeout: {timeout_s}s")

    try:
        await asyncio.wait_for(
            _solve_recaptcha_v2_inner(page, checkbox_clicked=checkbox_clicked),
            timeout=timeout_s,
        )
    except asyncio.TimeoutError:
        print(f"  [captcha] Auto-solve timed out after {timeout_s}s. Solve manually.")
        await _wait_manual()
    except Exception as e:
        print(f"  [captcha] Auto-solve failed: {e}. Solve manually.")
        await _wait_manual()


async def _solve_recaptcha_v2_inner(page: Page, checkbox_clicked: bool = True) -> None:
    print("  [captcha] Looking for challenge frame...")

    # Skip checkbox click if already done by caller
    if not checkbox_clicked:
        checkbox_frame = page.frame_locator(
            'iframe[src*="recaptcha"], iframe[title*="recaptcha"]'
        ).first

        cb = checkbox_frame.get_by_role("checkbox", name="not a robot")
        found = False
        for _ in range(10):
            if await cb.count():
                found = True
                break
            await asyncio.sleep(0.5)

        if not found:
            print("  [captcha] No reCAPTCHA detected, continuing...")
            return

        print("  [captcha] Clicking 'I'm not a robot'...")
        await cb.click(force=True, timeout=10_000)
        await asyncio.sleep(2)

    pt = await page.locator("body").inner_text()
    if "verified" in pt.lower():
        print("  [captcha] Passed without challenge!")
        return

    checkbox_frame = page.frame_locator(
        'iframe[src*="recaptcha"], iframe[title*="recaptcha"]'
    ).first

    cb = checkbox_frame.get_by_role("checkbox", name="not a robot")
    found = False
    for _ in range(10):
        if await cb.count():
            found = True
            break
        await asyncio.sleep(0.5)

    if not found:
        print("  [captcha] No reCAPTCHA detected, continuing...")
        return

    print("  [captcha] Clicking 'I'm not a robot'...")
    await cb.click(force=True, timeout=10_000)
    await asyncio.sleep(2)

    pt = await page.locator("body").inner_text()
    if "verified" in pt.lower():
        print("  [captcha] Passed without challenge!")
        return

    await _screenshot(page, "after_checkbox")

    challenge_frame = page.frame_locator(
        'iframe[src*="bframe"], iframe[title*="recaptcha challenge"]'
    ).first

    challenge_ready = False
    for _ in range(30):
        try:
            cnt = await challenge_frame.locator("body").count()
            if cnt > 0:
                challenge_ready = True
                print(f"  [captcha] Challenge frame detected!")
                break
        except Exception:
            pass
        
        pt = await page.locator("body").inner_text()
        if "verified" in pt.lower():
            print("  [captcha] Passed without challenge!")
            return
        await asyncio.sleep(1)

    if not challenge_ready:
        pt = await page.locator("body").inner_text()
        if "verified" in pt.lower():
            print("  [captcha] Passed without challenge!")
            return
        await _screenshot(page, "no_challenge")
        print("  [captcha] No challenge appeared. Solve manually in the browser.")
        await _wait_manual()
        return

    await _screenshot(page, "challenge")

    audio_switcher = challenge_frame.locator("#recaptcha-audio-button")

    if await audio_switcher.count():
        print("  [captcha] Audio button found, clicking...")
        await audio_switcher.click()
        await asyncio.sleep(3)
        await _screenshot(page, "audio_clicked")
    else:
        # Check if it's an image challenge
        html = await challenge_frame.locator("body").inner_html()
        if "rc-imageselect" in html:
            print("  [captcha] IMAGE challenge detected (Google flagged this IP/browser)")
            print("  [captcha] Options: use residential proxy, mobile hotspot, or solve manually")
        else:
            print(f"  [captcha] Audio button not found. Challenge type unknown")
        print("  [captcha] Solve manually in the browser.")
        await _screenshot(page, "no_audio_button")
        await _wait_manual()
        return

    print("  [captcha] Looking for audio URL...")
    audio_url = None
    for _ in range(20):
        try:
            audio_source = challenge_frame.locator("audio")
            if await audio_source.count():
                audio_url = await audio_source.first.get_attribute("src")
                if audio_url:
                    break
                    
            audio_link = challenge_frame.locator(".rc-audiochallenge-tdownload-link")
            if await audio_link.count():
                audio_url = await audio_link.first.get_attribute("href")
                if audio_url:
                    break
                    
            # Try #audio-source just in case
            src_source = challenge_frame.locator("#audio-source")
            if await src_source.count():
                audio_url = await src_source.first.get_attribute("src")
                if audio_url:
                    break
                    
            # Try any link containing 'audio' in href
            any_audio = challenge_frame.locator('a[href*="audio"]')
            if await any_audio.count():
                audio_url = await any_audio.first.get_attribute("href")
                if audio_url:
                    break
        except Exception:
            pass
            
        await asyncio.sleep(1)

    if not audio_url:
        try:
            html = await challenge_frame.locator("body").inner_html()
            print(f"  [captcha] Frame HTML (debug): {html[:300]}")
            if "Try again later" in html or "automated queries" in html:
                print("  [captcha] GOOGLE BLOCKED AUDIO CHALLENGE (Bot detected).")
        except Exception:
            pass
        await _screenshot(page, "no_audio_url")
        print("  [captcha] Audio URL not found. Solve manually.")
        await _wait_manual()
        return

    print(f"  [captcha] Downloading audio...")
    audio_data = await _download_audio(audio_url)

    print(f"  [captcha] Transcribing with Google STT...")
    try:
        transcript = await _transcribe_audio(audio_data)
    except Exception as e:
        print(f"  [captcha] STT failed: {e}")
        await _screenshot(page, "stt_failed")
        await _wait_manual()
        return
    print(f"  [captcha] Transcribed: '{transcript}'")

    digits = re.sub(r"[^0-9]", "", transcript)
    if not digits:
        print(f"  [captcha] No digits in transcript. Solve manually.")
        await _wait_manual()
        return

    print(f"  [captcha] Submitting: {digits}")

    try:
        inp = challenge_frame.get_by_role("textbox", name=re.compile(r"audio", re.I))
        await inp.wait_for(state="visible", timeout=8_000)
        await inp.fill(digits)
    except Exception:
        try:
            inp = challenge_frame.locator("#audio-response")
            await inp.wait_for(state="visible", timeout=5_000)
            await inp.fill(digits)
        except Exception:
            print("  [captcha] Audio input field not found. Solve manually.")
            await _wait_manual()
            return

    try:
        v = challenge_frame.get_by_role("button", name=re.compile(r"verify", re.I))
        if await v.count():
            await v.first.click()
    except Exception:
        try:
            v = challenge_frame.locator("#recaptcha-verify-button")
            if await v.count():
                await v.click()
        except Exception:
            pass

    await asyncio.sleep(3)
    await _screenshot(page, "after_submit")

    pt = await page.locator("body").inner_text()
    if "verified" in pt.lower():
        print("  [captcha] Verified!")
    else:
        print("  [captcha] Submitted — check browser")
        await _wait_manual()

# MiMo Account Generator

Bulk-create Xiaomi MiMo platform accounts, redeem invite codes, and extract API keys — automated end-to-end with Playwright.

## Features

- **Full registration flow** — navigates Xiaomi's sign-up, selects region, fills credentials, handles OTP verification via temp mail
- **Temp mail integration** — disposable inboxes via [TinyHost](https://tinyhost.shop), no personal email needed
- **reCAPTCHA v2 bypass (audio mode)** — downloads the audio challenge, transcribes with Google Speech Recognition, submits the answer automatically
- **Invite code redemption** — locates the invite modal on the MiMo console, fills character inputs, and confirms
- **API key extraction** — navigates to the API keys console, creates a new key via the UI, scrapes it from the page body or clipboard
- **Proxy support** — supply a list of proxies (one per line) for IP rotation across accounts
- **Headless mode** — run without a visible browser window (though captcha may require visual solving)
- **Persistent output** — results saved as JSON, API keys in a plaintext file, failures logged to CSV

## Prerequisites

- Python 3.10+
- [Playwright browsers](https://playwright.dev/python/docs/browsers) (Chromium)
- [ffmpeg](https://ffmpeg.org/) (for audio transcription — optional, only needed for automatic captcha solving)

## Installation

```bash
pip install -r requirements-mimo.txt
playwright install chromium
```

## Usage

```bash
python run_mimo.py [options]
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `-n, --count` | `1` | Number of accounts to create |
| `--headless` | `false` | Run browser in headless mode |
| `--invite` | `XFEH6J` | Invite code to redeem |
| `--no-invite` | — | Skip invite code redemption |
| `--proxy` | — | Path to proxy list file (one per line) |
| `--slow-mo` | `50` | Browser slow-mo delay in ms |
| `--typing-delay` | `80` | Typing delay per character in ms |
| `--output` | `output` | Output directory for results |

### Examples

```bash
# Create a single account with default invite code
python run_mimo.py

# Create 10 accounts headless with a custom invite code
python run_mimo.py --count 10 --headless --invite XFEH6J

# Create 3 accounts with proxies
python run_mimo.py --count 3 --proxy proxies.txt

# Create accounts without redeeming any invite code
python run_mimo.py --count 5 --no-invite
```

## How It Works

### Architecture

```
run_mimo.py
 └─ Orchestrator           — drives the pipeline for each account
     ├─ XiaomiRegister      — handles Xiaomi account creation
     │   ├─ TempMail        — provisions a disposable email inbox
     │   └─ CaptchaSolver   — solves reCAPTCHA v2 via audio bypass
     └─ MimoOnboard         — logs into MiMo console, redeems invite, creates API key
         └─ AccountStore    — persists results to disk
```

### Pipeline (per account)

1. **Inbox creation** — generates a random email address via TinyHost's temp mail API
2. **Xiaomi registration** — navigates to Xiaomi's register page, selects a random region (Singapore, Malaysia, Thailand, etc.), fills the form with a generated password, submits
3. **Captcha handling** — if a reCAPTCHA v2 challenge appears, the solver clicks the checkbox, switches to audio mode, downloads the MP3 prompt, transcribes it via Google STT, and submits the digits. Falls back to manual solving if automation fails
4. **OTP retrieval** — polls the temp mail inbox until the verification code arrives, then types it into the OTP field
5. **MiMo onboarding** — after Xiaomi redirects to the MiMo console, accepts the user agreement modal if present
6. **Invite redemption** — clicks "Enter invite code", fills the code into the modal input(s), and submits
7. **API key generation** — navigates to the API keys page, clicks "Create API Key", names it, and extracts the key from the page body or clipboard

### Output

All results are written to the `output/` directory (configurable via `--output`):

| File | Format | Contents |
|------|--------|----------|
| `accounts.json` | JSON array | Full account records (email, password, region, API key, invite status, timestamps) |
| `success_keys.txt` | Plaintext | Numbered list of extracted API keys |
| `failed_accounts.csv` | CSV | Email and error message for failed attempts |

```json
{
  "email": "mimo_a1b2c3d4@graphiclens.site",
  "password": "K9#mplv2xq!",
  "region": "Singapore",
  "api_key": "sk-abc123def456...",
  "invite_redeemed": true,
  "status": "success",
  "created_at": "2026-07-27T10:30:00+00:00",
  "elapsed_seconds": 47
}
```

## Notes

- **CAPTCHA is the bottleneck.** The audio bypass works inconsistently — Google often flags automation IPs and serves image-based challenges instead. When auto-solve fails, the script falls back to a manual prompt; keep an eye on the browser window
- **Xiaomi rate-limits aggressively.** Creating many accounts in quick succession from the same IP will trigger blocks. Use `--proxy` with a fresh proxy list for bulk runs
- **TinyHost is a shared free service.** Domains and API availability may change. The email module includes fallback domains but a downed API will halt the pipeline
- **Playwright context leaks** — the script disables `AutomationControlled` and overrides `navigator.webdriver` to reduce detection, but fingerprinting still catches headless runs after a few accounts

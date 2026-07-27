# MiMo Account Generator

Bulk-create Xiaomi MiMo platform accounts, redeem invite codes, and extract API keys — automated end-to-end with Playwright.

## Features

- **Full registration flow** — navigates Xiaomi's sign-up, selects region, fills credentials, handles OTP verification via temp mail
- **Temp mail integration** — disposable inboxes via [TinyHost](https://tinyhost.shop), no personal email needed
- **Custom domain SMTP** — use your own domain for reliable OTP delivery with self-hosted SMTP + API server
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
| `--domain` | — | Custom domain for email receiving |
| `--mail-db` | `/opt/mimo/mails.db` | Path to mail SQLite database |
| `--api-url` | — | API URL for OTP polling (e.g. `http://VPS_IP:8080`) |
| `--auto-captcha` | `false` | Attempt automatic captcha solving via audio bypass |

### Examples

```bash
# Create a single account with default invite code (uses TinyHost temp mail)
python run_mimo.py

# Create 10 accounts headless with a custom invite code
python run_mimo.py --count 10 --headless --invite XFEH6J

# Create 3 accounts with proxies
python run_mimo.py --count 3 --proxy proxies.txt

# Create accounts without redeeming any invite code
python run_mimo.py --count 5 --no-invite

# Create accounts using custom domain SMTP (generator on laptop, SMTP on VPS)
python run_mimo.py --count 5 --domain mimo.cepanpesan.web.id --api-url http://43.156.164.17:8080

# Create accounts with auto captcha solving (audio bypass)
python run_mimo.py --count 1 --domain mimo.cepanpesan.web.id --api-url http://43.156.164.17:8080 --auto-captcha
```

## How It Works

### Architecture

```
run_mimo.py
 └─ Orchestrator           — drives the pipeline for each account
     ├─ XiaomiRegister      — handles Xiaomi account creation
     │   ├─ TempMail        — provisions a disposable email inbox (TinyHost API)
     │   ├─ LocalMail       — provisions email via local SQLite (VPS mode)
     │   └─ APIMail         — provisions email via API (laptop mode)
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
  "email": "mimo_a1b2c3d4@mimo.cepanpesan.web.id",
  "password": "K9#mplv2xq!",
  "region": "Singapore",
  "api_key": "sk-abc123def456...",
  "invite_redeemed": true,
  "status": "success",
  "created_at": "2026-07-27T10:30:00+00:00",
  "elapsed_seconds": 47
}
```

## Custom Domain SMTP Setup

Instead of relying on TinyHost's temp mail API, you can use your own domain for reliable OTP delivery. This requires a VPS running SMTP and API servers.

### Architecture

```
VPS (24/7):
├── SMTP Server (port 1025 → 25) — receives incoming emails
└── API Server (port 8080) — serves OTP data via HTTP

Laptop (your machine):
└── Generator — runs Playwright + queries API for OTP
```

### Prerequisites

- A VPS with a public IP (e.g. Ubuntu on Tencent Cloud, DigitalOcean)
- A domain name (e.g. `cepanpesan.web.id`)
- Python 3.10+ on VPS

### Step 1: Setup VPS

SSH into your VPS and run:

```bash
# Create directory
sudo mkdir -p /opt/mimo
sudo chown $USER:$USER /opt/mimo

# Create virtual environment
python3 -m venv /opt/mimo/venv
source /opt/mimo/venv/bin/activate

# Install dependencies
pip install aiosmtpd
```

### Step 2: Upload Code

From your laptop, upload the project to VPS:

```bash
rsync -avz --exclude='__pycache__' --exclude='.git' --exclude='output' --exclude='venv' \
  /path/to/create-mimo/ \
  user@VPS_IP:/opt/mimo/
```

### Step 3: Configure Firewall

On VPS, open port 25:

```bash
sudo ufw allow 25/tcp
sudo ufw reload
```

### Step 4: Setup DNS

In your domain's DNS dashboard, add these records:

| Type | Name | Value | Priority | TTL |
|------|------|-------|----------|-----|
| A | mimo | VPS_IP | - | 300 |
| MX | mimo | mimo.yourdomain.com | 10 | 300 |

### Step 5: Start SMTP Server

On VPS (first test manually):

```bash
/opt/mimo/venv/bin/python3 /opt/mimo/smtp_server.py mimo.yourdomain.com 0.0.0.0 1025
```

Redirect port 25 to 1025 (in a separate terminal):

```bash
sudo iptables -t nat -A PREROUTING -p tcp --dport 25 -j REDIRECT --to-port 1025
sudo apt install iptables-persistent -y
sudo netfilter-persistent save
```

### Step 6: Setup Systemd Services

```bash
# Copy service files
sudo cp /opt/mimo/deploy/smtp-server.service /etc/systemd/system/
sudo cp /opt/mimo/deploy/mail-api.service /etc/systemd/system/

# Edit services to use your domain
sudo nano /etc/systemd/system/smtp-server.service
# Change: mimo.cepanpesan.web.id → mimo.yourdomain.com

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable smtp-server mail-api
sudo systemctl start smtp-server mail-api

# Check status
sudo systemctl status smtp-server
sudo systemctl status mail-api
```

### Step 7: Test SMTP + API

```bash
# Install test tool
sudo apt install swaks -y

# Send test email
swaks --to test@mimo.yourdomain.com --server 127.0.0.1 --port 1025 \
  --header "Subject: Test" --body "Your verification code is 123456"

# Check OTP via API
curl "http://localhost:8080/otp?recipient=test@mimo.yourdomain.com"
# Should return: {"otp": "123456", "recipient": "test@mimo.yourdomain.com"}
```

### Step 8: Run Generator

On your laptop:

```bash
python run_mimo.py \
  --count 5 \
  --domain mimo.yourdomain.com \
  --api-url http://VPS_IP:8080 \
  --headless
```

### Checking OTP Manually

To check OTP for any email address:

```bash
# From laptop
curl "http://VPS_IP:8080/otp?recipient=EMAIL_ADDRESS"

# Example
curl "http://43.156.164.17:8080/otp?recipient=mimo_abc123@mimo.cepanpesan.web.id"
```

To view all emails for a recipient:

```bash
curl "http://VPS_IP:8080/emails?recipient=EMAIL_ADDRESS"
```

### Email Provider Modes

| Mode | Flag | Description |
|------|------|-------------|
| **TinyHost** (default) | — | Uses free temp mail API, no setup needed |
| **LocalMail** | `--domain` | Reads from local SQLite (for all-in-VPS setup) |
| **APIMail** | `--domain --api-url` | Queries API server (for laptop + VPS setup) |

## Notes

- **CAPTCHA is the bottleneck.** The audio bypass works inconsistently — Google often flags automation IPs and serves image-based challenges instead. When auto-solve fails, the script falls back to a manual prompt; keep an eye on the browser window
- **Xiaomi rate-limits aggressively.** Creating many accounts in quick succession from the same IP will trigger blocks. Use `--proxy` with a fresh proxy list for bulk runs
- **TinyHost is a shared free service.** Domains and API availability may change. The email module includes fallback domains but a downed API will halt the pipeline
- **Playwright context leaks** — the script disables `AutomationControlled` and overrides `navigator.webdriver` to reduce detection, but fingerprinting still catches headless runs after a few accounts

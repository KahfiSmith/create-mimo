import secrets
import string
from dataclasses import dataclass, field
from typing import Optional


XIAOMI_REGISTER_URL = (
    "https://account.xiaomi.com/fe/service/register"
    "?_group=DEFAULT"
    "&_sign=iV9Q5kxBqXGdbkb6kmapXvJrkZM%3D"
    "&serviceParam=%7B%22checkSafePhone%22%3Afalse%2C%22checkSafeAddress%22%3Afalse%2C%22lsrp_score%22%3A0.0%7D"
    "&showActiveX=false&theme=&needTheme=false&bizDeviceType=&_locale=en"
    "&source=&region=&sid=api-platform"
    "&qs=%253Fcallback%253Dhttps%25253A%25252F%25252Fplatform.xiaomimimo.com"
    "%25252Fsts%25253Fsign%25253DM7gfywevl3CG5YTTcZDifhK6IK8%2525253D"
    "%252526followup%253Dhttps%2525253A%2525252F%2525252Fplatform.xiaomimimo.com"
    "%2525252Fconsole%2525252Fbalance%2526sid%253Dapi-platform"
    "&callback=https%3A%2F%2Fplatform.xiaomimimo.com%2Fsts"
    "%3Fsign%3DM7gfywevl3CG5YTTcZDifhK6IK8%253D"
    "%26followup%3Dhttps%253A%252F%252Fplatform.xiaomimimo.com%252Fconsole%252Fbalance"
    "&_uRegion="
)

MIMO_CONSOLE_URL = "https://platform.xiaomimimo.com/console/balance"
MIMO_API_KEYS_URL = "https://platform.xiaomimimo.com/console/api-keys"

REGIONS = [
    "Singapore", "Armenia", "Malaysia", "Philippines",
    "Thailand", "Vietnam",
]

MAIL_TM_BASE_URL = "https://api.mail.tm"


@dataclass
class Config:
    invite_code: str = "XFEH6J"
    headless: bool = False
    slow_mo_ms: int = 50
    typing_delay_ms: int = 80
    timeout_ms: int = 30_000
    otp_max_retries: int = 30
    otp_poll_s: int = 3
    account_count: int = 1
    proxy_file: Optional[str] = None
    screenshot_dir: str = "output"
    output_dir: str = "output"
    email_method: str = "tempmail"
    custom_domain: str = ""
    mail_db_path: str = "/opt/mimo/mails.db"
    api_url: str = ""
    auto_captcha: bool = False

    def generate_password(self) -> str:
        length = secrets.randbelow(9) + 8
        upper = secrets.choice(string.ascii_uppercase)
        lower = secrets.choice(string.ascii_lowercase)
        digit = secrets.choice(string.digits)
        special = secrets.choice("!@#$%^&*")
        rest = "".join(
            secrets.choice(string.ascii_letters + string.digits + "!@#$%^&*")
            for _ in range(length - 4)
        )
        parts = [upper, lower, digit, special] + list(rest)
        secrets.SystemRandom().shuffle(parts)
        return "".join(parts)

    def generate_username(self) -> str:
        alphabet = string.ascii_lowercase + string.digits
        return "mimo" + "".join(secrets.choice(alphabet) for _ in range(8))

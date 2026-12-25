import re
from typing import Optional

from browser_engine.models import A11ySnapshot

_AUTH_URL_RE = re.compile(
    r"(?:/login|/signin|/sign-in|/log-in|/auth/|/oauth|/sso|accounts\.google\.com|github\.com/login|login\.microsoftonline\.com)",
    re.I,
)

_PASSWORD_ARIA_RE = re.compile(
    r'(?:textbox|input)\s+"[^"]*(?:password|passcode|pin code|one[- ]time|otp|2fa|verification code)[^"]*"',
    re.I,
)

_LOGIN_BTN_RE = re.compile(
    r'button\s+"(?:sign in|log in|continue with google|continue with github|continue with email|verify you are human)"',
    re.I,
)

_EMAIL_FIELD_RE = re.compile(
    r'(?:textbox|input)\s+"[^"]*(?:email|username|user id|phone)[^"]*"',
    re.I,
)

_CAPTCHA_RE = re.compile(
    r"(?:verify you are human|i am not a robot|recaptcha|hcaptcha|cloudflare turnstile|captcha)",
    re.I,
)


def detect_auth_required(
    url: str, title: str = "", tree_text: str = ""
) -> Optional[str]:
    """
    Checks whether the current browser page is a sign-in, authentication, OTP,
    or CAPTCHA gate where automation MUST stop and ask the user to intervene.

    Returns a clear human-readable reason string if auth is required, else None.
    """
    combined = f"{url}\n{title}\n{tree_text}"

    if _CAPTCHA_RE.search(combined):
        return (
            f"CAPTCHA / human verification detected at {url}. "
            "Automation paused — please complete verification manually via Live Browser and resume."
        )

    is_login_context = bool(
        _AUTH_URL_RE.search(url)
        or _LOGIN_BTN_RE.search(tree_text)
        or re.search(r"\b(?:log ?in|sign ?in|authenticate|two-factor|2fa)\b", title or "", re.I)
    )
    if _PASSWORD_ARIA_RE.search(tree_text) and (is_login_context or len(tree_text.splitlines()) <= 14):
        return (
            f"Sign-in / password prompt detected at {url}. "
            "Automation paused — please sign in via Live Browser ('Take over task') and resume."
        )

    if _AUTH_URL_RE.search(url):
        return (
            f"Authentication page detected ({url}). "
            "Automation paused — please sign in manually and resume to continue the remaining steps."
        )

    if _EMAIL_FIELD_RE.search(tree_text) and _LOGIN_BTN_RE.search(tree_text):
        return (
            f"Login form detected at {url}. "
            "Automation paused — please sign in manually and click Resume."
        )

    return None


def detect_auth_on_snapshot(snap: A11ySnapshot) -> Optional[str]:
    return detect_auth_required(snap.url, snap.title, snap.tree_text)

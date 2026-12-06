"""Telegram notifications for the support team.

Uses only the standard library, so nothing extra has to be installed. Configure TELEGRAM_BOT_TOKEN and
TELEGRAM_CHAT_ID in .env; without them every call is a harmless no-op.
"""
import json
import logging
import os
import urllib.error
import urllib.request

log = logging.getLogger("uvicorn.error")


def telegram_configured() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def send_telegram(text: str) -> tuple[bool, str]:
    """Send a plain-text message. Returns (ok, detail). Never raises, never puts the token in `detail`."""
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return False, "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set"
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat_id, "text": text[:4000]}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return response.status == 200, f"HTTP {response.status}"
    except urllib.error.HTTPError as error:
        try:
            reason = json.loads(error.read().decode("utf-8")).get("description", "")
        except Exception:
            reason = ""
        return False, f"HTTP {error.code} {reason}".strip()
    except Exception as error:  # network down, DNS, timeout ... (message may contain the URL, so use the class only)
        return False, error.__class__.__name__


def notify_staff(text: str) -> bool:
    """Fire-and-forget helper used from background tasks: a Telegram outage must never break a request."""
    if not telegram_configured():
        return False
    ok, detail = send_telegram(text)
    if not ok:
        log.warning("Telegram notification failed: %s", detail)
    return ok

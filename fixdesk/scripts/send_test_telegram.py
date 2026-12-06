"""Send a test message to check your Telegram settings:  py scripts/send_test_telegram.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import telegram  # noqa: E402  (importing the package also loads .env)

ok, detail = telegram.send_telegram("Fixdesk test message: Telegram notifications are working.")
print("Sent! Check your Telegram chat." if ok else f"Failed: {detail}")
raise SystemExit(0 if ok else 1)

"""تحقق هوية تيليغرام (initData) لمدخل التطبيق الرئيسي.

لما تنفتح اللوحة من زر Open، تيليغرام بيبعت initData موقّعة
بتوكن البوت. التحقق بيصير هون على Render وين التوكن موجود،
والـWorker على Cloudflare ما بيشوف التوكن أبداً: بيبعت
initData لهون وبياخد توكن اللوحة الموقّع بسرنا المشترك.
"""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl


def verify_init_data(init_data, bot_token, max_age_seconds=3600, now=None):
    """يرجع dict المستخدم إذا التوقيع صحيح وحديث، وإلا None."""
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    except ValueError:
        return None
    received = pairs.pop("hash", "")
    if not received:
        return None
    check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        auth_date = int(pairs.get("auth_date", "0"))
        user = json.loads(pairs.get("user", "{}"))
    except (ValueError, json.JSONDecodeError):
        return None
    current = int(now if now is not None else time.time())
    if auth_date <= 0 or current - auth_date > max_age_seconds:
        return None
    if not user.get("id"):
        return None
    return user

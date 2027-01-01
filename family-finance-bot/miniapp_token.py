"""رابط موقّع للوحة العائلة (Mini App).

البوت يولّد رابطاً فيه هوية المستخدم ودوره ومدة صلاحية، موقّعاً
بسر مشترك (MINIAPP_SECRET) بين البوت وCloudflare Worker.
توكن البوت نفسه لا يغادر Render أبداً.
"""
import base64
import hashlib
import hmac
import json
import time


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make_token(user_id, role, name, secret, ttl_seconds=30 * 24 * 3600, now=None):
    if role not in ("parent", "daughter"):
        raise ValueError("unknown role")
    if not secret:
        raise ValueError("miniapp secret is required")
    payload = {
        "uid": int(user_id),
        "role": role,
        "name": str(name or ""),
        "exp": int(now if now is not None else time.time()) + int(ttl_seconds),
    }
    body = _b64url(json.dumps(payload, ensure_ascii=False,
                                separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64url(sig)}"


def make_miniapp_url(base_url, user_id, role, name, secret, **kw):
    token = make_token(user_id, role, name, secret, **kw)
    return base_url.rstrip("/") + "/?t=" + token

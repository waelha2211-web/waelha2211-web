"""Webhook routing settings for direct Render and front-door deployments."""

from dataclasses import dataclass
import hashlib
import re


_SECRET_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,256}$")


@dataclass(frozen=True)
class WebhookSettings:
    url_path: str
    webhook_url: str
    secret_token: str
    public_front_door: bool


def resolve_webhook_settings(
    *,
    render_external_url: str,
    public_webhook_url: str | None,
    webhook_secret: str | None,
    bot_token: str,
) -> WebhookSettings:
    """Resolve where Telegram sends updates and where Render listens.

    Without PUBLIC_WEBHOOK_URL the behaviour is unchanged: Telegram posts
    directly to Render at a path derived from a hash of the bot token,
    unless WEBHOOK_SECRET supplies an independent secret.

    With PUBLIC_WEBHOOK_URL, Telegram posts to that front door instead.
    Render still listens on the secret path, and the front door forwards
    updates there with the same secret in Telegram's secret-token header.
    An independent WEBHOOK_SECRET is required in this mode so neither the
    bot token nor a token-derived value has to be shared with the front door.
    """
    secret = (webhook_secret or "").strip()
    if secret and not _SECRET_PATTERN.fullmatch(secret):
        raise ValueError(
            "WEBHOOK_SECRET must be 16-256 characters using only "
            "A-Z, a-z, 0-9, '_' and '-'."
        )

    public_url = (public_webhook_url or "").strip().rstrip("/")
    if public_url:
        if not public_url.startswith("https://"):
            raise ValueError("PUBLIC_WEBHOOK_URL must start with https://.")
        if not secret:
            raise ValueError(
                "WEBHOOK_SECRET is required when PUBLIC_WEBHOOK_URL is set."
            )
        return WebhookSettings(
            url_path=secret,
            webhook_url=public_url,
            secret_token=secret,
            public_front_door=True,
        )

    if not secret:
        secret = hashlib.sha256(bot_token.encode("utf-8")).hexdigest()
    return WebhookSettings(
        url_path=secret,
        webhook_url=f"{render_external_url.rstrip('/')}/{secret}",
        secret_token=secret,
        public_front_door=False,
    )

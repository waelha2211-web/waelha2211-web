"""Pure routing helpers for chat replies.

Kept separate from ``main.py`` so the timeout choice can be unit-tested
without importing Telegram, provider SDKs, or database code.
"""

# Markers that make even a short message "heavy": code, links to read, or an
# explicit request for analysis/writing work. Those stay on the normal order
# (Gemini first) where quality matters more than the first token's speed.
HEAVY_MESSAGE_MARKERS = (
    "```", "http://", "https://",
    "اكتب كود", "برمج", "حلّل", "حلل", "لخّص", "لخص", "ترجم",
    "مقال", "قارن", "ابحث", "صمّم", "صمم", "ابني موقع", "ابنِ موقع",
)


def is_fast_route_message(prompt, media_items=None, max_chars=280):
    """True when a message is short and simple enough for the fast provider."""
    if media_items or max_chars <= 0:
        return False
    text = (prompt or "").strip()
    if not text or len(text) > max_chars:
        return False
    if text.count("\n") > 3:
        return False
    lowered = text.lower()
    return not any(marker in lowered for marker in HEAVY_MESSAGE_MARKERS)


def is_heavy_message(prompt, max_chars=280):
    """True when a message is long or complex enough for the strong provider."""
    text = (prompt or "").strip()
    if not text:
        return False
    threshold = max_chars if max_chars > 0 else 280
    if len(text) > threshold or text.count("\n") > 3:
        return True
    lowered = text.lower()
    return any(marker in lowered for marker in HEAVY_MESSAGE_MARKERS)


def reply_timeout_seconds(
    prompt,
    media_items=None,
    *,
    normal_timeout_seconds,
    heavy_timeout_seconds,
    max_chars=280,
):
    """Total reply budget for one message.

    Heavy text gets the longer budget because a strong model can still be
    streaming a useful long answer when the normal 90-second deadline cuts
    it off. Media keeps the normal budget: its caller already accounts for
    upload/transcription time separately.
    """
    if not media_items and is_heavy_message(prompt, max_chars):
        return max(normal_timeout_seconds, heavy_timeout_seconds)
    return normal_timeout_seconds

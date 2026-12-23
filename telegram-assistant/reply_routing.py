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


def reply_timing_seconds(
    prompt,
    media_items=None,
    *,
    normal_timeout_seconds,
    heavy_timeout_seconds,
    normal_first_text_timeout_seconds,
    heavy_first_text_timeout_seconds,
    normal_stall_timeout_seconds,
    heavy_stall_timeout_seconds,
    max_chars=280,
):
    """Return ``(total, first_text, stall)`` budgets for one reply.

    A longer total budget alone is not enough for heavy replies: under load
    Nemotron can need more than the ordinary first-text/stall guard before
    its first fragment, so the stream was cut at 25 seconds even though the
    total heavy budget was 240 seconds. Heavy text therefore gets longer
    first-text and silence budgets too; ordinary replies and media keep the
    existing values (``None`` first-text preserves the provider-walk default,
    including its longer last-provider budget).
    """
    if not media_items and is_heavy_message(prompt, max_chars):
        return (
            max(normal_timeout_seconds, heavy_timeout_seconds),
            max(
                normal_first_text_timeout_seconds,
                heavy_first_text_timeout_seconds,
            ),
            max(normal_stall_timeout_seconds, heavy_stall_timeout_seconds),
        )
    return normal_timeout_seconds, None, None


def reply_max_output_tokens(prompt, media_items=None, *, heavy_max_output_tokens, max_chars=280):
    """Output cap for heavy text replies; ``None`` keeps provider defaults.

    Without a cap Nemotron can keep generating past the whole heavy-reply
    deadline, so the user receives a cut-off stream instead of a complete
    answer. Site generation does not use this helper and stays uncapped here.
    """
    if not media_items and is_heavy_message(prompt, max_chars):
        return heavy_max_output_tokens
    return None


def telegram_edit_interval_seconds(elapsed_seconds):
    """Streaming edit pacing that eases off during a long reply.

    Editing once per second for minutes trips Telegram flood control; the
    visible text still updates regularly, just less often as the reply runs.
    """
    if elapsed_seconds < 30:
        return 1.0
    if elapsed_seconds < 120:
        return 3.0
    return 5.0


HEAVY_REPLY_INSTRUCTION = (
    "\n\nهذا رد محادثة ثقيل على تيليغرام: اكتب جواباً كاملاً ومختصراً "
    "بحدود 2500 حرف عربي تقريباً، بعناوين ونقاط عملية دون إطالة أو تكرار، "
    "واختم بخلاصة واضحة حتى لا ينقطع الرد قبل اكتماله."
)


def with_heavy_reply_instruction(system_instructions):
    """Append the concise-answer instruction to every provider variant.

    build_system_instructions returns a dict (full Gemini text plus a compact
    fallback text), not a single string; PR #74 appended to the dict itself
    and every heavy reply failed with TypeError before reaching a provider.
    """
    return {
        name: text + HEAVY_REPLY_INSTRUCTION
        for name, text in system_instructions.items()
    }


def has_visible_text(text):
    """True when a provider answer carries something the user can read."""
    return bool(text and text.strip())


CONTINUATION_PROMPT = (
    "أكمل الجواب السابق من حيث توقف تماماً، دون إعادة أي جزء منه ودون مقدمة "
    "ودون فتح نقاط جديدة. اختصر ما تبقى واختم الجواب كاملاً خلال 800 حرف "
    "كحد أقصى، بخلاصة واضحة في النهاية."
)


def continuation_max_output_tokens(max_output_tokens):
    """A continuation is a wrap-up, not a fresh full-size answer.

    On 2026-12-23 each continuation round expanded the answer again at the
    full 1024-token cap until the rounds ran out mid-thought, so wrap-ups
    get a much smaller cap that forces the model to finish.
    """
    if not max_output_tokens:
        return max_output_tokens
    return min(384, max_output_tokens)


def continuation_messages(messages, partial_answer):
    """Messages tuple that asks a provider to finish a cut-off answer."""
    history, prompt, _media_items = messages
    return (
        list(history) + [("user", prompt), ("assistant", partial_answer)],
        CONTINUATION_PROMPT,
        None,
    )

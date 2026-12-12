import asyncio
import base64
import hashlib
import json
import logging
import mimetypes
import os
import re
import tempfile
import time
from contextlib import aclosing
from pathlib import Path

import httpx
import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types
from openai import AsyncOpenAI
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest as TelegramBadRequest
from telegram.error import RetryAfter as TelegramRetryAfter
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, TypeHandler, filters

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.8-flash")
# Small fast model used only for structured memory extraction. It defaults to the
# fallback model, so the bot works without any extra configuration.
MEMORY_MODEL = os.getenv("MEMORY_MODEL") or GEMINI_FALLBACK_MODEL
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "أنت مساعد ذكي وودود. أجب بلغة المستخدم وبأسلوب واضح ومفيد.",
)
DATABASE_URL = os.getenv("DATABASE_URL")
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_TEXT_FILE_BYTES = 1 * 1024 * 1024
TELEGRAM_MESSAGE_LIMIT = 4000
# Replies go out with Telegram's legacy "Markdown" parse mode, not MarkdownV2: it
# renders *bold*, _italic_ and `code` and tolerates far more of what a model writes.
# It is applied only to a complete answer, never to a streaming edit.
TELEGRAM_MARKDOWN_PARSE_MODE = "Markdown"
# Telegram starts throttling edits of the same message well above one per second.
TELEGRAM_EDIT_INTERVAL_SECONDS = 1.0
STREAMING_PLACEHOLDER_TEXT = "⏳ عم بجهّز الجواب…"
EMPTY_ANSWER_TEXT = "ما قدرت أطلع إجابة هالمرة. جرّب مرة تانية."
# Only messages at least this long are worth a second model call for memory.
MEMORY_EXTRACTION_MIN_CHARS = 24
MAX_FACTS_PER_MESSAGE = 5
MEMORY_CATEGORIES = (
    "learning", "interest", "preference", "goal", "project", "work", "tools", "general",
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
# httpx logs request URLs at INFO level, and Telegram URLs contain the bot token.
for sdk_logger in ("httpx", "httpcore", "openai", "google.genai"):
    logging.getLogger(sdk_logger).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def positive_seconds(name, default):
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        seconds = float(value)
        if not 0 < seconds < float("inf"):
            raise ValueError
        return seconds
    except ValueError:
        logger.warning("Invalid %s; using the default", name)
        return default


def non_negative_seconds(name, default):
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        seconds = float(value)
        if seconds < 0:
            raise ValueError
        return seconds
    except ValueError:
        logger.warning("Invalid %s; using the default", name)
        return default


def positive_int(name, default):
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        number = int(value)
        if number < 1:
            raise ValueError
        return number
    except ValueError:
        logger.warning("Invalid %s; using the default", name)
        return default


# Budgets for one prompt. The database keeps the whole history and the whole
# memory list; only what goes into a single request is capped, because a large
# context is what makes a reply slow.
HISTORY_MAX_MESSAGES = positive_int("HISTORY_MAX_MESSAGES", 8)
HISTORY_MAX_MESSAGES_GEMINI = positive_int("HISTORY_MAX_MESSAGES_GEMINI", 20)
HISTORY_MAX_CHARS = positive_int("HISTORY_MAX_CHARS", 4000)
MEMORY_MAX_ITEMS = positive_int("MEMORY_MAX_ITEMS", 12)
MEMORY_MAX_CHARS = positive_int("MEMORY_MAX_CHARS", 1500)
# History rows kept per chat, so a configured budget can always be filled.
MAX_HISTORY_MESSAGES = max(20, HISTORY_MAX_MESSAGES, HISTORY_MAX_MESSAGES_GEMINI)
# Cap on the stored manual-memory text. Not a prompt budget.
STORED_MEMORY_MAX_CHARS = 6000

PROVIDER_COOLDOWN_SECONDS = positive_seconds("PROVIDER_COOLDOWN_SECONDS", 60)
FIRST_TEXT_TIMEOUT_SECONDS = positive_seconds("FIRST_TEXT_TIMEOUT_SECONDS", 15)
REPLY_TIMEOUT_SECONDS = 60
# Memory extraction is a background call with its own budget and its own provider
# preference, so a slow memory answer can never slow down or cool down a reply.
MEMORY_EXTRACTION_TIMEOUT_SECONDS = positive_seconds("MEMORY_EXTRACTION_TIMEOUT_SECONDS", 20)
# One attempt only, so the whole call is never capped below its single attempt.
MEMORY_TOTAL_TIMEOUT_SECONDS = max(20.0, MEMORY_EXTRACTION_TIMEOUT_SECONDS)
# Extraction starts only after the reply is on screen, and waits this long so the
# provider's free quota has a moment to recover before the second call arrives.
MEMORY_EXTRACTION_DELAY_SECONDS = non_negative_seconds("MEMORY_EXTRACTION_DELAY_SECONDS", 15)
# A slow reply means the provider is already under pressure, so that message's
# extraction is dropped: learning is worth less than the next reply's latency.
MEMORY_SKIP_IF_REPLY_SLOWER_THAN_SECONDS = positive_seconds("MEMORY_SKIP_IF_REPLY_SLOWER_THAN_SECONDS", 10)
MEMORY_PROVIDER_ORDER = os.getenv("MEMORY_PROVIDER_ORDER", "").strip()
PROVIDER_HTTP_TIMEOUT = httpx.Timeout(30, connect=4)
DEFAULT_PROVIDER_ORDER = "gemini,cloudflare,ifm,groq"
RATE_LIMIT_ANSWER_TEXT = (
    "وصلنا مؤقتاً لحدّ الطلبات المتاح في نماذج Gemini المجانية. "
    "جرّب بعد شوي؛ ما في داعي تعيد إرسال الملف إذا كنت أرسلته."
)
UNAVAILABLE_ANSWER_TEXT = (
    "خدمة Gemini عليها ضغط حالياً، وحتى النموذج الاحتياطي لم يستجب. "
    "جرّب بعد دقيقة أو دقيقتين."
)


class ProviderFailure(Exception):
    """Keep provider response bodies and request data out of exceptions we log."""

    def __init__(self, status):
        self.status = status
        super().__init__(str(status))


class NoProvidersAvailable(ProviderFailure):
    pass


class ProviderRefusal(Exception):
    """A provider rejected the content on safety grounds; don't shop for a different answer."""


def provider_error_status(error):
    code_aliases = {
        "resource_exhausted": 429, "rate_limit_exceeded": 429, "rate_limit_error": 429,
        "too_many_requests": 429, "insufficient_quota": 429,
        "unauthenticated": 401, "service_unavailable": 503,
        "unavailable": 503, "internal": 500, "deadline_exceeded": "timeout",
        "content_filter": "refusal", "content_policy_violation": "refusal",
        "content_policy_error": "refusal", "safety": "refusal",
    }
    pending = [error]
    seen = set()
    while pending:
        current = pending.pop(0)
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, ProviderFailure):
            return current.status
        if isinstance(current, ProviderRefusal):
            return "refusal"
        response = getattr(current, "response", None)
        # Error codes may be symbolic or full type URIs in streaming errors.
        for value in (
            getattr(current, "code", None), getattr(current, "type", None),
            getattr(current, "status_code", None), getattr(current, "status", None),
            getattr(response, "status_code", None),
        ):
            if value is None:
                continue
            code = str(value).lower().rsplit("/", 1)[-1].replace("-", "_")
            if code in code_aliases:
                return code_aliases[code]
            if code.isdecimal() and 400 <= int(code) < 600:
                return int(code)
        sdk_error_name = type(current).__name__
        if isinstance(current, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)) or sdk_error_name == "APITimeoutError":
            return "timeout"
        if isinstance(current, (httpx.TransportError, ConnectionError)) or sdk_error_name == "APIConnectionError":
            return "network"
        pending.extend((getattr(current, "__cause__", None), getattr(current, "__context__", None)))
    return "error"


def is_server_error(status):
    return isinstance(status, int) and 500 <= status < 600


def combined_provider_status(statuses):
    if 429 in statuses:
        return 429
    if any(is_server_error(status) or status in ("timeout", "network") for status in statuses):
        return 503
    return statuses[-1] if statuses else "not_configured"


class ReplyProvider:
    def __init__(self, name, client, model=None, models=None):
        self.name = name
        self.client = client
        # One provider can hold several models and try them in order. `model`
        # stays the primary one for the single-shot calls (memory extraction).
        self.models = [item for item in (models if models is not None else [model]) if item]
        self.model = self.models[0] if self.models else model
        self.cool_until = 0.0
        self.cool_status = None
        self.server_failures = 0
        self.stream_disabled = False

    def record_success(self, started):
        if self.cool_until > started:
            return  # An overlapping request has already opened the breaker.
        self.server_failures = 0
        self.cool_until = 0.0
        self.cool_status = None

    def record_failure(self, status):
        if is_server_error(status):
            self.server_failures += 1
        else:
            self.server_failures = 0
        if status in (401, 402, 429, "timeout", "network") or self.server_failures >= 2:
            self.cool_until = time.monotonic() + PROVIDER_COOLDOWN_SECONDS
            self.cool_status = status
            logger.warning("Provider %s cooling down: status=%s", self.name, status)


def configured_models(read, plural_key, singular_key, default):
    """A provider's models in try order.

    The comma-separated plural variable wins when it is set; the singular one is
    then ignored. Without the plural, the singular is a one-item list, and with
    neither the provider keeps its built-in default model.
    """
    models = []
    for item in read(plural_key).split(","):
        item = item.strip()
        if item and item not in models:
            models.append(item)
    if models:
        return models
    single = read(singular_key)
    return [single] if single else [default]


def build_provider_plan(environ=None):
    if environ is None:
        environ = os.environ

    def read(key, default=""):
        return environ.get(key, default).strip()

    account_id = read("CLOUDFLARE_ACCOUNT_ID")
    options = {
        "gemini": (read("GEMINI_API_KEY"), None, []),
        "cloudflare": (
            read("CLOUDFLARE_API_TOKEN") if re.fullmatch(r"[a-fA-F0-9]{32}", account_id) else "",
            f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
            configured_models(read, "CLOUDFLARE_MODELS", "CLOUDFLARE_MODEL", "@cf/qwen/qwen3.8-27b"),
        ),
        "ifm": (
            read("IFM_API_KEY"), "https://api.ifm.ai/v1",
            configured_models(read, "IFM_MODELS", "IFM_MODEL", "IFM/Jais-3-MoVA-36B-A4B"),
        ),
        "groq": (
            read("GROQ_API_KEY"), "https://api.groq.com/openai/v1",
            configured_models(read, "GROQ_MODELS", "GROQ_MODEL", "openai/gpt-oss-120b"),
        ),
    }
    seen = set()
    providers = []
    for name in read("PROVIDER_ORDER", DEFAULT_PROVIDER_ORDER).lower().split(","):
        name = name.strip()
        if name not in options or name in seen:
            continue
        seen.add(name)
        key, base_url, models = options[name]
        if not key or (base_url and not models):
            continue
        if name == "gemini":
            if not resolve_model_plan() and not MEMORY_MODEL.strip():
                continue
            client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(
                    timeout=30000,
                    # The current Interactions adapter counts 1 as one retry;
                    # allow a short transport retry, but never retry HTTP 429.
                    retry_options=types.HttpRetryOptions(
                        attempts=1, initial_delay=0.1, max_delay=0.25,
                        http_status_codes=[502, 504],
                    ),
                ),
            )
        else:
            client = AsyncOpenAI(
                api_key=key, base_url=base_url, max_retries=0, timeout=PROVIDER_HTTP_TIMEOUT,
            )
        providers.append(ReplyProvider(name, client, models=models))
    return providers


def resolve_model_plan():
    """Primary Gemini model first, then the optional fallback, without duplicates."""
    return list(dict.fromkeys(model.strip() for model in (GEMINI_MODEL, GEMINI_FALLBACK_MODEL) if model.strip()))


def extract_response_text(response):
    for attribute in ("output_text", "text"):
        value = getattr(response, attribute, None)
        if isinstance(value, str) and value:
            return value
    # Gemini lifecycle events may only include the steps, not SDK output helpers.
    for step in reversed(getattr(response, "steps", None) or []):
        if getattr(step, "type", None) == "model_output":
            return "".join(
                item.text for item in (getattr(step, "content", None) or [])
                if getattr(item, "type", None) == "text" and isinstance(getattr(item, "text", None), str)
            )
    return ""


def check_gemini_result(result):
    errors = getattr(result, "errors", None) or []
    if errors:
        status = combined_provider_status([provider_error_status(error) for error in errors])
        if status == "refusal":
            raise ProviderRefusal
        raise ProviderFailure(status)
    if getattr(result, "status", None) in ("failed", "incomplete", "cancelled", "canceled", "budget_exceeded"):
        raise ProviderFailure("incomplete")


def streaming_not_supported(error):
    if isinstance(error, (TypeError, AttributeError)):
        return True
    # Match stream-specific rejections without falling back on arbitrary bad inputs.
    if provider_error_status(error) not in (400, 422):
        return False
    details = str(error).casefold()
    return any(marker in details for marker in (
        "does not support streaming", "streaming is not supported", "streaming not supported",
        "unknown name \"stream\"", "unknown field: stream", "unrecognized field: stream",
    ))


async def create_gemini_interaction(client, **request):
    create = getattr(getattr(getattr(client, "aio", None), "interactions", None), "create", None)
    if callable(create):
        return await create(timeout=PROVIDER_HTTP_TIMEOUT, **request)
    # Some SDK builds only expose the synchronous API. Don't stream from a thread.
    return await asyncio.to_thread(client.interactions.create, **request)


async def gemini_fragments(provider, model, messages, system_instruction):
    request = {
        "model": model,
        "input": build_conversation_turns(*budgeted_messages(provider.name, messages)),
        "system_instruction": instruction_for(provider.name, system_instruction),

import asyncio
import hashlib
import logging
import os
import re
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "أنت مساعد ذكي وودود. أجب بلغة المستخدم وبأسلوب واضح ومفيد.",
)
DATABASE_URL = os.getenv("DATABASE_URL")
MAX_HISTORY_MESSAGES = 20
MAX_MEMORY_CHARS = 6000

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def get_db_connection():
    if not DATABASE_URL:
        raise RuntimeError("Set DATABASE_URL to your PostgreSQL connection string.")
    return psycopg.connect(DATABASE_URL, connect_timeout=10)


def init_database():
    with get_db_connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS messages (
            id BIGSERIAL PRIMARY KEY,
            chat_id BIGINT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id, id)"
        )
        db.execute("""CREATE TABLE IF NOT EXISTS chat_sessions (
            chat_id BIGINT PRIMARY KEY,
            interaction_id TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS user_memories (
            telegram_user_id BIGINT PRIMARY KEY,
            display_name TEXT,
            memory_text TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS user_chat_sessions (
            chat_id BIGINT NOT NULL,
            telegram_user_id BIGINT NOT NULL,
            interaction_id TEXT NOT NULL,
            PRIMARY KEY (chat_id, telegram_user_id)
        )""")


def save_message(chat_id, role, content):
    with get_db_connection() as db:
        db.execute(
            "INSERT INTO messages (chat_id, role, content) VALUES (%s, %s, %s)",
            (chat_id, role, content),
        )
        db.execute(
            """DELETE FROM messages
            WHERE chat_id = %s AND id NOT IN (
                SELECT id FROM messages WHERE chat_id = %s
                ORDER BY id DESC LIMIT %s
            )""",
            (chat_id, chat_id, MAX_HISTORY_MESSAGES),
        )


def get_session_id(chat_id, user_id):
    with get_db_connection() as db:
        row = db.execute(
            """SELECT interaction_id FROM user_chat_sessions
            WHERE chat_id = %s AND telegram_user_id = %s""",
            (chat_id, user_id),
        ).fetchone()
    return row[0] if row else None


def save_session_id(chat_id, user_id, interaction_id):
    with get_db_connection() as db:
        db.execute(
            """INSERT INTO user_chat_sessions
            (chat_id, telegram_user_id, interaction_id) VALUES (%s, %s, %s)
            ON CONFLICT(chat_id, telegram_user_id)
            DO UPDATE SET interaction_id = EXCLUDED.interaction_id""",
            (chat_id, user_id, interaction_id),
        )


def clear_history(chat_id):
    with get_db_connection() as db:
        db.execute("DELETE FROM messages WHERE chat_id = %s", (chat_id,))
        db.execute("DELETE FROM chat_sessions WHERE chat_id = %s", (chat_id,))
        db.execute("DELETE FROM user_chat_sessions WHERE chat_id = %s", (chat_id,))


def get_user_memory(user_id):
    with get_db_connection() as db:
        row = db.execute(
            """SELECT display_name, memory_text FROM user_memories
            WHERE telegram_user_id = %s""",
            (user_id,),
        ).fetchone()
    return row if row else (None, "")


def ensure_user_memory(user_id, telegram_name):
    with get_db_connection() as db:
        db.execute(
            """INSERT INTO user_memories (telegram_user_id, display_name)
            VALUES (%s, %s)
            ON CONFLICT (telegram_user_id) DO NOTHING""",
            (user_id, telegram_name),
        )


def save_user_name(user_id, name):
    clean_name = name.strip()[:120]
    if not clean_name:
        return
    with get_db_connection() as db:
        db.execute(
            """INSERT INTO user_memories (telegram_user_id, display_name)
            VALUES (%s, %s)
            ON CONFLICT (telegram_user_id) DO UPDATE
            SET display_name = EXCLUDED.display_name, updated_at = CURRENT_TIMESTAMP""",
            (user_id, clean_name),
        )


def add_user_memory(user_id, fact):
    fact = fact.strip()
    if not fact:
        return
    with get_db_connection() as db:
        row = db.execute(
            "SELECT memory_text FROM user_memories WHERE telegram_user_id = %s",
            (user_id,),
        ).fetchone()
        current = row[0] if row else ""
        existing = [line.strip() for line in current.splitlines() if line.strip()]
        if fact not in existing:
            updated = "\n".join((existing + [fact])[-40:])[-MAX_MEMORY_CHARS:]
            db.execute(
                """INSERT INTO user_memories (telegram_user_id, memory_text)
                VALUES (%s, %s)
                ON CONFLICT (telegram_user_id) DO UPDATE
                SET memory_text = EXCLUDED.memory_text, updated_at = CURRENT_TIMESTAMP""",
                (user_id, updated),
            )


def forget_user_memory(user_id):
    with get_db_connection() as db:
        db.execute(
            """INSERT INTO user_memories (telegram_user_id, display_name, memory_text)
            VALUES (%s, NULL, '')
            ON CONFLICT (telegram_user_id) DO UPDATE
            SET display_name = NULL, memory_text = '',
                updated_at = CURRENT_TIMESTAMP""",
            (user_id,),
        )


def extract_explicit_name(text):
    patterns = (
        r"^(?:اسمي|أنا اسمي|ناديني)\s+(.+)$",
        r"^(?:my name is|call me)\s+(.+)$",
    )
    for pattern in patterns:
        match = re.match(pattern, text.strip(), flags=re.IGNORECASE)
        if match:
            return match.group(1).strip(" .،!؟")
    return None


def extract_explicit_memory(text):
    patterns = (
        r"^(?:تذكر أن|تذكّر أن|احفظ أن|خلي ببالك أن)\s*(.+)$",
        r"^(?:remember that|please remember that|save that)\s+(.+)$",
    )
    for pattern in patterns:
        match = re.match(pattern, text.strip(), flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        await update.message.reply_text(
            "أهلاً فيك! أنا مساعدك الذكي 🤖\n"
            "بقدر أتذكر اسمك والمعلومات اللي بتطلب مني حفظها، بشكل مستقل عن باقي المستخدمين.\n"
            "اكتب /memory لعرض ذاكرتك، و /forget_memory لمسحها، و /reset لمسح سياق الدردشة."
        )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat and update.message:
        clear_history(update.effective_chat.id)
        await update.message.reply_text(
            "تم مسح سجل وسياق هذه الدردشة. ذاكرتك الشخصية لم تتغير؛ لمسحها استخدم /forget_memory."
        )


async def show_memory(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not update.message:
        return
    ensure_user_memory(user.id, user.first_name)
    name, facts = get_user_memory(user.id)
    lines = []
    if name:
        lines.append(f"اسمك: {name}")
    if facts:
        lines.append("المعلومات المحفوظة:\n" + facts)
    if not lines:
        await update.message.reply_text(
            "لسه ما عندي معلومات شخصية محفوظة عنك. فيك تقول: اسمي ... أو تذكر أن ..."
        )
    else:
        await update.message.reply_text("هاي ذاكرتك الشخصية عندي:\n" + "\n".join(lines))


async def forget_memory(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user and update.message:
        forget_user_memory(user.id)
        await update.message.reply_text(
            "تم مسح ذاكرتك الشخصية المحفوظة. سجل الدردشة يُمسح بشكل منفصل عبر /reset."
        )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if (
        not update.message
        or not update.message.text
        or not update.effective_chat
        or not update.effective_user
    ):
        return

    chat_id = update.effective_chat.id
    user = update.effective_user
    user_id = user.id
    user_text = update.message.text.strip()
    if not user_text:
        return

    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        ensure_user_memory(user_id, user.first_name)
        explicit_name = extract_explicit_name(user_text)
        if explicit_name:
            save_user_name(user_id, explicit_name)

        explicit_fact = extract_explicit_memory(user_text)
        if explicit_fact:
            add_user_memory(user_id, explicit_fact)

        display_name, memory_text = get_user_memory(user_id)
        memory_parts = []
        if display_name:
            memory_parts.append(f"اسم المستخدم الذي تتحدث معه هو: {display_name}.")
        if memory_text:
            memory_parts.append("معلومات ثابتة حفظها هذا المستخدم عن نفسه:\n" + memory_text)
        personal_context = (
            "\n\nذاكرة هذا المستخدم فقط (لا تشاركها مع أي مستخدم آخر):\n"
            + "\n".join(memory_parts)
            if memory_parts else ""
        )
        system_instruction = SYSTEM_PROMPT + personal_context

        save_message(chat_id, "user", user_text)
        client = context.application.bot_data["gemini_client"]
        previous_id = get_session_id(chat_id, user_id)

        request = {
            "model": GEMINI_MODEL,
            "input": user_text,
            "system_instruction": system_instruction,
        }
        if previous_id:
            request["previous_interaction_id"] = previous_id

        response = await asyncio.to_thread(client.interactions.create, **request)
        answer = (response.output_text or "").strip()
        if not answer:
            answer = "ما قدرت أطلع إجابة هالمرة. جرّب مرة تانية."

        if response.id:
            save_session_id(chat_id, user_id, response.id)
        save_message(chat_id, "assistant", answer)

        for index in range(0, len(answer), 4000):
            await update.message.reply_text(answer[index:index + 4000])
    except Exception:
        logger.exception("Failed to generate or store a Gemini response")
        await update.message.reply_text(
            "صار خطأ أثناء التواصل مع Gemini أو قاعدة البيانات. "
            "تأكد من إعدادات الخدمة وحاول مرة تانية."
        )


def main():
    if not TELEGRAM_BOT_TOKEN or not GEMINI_API_KEY:
        raise RuntimeError(
            "Set TELEGRAM_BOT_TOKEN and GEMINI_API_KEY in environment or .env."
        )
    if not DATABASE_URL:
        raise RuntimeError("Set DATABASE_URL to your PostgreSQL connection string.")

    render_external_url = os.getenv("RENDER_EXTERNAL_URL")
    port = int(os.getenv("PORT", "10000"))

    init_database()
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.bot_data["gemini_client"] = genai.Client(api_key=GEMINI_API_KEY)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("memory", show_memory))
    app.add_handler(CommandHandler("forget_memory", forget_memory))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    asyncio.set_event_loop(asyncio.new_event_loop())

    if render_external_url:
        webhook_secret = hashlib.sha256(TELEGRAM_BOT_TOKEN.encode("utf-8")).hexdigest()
        webhook_url = f"{render_external_url.rstrip('/')}/{webhook_secret}"
        logger.info("Starting Telegram Gemini assistant webhook on port %s...", port)
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path=webhook_secret,
            webhook_url=webhook_url,
            secret_token=webhook_secret,
            allowed_updates=Update.ALL_TYPES,
        )
    else:
        logger.info("Starting Telegram Gemini assistant in local polling mode...")
        app.run_polling()


if __name__ == "__main__":
    main()

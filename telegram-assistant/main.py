import asyncio
import hashlib
import logging
import os
import sqlite3
from pathlib import Path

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
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "chat_history.db")))
MAX_HISTORY_MESSAGES = 20

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def init_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id, id)"
        )
        db.execute("""CREATE TABLE IF NOT EXISTS chat_sessions (
            chat_id INTEGER PRIMARY KEY,
            interaction_id TEXT NOT NULL
        )""")


def save_message(chat_id, role, content):
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute(
            "INSERT INTO messages (chat_id, role, content) VALUES (?, ?, ?)",
            (chat_id, role, content),
        )
        db.execute("""DELETE FROM messages
            WHERE chat_id = ? AND id NOT IN (
                SELECT id FROM messages WHERE chat_id = ?
                ORDER BY id DESC LIMIT ?
            )""", (chat_id, chat_id, MAX_HISTORY_MESSAGES))


def get_session_id(chat_id):
    with sqlite3.connect(DATABASE_PATH) as db:
        row = db.execute(
            "SELECT interaction_id FROM chat_sessions WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
    return row[0] if row else None


def save_session_id(chat_id, interaction_id):
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute(
            """INSERT INTO chat_sessions (chat_id, interaction_id) VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET interaction_id = excluded.interaction_id""",
            (chat_id, interaction_id),
        )


def clear_history(chat_id):
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
        db.execute("DELETE FROM chat_sessions WHERE chat_id = ?", (chat_id,))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        await update.message.reply_text(
            "أهلاً فيك! أنا مساعدك الذكي 🤖\n"
            "ابعتلي أي سؤال لنبدأ.\n"
            "استخدم /reset لمسح سجل المحادثة."
        )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat and update.message:
        clear_history(update.effective_chat.id)
        await update.message.reply_text("تم مسح سجل المحادثة لهذه الدردشة. 🧹")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text or not update.effective_chat:
        return

    chat_id = update.effective_chat.id
    user_text = update.message.text.strip()
    if not user_text:
        return

    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    save_message(chat_id, "user", user_text)

    try:
        client = context.application.bot_data["gemini_client"]
        previous_id = get_session_id(chat_id)

        request = {
            "model": GEMINI_MODEL,
            "input": user_text,
            "system_instruction": SYSTEM_PROMPT,
        }
        if previous_id:
            request["previous_interaction_id"] = previous_id

        response = await asyncio.to_thread(client.interactions.create, **request)
        answer = (response.output_text or "").strip()
        if not answer:
            answer = "ما قدرت أطلع إجابة هالمرة. جرّب مرة تانية."

        if response.id:
            save_session_id(chat_id, response.id)
        save_message(chat_id, "assistant", answer)

        for index in range(0, len(answer), 4000):
            await update.message.reply_text(answer[index:index + 4000])
    except Exception:
        logger.exception("Failed to generate a Gemini response")
        await update.message.reply_text(
            "صار خطأ أثناء التواصل مع Gemini. "
            "تأكد من إعدادات المفاتيح وصلاحية المشروع وحاول مرة تانية."
        )


def main():
    if not TELEGRAM_BOT_TOKEN or not GEMINI_API_KEY:
        raise RuntimeError(
            "Set TELEGRAM_BOT_TOKEN and GEMINI_API_KEY in environment or .env."
        )

    render_external_url = os.getenv("RENDER_EXTERNAL_URL")
    port = int(os.getenv("PORT", "10000"))

    init_database()
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.bot_data["gemini_client"] = genai.Client(api_key=GEMINI_API_KEY)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Explicitly create the event loop for Python runtimes where get_event_loop()
    # no longer creates one automatically in the main thread.
    asyncio.set_event_loop(asyncio.new_event_loop())

    if render_external_url:
        # Derive a non-obvious URL path and Telegram webhook secret without exposing the bot token.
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

import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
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
        db.execute("CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id, id)")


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


def get_history(chat_id):
    with sqlite3.connect(DATABASE_PATH) as db:
        rows = db.execute("""SELECT role, content FROM (
            SELECT id, role, content FROM messages WHERE chat_id = ?
            ORDER BY id DESC LIMIT ?
        ) ORDER BY id ASC""", (chat_id, MAX_HISTORY_MESSAGES)).fetchall()
    return [{"role": role, "content": content} for role, content in rows]


def clear_history(chat_id):
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))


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
        client = context.application.bot_data["openai_client"]
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *get_history(chat_id)]
        response = await asyncio.to_thread(
            client.responses.create, model=OPENAI_MODEL, input=messages
        )
        answer = (response.output_text or "").strip()
        if not answer:
            answer = "ما قدرت أطلع إجابة هالمرة. جرّب مرة تانية."
        save_message(chat_id, "assistant", answer)

        for index in range(0, len(answer), 4000):
            await update.message.reply_text(answer[index:index + 4000])
    except Exception:
        logger.exception("Failed to generate an assistant response")
        await update.message.reply_text(
            "صار خطأ أثناء التواصل مع خدمة الذكاء الاصطناعي. "
            "تأكد من إعدادات المفاتيح وحاول مرة تانية."
        )


def main():
    if not TELEGRAM_BOT_TOKEN or not OPENAI_API_KEY:
        raise RuntimeError(
            "Set TELEGRAM_BOT_TOKEN and OPENAI_API_KEY in environment or .env."
        )

    init_database()
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.bot_data["openai_client"] = OpenAI(api_key=OPENAI_API_KEY)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Telegram AI assistant is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()

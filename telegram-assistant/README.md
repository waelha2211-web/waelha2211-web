# Telegram AI Assistant

بوت تيليغرام يرد باستخدام OpenAI API، ويحفظ آخر الرسائل لكل دردشة في قاعدة SQLite محلية.

## المتطلبات
- Python 3.10 أو أحدث
- Telegram Bot Token من BotFather
- OpenAI API key

## التشغيل
1. افتح هذا المجلد.
2. أنشئ بيئة افتراضية:
   ```bash
   python -m venv .venv
   ```
3. فعّلها:
   - Windows PowerShell: `.venv\Scripts\Activate.ps1`
   - macOS/Linux: `source .venv/bin/activate`
4. ثبّت المكتبات:
   ```bash
   pip install -r requirements.txt
   ```
5. انسخ `.env.example` إلى `.env`، وأدخل القيم الحقيقية محلياً في:
   - `TELEGRAM_BOT_TOKEN`
   - `OPENAI_API_KEY`
6. شغّل:
   ```bash
   python main.py
   ```
7. افتح البوت على Telegram وأرسل `/start`.

## الأوامر
- `/start`: بدء الاستخدام.
- `/reset`: مسح سجل هذه الدردشة.

## الأمان
لا ترفع ملف `.env` ولا تشارك التوكن أو مفتاح API. ملف `.gitignore` يستثني الأسرار وقاعدة البيانات المحلية. احمِ قاعدة البيانات لأنها تحتوي سجل المحادثات.

## ملاحظة
هذا الإصدار يستخدم polling؛ يجب أن تبقى عملية Python شغالة ليستجيب البوت. رفع الملفات إلى GitHub لا ينشر البوت ولا يشغّله تلقائياً.

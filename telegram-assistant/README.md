# Telegram AI Assistant

بوت تيليغرام يرد باستخدام Google Gemini API عبر مكتبة Google Gen AI Python SDK، ويحفظ بيانات المحادثة محلياً في SQLite ويستخدم معرّف التفاعل لمتابعة سياق الدردشة.

## المتطلبات
- Python 3.10 أو أحدث
- Telegram Bot Token من BotFather
- Gemini API key من Google AI Studio

## التشغيل
1. افتح هذا المجلد.
2. أنشئ بيئة افتراضية:
   ```bash
   python -m venv .venv
   ```
3. فعّلها:
   - Windows PowerShell: `.venv\\Scripts\\Activate.ps1`
   - macOS/Linux: `source .venv/bin/activate`
4. ثبّت المكتبات:
   ```bash
   pip install -r requirements.txt
   ```
5. انسخ `.env.example` إلى `.env`، وأدخل القيم الحقيقية محلياً في:
   - `TELEGRAM_BOT_TOKEN`
   - `GEMINI_API_KEY`
6. شغّل:
   ```bash
   python main.py
   ```
7. افتح البوت على Telegram وأرسل `/start`.

## الأوامر
- `/start`: بدء الاستخدام.
- `/reset`: مسح سجل هذه الدردشة وسياقها.

## إعداد الاستضافة
أضف `TELEGRAM_BOT_TOKEN` و`GEMINI_API_KEY` كمتغيرات بيئة/أسرار في منصة الاستضافة. لا ترفع ملف `.env` ولا تشارك المفاتيح.

## الأمان والتشغيل
ملف `.gitignore` يستثني الأسرار وقاعدة البيانات المحلية. احمِ قاعدة البيانات لأنها تحتوي بيانات المحادثات. هذا الإصدار يستخدم polling؛ يجب أن تبقى عملية Python شغالة ليستجيب البوت. رفع الملفات إلى GitHub لا ينشر البوت ولا يشغّله تلقائياً.

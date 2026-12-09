# Telegram AI Assistant

بوت تيليغرام يرد باستخدام Google Gemini API عبر مكتبة Google Gen AI Python SDK، ويحفظ سجل المحادثة ومعرّفات جلسات Gemini في PostgreSQL سحابية دائمة.

## المتطلبات
- Python 3.10 أو أحدث
- Telegram Bot Token من BotFather
- Gemini API key من Google AI Studio
- PostgreSQL connection string (مثل Neon)

## التشغيل محلياً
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
5. انسخ `.env.example` إلى `.env`، وأدخل القيم الحقيقية محلياً في `TELEGRAM_BOT_TOKEN` و`GEMINI_API_KEY` و`DATABASE_URL`.
6. شغّل:
   ```bash
   python main.py
   ```
   عند التشغيل محلياً، يستخدم البوت polling. على Render، يستخدم تلقائياً webhook عبر `RENDER_EXTERNAL_URL` و`PORT`.
7. افتح البوت على Telegram وأرسل `/start`.

## أوامر البوت
- `/start`: بدء الاستخدام.
- `/reset`: مسح سجل هذه الدردشة وسياقها من PostgreSQL.

## إعداد Render Web Service
- Root Directory: `telegram-assistant`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python main.py`
- أضف متغيرات البيئة: `TELEGRAM_BOT_TOKEN` و`GEMINI_API_KEY` و`DATABASE_URL`، ويمكنك تحديد `GEMINI_MODEL`.

لا حاجة لإضافة `RENDER_EXTERNAL_URL` أو `PORT` يدوياً؛ يوفّرهما Render للخدمة.

## الأمان والقيود
- لا ترفع ملف `.env` ولا تشارك مفاتيح API أو رمز البوت أو رابط قاعدة البيانات.
- ملف `.gitignore` يستثني الأسرار وقاعدة البيانات المحلية.
- سجل المحادثة ومعرّفات جلسات Gemini محفوظة في PostgreSQL، لذلك لا تعتمد على نظام ملفات Render المؤقت لحفظ الذاكرة.
- الخطة المجانية قد تدخل في حالة خمول، لذلك قد يتأخر أول رد بعد فترة من عدم النشاط.
- رفع الملفات إلى GitHub لا يعني أن البوت نُشر أو بدأ العمل؛ يجب إكمال النشر ومراجعة السجلات واختبار البوت على Telegram.

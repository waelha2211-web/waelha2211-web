# Telegram AI Assistant

بوت تيليغرام يرد باستخدام Google Gemini API عبر مكتبة Google Gen AI Python SDK، ويحفظ الذاكرة الشخصية وتفضيلات اللغة وسياق المحادثة لكل مستخدم في PostgreSQL (مثل Neon).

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
- `/start`: بدء الاستخدام وعرض الأوامر.
- `/memory`: عرض الاسم والمعلومات الشخصية المحفوظة لهذا الحساب.
- `/forget_memory`: مسح الذاكرة الشخصية لهذا الحساب.
- `/reset`: مسح سياق المحادثة الحالية لهذا المستخدم فقط، دون مسح الذاكرة الشخصية أو الإعدادات.
- `/language`: عرض إعداد اللغة الحالي.
- `/language auto`: مطابقة لغة المستخدم ولهجته تلقائياً.
- `/language shami`: الرد باللهجة الشامية.
- `/language msa`: الرد بالعربية الفصحى.
- `/settings`: عرض إعدادات المستخدم الحالية.

## الذاكرة وسياق المحادثة
- يتعرف البوت على المستخدم بواسطة رقم حساب Telegram الداخلي.
- عندما يقول المستخدم `اسمي ...` أو `my name is ...`، يحفظ الاسم في ملفه الشخصي.
- عندما يقول المستخدم `تذكر أن ...` أو `احفظ أن ...` أو `remember that ...`، يحفظ المعلومة في ذاكرته الشخصية.
- تُسترجع ذاكرة الحساب نفسه وتُضاف إلى تعليمات Gemini في الرسائل اللاحقة.
- يحفظ البوت آخر 20 رسالة سياقية لكل مستخدم ولكل محادثة في جدول `conversation_history`، ويستعيدها عند بدء سياق Gemini جديد.
- جلسات Gemini النشطة تُستكمل باستخدام `previous_interaction_id`. كما تُحفظ نسخة من سياق الرسائل في PostgreSQL.
- إعداد اللغة محفوظ لكل حساب Telegram في جدول `user_preferences`.
- ينشئ التطبيق الجداول الجديدة تلقائياً عند التشغيل، ولا يلزم تنفيذ SQL يدوياً.

## الصور والملفات
- يمكن إرسال صورة مع سؤال أو تعليق، وسيحللها Gemini.
- يمكن إرسال ملفات PDF، وكذلك الملفات النصية TXT وMD وCSV وJSON وLOG.
- الحد الأقصى للملف 15 ميغابايت، والملفات النصية محدودة بميغابايت واحد.
- لتحليل مستندات Word أو Excel أو PowerPoint، حوّلها إلى PDF أولاً.
- ملفات PDF تُرفع إلى Google Gemini Files API للتحليل؛ أرسل فقط الملفات التي توافق على معالجتها عبر Google.

## إعداد Render Web Service
- Root Directory: `telegram-assistant`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python main.py`
- أضف متغيرات البيئة: `TELEGRAM_BOT_TOKEN` و`GEMINI_API_KEY` و`DATABASE_URL`، ويمكنك تحديد `GEMINI_MODEL`.

لا حاجة لإضافة `RENDER_EXTERNAL_URL` أو `PORT` يدوياً؛ يوفّرهما Render للخدمة.

## الأمان والقيود
- لا ترفع ملف `.env` ولا تشارك مفاتيح API أو رمز البوت أو رابط قاعدة البيانات.
- ملف `.gitignore` يستثني الأسرار وقاعدة البيانات المحلية.
- الذاكرة الشخصية وسياق المحادثة وتفضيلات اللغة معزولة بحسب Telegram user ID.
- `/forget_memory` يمسح الذاكرة الشخصية فقط، و`/reset` يمسح سياق المحادثة فقط.
- محتوى الصور والملفات يُرسل إلى Google Gemini لمعالجته.
- الخطة المجانية قد تدخل في حالة خمول، لذلك قد يتأخر أول رد بعد فترة من عدم النشاط.
- رفع الملفات إلى GitHub لا يعني أن البوت نُشر أو بدأ العمل؛ يجب إكمال النشر ومراجعة السجلات واختبار البوت على Telegram.

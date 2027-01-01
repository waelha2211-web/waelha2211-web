# لوحة العائلة — Mini App

واجهة «دمشقي ليلي» داخل تيليغرام، قراءة فقط بهالمرحلة، على
`https://finance.kharbashat.cv`. الـWorker بيقدّم الصفحة وAPI
بيقرأ قاعدة Neon تبع البوت عبر SQL over HTTP.

## الملفات
- `page.html`: الواجهة.
- `worker.src.js`: منطق الـWorker (تحقق التوقيع والدور + API).
- `build.mjs`: يبني `worker.js` (ملف النشر الواحد) من الاثنين.
- `worker.test.mjs`: اختبارات محلية ببيانات وهمية (`node --test`).

## التفعيل (الأسرار بيد وائل، لا تمر بالمحادثة)
1. نشر الـWorker باسم `family-finance-miniapp` وربط الدومين
   `finance.kharbashat.cv`.
2. في Cloudflare بنفس الـWorker، سرّان:
   - `DATABASE_URL`: رابط Neon نفسه المضبوط في Render.
   - `MINIAPP_SECRET`: سر طويل جديد (32 حرفاً أو أكثر، حروف
     وأرقام و`_` و`-`).
3. في Render بخدمة `family-finance-bot`:
   - `MINIAPP_SECRET`: القيمة نفسها حرفياً.
   - `MINIAPP_URL`: `https://finance.kharbashat.cv` (اختياري،
     هي القيمة الافتراضية بالكود).
4. دمج تعديل البوت ونشره، ثم `/start` لتحديث القائمة وكبس
   «📊 لوحة العائلة».

## الأمان
- الرابط موقّع HMAC بسر مشترك، فيه الدور ومدة 30 يوماً.
- التحقق من التوقيع والدور بكل طلب API من جهة الـWorker.
- دور سالي بيرجع محفظتها بس، ولا أي رقم من حسابات العائلة.
- توكن البوت لا يصل إلى Cloudflare.
- التراجع: حذف `MINIAPP_SECRET` من Render بيخفي الزر فوراً،
  وحذف أسرار الـWorker بيقفل اللوحة.

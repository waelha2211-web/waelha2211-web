"""بوت مصاريف العائلة 💰 — وائل وزوجته، ليرة سورية ودولار."""
import os, csv, io, logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("family-finance-bot")
from datetime import time
from telegram import (Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, KeyboardButton,
                    BotCommand, BotCommandScopeChat, WebAppInfo, MenuButtonWebApp)
from telegram import InlineKeyboardButton as _IKB
from telegram.error import BadRequest
from telegram.ext import (Application, ApplicationHandlerStop, CommandHandler, MessageHandler,
                          CallbackQueryHandler, ConversationHandler, ContextTypes, TypeHandler, filters)
from core import DB, report, parse_quick, parse_multi, extract_amount, normalize_misheard, missed_reports, fetch_street_rate, EXPENSE_CATS, INCOME_CATS, AR_DIGITS, AR_NAMES, ar_name, fmt_syp, fmt_usd, TZ, now
from webhook_settings import resolve_webhook_settings
from miniapp_token import make_miniapp_url, make_token
from miniapp_auth import verify_init_data

def InlineKeyboardButton(text, callback_data=None, style=None, **kw):
    """زر ملوّن تلقائياً: تأكيد أخضر، حذف/إلغاء أحمر، والباقي أزرق."""
    if style is None:
        t = str(text)
        if t.startswith(("✅", "➕", "💰", "🪙")) or "سجّلها" in t:
            style = "success"
        elif t.startswith(("🗑", "❌", "↩️")) or "حذف" in t or "إلغاء" in t:
            style = "danger"
        else:
            style = "primary"
    return _IKB(text, callback_data=callback_data, style=style, **kw)

async def edit_cb(q, text, reply_markup=None):
    """تعديل رسالة زر، مع تجاهل «Message is not modified» عند كبس الزر نفسه مرتين."""
    try:
        await q.edit_message_text(text, reply_markup=reply_markup)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise

def cat_rows(cats, prefix):
    """أزرار التصنيفات بعمودين بدل قائمة طويلة بعمود واحد."""
    btns = [InlineKeyboardButton(c, callback_data=f"{prefix}:{c}") for c in cats]
    return [btns[i:i + 2] for i in range(0, len(btns), 2)]

db = DB(os.getenv("DB_PATH", "finance.db"))
ALLOWED = {int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip()}
NAMES = {}  # user_id -> الاسم المعروض، من متغير NAMES=123:وائل,456:زوجتي
for part in os.getenv("NAMES", "").split(","):
    if ":" in part:
        k, v = part.split(":", 1); NAMES[int(k)] = v

DAUGHTER_ID = int(os.getenv("DAUGHTER_ID", "0") or 0)
DAUGHTER_NAME = os.getenv("DAUGHTER_NAME", "سالي")
WALLET_CATS = ["🍞 أكل وشرب", "🚌 مواصلات", "📚 قرطاسية ودراسة", "👗 لبس", "🎁 هدايا", "✨ أخرى"]
def _kb(text, style=None):
    return KeyboardButton(text, style=style)
MENU = ReplyKeyboardMarkup(
    [[_kb("‫➕ دخل‬", "success"), _kb("‫➖ مصروف‬", "danger")],
     [_kb("‫📊 تقرير اليوم‬", "primary"), _kb("‫📅 تقرير الأسبوع‬", "primary"), _kb("‫🗓 تقرير الشهر‬", "primary")],
     [_kb("‫💱 سعر الصرف‬", "primary"), _kb("‫🎯 الميزانية‬", "primary"), _kb("‫↩️ تراجع‬", "danger")],
     [_kb("‫🧾 الحركات‬", "primary"), _kb("‫📤 تصدير Excel‬", "success"), _kb("‫❓ مساعدة‬", "primary")],
     [_kb(f"‫👧 محفظة {DAUGHTER_NAME}‬", "success"), _kb("‫🔁 المتكررة‬", "primary"), _kb("‫🪙 الادخار‬", "success")]],
    resize_keyboard=True)
DAUGHTER_MENU = ReplyKeyboardMarkup(
    [[_kb("‫💸 صرفت‬", "primary"), _kb("‫👛 رصيدي وحركاتي‬", "success")],
     [_kb("‫↩️ تراجع‬", "danger"), _kb("‫❓ مساعدة‬", "primary")]], resize_keyboard=True)
# لوحة العائلة (Mini App): تظهر بس إذا MINIAPP_SECRET مضبوط،
# والرابط موقّع بسر مشترك مع Cloudflare Worker، صالح 30 يوماً
# ويتجدد مع كل قائمة. بدون السر البوت بيشتغل متل قبل تماماً.
MINIAPP_SECRET = os.getenv("MINIAPP_SECRET", "").strip()
MINIAPP_URL = os.getenv("MINIAPP_URL", "https://finance.kharbashat.cv").strip()

def _miniapp_button(user_id, role, name, label):
    url = make_miniapp_url(MINIAPP_URL, user_id, role, name, MINIAPP_SECRET)
    return KeyboardButton(label, style="success", web_app=WebAppInfo(url=url))

def menu_for(user_id, name=""):
    rows = [list(r) for r in MENU.keyboard]
    if MINIAPP_SECRET and user_id:
        rows.append([_miniapp_button(user_id, "parent", name, "‫🌙 لوحة مصاريفنا‬")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

def daughter_menu_for(user_id):
    rows = [list(r) for r in DAUGHTER_MENU.keyboard]
    if MINIAPP_SECRET and user_id:
        rows.append([_miniapp_button(user_id, "daughter", DAUGHTER_NAME, "‫🌙 لوحة محفظتي‬")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

def menu_of(update):
    u = update.effective_user
    return menu_for(u.id if u else 0, person(update) if u else "")

def daughter_menu_of(update):
    u = update.effective_user
    return daughter_menu_for(u.id if u else 0)

async def restore_commands_button(ctx, user_id, role="parent", name=""):
    """زر القائمة الأزرق بكلمة «القائمة» بيضاء عليه، يفتح اللوحة
    برابط موقّع؛ قائمة الأوامر بتظهر بكتابة / بالمحادثة."""
    if not user_id or not MINIAPP_SECRET:
        return
    try:
        url = make_miniapp_url(MINIAPP_URL, user_id, role, name, MINIAPP_SECRET)
        await ctx.bot.set_chat_menu_button(
            chat_id=user_id,
            menu_button=MenuButtonWebApp(text="القائمة", web_app=WebAppInfo(url=url)))
    except Exception:
        log.exception("تعذّر ضبط زر القائمة للمستخدم %s", user_id)

def miniapp_auth_response(body, shared_secret):
    """جسر التطبيق الرئيسي: initData موقّعة من تيليغرام بتدخل،
    وتوكن لوحة موقّع بسرنا بيطلع، للعائلة بس."""
    import hmac as _hmac
    if not MINIAPP_SECRET or not shared_secret or not _hmac.compare_digest(
            str(shared_secret), MINIAPP_SECRET):
        return 401, {"error": "unauthorized"}
    user = verify_init_data((body or {}).get("initData", ""),
                            os.environ.get("BOT_TOKEN", ""))
    if not user:
        return 401, {"error": "unauthorized"}
    uid = int(user["id"])
    if DAUGHTER_ID and uid == DAUGHTER_ID:
        role, name = "daughter", DAUGHTER_NAME
    elif uid in ALLOWED:
        role = "parent"
        name = ar_name(NAMES.get(uid, user.get("first_name") or ""))
    else:
        return 403, {"error": "forbidden"}
    return 200, {"token": make_token(uid, role, name, MINIAPP_SECRET,
                                     ttl_seconds=24 * 3600)}


def allowed(update):
    return not ALLOWED or update.effective_user.id in ALLOWED
def is_daughter(update):
    return DAUGHTER_ID and update.effective_user.id == DAUGHTER_ID
def person(update):
    u = update.effective_user
    name = NAMES.get(u.id, u.first_name or "؟")
    return ar_name(name)
async def guard(update):
    if allowed(update): return True
    await update.effective_message.reply_text("🔒 هالبوت خاص بالعائلة بس.")
    return False

async def myid_cmd(update, ctx):
    await update.message.reply_text(f"رقم حسابك التيليغرام: {update.effective_user.id}")
async def start(update, ctx):
    for k in ("voice_edit", "pending_voice"):
        ctx.user_data.pop(k, None)
    if is_daughter(update):
        await restore_commands_button(ctx, update.effective_user.id, "daughter", DAUGHTER_NAME)
        await update.message.reply_text(
            f"أهلاً {DAUGHTER_NAME} 👋\nهي محفظة مصروفك 👛\n"
            f"رصيدك هلأ: {fmt_syp(db.wallet_balance())}\n"
            "لما تصرفي سجّلي من زر 💸 صرفت، وأنا بحسبلك كم باقي معك.", reply_markup=daughter_menu_of(update))
        return
    if not await guard(update): return
    await restore_commands_button(ctx, update.effective_user.id, "parent", person(update))
    await update.message.reply_text(
        f"أهلاً {person(update)} 👋\nأنا دفتر مصاريف العائلة 💰\n"
        "سجّل كل ليرة بتدخل وبتخرج، وأنا بحسب وببعت تقارير يومية وأسبوعية وشهرية.\n\n"
        "✍️ إدخال سريع: اكتب «مصروف 500 أكل خبز» أو «دخل 100 دولار راتب»\n"
        "أو استخدم الأزرار تحت 👇", reply_markup=menu_of(update))

async def help_cmd(update, ctx):
    if is_daughter(update):
        await update.message.reply_text(
            "❓ كيف بستخدم محفظتي؟\n\n"
            "• 💸 صرفت: سجّلي أي مبلغ صرفتيه (مبلغ ← تصنيف ← ملاحظة)\n"
            "• 👛 رصيدي وحركاتي: كم باقي معك وآخر حركاتك\n"
            "• ↩️ تراجع: بيحذف آخر صرف سجلتيه\n"
            "• لما أهلك يعطوك مصروف بيوصلك تنبيه وبينضاف لرصيدك تلقائياً 🎉",
            reply_markup=daughter_menu_of(update))
        return
    if not await guard(update): return
    await update.message.reply_text(
        "❓ كيف بستخدم البوت؟\n\n"
        "• أزرار ➕ دخل / ➖ مصروف: خطوة خطوة (مبلغ ← عملة ← تصنيف ← ملاحظة)\n"
        "• إدخال سريع برسالة وحدة: «صرفت 200 مواصلات» / «قبضت 300 دولار»\n"
        "• 💱 سعر الصرف: حدّث سعر الدولار، وكل التقارير بتحوّل تلقائياً\n"
        "• 🎯 الميزانية: حدّد ميزانية الشهر وبنبّهك عند 80%\n"
        "• 🧾 الحركات: آخر 10 حركات، فيك تعدّل مبلغ أي وحدة أو تحذفها (مكررة/بالغلط)\n"
        "• ↩️ تراجع: بيحذف آخر حركة سجلتها إنت\n"
        "• 👧 محفظة البنت: عطيها مصروف (بينحسب مصروف عائلة مرة وحدة وبينضاف لرصيدها)، وصرفها بينقص رصيدها بس بدون ما يأثر على حساباتكم، ومن «رصيدها وحركاتها» فيك تحذف أي حركة محفظة غلط وبينسحب معها مصروف العائلة المرتبط\n"
        "• 🎙 التسجيل الصوتي: ابعت رسالة صوتية «صرفت 200 مواصلات» وبأكد معك قبل التسجيل، وإذا خربط بكلمة كبس «✏️ عدّل النص» وصحّحها كتابة\n"
        "• 📝 عدة أسطر برسالة وحدة: كل سطر حركة، مثل «١٠٠ مواصلات» بسطر و«١٥٠ تصوير» بسطر تاني\n"
        "• 🔁 المتكررة: إيجار واشتراكات وأقساط بتنبيه قبل الاستحقاق بيومين وتسجيل بكبسة\n"
        "• 🪙 الادخار: أهداف وحصالة بشريط تقدم\n"
        "• اكتب / لتطلعلك قائمة الأوامر كلها\n"
        "• التقارير التلقائية: كل يوم 9 المسا، وكل جمعة، وأول كل شهر — بتوصلك إنت وزوجتك 📬",
        reply_markup=menu_of(update))

# ---------- تدفق الإدخال بالأزرار ----------
AMOUNT, CURRENCY, CATEGORY, NOTE = range(4)
async def begin_add(update, ctx, kind):
    if not await guard(update): return ConversationHandler.END
    ctx.user_data["tx"] = {"kind": kind}
    await update.message.reply_text("💵 قديش المبلغ؟ (اكتب الرقم بس، مثال: 500 أو 100)")
    return AMOUNT
async def got_amount(update, ctx):
    if "\n" in update.message.text.strip() or any(ch.isalpha() for ch in update.message.text):
        ctx.user_data.pop("tx", None)
        await quick_text(update, ctx)
        return ConversationHandler.END
    try:
        amount = float(update.message.text.translate(AR_DIGITS).replace(",", "").replace("٬", ""))
        assert amount > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح، مثال: 500")
        return AMOUNT
    ctx.user_data["tx"]["amount"] = amount
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🇸🇾 ليرة سورية", callback_data="cur:SYP"),
                                InlineKeyboardButton("🇺🇸 دولار", callback_data="cur:USD")]])
    await update.message.reply_text("بأي عملة؟", reply_markup=kb)
    return CURRENCY
async def got_currency(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["tx"]["currency"] = q.data.split(":")[1]
    cats = EXPENSE_CATS if ctx.user_data["tx"]["kind"] == "expense" else INCOME_CATS
    rows = cat_rows(cats, "cat")
    await edit_cb(q, "شو التصنيف؟", reply_markup=InlineKeyboardMarkup(rows))
    return CATEGORY
async def got_category(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["tx"]["category"] = q.data.split(":", 1)[1]
    await edit_cb(q, "📝 ملاحظة؟ اكتبها، أو ابعت «-» لتخطيها")
    return NOTE
async def got_note(update, ctx):
    tx = ctx.user_data.get("tx")
    if not tx:
        await update.message.reply_text("انقطعت الخطوة، بلّش من جديد من الأزرار 👇", reply_markup=menu_of(update))
        return ConversationHandler.END
    note = "" if update.message.text.strip() == "-" else update.message.text.strip()
    try:
        await save_and_confirm(update, ctx, tx["kind"], tx["amount"], tx["currency"], tx["category"], note)
    except Exception:
        log.exception("فشل حفظ الحركة (تصنيف %s)", tx.get("category"))
        await update.message.reply_text(
            "⚠️ ما قدرت سجّل الحركة هالمرة، يمكن انقطع الاتصال لحظة.\n"
            "ابعت الملاحظة مرة تانية حتى عيد المحاولة، أو /cancel للإلغاء.")
        return NOTE
    ctx.user_data.pop("tx", None)
    return ConversationHandler.END
async def start_reset(update, ctx):
    for k in ("tx", "wallet", "rec", "goal", "voice_edit", "pending_voice"):
        ctx.user_data.pop(k, None)
    await start(update, ctx)
    return ConversationHandler.END
async def cancel(update, ctx):
    for k in ("tx", "wallet", "rec", "goal", "voice_edit", "pending_voice"):
        ctx.user_data.pop(k, None)
    if is_daughter(update):
        await update.message.reply_text("انلغت العملية 👍", reply_markup=daughter_menu_of(update))
    elif allowed(update):
        await update.message.reply_text("انلغت العملية 👍", reply_markup=menu_of(update))
    else:
        await update.message.reply_text("🔒 هالبوت خاص بالعائلة بس.")
    return ConversationHandler.END

async def save_and_confirm(update, ctx, kind, amount, currency, category, note):
    db.add(kind, amount, currency, category, note, person(update), update.effective_user.id)
    rate = db.rate
    conv = fmt_usd(amount / rate) if currency == "SYP" else fmt_syp(amount * rate)
    shown = fmt_syp(amount) if currency == "SYP" else fmt_usd(amount)
    icon = "🟢 دخل" if kind == "income" else "🔴 مصروف"
    await update.effective_message.reply_text(
        f"✅ تسجّل {icon}: {shown} (≈ {conv})\n{category}" + (f" — {note}" if note else "") +
        f"\n👤 سجّلها: {person(update)}", reply_markup=menu_of(update))
    # تنبيه للطرف التاني
    for uid in ALLOWED:
        if uid != update.effective_user.id:
            try:
                await ctx.bot.send_message(uid, f"🔔 {person(update)} سجّل {icon}: {shown} {category}" + (f" — {note}" if note else ""))
            except Exception: pass
    # تنبيه الميزانية (فشله ما لازم يكسّر تأكيد تسجّل أصلاً)
    try:
        await _budget_alert(update, kind)
    except Exception:
        log.exception("فشل فحص تنبيه الميزانية بعد حفظ الحركة")
async def _budget_alert(update, kind):
    if kind == "expense":
        budget = float(db.get_setting("monthly_budget", "0") or 0)
        if budget:
            from core import period_bounds
            s, e, _ = period_bounds("month")
            exp = sum((r["amount"] * r["rate"] if r["currency"] == "USD" else r["amount"])
                      for r in db.rows_between(s, e) if r["kind"] == "expense")
            if exp >= budget:
                await update.effective_message.reply_text("🚨 تجاوزنا ميزانية هالشهر!")
            elif exp >= budget * 0.8:
                await update.effective_message.reply_text(f"⚠️ وصلنا {exp/budget*100:.0f}% من ميزانية الشهر")

# ---------- أوامر وأزرار ----------
async def report_cmd(update, ctx, kind):
    if not await guard(update): return
    await update.message.reply_text(report(db, kind), reply_markup=menu_of(update))
async def rate_cmd(update, ctx):
    if not await guard(update): return
    if ctx.args and ctx.args[0].lower() == "auto":
        db.set_setting("usd_rate_auto", "1")
        await update_rate_job(ctx)
        await update.message.reply_text(f"🔄 التحديث التلقائي شغال. سعر السوق هلأ: {db.rate:,.2f} ل.س جديدة/$", reply_markup=menu_of(update))
        return
    if ctx.args:
        try:
            db.set_setting("usd_rate", float(ctx.args[0].replace(",", "")))
            db.set_setting("usd_rate_auto", "0")
            await update.message.reply_text(f"✅ صار سعر الصرف: {db.rate:,.0f} ل.س/$ (يدوي — للتحديث التلقائي: /rate auto)", reply_markup=menu_of(update))
            return
        except ValueError: pass
    await update.message.reply_text(
        f"💱 سعر الصرف الحالي: {db.rate:,.2f} ل.س جديدة/$\n"
        f"100$ = {fmt_syp(100*db.rate)}  •  10,000 ل.س = {fmt_usd(10000/db.rate)}\n"
        f"{'🔄 بيتحدث تلقائياً من سعر السوق كل يوم' if db.get_setting('usd_rate_auto','1')=='1' else '✋ مضبوط يدوياً — /rate auto للتحديث التلقائي'}\n\n"
        "لتعديله يدوياً اكتب مثلاً: /rate 158")
async def migrate_db_cmd(update, ctx):
    if not allowed(update): return
    new_url = os.getenv("NEW_DATABASE_URL", "")
    if not new_url:
        await update.effective_message.reply_text("ما في NEW_DATABASE_URL مضبوطة بإعدادات Render بعد.")
        return
    try:
        r = db.migrate_to(new_url)
    except Exception as e:
        await update.effective_message.reply_text(f"⚠️ وقف النقل: {e}")
        return
    await update.effective_message.reply_text(
        f"✅ انتقلت {r['transactions']} حركة و{r['settings']} إعدادات للقاعدة الجديدة، وتحققت من العدد ({r['verified']}).\n"
        "هلأ بدّل DATABASE_URL برندر لرابط القاعدة الجديدة واحذف NEW_DATABASE_URL، وبعد النشر جرّب تقرير اليوم.")

async def fix_old_cmd(update, ctx):
    if not await guard(update): return
    n = db.old_scale_count()
    if not n:
        await update.message.reply_text("✅ ما في حركات بالليرة القديمة، كلو مضبوط عالجديدة.", reply_markup=menu_of(update))
        return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ إي، حوّلها", callback_data="fixold:yes"),
                                InlineKeyboardButton("❌ لأ", callback_data="fixold:no")]])
    await update.message.reply_text(
        f"لقيت {n} حركة مسجلة بالليرة القديمة (الدولار حوالي 15,700).\n"
        "أحوّلها للجديدة؟ المبلغ بينقسم على 100 (مثال: 50,000 قديمة ← 500 جديدة)، وحركات الدولار بتضل متل ما هي.",
        reply_markup=kb)
async def fix_old_cb(update, ctx):
    q = update.callback_query; await q.answer()
    if not allowed(update): return
    if q.data == "fixold:yes":
        n = db.convert_old_to_new()
        await edit_cb(q, f"✅ تحوّلت {n} حركة لليرة الجديدة. جرّب 📊 تقرير اليوم لتشوف الأرقام مضبوطة.")
    else:
        await edit_cb(q, "تمام، ما غيّرت شي 👍")
async def budget_cmd(update, ctx):
    if not await guard(update): return
    if ctx.args:
        try:
            budget = float(ctx.args[0].replace(",", ""))
            assert budget > 0
            db.set_setting("monthly_budget", budget)
            await update.message.reply_text(
                f"🎯 ميزانية الشهر: {fmt_syp(budget)} جديدة (≈ {fmt_usd(budget / db.rate)})",
                reply_markup=menu_of(update))
            return
        except (ValueError, AssertionError): pass
    cur = float(db.get_setting("monthly_budget", "0") or 0)
    await update.message.reply_text(
        (f"🎯 ميزانية هالشهر: {fmt_syp(cur)} جديدة (≈ {fmt_usd(cur / db.rate)})\n" if cur else "ما حددنا ميزانية بعد.\n") +
        "لتحديدها بالليرة الجديدة اكتب مثلاً: /budget 30000")
async def undo_cmd(update, ctx):
    if not await guard(update): return
    gone = db.delete_last(update.effective_user.id)
    if gone:
        _, kind, amount, currency, category = gone
        shown = fmt_syp(amount) if currency == "SYP" else fmt_usd(amount)
        await update.message.reply_text(f"↩️ انحذفت آخر حركة: {'دخل' if kind=='income' else 'مصروف'} {shown} {category}", reply_markup=menu_of(update))
    else:
        await update.message.reply_text("ما في حركات إلك لأتراجع عنها 🤷", reply_markup=menu_of(update))
def tx_line(r):
    shown = fmt_syp(r["amount"]) if r["currency"] == "SYP" else fmt_usd(r["amount"])
    icon = "🟢" if r["kind"] == "income" else "🔴"
    return f"{icon} {shown} {r['category']}" + (f" — {r['note']}" if r["note"] else "") + f" ({ar_name(r['person'])}، {r['created_at'][5:16].replace('T',' ')})"
async def list_cmd(update, ctx):
    if not await guard(update): return
    rows = db.recent(10)
    if not rows:
        await update.message.reply_text("ما في حركات مسجلة بعد 🤷", reply_markup=menu_of(update)); return
    lines = ["🧾 آخر الحركات (الأحدث فوق):", ""]
    kb = []
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. {tx_line(r)}")
        kb.append([InlineKeyboardButton(f"✏️ تعديل {i}", callback_data=f"txedit:{r['id']}"),
                   InlineKeyboardButton(f"🗑 حذف {i}", callback_data=f"txdel:{r['id']}")])
    await update.message.reply_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(kb))
async def tx_cb(update, ctx):
    q = update.callback_query; await q.answer()
    if not allowed(update): return
    action, tx_id = q.data.split(":"); tx_id = int(tx_id)
    tx = db.get_tx(tx_id)
    if not tx:
        await edit_cb(q, "هالحركة ما عادت موجودة 🤷"); return
    if action == "txdel":
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ إي، احذف", callback_data=f"txdelok:{tx_id}"),
                                    InlineKeyboardButton("❌ لأ", callback_data="txcancel:0")]])
        await edit_cb(q, f"متأكد بدك تحذف هالحركة؟\n{tx_line(tx)}", reply_markup=kb)
    elif action == "txdelok":
        gone = db.delete_tx(tx_id)
        await edit_cb(q, f"🗑 انحذفت: {tx_line(gone)}" if gone else "هالحركة ما عادت موجودة 🤷")
        for uid in ALLOWED:
            if uid != update.effective_user.id and gone:
                try: await ctx.bot.send_message(uid, f"🗑 {person(update)} حذف حركة: {tx_line(gone)}")
                except Exception: pass
    elif action == "txedit":
        ctx.user_data["edit_tx"] = tx_id
        await edit_cb(q, f"✏️ اكتب المبلغ الصحيح لهالحركة (نفس العملة):\n{tx_line(tx)}\nأو ابعت «إلغاء»")
    else:
        await edit_cb(q, "تمام، ما غيّرت شي 👍")
async def edit_amount_text(update, ctx):
    """إذا في تعديل مبلغ معلّق، الرسالة الجاية هي المبلغ الجديد."""
    tx_id = ctx.user_data.get("edit_tx")
    if not tx_id: return False
    text = update.message.text.strip()
    if text in ("إلغاء", "الغاء", "-"):
        ctx.user_data.pop("edit_tx", None)
        await update.message.reply_text("انلغى التعديل 👍", reply_markup=menu_of(update)); return True
    try:
        amount = float(text.replace(",", "").replace("٬", ""))
        assert amount > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح للمبلغ، أو «إلغاء»"); return True
    ctx.user_data.pop("edit_tx", None)
    old = db.get_tx(tx_id)
    new = db.update_amount(tx_id, amount)
    if new:
        await update.message.reply_text(f"✏️ تعدّلت الحركة:\nقبل: {tx_line(old)}\nبعد: {tx_line(new)}", reply_markup=menu_of(update))
        for uid in ALLOWED:
            if uid != update.effective_user.id:
                try: await ctx.bot.send_message(uid, f"✏️ {person(update)} عدّل حركة: {tx_line(new)}")
                except Exception: pass
    else:
        await update.message.reply_text("هالحركة ما عادت موجودة 🤷", reply_markup=menu_of(update))
    return True
async def export_cmd(update, ctx):
    if not await guard(update): return
    from core import period_bounds
    s, e, _ = period_bounds("month")
    rows = db.rows_between(s, e)
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["التاريخ","النوع","المبلغ","العملة","بالليرة","التصنيف","ملاحظة","سجّلها"])
    for r in rows:
        syp = r["amount"] * r["rate"] if r["currency"] == "USD" else r["amount"]
        w.writerow([r["created_at"][:16], "دخل" if r["kind"]=="income" else "مصروف",
                    r["amount"], "دولار" if r["currency"]=="USD" else "ليرة", round(syp), r["category"], r["note"], ar_name(r["person"])])
    data = ("﻿" + buf.getvalue()).encode("utf-8")
    await update.message.reply_document(io.BytesIO(data), filename=f"مصاريف-{now():%Y-%m}.csv",
                                        caption="📤 حركات هالشهر (بيفتح بـ Excel)")

def ignored_lines(text, rows):
    """أسطر برسالة متعددة الأسطر ما فيها مبلغ مفهوم، حتى ما تضيع بصمت."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header = 1 if lines and lines[0] in ("صرفت", "مصروف", "دفعت", "اشتريت", "دخل", "قبضت", "استلمت") else 0
    return max(0, len(lines) - header - len(rows))

def batch_undo_kb(ctx, kind, ids):
    """زر تراجع عن دفعة أسطر كاملة دفعة وحدة، بدل حذف كل حركة لحالها."""
    ctx.user_data["pending_batch"] = {"kind": kind, "ids": ids}
    return InlineKeyboardMarkup([[InlineKeyboardButton(
        f"↩️ تراجع عن الكل ({len(ids)})", callback_data="bundo:0")]])

async def batch_undo_cb(update, ctx):
    q = update.callback_query; await q.answer()
    pending = ctx.user_data.pop("pending_batch", None)
    if not pending:
        await edit_cb(q, "هالدفعة ما عادت قابلة للتراجع من هون، احذف الحركات من «الحركات» إذا لزم 🤷")
        return
    gone = 0
    if pending["kind"] == "wallet":
        if not is_daughter(update): return
        for wid in pending["ids"]:
            if db.wallet_delete(wid): gone += 1
        bal = db.wallet_balance()
        await edit_cb(q, f"↩️ انحذف {gone} صرف من الدفعة\n👛 صار رصيدك: {fmt_syp(bal)}")
        for uid in ALLOWED:
            try: await ctx.bot.send_message(uid, f"↩️ {DAUGHTER_NAME} تراجعت عن دفعة {gone} صرف\n👛 باقي معها: {fmt_syp(bal)}")
            except Exception: pass
        return
    if not allowed(update): return
    for tx_id in pending["ids"]:
        if db.delete_tx(tx_id): gone += 1
    await edit_cb(q, f"↩️ انحذفت الدفعة كلها ({gone} حركة)")
    for uid in ALLOWED:
        if uid != update.effective_user.id:
            try: await ctx.bot.send_message(uid, f"↩️ {person(update)} تراجع عن دفعة {gone} حركة")
            except Exception: pass

async def quick_text(update, ctx):
    text = update.message.text
    if ctx.user_data.pop("voice_edit", False):
        ctx.user_data.pop("pending_voice", None)
        if text.strip() == "إلغاء":
            await update.message.reply_text("انلغت 👍",
                reply_markup=daughter_menu_of(update) if is_daughter(update) else menu_of(update)); return
        # النص المعدّل بيمر بنفس تأكيد الصوتي
        if is_daughter(update):
            found = extract_amount(normalize_misheard(text.translate(AR_DIGITS)))
            if not found:
                ctx.user_data["voice_edit"] = True
                await update.message.reply_text("ما لقيت مبلغ بالنص، جرّبي مرة تانية مثال: صرفت 50 قرطاسية (أو «إلغاء»)", reply_markup=daughter_menu_of(update)); return
            from core import guess_category
            amount = found[0]
            category = guess_category(text, wallet=True)
            ctx.user_data["pending_voice"] = {"text": text, "wallet": True, "amount": amount, "category": category, "note": text}
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ سجّليها", callback_data="vok:0"),
                                        InlineKeyboardButton("✏️ عدّلي النص", callback_data="vedit:0"),
                                        InlineKeyboardButton("❌ إلغاء", callback_data="vno:0")]])
            await update.message.reply_text(f"✏️ النص: «{text}»\n💸 صرف {fmt_syp(amount)} {category} — صح؟", reply_markup=kb); return
        parsed = parse_quick(text) or parse_quick("مصروف " + text)
        if not parsed:
            ctx.user_data["voice_edit"] = True
            await update.message.reply_text("ما فهمت المبلغ من النص، جرّب مرة تانية: «صرفت 1300 محروقات» (أو «إلغاء»)", reply_markup=menu_of(update)); return
        kind, amount, currency, category, note = parsed
        ctx.user_data["pending_voice"] = {"text": text, "kind": kind, "amount": amount, "currency": currency, "category": category, "note": note}
        shown = fmt_syp(amount) if currency == "SYP" else fmt_usd(amount)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ سجّلها", callback_data="vok:0"),
                                    InlineKeyboardButton("✏️ عدّل النص", callback_data="vedit:0"),
                                    InlineKeyboardButton("❌ إلغاء", callback_data="vno:0")]])
        await update.message.reply_text(
            f"✏️ النص: «{text}»\n{'🟢 دخل' if kind=='income' else '🔴 مصروف'} {shown} {category} — صح؟", reply_markup=kb)
        return
    if is_daughter(update):
        rows = parse_multi(text, wallet=True)
        if rows:
            lines, ids, total = [], [], 0
            for kind, amount, currency, category, note in rows:
                amt = amount * db.rate if currency == "USD" else amount
                total += amt
                ids.append(db.wallet_add("debit", amt, category, note, person(update), update.effective_user.id))
                lines.append(f"💸 {fmt_syp(amt)} {category}" + (f" — {note}" if note else ""))
            bal = db.wallet_balance()
            extra = ""
            if ignored_lines(text, rows):
                extra += f"\n⚠️ في {ignored_lines(text, rows)} سطر ما فهمته وما تسجّل، راجعيه"
            if bal < 0:
                extra += "\n⚠️ صار رصيدك بالسالب"
            await update.message.reply_text(
                f"✅ تسجّل {len(rows)} صرف بمجموع {fmt_syp(total)}:\n" + "\n".join(lines)
                + f"\n👛 باقي معك: {fmt_syp(bal)}" + extra,
                reply_markup=batch_undo_kb(ctx, "wallet", ids) if len(ids) > 1 else daughter_menu_of(update))
            for uid in ALLOWED:
                try: await ctx.bot.send_message(uid, f"💸 {DAUGHTER_NAME} سجّلت {len(rows)} صرف بمجموع {fmt_syp(total)}\n👛 باقي معها: {fmt_syp(bal)}")
                except Exception: pass
        else:
            await update.message.reply_text(
                "استخدمي الأزرار تحت 👇 أو اكتبي صرفك أسطر، مثال:\nصرفت\n١٠٠ مواصلات\n١٥٠ تصوير",
                reply_markup=daughter_menu_of(update))
        return
    if not await guard(update): return
    if await edit_amount_text(update, ctx): return
    if "\n" in text.strip():
        rows = parse_multi(text)
        if rows:
            lines, ids = [], []
            for kind, amount, currency, category, note in rows:
                ids.append(db.add(kind, amount, currency, category, note, person(update), update.effective_user.id))
                shown = fmt_syp(amount) if currency == "SYP" else fmt_usd(amount)
                lines.append(f"{'🟢' if kind=='income' else '🔴'} {shown} {category}" + (f" — {note}" if note else ""))
            extra = f"\n⚠️ في {ignored_lines(text, rows)} سطر ما فهمته وما تسجّل، راجعه" if ignored_lines(text, rows) else ""
            await update.message.reply_text(
                f"✅ تسجّل {len(rows)} حركة:\n" + "\n".join(lines) + extra,
                reply_markup=batch_undo_kb(ctx, "tx", ids) if len(ids) > 1 else menu_of(update))
            for uid in ALLOWED:
                if uid != update.effective_user.id:
                    try: await ctx.bot.send_message(uid, f"🔔 {person(update)} سجّل {len(rows)} حركة:\n" + "\n".join(lines))
                    except Exception: pass
            return
    parsed = parse_quick(text)
    if parsed:
        kind, amount, currency, category, note = parsed
        await save_and_confirm(update, ctx, kind, amount, currency, category, note)
    else:
        await update.message.reply_text("🤔 ما فهمت عليك. جرّب: «مصروف 500 أكل» أو عدة أسطر:\nصرفت\n100 مواصلات\n150 تصوير", reply_markup=menu_of(update))


# ---------- محفظة مصروف البنت ----------
W_AMOUNT, W_CAT, W_NOTE = range(10, 13)
def wallet_line(r):
    icon = "➕" if r["kind"] == "credit" else "💸"
    return f"{icon} {fmt_syp(r['amount'])} {r['category']}" + (f" — {r['note']}" if r["note"] else "") + f" ({ar_name(r['by_person'])}، {r['created_at'][5:16].replace('T',' ')})"
async def wallet_menu(update, ctx):
    if not await guard(update): return
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"➕ عطيت {DAUGHTER_NAME} مصروف", callback_data="wtop:0")],
        [InlineKeyboardButton("💸 سجّل صرف عنها", callback_data="wspend:0")],
        [InlineKeyboardButton("👛 رصيدها وحركاتها", callback_data="wlist:0")]])
    await update.message.reply_text(
        f"👧 محفظة {DAUGHTER_NAME}\nرصيدها هلأ: {fmt_syp(db.wallet_balance())}", reply_markup=kb)
async def wallet_list_text():
    from core import period_bounds
    s, e, _ = period_bounds("month")
    spent = db.wallet_spent_between(s, e)
    lines = [f"👛 محفظة {DAUGHTER_NAME}",
             f"💰 الباقي معها: {fmt_syp(db.wallet_balance())}",
             f"💸 صرفت هالشهر: {fmt_syp(spent)}", ""]
    rows = db.wallet_recent(10)
    lines += [f"{i}. {wallet_line(r)}" for i, r in enumerate(rows, 1)] if rows else ["ما في حركات بعد 🤷"]
    return "\n".join(lines)
def wallet_delete_kb():
    rows = db.wallet_recent(10)
    if not rows: return None
    return InlineKeyboardMarkup([[InlineKeyboardButton(f"🗑 حذف {i}", callback_data=f"wdel:{r['id']}")]
                                 for i, r in enumerate(rows, 1)])
async def wallet_list_cmd(update, ctx):
    if not (allowed(update) or is_daughter(update)):
        await update.message.reply_text("🔒 هالبوت خاص بالعائلة بس."); return
    if is_daughter(update):
        await update.message.reply_text(await wallet_list_text(), reply_markup=daughter_menu_of(update))
    else:
        await update.message.reply_text(await wallet_list_text(), reply_markup=wallet_delete_kb())
async def wallet_delete_cb(update, ctx):
    q = update.callback_query; await q.answer()
    if not allowed(update): return
    action, wid = q.data.split(":"); wid = int(wid)
    if action == "wdelcancel":
        await edit_cb(q, await wallet_list_text(), reply_markup=wallet_delete_kb()); return
    w = db.wallet_get(wid)
    if not w:
        await edit_cb(q, "هالحركة ما عادت موجودة 🤷"); return
    if action == "wdel":
        extra = "\nوبينحذف معها مصروف العائلة المرتبط فيها." if w["kind"] == "credit" else ""
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ إي، احذف", callback_data=f"wdelok:{wid}"),
                                    InlineKeyboardButton("❌ لأ", callback_data="wdelcancel:0")]])
        await edit_cb(q, f"متأكد بدك تحذف هالحركة من محفظة {DAUGHTER_NAME}؟\n{wallet_line(w)}{extra}", reply_markup=kb)
        return
    gone = db.wallet_delete(wid)
    bal = db.wallet_balance()
    await edit_cb(q, f"🗑 انحذفت: {wallet_line(gone)}\n👛 صار رصيد {DAUGHTER_NAME}: {fmt_syp(bal)}")
    for uid in ALLOWED:
        if uid != update.effective_user.id:
            try: await ctx.bot.send_message(uid, f"🗑 {person(update)} حذف من محفظة {DAUGHTER_NAME}: {wallet_line(gone)}\n👛 صار رصيدها: {fmt_syp(bal)}")
            except Exception: pass
    if gone["kind"] == "credit" and DAUGHTER_ID:
        try: await ctx.bot.send_message(DAUGHTER_ID, f"👛 تعدّل رصيد محفظتك، صار: {fmt_syp(bal)}")
        except Exception: pass
async def wallet_begin(update, ctx, mode):
    ctx.user_data["wallet"] = {"mode": mode}
    q = update.callback_query
    text = (f"💵 قديش عطيت {DAUGHTER_NAME}؟ (بالليرة الجديدة، مثال: 200)" if mode == "topup"
            else "💵 قديش صرفت؟ (بالليرة الجديدة، مثال: 50)")
    if q:
        await q.answer(); await edit_cb(q, text)
    else:
        await update.message.reply_text(text)
    return W_AMOUNT
async def wallet_amount(update, ctx):
    if "wallet" not in ctx.user_data:
        await update.message.reply_text("انقطعت الخطوة، بلّش من جديد من الأزرار 👇",
            reply_markup=daughter_menu_of(update) if is_daughter(update) else menu_of(update))
        return ConversationHandler.END
    if "\n" in update.message.text.strip() or any(ch.isalpha() for ch in update.message.text):
        ctx.user_data.pop("wallet", None)
        await quick_text(update, ctx)
        return ConversationHandler.END
    try:
        amount = float(update.message.text.translate(AR_DIGITS).replace(",", "").replace("٬", ""))
        assert amount > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح، مثال: 200")
        return W_AMOUNT
    ctx.user_data["wallet"]["amount"] = amount
    if ctx.user_data["wallet"]["mode"] == "topup":
        ctx.user_data["wallet"]["category"] = "👧 مصروف"
        await update.message.reply_text("📝 ملاحظة؟ اكتبها، أو ابعت «-» لتخطيها")
        return W_NOTE
    rows = cat_rows(WALLET_CATS, "wcat")
    await update.message.reply_text("على شو صرفت؟", reply_markup=InlineKeyboardMarkup(rows))
    return W_CAT
async def wallet_cat(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["wallet"]["category"] = q.data.split(":", 1)[1]
    await edit_cb(q, "📝 ملاحظة؟ اكتبها، أو ابعت «-» لتخطيها")
    return W_NOTE
async def wallet_note(update, ctx):
    w = ctx.user_data.get("wallet")
    if not w:
        await update.message.reply_text("انقطعت الخطوة، بلّش من جديد من الأزرار 👇",
            reply_markup=daughter_menu_of(update) if is_daughter(update) else menu_of(update))
        return ConversationHandler.END
    try:
        note = "" if update.message.text.strip() == "-" else update.message.text.strip()
        amount, category = w["amount"], w["category"]
        menu = daughter_menu_of(update) if is_daughter(update) else menu_of(update)
        if w["mode"] == "topup":
            # إعادة المحاولة بعد فشل جزئي ما لازم تكرر مصروف العائلة
            tx_id = w.get("tx_id") or db.add("expense", amount, "SYP", f"👧 مصروف {DAUGHTER_NAME}", note, person(update), update.effective_user.id)
            w["tx_id"] = tx_id
            db.wallet_add("credit", amount, category, note, person(update), update.effective_user.id, tx_id=tx_id)
            await update.message.reply_text(
                f"✅ عطيت {DAUGHTER_NAME} {fmt_syp(amount)} — تسجّل مصروف عائلة وانضاف لمحفظتها\n"
                f"👛 صار رصيدها: {fmt_syp(db.wallet_balance())}", reply_markup=menu_of(update))
            for uid in ALLOWED:
                if uid != update.effective_user.id:
                    try: await ctx.bot.send_message(uid, f"🔔 {person(update)} عطى {DAUGHTER_NAME} مصروف {fmt_syp(amount)}" + (f" — {note}" if note else ""))
                    except Exception: pass
            if DAUGHTER_ID:
                try: await ctx.bot.send_message(DAUGHTER_ID, f"🎉 وصلك مصروف {fmt_syp(amount)} من {person(update)}! صار رصيدك {fmt_syp(db.wallet_balance())}")
                except Exception: pass
        else:
            db.wallet_add("debit", amount, category, note, person(update), update.effective_user.id)
            bal = db.wallet_balance()
            warn = "\n⚠️ صار الرصيد بالسالب، يعني صرفت أكتر من مصروفها!" if bal < 0 else ""
            await update.message.reply_text(
                f"✅ تسجّل صرف {fmt_syp(amount)} {category}" + (f" — {note}" if note else "") +
                f"\n👛 باقي مع {DAUGHTER_NAME}: {fmt_syp(bal)}{warn}", reply_markup=menu)
            if is_daughter(update):
                for uid in ALLOWED:
                    try: await ctx.bot.send_message(uid, f"💸 {DAUGHTER_NAME} صرفت {fmt_syp(amount)} {category}" + (f" — {note}" if note else "") + f"\n👛 باقي معها: {fmt_syp(bal)}")
                    except Exception: pass
    except Exception:
        log.exception("فشل حفظ حركة المحفظة")
        await update.message.reply_text(
            "⚠️ ما قدرت سجّل الحركة هالمرة، يمكن انقطع الاتصال لحظة.\n"
            "ابعت الملاحظة مرة تانية حتى عيد المحاولة، أو /cancel للإلغاء.")
        return W_NOTE
    ctx.user_data.pop("wallet", None)
    return ConversationHandler.END
async def wallet_cb(update, ctx):
    q = update.callback_query
    action = q.data.split(":")[0]
    if action == "wlist":
        await q.answer()
        if allowed(update): await edit_cb(q, await wallet_list_text(), reply_markup=wallet_delete_kb())
        return ConversationHandler.END
    if not allowed(update):
        await q.answer("🔒", show_alert=True); return ConversationHandler.END
    return await wallet_begin(update, ctx, "topup" if action == "wtop" else "spend")
async def wallet_escape(update, ctx):
    """زر قائمة أثناء خطوة معلّقة: منلغي الخطوة ومننفذ الزر."""
    ctx.user_data.pop("wallet", None)
    text = update.message.text
    if text == "👛 رصيدي وحركاتي":
        await wallet_list_cmd(update, ctx)
    elif text == "💸 صرفت" and is_daughter(update):
        return await wallet_begin(update, ctx, "spend")
    elif text == "↩️ تراجع" and is_daughter(update):
        await daughter_undo(update, ctx)
    elif text == "❓ مساعدة":
        await help_cmd(update, ctx)
    return ConversationHandler.END
async def daughter_spend_begin(update, ctx):
    if not is_daughter(update): return ConversationHandler.END
    return await wallet_begin(update, ctx, "spend")
async def daughter_undo(update, ctx):
    if not is_daughter(update): return
    gone = db.wallet_delete_last(update.effective_user.id)
    if gone:
        await update.message.reply_text(
            f"↩️ انحذف آخر صرف: {fmt_syp(gone['amount'])} {gone['category']}\n👛 صار رصيدك: {fmt_syp(db.wallet_balance())}",
            reply_markup=daughter_menu_of(update))
    else:
        await update.message.reply_text("ما في صرف مسجل إلك لأتراجع عنه 🤷", reply_markup=daughter_menu_of(update))


# ---------- المصاريف المتكررة وتنبيه الاستحقاق ----------
R_NAME, R_AMOUNT, R_CUR, R_CAT, R_FREQ, R_DAY = range(20, 26)
WEEKDAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
def recurring_line(r):
    shown = fmt_syp(r["amount"]) if r["currency"] == "SYP" else fmt_usd(r["amount"])
    when = f"كل شهر يوم {r['day']}" if r["freq"] == "monthly" else f"كل {WEEKDAYS_AR[r['day']]}"
    icon = "🟢" if r["kind"] == "income" else "🔴"
    return f"{icon} {r['name']}: {shown} {r['category']} — {when} (الاستحقاق الجاي: {r['next_due']})"
async def recurring_menu(update, ctx):
    if not await guard(update): return
    rows = db.recurring_list()
    lines = ["🔁 المصاريف والدخل المتكرر", ""]
    kb = [[InlineKeyboardButton("➕ أضف متكررة جديدة", callback_data="radd:0")]]
    if rows:
        for i, r in enumerate(rows, 1):
            lines.append(f"{i}. {recurring_line(r)}")
            kb.append([InlineKeyboardButton(f"🗑 حذف {i}", callback_data=f"rdel:{r['id']}")])
        lines.append("\nبنبّهك قبل الاستحقاق بيومين، وبكبسة وحدة بيتسجل ✅")
    else:
        lines.append("ما في شي متكرر بعد. أضف إيجار، اشتراك، قسط، راتب، أو مصروف سالي الأسبوعي 👇")
    await update.message.reply_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(kb))
async def recurring_cb(update, ctx):
    q = update.callback_query; await q.answer()
    if not allowed(update): return ConversationHandler.END
    action, rid = q.data.split(":")
    if action == "rdel":
        r = db.recurring_delete(int(rid))
        await edit_cb(q, f"🗑 انحذفت المتكررة: {r['name']}" if r else "ما عادت موجودة 🤷")
        return ConversationHandler.END
    if action in ("rpay", "rskip"):
        r = db.recurring_get(int(rid))
        if not r:
            await edit_cb(q, "هالمتكررة ما عادت موجودة 🤷"); return ConversationHandler.END
        if action == "rpay":
            db.add(r["kind"], r["amount"], r["currency"], r["category"], r["name"], person(update), update.effective_user.id)
            extra = ""
            if DAUGHTER_NAME in r["category"]:
                db.wallet_add("credit", r["amount"], "👧 مصروف", r["name"], person(update), update.effective_user.id)
                extra = f"\n👛 انضاف لمحفظة {DAUGHTER_NAME}، صار رصيدها {fmt_syp(db.wallet_balance())}"
                if DAUGHTER_ID:
                    try: await ctx.bot.send_message(DAUGHTER_ID, f"🎉 وصلك مصروفك {fmt_syp(r['amount'])}! صار رصيدك {fmt_syp(db.wallet_balance())}")
                    except Exception: pass
            nd = db.recurring_advance(r["id"])
            await edit_cb(q, f"✅ تسجّلت: {recurring_line(r)}{extra}\n🔁 الاستحقاق الجاي: {nd}")
        else:
            nd = db.recurring_advance(r["id"])
            await edit_cb(q, f"⏭ تخطينا هالمرة: {r['name']}\n🔁 الاستحقاق الجاي: {nd}")
        return ConversationHandler.END
    # radd
    ctx.user_data["rec"] = {}
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔴 مصروف", callback_data="rkind:expense"),
                                InlineKeyboardButton("🟢 دخل", callback_data="rkind:income")]])
    await edit_cb(q, "شو نوعها؟", reply_markup=kb)
    return R_NAME
async def recurring_kind(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["rec"] = {"kind": q.data.split(":")[1]}
    await edit_cb(q, "📝 شو اسمها؟ (مثال: إيجار البيت / اشتراك إنترنت / مصروف سالي)")
    return R_NAME
async def recurring_name(update, ctx):
    if "kind" not in ctx.user_data.get("rec", {}):
        await update.message.reply_text("بلّش من زر 🔁 المتكررة 👇", reply_markup=menu_of(update))
        return ConversationHandler.END
    ctx.user_data["rec"]["name"] = update.message.text.strip()
    await update.message.reply_text("💵 قديش المبلغ؟ (مثال: 5000)")
    return R_AMOUNT
async def recurring_amount(update, ctx):
    try:
        amount = float(update.message.text.replace(",", "").replace("٬", ""))
        assert amount > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح، مثال: 5000"); return R_AMOUNT
    ctx.user_data["rec"]["amount"] = amount
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🇸🇾 ليرة سورية", callback_data="rcur:SYP"),
                                InlineKeyboardButton("🇺🇸 دولار", callback_data="rcur:USD")]])
    await update.message.reply_text("بأي عملة؟", reply_markup=kb)
    return R_CUR
async def recurring_cur(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["rec"]["currency"] = q.data.split(":")[1]
    cats = EXPENSE_CATS if ctx.user_data["rec"]["kind"] == "expense" else INCOME_CATS
    if ctx.user_data["rec"]["kind"] == "expense":
        cats = cats + [f"👧 مصروف {DAUGHTER_NAME}"]
    rows = cat_rows(cats, "rcat")
    await edit_cb(q, "شو التصنيف؟", reply_markup=InlineKeyboardMarkup(rows))
    return R_CAT
async def recurring_cat(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["rec"]["category"] = q.data.split(":", 1)[1]
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🗓 كل شهر", callback_data="rfreq:monthly"),
                                InlineKeyboardButton("📅 كل أسبوع", callback_data="rfreq:weekly")]])
    await edit_cb(q, "كل قديش بتتكرر؟", reply_markup=kb)
    return R_FREQ
async def recurring_freq(update, ctx):
    q = update.callback_query; await q.answer()
    freq = q.data.split(":")[1]
    ctx.user_data["rec"]["freq"] = freq
    if freq == "weekly":
        rows = [[InlineKeyboardButton(WEEKDAYS_AR[i], callback_data=f"rday:{i}")] for i in range(7)]
        await edit_cb(q, "أي يوم بالأسبوع؟", reply_markup=InlineKeyboardMarkup(rows))
        return R_DAY
    await edit_cb(q, "أي يوم بالشهر؟ اكتب رقم من 1 لـ 28 (مثال: 1)")
    return R_DAY
async def recurring_day(update, ctx):
    rec = ctx.user_data.get("rec", {})
    if update.callback_query:
        q = update.callback_query; await q.answer()
        day = int(q.data.split(":")[1])
    else:
        try:
            day = int(update.message.text.strip()); assert 1 <= day <= 28
        except Exception:
            await update.message.reply_text("⚠️ اكتب رقم يوم من 1 لـ 28"); return R_DAY
    ctx.user_data.pop("rec", None)
    nd = db.recurring_add(rec["name"], rec["kind"], rec["amount"], rec["currency"], rec["category"], rec["freq"], day)
    r = db.recurring_list()[-1]
    text = f"✅ انضافت متكررة:\n{recurring_line(r)}\nبنبّهك قبل الاستحقاق بيومين 🔔"
    if update.callback_query:
        await edit_cb(update.callback_query, text)
    else:
        await update.message.reply_text(text, reply_markup=menu_of(update))
    return ConversationHandler.END
async def recurring_due_job(ctx):
    """تنبيه الاستحقاق: قبل بيومين أو يوم الاستحقاق أو إذا فات، مرة وحدة لكل استحقاق."""
    for r in db.recurring_due_soon(2):
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ سجّلها", callback_data=f"rpay:{r['id']}"),
                                    InlineKeyboardButton("⏭ تخطي هالمرة", callback_data=f"rskip:{r['id']}")]])
        text = f"🔔 استحقاق قريب:\n{recurring_line(r)}"
        sent = 0
        for uid in ALLOWED:
            try:
                await ctx.bot.send_message(uid, text, reply_markup=kb); sent += 1
            except Exception: pass
        if sent or not ALLOWED:
            db.recurring_mark_notified(r["id"])


# ---------- أهداف الادخار ----------
G_NAME, G_TARGET, G_AMOUNT = range(30, 33)
def goal_line(g):
    pct = min(100, g["saved"] / g["target"] * 100) if g["target"] else 0
    bar = "█" * int(pct // 10) + "░" * (10 - int(pct // 10))
    left = max(0, g["target"] - g["saved"])
    return (f"🪙 {g['name']}: {fmt_syp(g['saved'])} من {fmt_syp(g['target'])} ({pct:.0f}%) {bar}"
            + (f"\n   باقي {fmt_syp(left)}" if left else "\n   🎉 وصلنا للهدف!"))
async def goals_menu(update, ctx):
    if not await guard(update): return
    goals = db.goals_list()
    lines = ["🪙 أهداف الادخار", ""]
    kb = [[InlineKeyboardButton("➕ هدف جديد", callback_data="gadd:0")]]
    if goals:
        for i, g in enumerate(goals, 1):
            lines.append(f"{i}. {goal_line(g)}")
            kb.append([InlineKeyboardButton(f"💰 حط بالحصالة {i}", callback_data=f"gdep:{g['id']}"),
                       InlineKeyboardButton(f"🗑 حذف {i}", callback_data=f"gdel:{g['id']}")])
        lines.append("\nالحط بالحصالة بينحسب مصروف ادخار بالعائلة، حتى يضل حسابكم مضبوط.")
    else:
        lines.append("ما في أهداف بعد. اعمل هدف لرحلة، جهاز، أو مبلغ طوارئ 👇")
    await update.message.reply_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(kb))
async def goals_cb(update, ctx):
    q = update.callback_query; await q.answer()
    if not allowed(update): return ConversationHandler.END
    action, gid = q.data.split(":")
    if action == "gdel":
        g = db.goal_delete(int(gid))
        await edit_cb(q, f"🗑 انحذف الهدف: {g['name']} (كان فيه {fmt_syp(g['saved'])})" if g else "ما عاد موجود 🤷")
        return ConversationHandler.END
    if action == "gdep":
        g = db.goal_get(int(gid))
        if not g:
            await edit_cb(q, "هالهدف ما عاد موجود 🤷"); return ConversationHandler.END
        ctx.user_data["goal"] = {"id": int(gid)}
        await edit_cb(q, f"💰 قديش بدك تحط بحصالة «{g['name']}»؟ (بالليرة الجديدة)")
        return G_AMOUNT
    ctx.user_data["goal"] = {}
    await edit_cb(q, "🪙 شو اسم الهدف؟ (مثال: رحلة الصيف / لابتوب / طوارئ)")
    return G_NAME
async def goal_name(update, ctx):
    ctx.user_data["goal"]["name"] = update.message.text.strip()
    await update.message.reply_text("🎯 قديش المبلغ المستهدف؟ (بالليرة الجديدة، مثال: 50000)")
    return G_TARGET
async def goal_target(update, ctx):
    try:
        target = float(update.message.text.replace(",", "").replace("٬", ""))
        assert target > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح، مثال: 50000"); return G_TARGET
    name = ctx.user_data.pop("goal")["name"]
    db.goal_add(name, target)
    await update.message.reply_text(f"✅ انعمل هدف ادخار:\n{goal_line(db.goals_list()[-1])}", reply_markup=menu_of(update))
    return ConversationHandler.END
async def goal_amount(update, ctx):
    try:
        amount = float(update.message.text.replace(",", "").replace("٬", ""))
        assert amount > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح، مثال: 1000"); return G_AMOUNT
    gid = ctx.user_data.pop("goal")["id"]
    g = db.goal_deposit(gid, amount)
    if not g:
        await update.message.reply_text("هالهدف ما عاد موجود 🤷", reply_markup=menu_of(update))
        return ConversationHandler.END
    db.add("expense", amount, "SYP", "🪙 ادخار", g["name"], person(update), update.effective_user.id)
    done = g["saved"] >= g["target"]
    await update.message.reply_text(
        f"💰 انحط {fmt_syp(amount)} بحصالة «{g['name']}»\n{goal_line(g)}" + ("\n🎉🎉 مبروك، كمل الهدف!" if done else ""),
        reply_markup=menu_of(update))
    for uid in ALLOWED:
        if uid != update.effective_user.id:
            try: await ctx.bot.send_message(uid, f"🪙 {person(update)} حط {fmt_syp(amount)} بحصالة «{g['name']}» — صارت {fmt_syp(g['saved'])} من {fmt_syp(g['target'])}")
            except Exception: pass
    return ConversationHandler.END


# ---------- التسجيل الصوتي (Groq Whisper، وCloudflare Whisper احتياطياً) ----------
def voice_configured() -> bool:
    return bool(os.getenv("GROQ_API_KEY") or
                (os.getenv("CLOUDFLARE_ACCOUNT_ID") and os.getenv("CLOUDFLARE_API_TOKEN")))

def _transcribe_groq(data: bytes) -> str:
    import json, urllib.error, urllib.request, uuid
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("no_groq_key")
    boundary = uuid.uuid4().hex
    body = b""
    for name, value in [("model", "whisper-large-v3-turbo"), ("language", "ar"), ("response_format", "json")]:
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voice.ogg\"\r\n"
              "Content-Type: audio/ogg\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions", data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": f"multipart/form-data; boundary={boundary}",
                 "User-Agent": "family-finance-bot/1.0 (+https://kharbashat.cv)", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("text", "").strip()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300].replace("\n", " ")
        raise RuntimeError(f"groq_http_{e.code}: {detail}") from e

def _transcribe_cloudflare(data: bytes) -> str:
    """تفريغ عبر Cloudflare Workers AI ‏(@cf/openai/whisper-large-v3-turbo).
    يحتاج CLOUDFLARE_ACCOUNT_ID وCLOUDFLARE_API_TOKEN بمتغيرات Render."""
    import base64, json, urllib.request
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not (account_id and token):
        raise RuntimeError("no_cloudflare_credentials")
    payload = json.dumps({
        "audio": base64.b64encode(data).decode(),
        "task": "transcribe",
        "language": "ar",
    }).encode()
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/openai/whisper-large-v3-turbo",
        data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "family-finance-bot/1.0 (+https://kharbashat.cv)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.loads(r.read())
    result = body.get("result") or {}
    return (result.get("text") or "").strip()

def transcribe_voice(data: bytes) -> str:
    """Groq أولاً إذا وُجد مفتاحه، وCloudflare احتياطياً عند غيابه أو فشله.

    السجل بيذكر المزوّد اللي فرّغ فعلياً (دون نص التفريغ)، حتى يبين
    من Logs إذا Groq شغال أو عم يفشل ونرجع لـCloudflare بصمت.
    """
    errors = []
    if os.getenv("GROQ_API_KEY"):
        try:
            text = _transcribe_groq(data)
            log.info("تفريغ صوتي provider=groq chars=%s", len(text))
            return text
        except Exception as e:
            log.warning("فشل تفريغ Groq (%s: %s)، عم جرّب Cloudflare", type(e).__name__, str(e)[:300])
            errors.append(e)
    if os.getenv("CLOUDFLARE_ACCOUNT_ID") and os.getenv("CLOUDFLARE_API_TOKEN"):
        text = _transcribe_cloudflare(data)
        log.info("تفريغ صوتي provider=cloudflare chars=%s", len(text))
        return text
    if errors:
        raise errors[0]
    raise RuntimeError("no_voice_provider")

def fix_transcript(text):
    """خربطات سمعية جرّبناها فعلياً: «مازوت» انسمت «مع زود»، و«مصروف» انسمت «مسروف»."""
    return normalize_misheard(text.replace("مع زود", "مازوت"))

async def voice_handler(update, ctx):
    if not (allowed(update) or is_daughter(update)):
        await update.message.reply_text("🔒 هالبوت خاص بالعائلة بس."); return
    if not voice_configured():
        await update.message.reply_text(
            "🎙 التسجيل الصوتي لسا مو مفعّل: لازم ينضاف GROQ_API_KEY، "
            "أو CLOUDFLARE_ACCOUNT_ID وCLOUDFLARE_API_TOKEN، بمتغيرات Render.")
        return
    await update.message.reply_text("🎙 عم اسمعك...")
    try:
        f = await (update.message.voice or update.message.audio).get_file()
        data = bytes(await f.download_as_bytearray())
        import asyncio
        text = await asyncio.to_thread(transcribe_voice, data)
    except Exception:
        log.exception("فشل تفريغ رسالة صوتية")
        await update.message.reply_text("⚠️ ما قدرت فرّغ الصوت، جرّب مرة تانية أو اكتبها كتابة.")
        return
    if not text:
        await update.message.reply_text("🤔 ما سمعت شي واضح، جرّب مرة تانية."); return
    text = fix_transcript(text)
    if is_daughter(update):
        found = extract_amount(text.translate(AR_DIGITS))
        if not found:
            await update.message.reply_text(f"سمعتك: «{text}»\nبس ما لقيت مبلغ. قولي مثلاً: صرفت 50 قرطاسية")
            return
        amount = found[0]
        from core import guess_category
        category = guess_category(text, wallet=True)
        ctx.user_data["pending_voice"] = {"text": text, "wallet": True, "amount": amount, "category": category, "note": text}
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ سجّليها", callback_data="vok:0"),
                                    InlineKeyboardButton("✏️ عدّلي النص", callback_data="vedit:0"),
                                    InlineKeyboardButton("❌ إلغاء", callback_data="vno:0")]])
        await update.message.reply_text(f"🎙 سمعتك: «{text}»\n💸 صرف {fmt_syp(amount)} {category} — صح؟", reply_markup=kb)
        return
    parsed = parse_quick(text) or parse_quick("مصروف " + text)
    if not parsed:
        await update.message.reply_text(f"🎙 سمعتك: «{text}»\nبس ما فهمت المبلغ. جرّب: «صرفت 200 مواصلات»")
        return
    kind, amount, currency, category, note = parsed
    ctx.user_data["pending_voice"] = {"text": text, "kind": kind, "amount": amount, "currency": currency, "category": category, "note": note}
    shown = fmt_syp(amount) if currency == "SYP" else fmt_usd(amount)
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ سجّلها", callback_data="vok:0"),
                                InlineKeyboardButton("✏️ عدّل النص", callback_data="vedit:0"),
                                InlineKeyboardButton("❌ إلغاء", callback_data="vno:0")]])
    await update.message.reply_text(
        f"🎙 سمعتك: «{text}»\n{'🟢 دخل' if kind=='income' else '🔴 مصروف'} {shown} {category} — صح؟", reply_markup=kb)
async def voice_cb(update, ctx):
    q = update.callback_query; await q.answer()
    if q.data == "vedit:0":
        pending = ctx.user_data.get("pending_voice") or {}
        ctx.user_data["voice_edit"] = True
        await edit_cb(q, 
            f"✏️ سمعتك: «{pending.get('text','')}»\nابعت النص الصح برسالة وحدة، مثال: صرفت 1300 محروقات\n(أو «إلغاء» للتراجع)")
        return
    pending = ctx.user_data.pop("pending_voice", None)
    if q.data == "vno:0" or not pending:
        await edit_cb(q, "انلغت 👍"); return
    if pending.get("wallet"):
        if not is_daughter(update): return
        db.wallet_add("debit", pending["amount"], pending["category"], pending["note"], person(update), update.effective_user.id)
        bal = db.wallet_balance()
        await edit_cb(q, f"✅ تسجّل صرف {fmt_syp(pending['amount'])} {pending['category']}\n👛 باقي معك: {fmt_syp(bal)}")
        for uid in ALLOWED:
            try: await ctx.bot.send_message(uid, f"💸 {DAUGHTER_NAME} صرفت {fmt_syp(pending['amount'])} {pending['category']} (صوتياً)\n👛 باقي معها: {fmt_syp(bal)}")
            except Exception: pass
        return
    if not allowed(update): return
    await edit_cb(q, "✅ عم سجّلها...")
    await save_and_confirm(update, ctx, pending["kind"], pending["amount"], pending["currency"], pending["category"], pending["note"])

# ---------- التقارير التلقائية ----------
TITLES = {"day": "🌙 تقرير اليوم", "week": "📅 تقرير الأسبوع", "month": "🗓 تقرير الشهر الماضي"}
async def send_report(ctx, kind, title=None, ref=None, marker=None):
    text = f"{title or TITLES[kind]}\n\n" + report(db, kind, ref)
    if DAUGHTER_ID and db.wallet_recent(1):
        from core import period_bounds
        ms, me, _ = period_bounds("month")
        text += f"\n\n👧 محفظة {DAUGHTER_NAME}: باقي {fmt_syp(db.wallet_balance())} (صرفت هالشهر {fmt_syp(db.wallet_spent_between(ms, me))})"
    goals = db.goals_list()
    if goals:
        text += "\n\n" + "\n".join(goal_line(g) for g in goals)
    sent = 0
    for uid in ALLOWED:
        try:
            await ctx.bot.send_message(uid, text); sent += 1
        except Exception: pass
    if marker and (sent or not ALLOWED):
        db.set_setting(f"last_{kind}_report", marker)
async def evening_reminder_job(ctx):
    """تذكير خفيف 8:30 المسا إذا ما تسجل شي اليوم."""
    from core import period_bounds
    today = now().date().isoformat()
    if db.get_setting("last_reminder") == today:
        return
    s, e, _ = period_bounds("day")
    if db.rows_between(s, e):
        return
    sent = 0
    for uid in ALLOWED:
        try:
            await ctx.bot.send_message(uid, "🌙 ما سجلنا أي حركة اليوم. في مصروف أو دخل نسيانينه؟ سجّلوه قبل تقرير الـ9 👇", reply_markup=menu_for(uid, ar_name(NAMES.get(uid, ""))))
            sent += 1
        except Exception: pass
    if sent or not ALLOWED:
        db.set_setting("last_reminder", today)
async def daily_job(ctx):
    await send_report(ctx, "day", marker=now().date().isoformat())
async def weekly_job(ctx):
    await send_report(ctx, "week", marker=now().date().isoformat())
async def monthly_job(ctx):
    if now().day == 1:
        from datetime import timedelta
        prev = now().date().replace(day=1) - timedelta(days=1)
        await send_report(ctx, "month", ref=prev, marker=f"{prev.year:04d}-{prev.month:02d}")
async def update_rate_job(ctx):
    """تحديث سعر الصرف من سعر السوق، ما لم يضبطه وائل يدوياً."""
    if db.get_setting("usd_rate_auto", "1") != "1": return
    import asyncio
    rate = await asyncio.to_thread(fetch_street_rate)
    if rate:
        db.set_setting("usd_rate", rate)
        db.set_setting("usd_rate_updated", now().isoformat())
async def catch_up_reports(ctx):
    """الخدمة المجانية تنام عند الخمول، فقد يفوت موعد التقرير وهي نائمة.
    عند كل إقلاع نعوّض ما فات حديثاً، مرة واحدة فقط بفضل علامات الإرسال."""
    last = {k: db.get_setting(f"last_{k}_report") for k in ("day", "week", "month")}
    last = {k: v for k, v in last.items() if v}
    for kind, ref, marker in missed_reports(now(), last):
        await send_report(ctx, kind, ref=ref, marker=marker)
    for kind in ("day", "week", "month"):
        if not db.get_setting(f"last_{kind}_report"):
            db.set_setting(f"last_{kind}_report", "init")

async def setup_commands(app):
    """قائمة الأوامر اللي بتطلع عند كتابة / بالمحادثة."""
    await app.bot.set_my_commands([
        BotCommand("start", "‫🏠 القائمة الرئيسية‬"),
        BotCommand("today", "‫📊 تقرير اليوم‬"),
        BotCommand("week", "‫📅 تقرير الأسبوع‬"),
        BotCommand("month", "‫🗓 تقرير الشهر‬"),
        BotCommand("wallet", f"‫👧 محفظة {DAUGHTER_NAME}‬"),
        BotCommand("recurring", "‫🔁 المتكررة‬"),
        BotCommand("savings", "‫🪙 الادخار‬"),
        BotCommand("list", "‫🧾 آخر الحركات (تعديل/حذف)‬"),
        BotCommand("rate", "‫💱 سعر الصرف‬"),
        BotCommand("budget", "‫🎯 الميزانية الشهرية‬"),
        BotCommand("export", "‫📤 تصدير Excel‬"),
        BotCommand("undo", "‫↩️ تراجع عن آخر حركة‬"),
        BotCommand("cancel", "‫❌ إلغاء الخطوة الحالية‬"),
        BotCommand("help", "‫❓ مساعدة‬"),
        BotCommand("myid", "‫🆔 رقم حسابي‬"),
    ])
    if DAUGHTER_ID:
        try:
            await app.bot.set_my_commands([
                BotCommand("start", "‫👛 محفظتي ورصيدي‬"),
                BotCommand("wallet", "‫👛 رصيدي وحركاتي‬"),
                BotCommand("cancel", "‫❌ إلغاء الخطوة الحالية‬"),
                BotCommand("help", "‫❓ مساعدة‬"),
            ], scope=BotCommandScopeChat(DAUGHTER_ID))
        except Exception:
            pass
async def dedup_guard(update, ctx):
    """أول معالج لكل تحديث: بيحجز update_id بقاعدة البيانات قبل أي أثر.

    إذا التحديث نفسه انسلّم مرتين (إعادة محاولة تيليغرام أو واجهة
    Cloudflare)، الثاني بينرفض بصمت لأن الأول هو اللي بيرد. وإذا فشل
    الحجز نفسه ما منسكت: منرد بالعربي ومنوقف، حتى ما تتسجل حركة دون
    حماية من التكرار ولا يضيع طلب العائلة بصمت.
    """
    update_id = getattr(update, "update_id", None)
    if update_id is None:
        return
    try:
        first = db.claim_update(update_id)
    except Exception:
        log.exception("فشل حجز update_id %s بمنع التكرار", update_id)
        try:
            if getattr(update, "callback_query", None):
                await update.callback_query.answer(
                    "⚠️ صار خلل مؤقت عندي وما نفّذت الطلب. عيد المحاولة بعد شوي 👇",
                    show_alert=True)
            elif getattr(update, "effective_message", None):
                await update.effective_message.reply_text(
                    "⚠️ صار خلل مؤقت عندي وما نفّذت الطلب. عيد المحاولة بعد شوي، أو /cancel وبلّش من جديد 👇")
        except Exception:
            pass
        raise ApplicationHandlerStop
    if not first:
        log.info("تحديث مكرر %s، تجاهلته", update_id)
        raise ApplicationHandlerStop

async def on_error(update, ctx):
    log.exception("خطأ غير متوقع بمعالج تحديث", exc_info=ctx.error)
    try:
        if update is not None and getattr(update, "effective_message", None):
            await update.effective_message.reply_text(
                "⚠️ صار خطأ مفاجئ عندي وما كملت العملية. جرّب مرة تانية، أو /cancel وبلّش من جديد 👇")
    except Exception:
        pass
async def run_webhook_server(app, webhook, port):
    """خادم webhook نفسه، زائد مسار تحقق اللوحة /miniapp-auth.
    سلوك تيليغرام ما بيتغير: نفس المسار ونفس السر ونفس المعالجة."""
    import json as _json
    from tornado.web import Application as WebApp, RequestHandler

    class Health(RequestHandler):
        def get(self):
            self.write({"ok": True})

    class Webhook(RequestHandler):
        async def post(self):
            if webhook.secret_token and self.request.headers.get(
                    "X-Telegram-Bot-Api-Secret-Token") != webhook.secret_token:
                self.set_status(401); return
            try:
                data = _json.loads(self.request.body or b"{}")
            except ValueError:
                self.set_status(400); return
            await app.process_update(Update.de_json(data, app.bot))
            self.write({"ok": True})

    class MiniappNotify(RequestHandler):
        async def post(self):
            import hmac as _hmac
            if not MINIAPP_SECRET or not _hmac.compare_digest(
                    self.request.headers.get("X-Miniapp-Secret", ""), MINIAPP_SECRET):
                self.set_status(401); return
            try:
                body = _json.loads(self.request.body or b"{}")
            except ValueError:
                body = {}
            text = str(body.get("text", ""))[:500]
            exclude = int(body.get("exclude_uid") or 0)
            if not text:
                self.set_status(400); return
            sent = 0
            for uid in ALLOWED:
                if uid == exclude:
                    continue
                try:
                    await app.bot.send_message(uid, text)
                    sent += 1
                except Exception:
                    pass
            self.write({"ok": True, "sent": sent})

    class MiniappAuth(RequestHandler):
        def post(self):
            try:
                body = _json.loads(self.request.body or b"{}")
            except ValueError:
                body = {}
            status, payload = miniapp_auth_response(
                body, self.request.headers.get("X-Miniapp-Secret", ""))
            self.set_status(status)
            self.write(payload)

    await app.initialize()
    await app.start()
    await app.bot.set_webhook(url=webhook.webhook_url,
                              secret_token=webhook.secret_token)
    web = WebApp([(r"/", Health),
                  (r"/miniapp-auth", MiniappAuth),
                  (r"/miniapp-notify", MiniappNotify),
                  ("/" + webhook.url_path, Webhook)])
    web.listen(port, address="0.0.0.0")
    print(f"💰 الخادم شغال على المنفذ {port}")
    import asyncio as _asyncio
    try:
        await _asyncio.Event().wait()
    finally:
        await app.stop()
        await app.shutdown()

def main():
    app = Application.builder().token(os.environ["BOT_TOKEN"]).post_init(setup_commands).build()
    app.add_error_handler(on_error)
    # منع التكرار قبل كل المعالجات (مجموعة -1 قبل مجموعة المحادثات 0).
    app.add_handler(TypeHandler(Update, dedup_guard), group=-1)
    conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex(r"^‏?(➕ دخل|دخل ➕|دخل \+)\u202c?$"), lambda u, c: begin_add(u, c, "income")),
                      MessageHandler(filters.Regex("^\u202b?‏?(➖ مصروف|مصروف ➖|مصروف −)\u202c?$"), lambda u, c: begin_add(u, c, "expense"))],
        states={AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_amount)],
                CURRENCY: [CallbackQueryHandler(got_currency, pattern="^cur:")],
                CATEGORY: [CallbackQueryHandler(got_category, pattern="^cat:")],
                NOTE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_note)]},
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start_reset)])
    wconv = ConversationHandler(
        entry_points=[CallbackQueryHandler(wallet_cb, pattern="^(wtop|wspend|wlist):"),
                      MessageHandler(filters.Regex("^\u202b?‏?(💸 صرفت|صرفت 💸|صرفت)\u202c?$"), daughter_spend_begin)],
        states={W_AMOUNT: [MessageHandler(filters.Regex("^\u202b?‏?(👛 رصيدي وحركاتي|رصيدي وحركاتي 👛|💸 صرفت|صرفت 💸|↩️ تراجع|تراجع ↩️|❓ مساعدة|مساعدة ❓|تراجع|مساعدة|رصيدي وحركاتي)\u202c?$"), wallet_escape),
                           MessageHandler(filters.TEXT & ~filters.COMMAND, wallet_amount)],
                W_CAT: [CallbackQueryHandler(wallet_cat, pattern="^wcat:")],
                W_NOTE: [MessageHandler(filters.Regex("^\u202b?‏?(👛 رصيدي وحركاتي|رصيدي وحركاتي 👛|رصيدي وحركاتي|💸 صرفت|صرفت 💸|صرفت|↩️ تراجع|تراجع ↩️|تراجع|❓ مساعدة|مساعدة ❓|مساعدة)\u202c?$"), wallet_escape),
                         MessageHandler(filters.TEXT & ~filters.COMMAND, wallet_note)]},
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start_reset)])
    app.add_handler(wconv)
    rconv = ConversationHandler(
        entry_points=[CallbackQueryHandler(recurring_cb, pattern="^(radd|rdel|rpay|rskip):")],
        states={R_NAME: [CallbackQueryHandler(recurring_kind, pattern="^rkind:"),
                         MessageHandler(filters.TEXT & ~filters.COMMAND, recurring_name)],
                R_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, recurring_amount)],
                R_CUR: [CallbackQueryHandler(recurring_cur, pattern="^rcur:")],
                R_CAT: [CallbackQueryHandler(recurring_cat, pattern="^rcat:")],
                R_FREQ: [CallbackQueryHandler(recurring_freq, pattern="^rfreq:")],
                R_DAY: [CallbackQueryHandler(recurring_day, pattern="^rday:"),
                        MessageHandler(filters.TEXT & ~filters.COMMAND, recurring_day)]},
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start_reset)])
    app.add_handler(rconv)
    gconv = ConversationHandler(
        entry_points=[CallbackQueryHandler(goals_cb, pattern="^(gadd|gdep|gdel):")],
        states={G_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, goal_name)],
                G_TARGET: [MessageHandler(filters.TEXT & ~filters.COMMAND, goal_target)],
                G_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, goal_amount)]},
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start_reset)])
    app.add_handler(gconv)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rate", rate_cmd))
    app.add_handler(CommandHandler("fix_old", fix_old_cmd))
    app.add_handler(CommandHandler("migrate_db", migrate_db_cmd))
    app.add_handler(CallbackQueryHandler(fix_old_cb, pattern="^fixold:"))
    app.add_handler(CommandHandler("budget", budget_cmd))
    app.add_handler(CommandHandler("undo", undo_cmd))
    app.add_handler(CommandHandler("list", list_cmd))
    app.add_handler(CallbackQueryHandler(tx_cb, pattern="^tx(edit|del|delok|cancel):"))
    app.add_handler(CallbackQueryHandler(wallet_delete_cb, pattern="^wdel(ok|cancel)?:[0-9]+$"))
    app.add_handler(CommandHandler("export", export_cmd))
    app.add_handler(conv)
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("today", lambda u, c: report_cmd(u, c, "day")))
    app.add_handler(CommandHandler("week", lambda u, c: report_cmd(u, c, "week")))
    app.add_handler(CommandHandler("month", lambda u, c: report_cmd(u, c, "month")))
    app.add_handler(CommandHandler("wallet", lambda u, c: wallet_list_cmd(u, c) if is_daughter(u) else wallet_menu(u, c)))
    app.add_handler(CommandHandler("recurring", recurring_menu))
    app.add_handler(CommandHandler("savings", goals_menu))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(📊 تقرير اليوم|تقرير اليوم 📊|تقرير اليوم)\u202c?$"), lambda u, c: report_cmd(u, c, "day")))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(📅 تقرير الأسبوع|تقرير الأسبوع 📅|تقرير الأسبوع)\u202c?$"), lambda u, c: report_cmd(u, c, "week")))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(🗓 تقرير الشهر|تقرير الشهر 🗓|تقرير الشهر)\u202c?$"), lambda u, c: report_cmd(u, c, "month")))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(💱 سعر الصرف|سعر الصرف 💱|سعر الصرف)\u202c?$"), rate_cmd))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(🎯 الميزانية|الميزانية 🎯|الميزانية)\u202c?$"), budget_cmd))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(↩️ تراجع|تراجع ↩️|تراجع)\u202c?$"), lambda u, c: daughter_undo(u, c) if is_daughter(u) else undo_cmd(u, c)))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(🧾 الحركات|الحركات 🧾|الحركات)\u202c?$"), list_cmd))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(📤 تصدير Excel|تصدير Excel 📤|تصدير Excel)\u202c?$"), export_cmd))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(❓ مساعدة|مساعدة ❓|مساعدة)\u202c?$"), help_cmd))
    app.add_handler(MessageHandler(filters.Regex(r"^\u202b?‏?(👧 محفظة .+|محفظة .+ 👧|محفظة .+)\u202c?$"), wallet_menu))  # أي إملاء قديم للزر بيشتغل
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(👛 رصيدي وحركاتي|رصيدي وحركاتي 👛|رصيدي وحركاتي)\u202c?$"), wallet_list_cmd))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?(🔁 المتكررة|المتكررة 🔁|المتكررة)\u202c?$"), recurring_menu))
    app.add_handler(MessageHandler(filters.Regex("^\u202b?‏?((🪙|🐷) الادخار|الادخار (🪙|🐷)|الادخار)\u202c?$"), goals_menu))
    app.add_handler(CallbackQueryHandler(batch_undo_cb, pattern="^bundo:"))
    app.add_handler(CallbackQueryHandler(voice_cb, pattern="^(vok|vno|vedit):"))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, voice_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, quick_text))
    jq = app.job_queue
    jq.run_daily(daily_job, time=time(21, 0, tzinfo=TZ))
    jq.run_daily(evening_reminder_job, time=time(20, 30, tzinfo=TZ))
    jq.run_daily(weekly_job, time=time(21, 5, tzinfo=TZ), days=(4,))  # الجمعة
    jq.run_daily(monthly_job, time=time(9, 0, tzinfo=TZ))
    jq.run_daily(update_rate_job, time=time(8, 0, tzinfo=TZ))
    jq.run_daily(recurring_due_job, time=time(9, 0, tzinfo=TZ))
    jq.run_once(recurring_due_job, when=8)
    jq.run_once(update_rate_job, when=3)
    jq.run_once(catch_up_reports, when=5)
    # على Render المجاني: Web Service + webhook (بينام عند الخمول وبيصحى على أول رسالة)
    # محلياً: polling
    external = os.getenv("RENDER_EXTERNAL_URL", "")
    port = int(os.getenv("PORT", "0") or 0)
    if external and port:
        # دون PUBLIC_WEBHOOK_URL وWEBHOOK_SECRET بيضل السلوك القديم نفسه:
        # webhook مباشر على Render بمسار توكن البوت. معهما، تيليغرام
        # بيبعت لواجهة Cloudflare الصاحية وهي بتسلّم لهون بسر مستقل.
        webhook = resolve_webhook_settings(
            render_external_url=external,
            public_webhook_url=os.getenv("PUBLIC_WEBHOOK_URL"),
            webhook_secret=os.getenv("WEBHOOK_SECRET"),
            bot_token=os.environ["BOT_TOKEN"],
        )
        print("💰 بوت مصاريف العائلة شغال (webhook عبر واجهة Cloudflare)..."
              if webhook.public_front_door else
              "💰 بوت مصاريف العائلة شغال (webhook مباشر)...")
        import asyncio
        asyncio.run(run_webhook_server(app, webhook, port))
    else:
        print("💰 بوت مصاريف العائلة شغال (polling)...")
        app.run_polling()

if __name__ == "__main__":
    main()

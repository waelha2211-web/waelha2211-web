"""بوت مصاريف العائلة 💰 — وائل وزوجته، ليرة سورية ودولار."""
import os, csv, io
from datetime import time
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (Application, CommandHandler, MessageHandler, CallbackQueryHandler,
                          ConversationHandler, ContextTypes, filters)
from core import DB, report, parse_quick, missed_reports, fetch_street_rate, EXPENSE_CATS, INCOME_CATS, fmt_syp, fmt_usd, TZ, now

db = DB(os.getenv("DB_PATH", "finance.db"))
ALLOWED = {int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip()}
NAMES = {}  # user_id -> الاسم المعروض، من متغير NAMES=123:وائل,456:زوجتي
for part in os.getenv("NAMES", "").split(","):
    if ":" in part:
        k, v = part.split(":", 1); NAMES[int(k)] = v

MENU = ReplyKeyboardMarkup(
    [["➕ دخل", "➖ مصروف"],
     ["📊 تقرير اليوم", "📅 تقرير الأسبوع", "🗓 تقرير الشهر"],
     ["💱 سعر الصرف", "🎯 الميزانية", "↩️ تراجع"],
     ["🧾 الحركات", "📤 تصدير Excel", "❓ مساعدة"]], resize_keyboard=True)
AMOUNT, CURRENCY, CATEGORY, NOTE = range(4)

def allowed(update):
    return not ALLOWED or update.effective_user.id in ALLOWED
def person(update):
    u = update.effective_user
    return NAMES.get(u.id, u.first_name or "؟")
async def guard(update):
    if allowed(update): return True
    await update.effective_message.reply_text("🔒 هالبوت خاص بالعائلة بس.")
    return False

async def start(update, ctx):
    if not await guard(update): return
    await update.message.reply_text(
        f"أهلاً {person(update)} 👋\nأنا دفتر مصاريف العائلة 💰\n"
        "سجّل كل ليرة بتدخل وبتخرج، وأنا بحسب وببعت تقارير يومية وأسبوعية وشهرية.\n\n"
        "✍️ إدخال سريع: اكتب «مصروف 500 أكل خبز» أو «دخل 100 دولار راتب»\n"
        "أو استخدم الأزرار تحت 👇", reply_markup=MENU)

async def help_cmd(update, ctx):
    if not await guard(update): return
    await update.message.reply_text(
        "❓ كيف بستخدم البوت؟\n\n"
        "• أزرار ➕ دخل / ➖ مصروف: خطوة خطوة (مبلغ ← عملة ← تصنيف ← ملاحظة)\n"
        "• إدخال سريع برسالة وحدة: «صرفت 200 مواصلات» / «قبضت 300 دولار»\n"
        "• 💱 سعر الصرف: حدّث سعر الدولار، وكل التقارير بتحوّل تلقائياً\n"
        "• 🎯 الميزانية: حدّد ميزانية الشهر وبنبّهك عند 80%\n"
        "• 🧾 الحركات: آخر 10 حركات، فيك تعدّل مبلغ أي وحدة أو تحذفها (مكررة/بالغلط)\n"
        "• ↩️ تراجع: بيحذف آخر حركة سجلتها إنت\n"
        "• التقارير التلقائية: كل يوم 9 المسا، وكل جمعة، وأول كل شهر — بتوصلك إنت وزوجتك 📬",
        reply_markup=MENU)

# ---------- تدفق الإدخال بالأزرار ----------
async def begin_add(update, ctx, kind):
    if not await guard(update): return ConversationHandler.END
    ctx.user_data["tx"] = {"kind": kind}
    await update.message.reply_text("💵 قديش المبلغ؟ (اكتب الرقم بس، مثال: 500 أو 100)")
    return AMOUNT
async def got_amount(update, ctx):
    try:
        amount = float(update.message.text.replace(",", "").replace("٬", ""))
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
    rows = [[InlineKeyboardButton(c, callback_data=f"cat:{c}")] for c in cats]
    await q.edit_message_text("شو التصنيف؟", reply_markup=InlineKeyboardMarkup(rows))
    return CATEGORY
async def got_category(update, ctx):
    q = update.callback_query; await q.answer()
    ctx.user_data["tx"]["category"] = q.data.split(":", 1)[1]
    await q.edit_message_text("📝 ملاحظة؟ اكتبها، أو ابعت «-» لتخطيها")
    return NOTE
async def got_note(update, ctx):
    tx = ctx.user_data.pop("tx")
    note = "" if update.message.text.strip() == "-" else update.message.text.strip()
    await save_and_confirm(update, ctx, tx["kind"], tx["amount"], tx["currency"], tx["category"], note)
    return ConversationHandler.END
async def cancel(update, ctx):
    ctx.user_data.pop("tx", None)
    await update.message.reply_text("انلغت العملية 👍", reply_markup=MENU)
    return ConversationHandler.END

async def save_and_confirm(update, ctx, kind, amount, currency, category, note):
    db.add(kind, amount, currency, category, note, person(update), update.effective_user.id)
    rate = db.rate
    conv = fmt_usd(amount / rate) if currency == "SYP" else fmt_syp(amount * rate)
    shown = fmt_syp(amount) if currency == "SYP" else fmt_usd(amount)
    icon = "🟢 دخل" if kind == "income" else "🔴 مصروف"
    await update.effective_message.reply_text(
        f"✅ تسجّل {icon}: {shown} (≈ {conv})\n{category}" + (f" — {note}" if note else "") +
        f"\n👤 سجّلها: {person(update)}", reply_markup=MENU)
    # تنبيه للطرف التاني
    for uid in ALLOWED:
        if uid != update.effective_user.id:
            try:
                await ctx.bot.send_message(uid, f"🔔 {person(update)} سجّل {icon}: {shown} {category}" + (f" — {note}" if note else ""))
            except Exception: pass
    # تنبيه الميزانية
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
    await update.message.reply_text(report(db, kind), reply_markup=MENU)
async def rate_cmd(update, ctx):
    if not await guard(update): return
    if ctx.args and ctx.args[0].lower() == "auto":
        db.set_setting("usd_rate_auto", "1")
        await update_rate_job(ctx)
        await update.message.reply_text(f"🔄 التحديث التلقائي شغال. سعر السوق هلأ: {db.rate:,.2f} ل.س جديدة/$", reply_markup=MENU)
        return
    if ctx.args:
        try:
            db.set_setting("usd_rate", float(ctx.args[0].replace(",", "")))
            db.set_setting("usd_rate_auto", "0")
            await update.message.reply_text(f"✅ صار سعر الصرف: {db.rate:,.0f} ل.س/$ (يدوي — للتحديث التلقائي: /rate auto)", reply_markup=MENU)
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
        await update.message.reply_text("✅ ما في حركات بالليرة القديمة، كلو مضبوط عالجديدة.", reply_markup=MENU)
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
        await q.edit_message_text(f"✅ تحوّلت {n} حركة لليرة الجديدة. جرّب 📊 تقرير اليوم لتشوف الأرقام مضبوطة.")
    else:
        await q.edit_message_text("تمام، ما غيّرت شي 👍")
async def budget_cmd(update, ctx):
    if not await guard(update): return
    if ctx.args:
        try:
            budget = float(ctx.args[0].replace(",", ""))
            assert budget > 0
            db.set_setting("monthly_budget", budget)
            await update.message.reply_text(
                f"🎯 ميزانية الشهر: {fmt_syp(budget)} جديدة (≈ {fmt_usd(budget / db.rate)})",
                reply_markup=MENU)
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
        await update.message.reply_text(f"↩️ انحذفت آخر حركة: {'دخل' if kind=='income' else 'مصروف'} {shown} {category}", reply_markup=MENU)
    else:
        await update.message.reply_text("ما في حركات إلك لأتراجع عنها 🤷", reply_markup=MENU)
def tx_line(r):
    shown = fmt_syp(r["amount"]) if r["currency"] == "SYP" else fmt_usd(r["amount"])
    icon = "🟢" if r["kind"] == "income" else "🔴"
    return f"{icon} {shown} {r['category']}" + (f" — {r['note']}" if r["note"] else "") + f" ({r['person']}، {r['created_at'][5:16].replace('T',' ')})"
async def list_cmd(update, ctx):
    if not await guard(update): return
    rows = db.recent(10)
    if not rows:
        await update.message.reply_text("ما في حركات مسجلة بعد 🤷", reply_markup=MENU); return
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
        await q.edit_message_text("هالحركة ما عادت موجودة 🤷"); return
    if action == "txdel":
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ إي، احذف", callback_data=f"txdelok:{tx_id}"),
                                    InlineKeyboardButton("❌ لأ", callback_data="txcancel:0")]])
        await q.edit_message_text(f"متأكد بدك تحذف هالحركة؟\n{tx_line(tx)}", reply_markup=kb)
    elif action == "txdelok":
        gone = db.delete_tx(tx_id)
        await q.edit_message_text(f"🗑 انحذفت: {tx_line(gone)}" if gone else "هالحركة ما عادت موجودة 🤷")
        for uid in ALLOWED:
            if uid != update.effective_user.id and gone:
                try: await ctx.bot.send_message(uid, f"🗑 {person(update)} حذف حركة: {tx_line(gone)}")
                except Exception: pass
    elif action == "txedit":
        ctx.user_data["edit_tx"] = tx_id
        await q.edit_message_text(f"✏️ اكتب المبلغ الصحيح لهالحركة (نفس العملة):\n{tx_line(tx)}\nأو ابعت «إلغاء»")
    else:
        await q.edit_message_text("تمام، ما غيّرت شي 👍")
async def edit_amount_text(update, ctx):
    """إذا في تعديل مبلغ معلّق، الرسالة الجاية هي المبلغ الجديد."""
    tx_id = ctx.user_data.get("edit_tx")
    if not tx_id: return False
    text = update.message.text.strip()
    if text in ("إلغاء", "الغاء", "-"):
        ctx.user_data.pop("edit_tx", None)
        await update.message.reply_text("انلغى التعديل 👍", reply_markup=MENU); return True
    try:
        amount = float(text.replace(",", "").replace("٬", ""))
        assert amount > 0
    except Exception:
        await update.message.reply_text("⚠️ اكتب رقم صحيح للمبلغ، أو «إلغاء»"); return True
    ctx.user_data.pop("edit_tx", None)
    old = db.get_tx(tx_id)
    new = db.update_amount(tx_id, amount)
    if new:
        await update.message.reply_text(f"✏️ تعدّلت الحركة:\nقبل: {tx_line(old)}\nبعد: {tx_line(new)}", reply_markup=MENU)
        for uid in ALLOWED:
            if uid != update.effective_user.id:
                try: await ctx.bot.send_message(uid, f"✏️ {person(update)} عدّل حركة: {tx_line(new)}")
                except Exception: pass
    else:
        await update.message.reply_text("هالحركة ما عادت موجودة 🤷", reply_markup=MENU)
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
                    r["amount"], r["currency"], round(syp), r["category"], r["note"], r["person"]])
    data = ("﻿" + buf.getvalue()).encode("utf-8")
    await update.message.reply_document(io.BytesIO(data), filename=f"مصاريف-{now():%Y-%m}.csv",
                                        caption="📤 حركات هالشهر (بيفتح بـ Excel)")

async def quick_text(update, ctx):
    if not await guard(update): return
    if await edit_amount_text(update, ctx): return
    parsed = parse_quick(update.message.text)
    if parsed:
        kind, amount, currency, category, note = parsed
        await save_and_confirm(update, ctx, kind, amount, currency, category, note)
    else:
        await update.message.reply_text("🤔 ما فهمت عليك. جرّب: «مصروف 500 أكل» أو استخدم الأزرار 👇", reply_markup=MENU)

# ---------- التقارير التلقائية ----------
TITLES = {"day": "🌙 تقرير اليوم", "week": "📅 تقرير الأسبوع", "month": "🗓 تقرير الشهر الماضي"}
async def send_report(ctx, kind, title=None, ref=None, marker=None):
    text = f"{title or TITLES[kind]}\n\n" + report(db, kind, ref)
    sent = 0
    for uid in ALLOWED:
        try:
            await ctx.bot.send_message(uid, text); sent += 1
        except Exception: pass
    if marker and (sent or not ALLOWED):
        db.set_setting(f"last_{kind}_report", marker)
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

def main():
    app = Application.builder().token(os.environ["BOT_TOKEN"]).build()
    conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ دخل$"), lambda u, c: begin_add(u, c, "income")),
                      MessageHandler(filters.Regex("^➖ مصروف$"), lambda u, c: begin_add(u, c, "expense"))],
        states={AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_amount)],
                CURRENCY: [CallbackQueryHandler(got_currency, pattern="^cur:")],
                CATEGORY: [CallbackQueryHandler(got_category, pattern="^cat:")],
                NOTE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_note)]},
        fallbacks=[CommandHandler("cancel", cancel)])
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rate", rate_cmd))
    app.add_handler(CommandHandler("fix_old", fix_old_cmd))
    app.add_handler(CommandHandler("migrate_db", migrate_db_cmd))
    app.add_handler(CallbackQueryHandler(fix_old_cb, pattern="^fixold:"))
    app.add_handler(CommandHandler("budget", budget_cmd))
    app.add_handler(CommandHandler("undo", undo_cmd))
    app.add_handler(CommandHandler("list", list_cmd))
    app.add_handler(CallbackQueryHandler(tx_cb, pattern="^tx(edit|del|delok|cancel):"))
    app.add_handler(CommandHandler("export", export_cmd))
    app.add_handler(conv)
    app.add_handler(MessageHandler(filters.Regex("^📊 تقرير اليوم$"), lambda u, c: report_cmd(u, c, "day")))
    app.add_handler(MessageHandler(filters.Regex("^📅 تقرير الأسبوع$"), lambda u, c: report_cmd(u, c, "week")))
    app.add_handler(MessageHandler(filters.Regex("^🗓 تقرير الشهر$"), lambda u, c: report_cmd(u, c, "month")))
    app.add_handler(MessageHandler(filters.Regex("^💱 سعر الصرف$"), rate_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🎯 الميزانية$"), budget_cmd))
    app.add_handler(MessageHandler(filters.Regex("^↩️ تراجع$"), undo_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🧾 الحركات$"), list_cmd))
    app.add_handler(MessageHandler(filters.Regex("^📤 تصدير Excel$"), export_cmd))
    app.add_handler(MessageHandler(filters.Regex("^❓ مساعدة$"), help_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, quick_text))
    jq = app.job_queue
    jq.run_daily(daily_job, time=time(21, 0, tzinfo=TZ))
    jq.run_daily(weekly_job, time=time(21, 5, tzinfo=TZ), days=(4,))  # الجمعة
    jq.run_daily(monthly_job, time=time(9, 0, tzinfo=TZ))
    jq.run_daily(update_rate_job, time=time(8, 0, tzinfo=TZ))
    jq.run_once(update_rate_job, when=3)
    jq.run_once(catch_up_reports, when=5)
    # على Render المجاني: Web Service + webhook (بينام عند الخمول وبيصحى على أول رسالة)
    # محلياً: polling
    external = os.getenv("RENDER_EXTERNAL_URL", "")
    port = int(os.getenv("PORT", "0") or 0)
    if external and port:
        print("💰 بوت مصاريف العائلة شغال (webhook)...")
        app.run_webhook(listen="0.0.0.0", port=port, url_path=os.environ["BOT_TOKEN"],
                        webhook_url=f"{external}/{os.environ['BOT_TOKEN']}")
    else:
        print("💰 بوت مصاريف العائلة شغال (polling)...")
        app.run_polling()

if __name__ == "__main__":
    main()

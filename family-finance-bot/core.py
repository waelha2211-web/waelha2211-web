"""قلب بوت مصاريف العائلة: قاعدة البيانات والحسابات والتقارير (بدون تيليغرام)."""
import os, re, sqlite3
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Damascus")
EXPENSE_CATS = ["🍞 أكل وشرب","🚌 مواصلات","🧾 فواتير","🏥 صحة","🎓 تعليم","🛒 تسوق","🏠 بيت","🎁 هدايا","✨ أخرى"]
INCOME_CATS  = ["💼 راتب","🛠 عمل إضافي","🎁 هدية","💱 تصريف","✨ أخرى"]

def now(): return datetime.now(TZ)

def next_due_date(freq, day, from_date):
    """أقرب استحقاق من from_date (شاملاً) أو بعده.
    monthly: day = يوم الشهر 1-28. weekly: day = يوم الأسبوع (الاثنين=0 ... الأحد=6)."""
    if freq == "weekly":
        delta = (day - from_date.weekday()) % 7
        return from_date + timedelta(days=delta)
    day = max(1, min(28, day))
    cand = from_date.replace(day=day)
    if cand >= from_date:
        return cand
    y, m = (from_date.year + 1, 1) if from_date.month == 12 else (from_date.year, from_date.month + 1)
    return date(y, m, day)

class DB:
    """SQLite محلياً، وPostgres (Neon) عند وجود DATABASE_URL."""
    def __init__(self, path="finance.db", url=None):
        self.url = os.getenv("DATABASE_URL","") if url is None else url
        if self.url.startswith("sqlite:///"):
            path = self.url[len("sqlite:///"):]; self.url = ""
        self.pg = self.url.startswith(("postgres://","postgresql://"))
        if self.pg:
            self.conn = self._connect_pg()
        else:
            self.conn = sqlite3.connect(path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
        self._init()
    def _connect_pg(self):
        import psycopg
        # مهلة اتصال وkeepalive: Neon بيقفل الاتصالات الخاملة، وبدون هاد
        # أول حفظ بعد خمول بيوقع بصمت وبيضيع تسجيل الحركة.
        return psycopg.connect(self.url, autocommit=True, connect_timeout=10,
                               keepalives=1, keepalives_idle=30,
                               keepalives_interval=10, keepalives_count=3)
    def _q(self, sql):
        return sql.replace("?","%s") if self.pg else sql
    def execute(self, sql, args=()):
        try:
            cur = self.conn.cursor()
            cur.execute(self._q(sql), args)
            return cur
        except Exception as e:
            if not self.pg:
                raise
            import psycopg
            if not isinstance(e, (psycopg.OperationalError, psycopg.InterfaceError)):
                raise
            # الاتصال مات (خمول/Neon): منعيد الاتصال ومنعيد المحاولة مرة وحدة.
            print("⚠️ انقطع اتصال قاعدة البيانات، عم عيد الاتصال والمحاولة")
            try: self.conn.close()
            except Exception: pass
            self.conn = self._connect_pg()
            cur = self.conn.cursor()
            cur.execute(self._q(sql), args)
            return cur
    def _init(self):
        idcol = "SERIAL PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        self.execute(f"""CREATE TABLE IF NOT EXISTS transactions(
            id {idcol}, kind TEXT, amount REAL, currency TEXT, category TEXT,
            note TEXT, person TEXT, user_id BIGINT, rate REAL, created_at TEXT)""")
        self.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        # أيقونة الادخار صارت 🪙 بدل 🐷 بطلب وائل: حدّث تصنيف الحركات القديمة
        self.execute("UPDATE transactions SET category='🪙 ادخار' WHERE category='🐷 ادخار'")
        # منع تكرار تحديثات تيليغرام: كل update_id يُحجز مرة وحدة قبل تنفيذ
        # أثره، حتى لو أعادت الواجهة أو تيليغرام تسليم التحديث نفسه ما
        # تتسجل حركة مالية مرتين.
        self.execute("""CREATE TABLE IF NOT EXISTS processed_updates(
            update_id BIGINT PRIMARY KEY, processed_at TEXT)""")
        self.execute(f"""CREATE TABLE IF NOT EXISTS wallet(
            id {idcol}, kind TEXT, amount REAL, category TEXT,
            note TEXT, by_person TEXT, user_id BIGINT, created_at TEXT, tx_id BIGINT)""")
        # قواعد موجودة من قبل ربط المحفظة بحركة العائلة: أضف العمود إن غاب
        if self.pg:
            self.execute("ALTER TABLE wallet ADD COLUMN IF NOT EXISTS tx_id BIGINT")
        else:
            cols = [r[1] for r in self.execute("PRAGMA table_info(wallet)").fetchall()]
            if "tx_id" not in cols:
                self.execute("ALTER TABLE wallet ADD COLUMN tx_id BIGINT")
        if not self.pg: self.conn.commit()
    def claim_update(self, update_id):
        """يحجز update_id قبل معالجته. True أول مرة، وFalse إذا كان مكرراً.

        الحجز نفسه هو الفحص: إدخال ذرّي بمفتاح أساسي، فتسليمان متزامنان
        لنفس التحديث واحد منهما بس بيكسب. السجلات الأقدم من 30 يوماً
        تُنظَّف، لأن تيليغرام ممكن يختار معرّفات عشوائية بعد خمول طويل.
        """
        cutoff = (now() - timedelta(days=30)).isoformat()
        self.execute("DELETE FROM processed_updates WHERE processed_at<?", (cutoff,))
        if self.pg:
            cur = self.execute(
                "INSERT INTO processed_updates(update_id,processed_at) VALUES(?,?) "
                "ON CONFLICT(update_id) DO NOTHING RETURNING update_id",
                (update_id, now().isoformat()))
            return cur.fetchone() is not None
        cur = self.execute(
            "INSERT OR IGNORE INTO processed_updates(update_id,processed_at) VALUES(?,?)",
            (update_id, now().isoformat()))
        self.conn.commit()
        return cur.rowcount == 1
    def migrate_to(self, new_url):
        """ينسخ كل الحركات والإعدادات لقاعدة جديدة فارغة. يرفض إذا الوجهة فيها حركات."""
        dst = DB(url=new_url)
        n_dst = dst.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        if n_dst:
            raise ValueError(f"destination already has {n_dst} transactions")
        rows = self.execute("SELECT kind,amount,currency,category,note,person,user_id,rate,created_at FROM transactions ORDER BY id").fetchall()
        for r in rows:
            dst.execute("INSERT INTO transactions(kind,amount,currency,category,note,person,user_id,rate,created_at) VALUES(?,?,?,?,?,?,?,?,?)", tuple(r))
        settings = self.execute("SELECT key,value FROM settings").fetchall()
        for k, v in settings:
            dst.set_setting(k, v)
        if not dst.pg: dst.conn.commit()
        check = dst.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        return {"transactions": len(rows), "settings": len(settings), "verified": check}
    # ---- محفظة مصروف البنت (بالليرة الجديدة، منفصلة عن حسابات العائلة) ----
    def wallet_add(self, kind, amount, category, note, by_person, user_id, tx_id=None):
        sql = ("INSERT INTO wallet(kind,amount,category,note,by_person,user_id,created_at,tx_id) "
               "VALUES(?,?,?,?,?,?,?,?)")
        args = (kind, amount, category, note, by_person, user_id, now().isoformat(), tx_id)
        if self.pg:
            cur = self.execute(sql + " RETURNING id", args)
            return cur.fetchone()[0]
        cur = self.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid
    def wallet_get(self, wallet_id):
        cur = self.execute("SELECT * FROM wallet WHERE id=?", (wallet_id,))
        row = cur.fetchone()
        if not row: return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row)) if self.pg else dict(row)
    def _legacy_topup_tx(self, w):
        """شحن محفظة قديم بلا tx_id: طابق حركة مصروف العائلة بنفس المبلغ والمستخدم."""
        cur = self.execute(
            "SELECT id FROM transactions WHERE kind='expense' AND currency='SYP' "
            "AND category LIKE '👧 مصروف%' AND amount=? AND user_id=? ORDER BY id DESC LIMIT 1",
            (w["amount"], w["user_id"]))
        row = cur.fetchone()
        return row[0] if row else None
    def wallet_delete(self, wallet_id):
        """يحذف حركة محفظة، وإذا كانت شحناً يحذف معها مصروف العائلة المرتبط بها."""
        w = self.wallet_get(wallet_id)
        if not w: return None
        self.execute("DELETE FROM wallet WHERE id=?", (wallet_id,))
        if w["kind"] == "credit":
            tx_id = w.get("tx_id") or self._legacy_topup_tx(w)
            if tx_id:
                self.execute("DELETE FROM transactions WHERE id=?", (tx_id,))
        if not self.pg: self.conn.commit()
        return w
    def wallet_balance(self):
        cur = self.execute("SELECT COALESCE(SUM(CASE WHEN kind='credit' THEN amount ELSE -amount END),0) FROM wallet")
        return cur.fetchone()[0]
    def wallet_recent(self, n=10):
        cur = self.execute("SELECT * FROM wallet ORDER BY id DESC LIMIT ?", (n,))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) if self.pg else dict(r) for r in cur.fetchall()]
    def wallet_spent_between(self, start, end):
        cur = self.execute("SELECT COALESCE(SUM(amount),0) FROM wallet WHERE kind='debit' AND created_at>=? AND created_at<?",
                           (start.isoformat(), end.isoformat()))
        return cur.fetchone()[0]
    def wallet_delete_last(self, user_id):
        cur = self.execute("SELECT * FROM wallet WHERE user_id=? AND kind='debit' ORDER BY id DESC LIMIT 1", (user_id,))
        row = cur.fetchone()
        if not row: return None
        cols = [d[0] for d in cur.description]
        r = dict(zip(cols, row)) if self.pg else dict(row)
        self.execute("DELETE FROM wallet WHERE id=?", (r["id"],))
        if not self.pg: self.conn.commit()
        return r
    # ---- مصاريف/دخل متكرر مع تنبيه استحقاق ----
    def _init_recurring(self):
        idcol = "SERIAL PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        self.execute(f"""CREATE TABLE IF NOT EXISTS recurring(
            id {idcol}, name TEXT, kind TEXT, amount REAL, currency TEXT, category TEXT,
            freq TEXT, day INTEGER, next_due TEXT, last_notified TEXT)""")
        if not self.pg: self.conn.commit()
    def recurring_add(self, name, kind, amount, currency, category, freq, day):
        self._init_recurring()
        nd = next_due_date(freq, day, now().date())
        self.execute("INSERT INTO recurring(name,kind,amount,currency,category,freq,day,next_due,last_notified) VALUES(?,?,?,?,?,?,?,?,?)",
                     (name, kind, amount, currency, category, freq, day, nd.isoformat(), ""))
        if not self.pg: self.conn.commit()
        return nd
    def recurring_list(self):
        self._init_recurring()
        cur = self.execute("SELECT * FROM recurring ORDER BY next_due")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) if self.pg else dict(r) for r in cur.fetchall()]
    def recurring_get(self, rid):
        self._init_recurring()
        cur = self.execute("SELECT * FROM recurring WHERE id=?", (rid,))
        row = cur.fetchone()
        if not row: return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row)) if self.pg else dict(row)
    def recurring_delete(self, rid):
        self._init_recurring()
        r = self.recurring_get(rid)
        if r:
            self.execute("DELETE FROM recurring WHERE id=?", (rid,))
            if not self.pg: self.conn.commit()
        return r
    def recurring_advance(self, rid):
        """بعد التسجيل أو التخطي: الاستحقاق الجاي."""
        r = self.recurring_get(rid)
        if not r: return None
        from datetime import date as _date
        cur_due = _date.fromisoformat(r["next_due"])
        nd = next_due_date(r["freq"], r["day"], cur_due + timedelta(days=1))
        self.execute("UPDATE recurring SET next_due=?, last_notified='' WHERE id=?", (nd.isoformat(), rid))
        if not self.pg: self.conn.commit()
        return nd
    def recurring_due_soon(self, within_days=2):
        """اللي استحقاقها اليوم أو خلال يومين أو فات وما تنبّهنا عنها لهالاستحقاق."""
        today = now().date()
        out = []
        for r in self.recurring_list():
            from datetime import date as _date
            due = _date.fromisoformat(r["next_due"])
            if due <= today + timedelta(days=within_days) and r["last_notified"] != r["next_due"]:
                out.append(r)
        return out
    def recurring_mark_notified(self, rid):
        r = self.recurring_get(rid)
        if r:
            self.execute("UPDATE recurring SET last_notified=? WHERE id=?", (r["next_due"], rid))
            if not self.pg: self.conn.commit()
    # ---- أهداف ادخار (حصالة) ----
    def _init_goals(self):
        idcol = "SERIAL PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        self.execute(f"""CREATE TABLE IF NOT EXISTS goals(
            id {idcol}, name TEXT, target REAL, saved REAL DEFAULT 0, created_at TEXT)""")
        if not self.pg: self.conn.commit()
    def goal_add(self, name, target):
        self._init_goals()
        self.execute("INSERT INTO goals(name,target,saved,created_at) VALUES(?,?,0,?)", (name, target, now().isoformat()))
        if not self.pg: self.conn.commit()
    def goals_list(self):
        self._init_goals()
        cur = self.execute("SELECT * FROM goals ORDER BY id")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) if self.pg else dict(r) for r in cur.fetchall()]
    def goal_get(self, gid):
        self._init_goals()
        cur = self.execute("SELECT * FROM goals WHERE id=?", (gid,))
        row = cur.fetchone()
        if not row: return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row)) if self.pg else dict(row)
    def goal_deposit(self, gid, amount):
        g = self.goal_get(gid)
        if not g: return None
        self.execute("UPDATE goals SET saved=saved+? WHERE id=?", (amount, gid))
        if not self.pg: self.conn.commit()
        return self.goal_get(gid)
    def goal_delete(self, gid):
        g = self.goal_get(gid)
        if g:
            self.execute("DELETE FROM goals WHERE id=?", (gid,))
            if not self.pg: self.conn.commit()
        return g
    def get_setting(self, key, default=None):
        cur = self.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = cur.fetchone()
        return (row[0] if self.pg else row["value"]) if row else default
    def set_setting(self, key, value):
        if self.pg:
            self.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(key,str(value)))
        else:
            self.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(key,str(value)))
            self.conn.commit()
    @property
    def rate(self):  # كم ليرة مقابل الدولار
        return float(self.get_setting("usd_rate", "158"))
    def add(self, kind, amount, currency, category, note, person, user_id):
        sql = ("INSERT INTO transactions(kind,amount,currency,category,note,person,user_id,rate,created_at) "
               "VALUES(?,?,?,?,?,?,?,?,?)")
        args = (kind, amount, currency, category, note, person, user_id, self.rate, now().isoformat())
        if self.pg:
            cur = self.execute(sql + " RETURNING id", args)
            return cur.fetchone()[0]
        cur = self.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid
    def old_scale_count(self):
        cur = self.execute("SELECT COUNT(*) FROM transactions WHERE rate > 1000")
        return cur.fetchone()[0]
    def convert_old_to_new(self):
        """حركات سُجّلت بالليرة القديمة (سعرها فوق 1000): المبلغ بالليرة والسعر ÷100.
        حركات الدولار مبلغها ثابت وسعرها بس بيتحوّل. ترجع عدد الحركات المعدّلة."""
        n = self.old_scale_count()
        if not n: return 0
        self.execute("UPDATE transactions SET amount = amount/100 WHERE rate > 1000 AND currency='SYP'")
        self.execute("UPDATE transactions SET rate = rate/100 WHERE rate > 1000")
        budget = float(self.get_setting("monthly_budget", "0") or 0)
        if budget > 5000:
            self.set_setting("monthly_budget", budget/100)
        if not self.pg: self.conn.commit()
        return n
    def delete_last(self, user_id):
        cur = self.execute("SELECT id,kind,amount,currency,category FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 1",(user_id,))
        row = cur.fetchone()
        if not row: return None
        vals = list(row) if self.pg else [row[k] for k in ("id","kind","amount","currency","category")]
        self.delete_tx(vals[0])  # حتى ينسحب شحن المحفظة المرتبط إن وُجد
        return vals
    def recent(self, limit=10):
        cur = self.execute("SELECT id,kind,amount,currency,category,note,person,created_at FROM transactions ORDER BY id DESC LIMIT ?", (limit,))
        cols = ["id","kind","amount","currency","category","note","person","created_at"]
        return [dict(zip(cols, r)) if self.pg else {c: r[c] for c in cols} for r in cur.fetchall()]
    def get_tx(self, tx_id):
        cur = self.execute("SELECT id,kind,amount,currency,category,note,person,user_id,created_at FROM transactions WHERE id=?", (tx_id,))
        r = cur.fetchone()
        if not r: return None
        cols = ["id","kind","amount","currency","category","note","person","user_id","created_at"]
        return dict(zip(cols, r)) if self.pg else {c: r[c] for c in cols}
    def _wallet_credit_for_tx(self, tx):
        """شحن المحفظة المرتبط بحركة عائلة، أو المطابق لها إن كان قديماً بلا ربط."""
        cur = self.execute("SELECT id FROM wallet WHERE kind='credit' AND tx_id=? LIMIT 1", (tx["id"],))
        row = cur.fetchone()
        if row: return row[0]
        if tx["category"].startswith("👧 مصروف"):
            cur = self.execute(
                "SELECT id FROM wallet WHERE kind='credit' AND tx_id IS NULL AND amount=? AND user_id=? "
                "ORDER BY id DESC LIMIT 1", (tx["amount"], tx["user_id"]))
            row = cur.fetchone()
            return row[0] if row else None
        return None
    def delete_tx(self, tx_id):
        tx = self.get_tx(tx_id)
        if not tx: return None
        wid = self._wallet_credit_for_tx(tx)
        if wid:
            self.execute("DELETE FROM wallet WHERE id=?", (wid,))
        self.execute("DELETE FROM transactions WHERE id=?", (tx_id,))
        if not self.pg: self.conn.commit()
        return tx
    def update_amount(self, tx_id, amount):
        tx = self.get_tx(tx_id)
        if not tx: return None
        wid = self._wallet_credit_for_tx(tx)
        self.execute("UPDATE transactions SET amount=? WHERE id=?", (amount, tx_id))
        if wid:
            self.execute("UPDATE wallet SET amount=? WHERE id=?", (amount, wid))
        if not self.pg: self.conn.commit()
        return self.get_tx(tx_id)
    def rows_between(self, start, end):
        cur = self.execute("SELECT kind,amount,currency,category,note,person,rate,created_at FROM transactions WHERE created_at>=? AND created_at<? ORDER BY created_at",
                           (start.isoformat(), end.isoformat()))
        cols = ["kind","amount","currency","category","note","person","rate","created_at"]
        return [dict(zip(cols, r)) if self.pg else {c: r[c] for c in cols} for r in cur.fetchall()]

def to_syp(amount, currency, rate):
    return amount * rate if currency == "USD" else amount

def fmt_syp(v): return f"{v:,.0f} ل.س"
def fmt_usd(v): return f"${v:,.2f}"

def period_bounds(kind, ref=None):
    ref = ref or now()
    if not isinstance(ref, datetime):
        ref = datetime.combine(ref, datetime.min.time(), TZ)
    if kind == "day":
        s = ref.replace(hour=0,minute=0,second=0,microsecond=0); return s, s+timedelta(days=1), "اليوم"
    if kind == "week":  # الأسبوع يبدأ الجمعة
        s = ref.replace(hour=0,minute=0,second=0,microsecond=0)
        s -= timedelta(days=(s.weekday()-4) % 7)
        return s, s+timedelta(days=7), "هالأسبوع"
    s = ref.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    e = (s+timedelta(days=32)).replace(day=1)
    return s, e, "هالشهر"

def report(db, kind, ref=None):
    s, e, label = period_bounds(kind, ref)
    rows = db.rows_between(s, e)
    rate = db.rate
    inc = sum(to_syp(r["amount"], r["currency"], r["rate"]) for r in rows if r["kind"]=="income")
    exp = sum(to_syp(r["amount"], r["currency"], r["rate"]) for r in rows if r["kind"]=="expense")
    net = inc - exp
    lines = [f"📊 تقرير {label}  ({s.date()} ← {(e-timedelta(days=1)).date()})",
             f"💵 سعر الصرف المعتمد: {rate:,.0f} ل.س/$", ""]
    if not rows:
        lines.append("ما في حركات مسجلة بهالفترة بعد 🌱")
        return "\n".join(lines)
    lines += [f"🟢 الدخل: {fmt_syp(inc)}  ({fmt_usd(inc/rate)})",
              f"🔴 المصروف: {fmt_syp(exp)}  ({fmt_usd(exp/rate)})",
              f"{'✅' if net>=0 else '⚠️'} الصافي: {fmt_syp(net)}  ({fmt_usd(net/rate)})"]
    # حسب التصنيف
    cats = {}
    for r in rows:
        if r["kind"]=="expense":
            cats[r["category"]] = cats.get(r["category"],0) + to_syp(r["amount"],r["currency"],r["rate"])
    if cats:
        lines += ["", "🧾 المصروف حسب التصنيف:"]
        for c,v in sorted(cats.items(), key=lambda x:-x[1]):
            pct = v/exp*100 if exp else 0
            bar = "█"*round(pct/10) + "░"*(10-round(pct/10))
            lines.append(f"{c}: {fmt_syp(v)} ({pct:.0f}%) {bar}")
    # حسب الشخص (الأسماء القديمة بالإنجليزي بتنعرض بالعربي وبتندمج)
    people = {}
    for r in rows:
        if r["kind"]=="expense":
            name = ar_name(r["person"])
            people[name] = people.get(name,0) + to_syp(r["amount"],r["currency"],r["rate"])
    if len(people) > 1:
        lines += ["", "👥 مين صرف:"]
        for p,v in sorted(people.items(), key=lambda x:-x[1]):
            lines.append(f"• {p}: {fmt_syp(v)}")
    # لمسات ذكية
    days = max(1, (min(e, now()) - s).days + (1 if kind!="day" else 0))
    if kind != "day" and exp:
        lines += ["", f"📅 معدل المصروف اليومي: {fmt_syp(exp/days)}"]
    if inc and exp:
        save_pct = net/inc*100
        lines.append(f"🪙 نسبة الادخار من الدخل: {save_pct:.0f}% " + ("ممتاز! 🌟" if save_pct>=20 else "منيح، فينا نحسّن 💪" if save_pct>=0 else "انتبه، المصروف أكبر من الدخل 🚨"))
    if kind == "month":
        # مقارنة ذكية مع الشهر الماضي
        prev_ref = s - timedelta(days=1)
        ps, pe, _ = period_bounds("month", prev_ref)
        prows = db.rows_between(ps, pe)
        pexp = sum(to_syp(r["amount"], r["currency"], r["rate"]) for r in prows if r["kind"]=="expense")
        if pexp:
            diff = (exp - pexp) / pexp * 100
            arrow = "⬆️" if diff > 0 else "⬇️" if diff < 0 else "➡️"
            lines += ["", f"🔍 مقارنة بالشهر الماضي: المصروف {fmt_syp(exp)} مقابل {fmt_syp(pexp)} ({arrow} {abs(diff):.0f}%)"]
            pcats = {}
            for r in prows:
                if r["kind"]=="expense":
                    pcats[r["category"]] = pcats.get(r["category"],0) + to_syp(r["amount"],r["currency"],r["rate"])
            changes = []
            for c in set(cats) | set(pcats):
                old, new = pcats.get(c,0), cats.get(c,0)
                if old and abs(new-old) >= 100:
                    changes.append((abs(new-old), c, old, new))
            for _, c, old, new in sorted(changes, reverse=True)[:3]:
                d = (new-old)/old*100
                lines.append(f"• {c}: {fmt_syp(old)} ← {fmt_syp(new)} ({'⬆️' if d>0 else '⬇️'} {abs(d):.0f}%)")
        big = max((r for r in rows if r["kind"]=="expense"),
                  key=lambda r: to_syp(r["amount"],r["currency"],r["rate"]), default=None)
        if big:
            lines.append(f"💸 أكبر مصروف هالشهر: {fmt_syp(to_syp(big['amount'],big['currency'],big['rate']))} {big['category']}" + (f" — {big['note']}" if big["note"] else ""))
    budget = float(db.get_setting("monthly_budget","0") or 0)
    if kind=="month" and budget:
        pct = exp/budget*100
        lines.append(f"🎯 ميزانية الشهر: {fmt_syp(exp)} من {fmt_syp(budget)} ({pct:.0f}%)" + (" 🚨 تجاوزنا الميزانية!" if pct>100 else " ⚠️ قربنا من الحد" if pct>=80 else " ✅ ضمن الحد"))
    return "\n".join(lines)

def missed_reports(current, last_sent):
    """تقارير فات موعدها لأن الخدمة المجانية كانت نائمة.

    last_sent: {"day": "2026-12-15", "week": "2026-12-18", "month": "2026-12"}
    ترجع [(kind, ref, marker)] — ref تاريخ داخل الفترة المطلوب تقريرها،
    وmarker ما يُحفظ بعد الإرسال لمنع التكرار. لا نرسل تقارير قديمة جداً.
    """
    from datetime import time as _time
    out = []
    # اليومي 21:00 — يُعوَّض حتى ظهر اليوم التالي
    due_day = current.date() if current.time() >= _time(21, 0) else current.date() - timedelta(days=1)
    if last_sent.get("day") != due_day.isoformat() and ("day" in last_sent or due_day == current.date()) and current < datetime.combine(due_day + timedelta(days=1), _time(12, 0), TZ):
        out.append(("day", datetime.combine(due_day, _time(12, 0), TZ), due_day.isoformat()))
    # الأسبوعي الجمعة 21:05 — يُعوَّض خلال يومين
    days_since_friday = (current.weekday() - 4) % 7
    friday = current.date() - timedelta(days=days_since_friday)
    if days_since_friday == 0 and current.time() < _time(21, 5):
        friday -= timedelta(days=7)
    if last_sent.get("week") != friday.isoformat() and ("week" in last_sent or friday == current.date()) and current < datetime.combine(friday + timedelta(days=2), _time(21, 5), TZ):
        out.append(("week", datetime.combine(friday, _time(12, 0), TZ), friday.isoformat()))
    # الشهري أول الشهر 09:00 عن الشهر الماضي — يُعوَّض خلال 3 أيام
    first = current.date().replace(day=1)
    if current.day == 1 and current.time() < _time(9, 0):
        first = (first - timedelta(days=1)).replace(day=1)
    prev_month_ref = first - timedelta(days=1)
    marker = f"{prev_month_ref.year:04d}-{prev_month_ref.month:02d}"
    if last_sent.get("month") != marker and ("month" in last_sent or first == current.date()) and current < datetime.combine(first + timedelta(days=3), _time(9, 0), TZ):
        out.append(("month", datetime.combine(prev_month_ref, _time(12, 0), TZ), marker))
    return out

NUM_WORDS = {"ألف":1000,"الف":1000,"مليون":1000000}
# خربطات تفريغ صوتي جرّبناها فعلياً: «مصروف» انسمت «مسروف» (2026-12-18)
MISHEARD = {"مسروف":"مصروف","مصروق":"مصروف","سرفت":"صرفت"}
def normalize_misheard(text):
    for wrong, right in MISHEARD.items():
        text = re.sub(r"(?<!\S)" + wrong + r"(?!\S)", right, text)
    return text
# أرقام منطوقة بالكلمات كما تُقال بسوريا: «مية وخمسين»، «ألف وخمسمية»
WORD_NUMBERS = {
    "واحد":1,"تنين":2,"اثنين":2,"اتنين":2,"تلاتة":3,"ثلاثة":3,"أربعة":4,"اربعة":4,
    "خمسة":5,"ستة":6,"سبعة":7,"تمانية":8,"ثمانية":8,"تسعة":9,"عشرة":10,
    "عشرين":20,"تلاتين":30,"ثلاثين":30,"أربعين":40,"اربعين":40,"خمسين":50,
    "ستين":60,"سبعين":70,"تمانين":80,"ثمانين":80,"تسعين":90,
    "مية":100,"ميا":100,"مئة":100,"مائه":100,"مائة":100,
    "ميتين":200,"مئتين":200,"مائتين":200,
    "تلاتمية":300,"ثلاثمئة":300,"ثلاثمائة":300,
    "أربعمية":400,"اربعمية":400,"أربعمئة":400,"أربعمائة":400,
    "خمسمية":500,"خمسمئة":500,"خمسمائة":500,
    "ستمية":600,"ستمئة":600,"ستمائة":600,
    "سبعمية":700,"سبعمئة":700,"سبعمائة":700,
    "تمانمية":800,"ثمانمئة":800,"ثمانمائة":800,
    "تسعمية":900,"تسعمئة":900,"تسعمائة":900,
    "ألف":1000,"الف":1000,"ألفين":2000,"الفين":2000,"مليون":1000000,
}
_MULTIPLIERS = {"ألف":1000,"الف":1000,"آلاف":1000,"الاف":1000,"مليون":1000000}
def _word_value(tokens):
    """قيمة سلسلة كلمات رقمية: جمع بسيط، و«ألف/مليون» يضرب ما قبله."""
    total, current = 0, 0
    for tok in tokens:
        if tok in _MULTIPLIERS:
            current = (current or 1) * _MULTIPLIERS[tok]
            total += current; current = 0
        else:
            current += WORD_NUMBERS[tok]
    return total + current
def extract_amount(text):
    """يستخرج أول مبلغ (رقمي أو بالكلمات) ويرجع (amount, start, end) أو None."""
    m = re.search(r"([\d][\d,]*(?:\.\d+)?)\s*(ألف|الف|مليون)?", text)
    if m:
        amount = float(m.group(1).replace(",", ""))
        if m.group(2):
            amount *= NUM_WORDS[m.group(2)]
        return amount, m.start(), m.end()
    tokens = [(t.group(0), t.start(), t.end()) for t in re.finditer(r"\S+", text)]
    i = 0
    while i < len(tokens):
        word = tokens[i][0].strip("،,.-")
        if word not in WORD_NUMBERS and word not in _MULTIPLIERS:
            i += 1; continue
        seq, j = [word], i
        while j + 1 < len(tokens):
            nxt = tokens[j + 1][0].strip("،,.-")
            if nxt == "و" and j + 2 < len(tokens):
                after = tokens[j + 2][0].strip("،,.-")
                if after in WORD_NUMBERS or after in _MULTIPLIERS:
                    seq.append(after); j += 2; continue
                break
            if nxt.startswith("و") and nxt[1:] in WORD_NUMBERS:
                seq.append(nxt[1:]); j += 1; continue
            if nxt in _MULTIPLIERS:  # «خمسة آلاف»
                seq.append(nxt); j += 1; continue
            break
        return float(_word_value(seq)), tokens[i][1], tokens[j][2]
    return None
def parse_quick(text):
    """إدخال سريع بالليرة الجديدة: «مصروف 500 أكل خبز» / «دخل 100 دولار راتب» / «صرفت 200 مواصلات»"""
    t = normalize_misheard(text.strip())
    kind = None
    for w in ("مصروف","صرفت","دفعت","اشتريت"):
        if t.startswith(w): kind="expense"; t=t[len(w):].strip(); break
    if not kind:
        for w in ("دخل","قبضت","استلمت","راتب"):
            if t.startswith(w): kind="income"; t=t[len(w):].strip(); break
    if not kind: return None
    found = extract_amount(t)
    if not found: return None
    amount, start, end = found
    currency = "USD" if ("دولار" in t or "$" in t) else "SYP"
    rest = (t[:start] + t[end:]).replace("دولار","").replace("$","")
    rest = rest.strip(" -،")
    cats = EXPENSE_CATS if kind=="expense" else INCOME_CATS
    category = next((c for c in cats if c.split(" ",1)[1].split(" ")[0] in rest), None) or guess_category(rest)
    note = rest
    return kind, amount, currency, category, note


def fetch_street_rate():
    """سعر السوق (الموازي) بالليرة الجديدة من SP Today: متوسط الشراء والمبيع.
    يرجع None عند أي فشل، فيبقى السعر السابق كما هو."""
    import urllib.request
    try:
        req = urllib.request.Request("https://sp-today.com/en/currency/us_dollar",
                                     headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        m = re.search(r"([0-9]+(?:\.[0-9]+)?) new SYP \([0-9,]+ old\) for buying and "
                      r"([0-9]+(?:\.[0-9]+)?) new SYP", html)
        if not m: return None
        buy, sell = float(m.group(1)), float(m.group(2))
        mid = (buy + sell) / 2
        return mid if 50 < mid < 1000 and sell >= buy else None
    except Exception:
        return None


AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
CAT_KEYWORDS = [
    ("🚌 مواصلات", ["مواصلات", "بنزين", "تكسي", "تاكسي", "باص", "سرفيس", "محروقات", "مازوت", "غاز"]),
    ("🍞 أكل وشرب", ["أكل", "اكل", "خبز", "مطعم", "قهوة", "شاي", "حلويات", "خضار", "فواكه", "فاكهة", "خضرة", "فطور", "غدا", "عشا"]),
    ("🧾 فواتير", ["فاتورة", "فواتير", "كهربا", "كهرباء", "مياه", "نت", "انترنت", "إنترنت", "اشتراك", "هاتف", "موبايل"]),
    ("🏥 صحة", ["دوا", "دواء", "طبيب", "دكتور", "صيدلية", "تحليل", "مشفى", "مستشفى"]),
    ("🎓 تعليم", ["تصوير", "ورقة", "ورق", "مصنف", "ملف", "قرطاسية", "مدرسة", "جامعة", "كتاب", "دفتر", "قلم", "محاضرة", "كورس", "دورة"]),
    ("🛒 تسوق", ["تسوق", "لبس", "تياب", "حذاء", "سوق"]),
    ("🏠 بيت", ["بيت", "إيجار", "ايجار", "منظفات"]),
    ("🎁 هدايا", ["هدية", "هدايا"]),
]
WALLET_CAT_KEYWORDS = [
    ("🚌 مواصلات", ["مواصلات", "بنزين", "تكسي", "تاكسي", "باص", "سرفيس", "محروقات", "مازوت", "غاز"]),
    ("🍞 أكل وشرب", ["أكل", "اكل", "خبز", "مطعم", "قهوة", "حلويات", "فطور", "غدا", "عشا", "عصير"]),
    ("📚 قرطاسية ودراسة", ["تصوير", "ورقة", "ورق", "مصنف", "ملف", "قرطاسية", "مدرسة", "جامعة", "كتاب", "دفتر", "قلم", "محاضرة"]),
    ("👗 لبس", ["لبس", "تياب", "حذاء", "فستان"]),
    ("🎁 هدايا", ["هدية", "هدايا"]),
]
def guess_category(text, wallet=False):
    for cat, words in (WALLET_CAT_KEYWORDS if wallet else CAT_KEYWORDS):
        if any(w in text for w in words):
            return cat
    return "✨ أخرى"
def parse_multi(text, wallet=False):
    """عدة أسطر برسالة وحدة، كل سطر حركة: «صرفت\n١٠٠ مواصلات\n١٥٠ تصوير».
    الأرقام عربية أو إنجليزية. أول سطر ممكن يحدد النوع (صرفت/مصروف/دخل/قبضت).
    ترجع [(kind, amount, currency, category, note)] أو [] إذا ما في أسطر صالحة."""
    t = normalize_misheard(text.translate(AR_DIGITS))
    lines = [ln.strip(" -،") for ln in t.splitlines() if ln.strip()]
    if not lines:
        return []
    kind = "expense"
    first = lines[0]
    for w in ("صرفت", "مصروف", "دفعت", "اشتريت"):
        if first == w or first.startswith(w + " "):
            kind = "expense"; lines[0] = first[len(w):].strip(); break
    else:
        for w in ("دخل", "قبضت", "استلمت"):
            if first == w or first.startswith(w + " "):
                kind = "income"; lines[0] = first[len(w):].strip(); break
    out = []
    for ln in lines:
        if not ln:
            continue
        found = extract_amount(ln)
        if not found:
            continue
        amount, start, end = found
        if amount <= 0:
            continue
        currency = "USD" if ("دولار" in ln or "$" in ln) else "SYP"
        rest = (ln[:start] + ln[end:]).replace("دولار", "").replace("$", "")
        rest = rest.strip(" -،")
        # كلمات النوع الزائدة ما بتنحط بالملاحظة
        for w in ("صرفت", "مصروف", "دفعت", "اشتريت", "دخل", "قبضت", "استلمت"):
            if rest.startswith(w):
                rest = rest[len(w):].strip(" -،")
        out.append((kind, amount, currency, guess_category(rest, wallet), rest))
    return out

AR_NAMES = {"Wael": "وائل", "wael": "وائل", "Abeer": "عبير", "abeer": "عبير", "Saly": "سالي"}
def ar_name(name):
    if not name: return name
    low = str(name).strip().lower()
    for en, ar in (("wael", "وائل"), ("abeer", "عبير"), ("saly", "سالي")):
        if low == en or low.startswith(en + " "):
            return ar
    return AR_NAMES.get(name, name)

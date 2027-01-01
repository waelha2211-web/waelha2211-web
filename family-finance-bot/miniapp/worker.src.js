// لوحة مصاريف العائلة (Telegram Mini App) — Cloudflare Worker
// الواجهة + API قراءة فقط من قاعدة Neon نفسها تبع البوت.
// الدخول برابط موقّع يولّده البوت بسر مشترك (MINIAPP_SECRET):
// توكن البوت لا يصل إلى Cloudflare أبداً، والتحقق من التوقيع والدور
// يصير هنا بكل طلب. الأسرار (DATABASE_URL وMINIAPP_SECRET) يضعها
// وائل بنفسه في Cloudflare ولا تمر بالمحادثة ولا بالكود.

const PAGE = __PAGE_JSON__;

function b64urlToBytes(s) {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function verifyToken(token, secret) {
  if (!token || !secret) return null;
  const parts = token.split(".");
  if (parts.length !== 2) return null;
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify(
    "HMAC", key, b64urlToBytes(parts[1]),
    new TextEncoder().encode(parts[0]));
  if (!ok) return null;
  let payload;
  try {
    payload = JSON.parse(new TextDecoder().decode(b64urlToBytes(parts[0])));
  } catch { return null; }
  if (!payload.exp || payload.exp < Math.floor(Date.now() / 1000)) return null;
  if (payload.role !== "parent" && payload.role !== "daughter") return null;
  return payload;
}

// Neon SQL over HTTP: نقطة النهاية api.<باقي المضيف>/sql
// ورابط الاتصال يروح بترويسة Neon-Connection-String.
async function neonQuery(env, query, params = []) {
  const url = new URL(env.DATABASE_URL);
  const labels = url.hostname.split(".");
  labels[0] = "api";
  const endpoint = "https://" + labels.join(".") + "/sql";
  const res = await fetch(endpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Neon-Connection-String": env.DATABASE_URL,
    },
    body: JSON.stringify({ query, params }),
  });
  if (!res.ok) throw new Error("neon " + res.status);
  const data = await res.json();
  return data.rows || [];
}

const num = (v) => (v == null ? 0 : Number(v) || 0);
const syp = (r) => num(r.amount) * (r.currency === "USD" ? num(r.rate) || 1 : 1);
const AR = { wael: "وائل", abeer: "عبير", saly: "سالي" };
function arName(name) {
  if (!name) return name;
  const low = String(name).trim().toLowerCase();
  for (const en of Object.keys(AR)) {
    if (low === en || low.startsWith(en + " ")) return AR[en];
  }
  return name;
}

// حدود الشهر بتوقيت دمشق: created_at نص ISO بتوقيت دمشق أصلاً،
// فالمقارنة النصية على بداية الشهر تكفي وتبقى مطابقة لمنطق البوت.
function monthBounds(offset) {
  const nowDamascus = new Date(
    new Date().toLocaleString("en-US", { timeZone: "Asia/Damascus" }));
  const base = new Date(nowDamascus.getFullYear(), nowDamascus.getMonth() + offset, 1);
  const next = new Date(base.getFullYear(), base.getMonth() + 1, 1);
  const iso = (d) =>
    d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-01";
  return {
    start: iso(base), end: iso(next),
    year: base.getFullYear(), month: base.getMonth() + 1,
    days: new Date(base.getFullYear(), base.getMonth() + 1, 0).getDate(),
    today: offset === 0 ? nowDamascus.getDate() : null,
  };
}
const MONTHS_AR = ["كانون الثاني","شباط","آذار","نيسان","أيار","حزيران",
  "تموز","آب","أيلول","تشرين الأول","تشرين الثاني","كانون الأول"];

async function dashboard(env, user, offset) {
  const cur = monthBounds(offset);
  const prev = monthBounds(offset - 1);

  const walletRows = await neonQuery(env,
    "SELECT kind, amount, category, note, created_at FROM wallet ORDER BY id DESC LIMIT 30");
  const walletBalanceRows = await neonQuery(env,
    "SELECT COALESCE(SUM(CASE WHEN kind='credit' THEN amount ELSE -amount END),0) AS bal FROM wallet");
  const walletSpentRows = await neonQuery(env,
    "SELECT COALESCE(SUM(amount),0) AS spent FROM wallet WHERE kind<>'credit' AND created_at >= $1 AND created_at < $2",
    [cur.start, cur.end]);
  const wallet = {
    balance: num(walletBalanceRows[0]?.bal),
    spent_month: num(walletSpentRows[0]?.spent),
    recent: walletRows.slice(0, 10).map((w) => ({
      kind: w.kind, amount: num(w.amount), category: w.category,
      note: w.note, created_at: w.created_at,
    })),
  };

  // سالي تشوف محفظتها بس، ولا أي رقم من حسابات العائلة.
  if (user.role === "daughter") {
    return { role: "daughter", name: user.name, wallet };
  }

  const [txRows, prevRows, settingsRows, goalRows, recRows] = await Promise.all([
    neonQuery(env,
      "SELECT kind, amount, currency, category, note, person, rate, created_at FROM transactions WHERE created_at >= $1 AND created_at < $2 ORDER BY created_at DESC, id DESC",
      [cur.start, cur.end]),
    neonQuery(env,
      "SELECT kind, amount, currency, rate FROM transactions WHERE created_at >= $1 AND created_at < $2",
      [prev.start, prev.end]),
    neonQuery(env,
      "SELECT key, value FROM settings WHERE key IN ('usd_rate','monthly_budget')"),
    neonQuery(env,
      "SELECT name, target, saved FROM goals ORDER BY id").catch(() => []),
    neonQuery(env,
      "SELECT name, amount, currency, next_due FROM recurring ORDER BY next_due LIMIT 6").catch(() => []),
  ]);

  const settings = {};
  for (const r of settingsRows) settings[r.key] = r.value;
  const rate = num(settings.usd_rate) || 158;
  const budget = num(settings.monthly_budget);

  const tx = txRows.map((r) => ({
    kind: r.kind, syp: Math.round(syp(r)), category: r.category,
    note: r.note, person: arName(r.person), created_at: r.created_at,
  }));
  const income = tx.filter((t) => t.kind === "income").reduce((a, t) => a + t.syp, 0);
  const expense = tx.filter((t) => t.kind === "expense").reduce((a, t) => a + t.syp, 0);
  const net = income - expense;
  const prevExpense = prevRows
    .filter((r) => r.kind === "expense")
    .reduce((a, r) => a + syp(r), 0);

  const elapsed = cur.today || cur.days;
  const dailyAvg = expense / Math.max(1, elapsed);
  const forecast = cur.today ? Math.round(dailyAvg * cur.days) : null;

  const catMap = new Map(), peopleMap = new Map();
  for (const t of tx) {
    if (t.kind !== "expense") continue;
    catMap.set(t.category, (catMap.get(t.category) || 0) + t.syp);
    peopleMap.set(t.person, (peopleMap.get(t.person) || 0) + t.syp);
  }
  const categories = [...catMap.entries()]
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);
  const people = [...peopleMap.entries()]
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);

  const heatmap = [];
  for (let d = 1; d <= cur.days; d++) {
    heatmap.push({ day: d, expense: 0, income: 0, today: d === cur.today });
  }
  for (const t of tx) {
    const d = Number(String(t.created_at).slice(8, 10));
    if (d >= 1 && d <= cur.days) {
      if (t.kind === "expense") heatmap[d - 1].expense += t.syp;
      else heatmap[d - 1].income += t.syp;
    }
  }

  // آخر 14 يوم من حركات الشهر الحالي (والماضي عند الحاجة بأول الشهر)
  const last14 = [];
  const byDate = new Map();
  for (const t of tx) {
    if (t.kind !== "expense") continue;
    const date = String(t.created_at).slice(0, 10);
    byDate.set(date, (byDate.get(date) || 0) + t.syp);
  }
  const anchor = new Date(cur.year, cur.month - 1, cur.today || cur.days);
  for (let i = 13; i >= 0; i--) {
    const d = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate() - i);
    const key = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") +
      "-" + String(d.getDate()).padStart(2, "0");
    last14.push({ date: key, expense: byDate.get(key) || 0 });
  }

  // صحة مالية مبسطة: ادخار + التزام بالميزانية + إيقاع
  let health = null;
  if (income > 0) {
    let score = 50 + Math.max(-30, Math.min(35, (net / income) * 90));
    if (budget > 0 && forecast != null) {
      score += forecast <= budget ? 12 : -Math.min(25, (forecast / budget - 1) * 60);
    }
    health = Math.max(0, Math.min(100, Math.round(score)));
  }

  let insight = null;
  if (cur.today && expense > 0) {
    const top = categories[0];
    const topName = top ? String(top.name).replace(/^[^\p{L}]+/u, "").trim() : "";
    insight = "معدل صرفكم " + Math.round(dailyAvg).toLocaleString("en-US") +
      " ل.س باليوم" +
      (budget > 0
        ? (forecast <= budget
            ? "، وإذا كمل الإيقاع بتخلصوا الشهر تحت الميزانية بـ" +
              Math.round(budget - forecast).toLocaleString("en-US") + " ل.س."
            : "، وانتبهوا: الإيقاع الحالي بيعدي الميزانية بـ" +
              Math.round(forecast - budget).toLocaleString("en-US") + " ل.س.")
        : ".") +
      (topName ? " أكبر مصروف هالشهر: " + topName + "." : "");
  }

  return {
    role: "parent",
    name: user.name,
    month_label: MONTHS_AR[cur.month - 1] + " " + cur.year,
    rate, budget,
    summary: {
      income: Math.round(income), expense: Math.round(expense),
      net: Math.round(net), daily_avg: Math.round(dailyAvg), health,
    },
    insight,
    forecast,
    prev_expense: Math.round(prevExpense),
    categories, people, heatmap, last14,
    transactions: tx.slice(0, 200),
    wallet,
    goals: goalRows.map((g) => ({
      name: g.name, target: num(g.target), saved: num(g.saved),
    })),
    recurring: recRows.map((r) => ({
      name: r.name, next_due: r.next_due,
      syp: Math.round(num(r.amount) * (r.currency === "USD" ? rate : 1)),
    })),
  };
}

const EXPENSE_CATS = ["🍞 أكل وشرب","🚌 مواصلات","🧾 فواتير","🏥 صحة","🎓 تعليم","🛒 تسوق","🏠 بيت","🎁 هدايا","✨ أخرى"];
const INCOME_CATS = ["💼 راتب","🛠 عمل إضافي","🎁 هدية","💱 تصريف","✨ أخرى"];
const WALLET_CATS = ["🍞 أكل وشرب","🚌 مواصلات","📚 قرطاسية ودراسة","👗 لبس","🎁 هدايا","✨ أخرى"];

function damascusNow() {
  return new Date().toLocaleString("sv-SE", { timeZone: "Asia/Damascus" }).replace(" ", "T") + "+03:00";
}
const fmtNum = (n) => Math.round(n).toLocaleString("en-US");

async function notifyBot(env, text, excludeUid) {
  const url = env.MINIAPP_NOTIFY_URL ||
    "https://family-finance-bot-05qo.onrender.com/miniapp-notify";
  try {
    await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json",
                 "X-Miniapp-Secret": env.MINIAPP_SECRET || "" },
      body: JSON.stringify({ text, exclude_uid: excludeUid || 0 }),
    });
  } catch {}
}

// إدخال من اللوحة: نفس قواعد البوت، ومفتاح منع تكرار لكل عملية
// حتى الكبسة المزدوجة أو إعادة المحاولة ما تسجل الحركة مرتين.
async function addMovement(env, user, body) {
  const amount = Number(body.amount);
  const note = String(body.note || "").slice(0, 200).trim();
  const idem = String(body.idem || "");
  if (!idem || idem.length > 80) return [400, { error: "idem" }];
  if (!Number.isFinite(amount) || amount <= 0 || amount > 1e9)
    return [400, { error: "amount" }];

  const kind = body.kind === "income" ? "income" : "expense";
  const cats = user.role === "daughter" ? WALLET_CATS
    : (kind === "income" ? INCOME_CATS : EXPENSE_CATS);
  if (!cats.includes(body.category)) return [400, { error: "category" }];

  await neonQuery(env,
    "CREATE TABLE IF NOT EXISTS miniapp_ops(idem TEXT PRIMARY KEY, tx_id BIGINT, created_at TEXT)");
  const claimed = await neonQuery(env,
    "INSERT INTO miniapp_ops(idem, created_at) VALUES($1,$2) ON CONFLICT(idem) DO NOTHING RETURNING idem",
    [idem, damascusNow()]);
  if (!claimed.length) return [200, { ok: true, duplicate: true }];

  try {
    if (user.role === "daughter") {
      const rows = await neonQuery(env,
        "INSERT INTO wallet(kind,amount,category,note,by_person,user_id,created_at) VALUES('debit',$1,$2,$3,$4,$5,$6) RETURNING id",
        [amount, body.category, note, user.name, user.uid, damascusNow()]);
      await neonQuery(env, "UPDATE miniapp_ops SET tx_id=$1 WHERE idem=$2",
        [rows[0].id, idem]);
      await notifyBot(env,
        `👧 ${user.name} صرفت من محفظتها: ${fmtNum(amount)} ل.س ${body.category}` +
        (note ? ` — ${note}` : ""), 0);
      return [200, { ok: true, id: rows[0].id }];
    }
    const currency = body.currency === "USD" ? "USD" : "SYP";
    const rateRows = await neonQuery(env,
      "SELECT value FROM settings WHERE key='usd_rate'");
    const rate = num(rateRows[0]?.value) || 158;
    const rows = await neonQuery(env,
      "INSERT INTO transactions(kind,amount,currency,category,note,person,user_id,rate,created_at) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id",
      [kind, amount, currency, body.category, note, user.name, user.uid, rate, damascusNow()]);
    await neonQuery(env, "UPDATE miniapp_ops SET tx_id=$1 WHERE idem=$2",
      [rows[0].id, idem]);
    const shown = currency === "USD" ? fmtNum(amount) + "$" : fmtNum(amount) + " ل.س";
    const icon = kind === "income" ? "🟢 دخل" : "🔴 مصروف";
    await notifyBot(env,
      `🔔 ${user.name} سجّل من اللوحة ${icon}: ${shown} ${body.category}` +
      (note ? ` — ${note}` : ""), user.uid);
    return [200, { ok: true, id: rows[0].id }];
  } catch (e) {
    // فشل بعد الحجز: حرّر المفتاح حتى إعادة المحاولة تنجح
    try { await neonQuery(env, "DELETE FROM miniapp_ops WHERE idem=$1 AND tx_id IS NULL", [idem]); } catch {}
    throw e;
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") {
      return Response.json({ ok: true, service: "family-finance-miniapp" });
    }
    if (url.pathname === "/api/auth" && request.method === "POST") {
      // مدخل التطبيق الرئيسي: initData بتروح للبوت على Render
      // ليتحقق منها بتوكنه، ويرجع توكن لوحة موقّع بسرنا.
      let body = {};
      try { body = await request.json(); } catch {}
      const authUrl = env.MINIAPP_AUTH_URL ||
        "https://family-finance-bot-05qo.onrender.com/miniapp-auth";
      try {
        const res = await fetch(authUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Miniapp-Secret": env.MINIAPP_SECRET || "",
          },
          body: JSON.stringify({ initData: body.initData || "" }),
        });
        const data = await res.json().catch(() => ({}));
        return Response.json(data, {
          status: res.status,
          headers: { "Cache-Control": "no-store" },
        });
      } catch (e) {
        return Response.json({ error: "auth_unavailable" }, { status: 502 });
      }
    }
    if (url.pathname === "/api/add" && request.method === "POST") {
      const auth = request.headers.get("Authorization") || "";
      const user = await verifyToken(auth.replace(/^Bearer\s+/i, ""), env.MINIAPP_SECRET);
      if (!user) return Response.json({ error: "unauthorized" }, { status: 401 });
      let body = {};
      try { body = await request.json(); } catch {}
      try {
        const [status, payload] = await addMovement(env, user, body);
        return Response.json(payload, { status, headers: { "Cache-Control": "no-store" } });
      } catch (e) {
        return Response.json({ error: "db" }, { status: 502 });
      }
    }
    if (url.pathname === "/api/dashboard") {
      const auth = request.headers.get("Authorization") || "";
      const user = await verifyToken(auth.replace(/^Bearer\s+/i, ""), env.MINIAPP_SECRET);
      if (!user) return Response.json({ error: "unauthorized" }, { status: 401 });
      const offset = Math.max(-1, Math.min(0, Number(url.searchParams.get("offset")) || 0));
      try {
        return Response.json(await dashboard(env, user, offset), {
          headers: { "Cache-Control": "no-store" },
        });
      } catch (e) {
        return Response.json({ error: "db" }, { status: 502 });
      }
    }
    if (url.pathname === "/" || url.pathname === "/index.html") {
      return new Response(PAGE, {
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff",
          "Referrer-Policy": "no-referrer",
        },
      });
    }
    return new Response("not found", { status: 404 });
  },
};

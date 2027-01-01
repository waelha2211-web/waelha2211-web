// اختبار محلي للـWorker ببيانات وهمية: node --test worker.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.js";

const SECRET = "test-secret-for-local-checks-only";
const ENV = {
  MINIAPP_SECRET: SECRET,
  DATABASE_URL: "postgresql://u:p@ep-test-123.eu-central-1.aws.neon.tech/db?sslmode=require",
};

function b64url(bytes) {
  return Buffer.from(bytes).toString("base64url");
}
async function makeToken(payload, secret = SECRET) {
  const body = b64url(new TextEncoder().encode(JSON.stringify(payload)));
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  return body + "." + b64url(new Uint8Array(sig));
}
const exp = () => Math.floor(Date.now() / 1000) + 3600;

function mockNeon() {
  const now = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Damascus" }));
  const ym = now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0");
  globalThis.fetch = async (url, opts) => {
    assert.match(String(url), /^https:\/\/api\.eu-central-1\.aws\.neon\.tech\/sql$/);
    const { query } = JSON.parse(opts.body);
    let rows = [];
    if (query.includes("FROM wallet ORDER BY")) {
      rows = [{ kind: "spend", amount: "50", category: "🍞 أكل وشرب", note: "عصير", created_at: ym + "-01T10:00:00+03:00" }];
    } else if (query.includes("AS bal")) rows = [{ bal: "320" }];
    else if (query.includes("AS spent")) rows = [{ spent: "180" }];
    else if (query.includes("FROM transactions") && query.includes("person")) {
      rows = [
        { kind: "income", amount: "6000", currency: "SYP", category: "💼 راتب", note: "", person: "Wael", rate: "142", created_at: ym + "-01T09:00:00+03:00" },
        { kind: "expense", amount: "200", currency: "SYP", category: "🍞 أكل وشرب", note: "لبن وسكر", person: "وائل", rate: "142", created_at: ym + "-01T19:33:00+03:00" },
        { kind: "expense", amount: "10", currency: "USD", category: "🧾 فواتير", note: "", person: "Abeer", rate: "142", created_at: ym + "-01T12:00:00+03:00" },
      ];
    } else if (query.includes("FROM transactions")) {
      rows = [{ kind: "expense", amount: "1000", currency: "SYP", rate: "142" }];
    } else if (query.includes("FROM settings")) {
      rows = [{ key: "usd_rate", value: "142" }, { key: "monthly_budget", value: "7000" }];
    } else if (query.includes("FROM goals")) {
      rows = [{ name: "رحلة الصيف", target: "3000", saved: "1800" }];
    } else if (query.includes("FROM recurring")) {
      rows = [{ name: "إيجار", amount: "1500", currency: "SYP", next_due: ym + "-05" }];
    }
    return Response.json({ rows });
  };
}

test("health + page", async () => {
  const h = await worker.fetch(new Request("https://finance.kharbashat.cv/health"), ENV);
  assert.equal(h.status, 200);
  const page = await worker.fetch(new Request("https://finance.kharbashat.cv/"), ENV);
  assert.equal(page.status, 200);
  assert.match(await page.text(), /مصاريف العائلة/);
});

test("unauthorized without/with bad token", async () => {
  mockNeon();
  const no = await worker.fetch(new Request("https://x/api/dashboard"), ENV);
  assert.equal(no.status, 401);
  const bad = await makeToken({ uid: 1, role: "parent", name: "وائل", exp: exp() }, "wrong");
  const res = await worker.fetch(new Request("https://x/api/dashboard",
    { headers: { Authorization: "Bearer " + bad } }), ENV);
  assert.equal(res.status, 401);
  const expired = await makeToken({ uid: 1, role: "parent", name: "وائل", exp: 1 });
  const res2 = await worker.fetch(new Request("https://x/api/dashboard",
    { headers: { Authorization: "Bearer " + expired } }), ENV);
  assert.equal(res2.status, 401);
});

test("parent dashboard aggregates like the bot", async () => {
  mockNeon();
  const token = await makeToken({ uid: 1, role: "parent", name: "وائل", exp: exp() });
  const res = await worker.fetch(new Request("https://x/api/dashboard?offset=0",
    { headers: { Authorization: "Bearer " + token } }), ENV);
  assert.equal(res.status, 200);
  const d = await res.json();
  assert.equal(d.summary.income, 6000);
  assert.equal(d.summary.expense, 200 + 10 * 142);
  assert.equal(d.summary.net, 6000 - 1620);
  assert.equal(d.prev_expense, 1000);
  assert.equal(d.wallet.balance, 320);
  assert.equal(d.people[0].name, "عبير");
  assert.equal(d.goals[0].saved, 1800);
  assert.ok(d.heatmap.length >= 28);
});

test("daughter sees wallet only", async () => {
  mockNeon();
  const token = await makeToken({ uid: 2, role: "daughter", name: "سالي", exp: exp() });
  const res = await worker.fetch(new Request("https://x/api/dashboard",
    { headers: { Authorization: "Bearer " + token } }), ENV);
  const d = await res.json();
  assert.equal(d.role, "daughter");
  assert.equal(d.wallet.balance, 320);
  assert.equal(d.summary, undefined);
  assert.equal(d.transactions, undefined);
});

test("add movement with idempotency and notify", async () => {
  const seen = new Set(); const inserts = []; const notes = [];
  globalThis.fetch = async (url, opts) => {
    if (String(url).includes("/miniapp-notify")) {
      notes.push(JSON.parse(opts.body));
      return Response.json({ ok: true });
    }
    const { query, params } = JSON.parse(opts.body);
    let rows = [];
    if (query.startsWith("CREATE TABLE")) rows = [];
    else if (query.includes("INSERT INTO miniapp_ops")) {
      if (!seen.has(params[0])) { seen.add(params[0]); rows = [{ idem: params[0] }]; }
    } else if (query.includes("FROM settings")) rows = [{ value: "142" }];
    else if (query.includes("INSERT INTO transactions")) { inserts.push(params); rows = [{ id: 99 }]; }
    else if (query.includes("INSERT INTO wallet")) { inserts.push(params); rows = [{ id: 7 }]; }
    return Response.json({ rows });
  };
  const token = await makeToken({ uid: 1, role: "parent", name: "وائل", exp: exp() });
  const body = { kind: "expense", amount: 250, currency: "SYP",
                 category: "🍞 أكل وشرب", note: "خبز", idem: "op-1" };
  const req = () => new Request("https://x/api/add", { method: "POST",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify(body) });
  const first = await worker.fetch(req(), ENV);
  assert.equal(first.status, 200);
  assert.equal((await first.json()).id, 99);
  const again = await worker.fetch(req(), ENV);
  assert.equal((await again.json()).duplicate, true);
  assert.equal(inserts.length, 1);
  assert.equal(notes.length, 1);
  assert.equal(notes[0].exclude_uid, 1);

  const badCat = await worker.fetch(new Request("https://x/api/add", { method: "POST",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, category: "تصنيف مخترع", idem: "op-2" }) }), ENV);
  assert.equal(badCat.status, 400);

  const dToken = await makeToken({ uid: 9, role: "daughter", name: "سالي", exp: exp() });
  const dRes = await worker.fetch(new Request("https://x/api/add", { method: "POST",
    headers: { Authorization: "Bearer " + dToken, "Content-Type": "application/json" },
    body: JSON.stringify({ amount: 40, category: "🚌 مواصلات", note: "", idem: "op-3" }) }), ENV);
  assert.equal(dRes.status, 200);
  assert.equal(notes.length, 2);
});

// لوحة مصاريف العائلة (Telegram Mini App) — Cloudflare Worker
// الواجهة + API قراءة فقط من قاعدة Neon نفسها تبع البوت.
// الدخول برابط موقّع يولّده البوت بسر مشترك (MINIAPP_SECRET):
// توكن البوت لا يصل إلى Cloudflare أبداً، والتحقق من التوقيع والدور
// يصير هنا بكل طلب. الأسرار (DATABASE_URL وMINIAPP_SECRET) يضعها
// وائل بنفسه في Cloudflare ولا تمر بالمحادثة ولا بالكود.

const PAGE = "<!doctype html>\n<html dir=\"rtl\" lang=\"ar\">\n<head>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n<title>مصاريف العائلة</title>\n<script src=\"https://telegram.org/js/telegram-web-app.js\"></script>\n<style>\n*{box-sizing:border-box}\nbody{margin:0;font-family:'Cairo','Segoe UI',system-ui,sans-serif;background:#070d22;color:#f6efdb}\n.ff{min-height:100dvh;background:radial-gradient(120% 60% at 85% -10%,#2a3f7d 0%,transparent 55%),radial-gradient(90% 50% at 0% 110%,#3a2c12 0%,transparent 50%),linear-gradient(170deg,#070d22,#0d1734 55%,#12204a);padding:20px 16px 96px;max-width:480px;margin:0 auto;position:relative;overflow:hidden}\n.gold{color:#ecca7d}.muted{color:#9fabcc;font-size:12px}\n.card{background:linear-gradient(160deg,rgba(255,255,255,.085),rgba(255,255,255,.035));border:1px solid rgba(236,202,125,.22);border-radius:20px;padding:16px;margin-top:13px;box-shadow:inset 0 1px 0 rgba(255,255,255,.09),0 12px 26px rgba(2,5,18,.35)}\n.row{display:flex;justify-content:space-between;align-items:center;gap:10px}\n.bar{height:9px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;margin-top:9px}\n.fill{height:100%;border-radius:99px;background:linear-gradient(90deg,#b98f3a,#ecca7d,#f6df9f);transition:width .8s ease}\n.tx{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:11px 2px;border-bottom:1px solid rgba(255,255,255,.06)}\n.tx:last-child{border-bottom:none;padding-bottom:2px}\n.dot{width:42px;height:42px;border-radius:15px;display:flex;align-items:center;justify-content:center;flex:none;border:1px solid rgba(255,255,255,.14);box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 6px 14px rgba(2,5,18,.3)}\nnav{position:fixed;bottom:12px;right:12px;left:12px;max-width:452px;margin:0 auto;display:flex;gap:4px;background:rgba(7,13,34,.82);backdrop-filter:blur(14px);border:1px solid rgba(236,202,125,.28);border-radius:20px;padding:6px;z-index:9}\n.tab{flex:1;background:none;border:none;color:#9fabcc;font:inherit;font-size:11.5px;font-weight:800;padding:8px 2px 7px;border-radius:14px;cursor:pointer;line-height:1.5}\n.tab svg{display:block;margin:0 auto 2px}\n.tab.on{background:linear-gradient(160deg,rgba(236,202,125,.24),rgba(236,202,125,.1));color:#ecca7d;box-shadow:inset 0 0 0 1px rgba(236,202,125,.35)}\n.pill{border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.05);color:#9fabcc;border-radius:99px;padding:5px 13px;font:inherit;font-size:12px;font-weight:800;cursor:pointer}\n.pill.on{background:rgba(236,202,125,.18);color:#ecca7d;border-color:rgba(236,202,125,.45)}\ninput{width:100%;background:rgba(255,255,255,.06);border:1px solid rgba(236,202,125,.25);border-radius:14px;color:#f6efdb;padding:12px 13px;font:inherit;font-size:14px;outline:none}\ninput::placeholder{color:#7e8bb0}\n.stat{flex:1;text-align:center;background:rgba(255,255,255,.045);border:1px solid rgba(255,255,255,.07);border-radius:16px;padding:11px 4px}\n.sect{font-size:15px;font-weight:900}\n.link{background:none;border:none;color:#ecca7d;font:inherit;font-size:12px;font-weight:800;cursor:pointer;padding:0}\n.day{aspect-ratio:1;border-radius:9px;border:none;font:inherit;font-size:10.5px;font-weight:800;cursor:pointer;color:#dbe4ff}\n.amt{transition:filter .25s}.hide-amt .amt{filter:blur(7px)}\n@keyframes aurora{0%{transform:translate(0,0) scale(1)}50%{transform:translate(-34px,22px) scale(1.18)}100%{transform:translate(0,0) scale(1)}}\n@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}\n@keyframes draw{to{stroke-dashoffset:0}}\nsection .card{animation:rise .55s cubic-bezier(.2,.9,.25,1.2) both}\nsection .card:nth-child(2){animation-delay:.07s}section .card:nth-child(3){animation-delay:.14s}section .card:nth-child(4){animation-delay:.21s}\n.skel{height:110px;border-radius:20px;margin-top:13px;background:linear-gradient(100deg,rgba(255,255,255,.05) 40%,rgba(255,255,255,.13) 50%,rgba(255,255,255,.05) 60%);background-size:200% 100%;animation:shim 1.3s infinite}\n@keyframes shim{to{background-position:-200% 0}}\n</style>\n</head>\n<body>\n<div class=\"ff\" id=\"app\">\n  <div aria-hidden=\"true\" style=\"position:absolute;top:-90px;inset-inline-end:-70px;width:230px;height:230px;border-radius:50%;background:radial-gradient(circle,rgba(80,120,255,.4),transparent 65%);filter:blur(8px);animation:aurora 9s ease-in-out infinite\"></div>\n  <div aria-hidden=\"true\" style=\"position:absolute;bottom:40px;inset-inline-start:-90px;width:210px;height:210px;border-radius:50%;background:radial-gradient(circle,rgba(201,162,75,.32),transparent 65%);filter:blur(8px);animation:aurora 11s ease-in-out infinite reverse\"></div>\n\n  <div class=\"row\" style=\"position:relative\">\n    <div class=\"row\" style=\"justify-content:flex-start;gap:12px\">\n      <div style=\"width:48px;height:48px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#f6df9f,#c9a24b 70%);display:flex;align-items:center;justify-content:center;color:#12204a;font-size:21px;font-weight:900;box-shadow:0 8px 20px rgba(201,162,75,.45),inset 0 0 0 2px rgba(18,32,74,.25)\">و</div>\n      <div>\n        <div class=\"muted\" id=\"greet\">أهلاً</div>\n        <div style=\"font-size:18px;font-weight:900;line-height:1.3\">مصاريف العائلة</div>\n      </div>\n    </div>\n    <button id=\"eye\" aria-label=\"إخفاء المبالغ\" style=\"background:rgba(255,255,255,.07);border:1px solid rgba(236,202,125,.35);color:#ecca7d;width:36px;height:36px;border-radius:50%;cursor:pointer;display:flex;align-items:center;justify-content:center\">\n      <svg width=\"17\" height=\"17\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><path d=\"M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12Z\"/><circle cx=\"12\" cy=\"12\" r=\"3\"/></svg>\n    </button>\n  </div>\n\n  <div class=\"row\" style=\"justify-content:flex-start;gap:8px;margin-top:16px;position:relative\">\n    <button class=\"pill\" id=\"m-prev\">الشهر الماضي</button>\n    <button class=\"pill on\" id=\"m-cur\">هالشهر</button>\n    <span class=\"muted\" id=\"rate\" style=\"margin-inline-start:auto\"></span>\n  </div>\n\n  <div id=\"loading\"><div class=\"skel\"></div><div class=\"skel\"></div><div class=\"skel\"></div></div>\n  <div id=\"error\" hidden class=\"card\" style=\"text-align:center;padding:26px 16px\">\n    <div style=\"font-weight:900;font-size:16px\">ما قدرنا نجيب البيانات</div>\n    <div class=\"muted\" id=\"errmsg\" style=\"margin-top:8px;line-height:1.8\"></div>\n    <button class=\"pill on\" id=\"retry\" style=\"margin-top:14px;padding:9px 22px\">حاول مرة تانية</button>\n  </div>\n\n  <main id=\"main\" hidden>\n    <section data-sec=\"home\">\n      <div class=\"card\" style=\"padding:18px\">\n        <div class=\"row\">\n          <div>\n            <div class=\"muted\" id=\"net-label\">صافي الشهر</div>\n            <div class=\"amt\" id=\"net\" style=\"font-size:33px;font-weight:900;line-height:1.3\"></div>\n            <div class=\"muted\" id=\"net-sub\"></div>\n            <div id=\"health\"></div>\n          </div>\n          <div id=\"ring\"></div>\n        </div>\n        <div class=\"row\" style=\"margin-top:14px;gap:9px\">\n          <div class=\"stat\"><div class=\"muted\">الدخل</div><div class=\"amt\" id=\"inc\" style=\"font-weight:900;color:#7ee2a8;margin-top:2px\"></div></div>\n          <div class=\"stat\"><div class=\"muted\">المصروف</div><div class=\"amt\" id=\"exp\" style=\"font-weight:900;color:#ff9d9d;margin-top:2px\"></div></div>\n          <div class=\"stat\"><div class=\"muted\">معدل اليوم</div><div class=\"amt\" id=\"daily\" style=\"font-weight:900;margin-top:2px\"></div></div>\n        </div>\n      </div>\n      <div id=\"insight\"></div>\n      <div class=\"card\" id=\"wave-card\">\n        <div class=\"row\"><span class=\"sect\">موجة المصروف</span><span class=\"muted\">آخر 14 يوم</span></div>\n        <div id=\"wave\"></div>\n      </div>\n      <div class=\"row\" style=\"align-items:stretch;gap:13px\">\n        <div class=\"card\" style=\"flex:1.25\" id=\"budget-card\"></div>\n        <div class=\"card\" style=\"flex:1;text-align:center\" id=\"wallet-card\"></div>\n      </div>\n      <div class=\"card\">\n        <div class=\"row\"><span class=\"sect\">تقويم المصروف</span><span class=\"muted\">كل ما غمق اللون زاد الصرف</span></div>\n        <div id=\"heat\" style=\"display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin-top:13px\"></div>\n        <div id=\"dayinfo\" class=\"muted\" style=\"margin-top:11px;text-align:center\">اكبس أي يوم لتشوف مصروفه</div>\n      </div>\n      <div class=\"card\">\n        <div class=\"row\"><span class=\"sect\">آخر الحركات</span><button class=\"link\" id=\"more\">عرض الكل</button></div>\n        <div id=\"recent\"></div>\n      </div>\n    </section>\n\n    <section data-sec=\"tx\" hidden>\n      <div class=\"card\">\n        <input id=\"q\" type=\"text\" placeholder=\"ابحث بملاحظة أو تصنيف أو اسم…\">\n        <div class=\"row\" style=\"justify-content:flex-start;gap:8px;margin-top:12px\">\n          <button class=\"pill on\" data-f=\"all\">الكل</button>\n          <button class=\"pill\" data-f=\"expense\">مصروف</button>\n          <button class=\"pill\" data-f=\"income\">دخل</button>\n        </div>\n        <div id=\"all\" style=\"margin-top:4px\"></div>\n      </div>\n    </section>\n\n    <section data-sec=\"stats\" hidden>\n      <div class=\"card\">\n        <div class=\"row\"><span class=\"sect\">وين راح المصروف؟</span>\n          <span class=\"row\" style=\"gap:6px\"><button class=\"pill on\" data-morph=\"donut\">دائرة</button><button class=\"pill\" data-morph=\"bubbles\">فقاعات</button></span>\n        </div>\n        <div class=\"row\" id=\"donut\" style=\"margin-top:14px;gap:14px\"></div>\n        <div id=\"bubbles\" hidden style=\"position:relative;height:200px;margin-top:8px\"></div>\n      </div>\n      <div class=\"card\" id=\"compare\"></div>\n      <div class=\"card\" id=\"forecast\"></div>\n    </section>\n\n    <section data-sec=\"save\" hidden>\n      <div class=\"card\" id=\"goals\"></div>\n      <div class=\"card\" id=\"recurring\"></div>\n      <div class=\"card\" id=\"wallet-full\"></div>\n    </section>\n  </main>\n\n  <nav id=\"nav\" hidden>\n    <button class=\"tab on\" data-tab=\"home\"><svg width=\"19\" height=\"19\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M3 11 12 3l9 8\"/><path d=\"M5 10v10h14V10\"/></svg>الرئيسية</button>\n    <button class=\"tab\" data-tab=\"tx\"><svg width=\"19\" height=\"19\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\"><path d=\"M8 6h13M8 12h13M8 18h13\"/><circle cx=\"4\" cy=\"6\" r=\"1\" fill=\"currentColor\"/><circle cx=\"4\" cy=\"12\" r=\"1\" fill=\"currentColor\"/><circle cx=\"4\" cy=\"18\" r=\"1\" fill=\"currentColor\"/></svg>الحركات</button>\n    <button class=\"tab\" data-tab=\"stats\"><svg width=\"19\" height=\"19\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\"><path d=\"M5 20V10M12 20V4M19 20v-8\"/></svg>التحليل</button>\n    <button class=\"tab\" data-tab=\"save\"><svg width=\"19\" height=\"19\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\"><circle cx=\"12\" cy=\"12\" r=\"8.5\"/><circle cx=\"12\" cy=\"12\" r=\"4.5\"/></svg>الادخار</button>\n  </nav>\n</div>\n<script>\n(function(){\n  var tg = window.Telegram && window.Telegram.WebApp;\n  if (tg) { tg.ready(); tg.expand(); }\n  var token = new URLSearchParams(location.search).get('t') || '';\n  var D = null, monthOffset = 0, filter = 'all', query = '';\n  var $ = function(id){ return document.getElementById(id); };\n  var fmt = function(v){ return Math.round(v).toLocaleString('en-US'); };\n  var esc = function(s){ return String(s==null?'':s).replace(/[&<>\"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]; }); };\n  var ICONS = {\n    'أكل وشرب':'<path d=\"M7 3v7a2 2 0 0 0 2 2v9M7 3v4M11 3v4M17 3c-1.7 1.8-2.5 4.2-2.5 7 0 2 1 3 2.5 3v8\"/>',\n    'مواصلات':'<path d=\"M5 16 6.6 9.5A2 2 0 0 1 8.5 8h7a2 2 0 0 1 1.9 1.5L19 16M5 16h14M5 16v3M19 16v3\"/><circle cx=\"8\" cy=\"18.5\" r=\"1.4\"/><circle cx=\"16\" cy=\"18.5\" r=\"1.4\"/>',\n    'راتب':'<rect x=\"3\" y=\"7\" width=\"18\" height=\"13\" rx=\"3\"/><path d=\"M9 7V5a3 3 0 0 1 3-3h0a3 3 0 0 1 3 3v2M3 13h18\"/>',\n    'عمل إضافي':'<path d=\"M12 3v18M7 7.5c0-1.9 2.2-3 5-3s5 1.1 5 3-2 2.7-5 3.2-5 1.3-5 3.3 2.2 3 5 3 5-1.1 5-3\"/>',\n    'فواتير':'<path d=\"M13 2 4.5 13.5H11L9.5 22 19 10h-6.5L13 2Z\"/>',\n    'تعليم':'<path d=\"M4 5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2V5Z\"/><path d=\"M4 19a2 2 0 0 1 2-2h14\"/>',\n    'قرطاسية ودراسة':'<path d=\"M4 5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2V5Z\"/><path d=\"M4 19a2 2 0 0 1 2-2h14\"/>',\n    'تسوق':'<path d=\"M6 8h15l-1.5 11a2 2 0 0 1-2 1.7h-9A2 2 0 0 1 6.5 19L5 4H2\"/><circle cx=\"9\" cy=\"21\" r=\"1\"/><circle cx=\"17\" cy=\"21\" r=\"1\"/>',\n    'لبس':'<path d=\"M8 4 3 8l3 3 2-1v10h8V10l2 1 3-3-5-4a4 4 0 0 1-8 0Z\"/>',\n    'بيت':'<path d=\"M3 11 12 3l9 8M5 10v10h14V10M10 20v-6h4v6\"/>',\n    'صحة':'<path d=\"M12 20.5S3.5 15.5 3.5 9.3A4.6 4.6 0 0 1 12 6a4.6 4.6 0 0 1 8.5 3.3c0 6.2-8.5 11.2-8.5 11.2Z\"/><path d=\"M6 12h4l1.5-3 2 5L15 12h3\"/>',\n    'هدايا':'<rect x=\"3.5\" y=\"8\" width=\"17\" height=\"4\"/><path d=\"M5.5 12v9h13v-9M12 8v13M12 8s-4.5.3-4.5-2.3C7.5 3.4 12 3.8 12 8Zm0 0s4.5.3 4.5-2.3C16.5 3.4 12 3.8 12 8Z\"/>',\n    'هدية':'<rect x=\"3.5\" y=\"8\" width=\"17\" height=\"4\"/><path d=\"M5.5 12v9h13v-9M12 8v13M12 8s-4.5.3-4.5-2.3C7.5 3.4 12 3.8 12 8Zm0 0s4.5.3 4.5-2.3C16.5 3.4 12 3.8 12 8Z\"/>',\n    'تصريف':'<path d=\"M4 7h13M13 3.5 17 7l-4 3.5M20 17H7M11 13.5 7 17l4 3.5\"/>',\n    'ادخار':'<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><circle cx=\"12\" cy=\"12\" r=\"4.5\"/>',\n    'أخرى':'<path d=\"M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z\"/>'\n  };\n  var COLORS = ['#ecca7d','#7aa2e8','#b48ce0','#7ee2a8','#ff9d9d','#6fd3d8','#f0a45a','#d88cc0'];\n  function catName(c){ return String(c||'أخرى').replace(/^[^\\p{L}]+/u,'').trim() || 'أخرى'; }\n  function icon(cat,size){\n    return '<svg width=\"'+(size||20)+'\" height=\"'+(size||20)+'\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\">'+(ICONS[cat]||ICONS['أخرى'])+'</svg>';\n  }\n  function txRow(t){\n    var name = catName(t.category), col = t.kind==='income' ? '#7ee2a8' : COLORS[Math.abs(name.length*7)%COLORS.length];\n    var sign = t.kind==='income' ? '+' : '−';\n    var title = t.note || name;\n    var when = t.created_at ? t.created_at.slice(5,10) : '';\n    return '<div class=\"tx\"><div class=\"row\" style=\"justify-content:flex-start;gap:11px\">'\n      + '<span class=\"dot\" style=\"background:'+col+'22;color:'+col+'\">'+icon(name,21)+'</span>'\n      + '<span><b style=\"font-size:14px\">'+esc(title)+'</b><br><span class=\"muted\">'+esc(name)+' · '+esc(t.person||'')+' · '+esc(when)+'</span></span></div>'\n      + '<b class=\"amt\" style=\"color:'+(t.kind==='income'?'#7ee2a8':'#ff9d9d')+';font-size:14px;white-space:nowrap\">'+sign+fmt(t.syp)+' ل.س</b></div>';\n  }\n  function show(tab){\n    document.querySelectorAll('[data-sec]').forEach(function(s){ s.hidden = s.getAttribute('data-sec')!==tab; });\n    document.querySelectorAll('[data-tab]').forEach(function(b){ b.classList.toggle('on', b.getAttribute('data-tab')===tab); });\n    window.scrollTo({top:0,behavior:'smooth'});\n  }\n  document.querySelectorAll('[data-tab]').forEach(function(b){ b.addEventListener('click',function(){ show(b.getAttribute('data-tab')); }); });\n  $('more').addEventListener('click',function(){ show('tx'); });\n  $('eye').addEventListener('click',function(){ $('app').classList.toggle('hide-amt'); if(navigator.vibrate)navigator.vibrate(12); });\n  $('m-cur').addEventListener('click',function(){ monthOffset=0; load(); });\n  $('m-prev').addEventListener('click',function(){ monthOffset=-1; load(); });\n  $('retry').addEventListener('click',load);\n  $('q').addEventListener('input',function(e){ query=e.target.value.trim(); renderAll(); });\n  document.querySelectorAll('[data-f]').forEach(function(b){ b.addEventListener('click',function(){\n    filter=b.getAttribute('data-f');\n    document.querySelectorAll('[data-f]').forEach(function(x){ x.classList.toggle('on',x===b); });\n    renderAll();\n  });});\n  document.querySelectorAll('[data-morph]').forEach(function(b){ b.addEventListener('click',function(){\n    var m=b.getAttribute('data-morph');\n    document.querySelectorAll('[data-morph]').forEach(function(x){ x.classList.toggle('on',x===b); });\n    $('donut').style.display = m==='donut' ? 'flex' : 'none';\n    $('bubbles').hidden = m!=='bubbles';\n  });});\n\n  function renderAll(){\n    if(!D) return;\n    var list = D.transactions.filter(function(t){\n      if(filter!=='all' && t.kind!==filter) return false;\n      return !query || ((t.note||'')+' '+catName(t.category)+' '+(t.person||'')).indexOf(query)>-1;\n    });\n    $('all').innerHTML = list.length ? list.map(txRow).join('') : '<div class=\"muted\" style=\"padding:16px;text-align:center\">ما في حركة مطابقة</div>';\n  }\n\n  function render(){\n    if (D.role === 'daughter') {\n      $('greet').textContent = 'أهلاً ' + (D.name||'');\n      $('nav').hidden = true;\n      document.querySelectorAll('[data-sec]').forEach(function(sec){ sec.hidden = sec.getAttribute('data-sec')!=='save'; });\n      $('goals').hidden = true; $('recurring').hidden = true;\n      $('wallet-full').innerHTML = '<div class=\"row\"><span class=\"sect\">محفظتي</span><b class=\"amt gold\" style=\"font-size:22px\">'+fmt(D.wallet.balance)+' ل.س</b></div>'\n        + '<div class=\"muted\" style=\"margin-top:6px\">صرفت هالشهر '+fmt(D.wallet.spent_month)+' ل.س</div>'\n        + (D.wallet.recent.length ? D.wallet.recent.map(function(w){\n            var name=catName(w.category);\n            return '<div class=\"tx\"><div class=\"row\" style=\"justify-content:flex-start;gap:11px\"><span class=\"dot\" style=\"background:rgba(236,202,125,.14);color:#ecca7d\">'+icon(name,20)+'</span>'\n              + '<span><b style=\"font-size:14px\">'+esc(w.note||name)+'</b><br><span class=\"muted\">'+esc(name)+' · '+esc((w.created_at||'').slice(5,10))+'</span></span></div>'\n              + '<b class=\"amt\" style=\"color:'+(w.kind==='credit'?'#7ee2a8':'#ff9d9d')+'\">'+(w.kind==='credit'?'+':'−')+fmt(w.amount)+' ل.س</b></div>';\n          }).join('') : '<div class=\"muted\" style=\"margin-top:10px\">ما في حركات بعد.</div>');\n      return;\n    }\n    var s = D.summary;\n    $('greet').textContent = 'أهلاً ' + (D.name||'');\n    $('rate').textContent = 'الدولار ' + fmt(D.rate) + ' ل.س';\n    $('m-cur').classList.toggle('on', monthOffset===0);\n    $('m-prev').classList.toggle('on', monthOffset===-1);\n    $('net-label').textContent = 'صافي ' + D.month_label;\n    var netEl = $('net');\n    netEl.style.color = s.net>=0 ? '#7ee2a8' : '#ff9d9d';\n    var t0=null, target=s.net;\n    function tick(ts){ if(!t0)t0=ts; var k=Math.min(1,(ts-t0)/1000);\n      var v=Math.round(target*(1-Math.pow(1-k,3)));\n      netEl.innerHTML = (v>=0?'+':'−')+fmt(Math.abs(v))+' <span style=\"font-size:16px\">ل.س</span>';\n      if(k<1) requestAnimationFrame(tick); }\n    requestAnimationFrame(tick);\n    $('net-sub').textContent = '≈ ' + (D.rate? (s.net/D.rate).toFixed(2):'0') + '$' + (s.income? ' · ادخرتوا '+Math.round(s.net/s.income*100)+'% من الدخل' : '');\n    var health = s.health;\n    $('health').innerHTML = health==null ? '' :\n      '<div style=\"margin-top:9px;display:inline-flex;align-items:center;gap:7px;background:rgba(126,226,168,.12);border:1px solid rgba(126,226,168,.4);color:#7ee2a8;border-radius:99px;padding:4px 11px;font-size:12px;font-weight:900\"><span style=\"width:8px;height:8px;border-radius:50%;background:#7ee2a8\"></span>الصحة المالية '+health+' من 100</div>';\n    var pct = s.income ? Math.max(0,Math.min(100,Math.round(s.net/s.income*100))) : 0;\n    var circ = 226, filled = Math.round(circ*pct/100);\n    $('ring').innerHTML = '<svg width=\"92\" height=\"92\" viewBox=\"0 0 92 92\"><circle cx=\"46\" cy=\"46\" r=\"36\" fill=\"none\" stroke=\"rgba(255,157,157,.7)\" stroke-width=\"11\"/>'\n      + '<circle cx=\"46\" cy=\"46\" r=\"36\" fill=\"none\" stroke=\"#7ee2a8\" stroke-width=\"11\" stroke-linecap=\"round\" stroke-dasharray=\"'+filled+' '+circ+'\" transform=\"rotate(-90 46 46)\"/>'\n      + '<text x=\"46\" y=\"43\" text-anchor=\"middle\" fill=\"#f6efdb\" font-size=\"15\" font-weight=\"900\">'+pct+'%</text>'\n      + '<text x=\"46\" y=\"58\" text-anchor=\"middle\" fill=\"#9fabcc\" font-size=\"9\">ادخار</text></svg>';\n    $('inc').textContent = fmt(s.income); $('exp').textContent = fmt(s.expense); $('daily').textContent = fmt(s.daily_avg);\n\n    $('insight').innerHTML = D.insight ?\n      '<div class=\"card\" style=\"background:linear-gradient(120deg,rgba(236,202,125,.2),rgba(122,162,232,.12));border-color:rgba(236,202,125,.45)\">'\n      + '<div class=\"row\"><b style=\"font-size:14px\">لمحة ذكية</b><span class=\"muted\">إيقاع الصرف</span></div>'\n      + '<div style=\"font-size:13.5px;margin-top:6px;line-height:1.8\">'+esc(D.insight)+'</div></div>' : '';\n\n    // wave\n    var days = D.last14 || [], max = Math.max.apply(null, days.map(function(d){return d.expense;}).concat([1]));\n    var pts = days.map(function(d,i){ return [8+i*(324/Math.max(1,days.length-1)), 84-(d.expense/max)*64]; });\n    var path = pts.map(function(p,i){ return (i?'L':'M')+p[0].toFixed(1)+','+p[1].toFixed(1); }).join(' ');\n    $('wave').innerHTML = '<svg viewBox=\"0 0 340 96\" style=\"width:100%;margin-top:10px\">'\n      + '<defs><linearGradient id=\"wg\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#ecca7d\" stop-opacity=\".5\"/><stop offset=\"1\" stop-color=\"#ecca7d\" stop-opacity=\"0\"/></linearGradient></defs>'\n      + '<path d=\"'+path+' L332,94 L8,94 Z\" fill=\"url(#wg)\"/>'\n      + '<path d=\"'+path+'\" fill=\"none\" stroke=\"#ecca7d\" stroke-width=\"3\" stroke-linecap=\"round\" stroke-dasharray=\"620\" stroke-dashoffset=\"620\" style=\"animation:draw 1.6s ease forwards\"/></svg>'\n      + '<div class=\"row\"><span class=\"muted\">أعلى يوم '+fmt(max)+' ل.س</span></div>';\n\n    // budget + wallet\n    if (D.budget > 0) {\n      var bp = Math.min(100, Math.round(s.expense/D.budget*100));\n      $('budget-card').innerHTML = '<div class=\"row\"><b style=\"font-size:14px\">الميزانية</b><span class=\"gold\" style=\"font-weight:900;font-size:13px\">'+bp+'%</span></div>'\n        + '<div class=\"bar\"><div class=\"fill\" style=\"width:'+bp+'%\"></div></div>'\n        + '<div class=\"muted\" style=\"margin-top:8px\">باقي '+fmt(Math.max(0,D.budget-s.expense))+' من '+fmt(D.budget)+' ل.س</div>';\n    } else {\n      $('budget-card').innerHTML = '<b style=\"font-size:14px\">الميزانية</b><div class=\"muted\" style=\"margin-top:8px;line-height:1.8\">ما في ميزانية شهرية محددة بعد، حددها من البوت بزر الميزانية.</div>';\n    }\n    $('wallet-card').innerHTML = '<div class=\"muted\">محفظة سالي</div>'\n      + '<div class=\"amt\" style=\"font-size:23px;font-weight:900;color:#ecca7d\">'+fmt(D.wallet.balance)+' <span style=\"font-size:12px\">ل.س</span></div>'\n      + '<div class=\"muted\">صرفت '+fmt(D.wallet.spent_month)+' هالشهر</div>';\n\n    // heatmap\n    var heat = $('heat'); heat.innerHTML='';\n    var hmax = Math.max.apply(null, D.heatmap.map(function(d){return d.expense;}).concat([1]));\n    D.heatmap.forEach(function(d){\n      var b=document.createElement('button'); b.className='day'; b.textContent=d.day;\n      var r = d.expense/hmax;\n      b.style.background = !d.expense ? 'rgba(255,255,255,.05)' : r<.25 ? 'rgba(126,226,168,.28)' : r<.5 ? 'rgba(236,202,125,.38)' : r<.75 ? 'rgba(240,164,90,.55)' : 'rgba(255,120,120,.62)';\n      if(d.today) b.style.outline='2px solid #ecca7d';\n      b.addEventListener('click',function(){\n        $('dayinfo').textContent = 'يوم '+d.day+': مصروف '+fmt(d.expense)+' ل.س'+(d.income?' · دخل '+fmt(d.income)+' ل.س':'');\n        if(navigator.vibrate)navigator.vibrate(8);\n      });\n      heat.appendChild(b);\n    });\n\n    $('recent').innerHTML = D.transactions.slice(0,5).map(txRow).join('') || '<div class=\"muted\" style=\"padding:14px;text-align:center\">ما في حركات هالشهر بعد</div>';\n    renderAll();\n\n    // donut + legend + bubbles\n    var cats = D.categories, total = cats.reduce(function(a,c){return a+c.value;},0) || 1;\n    var off=0, C=276, segs='';\n    cats.slice(0,6).forEach(function(c,i){\n      var len = c.value/total*C;\n      segs += '<circle cx=\"59\" cy=\"59\" r=\"44\" fill=\"none\" stroke=\"'+COLORS[i%COLORS.length]+'\" stroke-width=\"15\" stroke-dasharray=\"'+len.toFixed(1)+' '+C+'\" stroke-dashoffset=\"'+(-off).toFixed(1)+'\" transform=\"rotate(-90 59 59)\"/>';\n      off += len;\n    });\n    var legend = cats.slice(0,6).map(function(c,i){\n      return '<div class=\"row\" style=\"padding:5px 0\"><span style=\"font-size:13px\"><span style=\"display:inline-block;width:10px;height:10px;border-radius:3px;background:'+COLORS[i%COLORS.length]+';margin-inline-end:7px\"></span>'+esc(catName(c.name))+'</span><b class=\"amt\" style=\"font-size:13px\">'+fmt(c.value)+'</b></div>';\n    }).join('');\n    $('donut').innerHTML = '<svg width=\"118\" height=\"118\" viewBox=\"0 0 118 118\" style=\"flex:none\">'+segs\n      + '<text x=\"59\" y=\"56\" text-anchor=\"middle\" fill=\"#f6efdb\" font-size=\"16\" font-weight=\"900\">'+fmt(s.expense)+'</text>'\n      + '<text x=\"59\" y=\"72\" text-anchor=\"middle\" fill=\"#9fabcc\" font-size=\"10\">ل.س هالشهر</text></svg>'\n      + '<div style=\"flex:1\">'+(legend||'<div class=\"muted\">ما في مصروف بعد</div>')+'</div>';\n    var pos=[[16,8],[128,34],[52,118],[196,124],[238,6],[150,128]];\n    $('bubbles').innerHTML = cats.slice(0,6).map(function(c,i){\n      var size = 52 + Math.round(56*Math.sqrt(c.value/(cats[0]?cats[0].value:1)));\n      return '<span style=\"position:absolute;top:'+pos[i][1]+'px;inset-inline-start:'+pos[i][0]+'px;width:'+size+'px;height:'+size+'px;border-radius:50%;background:radial-gradient(circle at 35% 30%,'+COLORS[i%COLORS.length]+'cc,'+COLORS[i%COLORS.length]+'66);color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:900;font-size:11px;text-align:center;padding:4px\">'\n        + esc(catName(c.name)) + '<span class=\"amt\">'+fmt(c.value)+'</span></span>';\n    }).join('');\n\n    // compare + people\n    var prev = D.prev_expense, diff = prev ? Math.round((s.expense-prev)/prev*100) : null;\n    $('compare').innerHTML = '<div class=\"row\"><span class=\"sect\">مقارنة بالشهر الماضي</span>'\n      + (diff==null?'':'<span style=\"color:'+(diff<=0?'#7ee2a8':'#ff9d9d')+';font-weight:900\">'+(diff<=0?'أقل بـ':'أكتر بـ')+Math.abs(diff)+'%</span>') + '</div>'\n      + '<div style=\"margin-top:13px\"><div class=\"row\"><span class=\"muted\">الشهر الماضي</span><b class=\"amt\">'+fmt(prev)+' ل.س</b></div>'\n      + '<div class=\"bar\"><div class=\"fill\" style=\"width:'+(prev?100:0)+'%;opacity:.45\"></div></div>'\n      + '<div class=\"row\" style=\"margin-top:11px\"><span class=\"muted\">هالشهر</span><b class=\"amt\">'+fmt(s.expense)+' ل.س</b></div>'\n      + '<div class=\"bar\"><div class=\"fill\" style=\"width:'+(prev?Math.min(100,Math.round(s.expense/prev*100)):0)+'%\"></div></div></div>'\n      + '<div class=\"row\" style=\"margin-top:15px;gap:9px\">'\n      + D.people.map(function(p){ return '<div class=\"stat\"><div class=\"muted\">مصروف '+esc(p.name)+'</div><div class=\"amt\" style=\"font-weight:900;margin-top:2px\">'+fmt(p.value)+'</div></div>'; }).join('')\n      + '</div>';\n\n    // forecast\n    if (D.forecast != null && monthOffset===0) {\n      var over = D.budget>0 && D.forecast>D.budget;\n      $('forecast').innerHTML = '<div class=\"row\"><span class=\"sect\">توقع نهاية الشهر</span><span style=\"color:'+(over?'#ff9d9d':'#7ee2a8')+';font-weight:900\">'+(D.budget?(over?'فوق الميزانية':'ضمن الميزانية'):'حسب الإيقاع الحالي')+'</span></div>'\n        + '<div style=\"margin-top:10px;font-size:14px;line-height:1.9\">إذا كمل الإيقاع الحالي، مصروف الشهر بيخلص حوالى <b class=\"amt gold\">'+fmt(D.forecast)+' ل.س</b>'\n        + (D.budget ? ' من ميزانية '+fmt(D.budget)+' ل.س.' : '.') + '</div>';\n    } else { $('forecast').innerHTML = '<span class=\"sect\">توقع نهاية الشهر</span><div class=\"muted\" style=\"margin-top:8px\">بيظهر للشهر الحالي بس.</div>'; }\n\n    // goals\n    $('goals').innerHTML = '<span class=\"sect\">أهداف الادخار</span>' + (D.goals.length ? D.goals.map(function(g){\n      var gp = g.target ? Math.min(100,Math.round(g.saved/g.target*100)) : 0;\n      return '<div style=\"margin-top:14px\"><div class=\"row\"><b>'+esc(g.name)+'</b><span class=\"muted amt\">'+fmt(g.saved)+' من '+fmt(g.target)+' · '+gp+'%</span></div>'\n        + '<div class=\"bar\"><div class=\"fill\" style=\"width:'+gp+'%\"></div></div></div>';\n    }).join('') : '<div class=\"muted\" style=\"margin-top:10px;line-height:1.8\">ما في أهداف ادخار بعد، أنشئ أول هدف من البوت بزر الادخار.</div>');\n\n    $('recurring').innerHTML = '<span class=\"sect\">استحقاقات قادمة</span>' + (D.recurring.length ? D.recurring.map(function(r){\n      return '<div class=\"tx\"><span><b style=\"font-size:14px\">'+esc(r.name)+'</b><br><span class=\"muted\">'+esc(r.next_due||'')+'</span></span><b class=\"amt\">'+fmt(r.syp)+' ل.س</b></div>';\n    }).join('') : '<div class=\"muted\" style=\"margin-top:10px\">ما في استحقاقات مسجلة.</div>');\n\n    $('wallet-full').innerHTML = '<div class=\"row\"><span class=\"sect\">محفظة سالي</span><b class=\"amt gold\" style=\"font-size:19px\">'+fmt(D.wallet.balance)+' ل.س</b></div>'\n      + (D.wallet.recent.length ? D.wallet.recent.map(function(w){\n          var name=catName(w.category);\n          return '<div class=\"tx\"><div class=\"row\" style=\"justify-content:flex-start;gap:11px\"><span class=\"dot\" style=\"background:rgba(236,202,125,.14);color:#ecca7d\">'+icon(name,20)+'</span>'\n            + '<span><b style=\"font-size:14px\">'+esc(w.note||name)+'</b><br><span class=\"muted\">'+esc(name)+' · '+esc((w.created_at||'').slice(5,10))+'</span></span></div>'\n            + '<b class=\"amt\" style=\"color:'+(w.kind==='credit'?'#7ee2a8':'#ff9d9d')+'\">'+(w.kind==='credit'?'+':'−')+fmt(w.amount)+' ل.س</b></div>';\n        }).join('') : '<div class=\"muted\" style=\"margin-top:10px\">ما في حركات محفظة بعد.</div>');\n  }\n\n  function load(){\n    $('loading').hidden=false; $('error').hidden=true; $('main').hidden=true; $('nav').hidden=true;\n    fetch('/api/dashboard?offset='+monthOffset, {headers:{'Authorization':'Bearer '+token}})\n      .then(function(r){ return r.json().then(function(j){ if(!r.ok) throw new Error(j.error||'خطأ'); return j; }); })\n      .then(function(j){\n        D=j; $('loading').hidden=true; $('main').hidden=false; $('nav').hidden=false; render();\n      })\n      .catch(function(e){\n        $('loading').hidden=true; $('error').hidden=false;\n        $('errmsg').textContent = e.message==='unauthorized'\n          ? 'الرابط منتهي أو غير صالح. ارجع للبوت واكبس «لوحة العائلة» من جديد.'\n          : 'صار خلل مؤقت، جرّب مرة تانية بعد شوي.';\n      });\n  }\n  load();\n})();\n</script>\n</body>\n</html>\n";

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

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") {
      return Response.json({ ok: true, service: "family-finance-miniapp" });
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

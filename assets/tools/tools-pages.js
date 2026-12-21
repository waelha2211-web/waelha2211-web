/* منطق واجهات الأدوات — يعمل كاملاً داخل متصفح الزائر، دون أي إرسال لخادم. */
(function () {
  'use strict';
  var UI = window.ToolsUI, C = window.ToolsCore, $ = UI.$;
  var tool = document.body.getAttribute('data-tool');

  function num(id) { var v = parseFloat(String($(id).value).replace(',', '.')); return v; }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  /* ---------- ضغط وتحويل الصور ---------- */
  if (tool === 'image') {
    var files = [], results = [];
    $('quality').addEventListener('input', function () { $('qualityVal').textContent = this.value + '٪'; });
    $('pick').addEventListener('change', function () { addFiles(this.files); this.value = ''; });
    var drop = $('drop');
    ['dragover', 'dragenter'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (e) { addFiles(e.dataTransfer.files); });
    function addFiles(list) {
      UI.showError('error', '');
      Array.prototype.forEach.call(list, function (f) {
        if (!/^image\//.test(f.type)) { UI.showError('error', 'الملف «' + f.name + '» ليس صورة، تم تجاهله.'); return; }
        files.push(f);
      });
      renderList();
    }
    function renderList() {
      $('fileList').innerHTML = files.map(function (f, i) {
        return '<div class="file-row"><img alt="" src="' + URL.createObjectURL(f) + '"><div class="file-meta"><b>' + esc(f.name) + '</b><span>' + UI.formatBytes(f.size) + '</span></div>' +
          '<div class="mini"><button type="button" data-del="' + i + '" aria-label="حذف الصورة">✕</button></div></div>';
      }).join('');
      Array.prototype.forEach.call($('fileList').querySelectorAll('[data-del]'), function (b) {
        b.addEventListener('click', function () { files.splice(+b.getAttribute('data-del'), 1); renderList(); });
      });
    }
    $('process').addEventListener('click', function () {
      UI.showError('error', ''); $('result').innerHTML = ''; results = [];
      if (!files.length) { UI.showError('error', 'اختر صورة واحدة على الأقل أولاً.'); return; }
      var fmt = $('format').value, q = +$('quality').value / 100;
      var maxW = num('maxWidth'), maxH = num('maxHeight'), pct = num('percent');
      var chain = Promise.resolve();
      files.forEach(function (f, i) {
        chain = chain.then(function () { return convert(f, fmt, q, maxW, maxH, pct); }).then(function (r) { results[i] = r; });
      });
      chain.then(showResults).catch(function (e) { UI.showError('error', e.message); });
    });
    function convert(file, fmt, q, maxW, maxH, pct) {
      return UI.loadImage(file).then(function (loaded) {
        var w = loaded.width, h = loaded.height;
        if (pct > 0 && pct !== 100) { w = Math.round(w * pct / 100); h = Math.round(h * pct / 100); }
        if (maxW > 0 && w > maxW) { h = Math.round(h * maxW / w); w = maxW; }
        if (maxH > 0 && h > maxH) { w = Math.round(w * maxH / h); h = maxH; }
        w = Math.max(1, w); h = Math.max(1, h);
        var canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h;
        var ctx = canvas.getContext('2d');
        if (fmt === 'image/jpeg') { ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, w, h); }
        ctx.drawImage(loaded.img, 0, 0, w, h);
        return UI.canvasBlob(canvas, fmt, fmt === 'image/png' ? undefined : q).then(function (blob) {
          var ext = fmt === 'image/png' ? 'png' : fmt === 'image/webp' ? 'webp' : 'jpg';
          return { blob: blob, name: file.name.replace(/\.[^.]+$/, '') + '-مضغوطة.' + ext, before: file.size, after: blob.size, w: w, h: h, ow: loaded.width, oh: loaded.height };
        });
      });
    }
    function showResults() {
      var totalB = 0, totalA = 0;
      var html = '<h3>النتيجة جاهزة ✓</h3>' + results.map(function (r, i) {
        totalB += r.before; totalA += r.after;
        var saved = r.before ? Math.round((1 - r.after / r.before) * 100) : 0;
        return '<div class="file-row"><img alt="معاينة النتيجة" src="' + URL.createObjectURL(r.blob) + '"><div class="file-meta"><b>' + esc(r.name) + '</b>' +
          '<span>' + r.ow + '×' + r.oh + ' ← ' + r.w + '×' + r.h + ' · الحجم: ' + UI.formatBytes(r.before) + ' ← <b>' + UI.formatBytes(r.after) + '</b>' + (saved > 0 ? ' (وفّرت ' + saved + '٪)' : '') + '</span></div>' +
          '<div class="mini"><button type="button" data-dl="' + i + '">تنزيل</button></div></div>';
      }).join('');
      html += '<p class="note">المجموع: ' + UI.formatBytes(totalB) + ' ← ' + UI.formatBytes(totalA) + '</p>' +
        (results.length > 1 ? '<div class="actions"><button class="button primary" type="button" id="dlAll">تنزيل الكل</button></div>' : '');
      $('result').innerHTML = html;
      Array.prototype.forEach.call($('result').querySelectorAll('[data-dl]'), function (b) {
        b.addEventListener('click', function () { var r = results[+b.getAttribute('data-dl')]; UI.download(r.blob, r.name); });
      });
      var all = $('dlAll');
      if (all) all.addEventListener('click', function () {
        results.forEach(function (r, i) { setTimeout(function () { UI.download(r.blob, r.name); }, i * 450); });
      });
    }
  }

  /* ---------- صور إلى PDF ---------- */
  if (tool === 'pdf') {
    var items = [];
    $('pick').addEventListener('change', function () { add(this.files); this.value = ''; });
    var drop2 = $('drop');
    ['dragover', 'dragenter'].forEach(function (ev) { drop2.addEventListener(ev, function (e) { e.preventDefault(); drop2.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop2.addEventListener(ev, function (e) { e.preventDefault(); drop2.classList.remove('over'); }); });
    drop2.addEventListener('drop', function (e) { add(e.dataTransfer.files); });
    function add(list) {
      UI.showError('error', '');
      Array.prototype.forEach.call(list, function (f) {
        if (!/^image\//.test(f.type)) { UI.showError('error', 'الملف «' + f.name + '» ليس صورة، تم تجاهله.'); return; }
        items.push(f);
      });
      render();
    }
    function render() {
      $('fileList').innerHTML = items.map(function (f, i) {
        return '<div class="file-row"><img alt="" src="' + URL.createObjectURL(f) + '"><div class="file-meta"><b>' + esc(f.name) + '</b><span>صفحة ' + (i + 1) + ' · ' + UI.formatBytes(f.size) + '</span></div>' +
          '<div class="mini"><button type="button" data-up="' + i + '" aria-label="تقديم">↑</button><button type="button" data-down="' + i + '" aria-label="تأخير">↓</button><button type="button" data-del="' + i + '" aria-label="حذف">✕</button></div></div>';
      }).join('');
      function bind(attr, fn) {
        Array.prototype.forEach.call($('fileList').querySelectorAll('[' + attr + ']'), function (b) {
          b.addEventListener('click', function () { fn(+b.getAttribute(attr)); render(); });
        });
      }
      bind('data-del', function (i) { items.splice(i, 1); });
      bind('data-up', function (i) { if (i > 0) { var t = items[i - 1]; items[i - 1] = items[i]; items[i] = t; } });
      bind('data-down', function (i) { if (i < items.length - 1) { var t = items[i + 1]; items[i + 1] = items[i]; items[i] = t; } });
    }
    $('make').addEventListener('click', function () {
      UI.showError('error', ''); $('result').innerHTML = '';
      if (!items.length) { UI.showError('error', 'أضف صورة واحدة على الأقل أولاً.'); return; }
      var pages = [], chain = Promise.resolve();
      items.forEach(function (f) {
        chain = chain.then(function () { return UI.loadImage(f); }).then(function (loaded) {
          var scale = Math.min(1, 2000 / Math.max(loaded.width, loaded.height));
          var w = Math.max(1, Math.round(loaded.width * scale)), h = Math.max(1, Math.round(loaded.height * scale));
          var canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h;
          var ctx = canvas.getContext('2d'); ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, w, h);
          ctx.drawImage(loaded.img, 0, 0, w, h);
          return UI.canvasBlob(canvas, 'image/jpeg', 0.88).then(function (blob) {
            return blob.arrayBuffer().then(function (buf) { pages.push({ jpeg: new Uint8Array(buf), width: w, height: h }); });
          });
        });
      });
      chain.then(function () {
        var bytes = window.PdfCore.buildPdf(pages, { page: $('pageSize').value });
        var blob = new Blob([bytes], { type: 'application/pdf' });
        UI.download(blob, 'صور-وائل.pdf');
        $('result').innerHTML = '<h3>تم إنشاء PDF ✓</h3><p class="note">' + pages.length + ' صفحة · الحجم ' + UI.formatBytes(blob.size) + ' · نُزّل على جهازك مباشرة.</p>';
      }).catch(function (e) { UI.showError('error', e.message); });
    });
  }

  /* ---------- QR ---------- */
  if (tool === 'qr') {
    var mode = 'text', lastCanvas = null;
    Array.prototype.forEach.call(document.querySelectorAll('.tabs button'), function (b) {
      b.addEventListener('click', function () {
        mode = b.getAttribute('data-mode');
        Array.prototype.forEach.call(document.querySelectorAll('.tabs button'), function (x) { x.setAttribute('aria-selected', x === b ? 'true' : 'false'); });
        ['text', 'wifi'].forEach(function (m) { $('pane-' + m).hidden = m !== mode; });
      });
    });
    function wifiEscape(s) { return String(s).replace(/([\\;,":])/g, '\\$1'); }
    function payload() {
      if (mode === 'wifi') {
        var ssid = $('ssid').value.trim();
        if (!ssid) throw new Error('اكتب اسم شبكة Wi-Fi أولاً.');
        var sec = $('security').value, pass = $('wifiPass').value;
        return 'WIFI:T:' + sec + ';S:' + wifiEscape(ssid) + ';' + (sec === 'nopass' ? '' : 'P:' + wifiEscape(pass) + ';') + ($('hiddenNet').checked ? 'H:true;' : '') + ';';
      }
      var t = $('qrText').value.trim();
      if (!t) throw new Error('اكتب رابطاً أو نصاً أولاً.');
      return t;
    }
    $('make').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        var data = payload();
        var qr = window.QRCodeGen.toMatrix(data);
        var quiet = 4, scale = Math.max(4, Math.floor(640 / (qr.size + quiet * 2)));
        var canvas = document.createElement('canvas');
        canvas.width = canvas.height = (qr.size + quiet * 2) * scale;
        var ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = $('qrColor').value || '#0a1830';
        for (var y = 0; y < qr.size; y++) for (var x = 0; x < qr.size; x++)
          if (qr.modules[y][x]) ctx.fillRect((x + quiet) * scale, (y + quiet) * scale, scale, scale);
        lastCanvas = canvas;
        $('qrOut').innerHTML = ''; $('qrOut').appendChild(canvas);
        $('dl').disabled = false;
        $('result').innerHTML = '<h3>رمز QR جاهز ✓</h3><p class="note">وُلّد على جهازك دون إرسال النص لأي خادم. جرّب مسحه بكاميرا الهاتف قبل الطباعة.</p>';
      } catch (e) { UI.showError('error', e.message); }
    });
    $('dl').addEventListener('click', function () {
      if (!lastCanvas) return;
      UI.canvasBlob(lastCanvas, 'image/png').then(function (b) { UI.download(b, 'qr-وائل.png'); });
    });
  }

  /* ---------- تنظيف النص ---------- */
  if (tool === 'text') {
    function updateStats() {
      var s = C.textStats($('input').value);
      $('stats').innerHTML =
        [['كلمة', s.words], ['حرف', s.characters], ['حرف دون مسافات', s.charactersNoSpaces], ['سطر', s.lines], ['جملة', s.sentences], ['فقرة', s.paragraphs]]
          .map(function (p) { return '<div class="stat"><b>' + p[1] + '</b><span>' + p[0] + '</span></div>'; }).join('');
    }
    $('input').addEventListener('input', updateStats); updateStats();
    $('clean').addEventListener('click', function () {
      UI.showError('error', '');
      if (!$('input').value.trim()) { UI.showError('error', 'الصق نصاً أولاً.'); return; }
      var out = C.cleanArabicText($('input').value, {
        collapseSpaces: $('optSpaces').checked,
        collapseBlankLines: $('optLines').checked,
        removeDiacritics: $('optDiacritics').checked,
        normalizeHamza: $('optHamza').checked,
        normalizeYaa: $('optYa').checked,
        normalizeTaaMarbuta: $('optTa').checked
      });
      if ($('optDigits').value !== 'keep') out = C.convertDigits(out, $('optDigits').value);
      $('output').value = out;
      $('result').innerHTML = '<h3>تم التنظيف ✓</h3><p class="note">النتيجة في المربع الأسفل، جاهزة للنسخ.</p>';
    });
    $('copyOut').addEventListener('click', function () {
      if (!$('output').value) { UI.showError('error', 'لا توجد نتيجة بعد — نظّف النص أولاً.'); return; }
      UI.copyText($('output').value, this);
    });
  }

  /* ---------- المال والتفقيط ---------- */
  if (tool === 'money') {
    $('tafqeetBtn').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        var amount = num('amount');
        if (!isFinite(amount)) throw new Error('اكتب مبلغاً صحيحاً بالأرقام.');
        var words = C.tafqeet(amount);
        $('result').innerHTML = '<h3>المبلغ مكتوباً</h3><p class="big-output">' + esc(words) + '</p>' +
          '<div class="actions"><button class="button gold" type="button" id="copyWords">نسخ التفقيط</button></div>';
        $('copyWords').addEventListener('click', function () { UI.copyText(words, this); });
      } catch (e) { UI.showError('error', e.message); }
    });
    function lira(from) {
      UI.showError('error', '');
      var v = num(from === 'old' ? 'oldLira' : 'newLira');
      if (!isFinite(v) || v < 0) { UI.showError('error', 'اكتب مبلغاً صحيحاً للتحويل.'); return; }
      var converted = C.convertLira(v, from);
      if (from === 'old') $('newLira').value = converted; else $('oldLira').value = converted;
      $('result').innerHTML = '<h3>نتيجة التحويل</h3><p class="big-output">' + C.formatNumber(v) + ' ليرة ' + (from === 'old' ? 'قديمة' : 'جديدة') +
        ' = ' + C.formatNumber(converted) + ' ليرة ' + (from === 'old' ? 'جديدة' : 'قديمة') + '</p>';
    }
    $('fromOld').addEventListener('click', function () { lira('old'); });
    $('fromNew').addEventListener('click', function () { lira('new'); });
    $('discountBtn').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        var d = C.discount(num('price'), num('percent'));
        $('result').innerHTML = '<h3>نتيجة الخصم</h3><p class="big-output">السعر بعد الخصم: ' + C.formatNumber(d.finalPrice) + ' ليرة</p>' +
          '<p class="note">قيمة الخصم: ' + C.formatNumber(d.discountAmount) + ' ليرة</p>';
      } catch (e) { UI.showError('error', e.message); }
    });
    $('installBtn').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        var r = C.installment(num('iPrice'), num('down') || 0, Math.round(num('months')), num('rate') || 0);
        $('result').innerHTML = '<h3>نتيجة التقسيط</h3><p class="big-output">القسط الشهري: ' + C.formatNumber(r.monthly) + ' ليرة</p>' +
          '<p class="note">المموّل: ' + C.formatNumber(r.financed) + ' · مجموع ما يُدفع مع الدفعة الأولى: ' + C.formatNumber(r.total) +
          (r.totalInterest > 0 ? ' · مجموع الفائدة: ' + C.formatNumber(r.totalInterest) : '') + ' ليرة</p>';
      } catch (e) { UI.showError('error', e.message); }
    });
  }

  /* ---------- العمر والتواريخ ---------- */
  if (tool === 'dates') {
    var today = new Date().toISOString().slice(0, 10);
    $('onDate').value = today; $('toDate').value = today; $('hijriDate').value = today;
    $('ageBtn').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        if (!$('birth').value) throw new Error('اختر تاريخ الولادة أولاً.');
        var a = C.ageBetween($('birth').value, $('onDate').value || today);
        $('result').innerHTML = '<h3>العمر الدقيق</h3><p class="big-output">' + a.years + ' سنة و' + a.months + ' شهر و' + a.days + ' يوم</p>' +
          '<p class="note">مجموع الأيام منذ الولادة: ' + C.formatNumber(a.totalDays, 0) + ' يوم</p>';
      } catch (e) { UI.showError('error', e.message); }
    });
    $('diffBtn').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        if (!$('fromDate').value || !$('toDate').value) throw new Error('اختر التاريخين أولاً.');
        var d = C.dateDiff($('fromDate').value, $('toDate').value);
        $('result').innerHTML = '<h3>الفرق بين التاريخين</h3><p class="big-output">' + d.years + ' سنة و' + d.months + ' شهر و' + d.restDays + ' يوم</p>' +
          '<p class="note">المجموع: ' + C.formatNumber(Math.abs(d.days), 0) + ' يوم (' + Math.floor(Math.abs(d.days) / 7) + ' أسبوع و' + (Math.abs(d.days) % 7) + ' يوم)' +
          (d.days < 0 ? ' — التاريخ الثاني قبل الأول.' : '') + '</p>';
      } catch (e) { UI.showError('error', e.message); }
    });
    $('hijriBtn').addEventListener('click', function () {
      UI.showError('error', '');
      try {
        if (!$('hijriDate').value) throw new Error('اختر تاريخاً ميلادياً أولاً.');
        $('result').innerHTML = '<h3>التاريخ الهجري المقابل</h3><p class="big-output">' + esc(C.toHijri($('hijriDate').value)) + '</p>' +
          '<p class="note">تقويم هجري حسابي (أم القرى)؛ قد يختلف يوماً عن الرؤية الشرعية.</p>';
      } catch (e) { UI.showError('error', e.message); }
    });
  }
})();

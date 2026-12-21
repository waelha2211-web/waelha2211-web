/* مساعدات مشتركة لصفحات الأدوات — كلها محلية في متصفح الزائر. */
(function () {
  'use strict';
  function $(id) { return document.getElementById(id); }
  function showError(id, msg) { var e = $(id); if (e) e.textContent = msg || ''; }
  function formatBytes(n) {
    if (!isFinite(n)) return '—';
    if (n < 1024) return n + ' بايت';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' كيلوبايت';
    return (n / 1024 / 1024).toFixed(2) + ' ميغابايت';
  }
  function download(blob, name) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }
  function copyText(text, btn) {
    function done() { if (btn) { var t = btn.textContent; btn.textContent = 'تم النسخ ✓'; setTimeout(function () { btn.textContent = t; }, 1800); } }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { fallback(); });
    else fallback();
    function fallback() {
      var ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); done(); } catch (e) { /* يبقى النص ظاهراً للنسخ اليدوي */ }
      ta.remove();
    }
  }
  function loadImage(file) {
    return new Promise(function (resolve, reject) {
      if (!file || !/^image\//.test(file.type)) { reject(new Error('الملف «' + (file ? file.name : '') + '» ليس صورة. اختر صورة JPG أو PNG أو WebP.')); return; }
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () { resolve({ img: img, url: url, width: img.naturalWidth, height: img.naturalHeight }); };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error('تعذّرت قراءة الصورة «' + file.name + '». جرّب صورة أخرى.')); };
      img.src = url;
    });
  }
  function canvasBlob(canvas, type, quality) {
    return new Promise(function (resolve, reject) {
      canvas.toBlob(function (b) { b ? resolve(b) : reject(new Error('تعذّر إنشاء الملف الناتج في هذا المتصفح.')); }, type, quality);
    });
  }
  window.ToolsUI = { $: $, showError: showError, formatBytes: formatBytes, download: download, copyText: copyText, loadImage: loadImage, canvasBlob: canvasBlob };
})();

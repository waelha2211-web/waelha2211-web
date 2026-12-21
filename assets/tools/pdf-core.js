/* بناء PDF محلياً من صور JPEG — تنفيذ أصلي بلا مكتبات.
   pages: [{jpeg:Uint8Array,width,height}] بأبعاد البكسل.
   options: {page:'a4'|'image'} — A4 بنقاط 595×842 مع هوامش، أو صفحة بمقاس الصورة. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.PdfCore = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  function buildPdf(pages, options) {
    if (!pages || !pages.length) throw new Error('أضف صورة واحدة على الأقل قبل إنشاء PDF.');
    var mode = (options && options.page) || 'a4';
    var objects = []; // {body:Uint8Array}
    function add(body) { objects.push(body); return objects.length; }
    function enc(s) { return new TextEncoder().encode(s); }
    function concat(parts) {
      var len = 0, i;
      for (i = 0; i < parts.length; i++) len += parts[i].length;
      var out = new Uint8Array(len), off = 0;
      for (i = 0; i < parts.length; i++) { out.set(parts[i], off); off += parts[i].length; }
      return out;
    }
    // نحجز: 1=Catalog 2=Pages ثم لكل صفحة: Page, Content, Image
    add(null); add(null);
    var pageIds = [];
    pages.forEach(function (p, idx) {
      if (!p.jpeg || !p.jpeg.length || !p.width || !p.height) throw new Error('إحدى الصور غير صالحة لإنشاء PDF.');
      var pw, ph, x, y, w, h;
      if (mode === 'image') {
        var scale = Math.min(1, 1200 / Math.max(p.width, p.height));
        pw = Math.max(1, Math.round(p.width * scale)); ph = Math.max(1, Math.round(p.height * scale));
        x = 0; y = 0; w = pw; h = ph;
      } else {
        pw = 595; ph = 842; var m = 36;
        var s = Math.min((pw - 2 * m) / p.width, (ph - 2 * m) / p.height);
        w = p.width * s; h = p.height * s; x = (pw - w) / 2; y = (ph - h) / 2;
      }
      var imgId = objects.length + 3, contentId = objects.length + 2, pageId = objects.length + 1;
      pageIds.push(pageId);
      add(enc('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + pw + ' ' + ph + '] /Resources << /XObject << /Im' + idx + ' ' + imgId + ' 0 R >> >> /Contents ' + contentId + ' 0 R >>'));
      var stream = 'q ' + w.toFixed(2) + ' 0 0 ' + h.toFixed(2) + ' ' + x.toFixed(2) + ' ' + y.toFixed(2) + ' cm /Im' + idx + ' Do Q';
      add(concat([enc('<< /Length ' + stream.length + ' >>\nstream\n' + stream + '\nendstream')]));
      add(concat([
        enc('<< /Type /XObject /Subtype /Image /Width ' + p.width + ' /Height ' + p.height +
          ' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + p.jpeg.length + ' >>\nstream\n'),
        p.jpeg, enc('\nendstream')
      ]));
    });
    objects[0] = enc('<< /Type /Catalog /Pages 2 0 R >>');
    objects[1] = enc('<< /Type /Pages /Kids [' + pageIds.map(function (id) { return id + ' 0 R'; }).join(' ') + '] /Count ' + pageIds.length + ' >>');
    var parts = [enc('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n')], offsets = [0], pos = parts[0].length;
    objects.forEach(function (body, i) {
      offsets.push(pos);
      var head = enc((i + 1) + ' 0 obj\n'), tail = enc('\nendobj\n');
      parts.push(head, body, tail); pos += head.length + body.length + tail.length;
    });
    var xrefPos = pos;
    var xref = 'xref\n0 ' + (objects.length + 1) + '\n0000000000 65535 f \n';
    for (var i = 1; i <= objects.length; i++) xref += String(offsets[i]).padStart(10, '0') + ' 00000 n \n';
    xref += 'trailer\n<< /Size ' + (objects.length + 1) + ' /Root 1 0 R >>\nstartxref\n' + xrefPos + '\n%%EOF';
    parts.push(enc(xref));
    return concat(parts);
  }
  return { buildPdf: buildPdf };
});

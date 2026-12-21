/*
 * qrcode.js — تنفيذ محلي أصلي كُتب خصيصاً لهذا المشروع.
 * ليست مكتبة خارجية: لم تُنسخ من الإنترنت ولم تُحمَّل من أي مصدر.
 * توليد رموز QR بوضع Byte مع ترميز UTF-8، مستوى تصحيح الخطأ M،
 * الإصدارات 1 إلى 10 مع اختيار أصغر إصدار يتسع للنص تلقائياً.
 *
 * الاستخدام:
 *   var qr = QRCodeGen.toMatrix("https://example.com");
 *   // qr = { size, version, modules }  حيث modules صفوف من 0/1
 *   // (1 = وحدة داكنة) وبدون منطقة هادئة (quiet zone) حول الرمز.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module !== null && typeof module.exports === "object") {
    module.exports = api;
  } else {
    root.QRCodeGen = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MIN_VERSION = 1;
  var MAX_VERSION = 10;

  // جدول مستوى التصحيح M لكل إصدار:
  // [عدد كلمات تصحيح الخطأ في الكتلة، [[عدد الكتل، كلمات البيانات في الكتلة], ...]]
  // المجموعتان (إن وجدتا) هما كتل المجموعة الأولى ثم الثانية بحسب المواصفة.
  var EC_TABLE_M = {
    1: [10, [[1, 16]]],
    2: [16, [[1, 28]]],
    3: [26, [[1, 44]]],
    4: [18, [[2, 32]]],
    5: [24, [[2, 43]]],
    6: [16, [[4, 27]]],
    7: [18, [[4, 31]]],
    8: [22, [[2, 38], [2, 39]]],
    9: [22, [[3, 36], [2, 37]]],
    10: [26, [[4, 43], [1, 44]]]
  };

  // إحداثيات مراكز أنماط المحاذاة لكل إصدار.
  var ALIGNMENT_CENTERS = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50]
  };

  // بتات البقية (remainder bits) لكل إصدار من 1 إلى 10.
  var REMAINDER_BITS = [0, 7, 7, 7, 7, 7, 0, 0, 0, 0];

  // ---------- ترميز UTF-8 يدوياً (بدون اعتماد على TextEncoder) ----------
  function utf8Bytes(text) {
    var bytes = [];
    for (var i = 0; i < text.length; i++) {
      var code = text.charCodeAt(i);
      // زوج بديل (surrogate pair) لحرف خارج المستوى الأساسي
      if (code >= 0xd800 && code <= 0xdbff && i + 1 < text.length) {
        var low = text.charCodeAt(i + 1);
        if (low >= 0xdc00 && low <= 0xdfff) {
          code = 0x10000 + ((code - 0xd800) << 10) + (low - 0xdc00);
          i++;
        }
      }
      if (code < 0x80) {
        bytes.push(code);
      } else if (code < 0x800) {
        bytes.push(0xc0 | (code >> 6), 0x80 | (code & 0x3f));
      } else if (code < 0x10000) {
        bytes.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f));
      } else {
        bytes.push(
          0xf0 | (code >> 18),
          0x80 | ((code >> 12) & 0x3f),
          0x80 | ((code >> 6) & 0x3f),
          0x80 | (code & 0x3f)
        );
      }
    }
    return bytes;
  }

  // ---------- حسابات الحقل المنتهي GF(256) لتصحيح Reed-Solomon ----------
  var GF_EXP = new Array(512);
  var GF_LOG = new Array(256);
  (function buildGfTables() {
    var x = 1;
    for (var i = 0; i < 255; i++) {
      GF_EXP[i] = x;
      GF_LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11d; // كثير الحدود البدائي x^8+x^4+x^3+x^2+1
    }
    for (var j = 255; j < 512; j++) GF_EXP[j] = GF_EXP[j - 255];
  })();

  function gfMultiply(a, b) {
    if (a === 0 || b === 0) return 0;
    return GF_EXP[GF_LOG[a] + GF_LOG[b]];
  }

  // كثير حدود المولّد لدرجة معينة من تصحيح الخطأ.
  function reedSolomonDivisor(degree) {
    var result = [];
    for (var i = 0; i < degree - 1; i++) result.push(0);
    result.push(1);
    var root = 1;
    for (var d = 0; d < degree; d++) {
      for (var j = 0; j < result.length; j++) {
        result[j] = gfMultiply(result[j], root);
        if (j + 1 < result.length) result[j] ^= result[j + 1];
      }
      root = gfMultiply(root, 0x02);
    }
    return result;
  }

  // باقي قسمة البيانات على كثير حدود المولّد = كلمات تصحيح الخطأ.
  function reedSolomonRemainder(data, divisor) {
    var result = [];
    for (var i = 0; i < divisor.length; i++) result.push(0);
    for (var k = 0; k < data.length; k++) {
      var factor = data[k] ^ result.shift();
      result.push(0);
      for (var j = 0; j < divisor.length; j++) {
        result[j] ^= gfMultiply(divisor[j], factor);
      }
    }
    return result;
  }

  // ---------- بناء كلمات البيانات ----------
  function dataCapacityCodewords(version) {
    var groups = EC_TABLE_M[version][1];
    var total = 0;
    for (var i = 0; i < groups.length; i++) total += groups[i][0] * groups[i][1];
    return total;
  }

  function charCountBits(version) {
    // وضع Byte: 8 بتات للإصدارات 1-9، و16 بتاً للإصدارات 10-26.
    return version <= 9 ? 8 : 16;
  }

  function maxPayloadBytes(version) {
    var bits = dataCapacityCodewords(version) * 8 - 4 - charCountBits(version);
    return Math.floor(bits / 8);
  }

  function chooseVersion(byteLength) {
    for (var v = MIN_VERSION; v <= MAX_VERSION; v++) {
      if (byteLength <= maxPayloadBytes(v)) return v;
    }
    return -1;
  }

  function buildDataCodewords(bytes, version) {
    var capacityBits = dataCapacityCodewords(version) * 8;
    var bits = [];
    function appendBits(value, length) {
      for (var i = length - 1; i >= 0; i--) bits.push((value >>> i) & 1);
    }
    appendBits(0x4, 4); // مؤشر وضع Byte = 0100
    appendBits(bytes.length, charCountBits(version));
    for (var i = 0; i < bytes.length; i++) appendBits(bytes[i], 8);
    // إنهاء (terminator) ثم محاذاة لحد البايت ثم بايتات الحشو المتناوبة.
    var terminator = Math.min(4, capacityBits - bits.length);
    for (var t = 0; t < terminator; t++) bits.push(0);
    while (bits.length % 8 !== 0) bits.push(0);
    var padBytes = [0xec, 0x11];
    for (var p = 0; bits.length < capacityBits; p++) {
      appendBits(padBytes[p % 2], 8);
    }
    var codewords = [];
    for (var b = 0; b < bits.length; b += 8) {
      var value = 0;
      for (var k = 0; k < 8; k++) value = (value << 1) | bits[b + k];
      codewords.push(value);
    }
    return codewords;
  }

  // تقسيم البيانات إلى كتل، حساب التصحيح لكل كتلة، ثم التشابك (interleaving).
  function buildFinalBits(dataCodewords, version) {
    var ecPerBlock = EC_TABLE_M[version][0];
    var groups = EC_TABLE_M[version][1];
    var divisor = reedSolomonDivisor(ecPerBlock);
    var blocks = [];
    var offset = 0;
    for (var g = 0; g < groups.length; g++) {
      for (var n = 0; n < groups[g][0]; n++) {
        var blockData = dataCodewords.slice(offset, offset + groups[g][1]);
        offset += groups[g][1];
        blocks.push({
          data: blockData,
          ec: reedSolomonRemainder(blockData, divisor)
        });
      }
    }
    var result = [];
    var maxDataLength = 0;
    var i, b;
    for (b = 0; b < blocks.length; b++) {
      if (blocks[b].data.length > maxDataLength) maxDataLength = blocks[b].data.length;
    }
    for (i = 0; i < maxDataLength; i++) {
      for (b = 0; b < blocks.length; b++) {
        if (i < blocks[b].data.length) result.push(blocks[b].data[i]);
      }
    }
    for (i = 0; i < ecPerBlock; i++) {
      for (b = 0; b < blocks.length; b++) result.push(blocks[b].ec[i]);
    }
    var bits = [];
    for (i = 0; i < result.length; i++) {
      for (var k = 7; k >= 0; k--) bits.push((result[i] >>> k) & 1);
    }
    for (i = 0; i < REMAINDER_BITS[version - 1]; i++) bits.push(0);
    return bits;
  }

  // ---------- رسم المصفوفة ----------
  function makeMatrix(size) {
    var modules = [];
    var isFunction = [];
    for (var y = 0; y < size; y++) {
      var row = [];
      var frow = [];
      for (var x = 0; x < size; x++) {
        row.push(0);
        frow.push(false);
      }
      modules.push(row);
      isFunction.push(frow);
    }
    return { modules: modules, isFunction: isFunction };
  }

  function setFunction(matrix, x, y, dark) {
    if (x < 0 || y < 0 || x >= matrix.modules.length || y >= matrix.modules.length) return;
    matrix.modules[y][x] = dark ? 1 : 0;
    matrix.isFunction[y][x] = true;
  }

  function drawFunctionPatterns(matrix, version) {
    var size = matrix.modules.length;
    var i, x, y;
    // أنماط التوقيت (timing) على الصف والعمود 6.
    for (i = 0; i < size; i++) {
      setFunction(matrix, i, 6, i % 2 === 0);
      setFunction(matrix, 6, i, i % 2 === 0);
    }
    // أنماط البحث الثلاثة (finder) مع الفاصل حولها.
    drawFinder(matrix, 3, 3);
    drawFinder(matrix, size - 4, 3);
    drawFinder(matrix, 3, size - 4);
    // أنماط المحاذاة (alignment)، مع تخطي ما يتداخل مع أنماط البحث.
    var centers = ALIGNMENT_CENTERS[version];
    for (var a = 0; a < centers.length; a++) {
      for (var b = 0; b < centers.length; b++) {
        var isCorner =
          (a === 0 && b === 0) ||
          (a === 0 && b === centers.length - 1) ||
          (a === centers.length - 1 && b === 0);
        if (!isCorner) drawAlignment(matrix, centers[b], centers[a]);
      }
    }
    // حجز مواضع معلومات التنسيق والإصدار قبل وضع البيانات.
    drawFormatBits(matrix, 0);
    if (version >= 7) drawVersionBits(matrix, version);
  }

  function drawFinder(matrix, centerX, centerY) {
    for (var dy = -4; dy <= 4; dy++) {
      for (var dx = -4; dx <= 4; dx++) {
        var dist = Math.max(Math.abs(dx), Math.abs(dy));
        // الحلقة الخارجية والمربع الداخلي داكنان، وما بينهما والفاصل فاتحان.
        setFunction(matrix, centerX + dx, centerY + dy, dist !== 2 && dist !== 4);
      }
    }
  }

  function drawAlignment(matrix, centerX, centerY) {
    for (var dy = -2; dy <= 2; dy++) {
      for (var dx = -2; dx <= 2; dx++) {
        var dist = Math.max(Math.abs(dx), Math.abs(dy));
        setFunction(matrix, centerX + dx, centerY + dy, dist !== 1);
      }
    }
  }

  function getBit(value, index) {
    return ((value >>> index) & 1) !== 0;
  }

  // معلومات التنسيق: مستوى M مؤشره 00، ثم رقم القناع، مع BCH وقناع ثابت.
  function formatBitsValue(mask) {
    var data = (0x0 << 3) | mask; // 00 = مستوى التصحيح M
    var rem = data;
    for (var i = 0; i < 10; i++) {
      rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
    }
    return ((data << 10) | rem) ^ 0x5412;
  }

  function drawFormatBits(matrix, mask) {
    var size = matrix.modules.length;
    var bits = formatBitsValue(mask);
    var i;
    // النسخة الأولى حول نمط البحث العلوي الأيسر.
    for (i = 0; i <= 5; i++) setFunction(matrix, 8, i, getBit(bits, i));
    setFunction(matrix, 8, 7, getBit(bits, 6));
    setFunction(matrix, 8, 8, getBit(bits, 7));
    setFunction(matrix, 7, 8, getBit(bits, 8));
    for (i = 9; i < 15; i++) setFunction(matrix, 14 - i, 8, getBit(bits, i));
    // النسخة الثانية مقسومة على الجهتين الأخريين.
    for (i = 0; i < 8; i++) setFunction(matrix, size - 1 - i, 8, getBit(bits, i));
    for (i = 8; i < 15; i++) setFunction(matrix, 8, size - 15 + i, getBit(bits, i));
    // الوحدة الداكنة الثابتة.
    setFunction(matrix, 8, size - 8, true);
  }

  // معلومات الإصدار (للإصدارات 7 فأعلى): 6 بتات إصدار + 12 بت BCH.
  function drawVersionBits(matrix, version) {
    var size = matrix.modules.length;
    var rem = version;
    for (var i = 0; i < 12; i++) {
      rem = (rem << 1) ^ ((rem >>> 11) * 0x1f25);
    }
    var bits = (version << 12) | rem;
    for (var k = 0; k < 18; k++) {
      var dark = getBit(bits, k);
      setFunction(matrix, size - 11 + (k % 3), Math.floor(k / 3), dark);
      setFunction(matrix, Math.floor(k / 3), size - 11 + (k % 3), dark);
    }
  }

  // وضع بتات البيانات متعرجاً من الركن السفلي الأيمن، متخطياً العمود 6.
  function placeDataBits(matrix, bits) {
    var size = matrix.modules.length;
    var index = 0;
    var upward = true;
    for (var right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (var vert = 0; vert < size; vert++) {
        var y = upward ? size - 1 - vert : vert;
        for (var j = 0; j < 2; j++) {
          var x = right - j;
          if (!matrix.isFunction[y][x]) {
            matrix.modules[y][x] = index < bits.length ? bits[index] : 0;
            index++;
          }
        }
      }
      upward = !upward;
    }
  }

  // ---------- الأقنعة وتقييم العقوبة ----------
  function maskApplies(mask, x, y) {
    var row = y;
    var col = x;
    switch (mask) {
      case 0: return (row + col) % 2 === 0;
      case 1: return row % 2 === 0;
      case 2: return col % 3 === 0;
      case 3: return (row + col) % 3 === 0;
      case 4: return (Math.floor(row / 2) + Math.floor(col / 3)) % 2 === 0;
      case 5: return (row * col) % 2 + (row * col) % 3 === 0;
      case 6: return ((row * col) % 2 + (row * col) % 3) % 2 === 0;
      case 7: return ((row + col) % 2 + (row * col) % 3) % 2 === 0;
      default: return false;
    }
  }

  function applyMask(matrix, mask) {
    var size = matrix.modules.length;
    for (var y = 0; y < size; y++) {
      for (var x = 0; x < size; x++) {
        if (!matrix.isFunction[y][x] && maskApplies(mask, x, y)) {
          matrix.modules[y][x] ^= 1;
        }
      }
    }
  }

  // عقوبة بسيطة بأربع قواعد تقريبية لاختيار قناع متوازن بصرياً.
  function penaltyScore(modules) {
    var size = modules.length;
    var score = 0;
    var x, y, i;
    // القاعدة 1: سلاسل طويلة من اللون نفسه في الصفوف والأعمدة.
    function runPenalty(line) {
      var penalty = 0;
      var runColor = line[0];
      var runLength = 1;
      for (var k = 1; k < line.length; k++) {
        if (line[k] === runColor) {
          runLength++;
        } else {
          if (runLength >= 5) penalty += 3 + (runLength - 5);
          runColor = line[k];
          runLength = 1;
        }
      }
      if (runLength >= 5) penalty += 3 + (runLength - 5);
      return penalty;
    }
    for (y = 0; y < size; y++) score += runPenalty(modules[y]);
    for (x = 0; x < size; x++) {
      var column = [];
      for (y = 0; y < size; y++) column.push(modules[y][x]);
      score += runPenalty(column);
    }
    // القاعدة 2: مربعات 2×2 من اللون نفسه.
    for (y = 0; y < size - 1; y++) {
      for (x = 0; x < size - 1; x++) {
        var c = modules[y][x];
        if (modules[y][x + 1] === c && modules[y + 1][x] === c && modules[y + 1][x + 1] === c) {
          score += 3;
        }
      }
    }
    // القاعدة 3: نمط يشبه نمط البحث مع مساحة فاتحة بجانبه.
    var patterns = ["00001011101", "10111010000"];
    function patternPenalty(line) {
      var text = line.join("");
      var penalty = 0;
      for (var p = 0; p < patterns.length; p++) {
        var at = text.indexOf(patterns[p]);
        while (at !== -1) {
          penalty += 40;
          at = text.indexOf(patterns[p], at + 1);
        }
      }
      return penalty;
    }
    for (y = 0; y < size; y++) score += patternPenalty(modules[y]);
    for (x = 0; x < size; x++) {
      var colLine = [];
      for (y = 0; y < size; y++) colLine.push(modules[y][x]);
      score += patternPenalty(colLine);
    }
    // القاعدة 4: انحراف نسبة الوحدات الداكنة عن النصف.
    var dark = 0;
    for (y = 0; y < size; y++) {
      for (x = 0; x < size; x++) dark += modules[y][x];
    }
    var total = size * size;
    var k = Math.ceil(Math.abs(dark * 20 - total * 10) / total) - 1;
    if (k > 0) score += k * 10;
    return score;
  }

  function cloneModules(modules) {
    return modules.map(function (row) { return row.slice(); });
  }

  // ---------- الواجهة العامة ----------
  function toMatrix(text) {
    if (typeof text !== "string" || text.length === 0) {
      throw new Error("لا يمكن توليد رمز QR من نص فارغ.");
    }
    var bytes = utf8Bytes(text);
    var version = chooseVersion(bytes.length);
    if (version === -1) {
      throw new Error(
        "النص طويل جداً لتوليد رمز QR: حجمه " + bytes.length +
        " بايت بترميز UTF-8، والحد الأقصى المدعوم هنا " +
        maxPayloadBytes(MAX_VERSION) + " بايت (الإصدار " + MAX_VERSION +
        " بمستوى تصحيح M). قصّر النص وحاول مجدداً."
      );
    }
    var size = version * 4 + 17;
    var dataCodewords = buildDataCodewords(bytes, version);
    var finalBits = buildFinalBits(dataCodewords, version);

    var base = makeMatrix(size);
    drawFunctionPatterns(base, version);
    placeDataBits(base, finalBits);

    // تجربة الأقنعة الثمانية واختيار الأقل عقوبة (الأصغر رقماً عند التعادل).
    var bestModules = null;
    var bestScore = Infinity;
    for (var mask = 0; mask < 8; mask++) {
      var trial = {
        modules: cloneModules(base.modules),
        isFunction: base.isFunction
      };
      applyMask(trial, mask);
      drawFormatBits(trial, mask);
      var score = penaltyScore(trial.modules);
      if (score < bestScore) {
        bestScore = score;
        bestModules = trial.modules;
      }
    }

    return { size: size, version: version, modules: bestModules };
  }

  return {
    toMatrix: toMatrix,
    // معلومات مساعدة اختيارية للمستدعي (لا تغيّر الواجهة المطلوبة).
    maxBytes: maxPayloadBytes(MAX_VERSION),
    minVersion: MIN_VERSION,
    maxVersion: MAX_VERSION
  };
});

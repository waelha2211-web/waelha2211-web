/*
 * ToolsCore — مكتبة منطق نقي للأدوات العربية
 * تعمل في المتصفح (window.ToolsCore) وفي Node (module.exports) بصيغة UMD.
 * لا تعتمد على أي مكتبة خارجية.
 */
(function (root, factory) {
  'use strict';
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.ToolsCore = factory();
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* ---------------- أدوات داخلية ---------------- */

  function round2(value) {
    // تقريب مالي لمنزلتين مع تجنّب أخطاء الفاصلة العائمة الشائعة
    return Math.round((value + Number.EPSILON) * 100) / 100;
  }

  function toFiniteNumber(value, message) {
    var n;
    if (typeof value === 'number') {
      n = value;
    } else if (typeof value === 'string' && value.trim() !== '') {
      n = Number(value.trim().replace(/,/g, ''));
    } else {
      throw new Error(message);
    }
    if (!Number.isFinite(n)) throw new Error(message);
    return n;
  }

  /* ---------------- 1) التفقيط ---------------- */

  var ONES_M = ['', 'واحد', 'اثنان', 'ثلاثة', 'أربعة', 'خمسة', 'ستة', 'سبعة', 'ثمانية', 'تسعة'];
  var ONES_F = ['', 'واحدة', 'اثنتان', 'ثلاث', 'أربع', 'خمس', 'ست', 'سبع', 'ثماني', 'تسع'];
  var TEENS_M = {
    10: 'عشرة', 11: 'أحد عشر', 12: 'اثنا عشر', 13: 'ثلاثة عشر', 14: 'أربعة عشر',
    15: 'خمسة عشر', 16: 'ستة عشر', 17: 'سبعة عشر', 18: 'ثمانية عشر', 19: 'تسعة عشر'
  };
  var TEENS_F = {
    10: 'عشر', 11: 'إحدى عشرة', 12: 'اثنتا عشرة', 13: 'ثلاث عشرة', 14: 'أربع عشرة',
    15: 'خمس عشرة', 16: 'ست عشرة', 17: 'سبع عشرة', 18: 'ثماني عشرة', 19: 'تسع عشرة'
  };
  var TENS = {
    20: 'عشرون', 30: 'ثلاثون', 40: 'أربعون', 50: 'خمسون',
    60: 'ستون', 70: 'سبعون', 80: 'ثمانون', 90: 'تسعون'
  };
  var HUNDREDS = {
    100: 'مئة', 200: 'مئتان', 300: 'ثلاثمئة', 400: 'أربعمئة', 500: 'خمسمئة',
    600: 'ستمئة', 700: 'سبعمئة', 800: 'ثمانمئة', 900: 'تسعمئة'
  };

  // عدد من 1 إلى 99. feminine=true لما يميّز مؤنثاً (ليرة)، وإلا مذكر (قرش/ألف/مليون...)
  function twoDigitWords(n, feminine) {
    if (n < 10) return feminine ? ONES_F[n] : ONES_M[n];
    if (n < 20) return feminine ? TEENS_F[n] : TEENS_M[n];
    var ten = Math.floor(n / 10) * 10;
    var one = n % 10;
    if (one === 0) return TENS[ten];
    var oneWord;
    if (one === 1) oneWord = feminine ? 'إحدى' : 'واحد';
    else oneWord = feminine ? ONES_F[one] : ONES_M[one];
    return oneWord + ' و' + TENS[ten];
  }

  // عدد من 1 إلى 999.
  // dualHundredIdafa: عندما يكون العدد 200 تماماً ويليه اسم مضاف إليه مباشرة
  // (مئتا ليرة / مئتا ألف) تُحذف نون المثنى.
  function threeDigitWords(n, feminine, dualHundredIdafa) {
    if (n === 200 && dualHundredIdafa) return 'مئتا';
    var hundred = Math.floor(n / 100) * 100;
    var rest = n % 100;
    var parts = [];
    if (hundred > 0) parts.push(HUNDREDS[hundred]);
    if (rest > 0) parts.push(twoDigitWords(rest, feminine));
    return parts.join(' و');
  }

  var SCALES = [
    // من الأكبر إلى الأصغر: القيمة، المفرد، المثنى، المثنى المضاف (قبل ليرة مباشرة)، الجمع، المنصوب
    { value: 1e12, one: 'تريليون', two: 'تريليونان', twoIdafa: 'تريليونا', many: 'تريليونات', accusative: 'تريليوناً' },
    { value: 1e9, one: 'مليار', two: 'ملياران', twoIdafa: 'مليارا', many: 'مليارات', accusative: 'ملياراً' },
    { value: 1e6, one: 'مليون', two: 'مليونان', twoIdafa: 'مليونا', many: 'ملايين', accusative: 'مليوناً' },
    { value: 1e3, one: 'ألف', two: 'ألفان', twoIdafa: 'ألفا', many: 'آلاف', accusative: 'ألفاً' }
  ];

  // صياغة مجموعة مرتبة واحدة (ألوف/ملايين...)، group من 1 إلى 999.
  // isLastGroup: لا توجد مجموعات أصغر غير صفرية بعدها، أي يليها اسم العملة مباشرة.
  function scaleGroupWords(group, scale, isLastGroup) {
    if (group === 1) return scale.one;
    if (group === 2) return isLastGroup ? scale.twoIdafa : scale.two;
    var words = threeDigitWords(group, false, group === 200);
    var lastTwo = group % 100;
    if (lastTwo >= 3 && lastTwo <= 10) return words + ' ' + scale.many; // ثلاثة آلاف / مئة وثلاثة آلاف
    if (lastTwo === 0) return words + ' ' + scale.one; // مئة ألف / مئتا ألف / ثلاثمئة مليون
    // 11-99 ومركّباتها: تمييز منصوب، ويُحذف التنوين إذا وليته العملة مباشرة (خمسة وعشرون ألف ليرة)
    return words + ' ' + (isLastGroup ? scale.one : scale.accusative);
  }

  // الجزء الصحيح من المبلغ مع اسم العملة، n >= 1
  function integerLiraWords(n) {
    if (n === 1) return 'ليرة سورية واحدة';
    if (n === 2) return 'ليرتان سوريتان';

    var units = n % 1000;
    var parts = [];

    // مجموعات المراتب الكبيرة
    var scaleParts = [];
    SCALES.forEach(function (scale) {
      var group = Math.floor(n / scale.value) % 1000;
      if (group > 0) scaleParts.push({ group: group, scale: scale });
    });
    scaleParts.forEach(function (item, index) {
      var isLastGroup = index === scaleParts.length - 1 && units === 0;
      parts.push(scaleGroupWords(item.group, item.scale, isLastGroup));
    });

    if (units === 0) {
      return parts.join(' و') + ' ليرة سورية';
    }

    var lastTwo = units % 100;
    if (lastTwo === 1 || lastTwo === 2) {
      // ...واحدة/اثنتان في آخر العدد: تُقدَّم العملة (مئة وليرة سورية واحدة / ألف وليرتان سوريتان)
      var hundred = Math.floor(units / 100) * 100;
      if (hundred > 0) parts.push(HUNDREDS[hundred]);
      var special = lastTwo === 1 ? 'ليرة سورية واحدة' : 'ليرتان سوريتان';
      return parts.length > 0 ? parts.join(' و') + ' و' + special : special;
    }

    parts.push(threeDigitWords(units, true, units === 200));
    var currency = lastTwo >= 3 && lastTwo <= 10 ? 'ليرات سورية' : 'ليرة سورية';
    return parts.join(' و') + ' ' + currency;
  }

  // جزء القرش: cents من 1 إلى 99 (القرش جزء من مئة من الليرة الجديدة)
  function centsWords(cents) {
    if (cents === 1) return 'قرش واحد';
    if (cents === 2) return 'قرشان';
    if (cents >= 3 && cents <= 10) return ONES_M[cents] + ' قروش';
    return twoDigitWords(cents, false) + ' قرشاً';
  }

  /**
   * tafqeet(amount) — تفقيط مبلغ بالليرة السورية نصاً عربياً.
   * يدعم الأعداد الصحيحة والعشرية حتى مئات التريليونات (999,999,999,999,999.99).
   * الجزء العشري يُقرَّب لأقرب قرش (جزء من مئة) ويُوصف بـ«قرش».
   * مثال: tafqeet(1) === 'ليرة سورية واحدة'
   *       tafqeet(2500) === 'ألفان وخمسمئة ليرة سورية'
   * يرمي Error برسالة عربية عند قيمة غير صالحة أو سالبة أو أكبر من الحد المدعوم.
   */
  function tafqeet(amount) {
    var value = toFiniteNumber(amount, 'المبلغ غير صالح للتفقيط');
    if (value < 0) throw new Error('لا يمكن تفقيط مبلغ سالب');
    if (value > 999999999999999.99) throw new Error('المبلغ أكبر من الحد المدعوم للتفقيط');

    var integerPart = Math.floor(value);
    var cents = Math.round((value - integerPart) * 100);
    if (cents === 100) { integerPart += 1; cents = 0; }
    if (integerPart > 999999999999999) throw new Error('المبلغ أكبر من الحد المدعوم للتفقيط');

    if (integerPart === 0 && cents === 0) return 'صفر ليرة سورية';
    if (integerPart === 0) return centsWords(cents);
    if (cents === 0) return integerLiraWords(integerPart);
    return integerLiraWords(integerPart) + ' و' + centsWords(cents);
  }

  /* ---------------- 2) تنظيف النص العربي ---------------- */

  /**
   * cleanArabicText(text, options) — تنظيف نص عربي.
   * الخيارات (options) وكلها boolean:
   *   removeControlChars  (افتراضي true)  إزالة محارف التحكم وغير المرئية (عدا الأسطر).
   *   collapseSpaces      (افتراضي true)  دمج المسافات/الجداول المتكررة بمسافة واحدة وحذفها من أطراف الأسطر.
   *   collapseBlankLines  (افتراضي true)  دمج الأسطر الفارغة المتكررة بسطر فارغ واحد.
   *   trim                (افتراضي true)  حذف الفراغات من بداية النص ونهايته.
   *   removeDiacritics    (افتراضي false) إزالة التشكيل (الفتحة والضمة والشدة...).
   *   normalizeHamza      (افتراضي false) توحيد الهمزات: أ إ آ ٱ ← ا، ؤ ← و، ئ ← ي.
   *   normalizeYaa        (افتراضي false) توحيد الياء: ى ← ي، و ی الفارسية ← ي.
   *   normalizeTaaMarbuta (افتراضي false) توحيد التاء المربوطة: ة ← ه.
   *   removeTatweel       (افتراضي false) إزالة التطويل (ـ).
   */
  function cleanArabicText(text, options) {
    if (typeof text !== 'string') throw new Error('النص غير صالح');
    var opts = options || {};
    function opt(name, fallback) {
      return typeof opts[name] === 'boolean' ? opts[name] : fallback;
    }

    var result = text.replace(/\r\n?/g, '\n');

    if (opt('removeControlChars', true)) {
      // محارف تحكم C0/C1 عدا \n و\t، ومحارف صفرية العرض واتجاه النص
      result = result.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/g, '');
    }
    if (opt('removeDiacritics', false)) {
      result = result.replace(/[\u064B-\u065F\u0670\u06D6-\u06DC\u06DF-\u06E4\u06E7\u06E8\u06EA-\u06ED]/g, '');
    }
    if (opt('removeTatweel', false)) {
      result = result.replace(/\u0640/g, '');
    }
    if (opt('normalizeHamza', false)) {
      result = result
        .replace(/[أإآٱ]/g, 'ا')
        .replace(/ؤ/g, 'و')
        .replace(/ئ/g, 'ي');
    }
    if (opt('normalizeYaa', false)) {
      result = result.replace(/ى/g, 'ي').replace(/ی/g, 'ي');
    }
    if (opt('normalizeTaaMarbuta', false)) {
      result = result.replace(/ة/g, 'ه');
    }
    if (opt('collapseSpaces', true)) {
      result = result
        .replace(/[ \t\f\v\u00A0]+/g, ' ')
        .replace(/ +\n/g, '\n')
        .replace(/\n +/g, '\n');
    }
    if (opt('collapseBlankLines', true)) {
      result = result.replace(/\n{3,}/g, '\n\n');
    }
    if (opt('trim', true)) {
      result = result.trim();
    }
    return result;
  }

  /* ---------------- 3) إحصاءات النص ---------------- */

  /**
   * textStats(text) — يعيد {characters, charactersNoSpaces, words, lines, sentences, paragraphs}.
   * characters بعدد محارف يونيكود، والجمل تُفصل بعلامات . ! ؟ ? …،
   * والفقرات تُفصل بسطر فارغ. النص الفارغ يعيد أصفاراً.
   */
  function textStats(text) {
    if (typeof text !== 'string') throw new Error('النص غير صالح');
    var normalized = text.replace(/\r\n?/g, '\n');
    var trimmed = normalized.trim();
    if (trimmed === '') {
      return { characters: 0, charactersNoSpaces: 0, words: 0, lines: 0, sentences: 0, paragraphs: 0 };
    }
    var sentences = trimmed
      .split(/[.!؟?…]+/)
      .filter(function (part) { return part.trim() !== ''; }).length;
    return {
      characters: Array.from(normalized).length,
      charactersNoSpaces: Array.from(normalized.replace(/\s/g, '')).length,
      words: trimmed.split(/\s+/).length,
      lines: normalized.replace(/\n$/, '').split('\n').length,
      sentences: sentences,
      paragraphs: trimmed.split(/\n\s*\n/).filter(function (part) { return part.trim() !== ''; }).length
    };
  }

  /* ---------------- 4) تحويل الأرقام ---------------- */

  var ARABIC_DIGITS = '٠١٢٣٤٥٦٧٨٩';

  /**
   * convertDigits(text, to) — تحويل الأرقام داخل نص.
   * to='arabic' : 0-9 ← ٠-٩.  to='english': ٠-٩ و۰-۹ الفارسية ← 0-9.
   * بقية المحارف تبقى كما هي.
   */
  function convertDigits(text, to) {
    if (typeof text === 'number' && Number.isFinite(text)) text = String(text);
    if (typeof text !== 'string') throw new Error('النص غير صالح');
    if (to === 'arabic' || to === 'ar') {
      return text.replace(/[0-9]/g, function (d) { return ARABIC_DIGITS[Number(d)]; });
    }
    if (to === 'english' || to === 'en') {
      return text.replace(/[٠-٩۰-۹]/g, function (d) {
        var code = d.charCodeAt(0);
        var value = code >= 0x06F0 ? code - 0x06F0 : code - 0x0660;
        return String(value);
      });
    }
    throw new Error('اتجاه تحويل الأرقام غير صالح');
  }

  /* ---------------- 5) تحويل الليرة ---------------- */

  /**
   * convertLira(amount, from) — تحويل بين الليرة القديمة والجديدة (الجديدة = القديمة ÷ 100).
   * from='old' يعيد المقابل بالجديدة، وfrom='new' يعيد المقابل بالقديمة. يعيد رقماً.
   */
  function convertLira(amount, from) {
    var value = toFiniteNumber(amount, 'المبلغ غير صالح');
    var result;
    if (from === 'old') result = value / 100;
    else if (from === 'new') result = value * 100;
    else throw new Error('نوع الليرة غير صالح');
    // تنظيف بقايا الفاصلة العائمة دون فقدان منازل حقيقية
    return Number(result.toFixed(10));
  }

  /* ---------------- 6) الخصم ---------------- */

  /**
   * discount(price, percent) — يعيد {discountAmount, finalPrice} مقربين لمنزلتين.
   * percent نسبة الخصم من 0 إلى 100.
   */
  function discount(price, percent) {
    var p = toFiniteNumber(price, 'السعر غير صالح');
    var pct = toFiniteNumber(percent, 'نسبة الخصم غير صالحة');
    if (p < 0) throw new Error('السعر لا يمكن أن يكون سالباً');
    if (pct < 0 || pct > 100) throw new Error('نسبة الخصم يجب أن تكون بين 0 و100');
    var discountAmount = round2(p * pct / 100);
    return { discountAmount: discountAmount, finalPrice: round2(p - discountAmount) };
  }

  /* ---------------- 7) التقسيط ---------------- */

  /**
   * installment(price, downPayment, months, annualRatePercent=0)
   * يعيد {financed, monthly, total, totalInterest}:
   *   financed      المبلغ المموّل بعد الدفعة الأولى.
   *   monthly       القسط الشهري الثابت (مقرب لمنزلتين).
   *   total         مجموع ما يُدفع كاملاً: الدفعة الأولى + كل الأقساط.
   *   totalInterest مجموع الفائدة: total - price.
   * عند وجود نسبة سنوية تُحسب بفائدة متناقصة شهرية (قسط ثابت على طريقة الإطفاء).
   */
  function installment(price, downPayment, months, annualRatePercent) {
    var p = toFiniteNumber(price, 'السعر غير صالح');
    var down = toFiniteNumber(downPayment, 'الدفعة الأولى غير صالحة');
    var m = toFiniteNumber(months, 'عدد الأشهر غير صالح');
    var rate = annualRatePercent === undefined || annualRatePercent === null
      ? 0
      : toFiniteNumber(annualRatePercent, 'نسبة الفائدة غير صالحة');
    if (p < 0) throw new Error('السعر لا يمكن أن يكون سالباً');
    if (down < 0) throw new Error('الدفعة الأولى لا يمكن أن تكون سالبة');
    if (down > p) throw new Error('الدفعة الأولى أكبر من السعر');
    if (!Number.isInteger(m) || m <= 0) throw new Error('عدد الأشهر يجب أن يكون عدداً صحيحاً موجباً');
    if (rate < 0) throw new Error('نسبة الفائدة لا يمكن أن تكون سالبة');

    var financed = round2(p - down);
    var monthly;
    if (financed === 0) {
      monthly = 0;
    } else if (rate === 0) {
      monthly = round2(financed / m);
    } else {
      var r = rate / 100 / 12;
      monthly = round2(financed * r / (1 - Math.pow(1 + r, -m)));
    }
    var total = round2(down + monthly * m);
    return {
      financed: financed,
      monthly: monthly,
      total: total,
      totalInterest: round2(total - p)
    };
  }

  /* ---------------- تواريخ: أدوات داخلية ---------------- */

  // تحليل تاريخ ISO بصيغة YYYY-MM-DD (يقبل أيضاً وقتاً بعد T ويأخذ التاريخ فقط).
  // يعيد {year, month, day, utc} حيث utc منتصف الليل UTC، أو يرمي Error عربياً.
  function parseISODate(iso) {
    if (typeof iso !== 'string') throw new Error('التاريخ غير صالح');
    var match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$/.exec(iso.trim());
    if (!match) throw new Error('التاريخ غير صالح، الصيغة المطلوبة YYYY-MM-DD');
    var year = Number(match[1]);
    var month = Number(match[2]);
    var day = Number(match[3]);
    var utc = Date.UTC(year, month - 1, day);
    var check = new Date(utc);
    if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) {
      throw new Error('التاريخ غير موجود في التقويم');
    }
    return { year: year, month: month, day: day, utc: utc };
  }

  function daysInMonth(year, month) {
    return new Date(Date.UTC(year, month, 0)).getUTCDate();
  }

  // إضافة أشهر لتاريخ مع تثبيت اليوم عند نهاية الشهر (31 كانون الثاني + شهر = 28/29 شباط)
  function addMonthsClamped(date, monthsToAdd) {
    var totalMonths = (date.year * 12 + (date.month - 1)) + monthsToAdd;
    var year = Math.floor(totalMonths / 12);
    var month = (totalMonths % 12) + 1;
    var day = Math.min(date.day, daysInMonth(year, month));
    return { year: year, month: month, day: day, utc: Date.UTC(year, month - 1, day) };
  }

  // فرق تقويمي دقيق بين تاريخين مرتبين (from <= to): سنوات ثم أشهر ثم أيام
  function calendarDiff(from, to) {
    var years = to.year - from.year;
    if (addMonthsClamped(from, years * 12).utc > to.utc) years -= 1;
    var afterYears = addMonthsClamped(from, years * 12);
    var months = (to.year - afterYears.year) * 12 + (to.month - afterYears.month);
    if (months > 11) months = 11;
    if (addMonthsClamped(afterYears, months).utc > to.utc) months -= 1;
    var afterMonths = addMonthsClamped(afterYears, months);
    var days = Math.round((to.utc - afterMonths.utc) / 86400000);
    return { years: years, months: months, days: days };
  }

  /* ---------------- 8) العمر ---------------- */

  /**
   * ageBetween(birthISO, onISO) — العمر الدقيق تقويمياً بتاريخ معين.
   * يعيد {years, months, days, totalDays}.
   */
  function ageBetween(birthISO, onISO) {
    var birth = parseISODate(birthISO);
    var on = parseISODate(onISO);
    if (on.utc < birth.utc) throw new Error('تاريخ الحساب قبل تاريخ الولادة');
    var diff = calendarDiff(birth, on);
    return {
      years: diff.years,
      months: diff.months,
      days: diff.days,
      totalDays: Math.round((on.utc - birth.utc) / 86400000)
    };
  }

  /* ---------------- 9) فرق التواريخ ---------------- */

  /**
   * dateDiff(fromISO, toISO) — الفرق بين تاريخين، ويدعم الترتيب المعكوس.
   * يعيد {
   *   days,        // مجموع الأيام بإشارة: موجب إذا كان to بعد from وسالب إذا قبله
   *   weeks,       // أسابيع كاملة بإشارة (تقريب نحو الصفر)
   *   weekRestDays,// الأيام الباقية بعد الأسابيع الكاملة، بإشارة days
   *   years, months, restDays, // تفكيك تقويمي: سنوات وأشهر وأيام باقية بعدها، بإشارة الاتجاه
   *   direction    // 1 إذا كان to بعد from، و-1 إذا قبله، و0 إذا تساويا
   * }
   */
  function dateDiff(fromISO, toISO) {
    var from = parseISODate(fromISO);
    var to = parseISODate(toISO);
    var days = Math.round((to.utc - from.utc) / 86400000);
    var direction = days > 0 ? 1 : days < 0 ? -1 : 0;
    var weeks = Math.trunc(days / 7);
    var diff = direction >= 0 ? calendarDiff(from, to) : calendarDiff(to, from);
    return {
      days: days,
      weeks: weeks,
      weekRestDays: days - weeks * 7,
      years: direction * diff.years,
      months: direction * diff.months,
      restDays: direction * diff.days,
      direction: direction
    };
  }

  /* ---------------- 10) الهجري ---------------- */

  /**
   * toHijri(iso) — التاريخ الهجري نصاً عربياً عبر Intl بتقويم islamic.
   * مثال تقريبي: toHijri('2024-03-11') يعيد «١ رمضان ١٤٤٥ هـ».
   * ملاحظة: قد يختلف يوم عن تقاويم أخرى (أم القرى/الحسابي) بحسب المنصة.
   * يرمي Error عربياً إن لم يتوفر التقويم الهجري في البيئة.
   */
  function toHijri(iso) {
    var date = parseISODate(iso);
    var formatter;
    try {
      formatter = new Intl.DateTimeFormat('ar-SA-u-ca-islamic', {
        day: 'numeric',
        month: 'long',
        year: 'numeric',
        timeZone: 'UTC'
      });
    } catch (e) {
      throw new Error('التقويم الهجري غير متوفر في هذه البيئة');
    }
    var calendar = formatter.resolvedOptions().calendar || '';
    if (calendar.indexOf('islamic') !== 0) {
      throw new Error('التقويم الهجري غير متوفر في هذه البيئة');
    }
    // منتصف النهار UTC لتجنّب انزياح اليوم بسبب المنطقة الزمنية
    return formatter.format(new Date(date.utc + 12 * 60 * 60 * 1000));
  }

  /* ---------------- 11) تنسيق الأرقام ---------------- */

  /**
   * formatNumber(n, decimals=2) — تنسيق بفواصل آلاف وأرقام غربية، مناسب للمال.
   * مثال: formatNumber(1234.5) === '1,234.50'
   */
  function formatNumber(n, decimals) {
    var value = toFiniteNumber(n, 'الرقم غير صالح');
    var places = decimals === undefined || decimals === null ? 2 : decimals;
    if (!Number.isInteger(places) || places < 0 || places > 10) {
      throw new Error('عدد المنازل العشرية غير صالح');
    }
    return value.toLocaleString('en-US', {
      minimumFractionDigits: places,
      maximumFractionDigits: places
    });
  }

  return {
    tafqeet: tafqeet,
    cleanArabicText: cleanArabicText,
    textStats: textStats,
    convertDigits: convertDigits,
    convertLira: convertLira,
    discount: discount,
    installment: installment,
    ageBetween: ageBetween,
    dateDiff: dateDiff,
    toHijri: toHijri,
    formatNumber: formatNumber
  };
});

/* إظهار رابط الصفحة الحالية داخل شريط التنقل القابل للسحب على الموبايل */
(function () {
  if (!window.matchMedia('(max-width: 760px)').matches) return;
  if (window.scrollY > 4) return;
  var nav = document.querySelector('.nav');
  var current = nav && nav.querySelector('a[aria-current="page"]');
  if (!nav || !current) return;
  var navRect = nav.getBoundingClientRect();
  var currentRect = current.getBoundingClientRect();
  nav.scrollLeft += currentRect.left - navRect.left - (nav.clientWidth - current.clientWidth) / 2;
})();

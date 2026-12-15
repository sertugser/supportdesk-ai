/*
 * Ana sayfa "Bir soru nasıl cevaplanır?" bölümü: adımlar sırayla belirir.
 * Bölüm ekrana gelince, sekme değişince ya da "Tekrar oynat" ile başlar.
 * JS yoksa ya da kullanıcı "hareketi azalt" seçtiyse adımlar baştan görünür kalır.
 */
(function () {
  "use strict";

  var ARALIK_MS = 700;

  function baslat(bolum) {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) { return; }
    var zamanlayicilar = [];

    function oynat(panel) {
      zamanlayicilar.forEach(clearTimeout);
      zamanlayicilar = [];
      var adimlar = panel ? panel.querySelectorAll(".akis-adim") : [];
      Array.prototype.forEach.call(adimlar, function (adim, i) {
        adim.classList.remove("gorunur");
        zamanlayicilar.push(setTimeout(function () { adim.classList.add("gorunur"); }, 150 + i * ARALIK_MS));
      });
    }

    function etkinPanel() { return bolum.querySelector(".tab-pane.active"); }

    bolum.classList.add("akis-hazir");  // adımları gizleyen CSS ancak JS çalışınca devreye girer
    bolum.addEventListener("shown.bs.tab", function (olay) {
      oynat(bolum.querySelector(olay.target.getAttribute("data-bs-target")));
    });
    var tekrar = bolum.querySelector("[data-akis-tekrar]");
    if (tekrar) {
      tekrar.classList.remove("d-none");
      tekrar.addEventListener("click", function () { oynat(etkinPanel()); });
    }

    if (!("IntersectionObserver" in window)) { oynat(etkinPanel()); return; }
    var gozcu = new IntersectionObserver(function (girdiler) {
      if (girdiler.some(function (g) { return g.isIntersecting; })) {
        gozcu.disconnect();
        oynat(etkinPanel());
      }
    }, { threshold: 0.3 });
    gozcu.observe(bolum);
  }

  function hepsi() {
    var bolumler = document.querySelectorAll("[data-akis]");
    for (var i = 0; i < bolumler.length; i++) { baslat(bolumler[i]); }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", hepsi);
  } else {
    hepsi();
  }
})();

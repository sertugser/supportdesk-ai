/*
 * Ana sayfa örnek sohbeti: mesajlar sırayla, harf harf yazılır.
 * Müşteri mesajı yazılır; asistan önce "yazıyor" noktalarını gösterir, sonra yazar.
 * Araç satırı ve kartlar bütün olarak belirir (sayılar harf harf yazılmaz).
 * Kutu ekrana gelince bir kez oynar; "Tekrar oynat" baştan başlatır.
 * JS yoksa ya da kullanıcı "hareketi azalt" seçtiyse sohbet baştan tam görünür kalır.
 */
(function () {
  "use strict";

  var HARF_MS = { musteri: 38, asistan: 22 };
  var YAZIYOR_MS = 900;   // asistan cevabından önce noktaların görünme süresi
  var ARA_MS = 450;       // iki öğe arası bekleme
  var KART_MS = 650;      // kart/araç satırı belirdikten sonra bekleme

  function baslat(kutu) {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) { return; }

    var ogeler = Array.prototype.filter.call(kutu.children, function (el) {
      return !el.classList.contains("ornek-sohbet-bas");
    });
    // Mesajların asıl metni saklanır; yazma sırasında yeniden kurulur.
    var metinler = ogeler.map(function (el) { return el.classList.contains("mesaj") ? el.textContent : null; });
    var zamanlayicilar = [];

    function bekle(fn, ms) { zamanlayicilar.push(setTimeout(fn, ms)); }

    function sifirla() {
      zamanlayicilar.forEach(clearTimeout);
      zamanlayicilar = [];
      ogeler.forEach(function (el, i) {
        el.classList.remove("ornek-gorunur", "ornek-yaziliyor", "ornek-noktalar");
        if (metinler[i] !== null) { el.textContent = metinler[i]; }
      });
    }

    function bitir() {
      kutu.removeAttribute("aria-busy");
    }

    function yaz(el, metin, harfMs, sonra) {
      el.textContent = "";
      el.classList.add("ornek-gorunur", "ornek-yaziliyor");
      var i = 0;
      (function adim() {
        i += 1;
        el.textContent = metin.slice(0, i);
        if (i < metin.length) {
          bekle(adim, harfMs);
        } else {
          el.classList.remove("ornek-yaziliyor");
          bekle(sonra, ARA_MS);
        }
      })();
    }

    function sirayla(i) {
      if (i >= ogeler.length) { bitir(); return; }
      var el = ogeler[i];
      var metin = metinler[i];
      var sonraki = function () { sirayla(i + 1); };

      if (el.classList.contains("mesaj-musteri")) {
        yaz(el, metin, HARF_MS.musteri, sonraki);
      } else if (el.classList.contains("mesaj-asistan")) {
        el.textContent = "";
        el.classList.add("ornek-gorunur", "ornek-noktalar");
        bekle(function () {
          el.classList.remove("ornek-noktalar");
          yaz(el, metin, HARF_MS.asistan, sonraki);
        }, YAZIYOR_MS);
      } else {
        el.classList.add("ornek-gorunur");
        bekle(sonraki, KART_MS);
      }
    }

    function oynat() {
      sifirla();
      kutu.setAttribute("aria-busy", "true");
      bekle(function () { sirayla(0); }, 300);
    }

    // Öğeler gizlenince kutu kısalıp sayfa zıplamasın: tam yüksekliği ayır.
    kutu.style.minHeight = kutu.offsetHeight + "px";
    kutu.classList.add("ornek-hazir");  // öğeleri gizleyen CSS ancak JS çalışınca devreye girer

    var tekrar = kutu.querySelector("[data-ornek-tekrar]");
    if (tekrar) {
      tekrar.classList.remove("d-none");
      tekrar.addEventListener("click", oynat);
    }

    if (!("IntersectionObserver" in window)) { oynat(); return; }
    var gozcu = new IntersectionObserver(function (girdiler) {
      if (girdiler.some(function (g) { return g.isIntersecting; })) {
        gozcu.disconnect();
        oynat();
      }
    }, { threshold: 0.3 });
    gozcu.observe(kutu);
  }

  function hepsi() {
    var kutular = document.querySelectorAll("[data-ornek-sohbet]");
    for (var i = 0; i < kutular.length; i++) { baslat(kutular[i]); }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", hepsi);
  } else {
    hepsi();
  }
})();

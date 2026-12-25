/*
 * SupportDesk AI sohbet düğmesi. İşletme sitesine tek satırla eklenir:
 *
 *   <script src="https://SUNUCU/static/js/widget.js" data-business="isletme-adresi"></script>
 *
 * Sağ alta yüzen bir düğme ekler; düğmeye basınca işletmenin gömülebilir
 * sohbeti (/b/<slug>/embed) sayfanın içinde bir iframe'de açılır.
 * data-color (#RRGGBB) hem düğmenin hem sohbet penceresinin rengidir; pencereye
 * ?renk=RRGGBB olarak geçer, sunucu yalnızca geçerli renk kabul eder.
 * Kütüphane kullanılmaz; sayfaya HTML olarak metin yazılmaz (textContent).
 * Düğme simgeleri satır içi SVG'dir (createElementNS); emoji kullanılmaz.
 *
 * Sitedeki herhangi bir öğe data-sohbet-ac niteliğiyle sohbeti açabilir (ör. "Sohbetten sorun"
 * bağlantısı); değer verilirse yalnızca o işletmenin sohbeti açılır. JS yoksa bağlantı kendi
 * href'ine gider.
 */
(function () {
  "use strict";

  var betik = document.currentScript;
  if (!betik) { return; }
  var slug = (betik.getAttribute("data-business") || "").trim();
  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) {
    if (window.console) { console.warn("SupportDesk: data-business geçersiz:", slug); }
    return;
  }
  var kok = new URL(betik.src, window.location.href).origin;
  // data-color yoksa SupportDesk kiremidi.
  var renk = betik.getAttribute("data-color") || "#C4532A";
  if (!/^#[0-9A-Fa-f]{6}$/.test(renk)) { renk = "#C4532A"; }
  var kimlik = "supportdesk-" + slug;
  var SVG_NS = "http://www.w3.org/2000/svg";
  var GOLGE = "0 0 0 3px #FFFDF9, 0 0 0 4.5px #2B2017, 0 6px 20px rgba(0,0,0,.25)";
  // Klavye odağında halka büyür: dışta bir açık bir koyu bant daha; açık ve koyu zeminde seçilir.
  var ODAK_GOLGE = "0 0 0 3px #FFFDF9, 0 0 0 4.5px #2B2017, 0 0 0 7px #FFFDF9, 0 0 0 9.5px #2B2017, 0 6px 20px rgba(0,0,0,.25)";
  // 24x24 çizgi yolları: kapalıyken konuşma balonu, açıkken X.
  var SIMGELER = {
    ac: ["M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H10l-5 4v-4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"],
    kapat: ["M6 6l12 12", "M18 6L6 18"]
  };
  if (document.getElementById(kimlik)) { return; }  // aynı işletme iki kez eklenmesin

  function stil(el, ozellikler) {
    for (var ad in ozellikler) {
      if (Object.prototype.hasOwnProperty.call(ozellikler, ad)) { el.style[ad] = ozellikler[ad]; }
    }
  }

  var kapsayici = document.createElement("div");
  kapsayici.id = kimlik;
  stil(kapsayici, { position: "fixed", right: "20px", bottom: "20px", zIndex: "2147483000",
                    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif" });

  var pencere = document.createElement("div");
  pencere.setAttribute("role", "dialog");
  pencere.setAttribute("aria-label", "Destek sohbeti");
  pencere.hidden = true;
  stil(pencere, { position: "absolute", right: "0", bottom: "72px", width: "370px",
                  height: "560px", maxHeight: "calc(100vh - 110px)", maxWidth: "calc(100vw - 40px)",
                  background: "#fff", borderRadius: "20px", overflow: "hidden",
                  boxShadow: "0 24px 60px rgba(16,24,40,.28), 0 4px 14px rgba(16,24,40,.12)",
                  transformOrigin: "bottom right" });

  var cerceve = document.createElement("iframe");
  cerceve.title = "Destek sohbeti";
  stil(cerceve, { width: "100%", height: "100%", border: "0", display: "block" });
  pencere.appendChild(cerceve);

  var dugme = document.createElement("button");
  dugme.type = "button";
  dugme.setAttribute("aria-expanded", "false");
  dugme.setAttribute("aria-controls", kimlik + "-pencere");
  pencere.id = kimlik + "-pencere";
  stil(dugme, { width: "60px", height: "60px", borderRadius: "50%", border: "0", cursor: "pointer",
                background: renk, color: "#fff", padding: "0", display: "inline-flex",
                alignItems: "center", justifyContent: "center",
                // Her sitede seçilsin: koyu zeminde açık halka (#FFFDF9, #12301F üzerinde 14:1),
                // açık zeminde ince koyu dış kenar (#2B2017, krem üzerinde 14:1), altında gölge.
                boxShadow: "0 0 0 3px #FFFDF9, 0 0 0 4.5px #2B2017, 0 6px 20px rgba(0,0,0,.25)",
                // Sayfanın odak çizgisi halkanın üstüne binmesin; saydam çizgi yüksek karşıtlık kipinde görünür.
                outline: "2px solid transparent", outlineOffset: "8px" });

  // Satır içi SVG simge; ekran okuyucudan gizli (adı düğmenin aria-label'ında).
  function simge(yollar) {
    var svg = document.createElementNS(SVG_NS, "svg");
    var nitelikler = { viewBox: "0 0 24 24", width: "28", height: "28", fill: "none",
                       stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round",
                       "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false" };
    for (var ad in nitelikler) {
      if (Object.prototype.hasOwnProperty.call(nitelikler, ad)) { svg.setAttribute(ad, nitelikler[ad]); }
    }
    svg.style.display = "block";
    for (var i = 0; i < yollar.length; i++) {
      var yol = document.createElementNS(SVG_NS, "path");
      yol.setAttribute("d", yollar[i]);
      svg.appendChild(yol);
    }
    return svg;
  }

  function dugmeIcerigi(acik) {
    while (dugme.firstChild) { dugme.removeChild(dugme.firstChild); }
    dugme.appendChild(simge(acik ? SIMGELER.kapat : SIMGELER.ac));
    dugme.setAttribute("aria-label", acik ? "Sohbeti kapat" : "Sohbeti aç");
  }

  function mobilMi() { return window.matchMedia("(max-width: 480px)").matches; }

  function yerlestir() {
    if (mobilMi()) {  // dar ekranda sohbet tüm ekranı kaplar
      stil(pencere, { position: "fixed", left: "0", top: "0", right: "0", bottom: "0",
                      width: "100vw", height: "100vh", maxWidth: "none", maxHeight: "none",
                      borderRadius: "0" });
    } else {
      stil(pencere, { position: "absolute", left: "auto", top: "auto", right: "0", bottom: "72px",
                      width: "370px", height: "560px", maxWidth: "calc(100vw - 40px)",
                      maxHeight: "calc(100vh - 110px)", borderRadius: "20px" });
    }
  }

  function ac(acik) {
    if (acik && !cerceve.src) {  // iframe ilk açılışta yüklenir, sayfa yavaşlamasın
      cerceve.src = kok + "/b/" + encodeURIComponent(slug) + "/embed" + "?renk=" + renk.slice(1);
    }
    var aciliyor = acik && pencere.hidden;
    pencere.hidden = !acik;
    dugme.setAttribute("aria-expanded", acik ? "true" : "false");
    dugmeIcerigi(acik);
    yerlestir();
    // Telefonda pencere tüm ekranı kaplar; kapatma, sohbetin başlığındaki × ile (gomulu.js).
    dugme.style.display = acik && mobilMi() ? "none" : "inline-flex";
    if (aciliyor && pencere.animate && !hareketAzalt()) {
      pencere.animate([{ opacity: 0, transform: "translateY(12px) scale(.96)" },
                       { opacity: 1, transform: "none" }],
                      { duration: 220, easing: "cubic-bezier(.2,.8,.2,1)" });
    }
  }

  function hareketAzalt() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  dugme.addEventListener("click", function () { ac(pencere.hidden); });
  dugme.addEventListener("focus", function () {
    var klavye = true;
    try { klavye = dugme.matches(":focus-visible"); } catch (e) { klavye = true; }
    if (klavye) { dugme.style.boxShadow = ODAK_GOLGE; }
  });
  dugme.addEventListener("blur", function () { dugme.style.boxShadow = GOLGE; });
  // Sitedeki [data-sohbet-ac] öğeleri: tek, devredilmiş dinleyici; paneli açar, odağı sohbete taşır.
  document.addEventListener("click", function (olay) {
    var hedef = olay.target && olay.target.closest ? olay.target.closest("[data-sohbet-ac]") : null;
    if (!hedef) { return; }
    var istenen = hedef.getAttribute("data-sohbet-ac");
    if (istenen && istenen !== slug) { return; }
    olay.preventDefault();
    ac(true);
    cerceve.focus();
  });
  document.addEventListener("keydown", function (olay) {
    if (olay.key === "Escape" && !pencere.hidden) { ac(false); dugme.focus(); }
  });
  // Odak sohbetin içindeyken Escape iframe'e gider; gomulu.js oradan "kapat" mesajı yollar.
  // Yalnızca kendi iframe'imizden ve SupportDesk kökeninden gelen mesaj kabul edilir.
  window.addEventListener("message", function (olay) {
    if (olay.source !== cerceve.contentWindow || olay.origin !== kok) { return; }
    var veri = olay.data;
    if (!veri || veri.supportdesk !== "kapat" || pencere.hidden) { return; }
    ac(false);
    dugme.focus();
  });
  window.addEventListener("resize", function () { if (!pencere.hidden) { yerlestir(); } });

  dugmeIcerigi(false);
  kapsayici.appendChild(pencere);
  kapsayici.appendChild(dugme);

  function ekle() { document.body.appendChild(kapsayici); }
  if (document.body) { ekle(); } else { document.addEventListener("DOMContentLoaded", ekle); }
})();

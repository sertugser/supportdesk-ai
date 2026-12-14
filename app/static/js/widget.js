/*
 * SupportDesk AI sohbet düğmesi. İşletme sitesine tek satırla eklenir:
 *
 *   <script src="https://SUNUCU/static/js/widget.js" data-business="isletme-adresi"></script>
 *
 * Sağ alta yüzen bir düğme ekler; düğmeye basınca işletmenin gömülebilir
 * sohbeti (/b/<slug>/embed) sayfanın içinde bir iframe'de açılır.
 * Kütüphane kullanılmaz; sayfaya HTML olarak metin yazılmaz (textContent).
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
  var renk = betik.getAttribute("data-color") || "#0d6efd";
  var kimlik = "supportdesk-" + slug;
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
                  background: "#fff", borderRadius: "16px", overflow: "hidden",
                  boxShadow: "0 12px 40px rgba(0,0,0,.25)" });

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
                background: renk, color: "#fff", fontSize: "26px", lineHeight: "60px",
                boxShadow: "0 6px 20px rgba(0,0,0,.25)" });

  function dugmeMetni(acik) {
    dugme.textContent = acik ? "×" : "💬";  // × ya da 💬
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
                      maxHeight: "calc(100vh - 110px)", borderRadius: "16px" });
    }
  }

  function ac(acik) {
    if (acik && !cerceve.src) {  // iframe ilk açılışta yüklenir, sayfa yavaşlamasın
      cerceve.src = kok + "/b/" + encodeURIComponent(slug) + "/embed";
    }
    pencere.hidden = !acik;
    dugme.setAttribute("aria-expanded", acik ? "true" : "false");
    dugmeMetni(acik);
    yerlestir();
    if (mobilMi()) { dugme.style.position = acik ? "fixed" : ""; dugme.style.right = acik ? "16px" : "";
                     dugme.style.top = acik ? "16px" : ""; dugme.style.zIndex = "1"; }
  }

  dugme.addEventListener("click", function () { ac(pencere.hidden); });
  document.addEventListener("keydown", function (olay) {
    if (olay.key === "Escape" && !pencere.hidden) { ac(false); dugme.focus(); }
  });
  window.addEventListener("resize", function () { if (!pencere.hidden) { yerlestir(); } });

  dugmeMetni(false);
  kapsayici.appendChild(pencere);
  kapsayici.appendChild(dugme);

  function ekle() { document.body.appendChild(kapsayici); }
  if (document.body) { ekle(); } else { document.addEventListener("DOMContentLoaded", ekle); }
})();

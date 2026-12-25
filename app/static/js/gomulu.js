/*
 * Gömülü sohbet sayfası (/b/<slug>/embed) için küçük yardımcı.
 *
 * Sohbet bir sitenin içinde iframe'de açıldığında klavye odağı iframe'in
 * içindedir; Escape tuşu bu sayfaya gelir, siteye ulaşmaz. Bu betik Escape'i
 * yakalayıp siteye "kapat" mesajı gönderir; widget.js mesajı yalnızca kendi
 * iframe'inden ve SupportDesk sunucusundan geldiyse kabul edip pencereyi kapatır.
 * Başlıktaki × düğmesi ([data-gomulu-kapat]) de aynı mesajı yollar; yalnızca
 * iframe içindeyken görünür.
 * Mesaj veri taşımaz; bu yüzden hedef köken "*" olabilir.
 */
(function () {
  "use strict";

  if (window.parent === window) { return; }  // iframe içinde değilse yapacak bir şey yok

  function kapat() { window.parent.postMessage({ supportdesk: "kapat" }, "*"); }

  document.addEventListener("keydown", function (olay) {
    if (olay.key !== "Escape" || olay.defaultPrevented) { return; }
    kapat();
  });

  var dugmeler = document.querySelectorAll("[data-gomulu-kapat]");
  for (var i = 0; i < dugmeler.length; i++) {
    dugmeler[i].hidden = false;
    dugmeler[i].addEventListener("click", kapat);
  }
})();

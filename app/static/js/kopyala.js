// Panel: data-kopyala="#alan" düğmesi alanın değerini panoya kopyalar, sonucu data-kopyala-sonuc yazar.
(function () {
  var sonuc = document.querySelector("[data-kopyala-sonuc]");
  function yaz(metin) { if (sonuc) { sonuc.textContent = metin; } }
  document.querySelectorAll("[data-kopyala]").forEach(function (dugme) {
    dugme.addEventListener("click", function () {
      var alan = document.querySelector(dugme.getAttribute("data-kopyala"));
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(alan.value).then(function () { yaz("Kopyalandı."); },
          function () { alan.select(); yaz("Kopyalanamadı; seçili metni Ctrl+C ile kopyalayın."); });
      } else {
        alan.select();
        yaz(document.execCommand("copy") ? "Kopyalandı." : "Seçili metni Ctrl+C ile kopyalayın.");
      }
    });
  });
})();

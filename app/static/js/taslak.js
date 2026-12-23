// Yanıt taslağı hazırlanırken düğmeyi kilitler: model birkaç saniye sürer, ikinci istek gitmesin.
(function () {
  var form = document.querySelector("[data-taslak-formu]");
  if (!form) return;
  var dugme = form.querySelector("button[type=submit]");
  var metin = dugme.textContent;
  form.addEventListener("submit", function () {
    dugme.disabled = true;
    dugme.textContent = "Taslak hazırlanıyor…";
  });
  // Tarayıcının geri düğmesiyle dönülürse düğme yeniden kullanılabilsin.
  window.addEventListener("pageshow", function () {
    dugme.disabled = false;
    dugme.textContent = metin;
  });
})();

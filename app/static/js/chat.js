/*
 * SupportDesk AI sohbet kutusu (SD-08/A). Kütüphane yok, yalnızca fetch.
 *
 * Sayfadaki [data-sohbet] kutusunu bulur, mesajı POST /api/b/<slug>/chat
 * adresine gönderir ve cevabı balon olarak ekler. Güvenlik:
 * - Metinler yalnızca textContent ile eklenir; hiçbir metin HTML olarak yorumlanmaz (XSS).
 * - CSRF belirteci <meta name="csrf-token"> değerinden X-CSRFToken başlığıyla gider.
 * Her asistan cevabının altında 👍/👎 düğmeleri vardır (SD-11/C); oy
 * POST /api/b/<slug>/feedback adresine gider, tekrar basılırsa güncellenir.
 */
(function () {
  "use strict";

  // Hangi aracın kullanıldığını gösteren rozetler (şeffaflık).
  var ARAC_ROZETLERI = {
    get_order_status: "sipariş sorgulandı",
    estimate_price: "fiyat hesaplandı",
    search_knowledge: "bilgi bankasında arandı",
    create_ticket: "destek kaydı açıldı"
  };
  var GENEL_HATA = "Cevap alınamadı. Lütfen tekrar deneyin.";
  var BAGLANTI_HATASI = "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip tekrar deneyin.";

  function csrfBelirteci() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function SohbetKutusu(kutu) {
    this.kutu = kutu;
    this.api = kutu.getAttribute("data-api");
    this.oyApi = kutu.getAttribute("data-oy-api");
    this.mesajlar = kutu.querySelector("[data-mesajlar]");
    this.form = kutu.querySelector("[data-sohbet-form]");
    this.alanlar = kutu.querySelector("[data-sohbet-alanlar]");
    this.girdi = kutu.querySelector("[data-sohbet-girdi]");
    // /b/<slug>?c=<id> ile açıldıysa aynı konuşmaya devam edilir (SD-08/B).
    var onceki = parseInt(kutu.getAttribute("data-konusma") || "", 10);
    this.konusmaId = onceki > 0 ? onceki : null;
    this.bekliyor = false;
    if (!this.form || !this.girdi || !this.api) { return; }  // ör. işletme sahibi: form yok
    var self = this;
    // Geçmişten gelen cevaplar: sunucu kimliği ve önceki oyu yazar.
    var eskiler = this.mesajlar.querySelectorAll("[data-mesaj-id]");
    for (var i = 0; i < eskiler.length; i++) {
      self.oyDugmeleri(eskiler[i], parseInt(eskiler[i].getAttribute("data-mesaj-id"), 10),
                       parseInt(eskiler[i].getAttribute("data-oy") || "0", 10));
    }
    this.baglan();
  }

  SohbetKutusu.prototype.baglan = function () {
    var self = this;
    this.form.addEventListener("submit", function (olay) {
      olay.preventDefault();
      self.gonder(self.girdi.value);
    });
    // Enter gönderir, Shift+Enter yeni satır.
    this.girdi.addEventListener("keydown", function (olay) {
      if (olay.key === "Enter" && !olay.shiftKey && !olay.isComposing) {
        olay.preventDefault();
        self.gonder(self.girdi.value);
      }
    });
    this.girdi.addEventListener("input", function () { self.yukseklikAyarla(); });
    // Öneri düğmeleri: tıklanan soru gönderilir; ilk mesajdan sonra kutu kalkar.
    this.oneriler = this.kutu.querySelector("[data-oneriler]");
    if (this.oneriler) {
      this.oneriler.addEventListener("click", function (olay) {
        var dugme = olay.target.closest("[data-oneri]");
        if (dugme && !self.bekliyor) { self.gonder(dugme.textContent); }
      });
    }
    this.alanlar.disabled = false;
    this.asagiKaydir();
    this.girdi.focus({ preventScroll: true });
  };

  SohbetKutusu.prototype.yukseklikAyarla = function () {
    this.girdi.style.height = "auto";
    this.girdi.style.height = Math.min(this.girdi.scrollHeight, 140) + "px";
  };

  SohbetKutusu.prototype.asagiKaydir = function () {
    this.mesajlar.scrollTop = this.mesajlar.scrollHeight;
  };

  SohbetKutusu.prototype.balon = function (tur, metin) {
    var el = document.createElement("div");
    el.className = "mesaj mesaj-" + tur;
    el.textContent = metin;
    this.mesajlar.appendChild(el);
    this.asagiKaydir();
    return el;
  };

  // Kart parçası: etiket, sınıf ve metin; metin her zaman textContent ile girer.
  function el(etiket, sinif, metin) {
    var e = document.createElement(etiket);
    if (sinif) { e.className = sinif; }
    if (metin !== undefined && metin !== null) { e.textContent = metin; }
    return e;
  }

  // Cevabın altındaki kartlar: asistanın bu turda araçtan aldığı gerçek veri
  // (services/chat_cards.py). Modelin cümlesinden bağımsızdır.
  var KART_CIZICILERI = {
    price: function (kart) {
      var k = el("div", "kart kart-fiyat");
      k.appendChild(el("div", "kart-baslik", "Fiyat hesabı · " + kart.rule));
      var liste = el("ul", "kart-adimlar");
      (kart.steps || []).forEach(function (adim) { liste.appendChild(el("li", "", adim)); });
      k.appendChild(liste);
      var toplam = el("div", "kart-toplam");
      toplam.appendChild(el("span", "", "Tahmini toplam"));
      toplam.appendChild(el("strong", "", kart.total));
      k.appendChild(toplam);
      k.appendChild(el("div", "kart-kaynak", "İşletmenin fiyat kuralıyla hesaplandı"));
      return k;
    },
    order: function (kart) {
      var k = el("div", "kart kart-siparis");
      var baslik = el("div", "kart-baslik", "Sipariş " + kart.reference_code);
      if (kart.cancelled) {
        baslik.appendChild(el("span", "badge text-bg-danger ms-2", kart.status_label));
      }
      k.appendChild(baslik);
      if (!kart.cancelled) {
        var serit = el("ol", "kart-serit");
        var sira = -1;
        (kart.stages || []).forEach(function (asama, i) { if (asama.key === kart.status) { sira = i; } });
        (kart.stages || []).forEach(function (asama, i) {
          var adim = el("li", i < sira ? "tamam" : (i === sira ? "simdi" : ""), asama.label);
          if (i === sira) { adim.setAttribute("aria-current", "step"); }
          serit.appendChild(adim);
        });
        k.appendChild(serit);
      }
      var bilgi = el("div", "kart-satirlar");
      if (kart.estimated_delivery) { bilgi.appendChild(el("div", "", "Tahmini teslim: " + kart.estimated_delivery)); }
      if (kart.total) { bilgi.appendChild(el("div", "", "Tutar: " + kart.total)); }
      k.appendChild(bilgi);
      k.appendChild(el("div", "kart-kaynak", "Sipariş kaydından okundu"));
      return k;
    },
    ticket: function (kart) {
      var k = el("div", "kart kart-kayit");
      k.appendChild(el("div", "kart-baslik",
        "Destek kaydı " + kart.reference_code + (kart.created ? " açıldı" : " güncellendi")));
      k.appendChild(el("div", "kart-satirlar", "İşletme size en kısa sürede dönüş yapacak."));
      return k;
    },
    knowledge: function (kart) {
      var k = el("div", "kart kart-bilgi");
      k.appendChild(el("div", "kart-kaynak", "Kaynak: işletmenin bilgi kaydı “" + kart.title + "”"));
      return k;
    }
  };

  SohbetKutusu.prototype.kartlar = function (kartlar) {
    var self = this;
    (kartlar || []).forEach(function (kart) {
      var ciz = kart && KART_CIZICILERI[kart.type];
      if (ciz) { self.mesajlar.appendChild(ciz(kart)); }
    });
    this.asagiKaydir();
  };

  SohbetKutusu.prototype.rozetler = function (araclar) {
    if (!araclar || !araclar.length) { return; }
    var satir = document.createElement("div");
    satir.className = "arac-rozetleri";
    araclar.forEach(function (ad) {
      var rozet = document.createElement("span");
      rozet.className = "badge rounded-pill text-bg-light border";
      rozet.textContent = ARAC_ROZETLERI[ad] || ad;
      satir.appendChild(rozet);
    });
    this.mesajlar.appendChild(satir);
    this.asagiKaydir();
  };

  // 👍/👎: tek tıkla kaydedilir; seçili oy aria-pressed ile belirtilir.
  SohbetKutusu.prototype.oyDugmeleri = function (balon, mesajId, mevcut) {
    if (!this.oyApi || !(mesajId > 0)) { return; }
    var self = this;
    var grup = document.createElement("div");
    grup.className = "oy-dugmeleri";
    grup.setAttribute("role", "group");
    grup.setAttribute("aria-label", "Bu cevap işinize yaradı mı?");
    var durum = document.createElement("span");
    durum.className = "visually-hidden";
    durum.setAttribute("aria-live", "polite");
    var dugmeler = [[1, "👍", "Faydalı"], [-1, "👎", "Faydalı değil"]].map(function (s) {
      var d = document.createElement("button");
      d.type = "button";
      d.className = "btn btn-sm btn-link oy-dugmesi";
      d.textContent = s[1];
      d.title = s[2];
      d.setAttribute("aria-label", s[2]);
      d.setAttribute("aria-pressed", String(mevcut === s[0]));
      d.addEventListener("click", function () { gonder(s[0]); });
      grup.appendChild(d);
      return { oy: s[0], el: d };
    });
    grup.appendChild(durum);
    function isaretle(oy) {
      dugmeler.forEach(function (x) { x.el.setAttribute("aria-pressed", String(x.oy === oy)); });
    }
    function gonder(oy) {
      dugmeler.forEach(function (x) { x.el.disabled = true; });
      fetch(self.oyApi, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "Accept": "application/json",
                   "X-CSRFToken": csrfBelirteci() },
        body: JSON.stringify({ message_id: mesajId, rating: oy })
      }).then(function (cevap) { return cevap.json().catch(function () { return null; }); })
        .then(function (veri) {
          if (veri && veri.ok) {
            isaretle(veri.data.rating);
            durum.textContent = "Geri bildiriminiz kaydedildi.";
          } else {
            durum.textContent = "Geri bildirim kaydedilemedi.";
          }
        })
        .catch(function () { durum.textContent = "Geri bildirim kaydedilemedi."; })
        .then(function () { dugmeler.forEach(function (x) { x.el.disabled = false; }); });
    }
    balon.insertAdjacentElement("afterend", grup);
  };

  SohbetKutusu.prototype.yaziyor = function (goster) {
    if (goster) {
      this.yaziyorEl = this.balon("asistan", "Yazıyor…");
      this.yaziyorEl.classList.add("mesaj-yaziyor");
      this.yaziyorEl.setAttribute("aria-label", "Asistan yazıyor");
    } else if (this.yaziyorEl) {
      this.yaziyorEl.remove();
      this.yaziyorEl = null;
    }
  };

  SohbetKutusu.prototype.hata = function (metin, mesaj) {
    var self = this;
    var kutu = document.createElement("div");
    kutu.className = "mesaj mesaj-hata alert alert-warning py-2 mb-0 small d-flex flex-wrap align-items-center gap-2";
    kutu.setAttribute("role", "alert");
    var yazi = document.createElement("span");
    yazi.className = "me-auto";
    yazi.textContent = metin;
    kutu.appendChild(yazi);
    if (mesaj !== null) {
      var dugme = document.createElement("button");
      dugme.type = "button";
      dugme.className = "btn btn-sm btn-outline-secondary";
      dugme.textContent = "Tekrar dene";
      dugme.addEventListener("click", function () {
        kutu.remove();
        self.gonder(mesaj, true);
      });
      kutu.appendChild(dugme);
    }
    this.mesajlar.appendChild(kutu);
    this.asagiKaydir();
  };

  SohbetKutusu.prototype.kilitle = function (kilitli) {
    this.bekliyor = kilitli;
    this.alanlar.disabled = kilitli;
    if (!kilitli) { this.girdi.focus({ preventScroll: true }); }
  };

  SohbetKutusu.prototype.gonder = function (metin, tekrar) {
    var self = this;
    metin = (metin || "").trim();
    if (!metin || this.bekliyor) { return; }
    if (this.oneriler) {
      this.oneriler.remove();
      this.oneriler = null;
    }
    if (!tekrar) {
      this.balon("musteri", metin);
      this.girdi.value = "";
      this.yukseklikAyarla();
    }
    this.kilitle(true);
    this.yaziyor(true);

    var govde = { message: metin };
    if (this.konusmaId !== null) { govde.conversation_id = this.konusmaId; }

    fetch(this.api, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-CSRFToken": csrfBelirteci()
      },
      body: JSON.stringify(govde)
    }).then(function (cevap) {
      return cevap.json().catch(function () { return null; }).then(function (veri) {
        return { durum: cevap.status, veri: veri };
      });
    }).then(function (sonuc) {
      self.yaziyor(false);
      var veri = sonuc.veri;
      if (veri && veri.ok && veri.data) {
        self.konusmaId = veri.data.conversation_id;
        var balon = self.balon("asistan", veri.data.answer || "");
        self.kartlar(veri.data.cards);
        self.rozetler(veri.data.tools_used);
        self.oyDugmeleri(self.mesajlar.lastElementChild || balon, veri.data.message_id, 0);
        self.asagiKaydir();
        return;
      }
      var mesaj = (veri && veri.error && veri.error.message) || GENEL_HATA;
      if (sonuc.durum === 401) {
        self.hata(mesaj + " Sayfayı yenileyip giriş yapın.", null);
      } else if (sonuc.durum === 400 || sonuc.durum === 403 || sonuc.durum === 404) {
        self.hata(mesaj, null);  // tekrar denemek aynı sonucu verir
      } else {
        self.hata(mesaj, metin);  // 429, 5xx: tekrar denenebilir
      }
    }).catch(function () {
      self.yaziyor(false);
      self.hata(BAGLANTI_HATASI, metin);
    }).then(function () {
      self.kilitle(false);
    });
  };

  function baslat() {
    var kutular = document.querySelectorAll("[data-sohbet]");
    for (var i = 0; i < kutular.length; i++) { new SohbetKutusu(kutular[i]); }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", baslat);
  } else {
    baslat();
  }
})();

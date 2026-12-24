/*
 * SupportDesk AI sohbet kutusu (SD-08/A). Kütüphane yok, yalnızca fetch.
 *
 * Sayfadaki [data-sohbet] kutusunu bulur, mesajı POST /api/b/<slug>/chat
 * adresine gönderir ve cevabı balon olarak ekler. Güvenlik:
 * - Metinler yalnızca textContent ile eklenir; hiçbir metin HTML olarak yorumlanmaz (XSS).
 * - CSRF belirteci <meta name="csrf-token"> değerinden X-CSRFToken başlığıyla gider.
 * Her asistan cevabının altında olumlu/olumsuz oy düğmeleri vardır (SD-11/C); oy
 * POST /api/b/<slug>/feedback adresine gider, tekrar basılırsa güncellenir.
 * Cevabın üstünde o turda çalışan araçlar satır satır gösterilir (SD-15); işaretleme
 * templates/customer/_tur_ekleri.html ile sınıf sınıf, metin metin aynıdır.
 * Sipariş ve iptal özet kartlarında onay düğmesi vardır: POST /api/b/<slug>/confirm.
 * Sipariş ancak bu düğmeyle oluşur; cevap, sohbet cevabı gibi gösterilir.
 * Düğme simgeleri satır içi SVG'dir (createElementNS); emoji kullanılmaz.
 */
(function () {
  "use strict";

  // Araç adı -> araç satırının başlığı (şeffaflık). _tur_ekleri.html ARAC_ETIKETLERI ile aynı.
  var ARAC_ETIKETLERI = {
    get_order_status: "Sipariş sorgulandı",
    estimate_price: "Fiyat hesabı",
    search_knowledge: "Bilgi bankasında arandı",
    create_ticket: "Destek kaydı",
    suggest_products: "Ürünlere bakıldı",
    prepare_order: "Sipariş özeti",
    cancel_order: "İptal özeti",
    confirm_order: "Sipariş oluşturuldu",
    confirm_cancel: "Sipariş iptal edildi"
  };
  var SVG_NS = "http://www.w3.org/2000/svg";
  // Oy simgeleri: 24x24 çizgi yolları (başparmak yukarı / aşağı), renk currentColor.
  var OY_SIMGELERI = {
    "1": ["M3 10h4v11H3z", "M7 10l4-7c1.7 0 3 1.3 3 3v3h5a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 17.8 21H7"],
    "-1": ["M3 14h4V3H3z", "M7 14l4 7c1.7 0 3-1.3 3-3v-3h5a2 2 0 0 0 2-2.3l-1.2-7A2 2 0 0 0 17.8 3H7"]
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
    this.onayApi = kutu.getAttribute("data-onay-api");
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
    // Kartlardaki onay düğmeleri (canlı ve geçmişten gelen kartlar aynı).
    this.mesajlar.addEventListener("click", function (olay) {
      var dugme = olay.target.closest("[data-onay]");
      if (dugme) { self.onayla(dugme); }
    });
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

  // Satır içi SVG simge: yalnızca sabit yollar; ekran okuyucudan gizli (etiket düğmede).
  function simge(yollar) {
    var svg = document.createElementNS(SVG_NS, "svg");
    var nitelikler = { viewBox: "0 0 24 24", width: "16", height: "16", fill: "none",
                       stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round",
                       "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false" };
    Object.keys(nitelikler).forEach(function (ad) { svg.setAttribute(ad, nitelikler[ad]); });
    yollar.forEach(function (d) {
      var yol = document.createElementNS(SVG_NS, "path");
      yol.setAttribute("d", d);
      svg.appendChild(yol);
    });
    return svg;
  }

  // Tek araç satırı: Türkçe başlık ve kısa sonuç. Kod adı, argümanlar ve süre müşteriye
  // gösterilmez; işletme panelindeki konuşma ayrıntısında görünür.
  function aracSatiri(adim) {
    var satir = el("div", "arac-satiri" + (adim.ok ? "" : " arac-hata"));
    // Yerleşik nesne adları (constructor, toString) etiket sayılmasın: yalnız kendi anahtarları.
    var bilinen = Object.prototype.hasOwnProperty.call(ARAC_ETIKETLERI, adim.tool);
    satir.appendChild(el("span", "arac-baslik", bilinen ? ARAC_ETIKETLERI[adim.tool] : "İşlem yapıldı"));
    if (adim.summary) { satir.appendChild(el("span", "arac-sonuc", "→ " + adim.summary)); }
    return satir;
  }

  // Cevabın altındaki kartlar: asistanın bu turda araçtan aldığı gerçek veri
  // (services/chat_cards.py). Modelin cümlesinden bağımsızdır.
  function onayKarti(kart) {
    var yeni = kart.type === "order_draft";
    var k = el("div", "kart kart-onay");
    k.appendChild(el("div", "kart-baslik",
      yeni ? "Sipariş özeti · " + kart.summary : "Sipariş iptali · " + kart.reference_code));
    var liste = el("ul", "kart-adimlar");
    (kart.steps || []).forEach(function (adim) { liste.appendChild(el("li", "", adim)); });
    if (kart.note) { liste.appendChild(el("li", "", "Not: " + kart.note)); }
    k.appendChild(liste);
    var toplam = el("div", "kart-toplam");
    toplam.appendChild(el("span", "", "Toplam"));
    toplam.appendChild(el("strong", "", kart.total));
    k.appendChild(toplam);
    if (kart.confirmed) {
      k.appendChild(el("div", "kart-kaynak", yeni ? "Onaylandı: " + kart.reference_code : "İptal onaylandı"));
      return k;
    }
    if (yeni) {
      k.appendChild(el("div", "kart-kaynak", "Şu an ödeme alınmaz. Ödeme ve teslimatı işletmeyle görüşürsünüz."));
    }
    var dugme = el("button", "btn btn-sm " + (yeni ? "btn-primary" : "btn-outline-danger") + " kart-dugme",
                   yeni ? "Siparişi onayla" : "İptali onayla");
    dugme.type = "button";
    dugme.setAttribute("data-onay", kart.draft_id);
    k.appendChild(dugme);
    return k;
  }

  var KART_CIZICILERI = {
    order_draft: onayKarti,
    cancel_draft: onayKarti,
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
        baslik.appendChild(el("span", "durum-rozet durum-cancelled ms-2", kart.status_label));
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

  // Kartlar balonun ardında tek kapta: div.tur-kartlari[data-kartlar] (geçmişteki gibi).
  SohbetKutusu.prototype.kartlar = function (kartlar) {
    var kap = el("div", "tur-kartlari");
    kap.setAttribute("data-kartlar", "");
    (kartlar || []).forEach(function (kart) {
      var ciz = kart && KART_CIZICILERI[kart.type];
      if (ciz) { kap.appendChild(ciz(kart)); }
    });
    if (!kap.firstChild) { return null; }
    this.mesajlar.appendChild(kap);
    this.asagiKaydir();
    return kap;
  };

  // Balonun üstündeki araç satırları: div.arac-adimlari[data-adimlar]. Adım bilgisi
  // gelmediyse (steps boş) kullanılan araçlar yalnızca başlıklarıyla gösterilir.
  SohbetKutusu.prototype.adimlar = function (adimlar, araclar) {
    var liste = (adimlar && adimlar.length) ? adimlar
      : (araclar || []).map(function (ad) { return { tool: ad, args: {}, summary: "", ok: true, ms: null }; });
    if (!liste.length) { return null; }
    var kap = el("div", "arac-adimlari");
    kap.setAttribute("data-adimlar", "");
    liste.forEach(function (adim) { if (adim && adim.tool) { kap.appendChild(aracSatiri(adim)); } });
    if (!kap.firstChild) { return null; }
    this.mesajlar.appendChild(kap);
    this.asagiKaydir();
    return kap;
  };

  // Olumlu/olumsuz oy: tek tıkla kaydedilir; seçili oy aria-pressed ile belirtilir.
  // Grup balonun, balonun hemen ardında kart kabı varsa onun arkasına eklenir.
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
    var dugmeler = [[1, "Faydalı"], [-1, "Faydalı değil"]].map(function (s) {
      var d = document.createElement("button");
      d.type = "button";
      d.className = "btn btn-sm btn-link oy-dugmesi";
      d.appendChild(simge(OY_SIMGELERI[String(s[0])]));
      d.title = s[1];
      d.setAttribute("aria-label", s[1]);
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
    var sonraki = balon.nextElementSibling;
    var dayanak = (sonraki && sonraki.hasAttribute("data-kartlar")) ? sonraki : balon;
    dayanak.insertAdjacentElement("afterend", grup);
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

  // Sıra: araç satırları -> balon -> kartlar -> oy düğmeleri (geçmiş sohbetle aynı).
  SohbetKutusu.prototype.cevapGoster = function (veri) {
    this.konusmaId = veri.data.conversation_id;
    // Sayfa yenilenince aynı konuşma açılsın (yalnızca /b/<slug>; gömülü pencerede yok).
    var sayfa = this.kutu.getAttribute("data-sayfa");
    if (sayfa) {
      window.history.replaceState(null, "", sayfa + "?c=" + this.konusmaId);
      var yeni = this.kutu.querySelector("[data-yeni-sohbet]");
      if (yeni) { yeni.hidden = false; }
    }
    this.adimlar(veri.data.steps, veri.data.tools_used);
    var balon = this.balon("asistan", veri.data.answer || "");
    this.kartlar(veri.data.cards);
    this.oyDugmeleri(balon, veri.data.message_id, 0);
    this.asagiKaydir();
  };

  SohbetKutusu.prototype.onayla = function (dugme) {
    var self = this;
    if (this.bekliyor || !this.onayApi) { return; }
    this.kilitle(true);
    dugme.disabled = true;
    fetch(this.onayApi, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "Accept": "application/json",
                 "X-CSRFToken": csrfBelirteci() },
      body: JSON.stringify({ draft_id: parseInt(dugme.getAttribute("data-onay"), 10) })
    }).then(function (cevap) { return cevap.json().catch(function () { return null; }); })
      .then(function (veri) {
        if (veri && veri.ok && veri.data) {
          dugme.replaceWith(el("div", "kart-kaynak", "Onaylandı"));
          self.cevapGoster(veri);
          return;
        }
        dugme.disabled = false;
        self.hata((veri && veri.error && veri.error.message) || GENEL_HATA, null);
      })
      .catch(function () {
        dugme.disabled = false;  // yeniden basmak güvenli: taslak bir kez kullanılır
        self.hata(BAGLANTI_HATASI, null);
      })
      .then(function () { self.kilitle(false); });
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
        self.cevapGoster(veri);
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

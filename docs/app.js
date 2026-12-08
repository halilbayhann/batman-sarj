/* Batman Şarj — uygulama (internet varsa güncel veriyi çeker, yoksa son kaydedileni gösterir) */
(function () {
  "use strict";
  var SURUM = "1.0";
  var DEPO = "halilbayhann/batman-sarj";
  var KESTIRME = "Batman Şarj Güncelle";
  var GUNCELLE_URL = "https://oacwdyndmxbxpfqaqfqq.supabase.co/functions/v1/batman-guncelle";   // sunucu/batman-guncelle
  var OTOMATIK_SAATLER = [7, 13, 19];
  var ESKI_SAAT = 9;                        // bundan eski veri sarı uyarıyla gösterilir
  var ILCE_MERKEZ = { "Merkez": [37.883574, 41.127756], "Beşiri": [37.916246, 41.292768], "Gercüş": [37.568309, 41.385236],
    "Hasankeyf": [37.730469, 41.416086], "Kozluk": [38.192585, 41.48829], "Sason": [38.333905, 41.420204] };
  var ILCE_SIRA = ["Merkez", "Beşiri", "Gercüş", "Hasankeyf", "Kozluk", "Sason"];
  var YOL_KATSAYI = 1.3;                    // kuş uçuşu → yaklaşık yol
  var ARAC_MODELLERI = [
    { id: "togg-std", ad: "Togg T10X · Standart Menzil", batarya: 52.4 },
    { id: "togg-uzun", ad: "Togg T10X · Uzun Menzil", batarya: 88.5 },
    { id: "diger", ad: "Diğer (elle gir)", batarya: null }
  ];

  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

  // ---------- tercihler (yalnız bu telefonda saklanır) ----------
  function oku(k, v) { try { var x = localStorage.getItem("bs_" + k); return x === null ? v : x; } catch (e) { return v; } }
  function yazT(k, v) { try { localStorage.setItem("bs_" + k, v); } catch (e) {} }
  function okuJ(k, v) { try { var x = localStorage.getItem("bs_" + k); return x ? JSON.parse(x) : v; } catch (e) { return v; } }
  function yazJ(k, v) { yazT(k, JSON.stringify(v)); }
  var S = {
    sekme: oku("sekme", "ana"), tip: oku("tip", "dc"), kmp: oku("kmp", "kartlarim"), ref: oku("ref", ""),
    konum: okuJ("konum", null), fav: okuJ("fav", []), kartlar: okuJ("kartlar", null),
    arac: okuJ("arac", { model: "", batarya: null, tuketim: 17, bas: 20, son: 80, yakit: "benzin", yakitTuk: 7, evTl: null }),
    harApp: oku("harApp", "sor"), tema: oku("tema", "oto"),
    lf: oku("lf", "tumu"), ozel: oku("ozel", "0") === "1", ilce: oku("ilce", ""), grafikTip: null,
    istek: +oku("istek", "0"), yigin: []
  };

  // ---------- yardımcılar ----------
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function para(x) { return x.toFixed(2).replace(".", ","); }
  function aralik(a) { if (!a) return null; return a[0] === a[1] ? para(a[0]) : para(a[0]) + "–" + para(a[1]); }
  function tl(x) { return Math.round(x).toLocaleString("tr-TR") + " ₺"; }
  function km(m) { return m < 950 ? Math.round(m / 10) * 10 + " m" : (m / 1000).toFixed(m < 9500 ? 1 : 0).replace(".", ",") + " km"; }
  function sayiTr(x, h) { return x.toFixed(h == null ? 1 : h).replace(".", ","); }
  function tarihNesne(iso) { return new Date(iso.length === 10 ? iso + "T12:00:00" : iso); }
  function tarih(iso, uzun) {
    if (!iso) return "";
    return tarihNesne(iso).toLocaleDateString("tr-TR", uzun ? { day: "numeric", month: "long", year: "numeric" } : { day: "numeric", month: "short" });
  }
  function saat(iso) { return tarihNesne(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }); }
  function once(iso) {
    var dk = Math.round((Date.now() - tarihNesne(iso).getTime()) / 60000);
    if (dk < 2) return "az önce";
    if (dk < 60) return dk + " dk önce";
    var s = Math.round(dk / 60);
    if (s < 24) return s + " sa önce";
    var g = Math.round(s / 24);
    return g === 1 ? "dün" : g + " gün önce";
  }
  function saatFarki(iso) { return (Date.now() - tarihNesne(iso).getTime()) / 36e5; }
  function bugunISO() { var d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
  function gunFarki(iso) { return Math.round((new Date(iso + "T12:00:00") - new Date(bugunISO() + "T12:00:00")) / 864e5); }
  function renk(ad) { var h = 0; for (var i = 0; i < ad.length; i++) h = (h * 31 + ad.charCodeAt(i)) % 360; return "hsl(" + h + ",48%,42%)"; }
  function harf(ad) { var p = ad.replace(/\(.*\)/, "").replace(/[·×].*$/, "").trim().split(/\s+/); return (p.length > 1 && p[1].length > 1 && !/^Şarj$|^Mobilite$|^Bankası$|^BBVA$/.test(p[1]) ? p[0][0] + p[1][0] : p[0].slice(0, 2)).toLocaleUpperCase("tr"); }
  // firma logoları tek görselde (ikon/firmalar.jpg, toplayici/logolar.py üretir); logosu olmayan harfle gösterilir
  var LOGO_SIRA = ["asplus", "astor", "checkpoint", "esarj", "fastgo", "otojet", "otopriz", "promaster", "sarjmatik", "trugo", "turuncu", "tuvturk", "voltrun", "wat", "zes"];
  function avatar(ad, kucukMu, fid) {          // kucukMu: true → küçük, "mini" → yazı içinde (logosuzsa hiç gösterilmez)
    var i = fid ? LOGO_SIRA.indexOf(fid) : -1, n = LOGO_SIRA.length;
    if (kucukMu === "mini" && i < 0) return "";
    if (i >= 0) return '<span class="avatar logo' + (kucukMu === "mini" ? " mini" : kucukMu ? " kucuk" : "") + '" style="background-size:' + n * 100 + "% 100%;background-position:" + (i / (n - 1) * 100).toFixed(3) + '% 0" aria-hidden="true"></span>';
    return '<span class="avatar' + (kucukMu ? " kucuk" : "") + '" style="background:' + renk(ad) + '" aria-hidden="true">' + esc(harf(ad)) + "</span>";
  }
  function kucuk(s) { return String(s || "").toLocaleLowerCase("tr"); }
  function kisalt(s, n) { s = String(s || ""); return s.length <= n ? s : s.slice(0, n).replace(/\s+\S*$/, "") + "…"; }
  function ilBas(s) { s = String(s || ""); return s.charAt(0) + s.slice(1).toLocaleLowerCase("tr"); }
  function mesafe(a, b) {
    var r = 6371000, p1 = a[0] * Math.PI / 180, p2 = b[0] * Math.PI / 180, dp = p2 - p1, dl = (b[1] - a[1]) * Math.PI / 180;
    var h = Math.sin(dp / 2) * Math.sin(dp / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
    return 2 * r * Math.asin(Math.sqrt(h));
  }
  // ---------- yol tarifi: hangi haritayla açılacağı sorulur (Aracım'dan ya da "hatırla" ile sabitlenebilir) ----------
  var ANDROID = /Android/i.test(navigator.userAgent), MOBIL = IOS || ANDROID, APPLE = IOS || /Macintosh/.test(navigator.userAgent);
  // ios: uygulamayı yalnız iPhone'da doğrudan açan bağlantı · uyg: iPhone ve Android'de · web: bilgisayarda ve "Tarayıcıda aç"
  var HARITALAR = [
    { id: "google", ad: "Google Haritalar", ios: "comgooglemaps://?daddr={la},{lo}&directionsmode=driving", web: "https://www.google.com/maps/dir/?api=1&destination={la},{lo}&travelmode=driving" },
    { id: "yandexnavi", ad: "Yandex Navigasyon", uyg: "yandexnavi://build_route_on_map?lat_to={la}&lon_to={lo}", web: "https://yandex.com.tr/harita/?rtext=~{la},{lo}&rtt=auto" },
    { id: "yandexmaps", ad: "Yandex Haritalar", uyg: "yandexmaps://maps.yandex.ru/?rtext=~{la},{lo}&rtt=auto", web: "https://yandex.com.tr/harita/?rtext=~{la},{lo}&rtt=auto" },
    { id: "waze", ad: "Waze", ios: "waze://?ll={la},{lo}&navigate=yes", web: "https://waze.com/ul?ll={la},{lo}&navigate=yes" },
    { id: "apple", ad: "Apple Haritalar", web: "https://maps.apple.com/?daddr={la},{lo}&dirflg=d", yalnizApple: true }
  ];
  function haritalar() { return HARITALAR.filter(function (h) { return !h.yalnizApple || APPLE; }); }
  function haritaBul(id) { return haritalar().filter(function (h) { return h.id === id; })[0]; }
  function haritaUrl(s, l) { return s.replace(/\{la\}/g, l.enlem).replace(/\{lo\}/g, l.boylam); }
  function yolDugme(l, sinif) { return '<button type="button" class="' + sinif + '" data-yol="' + l.id + '">Yol tarifi</button>'; }
  // gerçek bağlantı tıklaması (ana ekran uygulamasında window.open dönüşte boş sayfa bırakabiliyor)
  function disAc(url, yeni) {
    var a = document.createElement("a"); a.href = url; a.style.display = "none";
    if (yeni) { a.target = "_blank"; a.rel = "noopener"; }
    document.body.appendChild(a); a.click(); a.remove();
  }

  // ---------- firma iletişim ve uygulama (çağrı merkezleri firmaların resmî sitelerinden, 8 Ara 2026) ----------
  var FIRMA_EK = {
    asplus: { tel: "0850 308 00 21", ios: "6502053778" }, astor: { tel: "0850 400 00 00", ios: "1658407530" },
    checkpoint: { tel: "444 4 869" }, esarj: { tel: "444 83 03", ios: "982709995" }, fastgo: { ios: "6743792892" },
    otojet: { tel: "444 5 496", ios: "6444728320" }, otopriz: { tel: "0850 242 42 47", ios: "6447184127" },
    promaster: { tel: "444 4 869" }, sarjmatik: { tel: "0850 244 07 24", ios: "6472033660" },
    trugo: { tel: "0850 808 78 46", ios: "6443913003" }, turuncu: { tel: "0850 885 20 23", ios: "6444674568" },
    tuvturk: { tel: "0850 222 88 88", ios: "6450995339" }, voltrun: { ios: "1242236792" },
    wat: { tel: "0850 755 98 98", ios: "6754679342" }, zes: { tel: "0850 339 99 37", ios: "1401503272" }
  };
  var SARJTR_IOS = "1619940330";                       // EPDK Şarj@TR
  function magazaLink(ios, aranan) {
    if (!ios) return "";
    return ANDROID ? "https://play.google.com/store/search?q=" + encodeURIComponent(aranan) + "&c=apps" : "https://apps.apple.com/tr/app/id" + ios;
  }
  function telLink(tel, sinif) { return '<a class="' + (sinif || "tel") + '" href="tel:' + tel.replace(/\D/g, "") + '">📞 ' + esc(tel) + "</a>"; }
  function dis(href, yazi, sinif) { return '<a class="' + (sinif || "") + '" target="_blank" rel="noopener" href="' + esc(href) + '">' + yazi + "</a>"; }
  var bildirimZaman;
  function bildirim(m, sn) {
    var b = $("#bildirim"); b.textContent = m; b.classList.add("acik");
    clearTimeout(bildirimZaman); bildirimZaman = setTimeout(function () { b.classList.remove("acik"); }, (sn || 2.6) * 1000);
  }
  function yildizSvg(dolu) { return '<svg><use href="#i-yildiz' + (dolu ? "-dolu" : "") + '"/></svg>'; }

  // ---------- veri ----------
  var V = null, D = null, H = null;
  var FIRMALAR = [], FID = {}, LOK = [], LOKID = {}, LOKA = {}, IL_FIRMA = {}, IL_FIRMALAR = [], BANKA = null, ISIM_KALIP = [], BUGUN = bugunISO();

  function getir(yol, taze) {
    return fetch(yol + (taze ? (yol.indexOf("?") < 0 ? "?" : "&") + "t=" + Date.now() : ""), { cache: taze ? "no-store" : "default" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
  }
  function kmpDurum(k) {
    if (k.bitti || (k.bit && k.bit < BUGUN)) return "bitti";
    if (k.bas && k.bas > BUGUN) return "yakinda";
    if (k.bit) return "suruyor";
    if (k.bas) return "suresiz";
    return "tarihsiz";
  }
  function lfKey(lf) { return lf.firma || ("m:" + lf.marka); }
  function hazirla() {
    BUGUN = bugunISO();
    FIRMALAR = V.firmalar || [];
    FID = {};
    FIRMALAR.forEach(function (f) {
      FID[f.id] = f;
      f.kampanyalar.forEach(function (k) { k.durum = kmpDurum(k); k.firmaId = f.id; });
    });
    LOK = V.lokasyonlar || [];
    LOKID = {}; LOKA = {};
    LOK.forEach(function (l) { LOKID[l.id] = l; LOKA[l.anahtar] = l; });
    BANKA = V.bankalar || { kampanyalar: [], taranan: [] };
    BANKA.kampanyalar.forEach(function (k) { k.durum = kmpDurum(k); });
    IL_FIRMA = {};
    LOK.forEach(function (l) {
      l.firmalar.forEach(function (lf) {
        var key = lfKey(lf);
        var x = IL_FIRMA[key] || (IL_FIRMA[key] = { key: key, f: lf.firma ? FID[lf.firma] || null : null, marka: lf.marka, konum: 0, halkaKonum: 0, ac: 0, dc: 0, dcGuc: 0, lokler: [] });
        x.konum++; if (lf.halka) x.halkaKonum++;
        x.ac += lf.ac_sayi; x.dc += lf.dc_sayi; x.dcGuc = Math.max(x.dcGuc, lf.dc_guc || 0);
        x.lokler.push(l);
      });
    });
    IL_FIRMALAR = Object.keys(IL_FIRMA).map(function (k) { return IL_FIRMA[k]; });
    ISIM_KALIP = [];
    FIRMALAR.concat(V.diger_firmalar || []).forEach(function (f) {
      var k = kucuk(f.ad).replace(/\(.*\)/, "").replace(/ şarj| mobilite| supercharger/g, "").trim();
      ISIM_KALIP.push({ k: k, id: f.id, ad: f.ad });
    });
    [["shell", "Shell Recharge"], ["zeplin", "Zeplin"], ["sharz", "Sharz"]].forEach(function (x) { ISIM_KALIP.push({ k: x[0], id: null, ad: x[1] }); });
    // kaydedilmiş favori anahtarı artık yoksa (istasyon kaldırıldı) sessizce düşür
    S.fav = S.fav.filter(function (a) { return LOKA[a]; });
  }
  function ifAd(x) { return x.f ? x.f.ad : ilBas(x.marka); }
  function lfAd(lf) { return lf.firma && FID[lf.firma] ? FID[lf.firma].ad : ilBas(lf.marka); }
  function ifFiyat(x, tip) { return x.f ? x.f[tip] : null; }
  function lfFiyat(lf, tip) { var f = lf.firma && FID[lf.firma]; return f ? f[tip] : null; }
  // konumdaki en ucuz firma: p = herkese kendiliğinden geçen firma indirimiyle fiyat, taban = genel tarife
  function lokEnUcuz(l, tip) {
    var en = null;
    l.firmalar.forEach(function (lf) {
      if (!(tip === "dc" ? lf.dc_sayi : lf.ac_sayi)) return;
      var a = lfFiyat(lf, tip);
      if (!a) return;
      var fi = firmaIndirimHesap(lf.firma, l, tip);
      if (!en || fi.fiyat < en.p) en = { lf: lf, a: a, p: fi.fiyat, taban: fi.taban, ind: fi.ana, tip: tip };
    });
    return en;
  }
  function lokTur(l) { return l.ozel ? "ozel" : (l.dc_sayi ? "dc" : "ac"); }
  function soketYazi(lf) {
    var p = [];
    if (lf.dc_sayi) p.push("DC " + lf.dc_sayi + "×" + Math.round(lf.dc_guc) + " kW");
    if (lf.ac_sayi) p.push("AC " + lf.ac_sayi + "×" + Math.round(lf.ac_guc) + " kW");
    return p.join(" · ");
  }
  function lokSoket(l, tip) {
    var en = 0, say = 0;
    l.firmalar.forEach(function (lf) { if (tip === "dc" && lf.dc_sayi) { say += lf.dc_sayi; en = Math.max(en, lf.dc_guc); } if (tip === "ac" && lf.ac_sayi) { say += lf.ac_sayi; en = Math.max(en, lf.ac_guc); } });
    return say ? tip.toUpperCase() + " " + say + " soket · " + Math.round(en) + " kW" : "";
  }
  function refKonum() {
    if (S.ref === "konum" && S.konum) return [S.konum.la, S.konum.lo];
    if (S.ref.indexOf("y:") === 0) return ILCE_MERKEZ[S.ref.slice(2)] || null;
    return null;
  }
  function refAd() { return S.ref === "konum" ? "konumunuz" : S.ref.indexOf("y:") === 0 ? (S.ref.slice(2) === "Merkez" ? "Batman merkez" : S.ref.slice(2) + " merkezi") : ""; }
  function refYonelme() { return S.ref === "konum" ? "konumunuza" : S.ref.indexOf("y:") === 0 ? (S.ref.slice(2) === "Merkez" ? "Batman merkeze" : S.ref.slice(2) + " merkezine") : ""; }
  var ILCE_BULUNMA = { "Merkez": "Batman merkezde", "Beşiri": "Beşiri'de", "Gercüş": "Gercüş'te", "Hasankeyf": "Hasankeyf'te", "Kozluk": "Kozluk'ta", "Sason": "Sason'da" };
  function buyukBas(s) { return s.charAt(0).toLocaleUpperCase("tr") + s.slice(1); }
  function lokMesafe(l) { var r = refKonum(); return r && l.enlem != null ? mesafe(r, [l.enlem, l.boylam]) : null; }
  function kwhHesap() {
    var a = S.arac;
    if (a.batarya > 0 && a.son > a.bas) {
      var k = a.batarya * (a.son - a.bas) / 100;
      return { kwh: k, yazi: "%" + a.bas + "→%" + a.son + " = " + sayiTr(k) + " kWh" };
    }
    return { kwh: 40, yazi: "40 kWh şarj için (Aracım'dan değiştir)" };
  }

  // ---------- kampanya geçerliliği ----------
  var GENEL_KELIME = ["elektrikli", "araç", "tüm", "bütün", "seçili", "anlaşmalı", "şarj", "hızlı", "kamusal", "belirli", "olan", "ve", "yeni", "dc", "ac"];
  function kmpGecerlilik(k) {
    if (k.tur === "kredi") return { tur: "kredi", yazi: "Elektrikli araç kredisi", hepsi: [] };
    if (k.tur === "cekilis") return { tur: "cekilis", yazi: "Çekiliş", hepsi: [] };
    var i = k.indirim, ek = i ? [i.ozel_kart ? "yalnız " + i.ozel_kart + " ile" : "", i.kart_notu || ""].filter(Boolean).join(", ") : "";
    ek = ek ? " (" + ek + ")" : "";
    if (i && i.kapsam === "tum") return { tur: "genel", evet: true, hepsi: [], yazi: "Tüm şarj istasyonlarında (Batman dahil)" + ek };
    if (i && i.kapsam === "liste" && (i.firmalar || []).length) {
      var ildeki = i.firmalar.filter(function (id) { return IL_FIRMA[id]; });
      if (ildeki.length) return { tur: "firma", evet: true, hepsi: i.firmalar.slice(), yazi: "Batman'da geçerli: " + ildeki.map(function (id) { return ifAd(IL_FIRMA[id]) + " (" + IL_FIRMA[id].konum + " konum)"; }).join(", ") + ek };
      var adlar = i.firmalar.map(function (id) { return FID[id] ? FID[id].ad : ((V.diger_firmalar || []).filter(function (x) { return x.id === id; })[0] || { ad: id }).ad; });
      return { tur: "firma", evet: false, hepsi: i.firmalar.slice(), yazi: adlar.length > 3 ? "Listedeki " + adlar.length + " firmanın hiçbirinin Batman'da istasyonu yok" : adlar.join(", ") + " — Batman'da istasyonu yok" };
    }
    var t = kucuk(k.baslik + " " + (k.ozet || "") + " " + (k.banka || ""));
    var anilan = ISIM_KALIP.filter(function (x) { return x.k.length > 2 && new RegExp("(^|[^a-zçğıöşü])" + x.k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "([^a-zçğıöşü]|$)").test(t); });
    var hepsi = anilan.map(function (x) { return x.id; }).filter(Boolean);
    if (!anilan.length) {
      var m = t.match(/([a-zçğıöşü0-9'’-]{3,})\s+şarj\s+istasyon/);
      if (m && GENEL_KELIME.indexOf(m[1]) < 0) {
        var marka = m[1].replace(/['’].*$/, "");
        var ildeMi = ((V.il || {}).markalar || []).some(function (x) { return kucuk(x.marka).replace(/\s+/g, "").indexOf(marka) === 0; });
        return { tur: "firma", evet: ildeMi ? undefined : false, hepsi: [], yazi: marka.charAt(0).toLocaleUpperCase("tr") + marka.slice(1) + " istasyonlarına özel" + (ildeMi ? "" : " — Batman'da istasyonu yok") };
      }
      if (/seçili|anlaşmalı/.test(t) && /şarj/.test(t)) return { tur: "secili", hepsi: [], yazi: "Seçili istasyonlarda — hangileri olduğu kampanya sayfasında" };
      if (/şarj istasyon|şarj harcama|şarj ödeme|elektrikli araç şarj/.test(t)) return { tur: "genel", evet: true, hepsi: [], yazi: "Tüm şarj istasyonlarında (Batman dahil)" };
      return { tur: "?", hepsi: [], yazi: "" };
    }
    var ilde = anilan.filter(function (x) { return x.id && IL_FIRMA[x.id]; });
    if (ilde.length) return { tur: "firma", evet: true, hepsi: hepsi, yazi: "Batman'da geçerli: " + ilde.map(function (x) { return x.ad + " (" + IL_FIRMA[x.id].konum + " konum)"; }).join(", ") };
    return { tur: "firma", evet: false, hepsi: hepsi, yazi: anilan.map(function (x) { return x.ad; }).join(", ") + " — Batman'da istasyonu yok" };
  }
  var SIRA = { suruyor: 0, yakinda: 1, suresiz: 2, tarihsiz: 3, bitti: 4 };
  function kmpSirala(a, b) {
    return SIRA[a.durum] - SIRA[b.durum] ||
      (a.durum === "suruyor" ? (a.bit < b.bit ? -1 : a.bit > b.bit ? 1 : 0) : 0) ||
      (a.durum === "bitti" ? ((b.bit || "") < (a.bit || "") ? -1 : 1) : 0);
  }
  function kisaBitis(k) {
    if (k.durum === "suruyor") { var g = gunFarki(k.bit); return "son gün " + tarih(k.bit) + (g === 0 ? " (bugün)" : " · " + g + " gün kaldı"); }
    if (k.durum === "yakinda") return "başlangıç " + tarih(k.bas);
    if (k.durum === "bitti") return k.bit ? "bitti " + tarih(k.bit) : "süresi doldu";
    if (k.durum === "suresiz") return "bitiş tarihi yok";
    return k.tur === "kredi" ? "ürün sayfası" : "tarih belirtilmemiş";
  }
  function bankaGrubu(k) { return k.grup || String(k.banka || "").split(/[·×]/)[0].trim(); }
  function kartimVar(k) { return !!(S.kartlar && S.kartlar.indexOf(bankaGrubu(k)) >= 0); }
  function kmpHTML(k, secenek) {
    secenek = secenek || {};
    var g = kmpGecerlilik(k);
    var ust = secenek.banka ? "<b>" + esc(k.banka) + "</b> · " : "";
    return '<div class="kmp">' + ust + dis(k.link, esc(k.baslik), "bslk") +
      (k.yeni ? ' <span class="etiket yeni">Yeni</span>' : "") + (secenek.banka && kartimVar(k) ? ' <span class="etiket yesil">Kartın var</span>' : "") +
      '<div class="alt">' + esc(kisaBitis(k)) + (secenek.ozet !== false && k.ozet && kucuk(k.ozet).indexOf(kucuk(k.baslik).slice(0, 30)) < 0 ? " · " + esc(kisalt(k.ozet, secenek.uzun ? 220 : 120)) : "") + "</div>" +
      (k.durum !== "bitti" && k.indirim ? (k.tur === "kart" ? (k.indirim.oran || k.indirim.sabit) && !k.indirim.belirsiz ? '<div class="kosul">' + esc(bankaKosulYazi(k.indirim)) + "</div>" : ""
        : !k.indirim.banka && k.indirim.oran ? '<div class="kosul">' + esc(firmaKosulYazi(k.indirim)) + "</div>" : "") : "") +
      (g.yazi && k.tur === "kart" && secenek.gec !== false ? '<div class="gec' + (g.evet ? "" : " hayir") + '">' + (g.evet ? "✓ " : "") + esc(g.yazi) + "</div>" : "") + "</div>";
  }
  function bankaGruplari() {
    var gr = [];
    (BANKA.taranan || []).forEach(function (t) { if (t.grup && gr.indexOf(t.grup) < 0) gr.push(t.grup); });
    BANKA.kampanyalar.forEach(function (k) { var g = bankaGrubu(k); if (g && gr.indexOf(g) < 0) gr.push(g); });
    return gr;
  }
  function kartAdi(grup) { var t = (BANKA.taranan || []).filter(function (x) { return x.grup === grup; })[0]; return t && t.kart ? t.kart : ""; }

  // ═════════════ İNDİRİMLER ═════════════
  // Koşulları toplayıcı kampanya sayfalarından okur (k.indirim). Burada yalnız hesaplanır:
  // ana fiyat = bugün, bu konumda, herkese kendiliğinden geçen en iyi firma indirimi (firma indirimleri birleşmez);
  // üstüne kartla ödeyince bankanın vereceği ödül; kişiye/güne bağlı olanlar "koşula bağlı" diye ayrı gösterilir.
  var GUN_ADI = ["pazar", "pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi"];
  var KISI_YAZI = { dogum: "doğum gününde", favori: "favori istasyonunu seçersen", togg: "Togg sahiplerine", musteri: "firmanın müşterilerine",
    kod: "indirim koduyla", ilk: "ilk şarja" };
  function aktif(k) { return k.durum === "suruyor" || k.durum === "suresiz" || k.durum === "tarihsiz"; }
  function gunUyar(g, d) {
    d = d || new Date();
    if (g === "ay_sonu") return new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1).getDate() === 1;
    if (g === "hafta_sonu") return d.getDay() === 0 || d.getDay() === 6;
    return GUN_ADI[d.getDay()] === g;
  }
  function gunYazi(g) { return g === "ay_sonu" ? "ayın son günü" : g === "hafta_sonu" ? "hafta sonu" : g + " günleri"; }
  function kisiYazi(x) { return KISI_YAZI[x] || (x.indexOf("marka:") === 0 ? buyukBas(x.slice(6)) + " sahiplerine" : x); }
  function aracTogg() { return /^togg/.test(S.arac.model || ""); }
  function firmaIndirimleri(fid) {
    var f = FID[fid];
    return f ? f.kampanyalar.filter(function (k) { var i = k.indirim; return i && !i.banka && aktif(k) && i.kapsam !== "batman_yok" && (i.oran || i.istasyon_fiyat); }) : [];
  }
  // tek firma kampanyası → { k, fiyat, kosul: [yazı], istasyon: [lok] } ya da null (bu konumda/tipte geçmez, ucuzlatmaz)
  function indirimDegerlendir(k, l, tip, taban) {
    var i = k.indirim, kosul = [], fiyat = null, ist = null;
    if (i.tip && i.tip !== tip) return null;
    if (i.kapsam === "istasyon") {
      if (l) {
        if ((i.istasyonlar || []).indexOf(l.anahtar) < 0) return null;
        var sf = i.istasyon_fiyat && i.istasyon_fiyat[l.anahtar];
        if (sf && sf.tip === tip && sf.fiyat > 0) fiyat = sf.fiyat;
      } else {
        ist = (i.istasyonlar || []).map(function (a) { return LOKA[a]; }).filter(Boolean);
        if (!ist.length) return null;
      }
    } else if (i.kapsam === "secili") kosul.push("seçili istasyonlarda");
    if (fiyat == null && i.oran) fiyat = Math.round(taban * (100 - i.oran)) / 100;
    if (fiyat == null || !(fiyat < taban)) return null;
    if (i.gun && !gunUyar(i.gun)) kosul.push(gunYazi(i.gun));
    (i.kisi || []).forEach(function (x) { if (!(x === "togg" && aracTogg())) kosul.push(kisiYazi(x)); });
    if (ist) kosul.push("yalnız " + (ist.length === 1 ? "şu istasyonda" : "şu " + ist.length + " istasyonda"));   // adlar bağlantı olarak ardından
    return { k: k, fiyat: fiyat, kosul: kosul, istasyon: ist };
  }
  // firmanın bu konumda (l yoksa genelde) tip fiyatı → { taban, fiyat, ana, ayrica } ya da null (fiyat bilinmiyor)
  function firmaIndirimHesap(fid, l, tip) {
    var f = FID[fid], a = f && f[tip];
    if (!a) return null;
    var taban = a[1], ana = null, ayrica = [];
    firmaIndirimleri(fid).forEach(function (k) {
      var d = indirimDegerlendir(k, l, tip, taban);
      if (!d) return;
      if (!d.kosul.length) { if (!ana || d.fiyat < ana.fiyat) ana = d; }
      else ayrica.push(d);
    });
    var simdi = ana ? ana.fiyat : taban;             // firma indirimleri birleşmez: bugünkünden ucuz olmayan koşullu indirim gereksiz
    ayrica = ayrica.filter(function (d) { return d.fiyat < simdi; }).sort(function (x, y) { return x.fiyat - y.fiyat; });
    return { taban: taban, fiyat: simdi, ana: ana, ayrica: ayrica };
  }
  function bankaUygun(k, fid) {
    var i = k.indirim;
    if (k.tur !== "kart" || !aktif(k) || !i || i.belirsiz || i.ozel_kart || !(i.oran || i.sabit)) return false;
    return i.kapsam === "tum" || (i.kapsam === "liste" && (i.firmalar || []).indexOf(fid) >= 0);
  }
  function bankaOdul(i, tutar) {
    if (i.alt && tutar < i.alt) return { odul: 0, eksik: i.alt - tutar };
    if (i.ust && tutar >= i.ust) return { odul: 0, fazla: true };
    var o = i.sabit || tutar * i.oran / 100;
    [i.islem_tavan, i.tavan_ay, i.tavan].forEach(function (t) { if (t && o > t) o = t; });
    return { odul: o };
  }
  // seçili kartlardan (kart seçilmemişse bütün bankalardan) bu tutara en çok ödül veren
  function enIyiBanka(fid, tutar) {
    var secili = !!(S.kartlar && S.kartlar.length);
    var l = BANKA.kampanyalar.filter(function (k) { return bankaUygun(k, fid); })
      .map(function (k) { var r = bankaOdul(k.indirim, tutar); return { k: k, odul: r.odul, eksik: r.eksik, benim: kartimVar(k) }; })
      .sort(function (a, b) { return b.odul - a.odul || (b.benim ? 1 : 0) - (a.benim ? 1 : 0); });
    var genel = l.filter(function (x) { return x.odul > 0; })[0] || null;
    var benim = l.filter(function (x) { return x.benim && x.odul > 0; })[0] || null;
    var ipucu = l.filter(function (x) { return !x.odul && x.eksik && (!secili || x.benim); }).sort(function (a, b) { return a.eksik - b.eksik; })[0] || null;
    return { sec: secili ? benim : genel, genel: genel, secili: secili, ipucu: ipucu };
  }
  function indirimHesap(fid, l, tip, kwh) {
    var fi = firmaIndirimHesap(fid, l, tip);
    if (!fi) return null;
    var tutar = fi.fiyat * kwh, b = enIyiBanka(fid, tutar), odul = b.sec ? b.sec.odul : 0;
    return { taban: fi.taban, p1: fi.fiyat, ana: fi.ana, ayrica: fi.ayrica, banka: b, tutar: tutar, odul: odul, son: (tutar - odul) / kwh };
  }
  function bankaAdi(k) { return String(k.banka || "").replace(/\s*·\s*/, " "); }
  function odulYazi(i, odul) { return tl(odul) + (i.odul === "puan" ? " puan" : " indirim"); }
  function bankaKosulYazi(i) {
    var p = [i.sabit ? tl(i.sabit) + (i.odul === "puan" ? " puan" : " indirim") : "%" + i.oran + (i.odul === "puan" ? " puan" : " indirim")];
    if (i.alt) p.push(tl(i.alt) + " ve üzeri harcamaya");
    if (i.ust) p.push(tl(i.ust) + " altı işlemlerde");
    if (i.islem_tavan) p.push("işlem başına en çok " + tl(i.islem_tavan));
    if (i.tavan_ay) p.push("ayda en çok " + tl(i.tavan_ay));
    if (i.tavan) p.push("toplam en çok " + tl(i.tavan));
    if (i.katilim) p.push("önce katılmak gerekir");
    if (i.kart_notu) p.push(i.kart_notu);
    return p.join(" · ");
  }
  function firmaKosulYazi(i) {
    var p = ["%" + i.oran + (i.tip ? " " + i.tip.toUpperCase() : "")];
    if (i.gun) p.push(gunYazi(i.gun));
    (i.kisi || []).forEach(function (x) { p.push(kisiYazi(x)); });
    if (i.kapsam === "istasyon") {
      var ad = (i.istasyonlar || []).map(function (a) { return LOKA[a] ? LOKA[a].ad : null; }).filter(Boolean);
      p.push(ad.length ? "Batman'da: " + ad.join(", ") : "Batman'daki istasyonu listede bulunamadı");
    } else if (i.kapsam === "batman_yok") p.push("listede Batman'da istasyon yok");
    else if (i.kapsam === "secili") p.push("seçili istasyonlarda");
    if (i.otomatik && !(i.kisi || []).length) p.push("kendiliğinden uygulanır");
    return p.join(" · ");
  }
  // indirim kutusu (firma ve konum sayfası): normal → indirimli fiyat, adımlar, koşula bağlı olanlar
  function indirimBlok(fid, l, tip, kwh) {
    var h = indirimHesap(fid, l, tip, kwh);
    if (!h || !(h.ana || h.banka.sec || h.banka.genel || h.banka.ipucu || h.ayrica.length)) return "";
    var f = FID[fid], b = h.banka, s = "";
    var ucuz = h.son < h.taban - 0.004;
    s += '<div class="blok ind"><h3>İndirimlerle · ' + tip.toUpperCase() + (l ? "" : ' <span class="not">' + esc(f.ad) + "</span>") + "</h3>";
    if (ucuz) {
      s += '<div class="ind-ozet"><s class="sayi">' + para(h.taban) + '</s><span class="ok-ind">→</span><b class="sayi">' + para(h.son) + "<small> ₺/kWh</small></b>" +
        '<span class="ind-tutar sayi">' + sayiTr(kwh, 0) + " kWh ≈ <b>" + tl(h.son * kwh) + "</b> · normalde " + tl(h.taban * kwh) + "</span></div>";
    } else {
      s += '<div class="ind-ozet"><b class="sayi">' + para(h.taban) + '<small> ₺/kWh</small></b><span class="ind-tutar">Bugün ' + (l ? "burada" : "bu firmada") + " herkese geçen indirim yok.</span></div>";
    }
    if (h.ana) {
      var i = h.ana.k.indirim;
      s += '<div class="ind-adim"><span class="tik">✓</span><div>' + dis(h.ana.k.link, esc(kisalt(h.ana.k.baslik, 70))) +
        '<div class="alt">' + (i.oran ? "%" + i.oran + " · " : "") + (i.gun ? "bugün " + gunYazi(i.gun).replace(/ günleri$/, "") + " · " : "") + ((i.kisi || []).indexOf("togg") >= 0 ? "Togg'un için · " : "") +
        (i.otomatik ? "kendiliğinden uygulanır" : "koşulları kampanya sayfasında") + ' → <b class="sayi">' + para(h.p1) + " ₺</b></div></div></div>";
    }
    if (b.sec) {
      var bi = b.sec.k.indirim;
      s += '<div class="ind-adim"><span class="tik">✓</span><div><b>' + esc(bankaAdi(b.sec.k)) + "</b> ile öde " + (b.secili ? '<span class="etiket yesil">Kartın var</span>' : '<span class="etiket gri">kartın varsa</span>') +
        " · " + dis(b.sec.k.link, "kampanya ↗") + '<div class="alt">' + esc(bankaKosulYazi(bi)) + " → bu şarjda <b>" + esc(odulYazi(bi, b.sec.odul)) + "</b></div></div></div>";
    } else if (b.secili && b.genel) {
      var gs = (h.tutar - b.genel.odul) / kwh;
      s += '<div class="ind-ipucu">Seçtiğin kartlarla burada geçen kart kampanyası yok. <b>' + esc(bankaAdi(b.genel.k)) + "</b> kartıyla " + esc(odulYazi(b.genel.k.indirim, b.genel.odul)) +
        ' → <b class="sayi">' + para(gs) + " ₺/kWh</b> olurdu · " + dis(b.genel.k.link, "kampanya ↗") + "</div>";
    }
    var ii = b.ipucu && b.ipucu.k.indirim, io = ii ? bankaOdul(ii, ii.alt).odul : 0;
    if (ii && b.ipucu.eksik < h.tutar / 2 && io > (b.sec ? b.sec.odul : 0)) {    // alt sınıra yakın ve daha çok kazandırıyorsa
      s +='<div class="ind-ipucu">' + esc(bankaAdi(b.ipucu.k)) + " " + tl(ii.alt) + " ve üzeri harcamada " + esc(odulYazi(ii, io)) + " veriyor; bu şarj " + tl(h.tutar) + " (" + tl(b.ipucu.eksik) + " eksik).</div>";
    }
    if (h.ayrica.length) {
      s += "<h4>Koşula bağlı</h4>" + h.ayrica.map(function (d) {
        var ist = d.istasyon ? d.istasyon.map(function (x) { return '<a href="#" data-lok="' + x.id + '">' + esc(x.ad) + "</a>"; }).join(", ") : "";
        return '<div class="ind-kosul"><div>' + dis(d.k.link, esc(kisalt(d.k.baslik, 70))) + '<div class="alt">%' + d.k.indirim.oran + " · " +
          esc(d.kosul.join(" · ")) + (ist ? ": " + ist : "") + '</div></div><b class="sayi">' + para(d.fiyat) + "</b></div>";
      }).join("");
    }
    s += '<div class="ind-not">Koşullar kampanya sayfalarından otomatik okundu; firmanın kampanyaları birbiriyle birleşmez, en iyisi alındı. ' +
      "Banka ödülü firmanın indirimli tutarı üzerinden hesaplandı. Şarjdan önce uygulamada ve kampanya sayfasında teyit et.</div></div>";
    return s;
  }
  // öneri kartı ve listeler için tek satırlık banka notu
  function bankaSatiri(fid, p, kwh) {
    var b = enIyiBanka(fid, p * kwh);
    if (!b.sec) return "";
    return '<div class="ind-ipucu">💳 <b>' + esc(bankaAdi(b.sec.k)) + "</b> " + (b.secili ? "kartınla" : "kartıyla (varsa)") + " ödersen ≈ <b class=\"sayi\">" + para((p * kwh - b.sec.odul) / kwh) + " ₺/kWh</b> (" + esc(odulYazi(b.sec.k.indirim, b.sec.odul)) + ")</div>";
  }

  // ═════════════ ÜST BİLGİ / ŞERİTLER ═════════════
  function ustBilgi() {
    var a = $("#ust-alt");
    if (!D) { a.textContent = V && V.tarih ? "veri: " + tarih(V.tarih) : ""; return; }
    var s = saatFarki(D.calisma);
    a.textContent = "Güncellendi " + once(D.calisma) + " · " + saat(D.calisma);
    a.classList.toggle("eski", s > ESKI_SAAT);
  }
  // iş akışı :07'de (yedeği :37'de) tetiklenir, GitHub birkaç dakika geciktirebilir → "13:05–13:50 arası"
  function sonrakiOtomatik() {
    var d = new Date(), h = d.getHours() + d.getMinutes() / 60;
    function ara(s) { s = String(s).padStart(2, "0"); return s + ":05–" + s + ":50 arası"; }
    for (var i = 0; i < OTOMATIK_SAATLER.length; i++) if (OTOMATIK_SAATLER[i] + 0.84 > h) return "bugün " + ara(OTOMATIK_SAATLER[i]);
    return "yarın " + ara(OTOMATIK_SAATLER[0]);
  }
  function seritler() {
    var h = "";
    if (navigator.onLine === false) h += '<div class="serit uyari"><span>📶</span><div class="ic"><b>İnternet yok.</b> Son kaydedilen veriler gösteriliyor' + (D ? " (" + tarih(D.calisma) + " " + saat(D.calisma) + ")" : "") + ".</div></div>";
    else if (D && saatFarki(D.calisma) > ESKI_SAAT && !bekleniyor()) h += '<div class="serit uyari"><span>⏱</span><div class="ic"><b>Veriler ' + once(D.calisma) + ' güncellendi.</b> Otomatik güncelleme gecikmiş olabilir; sağ üstteki ↻ ile şimdi güncelleyebilirsin.</div></div>';
    if (bekleniyor()) h += '<div class="serit bilgi"><span>↻</span><div class="ic"><b>Güncelleme istendi.</b> Sunucu siteleri okuyor; yeni veri 2–3 dakikada kendiliğinden gelir, sayfayı açık tutman yeter.<div class="alt" id="guncelle-durum" style="font-size:12.5px;color:var(--soluk)"></div></div></div>';
    $("#seritler").innerHTML = h;
  }

  // ═════════════ ANA SAYFA ═════════════
  function refSecenekleri() {
    var o = '<option value="">📍 Neredesiniz? Konum ya da ilçe seçin</option>';
    if (S.konum) o += '<option value="konum">📍 Konumum (' + once(new Date(S.konum.t).toISOString()) + ")</option>";
    ILCE_SIRA.forEach(function (ad) { o += '<option value="y:' + ad + '">' + (ad === "Merkez" ? "Batman merkez" : ad + " merkezi") + "</option>"; });
    $("#ref").innerHTML = o;
    $("#ref").value = S.ref;
    if ($("#ref").value !== S.ref) { S.ref = ""; $("#ref").value = ""; }
  }
  function adaylar(tip) { return LOK.filter(function (l) { return l.halka && l.enlem != null && (tip === "dc" ? l.dc_sayi : l.ac_sayi); }); }
  function oneriKart(l, tip, baslik, ana, neden, kwh) {
    var en = lokEnUcuz(l, tip), m = lokMesafe(l);
    var fiyat = en ? '<div class="rakam"><b class="sayi' + (en.ind ? " ind-renk" : "") + '">' + para(en.p) + "<small> ₺/kWh</small></b><span>" + avatar(lfAd(en.lf), "mini", en.lf.firma) + esc(lfAd(en.lf)) +
      (en.ind ? " · kampanyalı, normalde " + para(en.taban) : en.a[0] < en.a[1] ? " · seçili yerlerde " + para(en.a[0]) : "") + "</span></div>" +
      '<div class="rakam"><b class="sayi">' + tl(en.p * kwh) + "</b><span>" + sayiTr(kwh, 0) + " kWh şarj</span></div>"
      : '<div class="rakam"><b>—</b><span>fiyat uygulamada</span></div>';
    return '<div class="oneri-kart' + (ana ? " ana" : "") + '">' +
      '<div class="ust-satir">' + baslik + (l.yeni ? ' <span class="etiket yeni">Yeni</span>' : "") + "</div>" +
      '<h3>' + esc(l.ad) + "</h3>" +
      '<div class="firma">' + esc(l.ilce) + (m != null ? " · " + km(m * YOL_KATSAYI) + " (yaklaşık yol)" : "") + " · " + esc(lokSoket(l, tip)) + "</div>" +
      '<div class="rakamlar">' + fiyat + "</div>" +
      (en && en.lf.firma ? bankaSatiri(en.lf.firma, en.p, kwh) : "") +
      (neden ? '<div class="neden">' + neden + "</div>" : "") +
      '<div class="dugmeler">' + yolDugme(l, "dugme" + (ana ? " ana" : "")) +
      '<button type="button" class="dugme" data-lok="' + l.id + '">Ayrıntı</button></div></div>';
  }
  function oneriler() {
    var tip = S.tip, kh = kwhHesap(), kwh = kh.kwh, r = refKonum(), tuk = (S.arac.tuketim || 17) / 100;
    $("#kwh-not").textContent = kh.yazi;
    var l = adaylar(tip).map(function (lok) {
      var en = lokEnUcuz(lok, tip), m = r ? mesafe(r, [lok.enlem, lok.boylam]) * YOL_KATSAYI : null;
      var sarj = en ? en.p * kwh : null;
      var yolTl = en && m != null ? 2 * (m / 1000) * tuk * en.p : 0;
      return { l: lok, en: en, m: m, sarj: sarj, toplam: sarj == null ? null : sarj + yolTl };
    });
    var h = "";
    if (!l.length) { $("#oneriler").innerHTML = '<div class="kart ic bos">Batman\'da halka açık ' + tip.toUpperCase() + " istasyon kaydı yok.</div>"; return; }
    var fiyatli = l.filter(function (x) { return x.en; });
    var enUcuz = fiyatli.slice().sort(function (a, b) { return a.sarj - b.sarj || (a.m || 0) - (b.m || 0); })[0];
    if (!r) {
      h += '<div class="serit bilgi"><span>📍</span><div class="ic">Konumunu paylaşırsan ya da ilçeni seçersen <b>sana en uygun</b> istasyonu yol maliyetiyle birlikte hesaplarım.<div class="dugmeler" style="margin-top:8px"><button type="button" class="dugme kucuk ana" data-konum-al>Konumumu kullan</button></div></div></div>';
      if (enUcuz) h += oneriKart(enUcuz.l, tip, "Batman'da en ucuz " + tip.toUpperCase(), true, null, kwh);
      $("#oneriler").innerHTML = h;
      return;
    }
    var enIyi = fiyatli.slice().sort(function (a, b) { return a.toplam - b.toplam || a.m - b.m; })[0];
    var enYakin = l.slice().sort(function (a, b) { return a.m - b.m; })[0];
    if (!enIyi) { $("#oneriler").innerHTML = oneriKart(enYakin.l, tip, "En yakın", true, null, kwh); return; }
    var neden = "";
    if (enYakin.l !== enIyi.l && enYakin.en) {
      var fark = enYakin.toplam - enIyi.toplam;
      neden = "En yakın istasyona göre <b>" + tl(fark) + " daha ucuz</b>, " + km(enIyi.m - enYakin.m) + " daha uzak (gidiş-dönüş yolun elektriği hesaba katıldı).";
    } else if (enYakin.l === enIyi.l) {
      neden = buyukBas(refYonelme()) + " hem en yakın hem de en uygun " + tip.toUpperCase() + " istasyonu.";
    }
    h += oneriKart(enIyi.l, tip, "Önerim · " + esc(refAd()) + " için", true, neden, kwh);
    if (enYakin.l !== enIyi.l) h += oneriKart(enYakin.l, tip, "En yakın", false, enYakin.en ? null : "Bu istasyonun fiyatı yalnız firmanın uygulamasında.", kwh);
    if (enUcuz && enUcuz.l !== enIyi.l && enUcuz.l !== enYakin.l) h += oneriKart(enUcuz.l, tip, "Şarjı en ucuz", false, null, kwh);
    if (S.ref === "konum" && S.konum && Date.now() - S.konum.t > 30 * 60000) h += '<p class="dipnot">Konum ' + once(new Date(S.konum.t).toISOString()) + ' alındı. <a href="#" data-konum-al>Yenile</a></p>';
    if (r && mesafe(r, ILCE_MERKEZ.Merkez) > 150000) h += '<div class="serit uyari"><span>ℹ️</span><div class="ic">Batman\'ın uzağındasın; mesafeler kuş uçuşu tahmindir.</div></div>';
    $("#oneriler").innerHTML = h;
  }
  function favoriler() {
    var tip = S.tip;
    var l = S.fav.map(function (a) { return LOKA[a]; }).filter(Boolean);
    $("#fav-not").textContent = l.length ? "" : "";
    if (!l.length) { $("#favoriler").innerHTML = '<div class="kart ic" style="font-size:14px;color:var(--soluk)">Sık gittiğin istasyonun ayrıntısında <b>☆</b> düğmesine dokun; burada fiyatıyla birlikte görünür.</div>'; return; }
    $("#favoriler").innerHTML = '<div class="liste">' + l.map(function (x) { return lokSatir(x, tip); }).join("") + "</div>";
  }
  function lokSatir(l, tip) {
    var en = lokEnUcuz(l, tip) || lokEnUcuz(l, tip === "dc" ? "ac" : "dc");
    var m = lokMesafe(l), fav = S.fav.indexOf(l.anahtar) >= 0;
    var firmalar = l.firmalar.map(lfAd).filter(function (v, i, a) { return a.indexOf(v) === i; }).join(", ");
    return '<div class="satir tik" data-lok="' + l.id + '" role="button" tabindex="0"><span class="nokta ' + lokTur(l) + '"></span><span class="orta"><span class="ad">' + esc(l.ad) +
      (l.yeni ? ' <span class="etiket yeni">Yeni</span>' : "") + (l.ozel ? ' <span class="etiket gri">Özel</span>' : "") + '</span><span class="alt">' + esc(l.ilce + " · " + firmalar) + "</span>" +
      '<span class="alt">' + esc([l.dc_sayi ? "DC " + l.dc_sayi : "", l.ac_sayi ? "AC " + l.ac_sayi : ""].filter(Boolean).join(" · ") + " soket" + (l.max_guc ? " · en çok " + Math.round(l.max_guc) + " kW" : "")) + "</span></span>" +
      '<span class="sag">' + (en ? '<span class="fiyat sayi' + (en.ind ? " ind-renk" : "") + '">' + para(en.p) + '<small> ₺</small></span><span class="alt">' + (en.ind ? '<s class="sayi">' + para(en.taban) + "</s> " : "") + en.tip.toUpperCase() + "</span>" : '<span class="alt">fiyat<br>uygulamada</span>') +
      (m != null ? '<span class="alt">' + km(m * YOL_KATSAYI) + "</span>" : "") + "</span>" +
      '<button type="button" class="yildiz" data-fav="' + esc(l.anahtar) + '" aria-pressed="' + fav + '" aria-label="Favori">' + yildizSvg(fav) + "</button></div>";
  }
  // 0: Batman'da kesin geçer · 1: geçerliliği kampanya sayfasında · 2: Batman'da geçmez
  function gecerSira(k) { var e = kmpGecerlilik(k).evet; return e === true ? 0 : e === false ? 2 : 1; }
  function benimKampanyalarim() {
    return BANKA.kampanyalar.filter(function (k) { return k.tur === "kart" && k.durum !== "bitti" && kartimVar(k); })
      .sort(function (a, b) { return gecerSira(a) - gecerSira(b) || kmpSirala(a, b); });
  }
  function kartOzet() {
    if (!S.kartlar) {
      $("#kart-ozet").innerHTML = '<div class="kart ic"><div style="font-size:14.5px">Hangi banka kartların var? Seçersen yalnız <b>senin kartlarınla</b> geçen şarj kampanyalarını gösteririm.</div><div class="dugmeler"><button type="button" class="dugme ana" data-kart-sec>Kartlarımı seç</button></div></div>';
      return;
    }
    var l = benimKampanyalarim();
    var gecerli = l.filter(function (k) { return gecerSira(k) === 0; });
    if (!l.length) {
      $("#kart-ozet").innerHTML = '<div class="kart ic" style="font-size:14px">Seçtiğin kartlarla (' + esc(S.kartlar.join(", ") || "—") + ") şu an süren şarj kampanyası yok. " +
        '<a href="#" data-git="kampanya" data-kmp="bankalar">Bütün bankalara bak</a></div>';
      return;
    }
    $("#kart-ozet").innerHTML = '<div class="kart ic">' + (gecerli.length ? "" : '<div class="alt" style="margin-bottom:4px;font-size:13.5px;color:var(--soluk)">Kartlarınla Batman\'da kesin geçen kampanya yok. Diğerleri:</div>') +
      l.slice(0, 3).map(function (k) { return kmpHTML(k, { banka: true, ozet: false }); }).join("") +
      (l.length > 3 ? '<div class="dugmeler"><button type="button" class="dugme kucuk" data-git="kampanya" data-kmp="kartlarim">+' + (l.length - 3) + " kampanya daha</button></div>" : "") + "</div>";
  }
  function yenilikler() {
    var o = [];
    LOK.forEach(function (l) { if (l.yeni) o.push({ t: l.ilk, h: '<span class="etiket yeni">Yeni istasyon</span> <a href="#" data-lok="' + l.id + '">' + esc(l.ad) + "</a> · " + esc(l.firmalar.map(lfAd).join(", ")) }); });
    FIRMALAR.forEach(function (f) { f.kampanyalar.forEach(function (k) { if (k.yeni && k.durum !== "bitti") o.push({ t: k.ilk, h: '<span class="etiket yeni">Yeni kampanya</span> <b>' + esc(f.ad) + "</b>: " + dis(k.link, esc(kisalt(k.baslik, 90))) }); }); });
    BANKA.kampanyalar.forEach(function (k) { if (k.yeni && k.durum !== "bitti") o.push({ t: k.ilk, h: '<span class="etiket yeni">Yeni kampanya</span> <b>' + esc(k.banka) + "</b>: " + dis(k.link, esc(kisalt(k.baslik, 90))) }); });
    (V.degisiklikler || []).forEach(function (d) {
      var ind = d.yeni[1] < d.eski[1];
      o.push({ t: d.t.slice(0, 10), h: '<span class="etiket ' + (ind ? "yesil" : "kirmizi") + '">' + (ind ? "▼ indirim" : "▲ zam") + '</span> <a href="#" data-firma="' + esc(d.id) + '">' + esc(d.ad) + "</a> " + d.tip + ' <span class="sayi">' + aralik(d.eski) + " → <b>" + aralik(d.yeni) + "</b></span>" });
    });
    o.sort(function (a, b) { return (b.t || "") > (a.t || "") ? 1 : -1; });
    $("#yenilikler").innerHTML = o.length ? '<div class="kart ic" style="font-size:14px">' + o.slice(0, 8).map(function (x) { return '<div style="padding:6px 0;border-top:1px dashed var(--cizgi)">' + x.h + ' <span class="alt" style="font-size:12px;color:var(--soluk)">' + esc(tarih(x.t)) + "</span></div>"; }).join("").replace('border-top:1px dashed var(--cizgi)', "") + "</div>"
      : '<div class="kart ic" style="font-size:14px;color:var(--soluk)">Son 30 günde yeni istasyon, yeni kampanya ya da fiyat değişikliği yok.</div>';
  }
  // firmanın halka açık konumlarındaki en düşük fiyat (herkese kendiliğinden geçen indirimle) → { x, p, taban, ind, l } ya da null
  function firmaEnUcuz(x, tip) {
    if (!ifFiyat(x, tip)) return null;
    var en = null;
    x.lokler.forEach(function (l) {
      var lf = l.firmalar.filter(function (z) { return lfKey(z) === x.key; })[0];
      if (!lf || !lf.halka || !(tip === "dc" ? lf.dc_sayi : lf.ac_sayi)) return;
      var fi = firmaIndirimHesap(x.f.id, l, tip);
      if (!en || fi.fiyat < en.p) en = { x: x, p: fi.fiyat, taban: fi.taban, ind: fi.ana, l: fi.ana && fi.ana.k.indirim.kapsam === "istasyon" ? l : null };
    });
    return en;
  }
  function enUcuzFirma(tip) {
    return IL_FIRMALAR.map(function (x) { return firmaEnUcuz(x, tip); }).filter(Boolean)
      .sort(function (a, b) { return a.p - b.p || a.taban - b.taban; })[0] || null;
  }
  function ozetGrid() {
    var h = "";
    [["dc", "En ucuz hızlı (DC)"], ["ac", "En ucuz yavaş (AC)"]].forEach(function (t) {
      var e = enUcuzFirma(t[0]), x = e && e.x;
      var alt = !e ? "" : e.l ? esc(ifAd(x)) + " · " + esc(e.l.ad) + " (kampanyalı)" : esc(ifAd(x)) + " · " + x.lokler.filter(function (l) { return t[0] === "dc" ? l.dc_sayi : l.ac_sayi; }).length + " konum" + (e.ind ? " · kampanyalı" : "");
      h += '<button type="button" class="ozet" ' + (x ? 'data-firma="' + esc(x.key) + '"' : "") + '><div class="e">' + t[1] + "</div>" + (e ? '<div class="d sayi' + (e.ind ? " ind-renk" : "") + '">' + para(e.p) + "<small> ₺/kWh</small></div><div class=\"a" + (e.l ? " iki" : "") + "\">" + alt + "</div>" : '<div class="d">—</div>') + "</button>";
    });
    var halka = LOK.filter(function (l) { return l.halka; });
    h += '<button type="button" class="ozet" data-git="harita"><div class="e">Halka açık istasyon</div><div class="d sayi">' + halka.length + '<small> konum</small></div><div class="a">' + halka.filter(function (l) { return l.dc_sayi; }).length + " konumda DC var</div></button>";
    var y = V.akaryakit;
    h += '<button type="button" class="ozet" data-git="arac"><div class="e">Akaryakıt (Batman)</div>' + (y ? '<div class="d sayi">' + (y.benzin ? para(y.benzin) : "—") + '<small> ₺/L benzin</small></div><div class="a">motorin ' + (y.motorin ? para(y.motorin) : "—") + (y.lpg ? " · LPG " + para(y.lpg) : "") + "</div>" : '<div class="d">—</div>') + "</button>";
    $("#ozet-grid").innerHTML = h;
  }
  function anaSayfa() { refSecenekleri(); oneriler(); favoriler(); kartOzet(); yenilikler(); ozetGrid(); }

  // ═════════════ HARİTA SAYFASI ═════════════
  function suzulmus() {
    return LOK.filter(function (l) {
      if (!S.ozel && l.ozel) return false;
      if (S.lf === "dc" && !l.dc_sayi) return false;
      if (S.lf === "ac" && !l.ac_sayi) return false;
      if (S.ilce && l.ilce !== S.ilce) return false;
      return true;
    });
  }
  function ilceCipler() {
    var say = {};
    LOK.forEach(function (l) { if (l.halka) say[l.ilce] = (say[l.ilce] || 0) + 1; });
    var tum = LOK.filter(function (l) { return l.halka; }).length;
    $("#ilce-cipler").innerHTML = '<button type="button" class="cip" data-ilce="" aria-pressed="' + !S.ilce + '">Tümü <small>' + tum + "</small></button>" +
      ILCE_SIRA.map(function (ad) { return '<button type="button" class="cip" data-ilce="' + ad + '" aria-pressed="' + (S.ilce === ad) + '">' + ad + " <small>" + (say[ad] || 0) + "</small></button>"; }).join("");
  }
  function enYakinLok(nokta, tip) {
    var en = null;
    LOK.forEach(function (l) {
      if (!l.halka || l.enlem == null || (tip && !(tip === "dc" ? l.dc_sayi : l.ac_sayi))) return;
      var m = mesafe(nokta, [l.enlem, l.boylam]);
      if (!en || m < en.m) en = { l: l, m: m };
    });
    return en;
  }
  function ilceBilgi() {
    var kap = $("#ilce-bilgi");
    if (!S.ilce) { kap.innerHTML = ""; return; }
    var halka = LOK.filter(function (l) { return l.halka && l.ilce === S.ilce; });
    var merkez = ILCE_MERKEZ[S.ilce], ad = ILCE_BULUNMA[S.ilce] || S.ilce;
    var h = "";
    if (!halka.length) {
      var en = merkez && enYakinLok(merkez);
      h = '<div class="serit uyari"><span>⚠️</span><div class="ic"><b>' + esc(ad) + " halka açık şarj istasyonu yok.</b>" +
        (en ? " İlçe merkezine en yakını <a href=\"#\" data-lok=\"" + en.l.id + "\">" + esc(en.l.ad) + "</a> (" + esc(en.l.ilce) + ", " + km(en.m * YOL_KATSAYI) + " yaklaşık yol). Gitmeden önce menzilini hesapla." +
          '<div class="dugmeler" style="margin-top:8px">' + yolDugme(en.l, "dugme kucuk ana") + "</div>" : "") + "</div></div>";
    } else if (!halka.some(function (l) { return l.dc_sayi; })) {
      var ed = merkez && enYakinLok(merkez, "dc");
      h = '<div class="serit bilgi"><span>ℹ️</span><div class="ic">' + esc(ad) + " yalnız yavaş (AC) şarj var." +
        (ed ? " En yakın hızlı (DC): <a href=\"#\" data-lok=\"" + ed.l.id + "\">" + esc(ed.l.ad) + "</a> (" + km(ed.m * YOL_KATSAYI) + ")." : "") + "</div></div>";
    }
    kap.innerHTML = h;
  }
  function istasyonListe() {
    var l = suzulmus(), tip = S.lf === "ac" ? "ac" : S.lf === "dc" ? "dc" : S.tip, r = refKonum();
    l.sort(function (a, b) {
      if (r) return (lokMesafe(a) || 9e9) - (lokMesafe(b) || 9e9);
      var x = lokEnUcuz(a, tip), y = lokEnUcuz(b, tip);
      if (!x && !y) return a.ad.localeCompare(b.ad, "tr");
      if (!x) return 1; if (!y) return -1;
      return x.p - y.p || b.max_guc - a.max_guc;
    });
    $("#ist-bas").textContent = (S.ilce ? S.ilce + " · " : "") + l.length + " konum";
    $("#ist-not").textContent = r ? "yakından uzağa" : "ucuzdan pahalıya (" + tip.toUpperCase() + ")";
    $("#ist-not").title = r ? refYonelme() + " göre" : "";
    $("#istasyon-liste").innerHTML = l.length ? '<div class="liste">' + l.map(function (x) { return lokSatir(x, tip); }).join("") + "</div>" : '<div class="kart bos">Bu süzgeçle istasyon yok.</div>';
    $$("[data-lf]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.lf === S.lf); });
    $("#ozel-dugme").setAttribute("aria-pressed", S.ozel);
    var ozelSay = LOK.filter(function (x) { return x.ozel; }).length;
    $("#ozel-dugme").textContent = "Site içi özel (" + ozelSay + ")";
  }
  function haritaSayfasi() { ilceCipler(); ilceBilgi(); istasyonListe(); if (HR.kur) haritaIsaretleri(); }

  // ----- harita (internetsiz SVG; sarj-fiyatlari'ndan uyarlandı) -----
  var HR = { kur: false, vb: null, svg: null, en: 1, px: null };
  var LAT0 = 37.9, KX = Math.cos(LAT0 * Math.PI / 180);
  function hx(lon) { return (lon - 40.5) * KX * 1000; }
  function hy(lat) { return (38.8 - lat) * 1000; }
  function yolD(p) { var s = ""; for (var i = 0; i < p.length; i++) s += (i ? "L" : "M") + hx(p[i][0]).toFixed(2) + "," + hy(p[i][1]).toFixed(2); return s; }
  function haritaKur() {
    if (HR.kur) return;
    var svg = $("#harita");
    HR.svg = svg;
    var h = "";
    if (H) {
      h += "<g>" + H.ilceler.map(function (i) { return '<path class="h-ilce" data-ilce="' + esc(ilceAdi(i.ad)) + '" d="' + i.h.map(function (r) { return yolD(r) + "Z"; }).join("") + '"/>'; }).join("") + "</g>";
      h += "<g>" + H.su.map(function (s) { return '<path class="h-su" d="' + yolD(s.p) + '"/>'; }).join("") + "</g>";
      var sehir = H.yollar_sehir.slice().sort(function (a, b) { return b.c - a.c; });
      h += '<g class="sehir-yol">' + sehir.filter(function (y) { return y.c <= 4; }).map(function (y) { return '<path class="h-yol-kenar" d="' + yolD(y.p) + '"/>'; }).join("") +
        sehir.map(function (y) { return '<path class="h-yol c' + y.c + '" d="' + yolD(y.p) + '"/>'; }).join("") + "</g>";
      h += "<g>" + H.yollar_il.map(function (y) { return '<path class="h-yol c' + y.c + '" d="' + yolD(y.p) + '"/>'; }).join("") + "</g>";
      // ilçe adları ayrıca yazılmaz: ilçe merkezlerinin adı (Sason, Kozluk…) aynı yerde zaten görünüyor
      h += '<g id="h-etiket">' + H.yerler.map(function (y) {
        return '<text class="h-yer olc" data-ust="1" data-x="' + hx(y.boylam) + '" data-y="' + hy(y.enlem) + '" data-fs="' + (y.c === "city" ? 14 : 12.5) + '">' + esc(y.ad) + "</text>";
      }).join("") + "</g>";
      $("#h-telif").textContent = "Harita: " + (H.kaynak || "");
    } else {
      $("#h-telif").textContent = "Harita çizimi yüklenemedi — yalnız noktalar";
    }
    // istasyon iğnesi: tepesi (0,0)'da; başı (0,-17) merkezli; içine logo ya da şimşek
    h += '<defs><clipPath id="h-kirp"><circle cx="0" cy="-17" r="8.6"/></clipPath>' +
      '<path id="h-simsek" d="M1.6,-24 L-4.2,-15.8 H-0.4 L-1.6,-10 L4.2,-18.4 H0.4 Z"/></defs>';
    h += '<g id="h-isaret"></g>';
    svg.innerHTML = h;
    HR.kur = true;
    ilceGorunum(S.ilce);
    haritaOlaylari();
    haritaIsaretleri();
  }
  function ilceAdi(ad) { return /merkez|batman/i.test(ad) ? "Merkez" : ad; }
  function ilceGorunum(ilce) {
    var kutu = null;
    if (ilce && H) {
      var p = H.ilceler.filter(function (i) { return ilceAdi(i.ad) === ilce; })[0];
      if (p) { var xs = p.h[0].map(function (q) { return q[0]; }), ys = p.h[0].map(function (q) { return q[1]; }); kutu = [Math.min.apply(null, ys), Math.min.apply(null, xs), Math.max.apply(null, ys), Math.max.apply(null, xs)]; }
    }
    if (!kutu) kutu = [37.855, 41.09, 37.95, 41.185];      // şehir merkezi
    var x0 = hx(kutu[1]), x1 = hx(kutu[3]), y0 = hy(kutu[2]), y1 = hy(kutu[0]), pad = (x1 - x0) * 0.06;
    sigdir(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad);
    $$(".h-ilce").forEach(function (e) { e.classList.toggle("secili", !!ilce && e.dataset.ilce === ilce); });
  }
  function boyut() { var r = HR.svg.getBoundingClientRect(); return [r.width, r.height]; }
  function olculur(b) { return b[0] > 20 && b[1] > 20; }   // sekme gizliyken ölçü 0 gelir
  function sigdir(x, y, w, h) {
    var b = boyut(); if (!olculur(b)) b = [360, 380];
    var oran = b[1] / b[0];
    if (h / w > oran) { var nw = h / oran; x -= (nw - w) / 2; w = nw; } else { var nh = w * oran; y -= (nh - h) / 2; h = nh; }
    HR.vb = [x, y, w, h];
    uygula();
  }
  function uygula() {
    var v = HR.vb;
    HR.svg.setAttribute("viewBox", v.map(function (n) { return n.toFixed(3); }).join(" "));
    var b = boyut();
    if (olculur(b)) { HR.px = b; HR.en = v[2] / b[0]; }
    HR.svg.classList.toggle("uzak", v[2] > 260);
    $$("#harita .olc").forEach(function (t) {
      // yer adları noktanın 19 px altına: istasyon iğneleri noktadan yukarı uzandığı için onların altında kalmasın
      t.setAttribute("x", t.dataset.x); t.setAttribute("y", parseFloat(t.dataset.y) + (t.dataset.ust ? 19 * HR.en : 0));
      t.setAttribute("font-size", (parseFloat(t.dataset.fs) * HR.en).toFixed(3));
      t.style.strokeWidth = (3 * HR.en) + "px";
    });
    $$("#h-isaret .isar").forEach(function (g) { g.setAttribute("transform", "translate(" + g.dataset.x + "," + g.dataset.y + ") scale(" + HR.en.toFixed(4) + ")"); });
  }
  function haritaIsaretleri() {
    if (!HR.kur) return;
    var gorunen = {};
    suzulmus().forEach(function (l) { gorunen[l.id] = 1; });
    var liste = LOK.filter(function (l) { return l.enlem != null && (gorunen[l.id] || S.ozel || !l.ozel); });
    // önce soluklar, sonra kuzeyden güneye (alttaki iğne üsttekinin önünde), seçili en önde
    liste.sort(function (a, b) {
      return (gorunen[a.id] ? 1 : 0) - (gorunen[b.id] ? 1 : 0) || (S.secili === a.id ? 1 : 0) - (S.secili === b.id ? 1 : 0) || b.enlem - a.enlem;
    });
    var nl = LOGO_SIRA.length;
    var h = liste.map(function (l) {
      var n = l.firmalar.length, i = n === 1 ? LOGO_SIRA.indexOf(l.firmalar[0].firma) : -1;
      var ic = i >= 0
        ? '<circle class="ic-zemin" cx="0" cy="-17" r="8.6"/><g clip-path="url(#h-kirp)"><svg x="-8.6" y="-25.6" width="17.2" height="17.2" viewBox="' + i * 96 + ' 0 96 96">' +
          '<image href="ikon/firmalar.jpg?v=1" width="' + nl * 96 + '" height="96"/></svg></g>'
        : '<use href="#h-simsek" class="simsek"/>';
      return '<g class="isar ' + lokTur(l) + (gorunen[l.id] ? "" : " soluk") + (l.yeni ? " yeni" : "") + (S.secili === l.id ? " secili" : "") + '" data-id="' + l.id + '" data-x="' + hx(l.boylam).toFixed(2) + '" data-y="' + hy(l.enlem).toFixed(2) + '">' +
        '<ellipse class="golge" rx="4.5" ry="1.8"/><g' + (l.max_guc >= 150 ? ' transform="scale(1.15)"' : "") + '>' +
        '<circle class="hedef" cy="-15" r="19"/><path class="ign" d="M0,0 C-3,-5 -11,-10 -11,-17 A11,11 0 1 1 11,-17 C11,-10 3,-5 0,0 Z"/>' + ic +
        (n > 1 ? '<g class="rozet"><circle cx="9.5" cy="-26" r="6.5"/><text x="9.5" y="-26" font-size="9">' + n + "</text></g>" : "") + "</g></g>";
    }).join("");
    if (S.konum) h += '<g class="isar h-ben" data-x="' + hx(S.konum.lo).toFixed(2) + '" data-y="' + hy(S.konum.la).toFixed(2) + '"><circle class="hale" r="16"/><circle r="7"/></g>';
    var r = refKonum();
    // ilçe merkezi seçiliyse yalnız turuncu nokta (adı haritada zaten yazıyor)
    if (r && S.ref !== "konum") h += '<g class="isar h-ref" data-x="' + hx(r[1]).toFixed(2) + '" data-y="' + hy(r[0]).toFixed(2) + '"><circle r="6"/></g>';
    $("#h-isaret").innerHTML = h;
    uygula();
  }
  // görünür boyut değişince (döndürme, sekme açılması) merkez ve ölçek korunur; görünüm büyümez
  function boyutUyar() {
    if (!HR.vb) return;
    var b = boyut();
    if (!olculur(b) || (HR.px && Math.abs(b[0] - HR.px[0]) < 1 && Math.abs(b[1] - HR.px[1]) < 1)) return;
    var en = HR.px ? HR.vb[2] / HR.px[0] : HR.vb[2] / b[0];
    var cx = HR.vb[0] + HR.vb[2] / 2, cy = HR.vb[1] + HR.vb[3] / 2, w = b[0] * en, h = b[1] * en;
    HR.vb = [cx - w / 2, cy - h / 2, w, h];
    uygula();
  }
  function noktaya(cx, cy, w) { var b = boyut(); if (!olculur(b)) b = [360, 380]; var h = w * b[1] / b[0]; HR.vb = [cx - w / 2, cy - h / 2, w, h]; uygula(); }
  function zum(k, px, py) {
    var v = HR.vb, b = boyut();
    var fx = px == null ? 0.5 : px / b[0], fy = py == null ? 0.5 : py / b[1];
    var mx = v[0] + v[2] * fx, my = v[1] + v[3] * fy;
    var w = Math.max(3, Math.min(2500, v[2] * k)), h = w * v[3] / v[2];
    HR.vb = [mx - w * fx, my - h * fy, w, h];
    uygula();
  }
  function haritaOlaylari() {
    var svg = HR.svg, ptr = {}, son = null, suruk = 0, basHedef = null;
    svg.addEventListener("wheel", function (e) { e.preventDefault(); var r = svg.getBoundingClientRect(); zum(e.deltaY > 0 ? 1.25 : 0.8, e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    svg.addEventListener("pointerdown", function (e) {
      basHedef = e.target;
      try { svg.setPointerCapture(e.pointerId); } catch (x) {}
      ptr[e.pointerId] = [e.clientX, e.clientY]; son = null; suruk = 0;
    });
    svg.addEventListener("pointermove", function (e) {
      if (!ptr[e.pointerId]) return;
      var ids = Object.keys(ptr), onceki = ptr[e.pointerId];
      ptr[e.pointerId] = [e.clientX, e.clientY];
      if (ids.length === 1) {
        var dx = e.clientX - onceki[0], dy = e.clientY - onceki[1];
        suruk += Math.abs(dx) + Math.abs(dy);
        HR.vb[0] -= dx * HR.en; HR.vb[1] -= dy * HR.en; uygula();
      } else if (ids.length === 2) {
        var a = ptr[ids[0]], b = ptr[ids[1]], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (son) { var r = svg.getBoundingClientRect(); zum(son / d, (a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top); }
        son = d; suruk += 10;
      }
    });
    function birak(e) { delete ptr[e.pointerId]; son = null; }
    svg.addEventListener("pointerup", function (e) {
      var tik = suruk < 8; birak(e);
      if (!tik) return;
      var g = basHedef && basHedef.closest && basHedef.closest(".isar[data-id]");
      if (g) lokSayfa(+g.dataset.id);
    });
    svg.addEventListener("pointercancel", birak);
    svg.addEventListener("dblclick", function (e) { var r = svg.getBoundingClientRect(); zum(0.5, e.clientX - r.left, e.clientY - r.top); });
    $$(".h-dugmeler [data-zum]").forEach(function (b) { b.addEventListener("click", function () { zum(b.dataset.zum === "1" ? 0.6 : 1.6); }); });
    $("#h-ben").addEventListener("click", function () {
      if (S.konum) noktaya(hx(S.konum.lo), hy(S.konum.la), Math.min(HR.vb[2], 12));
      else konumAl();
    });
    if (window.ResizeObserver) new ResizeObserver(boyutUyar).observe(svg);
    else window.addEventListener("resize", boyutUyar);
  }
  function haritadaGoster(id) {
    var l = LOKID[id];
    if (!l) return;
    altKapat();
    if (!suzulmus().some(function (x) { return x.id === id; })) { S.lf = "tumu"; S.ilce = ""; if (l.ozel) S.ozel = true; haritaSayfasi(); }
    S.secili = id;
    sekmeAc("harita");
    setTimeout(function () {
      if (!HR.kur) return;
      haritaIsaretleri();
      noktaya(hx(l.boylam), hy(l.enlem), Math.min(HR.vb[2], 10));
      window.scrollTo({ top: 0, behavior: "smooth" });
    }, 60);
  }

  // ═════════════ FİRMALAR ═════════════
  function firmaSira(x, tip) {
    var l = IL_FIRMALAR.filter(function (y) { return ifFiyat(y, tip) && (tip === "dc" ? y.dc : y.ac) && y.halkaKonum; })
      .sort(function (a, b) { return ifFiyat(a, tip)[1] - ifFiyat(b, tip)[1]; });
    var i = l.indexOf(x);
    return i < 0 ? null : [i + 1, l.length, l];
  }
  function degisim(fid, tip) {
    var d = (V.degisiklikler || []).filter(function (x) { return x.id === fid && x.tip === tip.toUpperCase(); })[0];
    if (!d) return "";
    var ind = d.yeni[1] < d.eski[1];
    return ' <span class="etiket ' + (ind ? "yesil" : "kirmizi") + '" title="' + esc(tarih(d.t) + ": " + aralik(d.eski) + " → " + aralik(d.yeni)) + '">' + (ind ? "▼" : "▲") + " " + para(Math.abs(d.yeni[1] - d.eski[1])) + "</span>";
  }
  function kaynakEtiketi(f) {
    switch (f.durum) {
      case "site": return f.kaynak === "bilgisayar" ? '<span class="etiket yesil" title="GitHub sunucusundan açılmayan site; bilgisayardan okundu">✓ Sitesinden · ' + esc(once(f.kaynak_tarih)) + "</span>" : '<span class="etiket yesil">✓ Sitesinden</span>';
      case "araclo": return '<span class="etiket sari" title="Araclo karşılaştırma sitesinden">Araclo · ' + esc(tarih(f.kaynak_tarih)) + "</span>";
      case "eski": return '<span class="etiket gri">Son bilinen · ' + esc(tarih(f.kaynak_tarih)) + "</span>";
      case "yok": return '<span class="etiket mavi">Fiyat uygulamada</span>';
      default: return '<span class="etiket kirmizi">Okunamadı</span>';
    }
  }
  function firmalarSayfasi() {
    var t = S.tip, kh = kwhHesap();
    $("#firma-kwh").textContent = kh.yazi;
    var liste = IL_FIRMALAR.slice().sort(function (a, b) {
      var x = ifFiyat(a, t), y = ifFiyat(b, t);
      var xa = x && (t === "dc" ? a.dc : a.ac), ya = y && (t === "dc" ? b.dc : b.ac);
      if (!xa && !ya) return b.konum - a.konum;
      if (!xa) return 1; if (!ya) return -1;
      return x[1] - y[1] || x[0] - y[0];
    });
    var sira = 0;
    $("#firma-liste").innerHTML = '<div class="liste">' + liste.map(function (x) {
      var a = ifFiyat(x, t), var_mi = t === "dc" ? x.dc : x.ac;
      var fiyat;
      if (a && var_mi) {
        sira++;
        var ei = firmaEnUcuz(x, t);
        fiyat = '<span class="fiyat sayi">' + aralik(a) + '</span><span class="alt sayi">' + tl(a[1] * kh.kwh) + "</span>" +
          (ei && ei.ind ? '<span class="alt ind-renk sayi">kampanyalı ' + para(ei.p) + "</span>" : "");
      }
      else if (!var_mi) fiyat = '<span class="alt">Batman\'da<br>' + t.toUpperCase() + " yok</span>";
      else fiyat = '<span class="alt">' + (x.f && x.f.durum === "yok" ? "fiyat<br>uygulamada" : "fiyat<br>bilinmiyor") + "</span>";
      var alt = x.konum + " konum · " + [x.dc ? x.dc + " DC" : "", x.ac ? x.ac + " AC" : ""].filter(Boolean).join(", ") + " soket" + (x.dcGuc ? " · " + Math.round(x.dcGuc) + " kW'a kadar" : "");
      return '<button type="button" class="satir" data-firma="' + esc(x.key) + '"><span class="sayi" style="width:18px;color:var(--soluk);font-size:13px;text-align:center">' + (a && var_mi ? sira : "") + "</span>" + avatar(ifAd(x), false, x.f && x.f.id) +
        '<span class="orta"><span class="ad">' + esc(ifAd(x)) + (x.f ? degisim(x.f.id, t) : "") + '</span><span class="alt sar">' + esc(alt) + "</span>" +
        (x.f && x.f.durum !== "site" ? '<span class="alt">' + kaynakEtiketi(x.f) + "</span>" : "") + '</span><span class="sag">' + fiyat + '</span><span class="ok">›</span></button>';
    }).join("") + "</div>";
    var notlar = [];
    FIRMALAR.forEach(function (f) { if (f.durum === "araclo") notlar.push(f.ad); });
    $("#firma-dipnot").innerHTML = "Fiyatlar firmaların kendi sitelerinden okunur" + (notlar.length ? "; " + esc(notlar.join(", ")) + " için ikinci kaynak " + dis(V.araclo.url, "Araclo") + (V.araclo.tarih ? " (" + esc(tarih(V.araclo.tarih)) + ")" : "") : "") +
      ". Fiyat aralığı varsa istasyona göre değişir; ödemeden önce uygulamadaki soket fiyatına bakmak en doğrusu.";
  }

  // ═════════════ KAMPANYALAR ═════════════
  function kampanyaSayfasi() {
    $$("[data-kmp]").forEach(function (b) { if (b.closest(".secici")) b.setAttribute("aria-pressed", b.dataset.kmp === S.kmp); });
    var h = "";
    if (S.kmp === "kartlarim") h = kartlarimHTML();
    else if (S.kmp === "bankalar") h = bankalarHTML();
    else if (S.kmp === "firmalar") h = firmaKampanyaHTML();
    $("#kmp-icerik").innerHTML = h;
    // Instagram çerçevesi bir kez kurulur, sonra yalnız gizlenip gösterilir (her geçişte yeniden yüklenmesin)
    var ig = $("#ig-kap");
    ig.hidden = S.kmp !== "instagram";
    if (S.kmp === "instagram" && !ig.dataset.kuruldu) { ig.innerHTML = instagramHTML(); instagramYukle(); }
  }
  function kartSecHTML() {
    var sec = S.kartlar || [];
    return '<div class="kart-sec">' + bankaGruplari().map(function (g) {
      return '<label><input type="checkbox" value="' + esc(g) + '"' + (sec.indexOf(g) >= 0 ? " checked" : "") + "><span>" + esc(g) + (kartAdi(g) ? "<small>" + esc(kartAdi(g)) + "</small>" : "") + "</span></label>";
    }).join("") + "</div>";
  }
  function kartlarimHTML() {
    if (!S.kartlar || !S.kartlar.length) {
      return '<div class="blok" style="margin-top:8px"><h3>Hangi kartların var?</h3><div class="alt" style="margin-bottom:10px">Seçtiklerin yalnız bu telefonda saklanır. Kartlarınla geçen şarj kampanyalarını öne çıkarırım.</div>' +
        kartSecHTML() + '<div class="dugmeler"><button type="button" class="dugme ana tam" data-kart-kaydet>Kaydet</button></div></div>';
    }
    var l = benimKampanyalarim();
    var gecerli = l.filter(function (k) { return gecerSira(k) === 0; }), belirsiz = l.filter(function (k) { return gecerSira(k) === 1; }), diger = l.filter(function (k) { return gecerSira(k) === 2; });
    var h = '<div class="serit bilgi" style="margin-top:8px"><span>💳</span><div class="ic">Kartların: <b>' + esc(S.kartlar.join(", ")) + '</b> · <a href="#" data-kart-sec>Değiştir</a></div></div>';
    if (gecerli.length) {
      var bas = gecerli[0];
      h += '<div class="oneri-kart ana"><div class="ust-satir">Bu ay önerim</div><h3>' + esc(bas.banka) + "</h3>" + kmpHTML(bas, { uzun: true }) +
        '<div class="alt" style="font-size:12.5px;color:var(--soluk);margin-top:4px">Çoğu kampanyada önce bankanın uygulamasından “katıl” demek, sonra şarjı o kartla ödemek gerekir.</div></div>';
      if (gecerli.length > 1) h += '<div class="bolum-bas"><h2>Kartlarınla geçen diğer kampanyalar</h2></div><div class="blok">' + gecerli.slice(1).map(function (k) { return kmpHTML(k, { banka: true }); }).join("") + "</div>";
    } else {
      h += '<div class="blok">Seçtiğin kartlarla Batman\'da kesin geçen şarj kampanyası şu an yok.</div>';
    }
    if (belirsiz.length) h += '<div class="bolum-bas"><h2>Koşulu kampanya sayfasında</h2><span class="not">Batman\'da geçip geçmediği yazmıyor</span></div><div class="blok">' + belirsiz.map(function (k) { return kmpHTML(k, { banka: true }); }).join("") + "</div>";
    if (diger.length) h += '<div class="bolum-bas"><h2>Kartlarının Batman\'da geçmeyen kampanyaları</h2></div><div class="blok">' + diger.map(function (k) { return kmpHTML(k, { banka: true }); }).join("") + "</div>";
    var oth = BANKA.kampanyalar.filter(function (k) { return k.tur === "kart" && k.durum !== "bitti" && !kartimVar(k) && kmpGecerlilik(k).evet; });
    if (oth.length) h += '<p class="dipnot">Başka bankaların kartlarıyla Batman\'da geçen ' + oth.length + ' kampanya daha var: <a href="#" data-kmp="bankalar">Bankalar</a></p>';
    return h;
  }
  function bankalarHTML() {
    var G = {}, sira = [];
    function grup(ad, t) { if (!G[ad]) { G[ad] = { t: t || { grup: ad, kart: "", url: "", diger: true }, kart: [], kredi: [], eski: [] }; sira.push(ad); } return G[ad]; }
    (BANKA.taranan || []).forEach(function (t) { if (t.grup) grup(t.grup, t); });
    BANKA.kampanyalar.forEach(function (k) { var x = grup(bankaGrubu(k)); (k.tur === "kredi" ? x.kredi : k.durum === "bitti" ? x.eski : x.kart).push(k); });
    function puan(x) {
      var benim = S.kartlar && S.kartlar.indexOf(x.t.grup) >= 0 ? -10 : 0;
      if (x.kart.some(function (k) { return kmpGecerlilik(k).evet; })) return benim + 0;
      if (x.kart.length) return benim + 1;
      if (x.t.okunamaz) return benim + 2;
      if (x.kredi.length || x.eski.length) return benim + 3;
      return 9;
    }
    var liste = sira.map(function (a, i) { G[a].i = i; return G[a]; }).sort(function (a, b) { return puan(a) - puan(b) || a.i - b.i; });
    var gor = liste.filter(function (x) { return puan(x) < 9; }), bos = liste.filter(function (x) { return puan(x) === 9; });
    var h = BANKA.hata ? '<div class="serit uyari"><span>⚠️</span><div class="ic">' + esc(BANKA.hata) + (BANKA.eski_tarih ? " (" + esc(tarih(BANKA.eski_tarih)) + ")" : "") + "</div></div>" : "";
    h += gor.map(function (x) {
      var t = x.t;
      x.kart.sort(function (a, b) { return (kmpGecerlilik(b).evet ? 1 : 0) - (kmpGecerlilik(a).evet ? 1 : 0) || kmpSirala(a, b); });
      var ic = x.kart.map(function (k) { return kmpHTML(k); }).join("");
      if (!x.kart.length) {
        if (t.okunamaz) ic = '<div class="kmp alt">Kampanyalarını sitesine sonradan yüklüyor, otomatik okunamıyor — sitesine ya da Instagram sekmesine bakın.</div>';
        else {
          ic = '<div class="kmp alt">Şu an şarj kampanyası yok.';
          if (x.eski.length) { var s = x.eski.slice().sort(function (a, b) { return (b.bit || "") > (a.bit || "") ? 1 : -1; })[0]; ic += " Son kampanya: " + dis(s.link, esc(kisalt(s.baslik, 80))) + " (" + esc(kisaBitis(s)) + ")."; }
          ic += "</div>";
        }
      }
      var alt = [];
      if (x.kredi.length) alt.push("Araç kredisi: " + x.kredi.map(function (k) { return dis(k.link, esc(kisalt(k.baslik, 40)) + " ↗"); }).join(", "));
      if (t.url) alt.push(dis(t.url, "Tüm kampanyaları ↗"));
      var benim = S.kartlar && S.kartlar.indexOf(t.grup) >= 0;
      return '<div class="blok bk"><div class="bk-bas">' + avatar(t.grup) + '<span class="orta"><b>' + esc(t.grup) + "</b><small>" + esc(t.kart || (t.diger ? "ödeme yolu" : "")) + "</small></span>" +
        (benim ? '<span class="etiket yesil">Kartın var</span>' : x.kart.length ? '<span class="etiket gri">' + x.kart.length + " güncel</span>" : "") + "</div>" + ic +
        (alt.length ? '<div class="bk-alt">' + alt.map(function (a) { return "<span>" + a + "</span>"; }).join("") + "</div>" : "") + "</div>";
    }).join("");
    if (bos.length) h += '<p class="dipnot">Şu an şarj kampanyası bulunmayan: ' + bos.map(function (x) { return x.t.url ? dis(x.t.url, esc(x.t.grup)) : esc(x.t.grup); }).join(", ") + ".</p>";
    return h || '<div class="kart bos">Banka kampanyası bulunamadı.</div>';
  }
  function firmaKampanyaHTML() {
    var l = IL_FIRMALAR.filter(function (x) { return x.f; }).map(function (x) {
      return { x: x, k: x.f.kampanyalar.filter(function (k) { return k.durum !== "bitti"; }).sort(kmpSirala) };
    }).sort(function (a, b) { return b.k.length - a.k.length || b.x.konum - a.x.konum; });
    var h = l.filter(function (y) { return y.k.length; }).map(function (y) {
      return '<div class="blok"><div class="bk-bas">' + avatar(ifAd(y.x), false, y.x.f.id) + '<span class="orta"><b>' + esc(ifAd(y.x)) + "</b><small>Batman'da " + y.x.konum + ' konum</small></span><button type="button" class="dugme kucuk" data-firma="' + esc(y.x.key) + '">Firma</button></div>' +
        y.k.map(function (k) { return kmpHTML(k, { gec: false }); }).join("") + "</div>";
    }).join("");
    var bos = l.filter(function (y) { return !y.k.length; }).map(function (y) { return ifAd(y.x) + (y.x.f.kmp_not ? "" : ""); });
    if (bos.length) h += '<p class="dipnot">Şu an duyurulmuş kampanyası olmayan ya da kampanyalarını yalnız uygulamasında duyuran: ' + esc(bos.join(", ")) + ".</p>";
    return h || '<div class="kart bos">Batman\'daki firmaların şu an duyurulmuş kampanyası yok.</div>';
  }
  function instagramHTML() {
    return '<div class="kart ig" style="margin-top:8px"><div class="bk-bas" style="padding:12px 14px;border-bottom:1px solid var(--cizgi)"><span class="avatar" style="background:radial-gradient(circle at 30% 107%,#fdf497 0%,#fd5949 45%,#d6249f 62%,#285aeb 92%)">IG</span>' +
      '<span class="orta"><b>@sarj.kampanyasi</b><small>şarj ve kart kampanyaları paylaşan hesap</small></span>' + dis("https://www.instagram.com/sarj.kampanyasi/", "Aç ↗", "dugme kucuk") + "</div>" +
      '<div id="ig-ic"><div class="bos">Paylaşımlar yükleniyor…</div></div></div>' +
      '<p class="dipnot">Instagram\'ın kendi gömme görünümüdür; internet gerekir. Otomatik okunamayan World, Paraf ve DenizBank kampanyaları için de buraya bakabilirsin.</p>';
  }
  function instagramYukle() {
    var kap = $("#ig-ic");
    if (!kap) return;
    if (navigator.onLine === false) { kap.innerHTML = '<div class="bos">İnternet yok — paylaşımlar görünmüyor.</div>'; return; }
    $("#ig-kap").dataset.kuruldu = "1";
    kap.innerHTML = '<iframe src="https://www.instagram.com/sarj.kampanyasi/embed/" title="Instagram @sarj.kampanyasi" loading="lazy" referrerpolicy="strict-origin-when-cross-origin"></iframe>';
  }
  function kampanyaRozeti() {
    var gorulen = okuJ("gorulen", []), say = 0;
    FIRMALAR.forEach(function (f) { f.kampanyalar.forEach(function (k) { if (k.yeni && k.durum !== "bitti" && gorulen.indexOf(k.link) < 0) say++; }); });
    BANKA.kampanyalar.forEach(function (k) { if (k.yeni && k.durum !== "bitti" && gorulen.indexOf(k.link) < 0) say++; });
    var r = $("#rozet-kmp"); r.textContent = say; r.classList.toggle("gizli", !say);
  }
  function kampanyalariGorduk() {
    var l = [];
    FIRMALAR.forEach(function (f) { f.kampanyalar.forEach(function (k) { if (k.yeni) l.push(k.link); }); });
    BANKA.kampanyalar.forEach(function (k) { if (k.yeni) l.push(k.link); });
    yazJ("gorulen", l); kampanyaRozeti();
  }

  // ═════════════ ARACIM ═════════════
  function aracSayfasi() {
    var a = S.arac, kh = kwhHesap(), y = V.akaryakit || {};
    var dcF = enUcuzFirma("dc"), acF = enUcuzFirma("ac");
    var model = a.model || (a.batarya ? "diger" : "");
    var h = '<div class="bolum-bas" style="margin-top:8px"><h2>Aracım</h2><span class="not">bu telefonda saklanır</span></div><div class="blok">' +
      '<div class="form-satir dik"><label for="a-model">Model</label><select id="a-model"><option value="">— seç —</option>' + ARAC_MODELLERI.map(function (m) { return '<option value="' + m.id + '"' + (model === m.id ? " selected" : "") + ">" + esc(m.ad) + "</option>"; }).join("") + "</select></div>" +
      '<div class="form-satir"><label for="a-batarya">Batarya<small>kullanılabilir kapasite, kWh</small></label><input id="a-batarya" type="number" inputmode="decimal" step="0.1" min="10" max="200" value="' + (a.batarya || "") + '" placeholder="ör. 60"></div>' +
      '<div class="form-satir"><label for="a-tuketim">Tüketim<small>kWh / 100 km</small></label><input id="a-tuketim" type="number" inputmode="decimal" step="0.5" min="8" max="40" value="' + (a.tuketim || 17) + '"></div>' +
      '<div class="form-satir"><label for="a-bas">Şarj başında<small>batarya yüzdesi</small></label><input id="a-bas" type="number" inputmode="numeric" step="5" min="0" max="95" value="' + a.bas + '"></div>' +
      '<div class="form-satir"><label for="a-son">Şarj sonunda<small>hızlı şarjda %80 önerilir</small></label><input id="a-son" type="number" inputmode="numeric" step="5" min="5" max="100" value="' + a.son + '"></div></div>';
    // şarj maliyeti
    h += '<div class="bolum-bas"><h2>Bir şarj kaç TL?</h2><span class="not sayi">' + esc(kh.yazi) + "</span></div><div class=\"blok\">";
    if (!a.batarya) h += '<div class="alt" style="margin-bottom:6px">Batarya girilmediği için 40 kWh varsayıldı.</div>';
    h += [["DC", dcF, "dc"], ["AC", acF, "ac"]].map(function (t) {
      var e = t[1];
      if (!e) return "";
      return '<div class="form-satir"><label>En ucuz ' + t[0] + "<small>" + esc(ifAd(e.x)) + (e.l ? " · " + esc(e.l.ad) : "") + " · " + para(e.p) + " ₺/kWh" + (e.ind ? " (kampanyalı, normalde " + para(e.taban) + ")" : "") +
        '</small></label><b class="sayi" style="font-size:18px">' + tl(e.p * kh.kwh) + "</b></div>";
    }).join("") +
      (a.tuketim ? '<div class="alt" style="margin-top:6px">Bu enerjiyle yaklaşık <b>' + Math.round(kh.kwh / a.tuketim * 100) + " km</b> gidilir.</div>" : "") + "</div>";
    // 100 km karşılaştırması
    var yakitAd = { benzin: "Benzinli", motorin: "Dizel", lpg: "LPG'li" }[a.yakit] || "Benzinli";
    var satir = [];
    if (dcF) satir.push(["Elektrik · DC", dcF.p * a.tuketim, ""]);
    if (acF) satir.push(["Elektrik · AC", acF.p * a.tuketim, ""]);
    if (a.evTl > 0) satir.push(["Evde şarj", a.evTl * a.tuketim, ""]);
    if (y[a.yakit]) satir.push([yakitAd + " araç", y[a.yakit] * a.yakitTuk, "yakit"]);
    var enb = Math.max.apply(null, satir.map(function (s) { return s[1]; }).concat([1]));
    h += '<div class="bolum-bas"><h2>100 km kaç TL?</h2><span class="not">Batman fiyatlarıyla</span></div><div class="blok">' +
      satir.map(function (s) { return '<div class="cubuk-satir"><span>' + s[0] + '</span><span class="cubuk ' + s[2] + '" style="width:' + (s[1] / enb * 100).toFixed(1) + '%"></span><b>' + tl(s[1]) + "</b></div>"; }).join("") +
      (y[a.yakit] && acF ? '<div class="alt" style="margin-top:6px">En ucuz AC ile 100 km, ' + yakitAd.toLocaleLowerCase("tr") + " araca göre <b>%" + Math.round((1 - acF.p * a.tuketim / (y[a.yakit] * a.yakitTuk)) * 100) + "</b> daha ucuz.</div>" : "") +
      '<div class="form-satir" style="margin-top:6px"><label for="a-yakit">Karşılaştırılan araç</label><select id="a-yakit"><option value="benzin"' + (a.yakit === "benzin" ? " selected" : "") + '>Benzinli</option><option value="motorin"' + (a.yakit === "motorin" ? " selected" : "") + '>Dizel</option><option value="lpg"' + (a.yakit === "lpg" ? " selected" : "") + ">LPG'li</option></select></div>" +
      '<div class="form-satir"><label for="a-yakittuk">Yakıt tüketimi<small>litre / 100 km</small></label><input id="a-yakittuk" type="number" inputmode="decimal" step="0.1" min="2" max="25" value="' + a.yakitTuk + '"></div>' +
      '<div class="form-satir"><label for="a-ev">Ev elektriği<small>isteğe bağlı, ₺/kWh</small></label><input id="a-ev" type="number" inputmode="decimal" step="0.01" min="0" max="20" value="' + (a.evTl || "") + '" placeholder="—"></div>' +
      '<div class="alt" style="margin-top:6px">Akaryakıt: ' + (y.benzin ? "benzin " + para(y.benzin) : "") + (y.motorin ? " · motorin " + para(y.motorin) : "") + (y.lpg ? " · LPG " + para(y.lpg) : "") + " ₺/L · " + esc(y.kaynak || "") + (y.eski_tarih ? " · son okunan " + esc(tarih(y.eski_tarih)) : "") + "</div></div>";
    // kartlar, ayarlar
    h += '<div class="bolum-bas"><h2>Kartlarım</h2></div><div class="blok"><div style="font-size:14.5px">' + (S.kartlar && S.kartlar.length ? esc(S.kartlar.join(", ")) : "Henüz seçmedin.") + '</div><div class="dugmeler"><button type="button" class="dugme kucuk" data-kart-sec>' + (S.kartlar ? "Değiştir" : "Kartlarımı seç") + "</button></div></div>";
    h += '<div class="bolum-bas"><h2>Ayarlar</h2></div><div class="blok">' +
      '<div class="form-satir"><label for="ay-harita">Yol tarifi<small>hangi haritada açılsın</small></label><select id="ay-harita">' +
        [{ id: "sor", ad: "Her seferinde sor" }].concat(haritalar()).map(function (x) { return '<option value="' + x.id + '"' + ((haritaBul(S.harApp) ? S.harApp : "sor") === x.id ? " selected" : "") + ">" + esc(x.ad) + "</option>"; }).join("") + "</select></div>" +
      '<div class="form-satir"><label for="ay-tema">Görünüm</label><select id="ay-tema"><option value="oto"' + (S.tema === "oto" ? " selected" : "") + '>Telefona göre</option><option value="acik"' + (S.tema === "acik" ? " selected" : "") + '>Açık</option><option value="koyu"' + (S.tema === "koyu" ? " selected" : "") + ">Koyu</option></select></div></div>";
    // güncelleme ve durum
    h += '<div class="bolum-bas"><h2>Güncelleme</h2></div><div class="blok"><div style="font-size:14px">' +
      (D ? "Son güncelleme <b>" + esc(tarih(D.calisma, true)) + " " + esc(saat(D.calisma)) + "</b> (" + esc(once(D.calisma)) + ", " + D.sure_sn + " sn sürdü).<br>" : "") +
      "Otomatik: her gün sabah 7, öğlen 1 ve akşam 7 civarı · sonraki " + esc(sonrakiOtomatik()) + ".</div>" +
      '<div class="dugmeler"><button type="button" class="dugme ana" data-guncelle>Şimdi güncelle</button></div>' +
      '<div class="alt" style="margin-top:6px;font-size:12.5px;color:var(--soluk)">Herkes güncelleyebilir; veri 10 dakikadan yeniyse yeniden okunmaz, olduğu gibi gösterilir.</div></div>';
    if (D) {
      var ikon = { ok: "✅", kismen: "🟡", eski: "🟡", hata: "❌" };
      h += '<div class="bolum-bas"><h2>Kaynakların durumu</h2></div><div class="blok" style="font-size:13.5px">' +
        D.kaynaklar.map(function (k) { return '<div style="padding:5px 0">' + (ikon[k.durum] || "•") + " <b>" + esc(k.ad) + "</b> — " + esc(k.ayrinti) + "</div>"; }).join("") +
        FIRMALAR.map(function (f) { return '<div style="padding:5px 0">' + (f.durum === "site" ? "✅" : f.durum === "hata" ? "❌" : "🟡") + " <b>" + esc(f.ad) + "</b> — " + kaynakEtiketi(f) + (f.uyari ? " " + esc(f.uyari) : "") + "</div>"; }).join("") +
        (D.sorunlar && D.sorunlar.length ? '<div class="serit uyari" style="margin-top:8px"><div class="ic">' + D.sorunlar.map(esc).join("<br>") + "</div></div>" : "") + "</div>";
    }
    h += '<p class="dipnot">İstasyonlar: ' + dis("https://apigateway.epdk.gov.tr/sarjIstasyonlari?swagger", "EPDK şarj istasyonu kayıtları") + " · fiyatlar firmaların siteleri · kampanyalar firma ve banka siteleri · akaryakıt Opet ve Petrol Ofisi · harita TKGM ve © OpenStreetMap katkıcıları. Uzaklıklar kuş uçuşu ×1,3 tahmindir. Sürüm " + SURUM + " · " + dis("https://github.com/" + DEPO, "kaynak kodu") + "</p>";
    $("#arac-icerik").innerHTML = h;
  }
  function aracKaydet() {
    var a = S.arac;
    function n(id) { var v = parseFloat(String($(id).value).replace(",", ".")); return isFinite(v) ? v : null; }
    a.model = $("#a-model").value;
    var m = ARAC_MODELLERI.filter(function (x) { return x.id === a.model; })[0];
    if (m && m.batarya && document.activeElement && document.activeElement.id === "a-model") $("#a-batarya").value = m.batarya;
    a.batarya = n("#a-batarya"); a.tuketim = n("#a-tuketim") || 17;
    a.bas = Math.max(0, Math.min(95, n("#a-bas") == null ? 20 : n("#a-bas")));
    a.son = Math.max(a.bas + 5, Math.min(100, n("#a-son") || 80));
    a.yakit = $("#a-yakit").value; a.yakitTuk = n("#a-yakittuk") || 7; a.evTl = n("#a-ev");
    yazJ("arac", a);
  }

  // ═════════════ ALT SAYFA (ayrıntılar) ═════════════
  var ALT = $("#sayfa-alt");
  function altAc(baslik, ic, kayit) {
    if (kayit) {
      if (!ALT.open) S.yigin = [];
      S.yigin.push(kayit);
    }
    var geri = S.yigin.length > 1 ? '<button type="button" class="as-kapat" data-geri aria-label="Geri">‹</button>' : "";
    $("#as-baslik").innerHTML = geri + baslik + '<button type="button" class="as-kapat" data-kapat aria-label="Kapat">×</button>';
    $("#as-ic").innerHTML = ic;
    if (!ALT.open) { try { ALT.showModal(); } catch (e) { ALT.setAttribute("open", ""); } }
    $("#as-ic").scrollTop = 0;
  }
  function altKapat() { if (ALT.open) ALT.close(); S.yigin = []; }
  function geriGit() {
    S.yigin.pop();
    var k = S.yigin.pop();
    if (!k) return altKapat();
    if (k.tur === "lok") lokSayfa(k.id); else if (k.tur === "firma") firmaSayfa(k.id);
    else if (k.tur === "yol") yolSecici(k.id); else if (k.tur === "musait") musaitSayfa(k.id);
  }
  function sonKayit(tur) { return ALT.open && S.yigin.length > 0 && S.yigin[S.yigin.length - 1].tur === tur; }
  // yeni bir pencere yığına eklenir; aynı türdeki pencerenin içeriği değişiyorsa yerinde güncellenir
  function altAcYigin(baslik, ic, kayit) { altAc(baslik, ic, sonKayit(kayit.tur) ? null : kayit); }

  // ----- yol tarifi -----
  var yolBekle = false;
  function yolSor(id) {
    var l = LOKID[id];
    if (!l || l.enlem == null) return;
    var h = haritaBul(S.harApp);
    if (h) yolAc(h, l); else yolSecici(id);
  }
  function yolSecici(id) {
    var l = LOKID[id];
    if (!l) return;
    var ic = '<div class="yol-liste">' + haritalar().map(function (x) {
      return '<button type="button" class="lf tik yol-app" data-yol-app="' + x.id + '" data-yol-id="' + l.id + '">' + avatar(x.ad, true) +
        '<span class="orta"><span class="ad">' + esc(x.ad) + '</span></span><span class="fy alt">›</span></button>';
    }).join("") + "</div>" +
      '<label class="hatirla"><input type="checkbox" id="yol-hatirla"> Seçimimi hatırla, bir daha sorma</label>' +
      '<p class="dipnot">Sonra Aracım › Yol tarifi\'nden değiştirebilirsin. Telefonda yüklü olmayan bir harita seçersen tarayıcıda açmayı önerir.</p>';
    altAcYigin('<div class="orta"><h2>Yol tarifi</h2><div class="alt">' + esc(l.ad) + " · hangi haritayla açılsın?</div></div>", ic, { tur: "yol", id: id });
  }
  function yolAc(h, l) {
    var uyg = (IOS && h.ios) || (MOBIL && h.uyg) || "", web = haritaUrl(h.web, l);
    if (!uyg) {                                      // bilgisayar, Apple Haritalar ya da Android'de Google/Waze: doğrudan bağlantı
      disAc(web, true);
      if (sonKayit("yol")) geriGit();
      return;
    }
    disAc(haritaUrl(uyg, l), false);
    var ic = '<div id="yol-acilis"><p style="margin:0 0 6px"><b>' + esc(h.ad) + "</b> açılıyor…</p>" +
      '<p class="alt" style="margin:0;color:var(--soluk)">Açılmadıysa telefonda yüklü olmayabilir.</p>' +
      '<div class="dugmeler">' + dis(web, "Tarayıcıda aç ↗", "dugme ana") + '<button type="button" class="dugme" data-yol-baska="' + l.id + '">Başka harita seç</button></div></div>';
    altAcYigin('<div class="orta"><h2>Yol tarifi</h2><div class="alt">' + esc(l.ad) + "</div></div>", ic, { tur: "yol", id: l.id });
    yolBekle = true;
  }
  // harita uygulaması açılıp geri dönülünce "açılıyor" penceresi kapanır, altındaki sayfa (istasyon) kalır
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible" || !yolBekle) return;
    yolBekle = false;
    if (sonKayit("yol") && $("#yol-acilis")) geriGit();
  });

  // ----- anlık müsaitlik: bu uygulamada yok; firmanın uygulamasına, Şarj@TR'ye ve e-Devlet'e yönlendirir -----
  function musaitSayfa(id) {
    var fids, alt;
    if (id.charAt(0) === "L") {
      var l = LOKID[+id.slice(1)];
      if (!l) return;
      alt = l.ad; fids = l.firmalar.map(function (lf) { return lf.firma; });
    } else { fids = [id.slice(1)]; alt = FID[fids[0]] ? FID[fids[0]].ad : ""; }
    fids = fids.filter(function (x, i) { return x && fids.indexOf(x) === i; });
    var satirlar = fids.map(function (fid) {
      var ek = FIRMA_EK[fid] || {}, ad = FID[fid] ? FID[fid].ad : fid, mg = magazaLink(ek.ios, ad + " şarj");
      return '<div class="lf">' + avatar(ad, true, fid) + '<div class="orta"><div class="ad">' + esc(ad) + '</div><div class="alt">' +
        (mg ? "Kendi istasyonlarının anlık durumu" : "Mobil uygulaması yok; çağrı merkezine sor") + "</div>" + (ek.tel ? '<div class="alt">' + telLink(ek.tel) + "</div>" : "") + "</div>" +
        (mg ? dis(mg, "Uygulama ↗", "dugme kucuk") : "") + "</div>";
    }).join("");
    var h = '<p style="margin:0 0 10px">Soketin boş, dolu ya da arızalı olduğu bu uygulamada görünmez; EPDK bu bilgiyi açık veri olarak paylaşmıyor. Şuralarda anlık görünür:</p>' +
      (satirlar ? '<div class="blok"><h3>' + (fids.length > 1 ? "Bu konumdaki firmalar" : "Firmanın kendisi") + "</h3>" + satirlar + "</div>" : "") +
      '<div class="blok"><h3>Tüm firmalar tek yerde</h3>' +
      '<div class="lf"><span class="avatar kucuk" style="background:#0b5cad" aria-hidden="true">EP</span><div class="orta"><div class="ad">Şarj@TR</div><div class="alt">EPDK\'nın uygulaması · soket soket müsaitlik</div></div>' +
      dis(magazaLink(SARJTR_IOS, "Şarj@TR EPDK"), "Uygulama ↗", "dugme kucuk") + "</div>" +
      '<div class="lf"><span class="avatar kucuk" style="background:#c8102e" aria-hidden="true">e</span><div class="orta"><div class="ad">e-Devlet</div><div class="alt">e-Devlet uygulamasında giriş yapıp «Şarj İstasyonları» hizmetini ara</div></div></div></div>' +
      '<p class="dipnot">Uygulama yüklüyse mağaza sayfasındaki «Aç» düğmesiyle açılır; istasyonu uygulamanın içinde adından bulman gerekir.</p>';
    altAcYigin('<div class="orta"><h2>Anlık müsaitlik</h2><div class="alt">' + esc(alt) + "</div></div>", h, { tur: "musait", id: id });
  }
  ALT.addEventListener("click", function (e) {
    if (e.target === ALT || e.target.closest("[data-kapat]")) { altKapat(); return; }
    if (e.target.closest("[data-geri]")) { geriGit(); }
  });
  ALT.addEventListener("close", function () { S.yigin = []; });
  (function () {                                         // başlıktan aşağı kaydırınca kapanır
    var y0 = null, bas = $("#as-bas");
    bas.addEventListener("touchstart", function (e) { y0 = e.touches[0].clientY; }, { passive: true });
    bas.addEventListener("touchmove", function (e) { if (y0 == null) return; var dy = e.touches[0].clientY - y0; if (dy > 0) ALT.style.transform = "translateY(" + dy + "px)"; }, { passive: true });
    bas.addEventListener("touchend", function (e) { var dy = (e.changedTouches[0].clientY - (y0 || 0)); ALT.style.transform = ""; y0 = null; if (dy > 80) altKapat(); });
  })();

  function lokSayfa(id) {
    var l = LOKID[id];
    if (!l) return;
    var m = lokMesafe(l), fav = S.fav.indexOf(l.anahtar) >= 0, kh = kwhHesap();
    var baslik = '<span class="nokta ' + lokTur(l) + '" style="width:14px;height:14px"></span><div class="orta"><h2>' + esc(l.ad) + '</h2><div class="alt">' + esc(l.ilce + (l.adres ? " · " + l.adres : "")) + "</div></div>" +
      '<button type="button" class="yildiz" data-fav="' + esc(l.anahtar) + '" aria-pressed="' + fav + '" aria-label="Favori" style="margin:0">' + yildizSvg(fav) + "</button>";
    var h = "";
    h += '<div class="dugmeler' + (l.enlem != null ? " uclu" : "") + '" style="margin:0 0 4px">' + (l.enlem != null ? yolDugme(l, "dugme ana") + '<button type="button" class="dugme" data-haritada="' + l.id + '">Haritada göster</button>' : "") +
      '<button type="button" class="dugme" data-musait="L' + l.id + '">Müsaitliğe bak</button></div>' +
      (m != null ? '<div class="alt" style="color:var(--soluk);font-size:13px;margin:0 0 10px">' + esc(buyukBas(refYonelme())) + " " + km(m * YOL_KATSAYI) + " (yaklaşık)</div>" : '<div style="height:6px"></div>');
    if (l.ozel) h += '<div class="serit uyari"><span>🔒</span><div class="ic">Site/otopark içi <b>özel</b> istasyon — herkese açık olmayabilir.</div></div>';
    if (l.yeni) h += '<div class="serit bilgi"><span>🆕</span><div class="ic">Bu konum EPDK listesine ' + esc(tarih(l.ilk, true)) + " tarihinde eklendi.</div></div>";
    var enDC = lokEnUcuz(l, "dc"), enAC = lokEnUcuz(l, "ac");
    h += '<div class="blok"><h3>Firmalar ve fiyatlar</h3>' + l.firmalar.map(function (lf) {
      var f = lf.firma && FID[lf.firma], fy = [];
      var p = {};
      ["dc", "ac"].forEach(function (t) {
        if (!(t === "dc" ? lf.dc_sayi : lf.ac_sayi)) return;
        var a = lfFiyat(lf, t), fi = a ? firmaIndirimHesap(lf.firma, l, t) : null;
        if (fi) p[t] = fi.fiyat;
        fy.push("<span>" + t.toUpperCase() + " " + (fi && fi.ana ? '<s>' + para(fi.taban) + '</s> <b class="ind-renk">' + para(fi.fiyat) + "</b> ₺" : a ? aralik(a) + " ₺" : f && f.durum === "yok" ? "uygulamada" : "?") + "</span>");
      });
      var ucuz = (enDC && enDC.lf === lf) || (enAC && enAC.lf === lf);
      var tutar = p[S.tip] ? '<span class="alt">' + sayiTr(kh.kwh, 0) + " kWh ≈ " + tl(p[S.tip] * kh.kwh) + "</span>" : "";
      return '<div class="lf' + (ucuz ? " en-ucuz" : "") + '">' + avatar(lfAd(lf), false, lf.firma) + '<div class="orta"><a href="#" class="ad" data-firma="' + esc(lfKey(lf)) + '">' + esc(lfAd(lf)) + " ›</a>" +
        '<div class="alt">' + esc(soketYazi(lf)) + (lf.ozel && !l.ozel ? " · özel" : "") + "</div>" + tutar +
        (lf.firma && FIRMA_EK[lf.firma] && FIRMA_EK[lf.firma].tel ? '<div class="alt">' + telLink(FIRMA_EK[lf.firma].tel) + "</div>" : "") + "</div>" + '<div class="fy sayi">' + fy.join("") + "</div></div>";
    }).join("") + "</div>";
    var enS = S.tip === "dc" ? enDC || enAC : enAC || enDC;
    if (enS && enS.lf.firma) h += indirimBlok(enS.lf.firma, l, enS.tip, kh.kwh);
    // burada geçen kampanyalar
    var ids = l.firmalar.map(function (lf) { return lf.firma; }).filter(Boolean);
    var fk = [];
    ids.forEach(function (fid) { (FID[fid] ? FID[fid].kampanyalar : []).forEach(function (k) { if (k.durum !== "bitti") fk.push(k); }); });
    var bk = BANKA.kampanyalar.filter(function (k) { if (k.durum === "bitti" || k.tur !== "kart") return false; var g = kmpGecerlilik(k); return g.tur === "genel" || g.hepsi.some(function (i) { return ids.indexOf(i) >= 0; }); });
    bk.sort(function (a, b) { return (kartimVar(b) ? 1 : 0) - (kartimVar(a) ? 1 : 0) || kmpSirala(a, b); });
    if (fk.length || bk.length) {
      h += '<div class="blok"><h3>Burada geçen kampanyalar</h3>' + (fk.length ? "<h4>Firma kampanyaları</h4>" + fk.sort(kmpSirala).map(function (k) { return kmpHTML(k, { gec: false }); }).join("") : "") +
        (bk.length ? "<h4>Kartla ödeyince</h4>" + bk.map(function (k) { return kmpHTML(k, { banka: true, ozet: false }); }).join("") : "") + "</div>";
    }
    var adlar = [];
    l.firmalar.forEach(function (lf) { (lf.adlar || []).forEach(function (a) { if (a !== l.ad && adlar.indexOf(a) < 0) adlar.push(a); }); });
    var nolar = []; l.firmalar.forEach(function (lf) { nolar = nolar.concat(lf.nolar || []); });
    h += '<div class="blok" style="font-size:13px;color:var(--soluk)">' + (adlar.length ? "EPDK'daki diğer adları: " + esc(adlar.join(", ")) + "<br>" : "") + "EPDK istasyon no: " + esc(nolar.join(", ")) +
      (l.konum_not ? "<br>" + esc(l.konum_not) : "") + "<br>Fiyatlar firmanın genel tarifesidir; bu istasyonda farklı olabilir.</div>";
    altAc(baslik, h, { tur: "lok", id: id });
  }

  function firmaSayfa(key) {
    var x = IL_FIRMA[key] || null, f = x ? x.f : FID[key];
    if (!x && !f) return;
    var ad = x ? ifAd(x) : f.ad, kh = kwhHesap();
    var baslik = avatar(ad, false, f && f.id) + '<div class="orta"><h2>' + esc(ad) + '</h2><div class="alt">' + (x ? x.konum + " konum · " + [x.dc ? x.dc + " DC" : "", x.ac ? x.ac + " AC" : ""].filter(Boolean).join(", ") + " soket" : "") + "</div></div>";
    var h = f ? '<div style="margin:-2px 0 10px">' + kaynakEtiketi(f) + "</div>" : "";
    h += '<div class="fiyat-ikili">' + [["dc", "Hızlı · DC"], ["ac", "Yavaş · AC"]].map(function (t) {
      var a = f ? f[t[0]] : null, sahip = x ? (t[0] === "dc" ? x.dc : x.ac) : true, s = x ? firmaSira(x, t[0]) : null;
      var ic = '<div class="e">' + t[1] + (f ? degisim(f.id, t[0]) : "") + "</div>";
      if (a) {
        ic += '<div class="d sayi">' + aralik(a) + "<small> ₺</small></div>" + '<div class="a">' + sayiTr(kh.kwh, 0) + " kWh ≈ <b>" + tl(a[1] * kh.kwh) + "</b></div>";
        if (x && !sahip) ic += '<div class="a">Batman\'da ' + t[0].toUpperCase() + " soketi yok</div>";
        else if (s) ic += '<div class="a">' + (s[0] === 1 ? "<b>Batman'da en ucuz</b>" : "Batman'da " + s[0] + ". / " + s[1]) + "</div>";
      } else {
        ic += '<div class="d">—</div><div class="a">' + (f && f.durum === "yok" ? "Fiyat yalnız uygulamada" : f && f.ac_yok && t[0] === "ac" ? "AC tarifesi yok" : "Fiyat okunamadı") + "</div>";
      }
      return '<div class="fiyat-kutu' + (t[0] === S.tip ? " ana" : "") + '">' + ic + "</div>";
    }).join("") + "</div>";
    if (f && f.uyari) h += '<div class="serit uyari"><span>⚠️</span><div class="ic">' + esc(f.uyari) + "</div></div>";
    if (f) {
      var itip = x && !(S.tip === "dc" ? x.dc : x.ac) ? (S.tip === "dc" ? "ac" : "dc") : S.tip;
      h += indirimBlok(f.id, null, itip, kh.kwh);
      var ek = FIRMA_EK[f.id] || {}, mg = magazaLink(ek.ios, f.ad + " şarj");
      h += '<div class="blok"><h3>İletişim ve müsaitlik</h3><div class="dugmeler" style="margin-top:2px">' +
        (ek.tel ? telLink(ek.tel, "dugme kucuk") : "") + (mg ? dis(mg, "Uygulaması ↗", "dugme kucuk") : "") +
        '<button type="button" class="dugme kucuk" data-musait="F' + esc(f.id) + '">Müsaitliğe bak</button></div>' +
        '<div class="alt" style="margin-top:6px;font-size:12.5px;color:var(--soluk)">' + (ek.tel ? "Çağrı merkezi numarası firmanın resmî sitesinden." : "Resmî çağrı merkezi numarası bulunamadı; uygulamadaki destek bölümünü kullan.") + "</div></div>";
    }
    // fiyat geçmişi
    if (f && f.gecmis && f.gecmis.length) {
      var gt = S.grafikTip || S.tip;
      h += '<div class="blok"><h3>Fiyat geçmişi <span class="secici" style="margin-left:auto"><button type="button" data-gtip="dc" aria-pressed="' + (gt === "dc") + '">DC</button><button type="button" data-gtip="ac" aria-pressed="' + (gt === "ac") + '">AC</button></span></h3>' +
        '<div class="grafik" id="grafik" data-firma="' + esc(f.id) + '" data-tip="' + gt + '"></div><div id="grafik-alt"></div></div>';
    }
    // kampanyalar
    var fk = f ? f.kampanyalar.filter(function (k) { return k.durum !== "bitti"; }).sort(kmpSirala) : [];
    var bk = BANKA.kampanyalar.filter(function (k) { return k.durum !== "bitti" && k.tur === "kart"; }).map(function (k) { return { k: k, g: kmpGecerlilik(k) }; })
      .filter(function (y) { return (f && y.g.hepsi.indexOf(f.id) >= 0) || y.g.tur === "genel" || y.g.tur === "secili"; });
    function ks(y) { return (kartimVar(y.k) ? -10 : 0) + (y.g.tur === "firma" ? 0 : y.g.tur === "genel" ? 1 : 2); }
    bk.sort(function (a, b) { return ks(a) - ks(b) || kmpSirala(a.k, b.k); });
    h += '<div class="blok"><h3>Kampanyalar <span class="etiket ' + (fk.length + bk.length ? "yesil" : "gri") + '">' + (fk.length + bk.length) + " güncel</span></h3><h4>Firmanın kendi kampanyaları</h4>" +
      (fk.length ? fk.map(function (k) { return kmpHTML(k, { gec: false, uzun: true }); }).join("") : '<div class="kmp alt">Şu an duyurulmuş kampanyası yok' + (f && f.kmp_not ? " (" + esc(f.kmp_not) + ")" : "") + "." + (f && f.kmp_url ? " " + dis(f.kmp_url, "Kampanya sayfası ↗") : "") + "</div>") +
      "<h4>Kartla ödeyince</h4>" + (bk.length ? bk.map(function (y) {
        var k = y.k;
        return '<div class="kmp"><b>' + esc(k.banka) + "</b> · " + dis(k.link, esc(k.baslik), "bslk") + (kartimVar(k) ? ' <span class="etiket yesil">Kartın var</span>' : "") +
          '<div class="alt">' + esc(kisaBitis(k)) + " · " + (y.g.tur === "firma" ? "<b>bu firmaya özel</b>" : y.g.tur === "genel" ? "tüm şarj istasyonlarında geçer" : "seçili istasyonlarda — listesi kampanya sayfasında") + "</div></div>";
      }).join("") : '<div class="kmp alt">Bu firmada geçen kart kampanyası bulunamadı.</div>') + "</div>";
    // konumlar
    if (x) {
      var lok = x.lokler.slice().sort(function (a, b) { return (a.ozel - b.ozel) || ((lokMesafe(a) || 9e9) - (lokMesafe(b) || 9e9)) || a.ad.localeCompare(b.ad, "tr"); });
      h += '<div class="blok"><h3>Batman\'daki konumları <span class="etiket mavi">' + lok.length + "</span></h3>" + lok.map(function (l) {
        var lf = l.firmalar.filter(function (z) { return lfKey(z) === key; })[0], m = lokMesafe(l);
        return '<div class="lf tik" data-lok="' + l.id + '" role="button"><span class="nokta ' + lokTur(l) + '"></span><div class="orta"><div class="ad">' + esc(l.ad) + (l.yeni ? ' <span class="etiket yeni">Yeni</span>' : "") + '</div><div class="alt">' + esc(l.ilce + (lf ? " · " + soketYazi(lf) : "") + (lf && lf.ozel ? " · özel" : "")) + "</div></div>" +
          '<div class="fy alt">' + (m != null ? km(m * YOL_KATSAYI) : "") + " ›</div></div>";
      }).join("") + "</div>";
    }
    // kaynak
    if (f) {
      var d = "";
      if (f.not) d += '<div style="font-size:13.5px">' + esc(f.not) + "</div>";
      if (f.kanit) d += '<div class="alinti">«' + esc(f.kanit) + "»</div>";
      if (f.araclo && f.durum === "site") {
        var farkli = aralik(f.araclo.ac) !== aralik(f.ac) || aralik(f.araclo.dc) !== aralik(f.dc);
        d += '<div class="alt" style="margin-top:6px">Araclo karşılaştırması: ' + (farkli ? "farklı — AC " + (aralik(f.araclo.ac) || "—") + " · DC " + (aralik(f.araclo.dc) || "—") + (f.araclo.tarih ? " (" + esc(tarih(f.araclo.tarih)) + ")" : "") : "aynı fiyat") + "</div>";
      }
      d += '<div class="dugmeler">' + dis(f.fiyat_url, "Fiyat sayfası ↗", "dugme kucuk") + (f.kmp_url && f.kmp_url !== f.fiyat_url ? dis(f.kmp_url, "Kampanyalar ↗", "dugme kucuk") : "") + (f.araclo ? dis(f.araclo.link, "Araclo ↗", "dugme kucuk") : "") + "</div>";
      h += '<div class="blok"><h3>Fiyatın kaynağı</h3>' + d + "</div>";
    }
    altAc(baslik, h, { tur: "firma", id: key });
    grafikCiz();
  }

  // ----- fiyat geçmişi grafiği (tek seri: seçili türün fiyatı, basamaklı çizgi) -----
  function grafikCiz() {
    var kap = $("#grafik");
    if (!kap) return;
    var f = FID[kap.dataset.firma], tip = kap.dataset.tip, j = tip === "dc" ? 2 : 1;
    var g = (f.gecmis || []).filter(function (x) { return x[j]; }).map(function (x) { return { t: tarihNesne(x[0]).getTime(), iso: x[0], a: x[j] }; });
    var alt = $("#grafik-alt");
    var tablo = '<details style="margin-top:6px"><summary style="font-size:13px;color:var(--soluk);cursor:pointer">Tablo olarak göster</summary><table class="tablo-g"><thead><tr><th>Tarihten itibaren</th><th class="s">AC</th><th class="s">DC</th></tr></thead><tbody>' +
      (f.gecmis || []).slice().reverse().map(function (x) { return "<tr><td>" + esc(tarih(x[0], true)) + '</td><td class="s">' + (aralik(x[1]) || "—") + '</td><td class="s">' + (aralik(x[2]) || "—") + "</td></tr>"; }).join("") + "</tbody></table></details>";
    if (!g.length) { kap.innerHTML = '<div class="alt">Bu firmanın ' + tip.toUpperCase() + " fiyat geçmişi yok.</div>"; alt.innerHTML = ""; return; }
    if (g.length === 1) {       // tek kayıt: boş bir grafik yerine yalın bilgi
      kap.innerHTML = '<div class="tek-fiyat"><b>' + aralik(g[0].a) + " ₺</b><span>" + esc(tarih(g[0].iso, true)) + "'dan beri izleniyor, değişmedi.</span></div>";
      alt.innerHTML = '<div class="alt" style="font-size:12.5px;color:var(--soluk)">Fiyat değiştiğinde burada grafik oluşur.</div>' + tablo;
      return;
    }
    var W = Math.max(kap.clientWidth, 260), Hh = 170, pl = 40, pr = 12, pt = 24, pb = 24;
    var simdi = Date.now(), t0 = g[0].t, t1 = Math.max(simdi, t0 + 864e5);
    if (t1 - t0 < 7 * 864e5) t0 = t1 - 7 * 864e5;
    var lo = Math.min.apply(null, g.map(function (x) { return x.a[0]; })), hi = Math.max.apply(null, g.map(function (x) { return x.a[1]; }));
    var ara = Math.max(hi - lo, 1), y0 = lo - ara * 0.25, y1 = hi + ara * 0.25;
    function X(t) { return pl + (t - t0) / (t1 - t0) * (W - pl - pr); }
    function Y(v) { return pt + (1 - (v - y0) / (y1 - y0)) * (Hh - pt - pb); }
    var ust = "", altc = "", bant = false;
    g.forEach(function (p, i) {
      var xa = X(Math.max(p.t, t0)), xb = X(i + 1 < g.length ? g[i + 1].t : t1);
      ust += (i ? "L" + xa.toFixed(1) + "," + Y(p.a[1]).toFixed(1) : "M" + xa.toFixed(1) + "," + Y(p.a[1]).toFixed(1)) + "L" + xb.toFixed(1) + "," + Y(p.a[1]).toFixed(1);
      if (p.a[0] < p.a[1]) bant = true;
    });
    var bantD = "";
    if (bant) {
      var ustN = [], altN = [];
      g.forEach(function (p, i) { var xa = X(Math.max(p.t, t0)), xb = X(i + 1 < g.length ? g[i + 1].t : t1); ustN.push([xa, Y(p.a[1])], [xb, Y(p.a[1])]); altN.push([xa, Y(p.a[0])], [xb, Y(p.a[0])]); });
      bantD = "M" + ustN.concat(altN.reverse()).map(function (q) { return q[0].toFixed(1) + "," + q[1].toFixed(1); }).join("L") + "Z";
    }
    var tik = [lo, (lo + hi) / 2, hi].filter(function (v, i, a) { return a.indexOf(v) === i; });
    var svg = '<svg viewBox="0 0 ' + W + " " + Hh + '" role="img" aria-label="' + esc(f.ad + " " + tip.toUpperCase() + " fiyat geçmişi") + '">' +
      tik.map(function (v) { return '<line class="izgara" x1="' + pl + '" x2="' + (W - pr) + '" y1="' + Y(v).toFixed(1) + '" y2="' + Y(v).toFixed(1) + '"/><text class="eksen" x="' + (pl - 6) + '" y="' + (Y(v) + 4).toFixed(1) + '" text-anchor="end">' + para(v) + "</text>"; }).join("") +
      '<text class="eksen" x="' + pl + '" y="' + (Hh - 6) + '">' + esc(tarih(new Date(t0).toISOString())) + '</text><text class="eksen" x="' + (W - pr) + '" y="' + (Hh - 6) + '" text-anchor="end">bugün</text>' +
      (bantD ? '<path class="bant" d="' + bantD + '"/>' : "") + '<path class="cizgi" d="' + ust + '"/>' +
      g.map(function (p) { return p.t >= t0 ? '<circle class="nokta-g" r="4" cx="' + X(p.t).toFixed(1) + '" cy="' + Y(p.a[1]).toFixed(1) + '"/>' : ""; }).join("") +
      '<line class="imlec" id="g-imlec" y1="' + pt + '" y2="' + (Hh - pb) + '" style="display:none"/></svg><div class="ipucu" id="g-ipucu" style="display:none"></div>';
    kap.innerHTML = '<div class="alt" style="font-size:12.5px;color:var(--soluk);margin-bottom:2px">' + tip.toUpperCase() + " fiyatı, ₺/kWh" + (bant ? " · açık alan: seçili istasyonlardaki düşük fiyat" : "") + "</div>" + svg;
    alt.innerHTML = tablo;
    var s = kap.querySelector("svg"), im = $("#g-imlec"), ip = $("#g-ipucu");
    function goster(e) {
      var r = s.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width;
      if (x < pl || x > W - pr) return;
      var t = t0 + (x - pl) / (W - pl - pr) * (t1 - t0), p = g[0];
      g.forEach(function (q) { if (q.t <= t) p = q; });
      im.setAttribute("x1", x); im.setAttribute("x2", x); im.style.display = "";
      ip.style.display = ""; ip.style.left = (x / W * 100) + "%";
      ip.textContent = tarih(new Date(t).toISOString()) + " · " + aralik(p.a) + " ₺";
    }
    s.addEventListener("pointermove", goster);
    s.addEventListener("pointerdown", goster);
    s.addEventListener("pointerleave", function () { im.style.display = "none"; ip.style.display = "none"; });
  }

  // ----- kart seçimi, kestirme kurulumu -----
  function kartSecSayfa() {
    altAc('<div class="orta"><h2>Kartlarım</h2><div class="alt">yalnız bu telefonda saklanır</div></div>',
      kartSecHTML() + '<div class="dugmeler"><button type="button" class="dugme ana tam" data-kart-kaydet>Kaydet</button></div>', { tur: "kart" });
  }
  function kartKaydet(kap) {
    S.kartlar = $$(kap + " .kart-sec input:checked").map(function (i) { return i.value; });
    yazJ("kartlar", S.kartlar);
    bildirim(S.kartlar.length ? S.kartlar.length + " kart kaydedildi" : "Kart seçilmedi");
  }
  function kestirmeSayfa() {
    var url = "https://api.github.com/repos/" + DEPO + "/actions/workflows/guncelle.yml/dispatches";
    var h = '<div class="blok"><div style="font-size:14.5px">Sağ üstteki <b>↻</b> düğmesi, iPhone\'daki küçük bir <b>Kestirme</b> ile sunucuya “şimdi güncelle” der. Bir kez kurulur; anahtar yalnız telefonundaki Kestirme\'de durur.</div></div>' +
      '<div class="blok"><h3>1. GitHub\'da anahtar oluştur</h3><ol class="adimlar">' +
      "<li>" + dis("https://github.com/settings/personal-access-tokens/new", "Bu bağlantıyı aç ↗") + " (GitHub hesabınla giriş yap).</li>" +
      "<li><b>Token name</b>: <kbd>Batman Şarj Kestirme</kbd> · <b>Expiration</b>: 1 yıl.</li>" +
      "<li><b>Repository access</b>: <i>Only select repositories</i> → <kbd>batman-sarj</kbd>.</li>" +
      "<li><b>Permissions › Repository permissions › Actions</b>: <i>Read and write</i>.</li>" +
      "<li>En altta <b>Generate token</b> → çıkan anahtarı <b>kopyala</b> (bir daha gösterilmez).</li></ol></div>" +
      '<div class="blok"><h3>2. Kestirmeyi kur</h3><ol class="adimlar">' +
      "<li><b>Kestirmeler</b> uygulaması → sağ üstte <b>+</b>.</li>" +
      "<li>Adını tam olarak <kbd>" + esc(KESTIRME) + "</kbd> yap.</li>" +
      "<li><b>Eylem ekle</b> → <i>URL'nin İçeriğini Al</i> (Get Contents of URL).</li>" +
      "<li>URL: <code>" + esc(url) + '</code> <button type="button" class="dugme kucuk" data-kopyala="' + esc(url) + '">Kopyala</button></li>' +
      "<li>Oka dokun → <b>Yöntem</b>: <i>POST</i>.</li>" +
      "<li><b>Başlıklar</b> → <i>Authorization</i> = <kbd>Bearer </kbd> + kopyaladığın anahtar; <i>Accept</i> = <kbd>application/vnd.github+json</kbd></li>" +
      "<li><b>İstek Gövdesi</b>: <i>JSON</i> → yeni alan: anahtar <kbd>ref</kbd>, değer <kbd>main</kbd>.</li>" +
      "<li>Bitti. İstersen paylaş menüsünden <b>Ana Ekrana Ekle</b>.</li></ol></div>" +
      '<div class="blok"><h3>3. Dene</h3><div style="font-size:14px">Aşağıdaki düğme Kestirme\'yi çalıştırır. Kestirmeler uygulaması açılıp “bitti” deyince <b>Batman Şarj\'a geri dön</b>; 2–3 dakika içinde üstte “Güncellendi az önce” görünür.</div>' +
      '<div class="dugmeler"><button type="button" class="dugme ana tam" data-kestirme-tamam>Kurdum, şimdi güncelle</button></div></div>' +
      '<p class="dipnot">Anahtarın süresi dolunca (1 yıl) aynı adımlarla yenisini oluşturup Kestirme\'deki Authorization değerini değiştirmen yeter. Telefon kaybolursa GitHub › Settings › Personal access tokens\'tan silebilirsin.</p>';
    altAc('<div class="orta"><h2>Şimdi güncelle</h2><div class="alt">bir kerelik kurulum</div></div>', h, { tur: "kestirme" });
  }
  // ↻: herkes için Supabase'deki köprü fonksiyonu (sunucu/batman-guncelle) GitHub'daki güncellemeyi başlatır.
  // Köprüye ulaşılamazsa eski yol: iPhone'da Kestirme, bilgisayarda GitHub sayfası.
  var guncelleGidiyor = false;
  function guncelleIste() {
    if (bekleniyor()) { bildirim("Güncelleme sürüyor; yeni veri birkaç dakikada kendiliğinden gelir.", 3.5); return; }
    if (guncelleGidiyor) return;
    if (navigator.onLine === false) { bildirim("İnternet yok; güncelleme istenemedi."); return; }
    guncelleGidiyor = true;
    var dugme = $("#guncelle-dugme"); dugme.classList.add("donuyor");
    var iptal = window.AbortController ? new AbortController() : null, sure = setTimeout(function () { if (iptal) iptal.abort(); }, 15000);
    fetch(GUNCELLE_URL, { method: "POST", headers: { "Content-Type": "text/plain" }, body: "{}", cache: "no-store", signal: iptal ? iptal.signal : undefined })
      .then(function (r) { return r.json().catch(function () { return { durum: "hata", mesaj: "HTTP " + r.status }; }); })
      .then(function (j) {
        guncelleGidiyor = false; clearTimeout(sure);
        if (j.durum === "basladi" || j.durum === "suruyor") {
          S.istek = j.durum === "suruyor" && j.baslangic ? Math.min(Date.now(), tarihNesne(j.baslangic).getTime()) : Date.now();
          yazT("istek", S.istek);
          beklemeyiBaslat();
          return;
        }
        dugme.classList.remove("donuyor");
        if (j.durum === "yeni") { yukle().then(function () { bildirim("Veriler " + (j.dk ? j.dk + " dk önce" : "az önce") + " güncellendi, zaten güncel. " + j.bekle + " dk sonra yeniden istenebilir.", 4.5); }); return; }
        if (j.durum === "bekle") { bildirim("Az önce bir güncelleme denendi; " + j.bekle + " dk sonra yeniden dene.", 4); return; }
        eskiGuncelle("Güncelleme sunucusu cevap vermedi" + (j.mesaj ? " (" + j.mesaj + ")" : "") + ".");
      })
      .catch(function () { guncelleGidiyor = false; clearTimeout(sure); dugme.classList.remove("donuyor"); eskiGuncelle("Güncelleme sunucusuna ulaşılamadı."); });
  }
  function eskiGuncelle(neden) {
    if (IOS && oku("kestirme", "0") === "1") { bildirim(neden + " Kestirme ile deneniyor…", 3); kestirmeIle(); return; }
    altAc('<div class="orta"><h2>Şimdi güncelle</h2></div>', '<div class="blok" style="font-size:14.5px">' + esc(neden) + " Biraz sonra ↻ ile yeniden dene.<br><br>Otomatik güncelleme her gün sabah 7, öğlen 1 ve akşam 7 civarı." +
      '<div class="dugmeler">' + dis("https://github.com/" + DEPO + "/actions/workflows/guncelle.yml", "GitHub'da elle başlat ↗", "dugme kucuk") + (IOS ? '<button type="button" class="dugme kucuk" data-kestirme>Kestirme kurulumu</button>' : "") + "</div></div>", { tur: "bilgi" });
  }
  function kestirmeIle() {
    if (!IOS) {
      altAc('<div class="orta"><h2>Şimdi güncelle</h2></div>', '<div class="blok" style="font-size:14.5px">Elle güncelleme iPhone\'daki Kestirme ile yapılır. Bilgisayardan: ' +
        dis("https://github.com/" + DEPO + "/actions/workflows/guncelle.yml", "GitHub › Actions › Güncelle ↗") + " sayfasında <b>Run workflow</b>.<br><br>Otomatik güncelleme her gün sabah 7, öğlen 1 ve akşam 7 civarı.</div>", { tur: "bilgi" });
      return;
    }
    if (oku("kestirme", "0") !== "1") { kestirmeSayfa(); return; }
    S.istek = Date.now(); yazT("istek", S.istek);
    location.href = "shortcuts://run-shortcut?name=" + encodeURIComponent(KESTIRME);
    beklemeyiBaslat();
  }

  // ----- güncelleme bekleme -----
  var bekleZaman = null;
  function bekleniyor() { return S.istek && Date.now() - S.istek < 8 * 60000 && !(D && tarihNesne(D.calisma).getTime() > S.istek - 120000); }
  function beklemeyiBaslat() {
    seritler();
    $("#guncelle-dugme").classList.add("donuyor");
    clearTimeout(bekleZaman);
    (function dongu() {
      if (!S.istek) return;
      if (Date.now() - S.istek > 8 * 60000) {
        S.istek = 0; yazT("istek", "0");
        $("#guncelle-dugme").classList.remove("donuyor");
        seritler();
        $("#seritler").insertAdjacentHTML("beforeend", '<div class="serit uyari"><span>⚠️</span><div class="ic"><b>Güncelleme 8 dakikada gelmedi.</b> Sunucu yoğun olabilir; biraz sonra ↻ ile yeniden dene. ' +
          dis("https://github.com/" + DEPO + "/actions", "Çalışmalara bak ↗") + "</div></div>");
        return;
      }
      getir("veri/durum.json", true).then(function (d) {
        if (tarihNesne(d.calisma).getTime() > S.istek - 120000) {
          S.istek = 0; yazT("istek", "0");
          $("#guncelle-dugme").classList.remove("donuyor");
          yukle().then(function () { bildirim("Güncellendi ✓"); });
          return;
        }
        calisiyorMu();
        bekleZaman = setTimeout(dongu, 12000);
      }).catch(function () { bekleZaman = setTimeout(dongu, 15000); });
    })();
  }
  function calisiyorMu() {
    fetch("https://api.github.com/repos/" + DEPO + "/actions/runs?per_page=1", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      var el = $("#guncelle-durum"), r = j && j.workflow_runs && j.workflow_runs[0];
      if (!el || !r) return;
      var y = { queued: "Sırada bekliyor…", in_progress: "Sunucu siteleri okuyor…", completed: "Bitti, sayfa yayınlanıyor…" }[r.status] || "";
      if (tarihNesne(r.created_at).getTime() > S.istek - 120000) el.textContent = y;
      else el.textContent = "İstek gönderildi, sunucu başlatıyor…";
    }).catch(function () {});
  }

  // ═════════════ SEKMELER, OLAYLAR ═════════════
  function sekmeAc(ad) {
    if (!$('.sayfa[data-sayfa="' + ad + '"]')) ad = "ana";
    S.sekme = ad; yazT("sekme", ad);
    $$(".sayfa").forEach(function (s) { s.hidden = s.dataset.sayfa !== ad; });
    $$("nav.alt-nav [data-sekme]").forEach(function (b) { b.setAttribute("aria-selected", b.dataset.sekme === ad); });
    if (ad === "harita") requestAnimationFrame(function () {
      if (!HR.kur) { if (H) haritaKur(); }
      else boyutUyar();
    });
    if (ad === "kampanya") { kampanyaSayfasi(); kampanyalariGorduk(); }
    if (ad === "arac") aracSayfasi();
  }
  function tipGuncelle() { $$("[data-tip]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.tip === S.tip); }); }
  function ciz() {
    BUGUN = bugunISO();
    ustBilgi(); seritler(); tipGuncelle();
    anaSayfa(); haritaSayfasi(); firmalarSayfasi(); kampanyaRozeti();
    if (S.sekme === "kampanya") kampanyaSayfasi();
    if (S.sekme === "arac") aracSayfasi();
  }
  function konumAl() {
    if (!navigator.geolocation) { bildirim("Bu cihaz konum vermiyor; ilçe seçebilirsin"); return; }
    bildirim("Konum alınıyor…", 8);
    navigator.geolocation.getCurrentPosition(function (p) {
      S.konum = { la: p.coords.latitude, lo: p.coords.longitude, t: Date.now() };
      yazJ("konum", S.konum); S.ref = "konum"; yazT("ref", "konum");
      ciz(); if (HR.kur) haritaIsaretleri();
      bildirim("Konumuna göre hesaplandı");
    }, function (e) {
      bildirim(e.code === 1 ? "Konum izni yok. Ayarlar › Gizlilik › Konum Servisleri › Safari Web Siteleri › İzin Ver" : "Konum alınamadı; ilçe seçebilirsin", 5);
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 120000 });
  }

  document.addEventListener("click", function (e) {
    var t = e.target;
    var el;
    if ((el = t.closest("[data-fav]"))) {
      e.preventDefault(); e.stopPropagation();
      var a = el.dataset.fav, i = S.fav.indexOf(a);
      if (i >= 0) S.fav.splice(i, 1); else S.fav.push(a);
      yazJ("fav", S.fav);
      $$('[data-fav="' + CSS.escape(a) + '"]').forEach(function (b) { b.setAttribute("aria-pressed", i < 0); b.innerHTML = yildizSvg(i < 0); });
      favoriler(); bildirim(i < 0 ? "Favorilere eklendi" : "Favorilerden çıkarıldı");
      return;
    }
    if ((el = t.closest("[data-haritada]"))) { haritadaGoster(+el.dataset.haritada); return; }
    if ((el = t.closest("[data-yol]"))) { e.preventDefault(); yolSor(+el.dataset.yol); return; }
    if ((el = t.closest("[data-yol-app]"))) {
      var hs = haritaBul(el.dataset.yolApp), hk = $("#yol-hatirla");
      if (!hs) return;
      if (hk && hk.checked) { S.harApp = hs.id; yazT("harApp", hs.id); bildirim(hs.ad + " hatırlandı; Aracım'dan değiştirebilirsin", 3.2); }
      yolAc(hs, LOKID[+el.dataset.yolId]);
      return;
    }
    if ((el = t.closest("[data-yol-baska]"))) { yolBekle = false; yolSecici(+el.dataset.yolBaska); return; }
    if ((el = t.closest("[data-musait]"))) { musaitSayfa(el.dataset.musait); return; }
    if ((el = t.closest("[data-lok]")) && !t.closest("a[target]")) { e.preventDefault(); lokSayfa(+el.dataset.lok); return; }
    if ((el = t.closest("[data-firma]")) && !t.closest("a[target]")) { e.preventDefault(); firmaSayfa(el.dataset.firma); return; }
    if ((el = t.closest("[data-gtip]"))) { S.grafikTip = el.dataset.gtip; $$("[data-gtip]").forEach(function (b) { b.setAttribute("aria-pressed", b === el); }); $("#grafik").dataset.tip = S.grafikTip; grafikCiz(); return; }
    if ((el = t.closest("[data-git]"))) { e.preventDefault(); if (el.dataset.kmp) { S.kmp = el.dataset.kmp; yazT("kmp", S.kmp); } altKapat(); sekmeAc(el.dataset.git); window.scrollTo({ top: 0 }); return; }
    if ((el = t.closest("[data-kmp]")) && el.closest("#kmp-icerik, .secici")) { e.preventDefault(); S.kmp = el.dataset.kmp; yazT("kmp", S.kmp); kampanyaSayfasi(); if (S.kmp !== "instagram") window.scrollTo({ top: 0 }); return; }
    if ((el = t.closest("[data-tip]"))) { S.tip = el.dataset.tip; yazT("tip", S.tip); tipGuncelle(); oneriler(); favoriler(); istasyonListe(); firmalarSayfasi(); return; }
    if ((el = t.closest("[data-lf]"))) { S.lf = el.dataset.lf; yazT("lf", S.lf); istasyonListe(); haritaIsaretleri(); return; }
    if ((el = t.closest("[data-ilce]")) && el.classList.contains("cip")) { S.ilce = el.dataset.ilce; yazT("ilce", S.ilce); ilceCipler(); ilceBilgi(); istasyonListe(); if (HR.kur) { haritaIsaretleri(); ilceGorunum(S.ilce); } return; }
    if (t.closest("#ozel-dugme")) { S.ozel = !S.ozel; yazT("ozel", S.ozel ? "1" : "0"); istasyonListe(); haritaIsaretleri(); return; }
    if (t.closest("[data-konum-al]") || t.closest("#konum-al")) { e.preventDefault(); konumAl(); return; }
    if (t.closest("[data-kart-sec]")) { e.preventDefault(); kartSecSayfa(); return; }
    if (t.closest("[data-kart-kaydet]")) {
      kartKaydet(ALT.open && ALT.contains(t) ? "#as-ic" : "#kmp-icerik");
      altKapat(); kartOzet(); if (S.sekme === "kampanya") kampanyaSayfasi(); if (S.sekme === "arac") aracSayfasi();
      return;
    }
    if (t.closest("[data-kestirme]")) { e.preventDefault(); kestirmeSayfa(); return; }
    if (t.closest("[data-kestirme-tamam]")) { yazT("kestirme", "1"); altKapat(); kestirmeIle(); return; }
    if (t.closest("[data-guncelle]") || t.closest("#guncelle-dugme")) { guncelleIste(); return; }
    if ((el = t.closest("[data-kopyala]"))) {
      var deger = el.dataset.kopyala;
      (navigator.clipboard ? navigator.clipboard.writeText(deger) : Promise.reject()).then(function () { bildirim("Kopyalandı"); }, function () { bildirim("Kopyalanamadı; elle seçip kopyala"); });
      return;
    }
    if ((el = t.closest("nav.alt-nav [data-sekme]"))) { sekmeAc(el.dataset.sekme); window.scrollTo({ top: 0 }); return; }
  });
  document.addEventListener("keydown", function (e) {
    var el = e.target.closest && e.target.closest('[role="button"][data-lok]');
    if (el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); lokSayfa(+el.dataset.lok); }
  });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t.id === "ref") { S.ref = t.value; yazT("ref", S.ref); oneriler(); istasyonListe(); if (HR.kur) haritaIsaretleri(); return; }
    if (/^a-/.test(t.id)) { aracKaydet(); aracSayfasi(); oneriler(); firmalarSayfasi(); return; }
    if (t.id === "ay-harita") { S.harApp = t.value; yazT("harApp", S.harApp); ciz(); return; }
    if (t.id === "ay-tema") { S.tema = t.value; yazT("tema", S.tema); temaUygula(); return; }
  });
  function temaUygula() {
    var k = S.tema === "koyu" || (S.tema === "oto" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.tema = k ? "koyu" : "acik";
  }
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function () { if (S.tema === "oto") temaUygula(); });
  window.addEventListener("scroll", function () { $("#ust").classList.toggle("golgeli", window.scrollY > 4); }, { passive: true });
  window.addEventListener("online", function () { seritler(); yukle(); });
  window.addEventListener("offline", seritler);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible" || !V) return;
    if (S.istek) { beklemeyiBaslat(); return; }
    getir("veri/durum.json", true).then(function (d) {
      if (!D || d.calisma !== D.calisma) { yukle().then(function () { bildirim("Yeni veriler geldi"); }); }
      else { ustBilgi(); seritler(); }
    }).catch(function () {});
  });

  // ═════════════ BAŞLAT ═════════════
  function yukle() {
    // indirme hatası ayrı ele alınır; çizimde çıkan bir hata yutulmaz (konsolda görünür)
    return Promise.all([getir("veri/veri.json", true), getir("veri/durum.json", true).catch(function () { return null; })]).then(function (r) {
      V = r[0]; D = r[1];
      hazirla();
      $("#yukleniyor").hidden = true;
      ciz();
      if (!$('.sayfa:not([hidden])')) sekmeAc(S.sekme);
    }, function (e) {
      if (V) { seritler(); return; }
      $("#yukleniyor").innerHTML = "Veriler alınamadı (" + esc(e.message) + ").<br>İnternet bağlantını kontrol edip tekrar dene.<div class=\"dugmeler\" style=\"justify-content:center\"><button type=\"button\" class=\"dugme ana\" onclick=\"location.reload()\">Tekrar dene</button></div>";
    });
  }
  yukle().then(function () {
    getir("veri/harita.json?v=1", false).then(function (h) { H = h; if (S.sekme === "harita") haritaKur(); }).catch(function () { if (S.sekme === "harita") haritaKur(); });
    if (S.istek && bekleniyor()) beklemeyiBaslat();
  });
  window.addEventListener("load", function () {
    if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(function () {});
  });
  // sekme geçişinde harita çizimi henüz yoksa (veri geç geldiyse) çiz
  document.querySelector('nav.alt-nav [data-sekme="harita"]').addEventListener("click", function () { if (!HR.kur && H) requestAnimationFrame(haritaKur); });
})();

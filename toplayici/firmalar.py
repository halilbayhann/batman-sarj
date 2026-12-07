"""Takip edilen şarj firmaları ve her birinin nereden, nasıl okunacağı.

Fiyat kalıplarında:
  {F} = fiyat ya da fiyat aralığı ("9,90" / "12,99₺ / kWh - 16,49₺" / "₺9,50")
  {X} = arada rakam olmayan en çok 120 karakter
Kalıplar, sayfanın görünen metni tek satıra indirildikten sonra aranır (büyük/küçük harf duyarlı).

fiyat_mod:
  "duz"      → sayfa doğrudan indirilir (okunamazsa bir kez de başsız Edge ile denenir)
  "tarayici" → fiyat sayfaya JavaScript ile geliyor; başsız Edge ile açılır
  "araclo"   → firmanın sitesi otomatik okumaya izin vermiyor / açılmıyor; Araclo verisi gösterilir
  "yok"      → fiyat istasyona göre değişiyor, yalnız bağlantı
kampanya:
  mod "duz"/"tarayici" + desen → listedeki ayrıntı bağlantıları (desen = bağlantı adresi kalıbı)
  "suzgec"  → bağlantı yazısında aranacak kelimeler (haber listesinden kampanyaları seçmek için)
  "detay"   → ayrıntı sayfaları indirilip başlık/özet/tarih okunur
  "cumle"   → ayrı kampanya sayfası yok; fiyat sayfasında "kampanya" geçen cümleler alınır
  "yok_ifadesi" → sayfada bu yazıyorsa "şu an kampanya yok" denir
  "tekil"   → tek bir sayfa (ör. "avantajlı istasyonlar") kampanya olarak gösterilir
epdk: EPDK istasyon listesindeki "marka" yazılışları (Batman istasyonlarını firmaya bağlamak için;
      büyük/küçük harf, Türkçe harf ve boşluk fark etmez)
json_metin: True → fiyat sayfanın içine gömülü JSON'daki "text" alanlarından okunur (görünen metin boş geliyorsa)
"""

FIRMALAR = [
    {
        "id": "zes", "ad": "ZES", "araclo": "ZES", "epdk": ["zes"],
        "fiyat_url": "https://zes.net/tr/fiyatlandirma", "fiyat_mod": "duz",
        "ac": r"Fiyatlandırma\s+AC\s+{F}", "dc": r"DC-2\s+{F}",
        "not": "DC-1 (orta güç) alt, DC-2 (yüksek güç) üst fiyattır. Fiyatlar lokasyona göre değişebilir.",
        "kampanya": {"url": "https://zes.net/tr/kampanyalar", "mod": "tarayici",
                     "desen": r"zes\.net/tr/kampanyalar/[a-z0-9-]+$", "detay": True},
    },
    {
        "id": "trugo", "ad": "Trugo", "araclo": "Trugo", "epdk": ["trugo"],
        "fiyat_url": "https://www.trugo.com.tr/price", "fiyat_mod": "duz",
        "ac": r"AC cihazlar için 1 kWh ücreti\s*{F}", "dc": r"DC cihazlar için 1 kWh ücreti\s*{F}",
        "not": "Togg'un şarj ağı. Fiyatlar lokasyona göre belirtilen aralıkta değişebilir.",
        "kampanya": {"url": "https://www.trugo.com.tr/", "mod": "duz", "desen": r"/news/",
                     "suzgec": r"indirim|kampanya|%|fırsat|avantaj|hediye", "detay": True},
    },
    {
        "id": "voltrun", "ad": "Voltrun", "araclo": "Voltrun", "epdk": ["voltrun"],
        "fiyat_url": "https://voltrun.com/", "fiyat_mod": "araclo",
        "not": "Voltrun'un sitesi otomatik okumayı güvenlik kontrolüyle engelliyor; fiyat Araclo'dan gösterilir.",
    },
    {
        "id": "wat", "ad": "WAT Mobilite", "araclo": "WAT Mobilite", "epdk": ["wat mobilite"],
        "fiyat_url": "https://www.watmobilite.com/cozumler/kamusal-alanlar", "fiyat_mod": "duz",
        "ac": r"AC:\s*{F}", "dc": r"DC:\s*{F}",
        "not": "Koç Grubu. Lokasyonlardaki birim fiyat aralık içinde değişebilir.",
        "kampanya": {"url": "https://www.watmobilite.com/kampanyalar.html", "mod": "duz",
                     "desen": r"watmobilite\.com/kampanyalar/[a-z0-9-]+$", "detay": True},
    },
    {
        "id": "esarj", "ad": "Eşarj", "araclo": "Esarj", "epdk": ["eşarj"],
        "fiyat_url": "https://esarj.com/fiyatlandirma", "fiyat_mod": "tarayici",
        "ac": r"AC\s+Tüm lokasyonlar\s+{F}", "dc": r"TL/kWh\s+DC\b{X}{F}\s*TL/kWh",
        "not": "Enerjisa. DC fiyatı seçili istasyonlarda AC fiyatına kadar iniyor.",
        "kampanya": {"url": "https://esarj.com/fiyatlandirma", "mod": "yalniz_baglanti"},
    },
    {
        "id": "otopriz", "ad": "Otopriz", "araclo": "Otopriz", "epdk": ["otopriz"],
        "fiyat_url": "https://otopriz.com.tr/uyelik-ve-tarifeler", "fiyat_mod": "duz",
        "ac": r"AC Type 2 Soketler{X}{F}", "dc": r"DC CCS Soketler{X}{F}",
        "not": "Alt fiyatlar üyelik/indirimli istasyonlar içindir.",
        "kampanya": {"url": "https://otopriz.com.tr/kampanyalar", "mod": "duz",
                     "desen": r"/kampanyalar/[a-z0-9-]+/kampanya-detay", "detay": True},
    },
    {
        "id": "oncharge", "ad": "Oncharge", "araclo": "Oncharge", "epdk": ["oncharge"],
        "fiyat_url": "https://www.oncharge.com.tr/", "fiyat_mod": "duz",
        "ac": r"AC şarj\s+{F}", "dc": r"DC hızlı şarj\s+{F}",
        "not": "Kalyon Grubu.",
        "kampanya": {"url": "https://www.oncharge.com.tr/kampanyalar", "mod": "duz",
                     "yok_ifadesi": "süren bir kampanyamız yok"},
    },
    {
        "id": "astor", "ad": "Astor Şarj", "araclo": "Astor Sarj", "epdk": ["astor"],
        "fiyat_url": "https://astorsarj.com.tr/", "fiyat_mod": "tarayici",
        "ac": r"₺\s*(\d{1,2}[,.]\d{2})\s*AC\s*/\s*kWh", "dc": r"₺\s*(\d{1,2}[,.]\d{2})\s*DC\s*/\s*kWh",
        "not": "İşgaliye bedeli şu an 0 TL. İndirimli lokasyonlar sitedeki haritada.",
    },
    {
        "id": "beefull", "ad": "Beefull", "araclo": "Beefull", "epdk": ["beefull"],
        "fiyat_url": "https://beefull.com/tarifeler/elektrikli-arac-tarifesi/", "fiyat_mod": "duz",
        "ac": r"AC SOKET TARİFESİ{X}{F}", "dc": r"DC SOKET TARİFESİ{X}{F}",
        "not": "",
        "kampanya": {"url": "https://beefull.com/kampanyalar/", "mod": "duz",
                     "desen": r"beefull\.com/kampanyalar/[a-z0-9-]+/?$", "detay": True},
    },
    {
        "id": "ovolt", "ad": "Ovolt (Sharz)", "araclo": "Ovolt", "epdk": ["ovolt", "sharz"],
        "fiyat_url": "https://ovolt.com.tr/", "fiyat_mod": "duz",
        "ac": r"AC Tarife\s+{F}", "dc": r"DC Tarife\s+{F}",
        "not": "Sharz.net istasyonları Ovolt çatısına geçti.",
        "kampanya": {"tekil": "https://ovolt.com.tr/avantajli-tarifeler"},
    },
    {
        "id": "voltgo", "ad": "Voltgo", "araclo": None, "epdk": ["voltgo"],
        "fiyat_url": "https://voltgo.com.tr/tarife", "fiyat_mod": "duz",
        "ac": r"Soketler\s+AC\s+{F}", "dc": r"Soketler\s+DC\s+{F}",
        "not": "",
        "kampanya": {"url": "https://voltgo.com.tr/kampanyalar", "mod": "duz",
                     "desen": r"voltgo\.com\.tr/kampanyalar/[a-z0-9-]+$", "detay": True},
    },
    {
        "id": "enyakit", "ad": "En Yakıt", "araclo": "Enyakit", "epdk": ["en yakıt"],
        "fiyat_url": "https://www.enyakit.com.tr/ucretlendirme", "fiyat_mod": "duz",
        "ac": None, "dc": r"DC hızlı şarj{X}{F}",
        "not": "Ağın tamamı DC hızlı şarj; AC soket yok.",
        "kampanya": {"cumle": True},
    },
    {
        "id": "aksa", "ad": "Aksa Şarj", "araclo": "Aksa Sarj", "epdk": ["aksa şarj"],
        "fiyat_url": "https://www.aksasarj.com/", "fiyat_mod": "araclo",
        "not": "Sitesi buradan açılmadı; fiyat Araclo'dan gösterilir.",
    },
    {
        "id": "tesla", "ad": "Tesla Supercharger", "araclo": None, "epdk": ["tesla"],
        "fiyat_url": "https://www.tesla.com/tr_tr/supercharger", "fiyat_mod": "yok",
        "not": "Fiyat istasyona ve saate göre değişir; Tesla uygulamasında görünür. "
               "Tesla olmayan araçlar da uygulamadan şarj edebilir (genelde daha yüksek fiyatla).",
    },
    # ── Batman'da istasyonu olan bölgesel / küçük firmalar ──
    {
        "id": "checkpoint", "ad": "Checkpoint", "araclo": None, "epdk": ["checkpoint"],
        "fiyat_url": "https://checkpoint.com.tr/fiyatlandirma", "fiyat_mod": "duz",
        "ac": r"AC Şarj\s+[\d–-]+\s*kW\s+{F}", "dc": r"DC Hızlı Şarj\s+[\d–-]+\s*kW\s+{F}",
        "not": "KDV dahil, üyelik ya da abonelik yok. Ağın çoğu DC hızlı şarj.",
    },
    {
        "id": "promaster", "ad": "Promaster Şarj", "araclo": None, "epdk": ["promaster"],
        "fiyat_url": "https://promastersarj.com/", "fiyat_mod": "duz",
        "ac": r"AC TARİFE\s+AC Şarj\s+{F}", "dc": r"DC TARİFE\s+DC Hızlı Şarj\s+{F}",
        "not": "",
    },
    {
        "id": "turuncu", "ad": "Turuncu Şarj", "araclo": None, "epdk": ["turuncu mühendislik", "turuncu şarj"],
        "fiyat_url": "https://www.turuncusarj.com/tarife", "fiyat_mod": "duz",
        "ac": r"AC ŞARJ TARİFELERİ.{0,80}?Tarife:\s*\S+\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*₺/KWh",
        "dc": r"DC ŞARJ TARİFELERİ.{0,80}?Tarife:\s*\S+\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*₺/KWh"
              r"(?:.{0,60}?Tarife:\s*\S+\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*₺/KWh)?",
        "not": "Turuncu Mühendislik'in ağı.",
    },
    {
        "id": "sarjmatik", "ad": "Şarjmatik", "araclo": None, "epdk": ["şarjmatik"],
        "fiyat_url": "https://sarjmatik.com.tr/ChargingPrices/", "fiyat_mod": "duz",
        "ac": r"AC 22 kW Soketler\s*{F}", "dc": r"DC [\d-]+ kW Soketler\s*{F}",
        "not": "SmartŞarj uygulaması.",
    },
    {
        "id": "tuvturk", "ad": "TÜVTÜRK", "araclo": None, "epdk": ["tüvturk", "tüvtürk"],
        "fiyat_url": "https://www.tuvturk.com.tr/hizmetlerimiz/muayene-hizmetleri/elektrikli-sarj-uniteleri-tarife-fiyatlari",
        "fiyat_mod": "duz", "json_metin": True,
        "ac": r"AC Soketler\s*{F}", "dc": r"DC Soketler\s*{F}",
        "not": "Araç muayene istasyonlarındaki şarj üniteleri.",
    },
    {
        "id": "asplus", "ad": "AS Plus Şarj", "araclo": None, "epdk": ["asplus", "as plus"],
        "fiyat_url": "https://asplussarj.com/fiyatlar", "fiyat_mod": "duz",
        "ac": r"AC Tip 22 KW Soket\s*-?\s*{F}", "dc": r"DC Tip 120 KW Soket\s*-?\s*{F}",
        "not": "",
    },
    {
        "id": "otojet", "ad": "Otojet", "araclo": "Oto-Jet", "epdk": ["otojet", "oto-jet"],
        "fiyat_url": "https://otojet.com.tr/", "fiyat_mod": "araclo",
        "not": "Sitesinin güvenlik sertifikası hatalı olduğu için fiyat Araclo'dan gösterilir.",
    },
    {
        "id": "fastgo", "ad": "Fast-Go", "araclo": None, "epdk": ["fast-go", "fastgo"],
        "fiyat_url": "https://apps.apple.com/tr/app/fast-go/id6743792892", "fiyat_mod": "yok",
        "not": "İnternet sitesi yok; fiyat yalnız Fast-Go uygulamasında görünüyor.",
    },
]


def _katla(s):
    s = (s or "").replace("I", "ı").replace("İ", "i").lower()
    for a, b in zip("çğıöşüâî", "cgiosuai"):
        s = s.replace(a, b)
    return "".join(ch for ch in s if ch.isalnum())


_EPDK = {_katla(ad): f["id"] for f in FIRMALAR for ad in f.get("epdk", [])}


def epdk_firma(marka):
    """EPDK listesindeki marka yazılışından firma kimliği (bilinmiyorsa None)."""
    return _EPDK.get(_katla(marka))

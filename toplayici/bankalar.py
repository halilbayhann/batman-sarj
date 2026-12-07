"""Bankaların elektrikli araç / şarj kampanyaları.

Her banka için bir ya da birkaç kaynak taranır:
  liste   : kampanya liste sayfası (düz indirme) — bağlantı adresi/yazısında şarj, elektrikli araç, Togg ya da
            bir şarj firmasının adı geçenler seçilir
  sitemap : sitenin site haritası (arama motorları için yayımlanan tüm sayfalar listesi) — liste sayfası
            JavaScript ile yüklense de kampanya adresleri buradan bulunur
  sayfali : numaralı liste sayfaları (…/sayfa/1, /sayfa/2 …)
Seçilen adayların ayrıntı sayfasından başlık-özet-tarih okunur (okuyucu.kampanya_detay).
Hiçbir kaynağı otomatik okunamayan bankalar "okunamaz" işaretlenir → sayfada bağlantı verilir.
(Şarj firmalarının kendi kampanyalarından banka adı geçenler guncelle.py'de eklenir.)
"""
import datetime as dt
import html as H
import re
import time
from concurrent.futures import ThreadPoolExecutor

import indirim as IN
import okuyucu as O

# grup: bankanın adı (sayfada kutu başlığı) · kart: kredi kartı markası
BANKALAR = [
    # maximum.com.tr/kampanyalar 16 MB ve 20–70 sn sürüyor → yalnız site haritaları
    {"grup": "İş Bankası", "kart": "Maximum", "url": "https://www.maximum.com.tr/kampanyalar",
     "sitemap": ["https://www.maximum.com.tr/sitemap.xml", "https://www.isbank.com.tr/sitemap/sitemap.xml"]},
    {"grup": "Ziraat Bankası", "kart": "Bankkart", "url": "https://www.bankkart.com.tr/kampanyalar",
     "liste": ["https://www.bankkart.com.tr/kampanyalar"],
     "sitemap": ["https://www.bankkart.com.tr/_sitemaps/sitemap.xml", "https://www.ziraatbank.com.tr/sitemap.xml"]},
    {"grup": "Garanti BBVA", "kart": "Bonus", "url": "https://www.bonus.com.tr/kampanyalar",
     "liste": ["https://www.bonus.com.tr/kampanyalar"],
     "sitemap": ["https://www.garantibbva.com.tr/sitemap/sitemap.xml"]},
    {"grup": "Kuveyt Türk", "kart": "Sağlam Kart", "url": "https://www.kuveytturk.com.tr/kampanyalar",
     "liste": ["https://www.kuveytturk.com.tr/kampanyalar"],
     "sitemap": ["https://www.kuveytturk.com.tr/sitemap.xml"]},
    {"grup": "QNB", "kart": "CardFinans", "url": "https://www.qnbcard.com.tr/kampanyalar",
     "liste": ["https://www.qnbcard.com.tr/kampanyalar"],
     "sitemap": ["https://www.qnbcard.com.tr/_sitemaps/sitemap.xml"]},
    {"grup": "VakıfBank", "kart": "Vakıfkart", "url": "https://www.vakifkart.com.tr/kampanyalar",
     "sayfali": ["https://www.vakifkart.com.tr/kampanyalar/sayfa/{n}"]},
    {"grup": "Akbank", "kart": "Axess", "url": "https://www.axess.com.tr/kampanyalar",
     "liste": ["https://www.axess.com.tr/kampanyalar", "https://www.akbank.com/kampanyalar"],
     "sitemap": ["https://www.akbank.com/siteassets/data/sitemap.xml"]},
    {"grup": "Yapı Kredi", "kart": "World", "url": "https://www.worldcard.com.tr/kampanyalar", "okunamaz": True,
     "sitemap": ["https://www.yapikredi.com.tr/sitemaps.xml"]},
    {"grup": "Halkbank", "kart": "Paraf", "url": "https://www.paraf.com.tr/tr/kampanyalar.html", "okunamaz": True,
     "sitemap": ["https://www.halkbank.com.tr/tr.sitemap.xml"]},
    {"grup": "DenizBank", "kart": "DenizBank Bonus", "url": "https://www.denizkartim.com/kampanyalar", "okunamaz": True},
    {"grup": "Enpara", "kart": "", "url": "https://www.enpara.com/kampanyalar", "liste": ["https://www.enpara.com/kampanyalar"]},
    {"grup": "Albaraka", "kart": "", "url": "https://www.albaraka.com.tr/tr/kampanyalar",
     "liste": ["https://www.albaraka.com.tr/tr/kampanyalar"]},
    {"grup": "Türkiye Finans", "kart": "", "url": "https://www.turkiyefinans.com.tr/tr-tr/kampanyalar",
     "liste": ["https://www.turkiyefinans.com.tr/tr-tr/kampanyalar"]},
    {"grup": "Fibabanka", "kart": "", "url": "https://www.fibabanka.com.tr/kampanyalar",
     "liste": ["https://www.fibabanka.com.tr/kampanyalar"]},
    {"grup": "Odeabank", "kart": "", "url": "https://www.odeabank.com.tr/kampanyalar",
     "liste": ["https://www.odeabank.com.tr/kampanyalar"]},
]

# Elektrikli araç kredisi ürün sayfaları (site haritasında adı EV geçmeyenler)
KREDI_SAYFALARI = [
    {"grup": "Garanti BBVA", "url": "https://www.garantibbva.com.tr/krediler/elektrikli-hibrit-tasit-kredisi"},
    {"grup": "Akbank", "url": "https://www.akbank.com/krediler/tasit-kredileri/togg-dijital-tasit-kredisi"},
]

_MARKALAR = (r"\bzes\b|trugo|eşarj|esarj|voltrun|ovolt|sharz|voltgo|oncharge|beefull|\bastor\b|astor[ -]?şarj|zeplin|otopriz"
             r"|wat[ -]mobilite|recharge|checkpoint|promaster|şarjmatik|sarjmatik|fast-?go(?![a-zçğıöşü])|otojet"
             r"|aksa[ -]?şarj|mypower|en ?yakıt|enyakit|tesla|togg")
EV_RE = re.compile(r"şarj|sarj|elektrikli[ -]ara[cç]|hibrit|\bvolt\b|" + _MARKALAR, re.I)
EV_DIS = re.compile(r"şarj cihaz|sarj-cihaz|powerbank|telefon|galaxy|iphone|samsung|kablosuz|şarj aleti|kulaklık"
                    r"|kasko|sigorta|kurulum|is-ticari|\beft\b|servis[ -]plan", re.I)
KREDI_RE = re.compile(r"kredi|finansman", re.I)
CEKILIS_RE = re.compile(r"çekiliş|cekilis", re.I)
ARSIV_RE = re.compile(r"arsiv|archive|gecmis-kampanya|pastcampaign", re.I)
AYLAR = ["ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik"]
SLUG_AY_RE = re.compile(r"(" + "|".join(AYLAR) + r")-?(20\d\d)")
DETAY_SINIRI = 10         # bir bankada en çok kaç güncel aday açılır
ARSIV_SINIRI = 2          # arşivden (bitmiş) en çok kaç kampanya gösterilir
SAYFA_SINIRI = 15         # numaralı listede en çok kaç sayfa

BANKA_ADI_RE = re.compile(
    r"\b(Bonus|Maximum|Maximiles|World ?Card|Worldcard|World|Axess|Wings|Paraf|Bankkart|CardFinans|QNB|Garanti(?: BBVA)?"
    r"|Akbank|Yapı Kredi|İş Bankası|İşCep|Ziraat|Halkbank|VakıfBank|Vakıfbank|Vakıfkart|DenizBank|Denizbank|TEB|ING"
    r"|Enpara|Papara|Kuveyt Türk|Albaraka|Fibabanka|Odeabank|Şekerbank|Vodafone Pay|Tosla|Troy|Mastercard|Visa"
    r"|kredi kart[ıi])\b")
# kart/marka adı → banka (sayfada aynı kutuda toplanır); listede olmayanlar kendi adıyla kalır (Vodafone Pay …)
_GRUP = {"bonus": "Garanti BBVA", "garanti": "Garanti BBVA", "garanti bbva": "Garanti BBVA", "maximum": "İş Bankası",
         "maximiles": "İş Bankası", "işcep": "İş Bankası", "iş bankası": "İş Bankası", "world": "Yapı Kredi",
         "worldcard": "Yapı Kredi", "world card": "Yapı Kredi", "yapı kredi": "Yapı Kredi", "axess": "Akbank",
         "wings": "Akbank", "akbank": "Akbank", "paraf": "Halkbank", "halkbank": "Halkbank", "bankkart": "Ziraat Bankası",
         "ziraat": "Ziraat Bankası", "cardfinans": "QNB", "qnb": "QNB", "vakıfkart": "VakıfBank", "vakıfbank": "VakıfBank",
         "denizbank": "DenizBank", "kuveyt türk": "Kuveyt Türk", "enpara": "Enpara", "albaraka": "Albaraka",
         "fibabanka": "Fibabanka", "odeabank": "Odeabank"}

HABER_SORGULARI = [
    '(Bonus OR Maximum OR World OR Axess OR Paraf OR Bankkart OR QNB OR Garanti OR Akbank OR "Yapı Kredi" '
    'OR "İş Bankası" OR Ziraat OR Halkbank OR VakıfBank OR "kredi kartı") şarj kampanya',
    'banka "elektrikli araç" (kredi OR kampanya OR indirim)',
]


def grup_bul(ad):
    """Kart/banka adından bankanın adı ("Bonus" → "Garanti BBVA"); bilinmiyorsa adın kendisi."""
    a = (ad or "").strip()
    return _GRUP.get(O.tr_kucuk(a), a)


def _haber_kosulu(k):
    if O.HABER_DIS.search(k) or re.search(r"ispanya|fransa|italya|japonya|kore'de|hindistan", k):
        return False
    return (re.search(r"şarj|elektrikli|togg", k) and re.search(r"banka|kart|kredi|bonus|maximum|world|axess|paraf|"
                                                              r"bankkart|qnb|garanti|akbank|ziraat|halkbank|vakıf", k)
            and re.search(r"kampanya|indirim|puan|faiz|kredi|fırsat|hediye|bonus", k))


def tur_bul(yazi):
    if CEKILIS_RE.search(yazi):
        return "cekilis"
    if KREDI_RE.search(yazi) and not re.search(r"kredi[ -]kart", yazi, re.I):
        return "kredi"
    return "kart"


def _liste_sayfasina_dondu(liste_url):
    kok = liste_url.rstrip("/").lower()
    return lambda son: son.rstrip("/").lower() in (kok, kok.rsplit("/", 1)[0] + "/kampanyalar") \
        or son.rstrip("/").lower().endswith("/kampanyalar")


def _duzelt(u):
    """Site haritalarındaki ':443' ve http:// yazımlarını tek biçime getirir."""
    u = H.unescape(u.strip()).replace(":443/", "/")
    return "https://" + u[7:] if u.startswith("http://") else u


def ev_adresi(u):
    """Adresi (slug) şarj/elektrikli araç kampanyası ya da kredisi gibi görünüyor mu?"""
    return bool(EV_RE.search(u) and not EV_DIS.search(u) and re.search(r"kampanya|campaign|firsat|fırsat|kredi", u, re.I))


def slug_ay(u):
    """Adresteki ay-yıl ("…-kasim-2026") → (2026, 11) ya da None."""
    m = SLUG_AY_RE.search(u.lower())
    return (int(m.group(2)), AYLAR.index(m.group(1)) + 1) if m else None


def aday_sirala(adaylar, bugun):
    """Aday adresleri güncel olma ihtimaline göre sıralar; adresindeki ay geçmişte kalanları ve arşivdekileri ayırır.
    adaylar: [(adres, yazı, listede_mi)] → (güncel adaylar, arşiv adayları)"""
    simdi = (bugun.year, bugun.month)
    guncel, arsiv = [], []
    for u, yazi, listede in adaylar:
        if ARSIV_RE.search(u):
            arsiv.append((u, yazi))
            continue
        ay = slug_ay(u)
        if ay and ay < simdi:              # "…-ekim-2026": geçmiş ayın kampanyası, açmaya gerek yok
            continue
        no = re.search(r"(\d{4,})/?$", u)
        guncel.append(((0 if ay == simdi or listede else 1, -(int(no.group(1)) if no else 0)), u, yazi))
    guncel.sort(key=lambda x: x[0])
    arsiv.sort(key=lambda x: -(int(re.search(r"(\d{4,})/?$", x[0]).group(1)) if re.search(r"(\d{4,})/?$", x[0]) else 0))
    return [(u, y) for _, u, y in guncel], arsiv


class Sure:
    """Tarama için toplam süre sınırı: süre dolunca yeni istek başlatılmaz; her isteğin bekleme süresi kalan süreyle sınırlı."""
    def __init__(self, sn):
        self.bitis = time.time() + sn

    def kalan(self):
        return self.bitis - time.time()

    def bitti(self):
        return self.kalan() <= 0

    def zaman(self, en_cok=25):
        if self.bitti():
            raise TimeoutError("tarama süresi doldu")
        return max(5, min(en_cok, self.kalan()))


SINIRSIZ = Sure(10 ** 9)


def _sitemap_adresleri(url, sure=SINIRSIZ, derinlik=0):
    """Site haritası (ya da harita dizini) → içindeki tüm sayfa adresleri."""
    _, x = O.indir(url, timeout=sure.zaman(30), en_cok=40_000_000)
    locs = [_duzelt(l) for l in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", x)]
    if "<sitemapindex" in x and derinlik < 2:
        alt = sorted(locs, key=lambda l: 0 if re.search(r"kampanya|campaign|kredi", l, re.I) else 1)[:12]
        out = []
        for a in alt:
            try:
                out += _sitemap_adresleri(a, sure, derinlik + 1)
            except Exception:
                pass
        return out
    return locs


def _liste_adaylari(url, sure=SINIRSIZ):
    son, html = O.indir(url, timeout=sure.zaman(30))
    out = []
    for href, yazi in O.baglantilar(html, son):
        href = href.split("#")[0].strip()
        if not href.startswith("http") or href.rstrip("/") == son.rstrip("/"):
            continue
        hedef = f"{href} {yazi}"
        if EV_RE.search(hedef) and not EV_DIS.search(hedef) and re.search(r"kampanya|kredi|firsat|fırsat", href, re.I):
            out.append((href, yazi))
    return out


def _sayfali_adaylar(sablon, sure=SINIRSIZ):
    """Numaralı liste: ilk sayfadan son sayfa numarası okunur, diğer sayfalar paralel indirilir."""
    def sayfa(n):
        son, html = O.indir(sablon.format(n=n), timeout=sure.zaman(25))
        return O.baglantilar(html, son)

    ilk = sayfa(1)
    kok = sablon.split("{n}")[0]
    nolar = [int(m.group(1)) for h, _ in ilk for m in [re.match(re.escape(kok) + r"(\d+)", h)] if m]
    son_no = min(max(nolar, default=1), SAYFA_SINIRI)
    hepsi = list(ilk)
    if son_no > 1:
        with ThreadPoolExecutor(4) as ex:
            for b in ex.map(lambda n: _guvenli(sayfa, n), range(2, son_no + 1)):
                hepsi += b or []
    out, gorulen = [], set()
    for href, yazi in hepsi:
        if href in gorulen or "/sayfa/" in href:
            continue
        gorulen.add(href)
        hedef = f"{href} {yazi}"
        if EV_RE.search(hedef) and not EV_DIS.search(hedef) and re.search(r"kampanya", href, re.I):
            out.append((href, yazi))
    return out


def _guvenli(f, *a):
    try:
        return f(*a)
    except Exception:
        return None


def banka_tara(b, bugun, sure=SINIRSIZ):
    """Bir bankanın tüm kaynaklarından EV kampanyaları → (kampanyalar, okunan_kaynak_sayısı, hatalar)."""
    adaylar, gorulen, hatalar, okunan = [], set(), [], 0

    def ekle(u, yazi, listede):
        u = _duzelt(u.split("#")[0])
        anahtar = u.split("?")[0].rstrip("/").lower()          # aynı sayfanın ?utm=…, sondaki / farkları
        if anahtar not in gorulen:
            gorulen.add(anahtar)
            adaylar.append((u, yazi, listede))

    for url in b.get("liste", []):
        try:
            for href, yazi in _liste_adaylari(url, sure):
                ekle(href, yazi, True)
            okunan += 1
        except Exception as e:
            hatalar.append(f"{url}: {type(e).__name__}: {e}"[:140])
    for url in b.get("sitemap", []):
        try:
            for u in _sitemap_adresleri(url, sure):
                if ev_adresi(u):
                    ekle(u, "", False)
            okunan += 1
        except Exception as e:
            hatalar.append(f"{url}: {type(e).__name__}: {e}"[:140])
    for sablon in b.get("sayfali", []):
        try:
            for href, yazi in _sayfali_adaylar(sablon, sure):
                ekle(href, yazi, True)
            okunan += 1
        except Exception as e:
            hatalar.append(f"{sablon}: {type(e).__name__}: {e}"[:140])

    guncel, arsiv = aday_sirala(adaylar, bugun)
    secilen = [(u, y, False) for u, y in guncel[:DETAY_SINIRI]] + [(u, y, True) for u, y in arsiv[:ARSIV_SINIRI]]
    atla = _liste_sayfasina_dondu(b["url"])

    def ayrinti(a):
        href, yazi, arsivde = a
        try:
            s2, h2 = O.indir(href, timeout=sure.zaman(25), en_cok=3_000_000, atla=atla)
        except Exception:
            return None
        if not h2:                       # kampanya kalkmış, liste sayfasına yönlendirdi
            return None
        d = O.kampanya_detay(href, bugun, onceden=(s2, h2))
        baslik = d["baslik"] if d["baslik"] and len(d["baslik"]) >= 8 else O.baslik_temizle(yazi)
        parca = re.split(r"\s+\|\s+", baslik)
        if len(parca) > 1 and len(parca[0]) >= 15:                # "… 750 TL Jest Lira | Akaryakıt" → kategori adı atılır
            baslik = parca[0]
        # Kalkmış kampanyada bazı bankalar aynı adreste kategori listesini gösteriyor (başlık "Akaryakıt") →
        # başlık/özette şarj-EV geçmiyorsa sayfa artık o kampanya değildir
        if not EV_RE.search(f"{baslik} {d['ozet']}") or EV_DIS.search(baslik):
            return None
        tur = tur_bul(f"{baslik} {href}")
        bas, bit, bitti = (None, None, False) if tur == "kredi" else (d["bas"], d["bit"], bool(d["bitti"] or arsivde))
        k = {"banka": b["grup"] + (f" · {b['kart']}" if b.get("kart") else ""), "grup": b["grup"],
             "baslik": baslik[:160], "ozet": d["ozet"], "link": href, "bas": bas, "bit": bit,
             "bitti": bitti, "tur": tur, "kaynak": "banka"}
        if tur == "kart" and not bitti:
            try:                                 # indirim koşulları (oran, tavan, geçerli firmalar…)
                ind = IN.banka_kosullari(baslik, d["govde"], h2, s2, timeout=sure.zaman(20))
                if ind:
                    k["indirim"] = ind
            except Exception:
                pass
        return k

    with ThreadPoolExecutor(4) as ex:
        out = [x for x in ex.map(ayrinti, secilen) if x]
    return out, okunan, hatalar


def kredi_sayfasi(k, bugun, sure=SINIRSIZ):
    s, h = O.indir(k["url"], timeout=sure.zaman(20), en_cok=3_000_000)
    if s.rstrip("/").lower() != k["url"].rstrip("/").lower() and not EV_RE.search(s):
        return None
    d = O.kampanya_detay(k["url"], bugun, onceden=(s, h))
    if not EV_RE.search(f"{d['baslik']} {d['ozet']}"):
        return None
    # kredi bir ürün: sayfadaki eski tarihler (yayın tarihi vb.) kampanya süresi değildir
    return {"banka": k["grup"], "grup": k["grup"], "baslik": d["baslik"], "ozet": d["ozet"], "link": k["url"],
            "bas": None, "bit": None, "bitti": False, "tur": "kredi", "kaynak": "banka"}


def _anahtar(s):
    return re.sub(r"\W+", "", O.tr_kucuk(s or ""))[:70]


def tekillestir(kampanyalar):
    """Aynı kampanya birden çok kaynakta (maximum.com.tr ve isbank.com.tr, aynı başlıklı aylık sayfalar) → bir kez;
    önce bitmemiş ve bitişi en geç olan tutulur."""
    sirali = sorted(kampanyalar, key=lambda k: (bool(k.get("bitti")), -(int(k["bit"].replace("-", "")) if k.get("bit") else 0)))
    tekil, gorulen = [], set()
    for k in sirali:
        a = (k.get("grup"), _anahtar(k["baslik"]))
        if a in gorulen or k["link"] in gorulen:
            continue
        gorulen.update({a, k["link"]})
        tekil.append(k)
    return tekil


TARAMA_SURESI = 90       # saniye: bankaların hepsi için toplam; sonra yeni istek başlatılmaz


def topla(bugun, sure_sn=TARAMA_SURESI):
    """{'kampanyalar': [...], 'taranan': [{grup, kart, url, okunamaz, bulunan, hata}], 'haberler': [...]}"""
    if isinstance(bugun, str):
        bugun = dt.date.fromisoformat(bugun)
    sure = Sure(sure_sn)
    taranan, kampanyalar = [], []
    with ThreadPoolExecutor(8) as ex:
        isler = [(b, ex.submit(banka_tara, b, bugun, sure)) for b in BANKALAR]
        kredi_isleri = [ex.submit(kredi_sayfasi, k, bugun, sure) for k in KREDI_SAYFALARI]
        haber_isi = ex.submit(O.haberleri_oku, 45, 12, HABER_SORGULARI, _haber_kosulu)
        for b, f in isler:
            kayit = {"grup": b["grup"], "kart": b.get("kart", ""), "url": b["url"], "okunamaz": bool(b.get("okunamaz")),
                     "bulunan": 0, "hata": None}
            try:
                bulunan, okunan, hatalar = f.result(timeout=sure_sn + 40)
                kampanyalar += bulunan
                kayit["bulunan"] = sum(1 for k in bulunan if not k["bitti"] and k["tur"] != "kredi")
                if hatalar and not okunan:
                    kayit["hata"] = hatalar[0]
            except Exception as e:
                kayit["hata"] = f"{type(e).__name__}: {e}"[:140]
            taranan.append(kayit)
        for f in kredi_isleri:
            try:
                k = f.result(timeout=60)
                if k:
                    kampanyalar.append(k)
            except Exception:
                pass
        try:
            haberler = haber_isi.result(timeout=60)
        except Exception:
            haberler = []
    return {"kampanyalar": tekillestir(kampanyalar), "taranan": taranan, "haberler": haberler}


def firma_kampanyasindan(firma_ad, k):
    """Şarj firmasının kampanyasında banka/kart adı geçiyorsa banka kampanyası kaydı döndürür."""
    yazi = f"{k.get('baslik', '')} {k.get('ozet', '')}"
    m = BANKA_ADI_RE.search(yazi)
    if not m:
        return None
    banka = m.group(1)
    if banka.lower().startswith("kredi kart"):
        banka = "Kredi kartı"
    out = {"banka": f"{banka} × {firma_ad}", "grup": grup_bul(banka), "baslik": k.get("baslik", ""),
           "ozet": k.get("ozet", ""), "link": k.get("link"), "bas": k.get("bas"), "bit": k.get("bit"),
           "bitti": k.get("bitti", False), "tur": tur_bul(yazi), "kaynak": "firma"}
    if k.get("_banka_ind"):
        # şarj firmasının sitesindeki kart kampanyası yalnız o firmada geçer
        out["indirim"] = dict(k["_banka_ind"], kapsam="liste", firmalar=[k["firmaId"]] if k.get("firmaId") else [],
                              liste_kaynak="firma")
    return out

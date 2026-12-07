"""Sayfa indirme, metin çıkarma, fiyat/tarih/kampanya ayrıştırma yardımcıları (yalnız standart kütüphane)."""
import calendar, datetime as dt, gzip, html as H, json, re, ssl, urllib.request, zlib
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, quote

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 Edg/131.0")
_ctx = ssl.create_default_context()


# ───────────────────────── indirme ─────────────────────────
def indir(url, timeout=20, en_cok=None, atla=None):
    """(son_adres, html_metni) döndürür; hata olursa istisna fırlatır.
    en_cok: en çok bu kadar bayt oku (dev sayfalarda). atla(son_adres) True dönerse gövde okunmaz, "" döner
    (ör. süresi dolan kampanya liste sayfasına yönlendirildiyse)."""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5", "Accept-Encoding": "gzip, deflate"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
        if atla and atla(r.geturl()):
            return r.geturl(), ""
        b = r.read(en_cok) if en_cok else r.read()
        enc = (r.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip":
            b = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(b) if en_cok else gzip.decompress(b)
        elif enc == "deflate":
            try:
                b = zlib.decompress(b)
            except zlib.error:
                b = zlib.decompress(b, -zlib.MAX_WBITS)
        cs = r.headers.get_content_charset() or "utf-8"
        return r.geturl(), b.decode(cs, "replace")


def metin(html, ana=False, nokta=False):
    """Görünen metni tek satır olarak döndürür. ana=True: üst menü/alt bilgi atılır.
    nokta=True: blok sonlarına ' . ' konur (cümle bölmek için; fiyat kalıplarında kullanma)."""
    h = re.sub(r"<(head|script|style|noscript|svg|template)\b.*?</\1>", " ", html, flags=re.S | re.I)
    if ana:
        h = re.sub(r"<(header|nav|footer|aside)\b.*?</\1>", " ", h, flags=re.S | re.I)
    if nokta:
        h = re.sub(r"<br\s*/?>|</(p|div|li|h\d|tr|section)>", " . ", h, flags=re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    t = re.sub(r"\s+", " ", H.unescape(h).replace("​", " ").replace("\xa0", " "))
    if nokta:
        # boşluklar önce teke indirildi: eski "(\s*\.\s*){2,}" uzun boşluk dizilerinde geri izleme yapıp
        # 800 KB'lık bir sayfada 140 sn sürüyordu (Yapı Kredi)
        t = re.sub(r"(?: ?\. ?){2,}", " . ", t)
    return t.strip()


def json_metin(html):
    """Sayfaya gömülü JSON'daki "text" alanlarını sırayla birleştirir (Next.js vb. sayfalar için)."""
    parcalar = re.findall(r'\\?"text\\?"\s*:\s*\\?"((?:[^"\\]|\\u[0-9a-fA-F]{4})*)', html)
    cevir = lambda s: re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    return re.sub(r"\s+", " ", " ".join(H.unescape(cevir(p)) for p in parcalar)).strip()


def baglantilar(html, taban):
    out = []
    for m in re.finditer(r'<a\b[^>]*?href\s*=\s*["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
        yazi = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        out.append((urljoin(taban, H.unescape(m.group(1).strip())), yazi))
    return out


def meta(html, ad):
    for desen in (rf'<meta[^>]+(?:property|name)=["\']{ad}["\'][^>]*content=["\']([^"\']*)["\']',
                  rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']{ad}["\']'):
        m = re.search(desen, html, re.I)
        if m:
            t = H.unescape(m.group(1))
            if re.search(r"&(?:[a-zA-Z]{2,8}|#\d{2,5});", t):      # iki kez kaçışlanmış (Vakıfkart: "&amp;ccedil;")
                t = H.unescape(t)
            return t.strip()
    return ""


# ───────────────────────── fiyat ─────────────────────────
SAYI = r"\d{1,2}[,.]\d{2}"
_TEK = rf"(?:₺\s*)?({SAYI})\s*(?:₺|TL)?(?:\s*/\s*kWh)?"
ARALIK = rf"{_TEK}(?:\s*[-–]\s*{_TEK})?"   # {F}
BOSLUK = r"[^0-9]{0,120}?"                  # {X}: arada rakam olmayan en çok 120 karakter


def desen_kur(d):
    return d.replace("{F}", ARALIK).replace("{X}", BOSLUK)


def sayiya(s):
    return round(float(s.replace(",", ".")), 2)


def fiyat_bul(desen, yazi):
    """Desen eşleşirse ([alt, ust], kanit) döndürür, yoksa (None, None)."""
    if not desen:
        return None, None
    m = re.search(desen_kur(desen), yazi, re.S)
    if not m:
        return None, None
    sayilar = [sayiya(g) for g in m.groups() if g]
    sayilar = [s for s in sayilar if 3 <= s <= 40]
    if not sayilar:
        return None, None
    bas, son = max(0, m.start() - 40), min(len(yazi), m.end() + 25)
    while bas > 0 and not yazi[bas - 1].isspace() and m.start() - bas < 60:   # kelime ortasından başlama
        bas -= 1
    while son < len(yazi) and not yazi[son].isspace() and son - m.end() < 45:
        son += 1
    return [min(sayilar), max(sayilar)], yazi[bas:son].strip()


# ───────────────────────── tarih ─────────────────────────
AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]
_AY = "|".join(AYLAR)


def tr_kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def _gun(y, a, g):
    try:
        return dt.date(y, a, g)
    except ValueError:
        return None


def tarihleri_bul(yazi, bugun=None):
    """Metindeki tarihleri [date, ...] olarak döndürür (sırasız). Yılı yazılmayana yakındaki yıl,
    o da yoksa bugünün yılı verilir (300 günden ileri düşerse bir önceki yıl)."""
    bugun = bugun or dt.date.today()
    t = tr_kucuk(yazi)
    anmalar = []  # (konum, gün, ay, yıl|None)
    for m in re.finditer(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", t):
        anmalar.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in re.finditer(rf"\b(\d{{1,2}})(?:\s*[-–]\s*(\d{{1,2}}))?\s+({_AY})(?:['’]?[a-zçğıöşü]*)?(?:\s+(\d{{4}}))?", t):
        ay = AYLAR.index(m.group(3)) + 1
        yil = int(m.group(4)) if m.group(4) else None
        anmalar.append((m.start(), int(m.group(1)), ay, yil))
        if m.group(2):
            anmalar.append((m.start() + 1, int(m.group(2)), ay, yil))
    for m in re.finditer(rf"\b({_AY})\s+ay(?:ı|ında|i)?\s+boyunca", t):
        ay = AYLAR.index(m.group(1)) + 1
        anmalar.append((m.start(), 1, ay, None))
        anmalar.append((m.start() + 1, 31, ay, None))  # ayın son günü aşağıda düzeltilir
    anmalar.sort()
    out = []
    for i, (poz, g, a, y) in enumerate(anmalar):
        if not (1 <= a <= 12 and 1 <= g <= 31):
            continue
        if y is None:
            ileri = [x for x in anmalar[i + 1:] if x[3] and x[0] - poz < 90]
            geri = [x for x in anmalar[:i] if x[3] and poz - x[0] < 90]
            if ileri:
                y = ileri[0][3]
            elif geri:
                y = geri[-1][3]
            else:
                y = bugun.year
                aday = _gun(y, a, min(g, calendar.monthrange(y, a)[1]))
                if aday and (aday - bugun).days > 300:
                    y -= 1
                elif aday and (bugun - aday).days > 330:   # Aralık sonunda yazılmış "5 Ocak" → gelecek yıl
                    y += 1
        g = min(g, calendar.monthrange(y, a)[1])
        d = _gun(y, a, g)
        if d and 2015 <= d.year <= bugun.year + 3:
            out.append(d)
    return out


ANAHTAR = re.compile(r"geçerli|arasında|kadar|boyunca|tarihinde|tarihleri|son gün|son tarih|bitiş|başlangıç|itibaren", re.I)
BASLANGIC = re.compile(r"itibaren|başlangıç", re.I)


_NUM = r"\d{1,2}[./]\d{1,2}[./]\d{4}"
_AYLI = rf"\d{{1,2}}(?:\s+(?:{_AY})(?:\s+\d{{4}})?)?"
_ARA = r"(?:\s*[-–]\s*|\s+ile\s+)"
ARALIK_RE = re.compile(rf"\b(?:{_NUM}{_ARA}{_NUM}|{_AYLI}{_ARA}\d{{1,2}}\s+(?:{_AY})(?:\s+\d{{4}})?)")


def aralik_bul(yazi, bugun=None):
    """Açıkça yazılmış ilk tarih aralığı ("1 - 31 Aralık 2026", "1.12.2026 - 4.1.2027",
    "15 Eylül - 31 Ekim 2026") → (bas, bit) date ya da None."""
    t = tr_kucuk(yazi or "")
    for m in ARALIK_RE.finditer(t):
        ic = tarihleri_bul(m.group(0), bugun)        # yılsızsa yakın yıl seçilir
        if len(ic) >= 2 and min(ic) < max(ic):
            return min(ic), max(ic)
    return None


def kampanya_tarihleri(baslik, ozet, govde, bugun=None):
    """(başlangıç, bitiş) ISO metinleri ya da None. Yalnız "… tarihinden itibaren" yazıyorsa bitiş None olur.
    Başlıkta, özette ya da gövdenin başında açık bir aralık yazıyorsa o kullanılır."""
    for parca in (baslik, ozet, (govde or "")[:2500]):
        r = aralik_bul(parca, bugun)
        if r:
            return r[0].isoformat(), r[1].isoformat()
    genel, basl = [], []
    for m in ANAHTAR.finditer(govde or ""):
        if BASLANGIC.fullmatch(m.group(0)):
            basl += tarihleri_bul(govde[max(0, m.start() - 60): m.start()], bugun)
        else:
            genel += tarihleri_bul(govde[max(0, m.start() - 130): m.end() + 45], bugun)
    genel = [d for d in genel if d not in basl]
    if not genel and not basl:
        genel = tarihleri_bul(f"{baslik} . {ozet}", bugun)
    if not genel and not basl:
        return None, None
    if not basl and len(set(genel)) == 1:        # tek tarih ("31.01.2027'ye kadar") → bitiş; başlangıç bilinmiyor
        return None, genel[0].isoformat()
    bas = min(genel + basl)
    bit = max(genel) if genel else None          # yalnız başlangıç yazıyorsa bitiş yok (süresiz)
    if basl and bit and bit <= bas:
        bit = None
    return bas.isoformat(), bit.isoformat() if bit else None


# ───────────────────────── kampanya ─────────────────────────
BITTI_RE = re.compile(r"süresi doldu|sona erdi|sona ermiştir|kampanya bitmiştir|kampanya sona|kampanya bulunamad", re.I)
BOS_OZET = re.compile(r"sitemizi ziyaret|blog yazılarını|7/24 servis ağımız|çerez|cookie", re.I)


def baslik_temizle(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    s = re.sub(r"^(?:\d{1,2}\s+\w+\s+\d{4}\s*[-–]?\s*)+", "", s)          # "16 Şubat 2026 - 31 Aralık 2026 "
    s = re.sub(r"^(?:SÜRESİ DOLDU|Süresi doldu|#\w+)\s*", "", s)
    if "|" in s:                                                           # "Başlık | Kampanyalar | Site"
        s = re.sub(r"\s*\|\s*(?:Kampanyalar\s*\|\s*)?[^|]{2,40}$", "", s)
    return s.strip(" -–|")


def _genel_baslik(a):
    return len(a) < 8 or re.fullmatch(r"(?i)kampanya(lar| detayları| detay)?|blog|haberler?", a or "") is not None


def kampanya_detay(url, bugun=None, onceden=None):
    """Kampanya ayrıntı sayfasından {baslik, ozet, bas, bit, bitti, govde} çıkarır (düz indirme).
    govde: sayfanın ana metni (indirim koşullarını okumak için; veri dosyasına yazılmaz).
    onceden=(son_url, html) verilirse yeniden indirilmez."""
    son, html = onceden or indir(url)

    def etiket(ad):
        m = re.search(rf"<{ad}\b[^>]*>(.*?)</{ad}>", html, re.S | re.I)
        return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip() if m else ""

    ti = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    ti = H.unescape(ti.group(1)).strip() if ti else ""
    h1 = etiket("h1")
    baslik = ""
    for a in (h1, meta(html, "og:title"), ti, etiket("h2")):   # "Kampanya Detayları" gibi genel başlıkları atla
        a = baslik_temizle(a)
        if not _genel_baslik(a):
            baslik = a[:140]
            break
    govde = metin(html, ana=True, nokta=True)
    if not baslik:
        i = govde.find(h1) if h1 else -1
        parca = govde[i + len(h1):].strip(" .") if i >= 0 else govde
        baslik = re.split(r"(?<=[!?.])\s", parca, 1)[0][:120]
    def kisalt(s):
        s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))                  # açıklamada kalan <br> vb.
        s = re.sub(r"^[\s.·|:]+", "", s).replace(" . ", " ").strip()
        return s if len(s) <= 240 else s[:240].rsplit(" ", 1)[0] + "…"

    i = govde.find(baslik[:30]) if baslik else -1
    ozet_govde = kisalt(govde[i + len(baslik):][:300] if i >= 0 else govde[:300])
    ozet = meta(html, "og:description") or meta(html, "description")
    if len(ozet) < 25 or ozet.lower() == baslik.lower() or BOS_OZET.search(ozet):  # boş/genel açıklamalar
        ozet = ozet_govde
    bas, bit = kampanya_tarihleri(baslik, ozet, govde[:6000], bugun)
    return {"baslik": baslik, "ozet": kisalt(ozet), "ozet_govde": ozet_govde, "bas": bas, "bit": bit,
            "bitti": bool(BITTI_RE.search(govde[:800])), "govde": govde[:30000]}


def cumle_kampanyalari(yazi, link, bugun=None):
    """'kampanya' geçen cümleleri kampanya sayar (ayrı sayfası olmayan firmalar için)."""
    out = []
    for c in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9])", yazi):
        if re.search(r"kampanya|indirim", c, re.I) and re.search(r"\d", c) and 30 < len(c) < 400:
            bas, bit = kampanya_tarihleri(c, "", c, bugun)
            kisa = c if len(c) < 200 else c[:200].rsplit(" ", 1)[0] + "…"
            out.append({"baslik": kisa, "ozet": "", "link": link, "bas": bas, "bit": bit, "bitti": False})
    return out[:4]


# ───────────────────────── Araclo (toplayıcı site) ─────────────────────────
ARACLO_URL = "https://www.araclo.com/elektrikli-arac-sarj-tarifeleri"


def araclo_oku():
    """{'tarih': 'YYYY-MM-DD', 'firmalar': {ad: {'ac': [..]|None, 'dc': [..]|None, 'link': ..}}}"""
    son, html = indir(ARACLO_URL, timeout=25)
    return araclo_ayristir(html, son)


def araclo_ayristir(html, son=ARACLO_URL):
    tarih = None
    m = re.search(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})', html)
    if m:
        tarih = m.group(1)
    t = metin(html)
    bas = re.search(r"AC Yavaş \d+ sağlayıcı ", t)
    if not bas:
        raise ValueError("Araclo sayfa yapısı değişmiş")
    bit = t.find("Not:", bas.end())
    parca = t[bas.end(): bit if bit > 0 else bas.end() + 6000]
    firmalar = {}
    tek = r"\d{1,2},\d{2}(?: - \d{1,2},\d{2})?"
    for m in re.finditer(rf"\s*(?P<ad>\S.*?) (?P<n>\d+) tarife(?P<f>(?: (?:DC|AC) {tek} ₺)+)", parca):
        kayit = {"ac": None, "dc": None}
        for tip, deger in re.findall(rf"(DC|AC) ({tek}) ₺", m.group("f")):
            s = [sayiya(x) for x in deger.split(" - ")]
            kayit[tip.lower()] = [min(s), max(s)]
        firmalar[m.group("ad").strip()] = kayit
    slugs = dict()
    for href, yazi in baglantilar(html, son):
        mm = re.search(r"/elektrikli-arac-sarj-tarifeleri/([a-z0-9-]+)$", href)
        if mm:
            slugs.setdefault(mm.group(1), href)
    for ad, k in firmalar.items():
        aday = re.sub(r"[^a-z0-9]+", "-", tr_kucuk(ad).replace("ş", "s").replace("ı", "i").replace("ç", "c")
                      .replace("ğ", "g").replace("ö", "o").replace("ü", "u")).strip("-")
        k["link"] = slugs.get(aday, ARACLO_URL)
    if len(firmalar) < 5:
        raise ValueError(f"Araclo'dan yalnız {len(firmalar)} firma okunabildi")
    return {"tarih": tarih, "firmalar": firmalar}


# ───────────────────────── haberler (Google Haberler RSS) ─────────────────────────
HABER_SORGULARI = [
    'şarj (kampanya OR indirim OR fiyat OR zam) (ZES OR Trugo OR Eşarj OR Voltrun OR Otopriz OR "WAT Mobilite" '
    'OR Beefull OR Astor OR Oncharge OR Ovolt OR Voltgo OR Supercharger OR Togg)',
    "elektrikli araç şarj fiyatları (zam OR indirim OR tarife)",
    "şarj istasyonu kampanya",
]
HABER_KONU = re.compile(r"kampanya|indirim|fiyat|zam|tarife|ücret|kwh|bedava|ücretsiz|puan|hediye|epdk|yönetmelik")
HABER_DIS = re.compile(r"vietnam|çin'de|abd'de|avrupa'da|ingiltere'de|almanya'da|amerika|txu|byd'nin|menzil rekor")
HABER_DIS_KAYNAK = re.compile(r"vietnam|\.vn$|investing", re.I)


def _sarj_haberi(kucuk):
    return re.search(r"şarj|sarj", kucuk) and HABER_KONU.search(kucuk) and not HABER_DIS.search(kucuk)


def haberleri_oku(gun=30, adet=25, sorgular=None, kosul=_sarj_haberi):
    """Google Haberler RSS. kosul(küçük_harfli_başlık) → haber alınsın mı."""
    gorulen, out = set(), []
    for q in sorgular or HABER_SORGULARI:
        url = f"https://news.google.com/rss/search?q={quote(q + f' when:{gun}d')}&hl=tr&gl=TR&ceid=TR:tr"
        try:
            _, xml = indir(url)
            kok = ET.fromstring(xml.encode("utf-8"))
        except Exception:
            continue
        for it in kok.iter("item"):
            baslik = (it.findtext("title") or "").strip()
            kaynak = (it.findtext("source") or "").strip()
            if kaynak and baslik.endswith(" - " + kaynak):
                baslik = baslik[: -len(kaynak) - 3]
            anahtar = re.sub(r"\W+", "", tr_kucuk(baslik))[:60]
            if not baslik or anahtar in gorulen:
                continue
            kucuk = tr_kucuk(baslik)
            if not kosul(kucuk):
                continue
            if HABER_DIS_KAYNAK.search(kaynak):
                continue
            gorulen.add(anahtar)
            try:
                tarih = parsedate_to_datetime(it.findtext("pubDate")).astimezone().isoformat(timespec="minutes")
            except Exception:
                tarih = None
            out.append({"baslik": baslik, "kaynak": kaynak, "tarih": tarih, "link": it.findtext("link")})
    out.sort(key=lambda x: x["tarih"] or "", reverse=True)
    return out[:adet]

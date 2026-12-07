"""Kampanya metninden indirim koşulları.

Yalnız metinde açıkça yazanı okur; emin olunamayan alan boş kalır ve uygulama onu hesaba katmaz.

Firma kampanyası (şarj firmasının kendi indirimi):
  oran      yüzde (%30)
  tip       "dc" / "ac": yalnız o soket türünde geçerliyse
  gun       "ay_sonu", "hafta_sonu" ya da haftanın günü ("salı"): yalnız o gün geçerliyse
  kisi      kişisel koşullar: dogum, favori, togg, marka:ford, musteri (ör. Vodafone Red), kod, ilk
  otomatik  "kendiliğinden uygulanır / kod-katılım gerekmez" yazıyorsa True
  kapsam    "tum" (firmanın her istasyonu), "istasyon" (listede Batman'dan istasyon var), "batman_yok"
            (il il liste var, Batman yok), "secili" (seçili istasyonlarda ama liste okunamadı)
  batman    il il listede Batman başlığı altındaki satırlar → topla.py haritadaki istasyonlarla eşleştirir
Banka kampanyası (kartla ödeyince):
  oran ya da sabit (her `alt` TL ve üzeri işleme `sabit` TL), alt / ust (bu tutar ve üzeri işlem dahil değil),
  islem_tavan, tavan (kampanya boyunca), tavan_ay (aylık), odul ("puan" / "indirim"), katilim,
  ozel_kart (başlıkta yalnız belli bir kart: "Recycle Card", "Ticari Kart"), kart_notu ("TROY logolu"),
  kapsam "tum" / "liste" / "bilinmiyor" + firmalar (metinden ya da bağlantılı PDF listesinden)
"""
import io
import re
import ssl
import threading
import urllib.request

import okuyucu as O
from firmalar import FIRMALAR

try:                                   # firma listesi PDF'te verildiyse (GitHub'da kurulu; yoksa liste okunmaz)
    import pypdf
except Exception:                      # pragma: no cover
    pypdf = None

# ───────────────────────── yardımcılar ─────────────────────────
_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def kat(s):
    """Karşılaştırma biçimi: küçük harf, Türkçe harfler sadeleşmiş, harf/rakam dışı tek boşluk."""
    s = (s or "").replace("I", "ı").replace("İ", "i").lower().translate(_TR)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


T = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(?:TL|₺)"     # tutar: 750 TL · 5.000 TL · 1.000,50 TL


def tutar(s):
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", s):
        s = s.replace(".", "")
    v = float(s.replace(",", "."))
    return int(v) if v == int(v) else v


IL_ADLARI = ["Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Amasya", "Ankara", "Antalya", "Artvin", "Aydın", "Balıkesir",
             "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır",
             "Edirne", "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane", "Hakkari", "Hatay",
             "Isparta", "Mersin", "İstanbul", "İzmir", "Kars", "Kastamonu", "Kayseri", "Kırklareli", "Kırşehir", "Kocaeli",
             "Konya", "Kütahya", "Malatya", "Manisa", "Kahramanmaraş", "Mardin", "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu",
             "Rize", "Sakarya", "Samsun", "Siirt", "Sinop", "Sivas", "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Şanlıurfa",
             "Uşak", "Van", "Yozgat", "Zonguldak", "Aksaray", "Bayburt", "Karaman", "Kırıkkale", "Batman", "Şırnak", "Bartın",
             "Ardahan", "Iğdır", "Yalova", "Karabük", "Kilis", "Osmaniye", "Düzce", "Afyon", "Maraş", "Urfa", "Antep", "İçel"]
IL_K = {kat(i) for i in IL_ADLARI}

# Kampanya metninin bittiği yer (altta "ilginizi çekebilecek kampanyalar" vb. başka kampanyaların yazısı başlar)
SON_GUCLU = re.compile(r"İlginizi Çekebilecek|İLGİNİZİ ÇEKEBİLECEK|Benzer Kampanyalar|BENZER KAMPANYALAR|Önceki Kampanya|"
                       r"Sonraki Kampanya|Diğer Kampanyalarımız|Geçmiş Kampanyalar|GEÇMİŞ KAMPANYALAR|Biten Kampanyalar|"
                       r"Öne Çıkan Haberler|Diğer Haberler|İlgili Haberler|Benzer Haberler|Son Haberler")
SON_ZAYIF = re.compile(r"Tüm Kampanyalar|Diğer Kampanyalar|Mobil Uygulamamızla|Bizi Takip Edin|Sıkça Sorulan Sorular")


def bolum(baslik, govde, en_cok=8000):
    """Sayfa metninden kampanyanın kendi yazısı: başlığın geçtiği yerden, alttaki başka kampanyalara kadar
    (aynı başlık 400 karakterden sonra yeniden geçiyorsa orası başka bir kampanyadır, ör. geçen ayınki)."""
    g = govde or ""
    i = g.find(baslik[:40]) if baslik and len(baslik) >= 10 else -1
    parca = g[max(i, 0): max(i, 0) + en_cok]
    m = SON_GUCLU.search(parca, 150)
    if m:
        parca = parca[:m.start()]
    if i >= 0:
        m = SON_ZAYIF.search(parca, max(150, len(baslik)))
        if m:
            parca = parca[:m.start()]
        j = parca.find(baslik[:40], 400)
        if j > 0:
            parca = parca[:j]
    return parca


def cumleler(metin):
    return [c.strip() for c in re.split(r"\s\.\s|(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9•])", metin or "") if c.strip()]


# ───────────────────────── oran, gün, kişi, kapsam ─────────────────────────
YUZDE_RE = re.compile(r"(?:%\s?|yüzde\s?)(\d{1,2}(?:[.,]\d)?)(?!\d)|(?<![\d,.])(\d{1,2})\s?%(?!\d)", re.I)
ODUL_YAKIN = re.compile(r"indirim|iade|puan|bonus|jest|lira|oran|değerinde|ekstre|kazan|fırsat|avantaj", re.I)


def yuzde(baslik, metin):
    for kaynak in (baslik or "", metin or ""):
        for m in YUZDE_RE.finditer(kaynak):
            v = float((m.group(1) or m.group(2)).replace(",", "."))
            if 1 <= v <= 60 and ODUL_YAKIN.search(kaynak[max(0, m.start() - 60): m.end() + 60]):
                return int(v) if v == int(v) else v
    return None


def tip_kisiti(baslik, metin):
    """Yalnız DC ya da yalnız AC'de geçerliyse "dc"/"ac". Cümlecik düzeyinde bakılır: "yalnızca DC … geçerlidir"
    sayılır, "yalnızca AC istasyonu bulunan lokasyonlar listede görünmez" sayılmaz."""
    b = O.tr_kucuk(baslik or "")
    tur = set()
    if re.search(r"\bdc şarj istasyonları['’]?nda|\bdc istasyonlarında|\bdc\b[^,;.]{0,20}(?:cihaz|soket)\w*nda", b):
        tur.add("dc")
    for c in re.split(r"[.;:!?]\s|\s\.\s", O.tr_kucuk(metin or "")):
        for t in ("dc", "ac"):
            if re.search(rf"(?:yalnızca|sadece|yalnız)\s+{t}\b[^;.]*?(?:geçerli(?!\w*\s*değil)|uygulan)", c):
                tur.add(t)
    return tur.pop() if len(tur) == 1 else None


GUNLER = ["pazartesi", "cumartesi", "salı", "çarşamba", "perşembe", "cuma", "pazar"]   # uzun ad önce (cumartesi ≠ cuma)


def gun_kurali(metin):
    t = O.tr_kucuk(metin or "")
    if re.search(r"ayın son gün", t):
        return "ay_sonu"
    if re.search(r"hafta ?sonu(?:ları|nda)?\s+(?:geçerli|boyunca|%)", t):
        return "hafta_sonu"
    for g in GUNLER:
        if re.search(rf"\b{g} günleri|\bher {g}\b|\b{g} günü boyunca", t):
            return g
    return None


MARKALAR = (r"ford|renault|bmw|mercedes|hyundai|kia|volvo|byd|mg|peugeot|opel|fiat|skoda|audi|porsche|volkswagen|cupra"
            r"|citroen|citroën|nissan|toyota|xpeng|zeekr|leapmotor|chery")


def kisi_kosullari(baslik, metin):
    t = O.tr_kucuk(f"{baslik} . {metin}")
    k = []
    if re.search(r"doğum gün", t):
        k.append("dogum")
    if re.search(r"favori(?:ni)? (?:seç|dc|istasyon)|favori istasyon", t):
        k.append("favori")
    if re.search(r"\btogg\b[^.]{0,25}(?:sahip|kullanıcı|müşteri|özel)", t):
        k.append("togg")
    m = re.search(rf"\b({MARKALAR})\b[^.]{{0,40}}(?:sahip|kullanıcı|müşteri)", t)
    if m:
        k.append("marka:" + m.group(1))
    if not k and re.search(r"müşterilerine|abonelerine|kart sahiplerine|üyelerine özel|kullanıcılarına özel", t):
        k.append("musteri")
    if re.search(r"(?:indirim|kampanya|promosyon) kod", t) and not re.search(r"kod[^.]{0,40}gerek(?:mez|memekte|miyor)", t):
        k.append("kod")
    if re.search(r"\bilk (?:şarj|dolum|işlem)|yeni üye", t):
        k.append("ilk")
    return k


OTOMATIK_RE = re.compile(r"otomatik(?: olarak)? (?:uygulan|yansı|faydalan|indirim)|"
                         r"(?:kod|katılım|işlem|aktivasyon)[^.]{0,40}gerek(?:mez|memektedir|miyor| yok)|"
                         r"ekstra (?:bir|hiçbir) (?:kod|işlem)", re.I)
BIRLESMEZ_RE = re.compile(r"birleştirilemez|birleşmez|birlikte kullanılamaz", re.I)
SECILI_RE = re.compile(r"seçili|belirlenen|belirli (?:istasyon|lokasyon)|avantajlı (?:şarj )?(?:lokasyon|nokta)|"
                       r"listede yer alan|listelenen|aşağıdaki (?:istasyon|lokasyon)", re.I)
_BASLIK_SATIRI = re.compile(r"^[^\w\s]|kampanya|koşul|nasıl|sıkça|şart", re.I)


def istasyon_listesi(metin):
    """İl il istasyon listesi → {'batman': [{ad, ilce, fiyat, tip}], 'il_sayisi': n} ya da None.
    İki biçim: il başlığı ve altında satırlar ('Batman . HFC Meidan, Merkez . Bingöl . …')
    ya da satır başında il adı olan tablo ('Batman Merkez Petrolcity DC 10,99')."""
    parca = [p.strip() for p in re.split(r"\s\.\s", metin or "")]
    il_yeri = [i for i, p in enumerate(parca) if kat(p) in IL_K]
    if len(il_yeri) >= 3:
        out = []
        for i in il_yeri:
            if kat(parca[i]) != "batman":
                continue
            j = i + 1
            while j < len(parca) and kat(parca[j]) not in IL_K and 2 < len(parca[j]) <= 80 and not _BASLIK_SATIRI.search(parca[j]):
                ad, _, ilce = parca[j].partition(",")
                out.append({"ad": ad.strip(), "ilce": ilce.strip() or None})
                j += 1
        return {"batman": out, "il_sayisi": len(il_yeri)}
    satir = [p for p in parca if p.split(" ", 1)[0] and kat(p.split(" ", 1)[0]) in IL_K and re.search(r"\b(?:AC|DC)\b", p)]
    if len(satir) >= 5:
        out = []
        for p in satir:
            m = re.match(r"(\S+)\s+(\S+)\s+(.+?)\s+(AC|DC)\b\s*(\d{1,2}[,.]\d{2})?", p)
            if m and kat(m.group(1)) == "batman":
                out.append({"ad": m.group(3).strip(), "ilce": m.group(2), "tip": m.group(4).lower(),
                            "fiyat": O.sayiya(m.group(5)) if m.group(5) else None})
        return {"batman": out, "il_sayisi": len({kat(p.split(' ', 1)[0]) for p in satir})}
    return None


# ───────────────────────── banka: tutar koşulları ─────────────────────────
SABIT_RE = re.compile(T + r"\s*(?:ve üzeri|ve üstü)\s+[a-zçğıöşü ]{0,40}?" + T + r"(?!['’]?\s*(?:ye|ya|e|a)\s+(?:varan|kadar))", re.I)
UST_RE = re.compile(T + r"\s*(?:ve üzeri|ve üstü|üzeri)\s+(?:tek seferlik |tek seferde )?(?:işlem|harcama|ödeme|alışveriş)\w*"
                    r"[^.]{0,50}?(?:dahil değil|kapsam dışı|geçerli değil)", re.I)
ALT_RE = re.compile(T + r"\s*alt[ıi][^.]{0,60}?(?:dahil değil|kapsam dışı)", re.I)
ALT2_RE = re.compile(T + r"\s*(?:ve üzeri|ve üstü)\s+(?:\w+\s){0,2}?(?:ödeme|harcama|alışveriş|işlem|şarj|dolum)\w*", re.I)
ISLEM_TAVAN_RE = re.compile(r"işlem başına (?:en fazla|en çok|azami|maksimum)\s*" + T, re.I)
AY_TAVAN_RE = re.compile(r"(?:aylık|ayda|her ay)\s+(?:en fazla|en çok|azami|maksimum|toplam)?\s*" + T, re.I)
TAVAN_RE = [re.compile(r"(?:toplam(?:da)?|kampanya süresince|kampanya boyunca)\s+(?:en fazla |en çok |azami |maksimum )?" + T, re.I),
            re.compile(r"(?<!başına )(?<!aylık )(?<!ayda )(?:en fazla|en çok|azami|maksimum)\s+" + T, re.I),
            re.compile(T + r"['’]?\s*(?:ye|ya|e|a)\s+(?:varan|kadar)", re.I)]
PUAN_RE = re.compile(r"puan|bonus|jest ?lira|chip-?para|mil\b|worldpuan|parapuan|maxipuan|nakit iade|cashback", re.I)


def tutar_kosullari(baslik, metin):
    k = {}
    ust = [tutar(m.group(1)) for m in UST_RE.finditer(metin)]
    if ust:
        k["ust"] = min(ust)
    ust_yer = [(m.start(), m.end()) for m in UST_RE.finditer(metin)]
    alt = [tutar(m.group(1)) for m in ALT_RE.finditer(metin)]
    for kaynak in (baslik, metin):
        for m in ALT2_RE.finditer(kaynak or ""):
            if kaynak is metin and any(a <= m.start() < b for a, b in ust_yer):
                continue
            v = tutar(m.group(1))
            if v != k.get("ust"):
                alt.append(v)
    if alt:
        k["alt"] = min(alt)
    m = ISLEM_TAVAN_RE.search(metin)
    if m:
        k["islem_tavan"] = tutar(m.group(1))
    m = AY_TAVAN_RE.search(metin)
    if m:
        k["tavan_ay"] = tutar(m.group(1))
    tav = []
    for r in TAVAN_RE:
        for kaynak in (baslik, metin):
            for m in r.finditer(kaynak or ""):
                v = tutar(m.group(1))
                if v not in (k.get("islem_tavan"), k.get("tavan_ay"), k.get("alt"), k.get("ust")):
                    tav.append(v)
    if tav and not k.get("tavan_ay"):
        k["tavan"] = max(tav)
    for kaynak in (metin, baslik):           # her X TL ve üzeri işleme Y TL
        m = SABIT_RE.search(kaynak or "")
        if m:
            a, o = tutar(m.group(1)), tutar(m.group(2))
            if 0 < o < a and o <= 2000:
                k["sabit"], k["alt"] = o, min(a, k.get("alt", a))
                break
    return k


# ───────────────────────── banka: geçerli firmalar ─────────────────────────
EK_ADLAR = {"beefull": ["bee full"], "otojet": ["oto jet"], "fastgo": ["fast go"], "ovolt": ["sharz net"],
            "sarjmatik": ["smart sarj", "smartsarj"]}       # listelerde görülen yazım farkları


def _takma_adlar():
    out = []
    for f in FIRMALAR:
        adlar = {f["ad"], *f.get("epdk", []), f.get("araclo") or "", *EK_ADLAR.get(f["id"], [])}
        adlar |= {re.sub(r"\s*\(.*?\)", "", f["ad"])} | set(re.findall(r"\((.*?)\)", f["ad"]))
        for a in adlar:
            k = kat(a)
            if len(k) >= 3:
                out.append((k, f["id"]))
                if " " in k and len(k.replace(" ", "")) >= 5:
                    out.append((k.replace(" ", ""), f["id"]))
    return sorted(set(out), key=lambda x: (-len(x[0]), x))


TAKMA_ADLAR = _takma_adlar()


def firmalari_bul(metin):
    """Metinde adı geçen takipteki firmalar, alfabetik (kısa adlar tam kelime; 5+ harfli adlar kelime başı olarak)."""
    t = " " + kat(metin) + " "
    out = set()
    for ad, fid in TAKMA_ADLAR:
        desen = r" " + re.escape(ad) + (r"" if len(ad.replace(" ", "")) >= 5 else r" ")
        if re.search(desen, t):
            out.add(fid)
    return sorted(out)


HARIC_RE = re.compile(r"dahil değil|hariç|geçerli değil|kapsam dışı", re.I)
LISTELI_RE = re.compile(r"seçili|anlaşmalı|dahil (?:olan |edilen )?(?:firma|istasyon|elektrikli|şarj|marka|üye)|"
                        r"listesinde yer alan|listede yer alan", re.I)
GENEL_KELIME = {"elektrikli", "arac", "tum", "butun", "secili", "anlasmali", "kamusal", "halka", "acik", "yurt", "ici", "icindeki",
                "olan", "ve", "dahil", "belirli", "hizli", "dc", "ac", "yeni", "bu", "ilgili", "uye", "isyerlerimizde", "isyerlerinde",
                "isyeri", "noktalari", "tum", "turkiye", "genelindeki", "genelinde", "her", "kampanyaya", "agindaki"}


def kapsam_bul(baslik, metin, pdf_metni=None):
    """→ (kapsam, firmalar, kaynak)"""
    dahil = " . ".join(c for c in cumleler(f"{baslik} . {metin}") if not HARIC_RE.search(c))
    adlar = firmalari_bul(dahil)
    listeli = bool(LISTELI_RE.search(f"{baslik} {metin}"))
    if listeli:
        if adlar:
            return "liste", adlar, "sayfa"
        if pdf_metni:
            p = firmalari_bul(pdf_metni)
            if p:
                return "liste", p, "pdf"
        return "bilinmiyor", [], None
    if adlar:
        return "liste", adlar, "sayfa"
    # "Elektrikli araç şarj istasyonlarında" genel; önünde büyük harfle başlayan bir ad varsa ("Solarşarj şarj
    # istasyonlarında", "Shell Recharge istasyonlarında") takip etmediğimiz bir firmaya özeldir
    genel = False
    for m in re.finditer(r"(\S+)?\s*(?:[Ee]lektrikli\s+(?:[Aa]ra[çc]\s+)?)?[ŞşSs]arj\s+[İiIı]stasyon", f"{baslik} . {metin}"):
        once = (m.group(1) or "").strip("'’\"“”,.:;!?()-")
        if once and once[0].isupper() and kat(once).replace(" ", "") not in GENEL_KELIME and not once[0].isdigit() \
                and not re.match(r"(?i)elektrikli|ara[çc]|kampanya", once):
            return "bilinmiyor", [], None
        genel = True
    # başlıkta "Shell Recharge'da", "X'te" gibi bir yer/firma adı (ay adları hariç) → o firmaya özel
    for m in re.finditer(r"\b([A-ZÇĞİÖŞÜ][\w-]*)['’](?:da|de|ta|te)\b", baslik or ""):
        if O.tr_kucuk(m.group(1)) not in O.AYLAR:
            return "bilinmiyor", [], None
    return ("tum", [], None) if genel else ("bilinmiyor", [], None)


_pdf_onbellek, _pdf_kilit = {}, threading.Lock()
_ctx = ssl.create_default_context()


def liste_baglantisi(html, taban):
    """Kampanya sayfasındaki "dahil firmalar için tıklayınız" PDF bağlantısı (yoksa None)."""
    for m in re.finditer(r"<a\b[^>]*href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html or "", re.S | re.I):
        href = O.H.unescape(m.group(1)).strip()
        once = O.H.unescape(re.sub(r"<[^>]+>", " ", html[max(0, m.start() - 300): m.start()]))[-160:]
        yazi = O.H.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
        if re.search(r"\.(?:pdf|vsf)(?:[?#]|$)", href, re.I) and re.search(r"tıkla|tikla|liste|dahil|anlaşmalı|firma|istasyon", once + " " + yazi, re.I):
            return O.urljoin(taban, href)
    return None


def pdf_metni(url, timeout=20):
    """PDF'in ilk sayfalarının metni (pypdf yoksa ya da açılamazsa None). Aynı adres bir kez indirilir."""
    if not url or pypdf is None:
        return None
    with _pdf_kilit:
        if url in _pdf_onbellek:
            return _pdf_onbellek[url]
    metin = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": O.UA, "Accept": "application/pdf,*/*"})
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
            b = r.read(5_000_000)
        if b[:5] == b"%PDF-":
            okur = pypdf.PdfReader(io.BytesIO(b))
            metin = "\n".join((s.extract_text() or "") for s in okur.pages[:10])
    except Exception:
        metin = None
    with _pdf_kilit:
        _pdf_onbellek[url] = metin
    return metin


# ───────────────────────── ana işlevler ─────────────────────────
def _temiz(d):
    return {k: v for k, v in d.items() if v not in (None, [], "", False)}


def firma_kosullari(baslik, govde):
    """Şarj firmasının kendi kampanyası → indirim kaydı ya da None (indirim oranı okunamadıysa)."""
    metin = bolum(baslik, govde)
    oran = yuzde(baslik, metin)
    liste = istasyon_listesi(metin)
    if oran is None and not (liste and any(x.get("fiyat") for x in liste["batman"])):
        return None
    if liste:
        kapsam = "istasyon" if liste["batman"] else "batman_yok"
    elif SECILI_RE.search(f"{baslik} {metin}"):
        kapsam = "secili"
    else:
        kapsam = "tum"
    return _temiz({
        "oran": oran, "tip": tip_kisiti(baslik, metin), "gun": gun_kurali(f"{baslik} . {metin}"),
        "kisi": kisi_kosullari(baslik, metin), "otomatik": bool(OTOMATIK_RE.search(metin)),
        "birlesmez": bool(BIRLESMEZ_RE.search(metin)), "kapsam": kapsam,
        "batman": liste["batman"] if liste and liste["batman"] else None,
    })


OZEL_KART_RE = re.compile(r"\b((?:mastercard |visa |troy )?ticari kart|business|recycle card|bankomat|bankamatik|"
                          r"[a-zçğıöşü]+ ?card|tlcard|kampüs|genç)\b[^.]{0,12}?\bile\b", re.I)


def banka_kosullari(baslik, govde, html=None, taban=None, timeout=20):
    """Banka kart kampanyası → indirim kaydı ya da None (ne oran ne sabit ödül okunabildiyse)."""
    metin = bolum(baslik, govde)
    oran = yuzde(baslik, metin)
    k = tutar_kosullari(baslik, metin)
    if oran is None and not k.get("sabit"):
        return None
    belirsiz = oran is not None and bool(k.get("sabit"))
    if belirsiz and re.search(r"%|yüzde", baslik or "", re.I):
        k.pop("sabit", None)
        belirsiz = False
    pdf = None
    if LISTELI_RE.search(f"{baslik} {metin}") and not firmalari_bul(metin) and html:
        pdf = pdf_metni(liste_baglantisi(html, taban), timeout)
    kapsam, firmalar, kaynak = kapsam_bul(baslik, metin, pdf)
    m = OZEL_KART_RE.search(baslik or "")
    troy = re.search(r"troy logolu", metin, re.I)
    # ödül: "ekstre indirimi" → indirim; başlıkta ya da ödülün yazdığı cümlede puan/bonus geçiyorsa → puan
    odul_cumle = " ".join(c for c in cumleler(metin)[:40] if re.search(r"%|\d\s*(?:TL|₺)", c) and
                          re.search(r"kazan|değerinde|verilecek|yüklen|hediye|sunul", c, re.I))
    if re.search(r"ekstre(?:ye|nize)? indirim|indirim(?:i)? (?:sunul|uygulan|yansıt)", f"{baslik} {odul_cumle}", re.I):
        odul = "indirim"
    elif PUAN_RE.search(f"{baslik} {odul_cumle}"):
        odul = "puan"
    else:
        odul = "indirim"
    return _temiz(dict(k, **{
        "oran": oran, "belirsiz": belirsiz, "odul": odul,
        "katilim": bool(re.search(r"katıl", metin, re.I)), "birlesmez": bool(BIRLESMEZ_RE.search(metin)),
        "ozel_kart": m.group(1).strip() if m else None, "kart_notu": "yalnız TROY logolu kartlarla" if troy else None,
        "kapsam": kapsam, "firmalar": firmalar, "liste_kaynak": kaynak,
    }))


# ───────────────────────── istasyon eşleştirme (topla.py) ─────────────────────────
GENEL_AD = {"petrol", "akaryakit", "otel", "hotel", "avm", "sitesi", "site", "merkez", "otopark", "otoparki", "dinlenme",
            "tesisi", "tesisleri", "sosyal", "restoran", "restaurant", "belediyesi", "belediye", "otomotiv", "plaza", "park",
            "bulvari", "yolu", "uzeri", "istasyonu", "sarj", "enerji", "outlet", "marina", "resort", "dis", "batman", "ve",
            "san", "tic", "ltd", "sti", "as", "a s"}


def _ad_kelimeleri(s):
    return {w for w in kat(s).split() if len(w) >= 3 and w not in GENEL_AD}


def istasyon_eslestir(girdiler, lokasyonlar, fid):
    """Kampanya listesindeki Batman satırlarını haritadaki konumlara bağlar.
    → (eşleşen [{anahtar, tip, fiyat}], eşleşmeyen satır adları). Bir satır yalnız TEK konuma uyuyorsa eşleşir."""
    adaylar = []
    for l in lokasyonlar:
        for lf in l["firmalar"]:
            if lf.get("firma") == fid:
                adlar = [l["ad"], *l.get("diger_adlar", []), *lf.get("adlar", [])]
                adaylar.append((l, set().union(*(_ad_kelimeleri(a) for a in adlar))))
    eslesen, eslesmeyen = [], []
    for g in girdiler:
        kel = _ad_kelimeleri(g["ad"])
        ilce = kat(g.get("ilce") or "")
        uyan = []
        for l, lk in adaylar:
            if ilce and ilce not in ("merkez", "batman", "batman merkez") and kat(l.get("ilce")) != ilce:
                continue
            if any(a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))) for a in kel for b in lk):
                uyan.append(l)
        if len(uyan) == 1:
            eslesen.append({"anahtar": uyan[0]["anahtar"], "tip": g.get("tip"), "fiyat": g.get("fiyat")})
        else:
            eslesmeyen.append(g["ad"] + (f", {g['ilce']}" if g.get("ilce") else ""))
    return eslesen, eslesmeyen

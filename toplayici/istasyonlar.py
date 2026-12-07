"""Bir ildeki tüm şarj istasyonları — EPDK'nın herkese açık istasyon listesinden.

Kaynak: https://apigateway.epdk.gov.tr/sarjIstasyonlari (EPDK lisanslı tüm istasyonlar; ad, işletmeci,
marka, soket tipi/gücü, adres, koordinat). İl süzgeci yok → hepsi indirilir (~16 MB, 5–10 sn), adresi
"… / BATMAN" ile bitenler alınır. Aynı yerdeki istasyonlar (ör. AVM otoparkındaki 4 firma) tek konumda toplanır.
"""
import json, math, re, urllib.request

from firmalar import epdk_firma

EPDK_URL = "https://apigateway.epdk.gov.tr/sarjIstasyonlari/"
IL = "BATMAN"
IL_KUTU = (37.40, 40.70, 38.60, 41.95)     # Batman ili kaba sınırı: enlem_min, boylam_min, enlem_max, boylam_max
GRUP_M = 200                               # bu kadar metre içindeki istasyonlar aynı konum sayılır


def epdk_indir(timeout=120):
    """EPDK listesinin tamamı (list[dict]). Servis GET isteğinde JSON gövde bekliyor; boş gövde = süzgeçsiz."""
    req = urllib.request.Request(EPDK_URL, data=b"{}", method="GET", headers={
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "sarj-fiyatlari/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    rows = d.get("data")
    if not isinstance(rows, list) or len(rows) < 1000:
        raise ValueError(f"EPDK listesi beklenenden kısa geldi ({len(rows or [])} kayıt)")
    return rows


def _buyuk(s):
    return (s or "").replace("i", "İ").replace("ı", "I").upper()


_INGILIZCE = {"SOIL": "Soil", "OIL": "Oil", "CITY": "City", "SERVICE": "Service", "LIFE": "Life", "PRIME": "Prime"}


def _bas_harf(s):
    """TÜMÜ BÜYÜK yazılmış adı Türkçe başlık düzenine çevirir; 2–3 harfli kısaltmalar (AVM, PTT) kalır."""
    if not s or any(ch.islower() for ch in s):
        return s
    def kelime(w):
        if w in _INGILIZCE:                       # İngilizce kelime: I → ı yapılmaz ("SOIL" → "Soil", "Soıl" değil)
            return _INGILIZCE[w]
        if len(w) <= 3 and w.isalpha() and w not in ("VE", "İLE"):
            return w
        k = w.replace("I", "ı").replace("İ", "i").lower()
        return k[:1].replace("i", "İ").upper() + k[1:]
    return " ".join(kelime(w) for w in s.split())


_ON_EK = re.compile(r"^(?:ASTORŞARJ|ASPLUS|Otojet\s*-|Turuncu Mühendislik)\s*", re.I)


def ad_temizle(ad):
    s = re.sub(r"[_\s]+", " ", ad or "").strip()
    s = _ON_EK.sub("", s)
    s = re.sub(r",\s*(?:Batman\s+)?Merkez\b.*$", "", s, flags=re.I)        # "Kofan, Batman Merkez - AC"
    s = re.sub(r",\s*Batman$", "", s, flags=re.I)
    s = re.sub(r"\s*[-–]?\s*Merkez\s*/\s*BATMAN$", "", s, flags=re.I)        # "…İstasyonu-Merkez/BATMAN"
    s = re.sub(r"\s*[-–]\s*\d+$|\s+[\d,]+$", "", s)                         # "Mim Ada-1", "Hibrit 1", "garden sitesi 1,2,3"
    if len(s.split()) > 1 and not re.match(r"(?i)batman\s+park\b", s):   # "BATMAN NOVA PARK" → "Nova Park"
        s = re.sub(r"^Batman\s+", "", s, flags=re.I)
    s = _bas_harf(s.strip(" -–,"))
    return s[:1].upper() + s[1:] if s else (ad or "").strip()


def _katla(s):
    s = (s or "").replace("I", "ı").replace("İ", "i").lower()
    for a, b in zip("çğıöşü", "cgiosu"):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", s)


def mesafe_m(a, b):
    """İki (enlem, boylam) arası kuş uçuşu metre."""
    r = 6371000
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _kutuda(la, lo, kutu=IL_KUTU):
    return la is not None and lo is not None and kutu[0] <= la <= kutu[2] and kutu[1] <= lo <= kutu[3]


def il_istasyonlari(rows, il=IL):
    """EPDK kayıtlarından ildeki istasyonlar (sadeleştirilmiş)."""
    son_ek = re.compile(rf"(\S+)\s*/\s*{re.escape(_buyuk(il))}\s*$")
    out = []
    for r in rows:
        adres = re.sub(r"\s+", " ", r.get("adres") or "").strip()
        m = son_ek.search(_buyuk(adres))
        if not m:
            continue
        ilce_b = m.group(1)
        ilce = _bas_harf(ilce_b) if ilce_b != "MERKEZ" else "Merkez"
        # adresteki ilçe adını orijinal yazılışıyla al
        mm = re.search(r"(\S+)\s*/\s*\S+\s*$", adres)
        if mm and _buyuk(mm.group(1)) == ilce_b:
            ilce = mm.group(1)
        kisa_adres = re.sub(r"\s*\S+\s*/\s*\S+\s*$", "", adres).strip(" ,")
        try:
            la, lo = float(r.get("enlem")), float(r.get("boylam"))
        except (TypeError, ValueError):
            la = lo = None
        soketler = []
        for s in r.get("soketler") or []:
            if not isinstance(s, dict):
                continue
            try:
                guc = float(str(s.get("soketGucu") or "0").replace(",", "."))
            except ValueError:
                guc = 0
            soketler.append({"tip": (s.get("soketTipi") or "").upper(), "tur": s.get("soketTuru") or "", "guc": guc})
        out.append({
            "no": r.get("sarjIstasyonuNo"), "ad": (r.get("sarjIstasyonuAdi") or "").strip(),
            "marka": (r.get("marka") or "").strip(), "firma": epdk_firma(r.get("marka")),
            "unvan": r.get("sarjAgiIsletmecisiUnvan") or "",
            "halka": (r.get("hizmetSekli") or "").upper() != "OZEL",
            "adres": kisa_adres, "ilce": ilce, "enlem": la, "boylam": lo, "soketler": soketler,
            "konum_not": None,
        })
    # Koordinatı il dışına düşen kayıt (yazım hatası): aynı adresteki başka istasyonun konumunu kullan
    for x in out:
        if _kutuda(x["enlem"], x["boylam"]):
            continue
        es = [y for y in out if y is not x and _kutuda(y["enlem"], y["boylam"])
              and _katla(y["adres"]) == _katla(x["adres"])]
        if es:
            x["enlem"], x["boylam"] = es[0]["enlem"], es[0]["boylam"]
            x["konum_not"] = "EPDK kaydındaki koordinat hatalı; aynı adresteki istasyonun konumu kullanıldı."
        else:
            x["enlem"] = x["boylam"] = None
            x["konum_not"] = "EPDK kaydındaki koordinat hatalı; haritada gösterilemiyor."
    return out


def _firma_ozeti(istler):
    ac = [s for i in istler for s in i["soketler"] if s["tip"] == "AC"]
    dc = [s for i in istler for s in i["soketler"] if s["tip"] == "DC"]
    adlar = []
    for i in istler:
        a = ad_temizle(i["ad"])
        if a not in adlar:
            adlar.append(a)
    return {
        "marka": istler[0]["marka"], "firma": istler[0]["firma"], "unvan": istler[0]["unvan"],
        "istasyon": len(istler), "adlar": adlar, "nolar": [i["no"] for i in istler],
        "halka": any(i["halka"] for i in istler), "ozel": any(not i["halka"] for i in istler),
        "ac_sayi": len(ac), "ac_guc": max((s["guc"] for s in ac), default=0),
        "dc_sayi": len(dc), "dc_guc": max((s["guc"] for s in dc), default=0),
    }


def grupla(istasyonlar, esik_m=GRUP_M):
    """Yakın istasyonları konumlarda toplar. Her konum: ad, ilçe, adres, koordinat, içindeki firmalar."""
    kumeler = []
    for x in sorted(istasyonlar, key=lambda i: (i["enlem"] is None, -(len(i["soketler"])))):
        hedef = None
        if x["enlem"] is not None:
            for k in kumeler:
                if k["merkez"] and mesafe_m(k["merkez"], (x["enlem"], x["boylam"])) <= esik_m:
                    hedef = k
                    break
        if hedef is None:
            hedef = {"merkez": (x["enlem"], x["boylam"]) if x["enlem"] is not None else None, "ist": []}
            kumeler.append(hedef)
        hedef["ist"].append(x)

    out = []
    for n, k in enumerate(kumeler, 1):
        ist = k["ist"]
        # konum adı: temizlenmiş adlar içinde en sık geçeni (eşitlikte uzun olanı)
        sayac, ornek = {}, {}
        for i in ist:
            a = ad_temizle(i["ad"])
            key = _katla(a)
            sayac[key] = sayac.get(key, 0) + 1
            if key not in ornek or (ornek[key].isupper() and not a.isupper()):
                ornek[key] = a
        sirali = sorted(sayac, key=lambda kk: (-sayac[kk], -len(kk)))
        ad = ornek[sirali[0]]
        diger_adlar = [ornek[kk] for kk in sirali[1:]]
        firmalar = {}
        for i in ist:
            firmalar.setdefault(_katla(i["marka"]) or "?", []).append(i)
        fl = [_firma_ozeti(v) for v in firmalar.values()]
        fl.sort(key=lambda f: (-f["dc_guc"], -f["ac_sayi"]))
        konumlu = [i for i in ist if i["enlem"] is not None]
        la = round(sum(i["enlem"] for i in konumlu) / len(konumlu), 6) if konumlu else None
        lo = round(sum(i["boylam"] for i in konumlu) / len(konumlu), 6) if konumlu else None
        adres = min((i["adres"] for i in ist), key=lambda a: (len(a) < 12, -len(a.split())))
        out.append({
            "id": n, "ad": ad, "diger_adlar": diger_adlar, "ilce": ist[0]["ilce"], "adres": adres,
            "enlem": la, "boylam": lo, "firmalar": fl,
            "halka": any(i["halka"] for i in ist), "ozel": all(not i["halka"] for i in ist),
            "ac_sayi": sum(f["ac_sayi"] for f in fl), "dc_sayi": sum(f["dc_sayi"] for f in fl),
            "max_guc": max([f["dc_guc"] for f in fl] + [f["ac_guc"] for f in fl] + [0]),
            "istasyon": len(ist),
            "konum_not": next((i["konum_not"] for i in ist if i["konum_not"]), None),
        })
    out.sort(key=lambda o: (o["ozel"], o["ilce"] != "Merkez", o["ilce"], o["ad"]))
    gorulen = {}
    for n, o in enumerate(out, 1):
        o["id"] = n
        k = _katla(o["ad"])
        gorulen[k] = gorulen.get(k, 0) + 1
        if gorulen[k] > 1:                       # aynı adlı ikinci konum: "Otoyurt 2"
            o["ad"] += f" {gorulen[k]}"
    return out


def topla(il=IL, timeout=120):
    """{'il', 'istasyon_sayisi', 'halka_sayisi', 'lokasyonlar': [...], 'markalar': {...}}"""
    rows = epdk_indir(timeout)
    ist = il_istasyonlari(rows, il)
    if not ist:
        raise ValueError(f"EPDK listesinde {il} adresli istasyon bulunamadı")
    lok = grupla(ist)
    markalar = {}
    for i in ist:
        m = markalar.setdefault(i["marka"], {"marka": i["marka"], "firma": i["firma"], "istasyon": 0,
                                              "halka": 0, "ac": 0, "dc": 0, "unvan": i["unvan"]})
        m["istasyon"] += 1
        m["halka"] += 1 if i["halka"] else 0
        m["ac"] += sum(1 for s in i["soketler"] if s["tip"] == "AC")
        m["dc"] += sum(1 for s in i["soketler"] if s["tip"] == "DC")
    return {
        "il": il, "toplam_epdk": len(rows), "istasyon_sayisi": len(ist),
        "halka_sayisi": sum(1 for i in ist if i["halka"]),
        "lokasyonlar": lok, "markalar": sorted(markalar.values(), key=lambda m: -m["istasyon"]),
    }

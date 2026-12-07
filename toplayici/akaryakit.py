"""Batman akaryakıt fiyatları (Aracım sayfasındaki benzin/motorin/LPG karşılaştırması için).
Birinci kaynak: Opet'in kendi sitesinin kullandığı il fiyat servisi (ilçe ilçe, KDV dahil).
İkinci kaynak: Petrol Ofisi Batman fiyat sayfası (LPG de buradan)."""
import json, re, urllib.request

import okuyucu as O

OPET_URL = "https://api.opet.com.tr/api/fuelprices/prices?ProvinceCode=72"
PO_URL = "https://www.petrolofisi.com.tr/akaryakit-fiyatlari/batman-akaryakit-fiyatlari"
MAKUL = (20.0, 250.0)          # TL/litre — dışındaki değer okuma hatası sayılır


def makul(x):
    return isinstance(x, (int, float)) and MAKUL[0] <= x <= MAKUL[1]


def opet_coz(veri):
    """Opet yanıtı → {"MERKEZ": {"benzin": 75.12, "motorin": 93.99}, …}"""
    out = {}
    for ilce in veri:
        d = {}
        for p in ilce.get("prices", []):
            ad, tutar = O.tr_kucuk(p.get("productName", "")), p.get("amount")
            if not makul(tutar):
                continue
            if "benzin" in ad:
                d["benzin"] = min(d.get("benzin", 999), tutar)
            elif "motorin" in ad or "diesel" in ad:
                d["motorin"] = min(d.get("motorin", 999), tutar)
        if d:
            out[ilce.get("districtName", "?").upper()] = d
    return out


def po_coz(html):
    """Petrol Ofisi sayfası → {"BATMAN": {"benzin": 75.2, "motorin": 94.1, "lpg": 47.44}, …}
    Tablo sırası: V/Max Kurşunsuz 95, V/Max Diesel, Gazyağı, Kalorifer Yakıtı, Fuel Oil, PO/gaz Otogaz;
    her hücrede önce KDV dahil, sonra KDV hariç fiyat yazıyor."""
    yazi = O.metin(html)
    i = yazi.find("Otogaz")
    if i < 0:
        return {}
    out = {}
    hucre = r"(\d{1,3}[.,]\d{2})\s+\d{1,3}[.,]\d{2}\s+TL/(?:LT|KG)\s*\+?KDV"
    for m in re.finditer(r"([A-ZÇĞİÖŞÜ]{3,})\s+" + r"\s+".join([hucre] * 6), yazi[i:]):
        sayi = [float(m.group(k).replace(",", ".")) for k in range(2, 8)]
        d = {"benzin": sayi[0], "motorin": sayi[1], "lpg": sayi[5]}
        out[m.group(1)] = {k: v for k, v in d.items() if makul(v)}
    return out


def oku():
    """→ {"benzin", "motorin", "lpg", "kaynak", "ilceler": {...}}; hiçbir kaynak okunamazsa hata fırlatır."""
    sonuc, kaynaklar, hatalar = {}, [], []
    try:
        req = urllib.request.Request(OPET_URL, headers={"User-Agent": O.UA, "Accept": "application/json"})
        opet = opet_coz(json.loads(urllib.request.urlopen(req, timeout=20).read()))
        if opet.get("MERKEZ"):
            sonuc.update(opet["MERKEZ"])
            sonuc["ilceler"] = opet
            kaynaklar.append("Opet")
    except Exception as e:
        hatalar.append(f"Opet: {e}")
    try:
        _, html = O.indir(PO_URL, timeout=20)
        po = po_coz(html)
        merkez = po.get("BATMAN") or po.get("MERKEZ") or {}
        if merkez.get("lpg"):
            sonuc["lpg"] = merkez["lpg"]
            kaynaklar.append("Petrol Ofisi")
        for k in ("benzin", "motorin"):
            if k not in sonuc and merkez.get(k):
                sonuc[k] = merkez[k]
                if "Petrol Ofisi" not in kaynaklar:
                    kaynaklar.append("Petrol Ofisi")
    except Exception as e:
        hatalar.append(f"Petrol Ofisi: {e}")
    if not sonuc.get("benzin") and not sonuc.get("motorin"):
        raise RuntimeError("; ".join(hatalar) or "akaryakıt fiyatı bulunamadı")
    sonuc["kaynak"] = " + ".join(kaynaklar)
    return sonuc

"""Erişim testi: Batman projesinin her kaynağı bu makineden (GitHub sunucusu ya da PC) okunabiliyor mu?
Kullanım: python erisim_testi.py   → ekrana ve (varsa) $GITHUB_STEP_SUMMARY'ye tablo yazar, erisim.json üretir."""
import datetime as dt, json, os, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))
import bankalar as B
import istasyonlar as I
import okuyucu as O
import guncelle as G
from firmalar import FIRMALAR

BATMAN_FIRMALARI = ["checkpoint", "turuncu", "trugo", "fastgo", "promaster", "otopriz", "zes", "esarj", "tuvturk",
                    "astor", "otojet", "sarjmatik", "asplus", "voltrun", "wat"]
satirlar = []          # (grup, ad, durum, ayrıntı, sn)


def olc(grup, ad, is_, ozet):
    t = time.time()
    try:
        r = is_()
        durum, ayr = ozet(r)
    except Exception as e:
        durum, ayr = "HATA", G.kisa_hata(e)
    satirlar.append((grup, ad, durum, ayr, round(time.time() - t, 1)))


def fiyat_ozet(r):
    if r.get("yontem") in ("araclo", "yok"):
        return "atlandı", "fiyat zaten " + ("Araclo'dan" if r["yontem"] == "araclo" else "yalnız uygulamada")
    if r.get("ac") or r.get("dc"):
        return "OK", f"AC {G.fiyat_metni(r.get('ac'))} · DC {G.fiyat_metni(r.get('dc'))} · {r.get('yontem')}"
    return "OKUNAMADI", r.get("hata") or "?"


def kmp_ozet(r):
    if r.get("kmp_not"):
        return "OK", r["kmp_not"][:60]
    return ("OK" if r.get("kmp_url") else "—"), f"{len(r.get('kampanyalar', []))} kampanya"


def opet():
    req = urllib.request.Request("https://api.opet.com.tr/api/fuelprices/prices?ProvinceCode=72",
                                 headers={"User-Agent": O.UA if hasattr(O, "UA") else "Mozilla/5.0"})
    d = json.loads(urllib.request.urlopen(req, timeout=20).read())
    m = [x for x in d if x["districtName"] == "MERKEZ"][0]
    return {p["productName"]: p["amount"] for p in m["prices"]}


def main():
    bugun = dt.date.today()
    tp = G.Toplayici(tempfile.mkdtemp())
    firmalar = [f for f in FIRMALAR if f["id"] in BATMAN_FIRMALARI]
    try:
        with ThreadPoolExecutor(8) as ex:
            isler = []
            for f in firmalar:
                isler.append(ex.submit(olc, "Firma fiyatı", f["ad"], lambda f=f: tp.fiyat(f), fiyat_ozet))
                if f.get("kampanya"):
                    isler.append(ex.submit(olc, "Firma kampanyası", f["ad"], lambda f=f: tp.kampanya(f), kmp_ozet))
            isler.append(ex.submit(olc, "İstasyonlar", "EPDK", lambda: I.topla(I.IL),
                                   lambda r: ("OK", f"{r['istasyon_sayisi']} istasyon, {len(r['lokasyonlar'])} konum")))
            isler.append(ex.submit(olc, "İkinci kaynak", "Araclo", O.araclo_oku,
                                   lambda r: ("OK", f"{len(r.get('firmalar', {}))} firma, tarih {r.get('tarih')}")))
            isler.append(ex.submit(olc, "Akaryakıt", "Opet (Batman)", opet,
                                   lambda r: ("OK", ", ".join(f"{k} {v}" for k, v in r.items()))))
            isler.append(ex.submit(olc, "Akaryakıt", "Petrol Ofisi (Batman)",
                                   lambda: O.indir("https://www.petrolofisi.com.tr/akaryakit-fiyatlari/batman-akaryakit-fiyatlari"),
                                   lambda r: ("OK" if "BATMAN" in r[1] else "İÇERİK YOK", f"{len(r[1]) // 1024} KB")))
            isler.append(ex.submit(olc, "Banka", "Tüm bankalar (toplu)", lambda: B.topla(bugun, 90), banka_ozet))
            for i in isler:
                i.result()
    finally:
        tp.kapat()
    yazdir()


def banka_ozet(r):
    for t in r["taranan"]:
        ad = t["grup"] + (f" · {t['kart']}" if t.get("kart") else "")
        if t.get("okunamaz"):
            durum = "atlandı"
        elif t.get("hata"):
            durum = "HATA"
        else:
            durum = "OK"
        satirlar.append(("Banka", ad, durum, t.get("hata") or f"{t.get('bulunan', 0)} aday", 0))
    g = sum(1 for k in r["kampanyalar"] if not k.get("bitti"))
    return "OK", f"{len(r['kampanyalar'])} kampanya ({g} güncel)"


def yazdir():
    sira = ["İstasyonlar", "Firma fiyatı", "Firma kampanyası", "Banka", "İkinci kaynak", "Akaryakıt"]
    satirlar.sort(key=lambda s: (sira.index(s[0]) if s[0] in sira else 9, s[1]))
    md = ["| Kaynak | Ad | Durum | Ayrıntı | sn |", "|---|---|---|---|---|"]
    for g, ad, d, a, sn in satirlar:
        md.append(f"| {g} | {ad} | {d} | {str(a).replace('|', '/')} | {sn} |")
        print(f"{g:18} {ad:30} {d:10} {sn:5} {a}")
    sayac = {}
    for s in satirlar:
        sayac[s[2]] = sayac.get(s[2], 0) + 1
    print("\nÖzet:", sayac)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## Erişim testi\n\n" + "\n".join(md) + f"\n\nÖzet: {sayac}\n")
    (KOK / "erisim.json").write_text(json.dumps(satirlar, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

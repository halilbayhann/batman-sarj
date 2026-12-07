"""Batman Şarj veri toplayıcı.

GitHub sunucusunda günde 3 kez (ve elle) çalışır; PC'de de çalışabilir.
Çıktılar:
  docs/veri/veri.json    uygulamanın gösterdiği her şey (yalnız veri değişince değişir)
  docs/veri/durum.json   son çalıştırma: zaman, kaynakların durumu (her çalıştırmada değişir)
  toplayici/durum/*.json iç kayıtlar: fiyat geçmişi, ilk görülme tarihleri, istasyon önbelleği, bildirilen sorunlar

Kullanım:
  python topla.py              topla ve yaz
  python topla.py --pc         yalnız GitHub'dan okunamayan firmaların fiyatını oku → toplayici/durum/pc_fiyat.json
Çıkış kodu her zaman 0'dır (sayfa yayınlansın); yeni bir sorun çıktıysa durum.json'da "yeni_sorun": true olur.
"""
import argparse, datetime as dt, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))
import akaryakit as A
import bankalar as B
import guncelle as G
import indirim as IN
import istasyonlar as I
import okuyucu as O
from firmalar import FIRMALAR

PROJE = KOK.parent
DOCS_VERI = PROJE / "docs" / "veri"
DURUM = KOK / "durum"
FID = {f["id"]: f for f in FIRMALAR}

ISTASYON_TAZELIK_SAAT = 20     # EPDK listesi günde bir kez yeter (16 MB; sık istek 429)
ISTASYON_DUSUS_ORANI = 0.7     # yeni liste öncekinin %70'inden azsa şüpheli → eski liste
FIYAT_ARALIGI = (3.0, 40.0)    # TL/kWh — dışı okuma hatası
FIYAT_SICRAMA = 0.40           # son bilinen fiyattan %40'tan fazla fark → doğrulanana kadar eski fiyat
PC_ESKI_GUN = 14               # PC'den gelen fiyat bundan eskiyse "eski" sayılır
YENI_ISTASYON_GUN = 30
YENI_KAMPANYA_GUN = 10
DEGISIM_GUN = 30
GECMIS_SINIRI = 120


def simdi():
    return dt.datetime.now().replace(microsecond=0)


def oku_json(yol, varsayilan):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except Exception:
        return varsayilan


def yaz_json(yol, veri, girintili=True):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    metin = json.dumps(veri, ensure_ascii=False, indent=1 if girintili else None, separators=None if girintili else (",", ":"))
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(metin + "\n", encoding="utf-8")
    os.replace(gecici, yol)


def yas_gun(iso, an):
    try:
        return (an - dt.datetime.fromisoformat(iso)).total_seconds() / 86400
    except Exception:
        return 9999


# ───────────────────────── doğrulama ─────────────────────────
def fiyat_makul(a):
    return a is None or (isinstance(a, list) and len(a) == 2 and FIYAT_ARALIGI[0] <= a[0] <= a[1] <= FIYAT_ARALIGI[1])


def sicrama(eski, yeni):
    """Son bilinen fiyattan aşırı fark var mı? (ör. üyelik ücretini fiyat sanmak)"""
    if not eski or not yeni:
        return False
    return abs(yeni[1] - eski[1]) / eski[1] > FIYAT_SICRAMA


def ayni_fiyat(x, y):
    """İki kaynak aynı fiyatı mı söylüyor (%2 pay)?"""
    return bool(x and y) and abs(x[1] - y[1]) <= 0.02 * y[1]


# ───────────────────────── istasyonlar ─────────────────────────
def istasyonlar(an, zorla=False):
    """→ (il verisi, kaynak durumu). Önbellek tazeyse EPDK'ya gidilmez; yeni liste şüpheliyse eskisi kullanılır."""
    yol = DURUM / "istasyonlar_batman.json"
    onceki = oku_json(yol, None)
    if onceki and not zorla and yas_gun(onceki.get("tarih"), an) * 24 < ISTASYON_TAZELIK_SAAT:
        onceki["eski"] = False
        return onceki, {"durum": "ok", "ayrinti": f"{onceki['istasyon_sayisi']} istasyon (bugün indirilen liste)", "tarih": onceki["tarih"]}
    try:
        try:
            d = I.topla(I.IL)
        except Exception as e:
            if "429" not in str(e):
                raise
            time.sleep(8)
            d = I.topla(I.IL)
        if onceki and d["istasyon_sayisi"] < onceki.get("istasyon_sayisi", 0) * ISTASYON_DUSUS_ORANI:
            onceki["eski"] = True
            return onceki, {"durum": "eski", "tarih": onceki.get("tarih"),
                            "ayrinti": f"EPDK listesi şüpheli ({onceki['istasyon_sayisi']} → {d['istasyon_sayisi']} istasyon); önceki liste gösteriliyor"}
        d["tarih"], d["eski"] = an.isoformat(), False
        yaz_json(yol, d)
        return d, {"durum": "ok", "ayrinti": f"{d['istasyon_sayisi']} istasyon, {len(d['lokasyonlar'])} konum", "tarih": d["tarih"]}
    except Exception as e:
        if onceki:
            onceki["eski"] = True
            return onceki, {"durum": "eski", "ayrinti": f"EPDK'ya ulaşılamadı ({G.kisa_hata(e)}); kayıtlı liste", "tarih": onceki.get("tarih")}
        raise


def lok_anahtari(l):
    """Konumun kalıcı kimliği: içindeki EPDK istasyon numaralarının en küçüğü (sıra numarası değişebilir)."""
    nolar = sorted(n for lf in l["firmalar"] for n in lf.get("nolar", []))
    return nolar[0] if nolar else f"{l['ad']}|{l.get('enlem')}|{l.get('boylam')}"


# ───────────────────────── indirimler ─────────────────────────
def istasyonlari_bagla(ind, lokasyonlar, fid):
    """Firma kampanyasındaki il il listenin Batman satırlarını haritadaki konumların kalıcı anahtarına çevirir."""
    if not ind or "batman" not in ind:
        return
    eslesen, eslesmeyen = IN.istasyon_eslestir(ind.pop("batman"), lokasyonlar, fid)
    ind["istasyonlar"] = sorted({e["anahtar"] for e in eslesen})
    fiyatli = {e["anahtar"]: {"tip": e["tip"], "fiyat": e["fiyat"]} for e in eslesen if e.get("fiyat")}
    if fiyatli:
        ind["istasyon_fiyat"] = fiyatli
    if eslesmeyen:
        ind["eslesmeyen"] = eslesmeyen


def indirim_ozeti(firmalar, banka_kmp):
    """Kaynak durumu satırı: kaç kampanyanın koşulu okundu, eşleşmeyen istasyon var mı → (durum, ayrıntı)."""
    nf = sum(1 for f in firmalar for k in f["kampanyalar"] if k.get("indirim"))
    kartlar = [k for k in banka_kmp if k.get("tur") == "kart" and not k.get("bitti")]
    nb = sum(1 for k in kartlar if (k.get("indirim") or {}).get("kapsam") in ("tum", "liste"))
    pdf = sum(1 for k in kartlar if (k.get("indirim") or {}).get("liste_kaynak") == "pdf")
    eslesmeyen = [f"{f['ad']}: {a}" for f in firmalar for k in f["kampanyalar"] for a in (k.get("indirim") or {}).get("eslesmeyen", [])]
    ayrinti = f"{nf} firma kampanyası, {nb}/{len(kartlar)} kart kampanyasının koşulu okundu"
    if pdf:
        ayrinti += f" ({pdf} firma listesi PDF'ten)"
    if IN.pypdf is None and any(IN.LISTELI_RE.search(f"{k['baslik']} {k.get('ozet', '')}") for k in kartlar):
        ayrinti += "; PDF okuyucu kurulu değil, PDF'teki firma listeleri okunmadı"
    if eslesmeyen:
        ayrinti += "; haritada eşleşmeyen indirimli istasyon: " + ", ".join(eslesmeyen)
    return ("kismen" if eslesmeyen else "ok"), ayrinti


# ───────────────────────── firma fiyatı birleştirme ─────────────────────────
def firma_kaydi(f, r, a, araclo_tarih, pc, gecmis, an):
    """GitHub'da okunan (r) → PC'de okunan (pc) → Araclo (a) → son bilinen sırasıyla fiyatı seçer."""
    son = (gecmis.get(f["id"]) or [{}])[-1]
    son_fiyat = {"ac": son.get("ac"), "dc": son.get("dc")}
    k = {"id": f["id"], "ad": f["ad"], "not": f.get("not", ""), "fiyat_url": f["fiyat_url"],
         "ac": None, "dc": None, "durum": "hata", "kaynak_tarih": None, "kanit": None, "hata": None, "uyari": None,
         "araclo": {"ac": a["ac"], "dc": a["dc"], "link": a["link"], "tarih": araclo_tarih} if a else None,
         "ac_yok": f["fiyat_mod"] not in ("araclo", "yok") and not f.get("ac")}
    adaylar = []
    if r.get("ac") or r.get("dc"):
        adaylar.append(("site", r.get("ac"), r.get("dc"), an.isoformat(), r.get("kanit"), r.get("hata")))
    if pc and (pc.get("ac") or pc.get("dc")):
        # GitHub o firmayı PC okumasından SONRA farklı bir fiyatla okumuşsa PC kaydı bayattır
        bayat = (son.get("son") and pc.get("t") and pc["t"] < son["son"]
                 and (pc.get("ac"), pc.get("dc")) != (son.get("ac"), son.get("dc")))
        if not bayat:
            adaylar.append(("pc", pc.get("ac"), pc.get("dc"), pc.get("t"), pc.get("kanit"), None))
    for kaynak, ac, dc, t, kanit, eksik in adaylar:
        if not (fiyat_makul(ac) and fiyat_makul(dc)):
            k["uyari"] = f"Okunan değer makul değil (AC {G.fiyat_metni(ac)}, DC {G.fiyat_metni(dc)}); kullanılmadı"
            continue
        yeni = {"ac": ac, "dc": dc}
        atlayan = [tip for tip in ("ac", "dc") if sicrama(son_fiyat[tip], yeni[tip])]
        dogrulandi = bool(a) and all(ayni_fiyat(a.get(tip), yeni[tip]) for tip in atlayan)   # Araclo da aynısını söylüyor
        if yas_gun(son.get("son"), an) < 30 and atlayan and not dogrulandi:
            k["uyari"] = (f"Yeni okunan fiyat olağan dışı (AC {G.fiyat_metni(ac)}, DC {G.fiyat_metni(dc)}); "
                          "doğrulanana kadar önceki fiyat gösteriliyor")
            continue
        # GitHub'da okunan fiyatın okunma anı her çalıştırmada değişir → veri.json'a yazılmaz (durum.json'da);
        # PC'den gelenin tarihi sabittir ve "bilgisayardan, 2 gün önce" diye gösterilir
        k.update(ac=ac, dc=dc, kanit=kanit, hata=eksik,
                 kaynak_tarih=None if kaynak == "site" else t,
                 durum="site" if kaynak == "site" or yas_gun(t, an) <= PC_ESKI_GUN else "eski",
                 kaynak="bilgisayar" if kaynak == "pc" else "site")
        G.gecmise_ekle(gecmis, f["id"], ac, dc, "site", t)
        k["fiyat_tarihi"] = gecmis[f["id"]][-1]["t"]           # bu fiyat ne zamandan beri geçerli
        return k
    k["hata"] = r.get("hata")
    if f["fiyat_mod"] == "yok":
        k.update(durum="yok", hata=None)
    elif a and (a["ac"] or a["dc"]) and fiyat_makul(a["ac"]) and fiyat_makul(a["dc"]):
        k.update(ac=a["ac"], dc=a["dc"], durum="araclo", kaynak="araclo", kaynak_tarih=araclo_tarih)
        if f["fiyat_mod"] == "araclo":
            k["hata"] = None
            G.gecmise_ekle(gecmis, f["id"], a["ac"], a["dc"], "araclo", an.isoformat())
    elif son.get("ac") or son.get("dc"):
        k.update(ac=son.get("ac"), dc=son.get("dc"), durum="eski", kaynak=son.get("k"), kaynak_tarih=son.get("son"))
    return k


# ───────────────────────── yenilikler ─────────────────────────
def yenileri_isaretle(il, kampanyalar, ilk, an):
    """İlk görülme tarihlerini günceller; son günlerde ilk kez görülen istasyon/kampanyaya "yeni" der.
    İlk çalıştırmada her şey "başlangıç" sayılır (yeni değil)."""
    bugun = an.date().isoformat()
    ilk_calisma = not ilk.get("baslangic")
    ilk.setdefault("baslangic", bugun)
    ilk.setdefault("istasyon", {})
    ilk.setdefault("kampanya", {})

    def yeni_mi(tarih, gun):
        return (not ilk_calisma and tarih > ilk["baslangic"]
                and (an.date() - dt.date.fromisoformat(tarih)).days <= gun)

    for l in il.get("lokasyonlar", []):
        en_yeni = None
        for lf in l["firmalar"]:
            for no in lf.get("nolar", []):
                t = ilk["istasyon"].setdefault(no, bugun)
                en_yeni = max(en_yeni or t, t)
        l["yeni"] = bool(en_yeni and yeni_mi(en_yeni, YENI_ISTASYON_GUN))
        l["ilk"] = en_yeni
    for k in kampanyalar:
        anahtar = (k.get("link") or "") + "|" + (k.get("baslik") or "")[:60]
        t = ilk["kampanya"].setdefault(anahtar, bugun)
        k["yeni"] = yeni_mi(t, YENI_KAMPANYA_GUN)
        k["ilk"] = t


# ───────────────────────── sorunlar (e-posta / ileride Telegram) ─────────────────────────
def sorunlar(kaynaklar, firmalar, an):
    """Kullanıcının bilmesi gereken, yedekle karşılanamayan sorunlar."""
    s = []
    for x in kaynaklar:
        if x["durum"] == "hata":
            s.append(f"{x['ad']}: {x['ayrinti']}")
    for f in firmalar:
        if f.get("uyari"):
            s.append(f"{f['ad']}: {f['uyari']}")
        if f["durum"] == "hata":
            s.append(f"{f['ad']} fiyatı hiçbir kaynaktan alınamadı")
        elif f["durum"] == "eski" and yas_gun(f.get("kaynak_tarih"), an) > PC_ESKI_GUN:
            s.append(f"{f['ad']} fiyatı {int(yas_gun(f['kaynak_tarih'], an))} gündür güncellenemedi")
    return sorted(set(s))


# ───────────────────────── PC modu ─────────────────────────
def pc_calistir():
    """GitHub sunucusundan okunamayan firmaların fiyatını bu bilgisayardan okur → durum/pc_fiyat.json"""
    an = simdi()
    son_durum = oku_json(DOCS_VERI / "durum.json", {})
    hedef = [x["id"] for x in son_durum.get("firmalar", []) if x.get("github") in ("hata", "okunamadi")]
    hedef = [fid for fid in hedef if fid in FID and FID[fid]["fiyat_mod"] in ("duz", "tarayici")]
    print("PC'den okunacak firmalar:", ", ".join(hedef) or "(yok)")
    pc = oku_json(DURUM / "pc_fiyat.json", {})
    if not hedef:
        return 0
    tp = G.Toplayici(KOK / "yerel")
    try:
        with ThreadPoolExecutor(4) as ex:
            sonuc = dict(zip(hedef, ex.map(lambda fid: tp.fiyat(FID[fid]), hedef)))
    finally:
        tp.kapat()
    for fid, r in sonuc.items():
        if (r.get("ac") or r.get("dc")) and fiyat_makul(r.get("ac")) and fiyat_makul(r.get("dc")):
            pc[fid] = {"ac": r.get("ac"), "dc": r.get("dc"), "kanit": r.get("kanit"), "t": an.isoformat()}
            print(f"  {FID[fid]['ad']:<16} AC {G.fiyat_metni(r.get('ac')):>12}  DC {G.fiyat_metni(r.get('dc'))}")
        else:
            print(f"  {FID[fid]['ad']:<16} OKUNAMADI: {r.get('hata')}")
    yaz_json(DURUM / "pc_fiyat.json", pc)
    return 0


# ───────────────────────── ana akış ─────────────────────────
def calistir(zorla_istasyon=False):
    t0 = time.time()
    an = simdi()
    bugun = an.date()
    ortam = "github" if os.environ.get("GITHUB_ACTIONS") else "pc"
    gecmis = oku_json(DURUM / "gecmis.json", None)
    if gecmis is None:
        gecmis = oku_json(KOK / "gecmis_baslangic.json", {})
    ilk = oku_json(DURUM / "ilk_gorulme.json", {})
    onceki = oku_json(DOCS_VERI / "veri.json", {})
    onceki_durum = oku_json(DOCS_VERI / "durum.json", {})
    pc = oku_json(DURUM / "pc_fiyat.json", {})
    basari = oku_json(DURUM / "son_basari.json", {})      # banka/akaryakıt en son ne zaman başarıyla okundu
    kaynaklar = []

    def kaynak(ad, tur, durum, ayrinti, tarih=None):
        kaynaklar.append({"ad": ad, "tur": tur, "durum": durum, "ayrinti": ayrinti, "tarih": tarih})

    # 1) istasyonlar → Batman'daki firmalar
    il, d = istasyonlar(an, zorla_istasyon)
    kaynak("EPDK istasyon listesi", "istasyon", d["durum"], d["ayrinti"], d.get("tarih"))
    for l in il["lokasyonlar"]:
        l["anahtar"] = lok_anahtari(l)
        for lf in l["firmalar"]:
            lf.pop("unvan", None)
    for m in il.get("markalar", []):
        m.pop("unvan", None)
    batman_ids = sorted({lf["firma"] for l in il["lokasyonlar"] for lf in l["firmalar"] if lf.get("firma")})
    firmalar = [FID[i] for i in batman_ids if i in FID]
    print(f"{len(il['lokasyonlar'])} konum, {len(firmalar)} firma: {', '.join(f['ad'] for f in firmalar)}", flush=True)

    # 2) fiyat, kampanya, banka, Araclo, akaryakıt — aynı anda
    tp = G.Toplayici(KOK / "yerel")
    sonuc_f, sonuc_k = {}, {}
    try:
        with ThreadPoolExecutor(10) as ex:
            f_banka = ex.submit(B.topla, bugun, 90)
            f_araclo = ex.submit(O.araclo_oku)
            f_yakit = ex.submit(A.oku)
            isf = {f["id"]: ex.submit(tp.fiyat, f) for f in firmalar}
            isk = {f["id"]: ex.submit(tp.kampanya, f) for f in firmalar}
            for f in firmalar:
                try:
                    sonuc_f[f["id"]] = isf[f["id"]].result(timeout=200)
                except Exception as e:
                    sonuc_f[f["id"]] = {"hata": G.kisa_hata(e)}
                try:
                    sonuc_k[f["id"]] = isk[f["id"]].result(timeout=200)
                except Exception as e:
                    sonuc_k[f["id"]] = {"kmp_hata": G.kisa_hata(e)}
            try:
                araclo = f_araclo.result(timeout=90)
                kaynak("Araclo (ikinci kaynak)", "yedek", "ok", f"{len(araclo['firmalar'])} firma", araclo.get("tarih"))
            except Exception as e:
                araclo = None
                kaynak("Araclo (ikinci kaynak)", "yedek", "hata", G.kisa_hata(e))
            try:
                banka = f_banka.result(timeout=200)
            except Exception as e:
                banka = {"kampanyalar": [], "taranan": [], "hata": G.kisa_hata(e)}
            try:
                yakit = f_yakit.result(timeout=90)
                basari["yakit"] = an.isoformat()
                kaynak("Akaryakıt fiyatı", "yakit", "ok", yakit["kaynak"], an.isoformat())
            except Exception as e:
                yakit = onceki.get("akaryakit")
                if yakit:
                    yakit = dict(yakit, eski_tarih=basari.get("yakit"))
                kaynak("Akaryakıt fiyatı", "yakit", "eski" if yakit else "hata",
                       f"okunamadı ({G.kisa_hata(e)})" + ("; son bilinen gösteriliyor" if yakit else ""),
                       basari.get("yakit"))
    finally:
        tp.kapat()

    # 3) firmaları birleştir
    araclo_f = (araclo or {}).get("firmalar", {})
    araclo_tarih = (araclo or {}).get("tarih")
    onceki_firma = {f["id"]: f for f in onceki.get("firmalar", [])}
    cikti_firmalar, firma_durum = [], []
    for f in firmalar:
        r = sonuc_f.get(f["id"], {})
        a = araclo_f.get(f.get("araclo") or "")
        kayit = firma_kaydi(f, r, a, araclo_tarih, pc.get(f["id"]), gecmis, an)
        km = sonuc_k.get(f["id"], {})
        if km.get("kmp_hata") and onceki_firma.get(f["id"]):          # kampanya sayfası açılmadı → önceki liste
            o = onceki_firma[f["id"]]
            km = {"kampanyalar": o.get("kampanyalar", []), "kmp_url": o.get("kmp_url"), "kmp_not": o.get("kmp_not"),
                  "kmp_hata": km["kmp_hata"] + " (önceki liste gösteriliyor)"}
        kayit.update(kampanyalar=km.get("kampanyalar", []), kmp_url=km.get("kmp_url") or (f.get("kampanya") or {}).get("url"),
                     kmp_not=km.get("kmp_not"), kmp_hata=km.get("kmp_hata"))
        for k in kayit["kampanyalar"]:
            istasyonlari_bagla(k.get("indirim"), il["lokasyonlar"], f["id"])
        if f["fiyat_mod"] in ("araclo", "yok"):
            okuma = "atlandi"
        elif r.get("ac") or r.get("dc"):
            okuma = "ok"
        else:
            okuma = "hata"
        fd = {"id": f["id"], "ad": f["ad"], "gosterilen": kayit["durum"], "hata": r.get("hata"), "uyari": kayit.get("uyari")}
        if ortam == "github":
            fd["github"] = okuma
        else:                                     # PC'de tam çalıştırma (deneme): GitHub durumunu koru
            fd["pc"], fd["github"] = okuma, onceki_durum_firma(onceki_durum, f["id"])
        firma_durum.append(fd)
        cikti_firmalar.append(kayit)

    # 4) bankalar: tarama başarısızsa önceki liste
    ob = onceki.get("bankalar")
    if (banka.get("hata") or not banka.get("kampanyalar")) and ob:
        banka = dict(ob, hata=(banka.get("hata") or "hiç kampanya bulunamadı") + " — önceki tarama gösteriliyor",
                     eski_tarih=basari.get("banka"))
        kaynak("Banka kampanyaları", "banka", "eski", banka["hata"], basari.get("banka"))
    elif banka.get("hata"):
        kaynak("Banka kampanyaları", "banka", "hata", banka["hata"])
    else:
        basari["banka"] = an.isoformat()
        banka.pop("eski_tarih", None)
        okunan = [t for t in banka["taranan"] if not t.get("okunamaz")]
        hatali = [t["grup"] for t in okunan if t.get("hata")]
        kaynak("Banka kampanyaları", "banka", "ok" if not hatali else "kismen",
               f"{len(okunan)} banka tarandı, {len(banka['kampanyalar'])} kampanya" + (f"; açılamayan: {', '.join(hatali)}" if hatali else ""),
               an.isoformat())
    banka.pop("haberler", None)
    linkler = {k["link"] for k in banka["kampanyalar"]}
    for x in cikti_firmalar:                     # şarj firmasının kampanyasında banka adı geçiyorsa bankaya da ekle
        for k in x["kampanyalar"]:
            b = B.firma_kampanyasindan(x["ad"], k)
            if b:
                if k.get("indirim"):
                    k["indirim"]["banka"] = True     # kart kampanyası: firmanın kendi indirimi sayılmaz
                if b.get("indirim"):
                    b["indirim"]["firmalar"] = [x["id"]]
            if b and b["link"] not in linkler:
                b["firma"] = x["id"]
                banka["kampanyalar"].append(b)
                linkler.add(b["link"])
            k.pop("_banka_ind", None)
    kaynak("İndirim koşulları", "indirim", *indirim_ozeti(cikti_firmalar, banka["kampanyalar"]), an.isoformat())

    # 5) yenilikler, değişiklikler, geçmiş
    tum_kmp = [k for x in cikti_firmalar for k in x["kampanyalar"]] + banka["kampanyalar"]
    yenileri_isaretle(il, tum_kmp, ilk, an)
    adlar = {f["id"]: f["ad"] for f in firmalar}
    degisim = [d for d in G.son_degisiklikler(gecmis, adlar, an.isoformat(), DEGISIM_GUN) if d["id"] in adlar]
    for x in cikti_firmalar:
        x["gecmis"] = [[g["t"], g.get("ac"), g.get("dc")] for g in gecmis.get(x["id"], [])]
    for fid in list(gecmis):
        del gecmis[fid][:-GECMIS_SINIRI]

    for f in cikti_firmalar:
        if f["kmp_hata"]:
            kaynak(f"{f['ad']} kampanyaları", "kampanya", "eski" if "önceki" in f["kmp_hata"] else "hata", f["kmp_hata"])

    veri = {
        "surum": 1,
        "il": {k: il.get(k) for k in ("il", "istasyon_sayisi", "halka_sayisi", "tarih", "eski", "toplam_epdk", "markalar")},
        "lokasyonlar": il["lokasyonlar"],
        "firmalar": cikti_firmalar,
        # Batman'da olmayan firmaların adları: "Ovolt'ta %20" gibi kampanyanın Batman'da geçmediğini anlamak için
        "diger_firmalar": [{"id": f["id"], "ad": f["ad"]} for f in FIRMALAR if f["id"] not in batman_ids],
        "bankalar": banka,
        "akaryakit": yakit,
        "araclo": {"tarih": araclo_tarih, "url": O.ARACLO_URL},
        "degisiklikler": degisim,
    }
    sorun = sorunlar(kaynaklar, cikti_firmalar, an)
    eski_sorun = set(oku_json(DURUM / "sorunlar.json", []))
    yeni_sorun = sorted(set(sorun) - eski_sorun)
    durum = {
        "calisma": an.isoformat(), "sure_sn": round(time.time() - t0, 1), "ortam": ortam,
        "kaynaklar": kaynaklar, "firmalar": firma_durum, "sorunlar": sorun, "yeni_sorunlar": yeni_sorun,
        "yeni_sorun": bool(yeni_sorun),
    }
    veri = json.loads(json.dumps(veri, ensure_ascii=False))         # karşılaştırma için JSON'a gidip gel
    if karsilastirma(veri) != karsilastirma(onceki):
        veri["tarih"] = an.isoformat()               # verinin en son değiştiği an
        yaz_json(DOCS_VERI / "veri.json", veri, girintili=False)
        durum["veri_degisti"] = True
    durum["veri_tarihi"] = oku_json(DOCS_VERI / "veri.json", {}).get("tarih")
    yaz_json(DOCS_VERI / "durum.json", durum)
    yaz_json(DURUM / "gecmis.json", gecmis)
    yaz_json(DURUM / "ilk_gorulme.json", ilk)
    yaz_json(DURUM / "sorunlar.json", sorun)
    yaz_json(DURUM / "son_basari.json", basari)
    ozet(cikti_firmalar, kaynaklar, sorun, yeni_sorun, durum["sure_sn"])
    return durum


def karsilastirma(v):
    """Verinin "değişti mi" karşılaştırması için oynak alanlar atılmış kopyası
    (ör. Eşarj sayfasındaki alıntı her açılışta değişen bir kod içeriyor)."""
    v = {k: x for k, x in v.items() if k != "tarih"}
    v["firmalar"] = [{k: x for k, x in f.items() if k != "kanit"} for f in v.get("firmalar", [])]
    return v


def onceki_durum_firma(onceki_durum, fid):
    for x in onceki_durum.get("firmalar", []):
        if x["id"] == fid:
            return x.get("github")
    return None


def ozet(firmalar, kaynaklar, sorun, yeni_sorun, sure):
    print()
    for f in firmalar:
        print(f"  {f['ad']:<16} {f['durum']:<7} AC {G.fiyat_metni(f['ac']):>12}  DC {G.fiyat_metni(f['dc']):<12} "
              f"{len(f['kampanyalar'])} kmp  {f.get('uyari') or f.get('hata') or ''}")
    print()
    for k in kaynaklar:
        print(f"  [{k['durum']}] {k['ad']}: {k['ayrinti']}")
    print(f"\n  Süre {sure} sn · sorun {len(sorun)} · yeni sorun {len(yeni_sorun)}")
    for s in yeni_sorun:
        print("  YENİ SORUN:", s)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fp:
            fp.write("## Batman Şarj güncellemesi\n\n| Firma | Durum | AC | DC |\n|---|---|---|---|\n")
            for f in firmalar:
                fp.write(f"| {f['ad']} | {f['durum']} | {G.fiyat_metni(f['ac'])} | {G.fiyat_metni(f['dc'])} |\n")
            fp.write("\n" + "\n".join(f"- **{k['ad']}** ({k['durum']}): {k['ayrinti']}" for k in kaynaklar) + "\n")
            if sorun:
                fp.write("\n### Sorunlar\n" + "\n".join(f"- {s}" for s in sorun) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pc", action="store_true", help="yalnız GitHub'dan okunamayan firmaları oku")
    ap.add_argument("--istasyon-yenile", action="store_true", help="EPDK listesini önbelleğe bakmadan indir")
    a = ap.parse_args()
    if a.pc:
        sys.exit(pc_calistir())
    calistir(a.istasyon_yenile)

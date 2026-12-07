"""Şarj firmalarının güncel fiyat ve kampanyalarını toplayıp Uygulamalar\\Şarj Fiyatları.html'i üretir.

Kullanım:  py guncelle.py            (topla, sayfayı üret, aç)
           py guncelle.py --sessiz   (açmadan)
           py guncelle.py --cikti X.html --veri-klasoru Y   (deneme için başka yere yaz)
"""
import argparse, datetime as dt, json, os, queue, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bankalar as B
import indirim as IN
import istasyonlar as I
import okuyucu as O
from firmalar import FIRMALAR

KOK = Path(__file__).resolve().parent
SABLON = KOK / "sablon.html"
VARSAYILAN_CIKTI = KOK.parent / "Uygulamalar" / "Şarj Fiyatları.html"
KAMPANYA_SINIRI = 8          # firma başına en çok kaç kampanya ayrıntısı okunur
GECMIS_SINIRI = 60           # firma başına saklanan fiyat değişikliği sayısı

_yaz_kilit = threading.Lock()


def yaz(s=""):
    with _yaz_kilit:
        print(s, flush=True)


def kisa_hata(e):
    s = f"{type(e).__name__}: {e}"
    s = re.sub(r"\s+", " ", s)
    if "timed out" in s or "TimeoutError" in s:
        return "Zaman aşımı (site yanıt vermedi)"
    if "getaddrinfo" in s:
        return "Site adresi bulunamadı (internet bağlantısını kontrol edin)"
    m = re.search(r"HTTP Error (\d+)", s)
    if m:
        return f"Site {m.group(1)} hatası verdi"
    return s[:160]


def kanit_birlestir(a, b):
    """AC ve DC alıntıları üst üste biniyorsa tek metin yap."""
    if not a or not b:
        return a or b
    if a in b:
        return b
    if b in a:
        return a
    for x, y in ((a, b), (b, a)):
        for n in range(min(len(x), len(y)) - 1, 9, -1):
            if x.endswith(y[:n]):
                return x + y[n:]
    return a + " … " + b


def fiyat_metni(a):
    if not a:
        return "—"
    f = lambda x: f"{x:.2f}".replace(".", ",")
    return f(a[0]) if a[0] == a[1] else f"{f(a[0])}–{f(a[1])}"


# ───────────────────────── başsız Edge kuyruğu ─────────────────────────
OKU_JS = r"""(async (desenler, sure) => {
  const res = desenler.map(d => new RegExp(d));
  const t0 = Date.now();
  const yazi = () => (document.body ? document.body.innerText : '').replace(/\s+/g, ' ');
  while (Date.now() - t0 < sure) {
    const t = yazi();
    if (res.length ? res.every(r => r.test(t)) : (Date.now() - t0 > 4500 && t.length > 200)) break;
    await new Promise(r => setTimeout(r, 400));
  }
  await new Promise(r => setTimeout(r, 300));
  const links = [...document.querySelectorAll('a[href]')].map(a => [a.href, (a.innerText || '').replace(/\s+/g, ' ').trim()]);
  return {text: yazi(), links};
})"""


class EdgeKuyrugu:
    """Tek bir başsız Edge açar (ilk kullanımda), sayfaları birkaç sekmede aynı anda okur."""

    def __init__(self, profil, sekme_sayisi=1):
        self.profil = profil
        self.sekme_sayisi = sekme_sayisi
        self.kilit = threading.Lock()
        self.havuz = queue.Queue()
        self.t = None
        self.hata = None

    def _baslat(self):
        with self.kilit:
            if self.t or self.hata:
                return
            try:
                from cdp import Tarayici
                self.t = Tarayici(self.profil, hafif=True)
                sekmeler = [self.t.ilk] + [self.t.sekme_ac() for _ in range(self.sekme_sayisi - 1)]
                for s in sekmeler:
                    # Not: Network.enable kullanma — her istek için olay yağdırıp okumayı çok yavaşlatıyor
                    s.call("Emulation.setFocusEmulationEnabled", {"enabled": True})   # arka sekme yavaşlamasın
                    self.havuz.put(s)
            except Exception as e:
                self.hata = kisa_hata(e)

    def oku(self, url, desenler=(), sure=15):
        self._baslat()
        if self.hata:
            raise RuntimeError("Başsız Edge açılamadı: " + self.hata)
        s = self.havuz.get(timeout=150)
        try:
            s.js("window.__eski_sayfa = 1; true", timeout=10)
            s.call("Page.navigate", {"url": url}, timeout=30)
            bas = time.time()
            while time.time() - bas < 12:          # yeni sayfa gelsin; ağır sayfada en çok 12 sn bekle
                try:
                    r = s.js("(typeof window.__eski_sayfa === 'undefined') + '|' + document.readyState", timeout=5)
                    if r and r.startswith("true|") and (not r.endswith("loading") or time.time() - bas > 6):
                        break
                except Exception:
                    pass
                time.sleep(0.3)
            ifade = f"{OKU_JS}({json.dumps(list(desenler))}, {int(sure * 1000)})"
            r = s.js(ifade, timeout=sure + 10)
            return r["text"], [tuple(x) for x in r["links"]]
        finally:
            self.havuz.put(s)

    def kapat(self):
        if self.t:
            self.t.kapat()


# ───────────────────────── toplama ─────────────────────────
class Toplayici:
    def __init__(self, veri_klasoru):
        self.edge = EdgeKuyrugu(str(Path(veri_klasoru) / "edge-profil"))
        self._sayfa = {}
        self._sayfa_kilit = threading.Lock()
        self.bugun = dt.date.today()

    def sayfa(self, url):
        """Aynı sayfayı bir çalıştırmada bir kez indir."""
        with self._sayfa_kilit:
            if url in self._sayfa:
                return self._sayfa[url]
        r = O.indir(url)
        with self._sayfa_kilit:
            self._sayfa[url] = r
        return r

    # ---- fiyat ----
    def fiyat(self, f):
        mod = f["fiyat_mod"]
        if mod in ("araclo", "yok"):
            return {"yontem": mod}
        desenler = [d for d in (f.get("ac"), f.get("dc")) if d]
        hata, yazi, yontem = None, "", None
        if mod == "duz":
            try:
                son, html = self.sayfa(f["fiyat_url"])
                yazi, yontem = (O.json_metin(html) if f.get("json_metin") else O.metin(html)), "site"
            except Exception as e:
                hata = kisa_hata(e)
        ac, ka = O.fiyat_bul(f.get("ac"), yazi)
        dc, kd = O.fiyat_bul(f.get("dc"), yazi)
        tamam = lambda: (not f.get("ac") or ac) and (not f.get("dc") or dc)
        if not tamam() and (mod == "tarayici" or (mod == "duz" and not hata)):
            # JavaScript'le gelen fiyat ya da site yapısı değişmiş: gerçek tarayıcıyla bir kez daha bak
            try:
                yazi, _ = self.edge.oku(f["fiyat_url"], [O.desen_kur(d) for d in desenler],
                                        sure=18 if mod == "tarayici" else 10)
                yontem = "tarayıcı"
                ac2, ka2 = O.fiyat_bul(f.get("ac"), yazi)
                dc2, kd2 = O.fiyat_bul(f.get("dc"), yazi)
                ac, ka = (ac2, ka2) if ac2 else (ac, ka)
                dc, kd = (dc2, kd2) if dc2 else (dc, kd)
            except Exception as e:
                hata = hata or kisa_hata(e)
        if not ac and not dc:
            return {"yontem": yontem, "hata": hata or "Fiyat sayfada bulunamadı (site tasarımı değişmiş olabilir)"}
        kanit = kanit_birlestir(ka, kd)
        eksik = None if tamam() else "Fiyatın bir kısmı okunamadı"
        return {"ac": ac, "dc": dc, "kanit": kanit, "yontem": yontem, "hata": eksik}

    # ---- kampanya ----
    @staticmethod
    def indirim_ekle(a, govde, html=None, taban=None):
        """Kampanyaya okunabilen indirim koşullarını ekler (indirim.py). Banka/kart adı geçen kampanyada banka
        koşulları da okunur (_banka_ind; topla.py banka kampanyası kaydına taşır)."""
        try:
            ind = IN.firma_kosullari(a.get("baslik") or "", govde or "")
            if ind:
                a["indirim"] = ind
            if B.BANKA_ADI_RE.search(f"{a.get('baslik', '')} {a.get('ozet', '')}"):
                bi = IN.banka_kosullari(a.get("baslik") or "", govde or "", html, taban)
                if bi:
                    a["_banka_ind"] = bi
        except Exception:                       # koşul okunamadı: kampanya yine gösterilir, yalnız hesaba katılmaz
            pass
        return a

    def kampanya(self, f):
        k = f.get("kampanya")
        if not k:
            return {"kampanyalar": [], "kmp_url": None, "kmp_not": None}
        if k.get("tekil"):
            son, html = O.indir(k["tekil"])
            d = O.kampanya_detay(k["tekil"], self.bugun, onceden=(son, html))
            govde = d.pop("govde", "")
            d.pop("ozet_govde", None)
            d["link"] = k["tekil"]
            return {"kampanyalar": [self.indirim_ekle(d, govde, html, son)], "kmp_url": k["tekil"], "kmp_not": None}
        if k.get("cumle"):
            son, html = self.sayfa(f["fiyat_url"])
            out = O.cumle_kampanyalari(O.metin(html, ana=True, nokta=True), f["fiyat_url"], self.bugun)
            return {"kampanyalar": [self.indirim_ekle(a, a["baslik"]) for a in out], "kmp_url": f["fiyat_url"], "kmp_not": None}
        url = k["url"]
        if k.get("mod") == "yalniz_baglanti":
            return {"kampanyalar": [], "kmp_url": url,
                    "kmp_not": "Sitede ayrı kampanya listesi yok; duyurular mobil uygulamada."}
        if k.get("mod") == "tarayici":
            yazi, links = self.edge.oku(url, [], sure=12)
        else:
            son, html = self.sayfa(url)
            yazi, links = O.metin(html), O.baglantilar(html, son)
        if k.get("yok_ifadesi") and k["yok_ifadesi"].lower() in yazi.lower():
            return {"kampanyalar": [], "kmp_url": url, "kmp_not": "Şu an süren kampanya yok (firmanın sitesinde yazıyor)."}
        gorulen, adaylar = set(), []
        for href, yazi_a in links:
            href = href.split("#")[0].rstrip()
            if not re.search(k.get("desen", r"$^"), href) or href in gorulen:
                continue
            if k.get("suzgec") and not re.search(k["suzgec"], yazi_a + " " + href, re.I):
                continue
            gorulen.add(href)
            tarihler = O.tarihleri_bul(yazi_a, self.bugun)
            adaylar.append({
                "baslik": O.baslik_temizle(yazi_a)[:140], "ozet": "", "link": href,
                "bas": min(tarihler).isoformat() if tarihler else None,
                "bit": max(tarihler).isoformat() if tarihler else None,
                "bitti": bool(O.BITTI_RE.search(yazi_a)),
            })
            if len(adaylar) >= KAMPANYA_SINIRI:
                break
        if k.get("detay") and adaylar:
            def ayrinti(a):
                try:
                    son, html = O.indir(a["link"])
                    d = O.kampanya_detay(a["link"], self.bugun, onceden=(son, html))
                except Exception:
                    return self.indirim_ekle(a, "")
                if d["baslik"] and (len(a["baslik"]) < 8 or len(a["baslik"]) > 100):
                    a["baslik"] = d["baslik"]
                a["ozet"], a["ozet_govde"] = d["ozet"], d["ozet_govde"]
                if not a["bit"]:
                    a["bas"], a["bit"] = d["bas"], d["bit"]
                a["bitti"] = a["bitti"] or d["bitti"]
                return self.indirim_ekle(a, d["govde"], html, son)
            with ThreadPoolExecutor(4) as ex:
                adaylar = list(ex.map(ayrinti, adaylar))
            # Sitenin her sayfada aynı olan genel açıklaması → sayfa gövdesinden alınan özete geç
            sayac = {}
            for a in adaylar:
                sayac[a["ozet"]] = sayac.get(a["ozet"], 0) + 1
            for a in adaylar:
                if a["ozet"] and sayac[a["ozet"]] > 1:
                    a["ozet"] = a.get("ozet_govde") or ""
            # Gövde özeti de her sayfada aynı tanıtım cümlesiyle başlıyorsa özet gösterme
            bas = {}
            for a in adaylar:
                if a["ozet"]:
                    bas[a["ozet"][:50]] = bas.get(a["ozet"][:50], 0) + 1
            for a in adaylar:
                if a["ozet"] and bas[a["ozet"][:50]] > 1:
                    a["ozet"] = ""
        for a in adaylar:
            a.pop("ozet_govde", None)
            if not a["baslik"]:
                a["baslik"] = re.sub(r"[-_]+", " ", a["link"].rstrip("/").split("/")[-1]).strip().capitalize()
            if not k.get("detay"):
                self.indirim_ekle(a, "")
        return {"kampanyalar": adaylar, "kmp_url": url, "kmp_not": None}

    def kapat(self):
        self.edge.kapat()


# ───────────────────────── geçmiş ─────────────────────────
def gecmis_yukle(yol):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except Exception:
        return {}


def gecmise_ekle(gecmis, fid, ac, dc, kaynak, simdi):
    liste = gecmis.setdefault(fid, [])
    if liste and liste[-1].get("ac") == ac and liste[-1].get("dc") == dc:
        if simdi > (liste[-1].get("son") or ""):          # eski tarihli bir okuma "son görülme"yi geri almasın
            liste[-1]["son"] = simdi
        return
    liste.append({"t": simdi, "son": simdi, "ac": ac, "dc": dc, "k": kaynak})
    del liste[:-GECMIS_SINIRI]


def son_degisiklikler(gecmis, adlar, simdi, gun=30):
    sinir = (dt.datetime.fromisoformat(simdi) - dt.timedelta(days=gun)).isoformat()
    out = []
    for fid, liste in gecmis.items():
        for onceki, sonraki in zip(liste, liste[1:]):
            if sonraki["t"] < sinir:
                continue
            for tip in ("ac", "dc"):
                if onceki.get(tip) and sonraki.get(tip) and onceki[tip] != sonraki[tip]:
                    out.append({"id": fid, "ad": adlar.get(fid, fid), "tip": tip.upper(),
                                "eski": onceki[tip], "yeni": sonraki[tip], "t": sonraki["t"]})
    out.sort(key=lambda x: x["t"], reverse=True)
    return out


# ───────────────────────── il istasyonları / harita ─────────────────────────
ISTASYON_TAZELIK_SAAT = 12     # istasyon listesi bundan yeniyse EPDK'dan yeniden indirilmez (16 MB, sık istek 429 alıyor)


def il_kayit_yolu(veri_klasoru):
    return Path(veri_klasoru) / f"istasyonlar_{I.IL.lower()}.json"


def il_kaydi_taze(veri_klasoru):
    """Kayıtlı liste tazeyse onu döndürür (yoksa None)."""
    try:
        d = json.loads(il_kayit_yolu(veri_klasoru).read_text(encoding="utf-8"))
        yas = (dt.datetime.now() - dt.datetime.fromisoformat(d["tarih"])).total_seconds() / 3600
        return d if 0 <= yas < ISTASYON_TAZELIK_SAAT and d.get("lokasyonlar") else None
    except Exception:
        return None


def il_topla(veri_klasoru):
    taze = il_kaydi_taze(veri_klasoru)
    if taze:
        taze["eski"], taze["onbellek"] = False, True
        return taze
    try:
        return I.topla(I.IL)
    except Exception as e:
        if "429" in str(e):                      # çok sık istek: biraz bekleyip bir kez daha dene
            time.sleep(8)
            return I.topla(I.IL)
        raise


def il_istasyonlari_al(gelecek, veri_klasoru, simdi):
    """EPDK'dan geleni kaydeder; alınamazsa en son kaydedilen listeyi 'eski' olarak döndürür."""
    yol = il_kayit_yolu(veri_klasoru)
    try:
        d = gelecek.result(timeout=150)
        if not d.get("onbellek"):
            d["tarih"], d["eski"] = simdi, False
            yol.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        return d
    except Exception as e:
        hata = kisa_hata(e)
        try:
            d = json.loads(yol.read_text(encoding="utf-8"))
            d["eski"], d["hata"] = True, hata
            return d
        except Exception:
            return {"il": I.IL, "lokasyonlar": [], "markalar": [], "istasyon_sayisi": 0, "halka_sayisi": 0,
                    "tarih": None, "eski": True, "hata": hata}


def harita_yukle():
    try:
        return json.loads((KOK / "veri" / "harita_batman.json").read_text(encoding="utf-8"))
    except Exception:
        return None


# ───────────────────────── ana akış ─────────────────────────
def calistir(cikti, veri_klasoru, ac_tarayicida=True):
    t0 = time.time()
    veri_klasoru = Path(veri_klasoru)
    veri_klasoru.mkdir(parents=True, exist_ok=True)
    simdi = dt.datetime.now().isoformat(timespec="seconds")
    gecmis_yolu = veri_klasoru / "gecmis.json"
    gecmis = gecmis_yukle(gecmis_yolu)

    yaz("=" * 62)
    yaz("  ŞARJ FİYATLARI  -  firmaların sitelerinden güncel bilgi alınıyor")
    yaz("=" * 62)
    yaz()

    tp = Toplayici(veri_klasoru)
    sonuc_fiyat, sonuc_kmp = {}, {}
    araclo, haberler, il_veri, banka_veri = None, [], None, None
    try:
        with ThreadPoolExecutor(10) as ex:
            f_il = ex.submit(il_topla, veri_klasoru)
            f_banka = ex.submit(B.topla, tp.bugun)
            f_araclo = ex.submit(O.araclo_oku)
            f_haber = ex.submit(O.haberleri_oku)
            isler_f = {f["id"]: ex.submit(tp.fiyat, f) for f in FIRMALAR}
            isler_k = {f["id"]: ex.submit(tp.kampanya, f) for f in FIRMALAR}
            for f in FIRMALAR:
                try:
                    sonuc_fiyat[f["id"]] = isler_f[f["id"]].result(timeout=180)
                except Exception as e:
                    sonuc_fiyat[f["id"]] = {"hata": kisa_hata(e)}
                r = sonuc_fiyat[f["id"]]
                if r.get("yontem") in ("araclo", "yok"):
                    durum = "  (sitesi okunmuyor)" if r["yontem"] == "araclo" else "  (yalnız bağlantı)"
                elif r.get("ac") or r.get("dc"):
                    durum = f"[tamam]  AC {fiyat_metni(r.get('ac')):>12}   DC {fiyat_metni(r.get('dc'))}"
                else:
                    durum = f"[OKUNAMADI] {r.get('hata')}"
                yaz(f"  {f['ad']:<20}{durum}")
            yaz()
            yaz("  Kampanyalar ve haberler toplanıyor...")
            for f in FIRMALAR:
                try:
                    sonuc_kmp[f["id"]] = isler_k[f["id"]].result(timeout=180)
                except Exception as e:
                    sonuc_kmp[f["id"]] = {"kampanyalar": [], "kmp_url": (f.get("kampanya") or {}).get("url"),
                                          "kmp_not": None, "kmp_hata": kisa_hata(e)}
            try:
                araclo = f_araclo.result(timeout=90)
            except Exception as e:
                yaz(f"\n  Araclo (ikinci kaynak) okunamadı: {kisa_hata(e)}")
            try:
                haberler = f_haber.result(timeout=90)
            except Exception:
                haberler = []
            il_veri = il_istasyonlari_al(f_il, veri_klasoru, simdi)
            try:
                banka_veri = f_banka.result(timeout=180)
            except Exception as e:
                banka_veri = {"kampanyalar": [], "haberler": [], "hata": kisa_hata(e),
                              "taranan": [{"grup": b["grup"], "kart": b.get("kart", ""), "url": b["url"],
                                           "okunamaz": True, "bulunan": 0, "hata": None} for b in B.BANKALAR]}
    finally:
        tp.kapat()

    # ---- birleştir ----
    araclo_f = (araclo or {}).get("firmalar", {})
    araclo_tarih = (araclo or {}).get("tarih")
    firmalar_cikti, kullanilan_araclo = [], set()
    for f in FIRMALAR:
        r = sonuc_fiyat.get(f["id"], {})
        a = araclo_f.get(f.get("araclo") or "")
        if a:
            kullanilan_araclo.add(f["araclo"])
        kayit = {
            "id": f["id"], "ad": f["ad"], "not": f.get("not", ""), "fiyat_url": f["fiyat_url"],
            "ac": None, "dc": None, "durum": "hata", "kaynak": None, "kaynak_tarih": None,
            "kanit": r.get("kanit"), "hata": r.get("hata"), "yontem": r.get("yontem"),
            "araclo": {"ac": a["ac"], "dc": a["dc"], "link": a["link"]} if a else None,
            "ac_yok": f["fiyat_mod"] not in ("araclo", "yok") and not f.get("ac"),
        }
        if r.get("ac") or r.get("dc"):
            kayit.update(ac=r.get("ac"), dc=r.get("dc"), durum="site", kaynak="site", kaynak_tarih=simdi)
            gecmise_ekle(gecmis, f["id"], r.get("ac"), r.get("dc"), "site", simdi)
        elif f["fiyat_mod"] == "yok":
            kayit.update(durum="yok", hata=None)
        elif a and (a["ac"] or a["dc"]):
            kayit.update(ac=a["ac"], dc=a["dc"], durum="araclo", kaynak="araclo", kaynak_tarih=araclo_tarih)
            if f["fiyat_mod"] == "araclo":
                kayit["hata"] = None
                gecmise_ekle(gecmis, f["id"], a["ac"], a["dc"], "araclo", simdi)
        elif gecmis.get(f["id"]):
            son = gecmis[f["id"]][-1]
            kayit.update(ac=son.get("ac"), dc=son.get("dc"), durum="eski", kaynak=son.get("k"), kaynak_tarih=son.get("son"))
        kmp = sonuc_kmp.get(f["id"], {})
        kayit.update(kampanyalar=kmp.get("kampanyalar", []), kmp_url=kmp.get("kmp_url"),
                     kmp_not=kmp.get("kmp_not"), kmp_hata=kmp.get("kmp_hata"))
        kayit["gecmis"] = [{"t": g["t"], "ac": g.get("ac"), "dc": g.get("dc")} for g in gecmis.get(f["id"], [])[-12:]]
        firmalar_cikti.append(kayit)

    digerleri = [{"ad": ad, "ac": v["ac"], "dc": v["dc"], "link": v["link"]}
                 for ad, v in araclo_f.items() if ad not in kullanilan_araclo]

    # şarj firmalarının kampanyalarında banka/kart adı geçenler → banka kampanyalarına da ekle
    for x in firmalar_cikti:
        for k in x["kampanyalar"]:
            b = B.firma_kampanyasindan(x["ad"], k)
            if b and b["link"] not in {y["link"] for y in banka_veri["kampanyalar"]}:
                banka_veri["kampanyalar"].append(b)

    adlar = {f["id"]: f["ad"] for f in FIRMALAR}
    veri = {
        "surum": 2, "olusturma": simdi, "sure_sn": round(time.time() - t0, 1),
        "araclo_tarih": araclo_tarih, "araclo_url": O.ARACLO_URL,
        "firmalar": firmalar_cikti, "digerleri": digerleri,
        "degisiklikler": son_degisiklikler(gecmis, adlar, simdi),
        "haberler": haberler,
        "il": il_veri, "bankalar": banka_veri, "harita": harita_yukle(),
    }

    # ---- kaydet ----
    gecmis_yolu.write_text(json.dumps(gecmis, ensure_ascii=False, indent=1), encoding="utf-8")
    (veri_klasoru / "son.json").write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    sablon = SABLON.read_text(encoding="utf-8")
    gomulu = json.dumps(veri, ensure_ascii=False).replace("</", "<\\/")
    html = sablon.replace("__VERI__", gomulu)
    cikti = Path(cikti)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    gecici = cikti.with_suffix(".tmp")
    gecici.write_text(html, encoding="utf-8")
    os.replace(gecici, cikti)

    okunan = sum(1 for x in firmalar_cikti if x["durum"] == "site")
    kmp_sayi = sum(len(x["kampanyalar"]) for x in firmalar_cikti)
    yaz()
    yaz(f"  {okunan} firma kendi sitesinden okundu, {len(digerleri)} küçük firma Araclo'dan,")
    yaz(f"  {kmp_sayi} kampanya, {len(haberler)} haber.")
    if il_veri.get("lokasyonlar"):
        ek = ""
        if il_veri.get("eski"):
            ek = f"  (EPDK'ya ulaşılamadı: {il_veri.get('hata')}; {(il_veri.get('tarih') or '?')[:10]} tarihli liste)"
        elif il_veri.get("onbellek"):
            ek = f"  ({ISTASYON_TAZELIK_SAAT} saatten yeni kayıtlı liste)"
        yaz(f"  {I.IL.title()}: {il_veri['istasyon_sayisi']} istasyon, {len(il_veri['lokasyonlar'])} konum.{ek}")
    else:
        yaz(f"  {I.IL.title()} istasyonları alınamadı (EPDK: {il_veri.get('hata')}).")
    yaz(f"  Banka kampanyası: {len(banka_veri['kampanyalar'])} "
        f"({sum(1 for t in banka_veri['taranan'] if not t.get('hata') and not t.get('okunamaz'))} bankanın sitesi tarandı).")
    yaz(f"  Süre: {veri['sure_sn']} sn")
    yaz(f"  Sayfa: {cikti}")
    if ac_tarayicida:
        os.startfile(str(cikti))
    return veri


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sessiz", action="store_true", help="sayfayı açma")
    p.add_argument("--cikti", default=str(VARSAYILAN_CIKTI))
    p.add_argument("--veri-klasoru", default=str(KOK / "veri"))
    a = p.parse_args()
    try:
        calistir(a.cikti, a.veri_klasoru, ac_tarayicida=not a.sessiz)
    except Exception as e:
        yaz(f"\n  HATA: {kisa_hata(e)}")
        raise


if __name__ == "__main__":
    main()

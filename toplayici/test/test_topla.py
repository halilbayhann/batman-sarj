"""İnternetsiz testler: fiyat seçimi ve yedek sırası, doğrulama kapısı, "yeni" işaretleme, sorunlar,
veri karşılaştırması, akaryakıt ayrıştırıcıları.
Çalıştır:  py -X utf8 test\\test_topla.py"""
import copy, datetime as dt, json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import akaryakit as A
import guncelle as G
import topla as T

AN = dt.datetime(2026, 12, 7, 13, 0, 0)
F_DUZ = {"id": "x", "ad": "X Şarj", "fiyat_url": "https://x.example/fiyat", "fiyat_mod": "duz", "ac": True}
F_ARACLO = {"id": "y", "ad": "Y", "fiyat_url": "https://y.example", "fiyat_mod": "araclo"}
F_YOK = {"id": "z", "ad": "Z", "fiyat_url": "https://z.example", "fiyat_mod": "yok"}
ARACLO = {"ac": [9.5, 9.5], "dc": [12.5, 12.5], "link": "https://araclo.example/x"}


def gecmis_ile(ac, dc, t="2026-12-01T07:00:00", son="2026-12-07T07:00:00", fid="x"):
    return {fid: [{"t": t, "son": son, "ac": ac, "dc": dc, "k": "site"}]}


class FirmaKaydi(unittest.TestCase):
    def test_site_okumasi_kullanilir(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        k = T.firma_kaydi(F_DUZ, {"ac": [9.0, 9.0], "dc": [12.0, 12.0], "kanit": "AC 9,00"}, ARACLO, "2026-12-02", None, g, AN)
        self.assertEqual((k["durum"], k["kaynak"], k["ac"], k["dc"]), ("site", "site", [9.0, 9.0], [12.0, 12.0]))
        self.assertIsNone(k["kaynak_tarih"], "site okumasının anı veri.json'a yazılmamalı (her çalıştırmada değişir)")
        self.assertIsNone(k["uyari"])
        self.assertEqual(k["fiyat_tarihi"], "2026-12-01T07:00:00", "fiyat değişmediyse 'ne zamandan beri' korunur")
        self.assertEqual(len(g["x"]), 1)

    def test_fiyat_degisince_gecmise_eklenir(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        k = T.firma_kaydi(F_DUZ, {"ac": [9.0, 9.0], "dc": [12.9, 12.9]}, None, None, None, g, AN)
        self.assertEqual(k["dc"], [12.9, 12.9])
        self.assertEqual(len(g["x"]), 2)
        self.assertEqual(k["fiyat_tarihi"], AN.isoformat())

    def test_makul_olmayan_deger_kullanilmaz_araclo_yedek(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        k = T.firma_kaydi(F_DUZ, {"ac": [9.0, 9.0], "dc": [129.0, 129.0]}, ARACLO, "2026-12-02", None, g, AN)
        self.assertEqual((k["durum"], k["kaynak"], k["dc"]), ("araclo", "araclo", [12.5, 12.5]))
        self.assertIn("makul değil", k["uyari"])
        self.assertEqual(len(g["x"]), 1, "reddedilen değer geçmişe yazılmamalı")

    def test_asiri_sicrama_bekletilir_son_bilinen_gosterilir(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        k = T.firma_kaydi(F_DUZ, {"ac": [9.0, 9.0], "dc": [19.9, 19.9]}, None, None, None, g, AN)
        self.assertEqual((k["durum"], k["dc"]), ("eski", [12.0, 12.0]))
        self.assertIn("olağan dışı", k["uyari"])

    def test_sicramayi_araclo_dogrularsa_kabul(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        a = {"ac": [9.0, 9.0], "dc": [19.9, 19.9], "link": "l"}
        k = T.firma_kaydi(F_DUZ, {"ac": [9.0, 9.0], "dc": [19.9, 19.9]}, a, "2026-12-07", None, g, AN)
        self.assertEqual((k["durum"], k["dc"], k["uyari"]), ("site", [19.9, 19.9], None))

    def test_eski_gecmiste_sicrama_kabul(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0], son="2026-10-01T07:00:00")     # 30 günden eski
        k = T.firma_kaydi(F_DUZ, {"ac": [9.0, 9.0], "dc": [19.9, 19.9]}, None, None, None, g, AN)
        self.assertEqual((k["durum"], k["dc"]), ("site", [19.9, 19.9]))

    def test_site_okunamazsa_pc_okumasi(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        pc = {"ac": [9.0, 9.0], "dc": [12.0, 12.0], "kanit": "k", "t": "2026-12-07T08:00:00"}
        k = T.firma_kaydi(F_DUZ, {"hata": "403"}, ARACLO, "2026-12-02", pc, g, AN)
        self.assertEqual((k["durum"], k["kaynak"], k["kaynak_tarih"]), ("site", "bilgisayar", "2026-12-07T08:00:00"))

    def test_pc_okumasi_14_gunden_eskiyse_eski(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0], son="2026-11-01T07:00:00")
        pc = {"ac": [9.0, 9.0], "dc": [12.0, 12.0], "t": "2026-11-01T08:00:00"}
        k = T.firma_kaydi(F_DUZ, {"hata": "403"}, None, None, pc, g, AN)
        self.assertEqual((k["durum"], k["kaynak"]), ("eski", "bilgisayar"))

    def test_bayat_pc_okumasi_yeni_github_fiyatinin_ustune_yazilmaz(self):
        g = gecmis_ile([9.0, 9.0], [12.9, 12.9], t="2026-12-06T07:00:00", son="2026-12-06T19:00:00")
        pc = {"ac": [9.0, 9.0], "dc": [12.0, 12.0], "t": "2026-12-05T08:00:00"}          # GitHub'ın okumasından eski
        k = T.firma_kaydi(F_DUZ, {"hata": "zaman aşımı"}, None, None, pc, g, AN)
        self.assertEqual((k["durum"], k["dc"]), ("eski", [12.9, 12.9]))
        self.assertEqual(len(g["x"]), 1)

    def test_eski_tarihli_okuma_son_gorulmeyi_geri_almaz(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0], son="2026-12-07T07:00:00")
        G.gecmise_ekle(g, "x", [9.0, 9.0], [12.0, 12.0], "site", "2026-12-05T07:00:00")
        self.assertEqual(g["x"][-1]["son"], "2026-12-07T07:00:00")

    def test_hicbir_kaynak_yoksa_son_bilinen(self):
        g = gecmis_ile([9.0, 9.0], [12.0, 12.0])
        k = T.firma_kaydi(F_DUZ, {"hata": "bağlantı"}, None, None, None, g, AN)
        self.assertEqual((k["durum"], k["kaynak_tarih"], k["hata"]), ("eski", "2026-12-07T07:00:00", "bağlantı"))

    def test_hic_veri_yoksa_hata(self):
        k = T.firma_kaydi(F_DUZ, {"hata": "bağlantı"}, None, None, None, {}, AN)
        self.assertEqual((k["durum"], k["ac"], k["dc"]), ("hata", None, None))

    def test_fiyati_yalniz_uygulamada_olan_firma(self):
        k = T.firma_kaydi(F_YOK, {}, None, None, None, {}, AN)
        self.assertEqual((k["durum"], k["hata"]), ("yok", None))

    def test_araclo_modlu_firma_gecmise_yazilir(self):
        g = {}
        k = T.firma_kaydi(F_ARACLO, {}, ARACLO, "2026-12-02", None, g, AN)
        self.assertEqual((k["durum"], k["hata"], k["kaynak_tarih"]), ("araclo", None, "2026-12-02"))
        self.assertEqual(len(g["y"]), 1)


class Dogrulama(unittest.TestCase):
    def test_fiyat_makul(self):
        self.assertTrue(T.fiyat_makul(None))
        self.assertTrue(T.fiyat_makul([9.9, 14.9]))
        self.assertFalse(T.fiyat_makul([14.9, 9.9]))
        self.assertFalse(T.fiyat_makul([2.0, 2.0]))
        self.assertFalse(T.fiyat_makul([45.0, 45.0]))
        self.assertFalse(T.fiyat_makul([9.9]))

    def test_sicrama(self):
        self.assertFalse(T.sicrama([10, 10], [13.9, 13.9]))
        self.assertTrue(T.sicrama([10, 10], [14.1, 14.1]))
        self.assertTrue(T.sicrama([10, 10], [5.9, 5.9]))
        self.assertFalse(T.sicrama(None, [14.1, 14.1]))


class Yeniler(unittest.TestCase):
    def il(self, *nolar):
        return {"lokasyonlar": [{"ad": f"L{i}", "firmalar": [{"nolar": [n]}]} for i, n in enumerate(nolar)]}

    def test_ilk_calisma_baslangic_hicbiri_yeni_degil(self):
        ilk = {}
        il = self.il("ŞRJ/1", "ŞRJ/2")
        k = [{"link": "https://b/1", "baslik": "Kampanya"}]
        T.yenileri_isaretle(il, k, ilk, AN)
        self.assertFalse(any(l["yeni"] for l in il["lokasyonlar"]))
        self.assertFalse(k[0]["yeni"])
        self.assertEqual(ilk["baslangic"], "2026-12-07")

    def test_sonradan_gelen_yeni_ve_suresi_dolunca_eskir(self):
        ilk = {}
        T.yenileri_isaretle(self.il("ŞRJ/1"), [], ilk, AN)
        ertesi = AN + dt.timedelta(days=1)
        il = self.il("ŞRJ/1", "ŞRJ/9")
        k = [{"link": "https://b/2", "baslik": "Yeni kampanya"}]
        T.yenileri_isaretle(il, k, ilk, ertesi)
        self.assertEqual([l["yeni"] for l in il["lokasyonlar"]], [False, True])
        self.assertTrue(k[0]["yeni"])
        sonra = AN + dt.timedelta(days=40)
        il2 = self.il("ŞRJ/9")
        k2 = [{"link": "https://b/2", "baslik": "Yeni kampanya"}]
        T.yenileri_isaretle(il2, k2, ilk, sonra)
        self.assertFalse(il2["lokasyonlar"][0]["yeni"])
        self.assertFalse(k2[0]["yeni"])

    def test_lok_anahtari_en_kucuk_istasyon_no(self):
        l = {"ad": "A", "firmalar": [{"nolar": ["ŞRJ/9802"]}, {"nolar": ["ŞRJ/3149", "ŞRJ/5000"]}]}
        self.assertEqual(T.lok_anahtari(l), "ŞRJ/3149")


class Sorunlar(unittest.TestCase):
    def test_sorunlar(self):
        kay = [{"ad": "EPDK", "durum": "ok", "ayrinti": "73"}, {"ad": "Araclo", "durum": "hata", "ayrinti": "503"}]
        fir = [{"ad": "A", "durum": "site", "uyari": None},
               {"ad": "B", "durum": "hata", "uyari": None},
               {"ad": "C", "durum": "eski", "uyari": None, "kaynak_tarih": "2026-11-01T07:00:00"},
               {"ad": "D", "durum": "eski", "uyari": None, "kaynak_tarih": "2026-12-05T07:00:00"},
               {"ad": "E", "durum": "araclo", "uyari": "Okunan değer makul değil"}]
        s = T.sorunlar(kay, fir, AN)
        self.assertIn("Araclo: 503", s)
        self.assertIn("B fiyatı hiçbir kaynaktan alınamadı", s)
        self.assertTrue(any(x.startswith("C fiyatı 36 gündür") for x in s))
        self.assertFalse(any(x.startswith("D ") for x in s), "kısa süreli eski veri sorun sayılmaz")
        self.assertIn("E: Okunan değer makul değil", s)
        self.assertEqual(s, sorted(set(s)))


class Karsilastirma(unittest.TestCase):
    def test_tarih_ve_kanit_yok_sayilir(self):
        v = {"tarih": "2026-12-07T07:00:00", "firmalar": [{"id": "esarj", "ac": [9.9, 9.9], "kanit": "QRCB-1"}], "il": {}}
        w = copy.deepcopy(v)
        w["tarih"] = "2026-12-07T13:00:00"
        w["firmalar"][0]["kanit"] = "QRCB-2"
        self.assertEqual(T.karsilastirma(v), T.karsilastirma(w))
        w["firmalar"][0]["ac"] = [10.9, 10.9]
        self.assertNotEqual(T.karsilastirma(v), T.karsilastirma(w))
        self.assertIn("tarih", v, "asıl veri değişmemeli")


class Akaryakit(unittest.TestCase):
    def test_opet(self):
        veri = [{"districtName": "Merkez", "prices": [
            {"productName": "Kurşunsuz Benzin 95", "amount": 75.12}, {"productName": "Motorin UltraForce", "amount": 94.5},
            {"productName": "Motorin EcoForce", "amount": 93.99}, {"productName": "Gazyağı", "amount": 80.0}]},
            {"districtName": "Sason", "prices": [{"productName": "Kurşunsuz Benzin 95", "amount": 7.5}]}]
        self.assertEqual(A.opet_coz(veri), {"MERKEZ": {"benzin": 75.12, "motorin": 93.99}})

    def test_po(self):
        hucre = "{:.2f} {:.2f} TL/LT +KDV ".format
        satir = ("BATMAN " + hucre(75.20, 62.67) + hucre(94.10, 78.42) + hucre(80.0, 66.0) + hucre(70.0, 58.0)
                 + hucre(60.0, 50.0) + "47,44 39,53 TL/KG +KDV")
        html = "<table><tr><td>İl</td><td>V/Max Kurşunsuz 95</td><td>PO/gaz Otogaz</td></tr><tr><td>" + satir.replace(".", ",") + "</td></tr></table>"
        self.assertEqual(A.po_coz(html), {"BATMAN": {"benzin": 75.2, "motorin": 94.1, "lpg": 47.44}})

    def test_po_tablo_yoksa_bos(self):
        self.assertEqual(A.po_coz("<p>bakım çalışması</p>"), {})


class VeriDosyasi(unittest.TestCase):
    """Depodaki veri.json, uygulamanın beklediği alanları taşıyor mu."""
    def test_alanlar(self):
        yol = T.DOCS_VERI / "veri.json"
        if not yol.exists():
            self.skipTest("veri.json yok")
        v = json.loads(yol.read_text(encoding="utf-8"))
        for k in ("il", "lokasyonlar", "firmalar", "diger_firmalar", "bankalar", "akaryakit", "araclo", "degisiklikler", "tarih"):
            self.assertIn(k, v)
        self.assertIn("markalar", v["il"])
        for l in v["lokasyonlar"]:
            for k in ("id", "ad", "ilce", "anahtar", "halka", "ozel", "ac_sayi", "dc_sayi", "firmalar", "yeni"):
                self.assertIn(k, l)
            self.assertFalse(any("unvan" in lf for lf in l["firmalar"]), "şirket unvanı yayınlanmamalı")
        for f in v["firmalar"]:
            self.assertIn(f["durum"], ("site", "araclo", "eski", "yok", "hata"))
            self.assertTrue(T.fiyat_makul(f["ac"]) and T.fiyat_makul(f["dc"]))
            for g in f["gecmis"]:
                self.assertEqual(len(g), 3)
        # iç alanlar (sayfa metni, ham istasyon satırları) yayınlanmamalı
        kmp = [k for f in v["firmalar"] for k in f["kampanyalar"]] + v["bankalar"]["kampanyalar"]
        for k in kmp:
            self.assertFalse({"govde", "ozet_govde", "_banka_ind"} & set(k), k.get("baslik"))
            self.assertNotIn("batman", k.get("indirim") or {})


if __name__ == "__main__":
    unittest.main(verbosity=1)

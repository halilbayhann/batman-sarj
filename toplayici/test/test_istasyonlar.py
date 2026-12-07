"""İnternetsiz testler: EPDK istasyon ayrıştırma, ad temizleme, konum gruplama, marka→firma eşlemesi,
banka kampanyası sınıflandırma. Çalıştır:  py -X utf8 test\\test_istasyonlar.py"""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import istasyonlar as I
import bankalar as B
from firmalar import epdk_firma


def satir(no, ad, marka, adres, enlem, boylam, soketler, ozel=False):
    return {"sarjIstasyonuNo": no, "sarjIstasyonuAdi": ad, "marka": marka, "sarjAgiIsletmecisiUnvan": marka + " A.Ş.",
            "hizmetSekli": "OZEL" if ozel else "HALKA_ACIK", "adres": adres, "enlem": enlem, "boylam": boylam,
            "soketler": [{"soketTipi": t, "soketTuru": "CCS2" if t == "DC" else "Type 2", "soketGucu": g} for t, g in soketler]}


# EPDK kayıtlarına benzer örnekler (6 Aralık 2026 listesinden sadeleştirildi)
ROWS = [
    satir("1", "Petrolcity, Batman Merkez - DC 2", "CheckPoint", "Gültepe Mahallesi No:60 Merkez / BATMAN", "37.8958", "41.1201",
          [("DC", "80")] * 4),
    satir("2", "PETROLCİTY AVM", "Otopriz", "Gültepe Mahallesi No:60 Merkez / BATMAN", "37.8960", "41.1203", [("DC", "240")] * 6),
    satir("3", "Petrolcity AVM-2", "Trugo", "Gültepe Mahallesi No:60 Merkez / BATMAN", "37.8959", "40.1369",   # boylam hatalı
          [("DC", "180")] * 4),
    satir("4", "Shell Batman Kozluk", "Trugo", "Kozluk Mahallesi Diyarbakır Bitlis Yolu Kozluk / BATMAN", "38.1880", "41.4870",
          [("DC", "180"), ("AC", "22")]),
    satir("5", "BATMAN OTOYURT", "turuncu mühendislik", "Gırbereşık Mahallesi 4127 Sokağı Merkez / Batman", "37.8800", "41.1500",
          [("AC", "22")] * 2),
    satir("6", "Otoyurt", "PROMASTER", "Tilmerç Mahallesi Merkez / BATMAN", "37.9300", "41.0900", [("AC", "22")]),
    satir("7", "Garden Sitesi", "PROMASTER", "Tılmerc Mahallesi Merkez / BATMAN", "37.9100", "41.1000", [("AC", "11")], ozel=True),
    satir("8", "Diyarbakır Ofis", "zes", "Bağlar Mahallesi Bağlar / DİYARBAKIR", "37.91", "40.21", [("DC", "60")]),
    satir("9", "Bozuk Kayıt", "ASTOR", "Yeni Mahalle Beşiri / BATMAN", "0", "0", [("AC", "22")]),
]


class AdTemizle(unittest.TestCase):
    def test_ornekler(self):
        ornek = {
            "Kofan, Batman Merkez - AC": "Kofan",
            "HFC Mimarlık, Merkez - 2 DC, 6 AC": "HFC Mimarlık",
            "Mim Ada-1": "Mim Ada",
            "Buket Lahmacun - 1": "Buket Lahmacun",
            "garden sitesi 1,2,3": "Garden sitesi",
            "BATMAN NOVA PARK-1": "Nova Park",
            "BATMAN PARK AVM": "Batman Park AVM",                     # "Batman Park" bir ad, silinmez
            "ASTORŞARJ BATMAN WORLDMAR AVM": "Worldmar AVM",
            "Otojet - Aydiş Petrol": "Aydiş Petrol",
            "Turuncu Mühendislik Batman Ramada Otel": "Ramada Otel",
            "TÜVTÜRK Araç Muayene İstasyonu-Merkez/BATMAN": "TÜVTÜRK Araç Muayene İstasyonu",
            "Otopratik (Eren Tic.), Batman": "Otopratik (Eren Tic.)",
            "AYAZ_ÇİÇEK_MİDYAT_ANTİK_OTEL": "Ayaz Çiçek Midyat Antik Otel",
            "BEŞİRİ PTT": "Beşiri PTT",                               # kısaltma kalır
            "DEGİRMEN GRUP SOIL": "Degirmen Grup Soil",                # İngilizce kelimede I → ı yapılmaz
            "SOİL PETROL-1": "Soil Petrol",
        }
        for ham, beklenen in ornek.items():
            with self.subTest(ad=ham):
                self.assertEqual(I.ad_temizle(ham), beklenen)


class EpdkFirma(unittest.TestCase):
    def test_marka_yazilislari(self):
        for marka, fid in {"turuncu mühendislik": "turuncu", "PROMASTER": "promaster", "CheckPoint": "checkpoint",
                           "ŞarjMatik": "sarjmatik", "TÜVTURK": "tuvturk", "Fast-Go": "fastgo", "eşarj": "esarj",
                           "wat mobilite": "wat", "zes": "zes", "VOLTRUN": "voltrun", "Otojet": "otojet"}.items():
            with self.subTest(marka=marka):
                self.assertEqual(epdk_firma(marka), fid)
        self.assertIsNone(epdk_firma("SHELL"))                     # Shell'in fiyatı takip edilmiyor
        self.assertIsNone(epdk_firma(""))


class IlIstasyonlari(unittest.TestCase):
    def setUp(self):
        self.ist = I.il_istasyonlari(ROWS, "BATMAN")
        self.no = {i["no"]: i for i in self.ist}

    def test_yalniz_il(self):
        self.assertNotIn("8", self.no)                             # Diyarbakır
        self.assertEqual(len(self.ist), 8)

    def test_ilce_ve_adres(self):
        self.assertEqual(self.no["4"]["ilce"], "Kozluk")
        self.assertEqual(self.no["4"]["adres"], "Kozluk Mahallesi Diyarbakır Bitlis Yolu")
        self.assertEqual(self.no["5"]["ilce"], "Merkez")           # "Merkez / Batman" küçük harfle de

    def test_hatali_koordinat_ayni_adresten(self):
        x = self.no["3"]
        self.assertEqual((x["enlem"], x["boylam"]), (37.8958, 41.1201))
        self.assertIn("aynı adresteki", x["konum_not"])

    def test_konumsuz_kayit(self):
        x = self.no["9"]
        self.assertIsNone(x["enlem"])
        self.assertIn("gösterilemiyor", x["konum_not"])

    def test_soket_ve_firma(self):
        x = self.no["4"]
        self.assertEqual([(s["tip"], s["guc"]) for s in x["soketler"]], [("DC", 180.0), ("AC", 22.0)])
        self.assertEqual(x["firma"], "trugo")
        self.assertFalse(self.no["7"]["halka"])


class Grupla(unittest.TestCase):
    def setUp(self):
        self.lok = I.grupla(I.il_istasyonlari(ROWS, "BATMAN"))
        self.ad = {l["ad"]: l for l in self.lok}

    def test_ayni_yer_tek_konum(self):
        p = self.ad["Petrolcity AVM"]
        self.assertEqual(p["istasyon"], 3)
        self.assertEqual([f["marka"] for f in p["firmalar"]], ["Otopriz", "Trugo", "CheckPoint"])   # en güçlü DC önce
        self.assertEqual(p["dc_sayi"], 14)
        self.assertEqual(p["max_guc"], 240)
        self.assertIn("Petrolcity", p["diger_adlar"])

    def test_ayni_ad_farkli_yer(self):
        self.assertIn("Otoyurt", self.ad)
        self.assertIn("Otoyurt 2", self.ad)

    def test_siralama(self):
        self.assertTrue(self.lok[-1]["ozel"])                      # yalnız özel (site içi) konum sonda
        merkez = [l["ilce"] == "Merkez" for l in self.lok if not l["ozel"]]
        self.assertEqual(merkez, sorted(merkez, reverse=True))     # Merkez önce
        self.assertEqual([l["id"] for l in self.lok], list(range(1, len(self.lok) + 1)))


class Banka(unittest.TestCase):
    def test_tur(self):
        self.assertEqual(B.tur_bul("Elektrikli/Hibrit Taşıt Kredisi"), "kredi")
        self.assertEqual(B.tur_bul("Şarj harcamalarına kredi kartıyla 500 TL puan"), "kart")
        self.assertEqual(B.tur_bul("Şarj yapana Togg çekilişi"), "cekilis")

    def test_ev_disi(self):
        self.assertTrue(B.EV_RE.search("Elektrikli araç şarj istasyonlarında 500 TL ParaPuan"))
        self.assertTrue(B.EV_DIS.search("Samsung şarj cihazı alana taksit"))

    def test_firma_kampanyasindan(self):
        k = {"baslik": "Vodafone Pay Kampanyası", "ozet": "Kampanya 24.07.2026 - 31.12.2026", "link": "https://z/v",
             "bas": "2026-07-24", "bit": "2026-12-31"}
        b = B.firma_kampanyasindan("ZES", k)
        self.assertEqual(b["banka"], "Vodafone Pay × ZES")
        self.assertEqual((b["tur"], b["kaynak"], b["bit"]), ("kart", "firma", "2026-12-31"))
        self.assertIsNone(B.firma_kampanyasindan("ZES", {"baslik": "Pirelli Kampanyası", "ozet": "HerLastik bayileri"}))
        b = B.firma_kampanyasindan("ZES", {"baslik": "Bonus kartla ZES'te 100 TL bonus", "ozet": "", "link": "https://z/b"})
        self.assertEqual((b["banka"], b["grup"]), ("Bonus × ZES", "Garanti BBVA"))

    def test_grup(self):
        self.assertEqual(B.grup_bul("Bonus"), "Garanti BBVA")
        self.assertEqual(B.grup_bul("Maximum"), "İş Bankası")
        self.assertEqual(B.grup_bul("Bankkart"), "Ziraat Bankası")
        self.assertEqual(B.grup_bul("Vodafone Pay"), "Vodafone Pay")      # bilinmeyen kendi adıyla

    def test_ev_adresi(self):
        self.assertTrue(B.ev_adresi("https://www.maximum.com.tr/kampanyalar/elektrikli-arac-sarj-istasyonlari-500-tl"))
        self.assertTrue(B.ev_adresi("https://x.com.tr/bireysel/krediler/elektrikli-hibrit-tasit-kredisi"))
        self.assertFalse(B.ev_adresi("https://x.com.tr/kampanyalar/fast-gonderim-firsati"))        # "fast-go" markası değil
        self.assertFalse(B.ev_adresi("https://x.com.tr/kampanyalar/elektrikli-arac-kasko-indirimi"))
        self.assertFalse(B.ev_adresi("https://x.com.tr/hakkimizda/sarj-istasyonu"))               # kampanya adresi değil

    def test_slug_ay_ve_siralama(self):
        import datetime as dt
        self.assertEqual(B.slug_ay("https://b/kampanyalar/sarj-firsati-kasim-2026"), (2026, 11))
        self.assertIsNone(B.slug_ay("https://b/kampanyalar/sarj-firsati"))
        gun, arsiv = B.aday_sirala([("https://b/kampanyalar/sarj-ekim-2026", "a", True),
                                    ("https://b/kampanyalar/sarj-aralik-2026", "b", True),
                                    ("https://b/kampanya-arsivi/sarj-500-tl", "c", True)], dt.date(2026, 12, 6))
        self.assertEqual([u for u, _ in gun], ["https://b/kampanyalar/sarj-aralik-2026"])
        self.assertEqual([u for u, _ in arsiv], ["https://b/kampanya-arsivi/sarj-500-tl"])

    def test_sure(self):
        s = B.Sure(0)
        self.assertTrue(s.bitti())
        with self.assertRaises(TimeoutError):
            s.zaman(10)
        self.assertLessEqual(B.Sure(5).zaman(25), 5)


if __name__ == "__main__":
    unittest.main(verbosity=1)

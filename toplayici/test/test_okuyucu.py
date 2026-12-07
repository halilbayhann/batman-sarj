"""İnternetsiz testler: fiyat kalıpları, tarih çözme, başlık temizleme, Araclo ayrıştırma.
Çalıştır:  py -X utf8 test\\test_okuyucu.py"""
import datetime as dt, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import okuyucu as O
from firmalar import FIRMALAR

F = {f["id"]: f for f in FIRMALAR}
BUGUN = dt.date(2026, 12, 6)

# Sitelerin 6 Aralık 2026'daki görünen metinlerinden kesitler
ORNEK = {
    "zes": ("Ulaş FİYATLANDIRMA Fiyatlandırma AC 10,99₺ / kWh DC-1 DC-2 12,99₺ / kWh - 16,49₺ / kWh Bilgilendirme",
            [10.99, 10.99], [12.99, 16.49]),
    "trugo": ("gösterebilir. DC cihazlar için 1 kWh ücreti 12,00 TL - 14,98 TL AC cihazlar için 1 kWh ücreti 9,95 TL Muallimköy",
              [9.95, 9.95], [12.0, 14.98]),
    "wat": ("Formu Doldur WAT Mobilite AC Tarife AC: 9,99 - 10,99 ₺/kWh WAT Mobilite DC Tarife DC: 11,99 - 14,49 ₺/kWh * Lokasyon",
            [9.99, 10.99], [11.99, 14.49]),
    "esarj": ("Blog TR EN Güncel fiyatlarımızdan yararlanarak aracınızı güvenle şarj edin. AC Tüm lokasyonlar 9,90 TL/kWh DC Fiyatlar "
              "lokasyona göre belirtilen aralıkta değişkenlik gösterebilir. 9,90 - 14,90 TL/kWh AC ve DC şarj",
              [9.9, 9.9], [9.9, 14.9]),
    "otopriz": ("AC Şarj Tarifeleri TÜKETİM Tüm AC Type 2 Soketler FİYAT/BİRİM 7,92 – 9,90 TL/kWh DC Şarj Tarifeleri TÜKETİM "
                "Tüm DC CCS Soketler FİYAT/BİRİM 9,73 – 13,90 TL/kWh Mobil Şarj", [7.92, 9.9], [9.73, 13.9]),
    "oncharge": ("Fiyatlar AC 9,99 · DC 13,50 TL/kWh, KDV dahil … Fiyat ayrıntıları AC şarj 9,99 TL/kWh 22 kW'a kadar AC cihazlarda. "
                 "DC hızlı şarj 13,50 TL/kWh 40 kW'tan", [9.99, 9.99], [13.5, 13.5]),
    "astor": ("tarifemiz üzerinden hesaplanmaktadır. ₺8,99 AC / kWh ₺10,90 DC / kWh // İŞGALİYE BEDELİ", [8.99, 8.99], [10.9, 10.9]),
    "beefull": ("AC SOKET TARİFESİ Fiyat / Birim 9,90 TL/kWh Soket: Tip-2 DC SOKET TARİFESİ Fiyat / Birim 13,99 TL/kWh Soket: DC-HP CCS",
                [9.9, 9.9], [13.99, 13.99]),
    "ovolt": ("Tarife Seçenekleri AC Tarife 9,99 TL / kWh İstasyonları Keşfet DC Tarife 10,49 TL - 14,49 TL / kWh İstasyonları",
              [9.99, 9.99], [10.49, 14.49]),
    "voltgo": ("AC ve DC istasyonlarımız için uygulanan fiyatlar aşağıda yer almaktadır. AC Tip 2 Soketler AC ₺9,50 / kWh Fiyata KDV "
               "dahildir. DC CCS2 Soketler DC ₺12,40 / kWh Fiyata", [9.5, 9.5], [12.4, 12.4]),
    "enyakit": ("Tamamı DC hızlı şarj cihazlarından oluşan ağımızda, 14,90 TL/kWh fiyatla hızlı … 20–30 Kasım tarihleri arasında, "
                "10,90 TL/kWh kampanyalı fiyat", None, [14.9, 14.9]),
    # Batman'da istasyonu olan küçük firmalar
    "checkpoint": ("ödeyeceğinizi baştan açıkça söylüyoruz. DC Hızlı Şarj 120–240 kW 9,49 ₺ / kWh AC Şarj 11–22 kW 7,89 ₺ / kWh "
                   "1 Mart 2026 tarihinden itibaren", [7.89, 7.89], [9.49, 9.49]),
    "promaster": ("AC TARİFE AC Şarj 8,50 TL / kWh Konut, iş yeri ve uzun süreli park alanları için ekonomik şarj seçeneği. "
                  "DC TARİFE DC Hızlı Şarj 11,50 TL / kWh Hızlı enerji", [8.5, 8.5], [11.5, 11.5]),
    "turuncu": ("AC ŞARJ TARİFELERİ 22 kVA'a kadar Tüm AC Soketler Tarife: ACK 9.49 ₺/KWh DC ŞARJ TARİFELERİ 60 kW'a kadar "
                "Tüm DC Soketler Tarife: DCK1 12 ₺/KWh Diğer Tüm DC Soketler Tarife: DCK2 12 ₺/KWh", [9.49, 9.49], [12.0, 12.0]),
    "sarjmatik": ("şekilde ücretlendirilecektir; AC 22 kW AC AC 22 kW Soketler ₺ 9,99 /kWh DC 60-90 kW DC DC 60-90 kW Soketler "
                  "₺ 12,50 /kWh Şarj Ücreti", [9.99, 9.99], [12.5, 12.5]),
    "tuvturk": ("AC Soketler 9.90 TL / KWh DC Soketler 13.70 TL / KWh true false Elektrikli", [9.9, 9.9], [13.7, 13.7]),
    "asplus": ("Tarifesi AC Tip 7.5/11 KW Soket 9.49 ₺ / kWh AC Tip 22 KW Soket 9.49 ₺ / kWh DC Fiyat Tarifesi DC Tip 60 KW "
               "Soket 13.90 ₺ / kWh DC Tip 120 KW Soket 13.90 ₺ / kWh", [9.49, 9.49], [13.9, 13.9]),
}


class Fiyat(unittest.TestCase):
    def test_her_firma_kalibi(self):
        for fid, (yazi, ac, dc) in ORNEK.items():
            with self.subTest(firma=fid):
                self.assertEqual(O.fiyat_bul(F[fid].get("ac"), yazi)[0], ac)
                self.assertEqual(O.fiyat_bul(F[fid].get("dc"), yazi)[0], dc)

    def test_bos_sayfa(self):
        # JavaScript yüklenmeden önceki Eşarj sayfası: "AC Tüm lokasyonlar - TL/kWh"
        self.assertEqual(O.fiyat_bul(F["esarj"]["ac"], "AC Tüm lokasyonlar - TL/kWh DC Tüm lokasyonlar - TL/kWh"), (None, None))

    def test_mantiksiz_deger_elenir(self):
        self.assertEqual(O.fiyat_bul(r"AC\s+{F}", "AC 99,00 TL")[0], None)

    def test_kanit_kelime_ortasindan_baslamaz(self):
        _, kanit = O.fiyat_bul(F["beefull"]["ac"], ORNEK["beefull"][0])
        self.assertTrue(kanit.startswith("AC SOKET"), kanit)


class Kanit(unittest.TestCase):
    def test_birlestir(self):
        from guncelle import kanit_birlestir
        yazi = ORNEK["astor"][0]
        ka = O.fiyat_bul(F["astor"]["ac"], yazi)[1]
        kd = O.fiyat_bul(F["astor"]["dc"], yazi)[1]
        b = kanit_birlestir(ka, kd)
        self.assertEqual(b.count("₺8,99"), 1, b)
        self.assertIn("₺10,90 DC", b)
        self.assertEqual(kanit_birlestir("AC 9", None), "AC 9")
        self.assertEqual(kanit_birlestir("birinci metin", "bambaşka bir metin"), "birinci metin … bambaşka bir metin")


class Tarih(unittest.TestCase):
    def k(self, govde, baslik="", ozet=""):
        return O.kampanya_tarihleri(baslik, ozet, govde, BUGUN)

    def test_aralik_yil_sonda(self):
        self.assertEqual(self.k("Kampanya, 1 Kasım-30 Kasım 2025 tarihleri arasında geçerlidir."), ("2025-11-01", "2025-11-30"))

    def test_sayisal(self):
        self.assertEqual(self.k("Kampanya 3.11.2026 – 31.12.2026 tarihine kadar geçerlidir."), ("2026-11-03", "2026-12-31"))

    def test_ay_boyunca(self):
        self.assertEqual(self.k("Aralık ayı boyunca 45 ilde %30 indirim. Kampanya 31 Aralık 2026 saat 23:59 'a kadar geçerlidir."),
                         ("2026-12-01", "2026-12-31"))

    def test_itibaren_bitissiz(self):
        self.assertEqual(self.k("14.09.2026 tarihinden itibaren Favori İstasyon Kampanyası yalnızca DC istasyonlarda geçerlidir."),
                         ("2026-09-14", None))

    def test_yilsiz_gecen_ay(self):
        self.assertEqual(self.k("20–30 Kasım tarihleri arasında 10,90 TL/kWh kampanyalı fiyat"), ("2026-11-20", "2026-11-30"))

    def test_yilsiz_tarih_yil_secimi(self):
        self.assertEqual(O.tarihleri_bul("5 Ocak", dt.date(2026, 3, 1)), [dt.date(2026, 1, 5)])
        self.assertEqual(O.tarihleri_bul("5 Ocak", dt.date(2026, 12, 20)), [dt.date(2027, 1, 5)])   # Aralık sonu → gelecek Ocak
        self.assertEqual(O.tarihleri_bul("28 Aralık", dt.date(2027, 1, 3)), [dt.date(2026, 12, 28)])  # Ocak başı → geçen Aralık

    def test_tarih_yok(self):
        self.assertEqual(self.k("Her ayın son günü %30 indirim."), (None, None))

    def test_baglanti_yazisi(self):
        d = O.tarihleri_bul("16 Şubat 2026 - 31 Aralık 2026 Vodafone Red Kampanyası", BUGUN)
        self.assertEqual((min(d), max(d)), (dt.date(2026, 2, 16), dt.date(2026, 12, 31)))

    def test_buyuk_harf_ay(self):
        self.assertEqual(O.tarihleri_bul("31 ARALIK 2026", BUGUN), [dt.date(2026, 12, 31)])

    def test_acik_aralik_once(self):
        # Gövdede başka tarihler de var (yayın tarihi, eski kampanya); açıkça yazılan aralık esas alınır
        govde = ("Yayın: 28.11.2026. KAMPANYA TARİHLERİ : 1.12.2026 - 4.1.2027 SON 29 GÜN. "
                 "Geçen yıl 1.12.2025 tarihinde başlayan kampanyanın devamıdır.")
        self.assertEqual(self.k(govde), ("2026-12-01", "2027-01-04"))

    def test_aralik_bul(self):
        self.assertEqual(O.aralik_bul("1-31 Aralık 2026 tarihleri arasında", BUGUN), (dt.date(2026, 12, 1), dt.date(2026, 12, 31)))
        self.assertEqual(O.aralik_bul("17 Kasım 2026 – 29 Aralık 2026 salı günleri", BUGUN),
                         (dt.date(2026, 11, 17), dt.date(2026, 12, 29)))
        self.assertEqual(O.aralik_bul("1 Aralık ile 31 Aralık 2026 arasında", BUGUN), (dt.date(2026, 12, 1), dt.date(2026, 12, 31)))
        self.assertIsNone(O.aralik_bul("31 Aralık 2026'ya kadar", BUGUN))

    def test_tek_tarih_bitis(self):
        # Yalnız bir tarih geçiyorsa o bitiş tarihidir; başlangıç = bitiş yapılmaz (yoksa "yakında" görünür)
        self.assertEqual(self.k("Kampanya 31 Ocak 2027 tarihine kadar geçerlidir. Solarşarj istasyonlarında %10 indirim."),
                         (None, "2027-01-31"))


class Metin(unittest.TestCase):
    def test_noktali_buyuk_sayfa_hizli(self):
        # Eski "(\s*\.\s*){2,}" deseni bu tür sayfada dakikalarca takılıyordu (GIL'i tutup tüm taramayı durduruyordu)
        import time
        h = "<p>" + ". " * 30000 + "x</p>" + ("<div>Kampanya . . . metni</div>" * 2000)
        t0 = time.process_time()
        O.metin(h, nokta=True)
        self.assertLess(time.process_time() - t0, 2)

    def test_iki_kez_kacislanmis_meta(self):
        h = '<meta name="description" content="se&amp;ccedil;ili elektrikli ara&amp;ccedil; &amp;uuml;ye">'
        self.assertEqual(O.meta(h, "description"), "seçili elektrikli araç üye")
        self.assertEqual(O.meta('<meta name="description" content="A &amp; B">', "description"), "A & B")


class Baslik(unittest.TestCase):
    def test_temizle(self):
        self.assertEqual(O.baslik_temizle("27 Ağustos 2026 - 07 Eylül 2026 SÜRESİ DOLDU 30 Ağustos Kampanyası"), "30 Ağustos Kampanyası")
        self.assertEqual(O.baslik_temizle("Ford Kullanıcılarına Özel %4 İndirim | Kampanyalar | WAT Mobilite"), "Ford Kullanıcılarına Özel %4 İndirim")
        self.assertEqual(O.baslik_temizle("#Duyuru Togg Sahiplerine Özel"), "Togg Sahiplerine Özel")

    def test_bitti(self):
        self.assertTrue(O.BITTI_RE.search("27 Ağustos 2026 - 07 Eylül 2026 SÜRESİ DOLDU"))
        self.assertFalse(O.BITTI_RE.search("Şarj işlemi tamamlandıktan sonra puan yüklenir"))


class Araclo(unittest.TestCase):
    HTML = ('<html><head><script type="application/ld+json">{"dateModified":"2026-12-02T17:48:24+03:00"}</script></head><body>'
            "<div>Tümü DC Hızlı AC Yavaş 26 sağlayıcı</div>"
            '<a href="/elektrikli-arac-sarj-tarifeleri/5sarj">5Şarj</a> <span>4 tarife</span> DC 15,90 ₺ AC 8,99 ₺ '
            '<a href="/elektrikli-arac-sarj-tarifeleri/aksa-sarj">Aksa Sarj</a> 2 tarife DC 11,99 - 13,99 ₺ AC 9,90 - 10,90 ₺ '
            "Enyakit 1 tarife DC 14,90 ₺ RST Charge Point 2 tarife DC 13,99 ₺ AC 5,90 ₺ "
            "Voltrun 4 tarife DC 12,90 ₺ AC 9,90 ₺ ZES 3 tarife DC 12,99 - 16,49 ₺ AC 10,99 ₺ "
            "<p>Not: Tarifeler otomatik olarak toplanmaktadır.</p></body></html>")

    def test_ayristir(self):
        a = O.araclo_ayristir(self.HTML, "https://www.araclo.com/elektrikli-arac-sarj-tarifeleri")
        self.assertEqual(a["tarih"], "2026-12-02")
        f = a["firmalar"]
        self.assertEqual(f["Aksa Sarj"], {"ac": [9.9, 10.9], "dc": [11.99, 13.99],
                                          "link": "https://www.araclo.com/elektrikli-arac-sarj-tarifeleri/aksa-sarj"})
        self.assertEqual(f["Enyakit"]["ac"], None)
        self.assertEqual(f["RST Charge Point"]["ac"], [5.9, 5.9])
        self.assertEqual(f["5Şarj"]["dc"], [15.9, 15.9])
        self.assertEqual(len(f), 6)


if __name__ == "__main__":
    unittest.main(verbosity=1)

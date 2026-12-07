"""İnternetsiz testler: kampanya metninden indirim koşulları (indirim.py) ve istasyon eşleştirme.
Metinler firmaların/bankaların Aralık 2026 kampanya sayfalarından kısaltılarak alındı.
Çalıştır:  py -X utf8 -m unittest test.test_indirim   (toplayici klasöründe)"""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import indirim as I
import topla as T

OTOPRIZ_LISTE = (
    ". Kampanya Detayları . Seçili İstasyonlarda %30 İndirim Aralık'ta da Devam Ediyor! . Aralık ayı boyunca 45 ilde , "
    "belirlenen Otopriz istasyonlarında %30 indirim ile aracınızı daha uygun fiyata şarj edebilirsiniz . Nasıl Yararlanırım? . "
    "İndirim, işlem sonunda faturanıza otomatik olarak yansır — ekstra bir kod veya işlem gerekmez . Kampanyaya Dahil İstasyonlar . "
    "Adana . Akkaya Petrol, Pozantı . Eroğlu Petrol, Pozantı . Adıyaman . Aryon Altınşehir AVM, Adıyaman Merkez . "
    "Bartın . Bartın Belediyesi, Merkez . Batman . HFC Meidan, Merkez . Bingöl . Miliamall AVM, Bingöl Merkez . "
    "Bitlis . Yeşilırmak Otel, Bitlis Merkez . ⚠️ Kampanya Koşulları . Kampanya yalnızca yukarıda listelenen Otopriz "
    "istasyonlarında geçerlidir . İndirim, diğer kampanya ve indirimlerle birleştirilemez . Sıkça Sorulan Sorular (S.S.S.) . "
    "4. AC ve DC şarj işlemlerinin ikisinde de geçerli mi? . Evet .")
OTOPRIZ_GUN = (
    ". Kampanya Detayları . Ayın Otopriz Günü: Son Gün, En Yüksek İndirim! . Her Ayın Son Günü Artık \"Ayın Otopriz Günü\" . "
    "Ayın son günü, %30 indirim Otopriz kullanıcılarını bekliyor . Kampanya, yalnızca DC (hızlı şarj) cihazlarında geçerlidir . "
    "Kampanya kapsamında tüm kullanıcılar otomatik olarak faydalanır . Herhangi bir katılım, kod veya aktivasyon gerekmez . "
    "Şarj işleminin %90 doluluk seviyesine ulaşmasından sonra işlemi durdurma hakkı Otopriz’e aittir .")
OTOPRIZ_FAVORI = (
    ". Favorini Seç, %10 İndirimin Keyfini Çıkar! . 14.09.2026 tarihinden itibaren Favori İstasyon Kampanyası yalnızca DC "
    "(yüksek hızlı) istasyonlarda geçerlidir . Buradan seçeceğin 2 DC (yüksek hızlı) istasyonu favori istasyonun olarak belirle . "
    "Lokasyonunda hem AC hem DC istasyon varsa indirim yalnızca DC şarj işlemlerinde geçerli olur; yalnızca AC istasyonu "
    "bulunan lokasyonlar favori istasyon listesinde görünmez . Favorini seçtikten sonra ekstra hiçbir işlem yapmana gerek yok .")
WAT_SALI = (
    ". WAT’la Avantajı KATLA! Salı Mode ON! . Salı Mode ON! %10 İndirim Her Salı Seni Bekliyor! . Kampanya, 17 Kasım 2026 – "
    "29 Aralık 2026 tarihleri arasındaki salı günlerinde geçerlidir . Kampanya kapsamında tüm AC ve DC şarj tarifelerinde %10 "
    "indirim uygulanır . İndirim, şarj ücretine otomatik olarak uygulanır . Kampanya, aynı şarj işleminde başka bir kampanya "
    "veya indirimle birleştirilemez .")
ZES_VODAFONE = (
    ". Vodafone Red Kampanyası . Kampanya, Vodafone Red (Red Premium & Red Elite) müşterilerine 16 Şubat 2026 – 31 Aralık 2026 "
    "tarihleri arasında geçerlidir . Kod tanımlamasıyla gerçekleştirilen her şarj dolum işlemine %15 indirim uygulanacaktır . "
    "Kampanyaya Solarşarj şarj istasyonları dahil değildir . Her şarjlanma öncesi Vodafone Happy uygulamasından ilgili indirim "
    "kodunun alınıp Zes mobil uygulamasına tanımlanması gerekmektedir .")

VAKIF = (
    "Ana Sayfa > Kampanyalar > Elektrikli şarj istasyonlarından harcamalarınıza %20 indirim! . Elektrikli şarj istasyonlarından "
    "harcamalarınıza %20 indirim! . VakıfBank bireysel kredi kartı ile 1-31 Aralık 2026 tarihleri arasında VakıfBank üye iş "
    "yerlerinde seçili elektrikli şarj istasyonlarından yapacağınız harcamaların %20'si değerinde ekstre indirimi sunulacaktır . "
    "Kampanya kapsamında indirim tutarı aylık en fazla 300 TL'dir . Kampanyaya 5.000 TL ve üzeri işlemler dahil değildir . "
    "Kampanyaya dahil olan elektrikli şarj istasyonları: TRUGO, ZES, CTG ELEKTRİK, ENYAKIT, MyCharge, VOLTRUN, HUNAT ENERJİ . "
    "Kampanyaya ticari kartlar, Bankomat Kartlar ve Recycle Card ile yapılan alışverişler, puan kullanımı işlemleri dahil değildir . "
    "Bu kampanya diğer kampanyalar ile birleştirilemez . İlginizi Çekebilecek Kampanyalar . TROY Bankomat Kart ile akaryakıt "
    "alışverişlerinize 400 TL Bankomat . Platinum kartlar ile yurt dışı alışverişlerinde %5 indirim! .")
MAXIMUM_BASLIK = "Elektrikli Araç Şarj İstasyonlarından Yapacağınız Ödemelerinize 500 TL MaxiPuan Fırsatı!"
MAXIMUM = (
    f". {MAXIMUM_BASLIK} . KAMPANYA TARİHLERİ : 1.12.2026 - 4.1.2027 . 1 Aralık 2026 – 4 Ocak 2027 tarihleri arasında İş "
    "Bankası TROY logolu aidatlı bireysel kredi kartlarınız ile elektrikli araç şarj istasyonlarından yapacağınız her 400 TL ve "
    "üzeri ödemenize %20 oranında, toplamda 500 TL’ye varan MaxiPuan . Katılmak için: Maximum Mobil ve İşCep’te “KATIL” "
    "butonuna tıklamanız yeterlidir . Kampanyaya dahil olmayan kartlar ve işlemler: kampanyaya dahil firma listesinde yer "
    "almayan noktalardan yapılacak dolum işlemleri kampanya kapsamında değerlendirilmeye alınmayacaktır. 3.000 TL ve üzeri "
    "işlemler kampanyaya dahil değildir . Bir müşteri, kampanya kapsamında işlem başına en fazla 100 TL, kampanya süresi "
    "boyunca ise en fazla 500 TL MaxiPuan kazanabilir. 400 TL altı ve 3.000 TL ve üzeri işlemler ödül hesaplamasına dahil "
    "değildir . Kampanyaya dahil firmaların detayları için tıklayınız . Geçmiş Kampanyalarımız . 20 Ekim 2026 "
    f"{MAXIMUM_BASLIK} 20 Ekim -30 Kasım 2026 tarihleri arasında her 300 TL ve üzeri ödemenize %20 oranında .")
MAXIMUM_HTML = ('<p>Kampanyaya dahil firmaların detayları için <a href="https&#58;//www.isbank.com.tr/contentmanagement/'
                'Documents/kasim_firma_listesi_2026.pdf">tıklayınız.</a></p>')
ISBANK_PDF = ("Dahil firma listesi:\n1. 360 enerji\n2. 5 Şarj\n3. Astorşarj\n4. Bee full\n5. Enyakıt\n6. EPSIS\n7. Eşarj\n"
              "8. G-charge\n9. Oncharge\n10. RHG Enertürk\n11. Tesla\n12. Trugo\n13. Uşarj\n14. Vec\n15. Voltla\n16. Voltrun\n"
              "17. Wat mobilite\n18. Zes\n19. Wattreise Charge\n20. Ovolt Sarj\n21. Zeplin")
BANKKART_BASLIK = "Elektrikli Şarj İstasyonlarında 750 TL Jest Lira"
BANKKART = (
    f". {BANKKART_BASLIK} . {BANKKART_BASLIK} . Kampanya Dönemi . 01 - 31 Aralık 2026 . Kampanya Koşulları . Bireysel Bankkart "
    "kredi kartınız ile Bankkart anlaşmalı Elektrikli Şarj İstasyonları üye işyerlerimizde Bankkart POS'undan 1-31 Aralık 2026 "
    "tarihleri arasında tek seferde yapacağınız her ödemenizde %20, toplam 750 TL Jest Lira kazanabilirsiniz . Kampanyaya "
    "Bankkart Mobil 'den katılabilirsiniz . Anlaşmalı şarj istasyonları için tıklayınız . Kampanya müşteri bazındadır ve bir "
    "müşteri en fazla 750 TL Jest Lira kazanabilecektir . Kampanya başka kampanyalarla birleştirilemez .")
BANKKART_HTML = '<p>Anlaşmalı şarj istasyonları için <a href="https://www.bankkart.com.tr/medium/document-file-193.vsf">tıklayınız.</a></p>'
BANKKART_PDF = ("ADI İNTERNET ADRESİ\nTRUGO trugo.com.tr/network\nWat Mobilite watmobilite.com\nEŞARJ esarj.com\nAstorşarj "
                "astorsarj.com.tr\nPetrol Ofisi petrolofisi.com.tr\nVoltrun voltrun.com\nOtopriz otopriz.com.tr\nOtojet "
                "oto-jet.com.tr\nEnyakıt enyakit.com.tr\nZeplin zeplinenerji.com.tr")
QNB_BASLIK = "Elektrikli Araç Şarj İstasyonlarında 500 TL'ye Varan ParaPuan Kazanın!"
QNB = (
    f". {QNB_BASLIK} . Ana Sayfa . Kampanyalar . QNB bireysel kredi kartlarınızla 1 - 31 Aralık 2026 tarihleri arasında yurt "
    "içi elektrikli araç şarj istasyonlarında her 750 TL ve üzeri harcamanızda 50 TL değerinde, toplamda 500 TL'ye varan "
    "ParaPuan hediye! . Kampanyaya harcama yapmadan önce QNB Mobil/Kampanyalar menüsünden kayıt olabilirsiniz . Kampanya "
    "elektrikli araç şarj istasyonlarında yapılan harcamaları kapsamaktadır . Miles&Smiles ve Ticari kredi kartları kampanyaya "
    "dahil değildir . Önceki Kampanya . Tüm Kampanyalar . Sonraki Kampanya .")
GARANTI = (
    ". Ovolt'ta 350 TL ve üzeri alışverişe 75 TL bonus! . KATILMAK İÇİN . İlk harcamadan önce, BonusFlaş'tan \"HEMEN KATIL\"ın "
    "tıklanması gerekmektedir . Ovolt'ta tek seferde gerçekleştirilen, 350 TL ve üzeri harcamaya 75 TL bonus verilecektir . "
    "Kampanya kapsamında bir müşteri sadece 350 TL ve üzerindeki ilk harcamasında 75 TL bonus, toplam 750 TL bonus kazanabilir . "
    "İLGİNİZİ ÇEKEBİLECEK DİĞER KAMPANYALAR . PttAVM'de Garanti BBVA TROY 1.000 TL'ye varan indirim fırsatı! . Converse'te "
    "5.000 TL ve üzeri alışverişe 500 TL Converse bonus .")
SOLAR = (
    ". Mastercard Ticari Kart ile Solarşarj şarj istasyonlarında %10 indirim! . Mastercard Ticari Kart sahipleri, Solarşarj "
    "elektrikli araç şarj istasyonlarında %10 indirim fırsatından yararlanabilir . Mastercard Ticari Kartınızla “Hemen Katıl” "
    "butonuna tıklayarak kampanya kodunuzu alın .")


class FirmaKampanyasi(unittest.TestCase):
    def test_il_il_istasyon_listesi_batman_satiri(self):
        ind = I.firma_kosullari("Seçili İstasyonlarda %30 İndirim Aralık'ta da Devam Ediyor!", OTOPRIZ_LISTE)
        self.assertEqual(ind["oran"], 30)
        self.assertEqual(ind["kapsam"], "istasyon")
        self.assertEqual(ind["batman"], [{"ad": "HFC Meidan", "ilce": "Merkez"}])
        self.assertTrue(ind["otomatik"] and ind["birlesmez"])
        self.assertNotIn("tip", ind, "AC ve DC'de geçerli")
        self.assertNotIn("kisi", ind, "'kod veya işlem gerekmez' kişisel koşul değildir")

    def test_listede_batman_yoksa(self):
        metin = OTOPRIZ_LISTE.replace("Batman . HFC Meidan, Merkez . ", "")
        self.assertEqual(I.firma_kosullari("Seçili İstasyonlarda %30 İndirim", metin)["kapsam"], "batman_yok")

    def test_ayin_son_gunu_yalniz_dc(self):
        ind = I.firma_kosullari("Ayın Otopriz Günü: Son Gün, En Yüksek İndirim!", OTOPRIZ_GUN)
        self.assertEqual((ind["oran"], ind["tip"], ind["gun"], ind["kapsam"]), (30, "dc", "ay_sonu", "tum"))
        self.assertTrue(ind["otomatik"])

    def test_favori_dc_tuzagi(self):
        ind = I.firma_kosullari("Favorini Seç, %10 İndirimin Keyfini Çıkar!", OTOPRIZ_FAVORI)
        self.assertEqual((ind["oran"], ind["tip"], ind["kisi"]), (10, "dc", ["favori"]),
                         "'yalnızca AC istasyonu bulunan lokasyonlar … görünmez' AC kısıtı değildir")

    def test_dogum_gunu(self):
        ind = I.firma_kosullari("Doğum Günü Kampanyası", ". Doğum gününüzün bulunduğu ay içerisinde bir şarj işleminde %20 indirim .")
        self.assertEqual((ind["oran"], ind["kisi"]), (20, ["dogum"]))

    def test_sali_gunu(self):
        ind = I.firma_kosullari("WAT’la Avantajı KATLA! Salı Mode ON!", WAT_SALI)
        self.assertEqual((ind["oran"], ind["gun"], ind["kapsam"]), (10, "salı", "tum"))
        self.assertTrue(ind["otomatik"])
        self.assertNotIn("tip", ind)

    def test_marka_ve_togg(self):
        self.assertEqual(I.firma_kosullari("Ford Kullanıcılarına Özel %4 İndirim", ". Ford elektrikli araç sahipleri %4 indirimli .")["kisi"], ["marka:ford"])
        b = "Togg Sahiplerine Özel: Trugo DC Şarj İstasyonları'nda %20 İndirim"
        ind = I.firma_kosullari(b, f". {b} . 7 Ağustos 2026 . Togg sahiplerine özel: Trugo DC şarj istasyonlarında %20 indirim . "
                                   "Öne Çıkan Haberler . Türkiye'de 3.000 DC sokete ulaşan ilk şarj ağı olarak … Aracınızı taktığınız "
                                   "anda şarj otomatik olarak başlar .")
        self.assertEqual((ind["oran"], ind["tip"], ind["kisi"]), (20, "dc", ["togg"]), "alttaki haberler okunmamalı")
        self.assertNotIn("otomatik", ind)

    def test_musteri_ve_kod(self):
        ind = I.firma_kosullari("Vodafone Red Kampanyası", ZES_VODAFONE)
        self.assertEqual((ind["oran"], ind["kisi"]), (15, ["musteri", "kod"]))

    def test_oransiz_kampanya_yok(self):
        self.assertIsNone(I.firma_kosullari("OtoPriz'de Şarjını Yap, Obilet'te Seyahat Avantajını Yakala!",
                                            ". Tek seferde 500 TL ve üzeri şarj işlemini gerçekleştir, Obilet indirim kodunu SMS ile al ."))

    def test_tablo_bicimi_sabit_fiyat(self):
        satirlar = " . ".join(f"{il} Merkez Otel {i} DC 10,99" for i, il in enumerate(["Muğla", "Ankara", "İzmir", "Mardin", "Bursa"]))
        ind = I.firma_kosullari("Avantajlı Şarj Noktaları", f". Avantajlı Şarj Noktaları . İl İlçe Lokasyon . {satirlar} . "
                                                           "Batman Merkez Petrolcity AVM DC 9,99 .")
        self.assertEqual(ind["batman"], [{"ad": "Petrolcity AVM", "ilce": "Merkez", "tip": "dc", "fiyat": 9.99}])


class BankaKampanyasi(unittest.TestCase):
    def setUp(self):
        self._pdf = I.pdf_metni
        self.pdfler = {}
        I.pdf_metni = lambda url, timeout=20: self.pdfler.get(url)

    def tearDown(self):
        I.pdf_metni = self._pdf

    def test_vakifbank_aylik_tavan_ust_sinir_firma_listesi(self):
        ind = I.banka_kosullari("Elektrikli şarj istasyonlarından harcamalarınıza %20 indirim!", VAKIF)
        self.assertEqual((ind["oran"], ind["tavan_ay"], ind["ust"]), (20, 300, 5000))
        self.assertEqual(ind["firmalar"], ["enyakit", "trugo", "voltrun", "zes"])
        self.assertEqual((ind["kapsam"], ind["liste_kaynak"], ind["odul"]), ("liste", "sayfa", "indirim"))
        self.assertNotIn("alt", ind, "altta 'ilginizi çekebilecek' kampanyalar okunmamalı")

    def test_maximum_pdf_listesi_ve_gecmis_kampanya_kesilir(self):
        self.pdfler["https://www.isbank.com.tr/contentmanagement/Documents/kasim_firma_listesi_2026.pdf"] = ISBANK_PDF
        ind = I.banka_kosullari(MAXIMUM_BASLIK, MAXIMUM, MAXIMUM_HTML, "https://www.maximum.com.tr/kampanyalar/x")
        self.assertEqual((ind["oran"], ind["alt"], ind["ust"], ind["islem_tavan"], ind["tavan"]), (20, 400, 3000, 100, 500))
        self.assertEqual((ind["kapsam"], ind["liste_kaynak"], ind["odul"]), ("liste", "pdf", "puan"))
        self.assertEqual(ind["firmalar"], ["astor", "beefull", "enyakit", "esarj", "oncharge", "ovolt", "tesla", "trugo",
                                           "voltrun", "wat", "zes"])
        self.assertEqual(ind["kart_notu"], "yalnız TROY logolu kartlarla")

    def test_pdf_okunamazsa_kapsam_bilinmiyor(self):
        ind = I.banka_kosullari(MAXIMUM_BASLIK, MAXIMUM, MAXIMUM_HTML, "https://www.maximum.com.tr/kampanyalar/x")
        self.assertEqual((ind["kapsam"], ind.get("firmalar")), ("bilinmiyor", None))

    def test_bankkart_otopriz_dahil(self):
        self.pdfler["https://www.bankkart.com.tr/medium/document-file-193.vsf"] = BANKKART_PDF
        ind = I.banka_kosullari(BANKKART_BASLIK, BANKKART, BANKKART_HTML, "https://www.bankkart.com.tr/kampanyalar/akaryakit/x")
        self.assertEqual((ind["oran"], ind["tavan"]), (20, 750))
        self.assertEqual(ind["firmalar"], ["astor", "enyakit", "esarj", "otojet", "otopriz", "trugo", "voltrun", "wat"])
        self.assertNotIn("alt", ind)

    def test_qnb_sabit_odul_tum_istasyonlar(self):
        ind = I.banka_kosullari(QNB_BASLIK, QNB)
        self.assertEqual((ind.get("oran"), ind["sabit"], ind["alt"], ind["tavan"]), (None, 50, 750, 500))
        self.assertEqual(ind["kapsam"], "tum", "'ticari kartlar kampanyaya dahil değildir' firma listesi demek değil")

    def test_garanti_alttaki_kampanyalar_okunmaz(self):
        ind = I.banka_kosullari("Ovolt'ta 350 TL ve üzeri alışverişe 75 TL bonus!", GARANTI)
        self.assertEqual((ind["sabit"], ind["alt"], ind["tavan"], ind["firmalar"]), (75, 350, 750, ["ovolt"]))

    def test_takip_edilmeyen_firmaya_ozel_ve_ticari_kart(self):
        ind = I.banka_kosullari("Mastercard Ticari Kart ile Solarşarj şarj istasyonlarında %10 indirim!", SOLAR)
        self.assertEqual(ind["kapsam"], "bilinmiyor")
        self.assertEqual(ind["ozel_kart"], "Mastercard Ticari Kart")

    def test_oran_da_sabit_de_yoksa_none(self):
        self.assertIsNone(I.banka_kosullari("TOGG Taşıt Kredisi", ". Togg'a özel taşıt kredisi faiz oranları ."))


class Yardimcilar(unittest.TestCase):
    def test_tutar(self):
        self.assertEqual((I.tutar("5.000"), I.tutar("750"), I.tutar("1.000,50"), I.tutar("12,5")), (5000, 750, 1000.5, 12.5))

    def test_firma_adlari(self):
        self.assertEqual(I.firmalari_bul("Wattreise Charge, Uşarj, Voltla"), [], "benzer adlar karışmamalı")
        self.assertEqual(I.firmalari_bul("Bee full · Ovolt Sarj · SHARZ.NET · Astorşarj · EŞARJ"), ["astor", "beefull", "esarj", "ovolt"])
        self.assertEqual(I.firmalari_bul("TRUGO trugo.com.tr/network\nZes\nWat mobilite"), ["trugo", "wat", "zes"])

    def test_bolum_ayni_baslik_tekrari_kesilir(self):
        b = "Elektrikli Araç Şarj İstasyonlarında Fırsat"
        m = I.bolum(b, f"menü . {b} . " + "a" * 500 + f" . {b} . eski kampanya")
        self.assertNotIn("eski kampanya", m)


LOK = [
    {"ad": "HFC Mimarlık", "ilce": "Merkez", "anahtar": "ŞRJ/17470", "diger_adlar": [],
     "firmalar": [{"firma": "otopriz", "adlar": ["HFC Mimarlık"]}]},
    {"ad": "Petrolcity AVM", "ilce": "Merkez", "anahtar": "ŞRJ/5719", "diger_adlar": ["Petrolcity"],
     "firmalar": [{"firma": "otopriz", "adlar": ["Petrolcity"]}, {"firma": "trugo", "adlar": ["Petrolcity AVM"]}]},
    {"ad": "Kofan", "ilce": "Merkez", "anahtar": "ŞRJ/6405", "diger_adlar": [], "firmalar": [{"firma": "otopriz", "adlar": ["Kofan"]}]},
    {"ad": "Kofan Petrol Kozluk", "ilce": "Kozluk", "anahtar": "ŞRJ/9999", "diger_adlar": [], "firmalar": [{"firma": "otopriz", "adlar": []}]},
]


class IstasyonEslestirme(unittest.TestCase):
    def test_ortak_ayirt_edici_kelime(self):
        e, y = I.istasyon_eslestir([{"ad": "HFC Meidan", "ilce": "Merkez"}], LOK, "otopriz")
        self.assertEqual(([x["anahtar"] for x in e], y), (["ŞRJ/17470"], []))

    def test_baska_firmanin_istasyonu_eslesmez(self):
        e, y = I.istasyon_eslestir([{"ad": "HFC Meidan", "ilce": "Merkez"}], LOK, "trugo")
        self.assertEqual((e, y), ([], ["HFC Meidan, Merkez"]))

    def test_iki_konuma_uyarsa_eslesmez(self):
        e, y = I.istasyon_eslestir([{"ad": "Kofan Petrol", "ilce": None}], LOK, "otopriz")
        self.assertEqual((e, y), ([], ["Kofan Petrol"]))

    def test_ilce_ayirt_eder(self):
        e, _ = I.istasyon_eslestir([{"ad": "Kofan Petrol", "ilce": "Kozluk"}], LOK, "otopriz")
        self.assertEqual([x["anahtar"] for x in e], ["ŞRJ/9999"])

    def test_genel_kelimeler_tek_basina_eslesmez(self):
        e, y = I.istasyon_eslestir([{"ad": "Merkez Petrol AVM", "ilce": "Merkez"}], LOK, "otopriz")
        self.assertEqual(e, [])

    def test_topla_baglar(self):
        ind = {"oran": 30, "kapsam": "istasyon", "batman": [{"ad": "HFC Meidan", "ilce": "Merkez"}, {"ad": "Yok Böyle", "ilce": "Merkez"}]}
        T.istasyonlari_bagla(ind, LOK, "otopriz")
        self.assertEqual(ind, {"oran": 30, "kapsam": "istasyon", "istasyonlar": ["ŞRJ/17470"], "eslesmeyen": ["Yok Böyle, Merkez"]})


if __name__ == "__main__":
    unittest.main(verbosity=1)

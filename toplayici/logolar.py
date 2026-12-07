"""Firma logolarını tek bir görselde (sprite) toplar → docs/ikon/firmalar.jpg

Bilgisayarda elle çalıştırılır (GitHub iş akışında çalışmaz):  python -X utf8 logolar.py
Kaynak: firmanın App Store uygulama simgesi (Apple'ın herkese açık iTunes arama servisi);
uygulaması olmayanlar için firmanın kendi sitesindeki simge. Yeni firma eklenince aşağıya yaz,
çalıştır, çıktıdaki LOGO_SIRA satırını docs/app.js'e kopyala, app.css'teki firmalar.jpg?v= ile
sw.js'teki sürümü artır.
"""
import io, json, sys, urllib.request
from pathlib import Path

from PIL import Image

KOK = Path(__file__).resolve().parent
HEDEF = KOK.parent / "docs" / "ikon" / "firmalar.jpg"
HUCRE = 96

APP_STORE = {        # firma id → App Store uygulama numarası (satıcı adı firmayla eşleşiyor, 7 Ara 2026)
    "asplus": 6502053778, "astor": 1658407530, "esarj": 982709995, "fastgo": 6743792892, "otojet": 6444728320,
    "otopriz": 6447184127, "sarjmatik": 6472033660, "trugo": 6443913003, "turuncu": 6444674568,
    "tuvturk": 6450995339, "voltrun": 1242236792, "wat": 6754679342, "zes": 1401503272,
}
SITE = {             # App Store'da uygulaması bulunamayanlar: sitenin kendi simgesi
    "checkpoint": "https://checkpoint.com.tr/images/icons/icon-192.png",
    "promaster": "https://promastersarj.com/wp-content/uploads/2025/03/cropped-promasterfaviconnn-192x192.png",
}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


def indir(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()


def main():
    adresler = dict(SITE)
    sonuc = json.loads(indir("https://itunes.apple.com/lookup?country=tr&id=" + ",".join(map(str, APP_STORE.values()))))
    numara = {x["trackId"]: x for x in sonuc["results"]}
    for fid, n in APP_STORE.items():
        if n not in numara:
            sys.exit(f"{fid}: App Store'da {n} numaralı uygulama bulunamadı")
        adresler[fid] = numara[n]["artworkUrl512"]
    sira = sorted(adresler)
    sprite = Image.new("RGB", (HUCRE * len(sira), HUCRE), "white")
    for i, fid in enumerate(sira):
        im = Image.open(io.BytesIO(indir(adresler[fid]))).convert("RGBA")
        zemin = Image.new("RGBA", im.size, "white")
        im = Image.alpha_composite(zemin, im).convert("RGB")
        if fid in SITE:                       # site simgesi kenara dayalı olabilir: biraz boşluk bırak
            k = Image.new("RGB", (int(im.width * 1.25), int(im.height * 1.25)), "white")
            k.paste(im, ((k.width - im.width) // 2, (k.height - im.height) // 2))
            im = k
        sprite.paste(im.resize((HUCRE, HUCRE), Image.LANCZOS), (i * HUCRE, 0))
        print(f"  {fid:<11} {adresler[fid][:90]}")
    HEDEF.parent.mkdir(parents=True, exist_ok=True)
    sprite.save(HEDEF, "JPEG", quality=88, optimize=True, progressive=True)
    print(f"\n{HEDEF} · {HEDEF.stat().st_size // 1024} KB")
    print("app.js'teki satır:\n  var LOGO_SIRA = " + json.dumps(sira) + ";")


if __name__ == "__main__":
    main()

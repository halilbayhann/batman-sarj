// =====================================================================
// Batman Şarj → "şimdi güncelle" köprüsü  (Supabase Edge Function, adı: batman-guncelle)
// ---------------------------------------------------------------------
// Uygulamadaki ↻ düğmesi bu fonksiyonu çağırır; fonksiyon GitHub'daki "Güncelle" iş akışını başlatır.
// GitHub anahtarı yalnız burada, Supabase "Secrets" içinde (GH_TOKEN) durur; sayfaya hiç gitmez.
// Kötüye kullanım olmasın diye: iş akışı zaten çalışıyorsa ya da veri ARA_DK dakikadan yeniyse
// yeniden başlatmaz, yalnız durumu söyler. pg_cron da günde 3 kez bunu çağırır (zamanlayici.sql).
//
// Cevap (JSON): {durum:"basladi"} · {durum:"suruyor", baslangic} · {durum:"yeni", dk, bekle}
//               {durum:"bekle", bekle} · {durum:"hata", mesaj}
// Kurulum: KURULUM.txt — Secrets → GH_TOKEN; fonksiyon adı "batman-guncelle"; "Verify JWT" KAPALI.
// =====================================================================

const DEPO = "halilbayhann/batman-sarj";
const IS_AKISI = "guncelle.yml";
const DURUM_URL = "https://halilbayhann.github.io/batman-sarj/veri/durum.json";
const KOKENLER = ["https://halilbayhann.github.io"];
const ARA_DK = 10;            // son güncelleme bundan yeniyse yeniden başlatılmaz
const KISA_DK = 3;            // hemen biten (atlanan ya da hatalı) çalışmadan sonra bu kadar beklenir

function dkOnce(iso: string): number {
  // durum.json'daki saat Türkiye saatidir ve dilim bilgisi taşımaz
  const t = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "+03:00";
  return (Date.now() - Date.parse(t)) / 60000;
}

async function isle(req: Request): Promise<Response> {
  const koken = req.headers.get("origin") ?? "";
  const baslik = {
    "Access-Control-Allow-Origin": KOKENLER.includes(koken) ? koken : KOKENLER[0],
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "content-type",
    "Vary": "Origin",
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  };
  const cevap = (govde: Record<string, unknown>, kod = 200) => new Response(JSON.stringify(govde), { status: kod, headers: baslik });
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: baslik });
  if (req.method !== "POST") return cevap({ durum: "hata", mesaj: "yalnız POST" }, 405);

  const anahtar = (Deno.env.get("GH_TOKEN") ?? "").trim();
  if (!anahtar) return cevap({ durum: "hata", mesaj: "GH_TOKEN tanımlı değil" }, 500);
  const gh = (yol: string, secenek: RequestInit = {}) => fetch("https://api.github.com/repos/" + DEPO + yol, {
    ...secenek,
    headers: {
      "Authorization": "Bearer " + anahtar, "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "batman-sarj-guncelle", "Content-Type": "application/json",
    },
  });

  try {
    // 1) Süren ya da az önce biten çalışma var mı?
    const r = await gh(`/actions/workflows/${IS_AKISI}/runs?per_page=3`);
    if (!r.ok) return cevap({ durum: "hata", mesaj: `GitHub çalışma listesi ${r.status}` }, 502);
    const calismalar: { status: string; created_at: string }[] = (await r.json()).workflow_runs ?? [];
    const suren = calismalar.find((x) => x.status !== "completed");
    if (suren) return cevap({ durum: "suruyor", baslangic: suren.created_at });
    const son = calismalar[0];
    if (son && dkOnce(son.created_at) < KISA_DK) return cevap({ durum: "bekle", bekle: Math.max(1, Math.ceil(KISA_DK - dkOnce(son.created_at))) });

    // 2) Veri ne kadar yeni? (yayındaki durum.json; okunamazsa başlatılır)
    try {
      const d = await (await fetch(DURUM_URL + "?t=" + Date.now(), { headers: { "Cache-Control": "no-cache" } })).json();
      const dk = dkOnce(String(d.calisma));
      if (dk >= 0 && dk < ARA_DK) return cevap({ durum: "yeni", dk: Math.floor(dk), bekle: Math.max(1, Math.ceil(ARA_DK - dk)) });
    } catch (_) { /* durum okunamadı: güncellemek zararsız */ }

    // 3) Başlat
    const b = await gh(`/actions/workflows/${IS_AKISI}/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main" }) });
    if (b.status !== 204) return cevap({ durum: "hata", mesaj: `GitHub başlatma ${b.status}` }, 502);
    return cevap({ durum: "basladi" });
  } catch (e) {
    return cevap({ durum: "hata", mesaj: String(e).slice(0, 200) }, 500);
  }
}

Deno.serve(isle);

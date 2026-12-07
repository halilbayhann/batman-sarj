/* Batman Şarj — çevrimdışı önbellek.
   veri/durum: önce ağ (güncel olsun), ağ yoksa son kaydedilen.
   diğer her şey: önbellekten hemen, arkada tazele. */
// app.js / app.css değişince: index.html'deki ?v= ile buradaki sürümü birlikte artır
var AD = "bs-v4";
var KABUK = ["./", "index.html", "app.css?v=3", "app.js?v=4", "manifest.webmanifest", "ikon/ikon-192.png", "ikon/apple-touch-icon.png", "ikon/firmalar.jpg?v=1", "veri/harita.json?v=1", "veri/veri.json", "veri/durum.json"];

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(AD).then(function (c) { return c.addAll(KABUK); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (l) {
    return Promise.all(l.filter(function (k) { return k !== AD; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function agOnce(istek) {
  var yol = new URL(istek.url).pathname.replace(/^.*\/veri\//, "veri/");
  return fetch(istek).then(function (r) {
    if (r.ok) { var k = r.clone(); caches.open(AD).then(function (c) { c.put(yol, k); }); }
    return r;
  }).catch(function () {
    return caches.open(AD).then(function (c) { return c.match(yol); }).then(function (r) { return r || Response.error(); });
  });
}

function onbellekOnce(istek) {
  return caches.open(AD).then(function (c) {
    return c.match(istek).then(function (eski) {
      var taze = fetch(istek).then(function (r) { if (r.ok) c.put(istek, r.clone()); return r; }).catch(function () { return eski || Response.error(); });
      return eski || taze;
    });
  });
}

self.addEventListener("fetch", function (e) {
  var u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (/\/veri\/(veri|durum)\.json$/.test(u.pathname)) { e.respondWith(agOnce(e.request)); return; }
  if (e.request.mode === "navigate") {
    e.respondWith(fetch(e.request).then(function (r) {
      var k = r.clone(); caches.open(AD).then(function (c) { c.put("index.html", k); }); return r;
    }).catch(function () { return caches.match("index.html"); }));
    return;
  }
  e.respondWith(onbellekOnce(e.request));
});

"""Başsız tarayıcıyı (Windows'ta Edge, GitHub'ın Linux sunucusunda Chrome) Chrome DevTools Protokolü ile
süren küçük yardımcı (yalnız standart kütüphane). sarj-fiyatlari\\cdp.py'den uyarlandı."""
import base64, json, os, shutil, socket, struct, subprocess, sys, time, urllib.request
from pathlib import Path

WINDOWS_YOLLARI = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
LINUX_ADLARI = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]


def tarayici_bul():
    if os.environ.get("TARAYICI_YOLU") and os.path.exists(os.environ["TARAYICI_YOLU"]):
        return os.environ["TARAYICI_YOLU"]
    for y in WINDOWS_YOLLARI:
        if os.path.exists(y):
            return y
    for ad in LINUX_ADLARI:
        y = shutil.which(ad)
        if y:
            return y
    return None


def bos_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class WebSocket:
    def __init__(self, url, timeout=60):
        rest = url[5:]
        hostport, _, path = rest.partition("/")
        host, _, port = hostport.partition(":")
        self.sock = socket.create_connection((host, int(port or 80)), timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("el sıkışma kesildi")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("reddedildi")
        self._buf = head.split(b"\r\n\r\n", 1)[1]

    @staticmethod
    def frame(opcode, payload):
        header = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126); header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127); header += struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        return bytes(header) + bytes(b ^ mask[i & 3] for i, b in enumerate(payload))

    def _frames(self):
        data, pos, out = self._buf, 0, []
        while len(data) - pos >= 2:
            b1, b2 = data[pos], data[pos + 1]
            fin, op, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            off = pos + 2
            if n == 126:
                if len(data) - off < 2: break
                n = struct.unpack(">H", data[off:off + 2])[0]; off += 2
            elif n == 127:
                if len(data) - off < 8: break
                n = struct.unpack(">Q", data[off:off + 8])[0]; off += 8
            if len(data) - off < n: break
            out.append((bool(fin), op, data[off:off + n])); pos = off + n
        self._buf = data[pos:]
        return out

    def send_text(self, text):
        self.sock.sendall(self.frame(0x1, text.encode("utf-8")))

    def recv_text(self):
        # Bir TCP parçasında birden çok çerçeve gelebilir: çözülenleri kuyrukta tut, hiçbirini atma
        # (eski sürüm ilk mesajı döndürüp aynı parçadaki sonrakileri kaybediyordu → komut yanıtı gelmiyor sanılıyordu).
        if not hasattr(self, "_kuyruk"):
            self._kuyruk, self._parca = [], bytearray()
            self._kuyruk.extend(self._frames())  # el sıkışmayla birlikte gelmiş olabilecekler
        while True:
            while self._kuyruk:
                fin, op, payload = self._kuyruk.pop(0)
                if op == 0x8: raise ConnectionError("kapandı")
                if op == 0x9: self.sock.sendall(self.frame(0xA, payload)); continue
                if op == 0xA: continue
                self._parca += payload
                if fin:
                    msg, self._parca = bytes(self._parca), bytearray()
                    return msg.decode("utf-8", "replace")
            chunk = self.sock.recv(1 << 20)
            if not chunk: raise ConnectionError("koptu")
            self._buf += chunk
            self._kuyruk.extend(self._frames())


class Sekme:
    """Bir tarayıcı sekmesine bağlı CDP oturumu."""

    def __init__(self, ws_url):
        self.ws = WebSocket(ws_url)
        self._id = 0

    def call(self, method, params=None, timeout=60):
        self._id += 1
        mid = self._id
        self.ws.send_text(json.dumps({"id": mid, "method": method, "params": params or {}}))
        son = time.time() + timeout
        while time.time() < son:
            m = json.loads(self.ws.recv_text())
            if m.get("id") == mid:
                if "error" in m: raise RuntimeError(m["error"])
                return m.get("result", {})
        raise TimeoutError(method)

    def js(self, ifade, timeout=60):
        p = {"expression": ifade, "awaitPromise": True, "returnByValue": True}  # "timeout" verme: async betikten sonra sekmeyi kilitleyebiliyor
        r = self.call("Runtime.evaluate", p, timeout=timeout + 10)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", r["exceptionDetails"]))
        return r["result"].get("value")


class Tarayici:
    def __init__(self, profil, gorunur=False, hafif=False):
        yol = tarayici_bul()
        if not yol:
            raise RuntimeError("Tarayıcı (Edge/Chrome) bulunamadı")
        Path(profil).mkdir(parents=True, exist_ok=True)
        port = bos_port()
        args = [yol, f"--remote-debugging-port={port}", f"--user-data-dir={profil}", "--no-first-run",
                "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--mute-audio",
                "--disable-background-networking", "--disable-component-update", "--disable-default-apps",
                "--no-pings", "--disable-features=Translate,OptimizationHints,MediaRouter,AutofillServerCommunication",
                "--window-size=1280,900", "about:blank"]
        if hafif:   # yalnız metin okunacak: resimleri yükleme, önbelleği küçük tut
            args.insert(-1, "--blink-settings=imagesEnabled=false")
            args.insert(-1, "--disk-cache-size=31457280")
        if not gorunur:
            args.insert(1, "--headless=new")
        if sys.platform.startswith("linux"):          # sunucuda: ekran kartı yok, /dev/shm küçük
            args[1:1] = ["--disable-gpu", "--disable-dev-shm-usage"]
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                args.insert(1, "--no-sandbox")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.port = port
        hazir = False
        for _ in range(60):
            try:
                json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2).read())
                hazir = True
                break
            except Exception:
                time.sleep(0.5)
        if not hazir:
            self.kapat()
            raise RuntimeError("Tarayıcı hata ayıklama bağlantısı açılmadı")
        try:
            self.ilk = self.sekme_ac()
        except Exception:
            self.kapat()
            raise

    def sekme_ac(self):
        # Yeni profilde Edge gizli bir edge:// sekmesi açabiliyor → her zaman kendi sekmemizi açıp ona bağlan
        sayfa = None
        for yontem in ("PUT", "GET"):
            try:
                sayfa = json.loads(urllib.request.urlopen(urllib.request.Request(
                    f"http://127.0.0.1:{self.port}/json/new?about:blank", method=yontem), timeout=5).read())
                break
            except Exception:
                pass
        if not sayfa:
            hedefler = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json", timeout=2).read())
            sayfa = [h for h in hedefler if h["type"] == "page" and not h["url"].startswith(("edge://", "chrome://"))][0]
        return Sekme(sayfa["webSocketDebuggerUrl"])

    # ilk sekme üzerinden kısayollar
    def call(self, method, params=None, timeout=60):
        return self.ilk.call(method, params, timeout)

    def js(self, ifade, timeout=60):
        return self.ilk.js(ifade, timeout)

    def kapat(self):
        try:
            if getattr(self, "ilk", None):
                self.ilk.call("Browser.close", timeout=5)
        except Exception:
            pass
        try: self.proc.wait(5)
        except Exception: self.proc.kill()

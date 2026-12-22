"""Coda da cellulare: una piccola pagina web sul Wi-Fi di casa. Gli ospiti cercano un brano e lo mettono in coda; se non c'è lo
fanno scaricare al PC.

Sicurezza: si accende solo quando l'utente lo chiede; l'indirizzo contiene un codice casuale (nel QR) senza il quale
non si legge né si scrive nulla; si può solo cercare, aggiungere in coda e chiedere un download (mai cancellare o riprodurre).
Si scarica soltanto un risultato di una ricerca fatta da qui; degli indirizzi si accettano solo quelli di YouTube.
Ognuno può rinunciare solo a quello che ha chiesto lui. Nomi, durata, numero e frequenza hanno un limite.
"""
from __future__ import annotations

import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, Signal

from karaoke.downloads.ytdlp_backend import (NOT_ORIGINAL, DownloadError, Downloader, SearchResult, find_versions,
                                             friendly_error, thumb_url)
from karaoke.i18n import tr
from karaoke.importer.importer import guess_names
from karaoke.library.db import ERROR, TODO, Library, song_code
from karaoke.web.guest_page import page

MAX_QUEUE = 100
MAX_SONGS = 60  # per ricerca
MAX_BODY = 2048
MIN_SECONDS_BETWEEN_ADDS = 2.0
MAX_SECONDS = 15 * 60  # canzone più lunga che un telefono può far scaricare
MAX_EACH, MAX_COMING = 2, 10  # download in attesa: per telefono e in tutto
MAX_OFFERS = 400  # risultati di YouTube ricordati
FONT = Path(__file__).resolve().parents[1] / "fonts" / "Archivo.ttf"
BASE_PORT = 8765


def lan_ip() -> str:
    """Indirizzo del PC sulla rete di casa (senza inviare nulla)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def clean_name(name: str, limit: int = 30) -> str:
    return "".join(c for c in str(name) if c.isprintable()).strip()[:limit]


class Refused(Exception):
    """La risposta per il telefono: (codice HTTP, testo)."""


class GuestServer(QObject):
    queue_changed = Signal(str)  # testo per il pannello attività
    wanted = Signal(object, str, str, str, str)  # SearchResult, artista, titolo, chi canta, telefono
    unwanted = Signal(int, str)  # id fra i download, telefono

    def __init__(self, library: Library, host: str = "0.0.0.0", port: int = BASE_PORT):
        super().__init__()
        self.library, self.host, self.port = library, host, port
        self.token = ""
        self.now = ("", "", "")  # chi canta, titolo, artista
        self.downloader: Downloader | None = None
        self.coming = lambda phone: []  # download chiesti dai telefoni (DownloadsTab.coming)
        self._httpd: ThreadingHTTPServer | None = None
        self._last_add: dict[str, float] = {}
        self._offers: dict[str, SearchResult] = {}
        self._offered = 0
        self._lock = threading.Lock()
        self._searching = threading.BoundedSemaphore(2)  # ricerche su YouTube insieme

    @staticmethod
    def _song(s) -> dict:
        return {"id": s.id, "title": s.title, "artist": s.artist, "code": song_code(s.code)}

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def url(self, ip: str | None = None) -> str:
        return f"http://{ip or lan_ip()}:{self.port}/?k={self.token}"

    # ---------- richieste dei telefoni (nei thread del server) ----------
    def _slow_down(self, phone: str) -> None:
        now = time.monotonic()
        if now - self._last_add.get(phone, -99) < MIN_SECONDS_BETWEEN_ADDS:
            raise Refused(429, tr("Piano, un brano alla volta!"))
        self._last_add[phone] = now

    def _queue(self, phone: str, data: dict) -> None:
        song_id = int(data["song_id"])
        with self._lock:
            song = self.library.get(song_id)
            if song is None:
                raise Refused(404, tr("Brano non trovato"))
            if len(self.library.queue_list()) >= MAX_QUEUE:
                raise Refused(409, tr("La coda è piena."))
            self._slow_down(phone)
            singer = clean_name(data.get("singer", ""))
            self.library.queue_add(song_id, singer)
        self.queue_changed.emit(tr("Dal cellulare: {} ha messo in coda {}", singer or "—", song.label))

    def _online(self, text: str) -> list[dict]:
        if self.downloader is None or not text:
            raise Refused(400, tr("Richiesta non valida"))
        if not self._searching.acquire(blocking=False):
            raise Refused(429, tr("Sto già cercando per qualcun altro: riprova fra poco."))
        try:
            found = find_versions(self.downloader, text)
        except DownloadError as e:
            raise Refused(502, str(e))
        except Exception as e:
            raise Refused(502, friendly_error(e))
        finally:
            self._searching.release()
        out = []
        with self._lock:
            for r in (*found["karaoke"], *found["original"]):
                if not r.duration or r.duration > MAX_SECONDS:  # anche le dirette, che non hanno durata
                    continue
                self._offered += 1
                self._offers[key := str(self._offered)] = r
                artist, title = guess_names(r.title)
                out.append({"id": key, "video": r.title, "channel": r.channel, "length": r.duration_text, "thumb": thumb_url(r.url),
                            "karaoke": bool(NOT_ORIGINAL.search(r.title)), "artist": artist, "title": title})
            for old in list(self._offers)[:-MAX_OFFERS]:
                del self._offers[old]
        return out

    def _download(self, phone: str, data: dict) -> None:
        artist, title = clean_name(data.get("artist", ""), 80), clean_name(data.get("title", ""), 80)
        singer = clean_name(data.get("singer", ""))
        if not title or not singer:
            raise Refused(400, tr("Servono il titolo e il tuo nome."))
        with self._lock:
            result = self._offers.get(str(data["id"]))
            if result is None:
                raise Refused(404, tr("Ricerca scaduta: cercala di nuovo."))
            waiting = [x for x in self.coming(phone) if x["state"] not in (ERROR, TODO)]
            if sum(x["mine"] for x in waiting) >= MAX_EACH or len(waiting) >= MAX_COMING:
                raise Refused(409, tr("Ce ne sono già altre in arrivo: aspetta che finiscano."))
            self._slow_down(phone)
        self.wanted.emit(result, artist, title, singer, phone)

    def start(self) -> str:
        if self._httpd:
            return self.url()
        self.token = secrets.token_urlsafe(8)
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # niente rumore sulla console
                pass

            def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=86400" if ctype == "font/ttf" else "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                 "connect-src 'self'; font-src 'self'; img-src https://i.ytimg.com")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code: int, obj) -> None:
                self._send(code, json.dumps(obj, ensure_ascii=False).encode())

            def _auth(self, qs) -> bool:
                k = (qs.get("k") or [""])[0]
                if not secrets.compare_digest(k.encode(), owner.token.encode()):
                    self._json(403, {"error": tr("Codice non valido: rileggi il QR.")})
                    return False
                return True

            def _answer(self, what) -> None:
                try:
                    self._json(200, what())
                except Refused as e:
                    self._json(*e.args[:1], {"error": e.args[1]})
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                    self._json(400, {"error": tr("Richiesta non valida")})

            def do_GET(self):
                u = urlparse(self.path)
                qs = parse_qs(u.query)
                if not self._auth(qs):
                    return
                q = (qs.get("q") or [""])[0].strip()
                if u.path == "/":
                    self._send(200, page().encode(), "text/html; charset=utf-8")
                elif u.path == "/font":
                    self._send(200, FONT.read_bytes(), "font/ttf")
                elif u.path == "/api/songs":
                    songs = owner.library.search(q[:60])
                    self._json(200, {"more": len(songs) > MAX_SONGS, "songs": [owner._song(s) for s in songs[:MAX_SONGS]]})
                elif u.path == "/api/online":
                    self._answer(lambda: {"found": owner._online(q[:100])})
                elif u.path == "/api/queue":
                    self._answer(lambda: {
                        "now": dict(zip(("singer", "title", "artist"), owner.now)),
                        "queue": [{**owner._song(x.song), "singer": x.singer} for x in owner.library.queue_list()[:50]],
                        "coming": owner.coming(self.client_address[0])})
                else:
                    self._json(404, {"error": tr("Non trovato")})

            def do_POST(self):
                u, phone = urlparse(self.path), self.client_address[0]
                if not self._auth(parse_qs(u.query)):
                    return
                do = {"/api/queue": lambda d: owner._queue(phone, d), "/api/download": lambda d: owner._download(phone, d),
                      "/api/cancel": lambda d: owner.unwanted.emit(int(d["id"]), phone)}.get(u.path)
                if do is None:
                    return self._json(404, {"error": tr("Non trovato")})

                def work():
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > MAX_BODY:
                        raise ValueError
                    do(json.loads(self.rfile.read(n)))
                    return {"ok": True}
                self._answer(work)

        last = None
        for port in range(self.port, self.port + 10):
            try:
                self._httpd = ThreadingHTTPServer((self.host, port), Handler)
                self.port = port
                break
            except OSError as e:
                last = e
        if self._httpd is None:
            raise OSError(tr("Nessuna porta libera ({})", last))
        self._httpd.daemon_threads = True
        threading.Thread(target=self._httpd.serve_forever, name="guest-server", daemon=True).start()
        return self.url()

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

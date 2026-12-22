"""Coda da cellulare: una piccola pagina web sul Wi-Fi di casa. Gli ospiti cercano un brano e lo mettono in coda.

Sicurezza: si accende solo quando l'utente lo chiede; l'indirizzo contiene un codice casuale (nel QR) senza il quale
non si legge né si scrive nulla; si può solo cercare in libreria e aggiungere in coda (mai cancellare o riprodurre);
nomi e richieste hanno limiti di lunghezza e frequenza.
"""
from __future__ import annotations

import json
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, Signal

from karaoke.i18n import language, tr
from karaoke.library.db import Library

MAX_QUEUE = 100
MAX_SONGS = 60  # per ricerca
MAX_BODY = 2048
MIN_SECONDS_BETWEEN_ADDS = 2.0
BASE_PORT = 8765

PAGE = """<!doctype html><html lang="@@lang@@"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Soprano</title>
<style>
*{box-sizing:border-box}body{margin:0;font:17px/1.4 Arial,sans-serif;background:#a9161c;color:#fff}
header{padding:14px 16px;font:900 26px/1.1 "Arial Black",Arial,sans-serif;position:sticky;top:0;background:#a9161c}
main{padding:0 14px 90px}label{display:block;font-weight:700;margin:0 0 4px}
input{width:100%;padding:13px;border:2px solid #3c0709;border-radius:2px;background:#fbfaf3;color:#141414;font-size:17px;
margin-bottom:12px}input:focus,button:focus{outline:3px solid #8fd8ea}
.song{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;margin:8px 0;
background:#fbfaf3;color:#141414;border-bottom:4px solid #d4262c}.t{font-weight:700}.a{font-size:15px;color:#5c584c}
button{min-height:44px;background:#d4262c;color:#fff;border:0;border-bottom:4px solid #7a0d11;border-radius:3px;
padding:8px 16px;font-weight:700;font-size:16px}
#msg{position:fixed;left:0;right:0;bottom:0;padding:16px;background:#8fd8ea;color:#10262c;font-weight:700;
text-align:center;display:none}
h2{font:900 18px/1.2 "Arial Black",Arial,sans-serif;margin:6px 0}.q{padding:6px 0;border-top:1px solid #d98a8d}
#more{width:100%;margin-top:4px;background:#7a0d11;border-color:#3c0709}#list{margin-top:18px}.no{padding:14px 0}
</style></head><body>
<header>Soprano</header><main>
<label for="name">@@Il tuo nome@@</label><input id="name" maxlength="30" autocomplete="off">
<label for="q">@@Cerca un brano o un artista…@@</label><input id="q" autocomplete="off">
<h2>@@In coda adesso@@</h2><div id="queue"></div><button id="more" hidden></button>
<div id="list"></div></main><div id="msg" role="status"></div>
<script>
const k=new URLSearchParams(location.search).get('k')||'';
const $=id=>document.getElementById(id);
$('name').value=localStorage.getItem('name')||'';
function say(t){const m=$('msg');m.textContent=t;m.style.display='block';setTimeout(()=>m.style.display='none',3000)}
async function api(path,opt){const r=await fetch(path+(path.includes('?')?'&':'?')+'k='+encodeURIComponent(k),opt);
 if(!r.ok)throw new Error((await r.json().catch(()=>({}))).error||'@@Errore@@');return r.json()}
function row(parent,cls){const d=document.createElement('div');d.className=cls;parent.appendChild(d);return d}
async function search(){try{const d=await api('/api/songs?q='+encodeURIComponent($('q').value));
 const l=$('list');l.textContent='';
 for(const s of d.songs){const r=row(l,'song'),b=row(r,'');
  row(b,'t').textContent=s.title;row(b,'a').textContent=s.artist;
  const btn=document.createElement('button');btn.textContent='@@Canta@@';
  btn.onclick=async()=>{const n=$('name').value.trim();if(!n){say('@@Scrivi prima il tuo nome@@');return}
   localStorage.setItem('name',n);
   try{await api('/api/queue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({song_id:s.id,singer:n})});
    say('@@Aggiunto in coda!@@');queue()}catch(e){say(e.message)}};
  r.appendChild(btn)}
 if(!d.songs.length)row(l,'no').textContent='@@Nessun brano trovato@@';
 if(d.more)row(l,'no').textContent='@@Ce ne sono altri: scrivi cosa cerchi@@'}catch(e){say(e.message)}}
let all=false;
async function queue(){try{const d=await api('/api/queue');const l=$('queue');l.textContent='';
 if(d.now){row(l,'q').textContent='@@Ora: @@'+d.now}
 if(!d.now&&!d.queue.length)row(l,'q').textContent='@@Nessuno: tocca a te!@@';
 d.queue.slice(0,all?99:3).forEach((x,i)=>{row(l,'q').textContent=(i+1)+'. '+(x.singer||'—')+': '+x.title});
 $('more').hidden=d.queue.length<4;
 $('more').textContent=all?'@@Mostra meno@@':'@@Mostra tutta la coda@@ ('+d.queue.length+')'}catch(e){}}
$('more').onclick=()=>{all=!all;queue()};
let t;$('q').oninput=()=>{clearTimeout(t);t=setTimeout(search,250)};
search();queue();setInterval(queue,5000);
</script></body></html>"""


def page() -> str:
    """La pagina nella lingua del programma (i testi sono nostri, senza apici né HTML)."""
    return re.sub(r"@@(.+?)@@", lambda m: language() if m.group(1) == "lang" else tr(m.group(1)), PAGE)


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


def clean_name(name: str) -> str:
    return "".join(c for c in str(name) if c.isprintable()).strip()[:30]


class GuestServer(QObject):
    queue_changed = Signal(str)  # testo per il pannello attività

    def __init__(self, library: Library, host: str = "0.0.0.0", port: int = BASE_PORT):
        super().__init__()
        self.library, self.host, self.port = library, host, port
        self.token = ""
        self.now_text = ""
        self._httpd: ThreadingHTTPServer | None = None
        self._last_add: dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def url(self, ip: str | None = None) -> str:
        return f"http://{ip or lan_ip()}:{self.port}/?k={self.token}"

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
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                 "connect-src 'self'")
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

            def do_GET(self):
                u = urlparse(self.path)
                qs = parse_qs(u.query)
                if not self._auth(qs):
                    return
                if u.path == "/":
                    self._send(200, page().encode(), "text/html; charset=utf-8")
                elif u.path == "/api/songs":
                    q = (qs.get("q") or [""])[0][:60]
                    songs = owner.library.search(q)
                    self._json(200, {"more": len(songs) > MAX_SONGS,
                                     "songs": [{"id": s.id, "title": s.title, "artist": s.artist} for s in songs[:MAX_SONGS]]})
                elif u.path == "/api/queue":
                    items = owner.library.queue_list()[:50]
                    self._json(200, {"now": owner.now_text,
                                     "queue": [{"singer": q.singer, "title": q.song.label} for q in items]})
                else:
                    self._json(404, {"error": tr("Non trovato")})

            def do_POST(self):
                u = urlparse(self.path)
                if not self._auth(parse_qs(u.query)):
                    return
                if u.path != "/api/queue":
                    return self._json(404, {"error": tr("Non trovato")})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > MAX_BODY:
                        raise ValueError
                    data = json.loads(self.rfile.read(n))
                    song_id = int(data["song_id"])
                except (ValueError, KeyError, TypeError):
                    return self._json(400, {"error": tr("Richiesta non valida")})
                ip = self.client_address[0]
                with owner._lock:
                    now = time.monotonic()
                    if now - owner._last_add.get(ip, -99) < MIN_SECONDS_BETWEEN_ADDS:
                        return self._json(429, {"error": tr("Piano, un brano alla volta!")})
                    if len(owner.library.queue_list()) >= MAX_QUEUE:
                        return self._json(409, {"error": tr("La coda è piena.")})
                    song = owner.library.get(song_id)
                    if song is None:
                        return self._json(404, {"error": tr("Brano non trovato")})
                    singer = clean_name(data.get("singer", ""))
                    owner.library.queue_add(song_id, singer)
                    owner._last_add[ip] = now
                owner.queue_changed.emit(tr("Dal cellulare: {} ha messo in coda {}", singer or '—', song.label))
                self._json(200, {"ok": True})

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

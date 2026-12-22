"""Libreria (SQLite) e coda. La cartella della libreria è portatile: i percorsi sono relativi."""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
import unicodedata
import re
from dataclasses import dataclass
from pathlib import Path

from karaoke.i18n import tr

SONGS_DIR = "songs"
DB_NAME = "karaoke.db"
META_NAME = "meta.json"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS songs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    artist TEXT NOT NULL DEFAULT '',
    genre TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    favorite INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL,
    folder TEXT NOT NULL,
    media TEXT NOT NULL,
    added REAL NOT NULL,
    code INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tones (
    song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    singer TEXT NOT NULL,
    tone INTEGER NOT NULL,
    PRIMARY KEY (song_id, singer)
);
CREATE TABLE IF NOT EXISTS queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    singer TEXT NOT NULL DEFAULT '',
    tone INTEGER NOT NULL DEFAULT 0,
    pos REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS wishlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    title TEXT NOT NULL,
    artist TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo',
    message TEXT NOT NULL DEFAULT '',
    song_id INTEGER,
    added REAL NOT NULL
);
"""

# stati della lista "Da scaricare": da scaricare, in coda, in corso, pronto, errore
TODO, QUEUED, RUNNING, DONE, ERROR = "todo", "queued", "running", "done", "error"


def _letters(text: str) -> str:
    """Solo lettere e numeri di qualunque alfabeto, minuscoli e senza accenti."""
    s = unicodedata.normalize("NFKD", text)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[\W_]+", "", s)


def make_key(artist: str, title: str) -> str:
    return _letters(f"{artist} {title}") or f"{artist} {title}".strip()  # titoli di soli simboli


def artist_key(artist: str) -> str:
    """Per ordinare e mettere insieme i brani di un artista, in ogni alfabeto e senza le parentesi."""
    return _letters(re.sub(r"\(.*?\)|\[.*?\]", "", artist)) or _letters(artist)


_CODE = re.compile(r"([A-Z]{1,2})([1-9])")


def song_code(number: int) -> str:
    """Codice dell'etichetta, come sui juke-box: A1…A9, B1…"""
    n, digit = divmod(number - 1, 9)
    letters = chr(65 + n % 26)
    if n >= 26:  # shortcut: i codici si ripetono oltre 6318 brani aggiunti, poi servono tre lettere
        letters = chr(65 + (n // 26 - 1) % 26) + letters
    return f"{letters}{digit + 1}"


def code_number(code: str) -> int | None:
    m = _CODE.fullmatch(code.strip().upper())
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return (n - 1) * 9 + int(m.group(2))


@dataclass(frozen=True)
class Song:
    id: int
    key: str
    title: str
    artist: str
    genre: str
    language: str
    favorite: bool
    kind: str  # "video" | "audio" | "cdg"
    folder: str  # relativo alla libreria
    media: str  # file principale, relativo a `folder`
    added: float
    code: int = 0  # numero dell'etichetta (A1, A2…): dato una volta sola, resta anche se la libreria cambia PC

    @property
    def label(self) -> str:
        return f"{self.artist} - {self.title}" if self.artist else self.title


@dataclass(frozen=True)
class WishItem:
    id: int
    key: str
    title: str
    artist: str
    url: str
    status: str
    message: str
    song_id: int | None
    added: float
    fmt: str = "video"  # «video» o «mp3»
    height: int = 0  # qualità massima del video (0 = la migliore)

    @property
    def label(self) -> str:
        return f"{self.artist} - {self.title}" if self.artist else self.title


@dataclass(frozen=True)
class QueueItem:
    id: int
    song: Song
    singer: str
    tone: int


class Library:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.songs_dir = self.root / SONGS_DIR
        self.songs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.broken: Path | None = None  # indice rovinato, messo da parte: rescan() lo rifà dalle cartelle dei brani
        try:
            self._open()
        except sqlite3.OperationalError:  # file occupato o non scrivibile: non è rovinato
            raise
        except sqlite3.DatabaseError:
            self._db.close()
            self.broken = self._put_aside()
            self._open()

    def _open(self) -> None:
        self._db = sqlite3.connect(self.root / DB_NAME, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        if (state := self._db.execute("PRAGMA quick_check(1)").fetchone()[0]) != "ok":
            raise sqlite3.DatabaseError(state)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(_SCHEMA)
        for table, col, ddl in (("wishlist", "fmt", "TEXT NOT NULL DEFAULT 'video'"),  # librerie create prima
                                ("wishlist", "height", "INTEGER NOT NULL DEFAULT 0"), ("songs", "code", "INTEGER NOT NULL DEFAULT 0")):
            if col not in {r[1] for r in self._db.execute(f"PRAGMA table_info({table})")}:
                self._db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        for table in ("songs", "wishlist"):  # fino alla 1.3.2 le chiavi avevano solo le lettere dalla a alla z
            for r in self._db.execute(f"SELECT id, key, artist, title FROM {table}").fetchall():
                if (key := make_key(r["artist"], r["title"])) != r["key"]:
                    self._db.execute(f"UPDATE OR IGNORE {table} SET key=? WHERE id=?", (key, r["id"]))
        self._db.commit()
        self._give_codes()

    def _give_codes(self) -> None:
        """I brani senza numero di etichetta ne prendono uno, in ordine di artista: due dello stesso stanno vicini."""
        for s in self.search():
            if not s.code:
                self._db.execute("UPDATE songs SET code=(SELECT MAX(code) + 1 FROM songs) WHERE id=?", (s.id,))
                self._write_meta(self.get(s.id))
        self._db.commit()

    def _put_aside(self) -> Path:
        n, aside = 1, self.root / f"{DB_NAME}.rovinato"
        while aside.exists():
            n += 1
            aside = self.root / f"{DB_NAME}.rovinato{n}"
        (self.root / DB_NAME).rename(aside)
        journal = self.root / f"{DB_NAME}-journal"
        if journal.exists():  # è del vecchio indice: SQLite lo applicherebbe a quello nuovo
            journal.rename(f"{aside}-journal")
        return aside

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # ---------- brani ----------
    @staticmethod
    def _song(r: sqlite3.Row) -> Song:
        return Song(r["id"], r["key"], r["title"], r["artist"], r["genre"], r["language"],
                    bool(r["favorite"]), r["kind"], r["folder"], r["media"], r["added"], r["code"])

    def media_path(self, song: Song) -> Path:
        return self.root / song.folder / song.media

    def has_key(self, key: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM songs WHERE key=?", (key,)).fetchone() is not None

    def add_song(self, title: str, artist: str, kind: str, folder: str, media: str,
                 genre: str = "", language: str = "", favorite: bool = False) -> int | None:
        """Aggiunge un brano; None se esiste già (stesso artista e titolo)."""
        key = make_key(artist, title)
        with self._lock:
            if self.has_key(key):
                return None
            cur = self._db.execute(
                "INSERT INTO songs(key,title,artist,genre,language,favorite,kind,folder,media,added,code)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,(SELECT COALESCE(MAX(code),0) + 1 FROM songs))",
                (key, title, artist, genre, language, int(favorite), kind, folder, media, time.time()))
            self._db.commit()
            sid = cur.lastrowid
        self._write_meta(self.get(sid))
        return sid

    def get(self, song_id: int) -> Song | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM songs WHERE id=?", (song_id,)).fetchone()
        return self._song(r) if r else None

    def by_code(self, code: int) -> Song | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM songs WHERE code=?", (code,)).fetchone()
        return self._song(r) if r else None

    def find(self, artist: str, title: str) -> Song | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM songs WHERE key=?", (make_key(artist, title),)).fetchone()
        return self._song(r) if r else None

    def search(self, text: str = "", artist: str = "", genre: str = "", language: str = "",
               favorites_only: bool = False) -> list[Song]:
        sql, args = "SELECT * FROM songs WHERE 1=1", []
        for word in filter(None, map(_letters, text.split())):
            sql += " AND key LIKE ?"  # la chiave è già senza accenti, maiuscole e punteggiatura
            args.append(f"%{word}%")
        for col, val in (("artist", artist), ("genre", genre), ("language", language)):
            if val:
                sql += f" AND {col}=?"
                args.append(val)
        if favorites_only:
            sql += " AND favorite=1"
        sql += " ORDER BY artist COLLATE NOCASE, title COLLATE NOCASE"
        with self._lock:
            return [self._song(r) for r in self._db.execute(sql, args)]

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM songs").fetchone()[0]

    def update_song(self, song_id: int, title: str, artist: str, genre: str, language: str) -> bool:
        """False se un altro brano ha già lo stesso artista e titolo."""
        key = make_key(artist, title)
        with self._lock:
            clash = self._db.execute("SELECT id FROM songs WHERE key=? AND id!=?", (key, song_id)).fetchone()
            if clash:
                return False
            self._db.execute("UPDATE songs SET key=?,title=?,artist=?,genre=?,language=? WHERE id=?",
                             (key, title, artist, genre, language, song_id))
            self._db.commit()
        self._write_meta(self.get(song_id))
        return True

    def set_favorite(self, song_id: int, favorite: bool) -> None:
        self._set(song_id, "favorite", int(favorite))

    def set_kind(self, song_id: int, kind: str) -> None:
        self._set(song_id, "kind", kind)

    def _set(self, song_id: int, col: str, value) -> None:
        with self._lock:
            self._db.execute(f"UPDATE songs SET {col}=? WHERE id=?", (value, song_id))
            self._db.commit()
        self._write_meta(self.get(song_id))

    def remove_song(self, song_id: int, delete_files: bool = True) -> None:
        song = self.get(song_id)
        if song is None:
            return
        with self._lock:
            self._db.execute("DELETE FROM songs WHERE id=?", (song_id,))
            self._db.commit()
        if delete_files:
            folder = (self.root / song.folder).resolve()
            if folder.parent == self.songs_dir.resolve() and folder.is_dir():  # solo dentro la libreria
                shutil.rmtree(folder, ignore_errors=True)

    # ---------- indice portatile ----------
    def _write_meta(self, s: Song | None) -> None:
        if s is None:
            return
        meta = {"title": s.title, "artist": s.artist, "genre": s.genre, "language": s.language,
                "favorite": s.favorite, "kind": s.kind, "media": s.media, "added": s.added, "code": s.code}
        try:
            (self.root / s.folder / META_NAME).write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
        except OSError:
            pass

    def rescan(self) -> tuple[int, int]:
        """Ricostruisce l'indice dalle cartelle (dopo una copia su un altro PC). Ritorna (aggiunti, tolti)."""
        added = removed = 0
        with self._lock:
            for s in self.search():
                if not self.media_path(s).is_file():
                    self._db.execute("DELETE FROM songs WHERE id=?", (s.id,))
                    removed += 1
            self._db.commit()
            known = {s.folder for s in self.search()}
            for folder in sorted(p for p in self.songs_dir.iterdir() if p.is_dir()):
                rel = f"{SONGS_DIR}/{folder.name}"
                if rel in known:
                    continue
                try:
                    m = json.loads((folder / META_NAME).read_text(encoding="utf-8"))
                    media = m["media"]
                    if not (folder / media).is_file():
                        continue
                    key = make_key(m.get("artist", ""), m["title"])
                    if self.has_key(key):
                        continue
                    code = m.get("code")
                    if not isinstance(code, int) or code < 1 or self.by_code(code):  # due librerie messe insieme
                        code = 0
                    self._db.execute(
                        "INSERT INTO songs(key,title,artist,genre,language,favorite,kind,folder,media,added,code)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (key, m["title"], m.get("artist", ""), m.get("genre", ""), m.get("language", ""),
                         int(bool(m.get("favorite"))), m.get("kind", "audio"), rel, media,
                         m.get("added", time.time()), code))
                    added += 1
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            self._db.commit()
            self._give_codes()
        return added, removed

    # ---------- lista "Da scaricare" ----------
    @staticmethod
    def _wish(r: sqlite3.Row) -> WishItem:
        return WishItem(r["id"], r["key"], r["title"], r["artist"], r["url"], r["status"], r["message"],
                        r["song_id"], r["added"], r["fmt"], r["height"])

    def wish_add(self, title: str, artist: str = "", url: str = "") -> tuple[int | None, str]:
        """Aggiunge un titolo. Ritorna (id, "") oppure (None, motivo) per i doppioni."""
        title, artist = title.strip(), artist.strip()
        key = make_key(artist, title)
        if not title or not key:
            return None, tr("titolo vuoto")
        with self._lock:
            if self.has_key(key):
                return None, tr("già in libreria")
            if self._db.execute("SELECT 1 FROM wishlist WHERE key=?", (key,)).fetchone():
                return None, tr("già nella lista")
            cur = self._db.execute("INSERT INTO wishlist(key,title,artist,url,added) VALUES(?,?,?,?,?)",
                                   (key, title, artist, url.strip(), time.time()))
            self._db.commit()
            return cur.lastrowid, ""

    def wish_list(self) -> list[WishItem]:
        with self._lock:
            return [self._wish(r) for r in self._db.execute("SELECT * FROM wishlist ORDER BY id")]

    def wish_get(self, wid: int) -> WishItem | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM wishlist WHERE id=?", (wid,)).fetchone()
        return self._wish(r) if r else None

    def wish_set(self, wid: int, **fields) -> None:
        allowed = {"status", "message", "song_id", "url", "title", "artist", "fmt", "height"}
        assert set(fields) <= allowed
        with self._lock:
            if "title" in fields or "artist" in fields:
                cur = self.wish_get(wid)
                fields["key"] = make_key(fields.get("artist", cur.artist), fields.get("title", cur.title))
            sets = ",".join(f"{k}=?" for k in fields)
            self._db.execute(f"UPDATE wishlist SET {sets} WHERE id=?", [*fields.values(), wid])
            self._db.commit()

    def wish_remove(self, wid: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM wishlist WHERE id=?", (wid,))
            self._db.commit()

    def wish_reset_interrupted(self) -> None:
        """All'avvio: niente parte da solo. Ciò che era in coda o in corso torna «da scaricare»."""
        with self._lock:
            self._db.execute("UPDATE wishlist SET status=?, message='interrotto: riprova' WHERE status IN (?,?)",
                             (TODO, QUEUED, RUNNING))
            self._db.commit()

    # ---------- coda ----------
    def _item(self, r: sqlite3.Row) -> QueueItem | None:
        s = self.get(r["song_id"])
        return QueueItem(r["id"], s, r["singer"], r["tone"]) if s else None

    def queue_add(self, song_id: int, singer: str = "", tone: int | None = None, first: bool = False) -> int:
        """In fondo alla coda, o davanti a tutti con `first`. Senza tono: quello dell'ultima volta di questa persona."""
        with self._lock:
            if tone is None:
                r = self._db.execute("SELECT tone FROM tones WHERE song_id=? AND singer=?", (song_id, _letters(singer))).fetchone()
                tone = r["tone"] if r else 0
            pos = "COALESCE(MIN(pos),0) - 1" if first else "COALESCE(MAX(pos),0) + 1"
            pos = self._db.execute(f"SELECT {pos} FROM queue").fetchone()[0]
            cur = self._db.execute("INSERT INTO queue(song_id,singer,tone,pos) VALUES(?,?,?,?)",
                                   (song_id, singer.strip(), tone, pos))
            self._db.commit()
            return cur.lastrowid

    def queue_list(self) -> list[QueueItem]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM queue ORDER BY pos, id").fetchall()
        return [i for i in (self._item(r) for r in rows) if i]

    def queue_set_tone(self, item_id: int, tone: int) -> None:
        tone = max(-12, min(12, int(tone)))
        with self._lock:
            self._db.execute("UPDATE queue SET tone=? WHERE id=?", (tone, item_id))
            if r := self._db.execute("SELECT song_id, singer FROM queue WHERE id=?", (item_id,)).fetchone():
                self.remember_tone(r["song_id"], r["singer"], tone)
            self._db.commit()

    def remember_tone(self, song_id: int, singer: str, tone: int) -> None:
        """Vale dalla prossima volta che questa persona canta questo brano."""
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO tones(song_id,singer,tone) SELECT id,?,? FROM songs WHERE id=?",
                             (_letters(singer), tone, song_id))
            self._db.commit()

    def queue_remove(self, item_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM queue WHERE id=?", (item_id,))
            self._db.commit()

    def queue_clear(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM queue")
            self._db.commit()

    def queue_pop(self) -> QueueItem | None:
        with self._lock:
            items = self.queue_list()
            if not items:
                return None
            self.queue_remove(items[0].id)
            return items[0]

    def queue_reorder(self, ids: list[int]) -> None:
        """Nuovo ordine completo della coda (gli id mancanti restano in fondo)."""
        with self._lock:
            current = [r[0] for r in self._db.execute("SELECT id FROM queue ORDER BY pos, id")]
            order = [i for i in ids if i in current] + [i for i in current if i not in ids]
            for n, qid in enumerate(order, 1):
                self._db.execute("UPDATE queue SET pos=? WHERE id=?", (n, qid))
            self._db.commit()

    def queue_move(self, item_id: int, delta: int) -> None:
        ids = [i.id for i in self.queue_list()]
        if item_id not in ids:
            return
        a = ids.index(item_id)
        b = min(max(a + delta, 0), len(ids) - 1)
        ids.insert(b, ids.pop(a))
        self.queue_reorder(ids)

    def queue_has_song(self, song_id: int) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM queue WHERE song_id=?", (song_id,)).fetchone() is not None

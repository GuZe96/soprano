import sqlite3

import pytest

from karaoke.library.db import Library, make_key


@pytest.fixture
def lib(tmp_path):
    lb = Library(tmp_path / "lib")
    yield lb
    lb.close()


def add(lib, title, artist="", kind="audio", **kw):
    folder = lib.songs_dir / f"{artist}-{title}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "a.mp3").write_bytes(b"x")
    return lib.add_song(title, artist, kind, f"songs/{folder.name}", "a.mp3", **kw)


def test_make_key_normalizes():
    assert make_key("Mina", "Città Vuota!") == make_key("MINA ", "citta  vuota")
    assert make_key("A", "B") != make_key("B", "A")


def test_titles_in_every_alphabet_are_distinct_and_searchable(lib):
    songs = [("BTS", "봄날"), ("BTS", "피 땀 눈물"), ("Кино", "Группа крови"), ("Кино", "Звезда"), ("YOASOBI", "アイドル"),
             ("Mina", "Città vuota"), ("Bennato", "L'isola che non c'è"), ("AC/DC", "T.N.T."), ("X", "100% amore"),
             ("", "???"), ("", "!!!")]
    for n, (artist, title) in enumerate(songs):
        assert lib.add_song(title, artist, "audio", f"songs/{n}", "a.mp3"), title
    for text, title in (("CITTÀ", "Città vuota"), ("citta mina", "Città vuota"), ("l'isola", "L'isola che non c'è"),
                        ("ce lisola", "L'isola che non c'è"), ("ac/dc", "T.N.T."), ("ACDC", "T.N.T."), ("группа", "Группа крови"),
                        ("봄날", "봄날"), ("100%", "100% amore"), ("mina - vuota", "Città vuota")):
        assert [s.title for s in lib.search(text)] == [title], text


def test_index_of_an_older_version_is_converted_without_duplicates(tmp_path):
    lib = Library(tmp_path / "lib")
    a, b = add(lib, "Группа крови", "Кино"), add(lib, "봄날", "BTS")
    lib.wish_add("Звезда", "Кино", "https://youtu.be/1")
    lib._db.execute("UPDATE songs SET key='' WHERE id=?", (a,))  # le chiavi com'erano fino alla 1.3.2
    lib._db.execute("UPDATE songs SET key='bts' WHERE id=?", (b,))
    lib._db.execute("UPDATE wishlist SET key=''")
    lib._db.commit()
    lib.close()
    lib = Library(tmp_path / "lib")
    assert lib.rescan() == (0, 0) and [s.id for s in lib.search("группа")] == [a]
    assert lib.wish_add("Звезда", "Кино")[1] == "già nella lista"
    lib.close()


def test_rescan_never_lists_a_folder_twice(lib):
    a = add(lib, "Volare", "Modugno")
    meta = lib.root / lib.get(a).folder / "meta.json"
    meta.write_text(meta.read_text(encoding="utf-8").replace("Volare", "Nel blu"), encoding="utf-8")
    assert lib.rescan() == (0, 0) and lib.count() == 1


@pytest.mark.parametrize("header", [True, False])
def test_broken_index_is_put_aside_and_rebuilt(tmp_path, header):
    lib = Library(tmp_path / "lib")
    lib.set_favorite(add(lib, "Uno", "X"), True)
    add(lib, "Due", "X")
    lib.close()
    db = tmp_path / "lib" / "karaoke.db"
    raw = bytearray(db.read_bytes())
    raw[0 if header else 4096:] = b"\xa5" * (len(raw) - (0 if header else 4096))
    db.write_bytes(raw)
    lib = Library(tmp_path / "lib")
    assert lib.broken.read_bytes() == raw  # il file rovinato resta, da parte
    assert lib.rescan() == (2, 0) and [s.title for s in lib.search(favorites_only=True)] == ["Uno"]
    lib.close()


def test_index_that_cannot_be_opened_is_left_alone(tmp_path):
    (tmp_path / "lib" / "karaoke.db").mkdir(parents=True)  # come un file bloccato: non è rovinato
    with pytest.raises(sqlite3.OperationalError):
        Library(tmp_path / "lib")
    assert (tmp_path / "lib" / "karaoke.db").is_dir()


def test_add_and_duplicate(lib):
    a = add(lib, "Volare", "Modugno")
    assert a and lib.get(a).label == "Modugno - Volare"
    assert lib.add_song("volare", "MODUGNO", "audio", "x", "y") is None
    assert lib.count() == 1


def test_search_and_filters(lib):
    add(lib, "Volare", "Modugno", genre="Pop", language="it")
    add(lib, "Yesterday", "Beatles", genre="Rock", language="en", favorite=True)
    add(lib, "Let it be", "Beatles", genre="Rock", language="en")
    assert [s.title for s in lib.search("beat")] == ["Let it be", "Yesterday"]
    assert [s.title for s in lib.search("let beatles")] == ["Let it be"]
    assert [s.title for s in lib.search(language="it")] == ["Volare"]
    assert [s.title for s in lib.search(favorites_only=True)] == ["Yesterday"]


def test_update_and_clash(lib):
    a, b = add(lib, "Uno", "X"), add(lib, "Due", "X")
    assert lib.update_song(a, "Uno bis", "X", "Pop", "it")
    assert lib.get(a).genre == "Pop"
    assert not lib.update_song(b, "Uno bis", "X", "", "")  # stesso brano di a


def test_favorite_toggle(lib):
    a = add(lib, "Uno")
    lib.set_favorite(a, True)
    assert lib.get(a).favorite
    lib.set_favorite(a, False)
    assert not lib.get(a).favorite


def test_remove_deletes_folder_only_inside_library(lib, tmp_path):
    a = add(lib, "Uno", "X")
    folder = lib.root / lib.get(a).folder
    lib.remove_song(a)
    assert lib.get(a) is None and not folder.exists()
    outside = tmp_path / "fuori"
    outside.mkdir()
    (outside / "keep.mp3").write_bytes(b"x")
    b = lib.add_song("Esterno", "", "audio", "../fuori", "keep.mp3")
    lib.remove_song(b)
    assert (outside / "keep.mp3").exists()  # mai fuori dalla libreria


def test_queue_order_and_pop(lib):
    ids = [add(lib, t) for t in ("A", "B", "C")]
    q = [lib.queue_add(i, singer) for i, singer in zip(ids, ("Anna", " Bruno ", ""))]
    assert [i.singer for i in lib.queue_list()] == ["Anna", "Bruno", ""]
    lib.queue_move(q[2], -2)
    assert [i.song.title for i in lib.queue_list()] == ["C", "A", "B"]
    lib.queue_move(q[2], -5)  # non esce dai limiti
    assert lib.queue_list()[0].song.title == "C"
    lib.queue_reorder([q[1], q[0]])  # id mancante in fondo
    assert [i.song.title for i in lib.queue_list()] == ["B", "A", "C"]
    assert lib.queue_pop().song.title == "B"
    assert len(lib.queue_list()) == 2
    lib.queue_clear()
    assert lib.queue_pop() is None


def test_queue_add_first(lib):
    a, b = add(lib, "A"), add(lib, "B")
    lib.queue_add(a, "Anna")
    lib.queue_add(b, "Bruno", 3, first=True)
    assert [(i.singer, i.tone) for i in lib.queue_list()] == [("Bruno", 3), ("Anna", 0)]


def test_same_song_twice_in_queue_and_removal_cascades(lib):
    a = add(lib, "A")
    lib.queue_add(a, "Anna")
    lib.queue_add(a, "Bruno")
    assert len(lib.queue_list()) == 2 and lib.queue_has_song(a)
    lib.remove_song(a)
    assert lib.queue_list() == []


def test_rescan_rebuilds_index_from_folders(lib, tmp_path):
    a = add(lib, "Volare", "Modugno", genre="Pop")
    lib.set_favorite(a, True)
    lib.close()
    (tmp_path / "lib" / "karaoke.db").unlink()  # come su un altro PC: niente indice
    for n, text in enumerate(("", "[]", "null", '{"title": "Senza file"}', '{"title": "X", "media": 5}')):
        (tmp_path / "lib" / "songs" / f"rovinato {n}").mkdir()  # si salta, non impedisce di aprire Soprano
        (tmp_path / "lib" / "songs" / f"rovinato {n}" / "meta.json").write_text(text, encoding="utf-8")
    fresh = Library(tmp_path / "lib")
    added, removed = fresh.rescan()
    s = fresh.search()[0]
    assert (added, removed) == (1, 0)
    assert (s.title, s.artist, s.genre, s.favorite) == ("Volare", "Modugno", "Pop", True)
    assert fresh.media_path(s).is_file()
    fresh.close()


def test_rescan_drops_missing_files(lib):
    a = add(lib, "Uno")
    lib.media_path(lib.get(a)).unlink()
    assert lib.rescan() == (0, 1) and lib.count() == 0


def test_codes_stay_with_the_song(tmp_path):
    """Il numero dell'etichetta non cambia aggiungendo brani, togliendoli o rifacendo l'indice dalle cartelle."""
    def add(lib, artist, title):
        d = lib.songs_dir / title
        d.mkdir()
        (d / "a.mp3").write_bytes(b"x")
        return lib.add_song(title, artist, "audio", f"songs/{title}", "a.mp3")
    lib = Library(tmp_path)
    ids = [add(lib, "Mina", "Uno"), add(lib, "ABBA", "Due"), add(lib, "Mina", "Tre")]
    assert [lib.get(i).code for i in ids] == [1, 2, 3]
    lib.remove_song(ids[0])
    assert lib.get(add(lib, "Zucchero", "Quattro")).code == 4 and lib.by_code(1) is None and lib.by_code(3).title == "Tre"
    lib.close()
    (tmp_path / "karaoke.db").unlink()
    lib = Library(tmp_path)
    lib.rescan()
    assert {s.title: s.code for s in lib.search()} == {"Due": 2, "Tre": 3, "Quattro": 4}
    lib._db.execute("UPDATE songs SET code=0")  # libreria di una versione vecchia: in ordine di artista
    lib._give_codes()
    assert {s.title: s.code for s in lib.search()} == {"Due": 1, "Tre": 2, "Quattro": 3}


def test_each_singer_keeps_their_tone(tmp_path):
    lib = Library(tmp_path)
    sid = lib.add_song("Azzurro", "Adriano", "audio", "songs/x", "a.mp3")
    lib.queue_set_tone(lib.queue_add(sid, "Zio Piero"), -2)
    lib.queue_clear()
    for name in ("zio piero ", "Marta", ""):
        lib.queue_add(sid, name)
    assert [q.tone for q in lib.queue_list()] == [-2, 0, 0]
    lib.remove_song(sid)
    lib.remember_tone(sid, "Marta", 3)  # brano tolto nel frattempo: niente errore

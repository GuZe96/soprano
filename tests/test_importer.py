import hashlib
import zipfile
from pathlib import Path

import pytest

from karaoke.importer import importer
from karaoke.importer.importer import import_paths, parse_name, safe_extract_zip
from karaoke.library.db import Library
from karaoke.lyrics.media import MediaKind, classify


@pytest.fixture
def lib(tmp_path):
    lb = Library(tmp_path / "lib")
    yield lb
    lb.close()


def touch(path: Path, data=b"dati"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_parse_name():
    assert parse_name("Mina - Città vuota") == ("Mina", "Città vuota")
    assert parse_name("01 - Mina - Città vuota") == ("Mina", "Città vuota")
    assert parse_name("Solo titolo") == ("", "Solo titolo")
    assert parse_name("A_B - C_D") == ("A B", "C D")
    assert parse_name("A - B - C") == ("A", "B - C")


def test_import_folder_all_kinds_and_originals_untouched(lib, tmp_path):
    src = tmp_path / "src"
    touch(src / "Mina - Uno.mp3")
    touch(src / "Mina - Uno.LRC", b"[00:01.00]x")
    touch(src / "sub" / "Ligabue - Due.mp3")
    touch(src / "sub" / "Ligabue - Due.cdg", b"\0" * 24)
    touch(src / "sub" / "Vasco - Tre.mp4")
    before = {p: hashlib.md5(p.read_bytes()).hexdigest() for p in src.rglob("*") if p.is_file()}
    rep = import_paths(lib, [src])
    assert len(rep.imported) == 3 and not rep.errors and not rep.duplicates
    songs = {s.title: s for s in lib.search()}
    assert songs["Uno"].kind == "audio" and songs["Due"].kind == "cdg" and songs["Tre"].kind == "video"
    uno = lib.media_path(songs["Uno"])
    assert uno.is_file() and uno.with_suffix(".lrc").is_file()
    assert classify(lib.media_path(songs["Due"])) is MediaKind.CDG  # il .cdg sta accanto all'audio
    after = {p: hashlib.md5(p.read_bytes()).hexdigest() for p in src.rglob("*") if p.is_file()}
    assert before == after


def test_duplicates_reported_not_copied(lib, tmp_path):
    f = touch(tmp_path / "Mina - Uno.mp3")
    assert len(import_paths(lib, [f]).imported) == 1
    rep = import_paths(lib, [f, touch(tmp_path / "x" / "MINA - uno.mp3")])
    assert rep.imported == [] and len(rep.duplicates) == 2
    assert lib.count() == 1 and len(list(lib.songs_dir.iterdir())) == 1


def test_unsupported_and_executables_skipped(lib, tmp_path):
    src = tmp_path / "s"
    touch(src / "virus.exe")
    touch(src / "script.bat")
    touch(src / "nota.txt")
    touch(src / "Orfano.lrc")
    rep = import_paths(lib, [src])
    assert rep.imported == [] and len(rep.skipped) == 3  # exe, bat, txt; l'LRC orfano non è un errore
    assert lib.count() == 0
    assert not any(p.suffix in (".exe", ".bat") for p in lib.songs_dir.rglob("*"))


def test_zip_import_mp3_cdg(lib, tmp_path):
    z = tmp_path / "pack.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("Cartella/Artista - Zip.mp3", b"audio")
        f.writestr("Cartella/Artista - Zip.cdg", b"\0" * 24)
        f.writestr("setup.exe", b"MZ")
        f.writestr("readme.txt", b"ciao")
    rep = import_paths(lib, [z])
    assert len(rep.imported) == 1 and rep.errors == []
    s = lib.search()[0]
    assert s.kind == "cdg" and s.label == "Artista - Zip"
    assert not list(lib.songs_dir.rglob("*.exe"))


def test_zip_slip_is_blocked(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../../evil.mp3", b"x")
        f.writestr("..\\evil2.mp3", b"x")
        f.writestr("/abs.mp3", b"x")
        f.writestr("C:/win.mp3", b"x")
        f.writestr("ok.mp3", b"x")
    dest = tmp_path / "out" / "inner"
    dest.mkdir(parents=True)
    ignored = safe_extract_zip(z, dest)
    assert sorted(p.name for p in dest.rglob("*") if p.is_file()) == ["ok.mp3"]
    assert len(ignored) == 4
    assert not (tmp_path / "evil.mp3").exists() and not (tmp_path / "out" / "evil2.mp3").exists()


def test_bad_zip_and_missing_path_reported(lib, tmp_path):
    bad = touch(tmp_path / "rotto.zip", b"non e uno zip")
    rep = import_paths(lib, [bad, tmp_path / "non_esiste"])
    assert len(rep.errors) == 2 and rep.imported == []


def locked_zip(path):
    """Uno ZIP con la password: zipfile non li sa scrivere, si accende il segno a mano."""
    with zipfile.ZipFile(path, "w") as f:
        f.writestr("A - Segreto.mp3", b"x" * 50)
    raw = path.read_bytes()
    raw = raw.replace(b"PK\x03\x04\x14\0\0\0", b"PK\x03\x04\x14\0\x01\0")
    path.write_bytes(raw.replace(b"PK\x01\x02\x14\0\x14\0\0\0", b"PK\x01\x02\x14\0\x14\0\x01\0"))
    return path


def test_one_bad_zip_does_not_stop_the_others(lib, tmp_path):
    src = tmp_path / "s"
    src.mkdir()
    locked_zip(src / "a.zip")
    with zipfile.ZipFile(src / "b.zip", "w") as f:
        f.writestr("Mina - Perché?.mp3", b"x")
        f.writestr("cd: 1/Mina - Uno.mp3", b"x")
    broken = bytearray((src / "b.zip").read_bytes())
    broken[broken.index(b"PK\x01\x02") + 10] = 99  # compressione sconosciuta
    (src / "c.zip").write_bytes(broken)
    touch(src / "Mina - Due.mp3")
    rep = import_paths(lib, [src])
    assert sorted(s.title for s in lib.search()) == ["Due", "Perché", "Uno"]
    assert len(rep.errors) == 2 and "password" in rep.errors[0]


def test_drive_letter_inside_a_zip_path_stays_in_the_folder(tmp_path):
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a/Q:/x.mp3", b"x")  # «Q:» in mezzo al percorso ripartirebbe da un altro disco
    dest = tmp_path / "dest"
    dest.mkdir()
    assert safe_extract_zip(z, dest) == [] and (dest / "a" / "Q" / "x.mp3").is_file()


def test_zips_are_opened_one_at_a_time(lib, tmp_path, monkeypatch):
    for n in "12":
        with zipfile.ZipFile(tmp_path / f"{n}.zip", "w") as f:
            f.writestr(f"A - T{n}.mp3", b"x")
    opened = []
    monkeypatch.setattr(importer, "safe_extract_zip", lambda z, d: opened.append(z.name) or safe_extract_zip(z, d))
    import_paths(lib, [tmp_path / "1.zip", tmp_path / "2.zip"], cancelled=lambda: lib.count() > 0)
    assert opened == ["1.zip"] and lib.count() == 1


def test_long_name_cut_at_a_space(lib, tmp_path):
    rep = import_paths(lib, [touch(tmp_path / f"{'a' * 99} {'b' * 20}.mp3")])
    assert rep.errors == [] and lib.media_path(lib.search()[0]).is_file()


def test_words_and_graphics_arriving_later_join_their_song(lib, tmp_path):
    """I siti danno l'MP3 e il CDG in due file separati, e «Cerca testo» invita a importare un .lrc a mano."""
    import_paths(lib, [touch(tmp_path / "Mina - Uno.mp3"), touch(tmp_path / "Mina - Due.mp4")])
    lone = tmp_path / "x"
    rep = import_paths(lib, [touch(lone / "MINA - uno.cdg", b"\0" * 24), touch(lone / "Mina - Due.lrc", b"[00:01.00]a"),
                             touch(lone / "Mina - Due.cdg"), touch(lone / "Orfano.lrc")])
    due, uno = lib.search()
    assert rep.attached == [uno.id, due.id] and rep.imported == [] and rep.errors == []
    assert uno.kind == "cdg" and classify(lib.media_path(uno)) is MediaKind.CDG and due.kind == "video"
    lrc = lib.media_path(due).with_suffix(".lrc")
    assert lrc.read_bytes() == b"[00:01.00]a"
    import_paths(lib, [touch(tmp_path / "y" / "Mina - Due.lrc", b"[00:01.00]b")])
    assert lrc.read_bytes() == b"[00:01.00]b" and lrc.with_name(lrc.name + ".old").read_bytes() == b"[00:01.00]a"


def test_importing_a_folder_again_keeps_the_words_as_they_are_now(lib, tmp_path):
    touch(tmp_path / "s" / "Mina - Uno.mp3")
    touch(tmp_path / "s" / "Mina - Uno.lrc", b"[00:01.00]a")
    touch(tmp_path / "solo" / "Mina - Uno.lrc", b"[00:01.00]a")
    import_paths(lib, [tmp_path / "s"])
    lrc = lib.media_path(lib.search()[0]).with_suffix(".lrc")
    lrc.rename(lrc.with_name(lrc.name + ".old"))
    lrc.write_bytes(b"[00:01.00]<00:01.20>a")  # intanto è stato sincronizzato parola per parola
    rep = import_paths(lib, [tmp_path / "s", tmp_path / "solo"])
    assert rep.duplicates and rep.attached == [] and lrc.read_bytes() == b"[00:01.00]<00:01.20>a"


def test_progress_and_cancel(lib, tmp_path):
    for n in range(4):
        touch(tmp_path / "s" / f"A - T{n}.mp3")
    seen = []
    rep = import_paths(lib, [tmp_path / "s"], progress=lambda d, t, n: seen.append((d, t)))
    assert seen[0] == (0, 4) and seen[-1] == (4, 4) and len(rep.imported) == 4
    lib2 = Library(tmp_path / "lib2")
    rep = import_paths(lib2, [tmp_path / "s"], cancelled=lambda: True)
    assert rep.imported == [] and lib2.count() == 0
    lib2.close()


def test_existing_folder_name_gets_suffix(lib, tmp_path):
    (lib.songs_dir / "X - Y").mkdir()  # cartella rimasta da prima: non va sovrascritta
    (lib.songs_dir / "X - Y" / "vecchio.txt").write_text("resta")
    rep = import_paths(lib, [touch(tmp_path / "a" / "X - Y.mp3")])
    assert len(rep.imported) == 1
    assert (lib.songs_dir / "X - Y" / "vecchio.txt").read_text() == "resta"
    assert lib.media_path(lib.search()[0]).parent.name == "X - Y (2)"

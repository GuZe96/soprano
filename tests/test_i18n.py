"""Ogni testo dell'app ha la sua traduzione, e il tasto della lingua cambia tutto senza riavviare."""
import ast
import json
from pathlib import Path

from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel

from karaoke import config, i18n
from karaoke.i18n import EN, tr
from karaoke.ui.console import HINT
from karaoke.ui.downloads_tab import LEGAL, STATUS_TEXT
from karaoke.ui.lyrics_view import CASES
from karaoke.ui.mixer import ECHO, NOISE
from karaoke.ui.theme import THEMES
from karaoke.web import guest_page
from test_ui import make_console

SRC = Path(__file__).resolve().parents[1] / "src" / "karaoke"


def test_every_text_is_translated():
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                for c in ast.walk(node.args[0]):
                    if isinstance(c, ast.Constant) and isinstance(c.value, str):
                        assert c.value in EN, f"{path.name}:{node.lineno}: {c.value!r}"
    indirect = {LEGAL, HINT, *STATUS_TEXT.values(), *CASES.values(), *(x for t in THEMES.values() for x in (t.label, t.live, t.after) if x),
                *guest_page.texts(), *ECHO, *NOISE}
    assert indirect <= EN.keys()


def test_translations_keep_placeholders_and_can_go_back():
    for it, en in EN.items():
        assert it.count("{") == en.count("{"), it
    assert len(set(EN.values())) == len(EN)  # ritradurre in italiano dà il testo di partenza


def test_tr_and_language_choice(monkeypatch):
    assert tr("Errore: {}", "x") == "Errore: x"
    i18n.set_language("en")
    assert tr("Errore: {}", "{strano}") == "Error: {strano}" and tr("mai visto") == "mai visto"
    monkeypatch.setattr(i18n, "system_language", lambda: "en")
    assert i18n.set_language("") == "en" and i18n.set_language("it") == "it"


def visible_texts(c):
    out = []
    for root in (c, c.karaoke):
        for w in root.findChildren(QLabel) + root.findChildren(QAbstractButton):
            out += [w.text(), w.toolTip()]
        for w in root.findChildren(QComboBox):
            out += [w.itemText(i) for i in range(w.count())]
    return [t for t in out if t]


def test_language_switches_live_and_back(qtbot, tmp_path):
    c = make_console(qtbot, tmp_path)
    s = c.library.add_song("Volare", "Domenico Modugno", "audio", "songs/1", "1.mp3")
    c.library.queue_add(s, "Nonna", 2)
    c.refresh_library()
    c.refresh_queue()
    before = visible_texts(c)
    c.search.setText("Brani")  # quello che scrive l'utente non si traduce
    c.lang_box.setCurrentIndex(c.lang_box.findData("en"))
    assert c.settings.language == "en" and c.search.text() == "Brani"
    assert c.f_all.text() == "All 1" and c.settings_btn.text() == "Settings" and c.now_card.caption == "Up next"
    italian_only = {it for it, en in EN.items() if it != en}
    assert not [t for t in visible_texts(c) if t in italian_only]
    assert c.settings.theme == "Rosso" and c.looks.item(0).text() == "Red jukebox"
    c.lang_box.setCurrentIndex(c.lang_box.findData("it"))
    c.search.clear()
    assert c.settings.language == "it" and visible_texts(c) == before


def test_old_settings_are_copied_once(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_CONFIG_DIR")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = tmp_path / "KaraokeFamiglia" / "config.json"
    old.parent.mkdir()
    old.write_text(json.dumps({"base_volume": 33, "theme": "Notte"}), encoding="utf-8")
    config.migrate_old_config()
    s = config.Settings.load()
    assert s.base_volume == 33 and old.is_file()
    s.base_volume = 44
    s.save()
    config.migrate_old_config()  # la seconda volta non sovrascrive
    assert config.Settings.load().base_volume == 44

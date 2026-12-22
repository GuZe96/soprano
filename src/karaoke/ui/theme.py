"""Le grafiche: colori, caratteri e fogli di stile. Il juke-box è la base, le altre aggiungono le loro regole in fondo."""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF

from karaoke.ui.icons import icon

PAPER, INK, MUTED = "#fbfaf3", "#141414", "#5c584c"  # etichette e testo
CHROME, CHROME_DARK = "#e6e9eb", "#7d878c"
SIGN_FONT = "Archivo"  # insegne: le lettere si stringono per stare nella riga, restando alte uguali
PIXEL_FONT = "VT323"  # incluse tutte e due in fonts/ (licenza OFL)
HAND_FONT = "Segoe Print"


@dataclass(frozen=True)
class Theme:
    name: str  # è il valore salvato nelle impostazioni: non si cambia
    label: str
    cab: str  # mobile (fondo)
    well: str  # vetrina dietro le etichette
    side: str  # pannello di chi canta, con la coda; nel juke-box il colore della luce: scelta, testa del microfono
    accent: str  # tasto principale, righe scelte, parole cantate
    look: str = "juke"  # chi disegna brani, coda e chi canta: vedi looks.py
    mark: str = ""  # segni sopra il mobile (scheda aperta, testa del microfono); vuoto = side
    on_cab: str = "#ffffff"
    on_side: str = INK
    on_accent: str = "#ffffff"
    on_bar: str = "#ffffff"
    paper: str = PAPER  # campi ed elenchi
    ink: str = INK
    muted: str = MUTED
    dialog: str = PAPER
    on_dialog: str = INK
    title: str = SIGN_FONT
    text: str = SIGN_FONT
    title_scale: float = 1.0  # a parità di pixel i caratteri non sono grandi uguali
    text_scale: float = 1.0
    live: str = "Ha il microfono"  # testi della grafica, in italiano: si traducono con tr()
    after: str = "In coda"
    # finestra karaoke
    band: bool = True  # striscia sotto il testo
    lyric: str = INK
    waiting: str = MUTED  # riga non ancora cominciata
    sung: str = ""  # vuoto = accent

    @property
    def on_cab_mark(self) -> str:
        return self.mark or self.side

    @property
    def panel(self) -> str:
        """Fondo di chi canta e della coda: nel juke-box è il mobile stesso."""
        return self.cab if self.look == "juke" else self.side

    @property
    def on_panel(self) -> str:
        return self.on_cab if self.look == "juke" else self.on_side

    @property
    def title_css(self) -> str:
        return f'font-family: "{self.title}"; font-weight: {900 if self.title == SIGN_FONT else 400}'


THEMES: dict[str, Theme] = {t.name: t for t in (
    Theme("Rosso", "Juke-box rosso", "#a9161c", "#3c0709", "#8fd8ea", "#d4262c"),
    Theme("Verde", "Juke-box verde", "#0f5a3c", "#052418", "#ffc9a3", "#d4262c"),
    Theme("Blu", "Juke-box blu", "#1b3f94", "#0a1a42", "#ffd35c", "#d4262c"),
    Theme("Nero", "Juke-box nero", "#262626", "#0c0c0c", "#f2a3b8", "#d4262c"),
    Theme("Musicassette", "Musicassette", "#f6c500", "#191919", "#2a2c2e", "#ff5a1f", look="tape", mark="#a83200",
          on_cab="#191919", on_side="#ffffff", on_accent="#191919", on_bar="#ffffff",
          paper="#f4f1e6", ink="#191919", after="Dopo, sul lato B",
          lyric="#191919", waiting="#6b675c", sung="#d13c0a"),
    Theme("Televideo", "Televideo", "#0a12b4", "#3b43e0", "#0a12b4", "#ffff3c", look="tele", mark="#44ffff",
          on_side="#ffffff", on_accent="#000000", on_bar="#ffffff",
          paper="#000000", ink="#ffffff", muted="#44ffff", dialog="#0a12b4", on_dialog="#ffffff",
          title=PIXEL_FONT, text=PIXEL_FONT, title_scale=1.5, text_scale=1.45,
          live="In onda", after="Poi", band=False, lyric="#ffffff", waiting="#b4b8ff"),
    Theme("Manifesti", "Manifesti", "#9aa19c", "#5f6661", "#ffe81f", "#ff3d7f", look="post", mark="#111111",
          on_cab="#111111", on_side="#111111", on_accent="#111111", on_bar="#ffffff",
          paper="#ffffff", ink="#111111", title="Impact", title_scale=1.2,
          live="Stasera canta", after="E dopo", lyric="#111111", waiting="#5d5d5d", sung="#d90f55"),
    Theme("Librone", "Librone", "#1c47c2", "#102c80", "#1c47c2", "#ffec5c", look="book", mark="#ffec5c",
          on_side="#ffffff", on_accent="#10131c", on_bar="#ffffff",
          paper="#ffffff", ink="#10131c", muted="#4a5164", title="Bahnschrift", text="Bahnschrift",
          title_scale=1.1, text_scale=1.1,
          band=False, lyric="#ffffff", waiting="#c3d0f7"),
)}
DEFAULT = "Rosso"
_JUKE = THEMES[DEFAULT]


def get(name: str) -> Theme:
    return THEMES.get(name) or THEMES[DEFAULT]


WEIGHT, WIDTH = QFont.Tag("wght"), QFont.Tag("wdth")  # assi di Archivo: 100-900 e 62-125
NARROW = 62


@lru_cache
def _load_fonts() -> None:
    for name in ("VT323-Regular.ttf", "Archivo.ttf"):
        QFontDatabase.addApplicationFont(str(Path(__file__).resolve().parents[1] / "fonts" / name))


def make_font(family: str, px: float, bold: bool = False, weight: int = 0, width: float = 100) -> QFont:
    """weight e width valgono solo per Archivo."""
    _load_fonts()
    f = QFont(family, 10, QFont.Bold if bold else QFont.Normal)
    f.setPixelSize(max(int(px), 1))
    if family == SIGN_FONT:
        f.setVariableAxis(WEIGHT, weight or (800 if bold else 600))
        f.setVariableAxis(WIDTH, width)
    return f


def title_font(px: float, t: Theme = _JUKE) -> QFont:
    return make_font(t.title, px * t.title_scale, bold=t.look == "book", weight=900, width=106)


def text_font(px: float, bold: bool = False, t: Theme = _JUKE) -> QFont:
    return make_font(t.text, px * t.text_scale, bold and t.look != "tele", width=92)  # i caratteri a blocchi in grassetto si impastano


def hand_font(px: float) -> QFont:
    return make_font(HAND_FONT, px, True)


def singer_font(px: float, t: Theme) -> QFont:
    """Chi canta: scritto a mano su cassette e bigliettini, altrimenti nel carattere dei titoli."""
    return hand_font(px) if t.look in ("tape", "book") else title_font(px, t)


@lru_cache(maxsize=2000)
def fitted(text: str, px: float, max_w: float, t: Theme = _JUKE, kind: str = "title", low: float = 12) -> QFont:
    """Il carattere con cui il testo sta nella larghezza: prima si stringono le lettere (solo Archivo), poi si rimpiccioliscono.
    kind: title, singer, hand, text."""
    make = {"title": lambda p: title_font(p, t), "singer": lambda p: singer_font(p, t), "hand": hand_font,
            "text": lambda p: text_font(p, True, t)}[kind]
    f = make(px)
    if f.isVariableAxisSet(WIDTH):
        width = f.variableAxisValue(WIDTH)
        while width > NARROW and QFontMetricsF(f).horizontalAdvance(text) > max_w:
            width = max(width - 4, NARROW)
            f.setVariableAxis(WIDTH, width)
    while px > low and QFontMetricsF(f).horizontalAdvance(text) > max_w:
        px *= 0.95
        small = make(px)
        if f.isVariableAxisSet(WIDTH):
            small.setVariableAxis(WIDTH, NARROW)
        f = small
    return f


def _rgba(hexcol: str, alpha: float) -> str:
    h = hexcol.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {alpha})"


@lru_cache
def _arrow(name: str, color: str) -> str:
    """I fogli di stile Qt accettano le frecce solo come file: si disegna una volta per avvio nella cartella temporanea."""
    path = Path(tempfile.gettempdir()) / f"soprano-{name}-{color[1:]}.png"
    icon(name, color).pixmap(28, 28).save(str(path))
    return path.as_posix()


# Regole proprie di ogni grafica, aggiunte dopo quelle del juke-box (a parità di selettore vince l'ultima).
EXTRA = {
    "juke": """
QPushButton, QToolButton { background: @paper; color: @ink; border: 2px solid @paper; border-radius: 0; font-weight: 900; padding: 8px 12px; }
QPushButton:hover, QToolButton:hover { background: @side; border-color: @side; }
QPushButton:focus, QToolButton:focus { border: 2px solid @side; }
QPushButton:pressed, QToolButton:pressed { background: @ink; color: #ffffff; border-width: 2px; padding: 8px 12px; }
QDialog QPushButton, QDialog QToolButton, QListWidget QPushButton, QPushButton#dark { background: @ink; color: #ffffff; border-color: @ink; }
QDialog QPushButton:hover, QListWidget QPushButton:hover, QPushButton#dark:hover { background: #3a3836; border-color: #3a3836; }
QDialog QPushButton:focus, QListWidget QPushButton:focus { border-color: @accent; }
QPushButton#dark:focus { border-color: @side; }
QPushButton:checked, QPushButton#primary, QDialog QPushButton:checked { background: @accent; color: #ffffff; border-color: @accent; }
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled { background: #d9d5c9; color: #5d5a50; border-color: #d9d5c9; }
QFrame#bar { background: @ink; }
QFrame#bar QLabel#muted { color: #d8d4cb; }
QFrame#bar QPushButton { background: #3a3836; color: #ffffff; border-color: #3a3836; }
QFrame#bar QPushButton:hover { background: #5a5753; border-color: #5a5753; }
QFrame#bar QPushButton:focus { border-color: #ffffff; }
QFrame#bar QPushButton#play { background: @accent; border-color: @accent; }
QFrame#bar QPushButton#play:hover { background: #b51b21; }
QFrame#bar QPushButton#play:focus { border-color: #ffffff; }
QFrame#bar QPushButton:checked { background: @side; color: @ink; border-color: @side; }
QFrame#bar QPushButton:checked:focus { border-color: #ffffff; }
QSlider::groove:horizontal { height: 4px; background: #4a4845; }
QSlider::handle:horizontal { border: none; width: 14px; margin: -9px 0; border-radius: 0; }
QSlider::handle:horizontal:focus { border: 2px solid @side; }
QDialog QSlider::handle:horizontal { background: @ink; }
QLineEdit#bigsearch { border: 2px solid @paper; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit { border-radius: 0; }
""",
    "tape": """
QPushButton, QToolButton { background: #2a2c2e; color: #ffffff; border: none; border-bottom: 5px solid #0d0e0f; border-radius: 0;
    border-bottom-left-radius: 5px; border-bottom-right-radius: 5px; }
QPushButton:hover, QToolButton:hover { background: #45484b; }
QPushButton:focus, QToolButton:focus { border: 2px solid #ff5a1f; border-bottom: 5px solid #ff5a1f; }
QPushButton:pressed, QToolButton:pressed { background: #0d0e0f; border-bottom-width: 1px; }
QWidget#side QPushButton { background: #55595c; }
QWidget#side QPushButton:hover { background: #6b7073; }
QWidget#side { background: #2a2c2e; }
QFrame#bar { background: #191919; }
QFrame#bar QLabel#muted { color: #d6d6d2; }
QFrame#bar QPushButton { background: #e8e8e4; color: #191919; border: none; border-bottom: 7px solid #9a9b98; border-radius: 2px; }
QFrame#bar QPushButton:hover { background: #ffffff; }
QFrame#bar QPushButton:focus { border: 2px solid #ff5a1f; border-bottom: 7px solid #ff5a1f; }
QFrame#bar QPushButton:pressed, QFrame#bar QPushButton:checked { border-bottom-width: 2px; }
QPushButton:checked, QPushButton#primary, QFrame#bar QPushButton#play, QFrame#bar QPushButton:checked {
    background: #ff5a1f; color: #191919; border-bottom-color: #a13108; }
QPushButton:checked:hover, QPushButton#primary:hover, QFrame#bar QPushButton#play:hover { background: #ff7a48; }
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled { background: #cfcfc9; color: #5a5a55; border-color: #a9a9a2; }
QLineEdit#bigsearch { background: #ffffff; border: 3px solid #191919; }
QSlider::groove:horizontal { background: #55585b; }
QDialog QCheckBox::indicator:checked, QCheckBox::indicator:checked { border: 2px solid #191919; }
""",
    "tele": """
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit { border: 2px solid #44ffff; border-radius: 0; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus, QLineEdit#bigsearch:focus,
QDialog QLineEdit:focus, QDialog QSpinBox:focus, QDialog QDoubleSpinBox:focus, QDialog QComboBox:focus,
QWidget#side QSpinBox:focus { border: 2px solid #ffff3c; }
QLineEdit#bigsearch { font-weight: normal; border: 2px solid #000000; color: #44ffff; placeholder-text-color: #44ffff; }
QSpinBox:disabled, QLineEdit:disabled, QComboBox:disabled { background: #0a12b4; color: #a9aef5; border-color: #a9aef5; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { background: #2a2a2a; }
QPushButton, QToolButton { background: #44ffff; color: #000000; border: 2px solid #44ffff; border-radius: 0; font-weight: normal; padding: 6px 9px; }
QPushButton:hover, QToolButton:hover { background: #ffffff; border-color: #ffffff; }
QPushButton:focus, QToolButton:focus { border: 2px solid #000000; }
QPushButton:pressed, QToolButton:pressed { background: #ffffff; padding: 6px 9px; border-width: 2px; }
QPushButton:checked, QPushButton#primary { background: #ffff3c; color: #000000; border-color: #ffff3c; }
QPushButton:checked:hover, QPushButton#primary:hover { background: #ffffff; }
QPushButton#play { background: #ff4b42; border-color: #ff4b42; }
QPushButton#play:hover { background: #ff8a83; }
QPushButton#skip { background: #4dff5e; border-color: #4dff5e; }
QPushButton#skip:hover { background: #ffffff; }
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled { background: #3b43e0; color: #d5d7ff; border-color: #3b43e0; }
QListWidget#tiles { background: @cab; padding: 0; }
QListWidget::item { border-bottom: 2px solid #3b43e0; }
QFrame#bar { background: @cab; border-top: 2px solid #3b43e0; }
QFrame#bar QLabel#muted { color: #44ffff; }
QWidget#side QLabel#heading { background: #44ffff; color: #0a12b4; padding: 5px 10px; }
QLabel#listTitle { background: #ffff3c; color: #0a12b4; padding: 4px 10px; font-size: 27px; }
BackgroundRoot QLabel#listTitle { color: #0a12b4; }
QTabBar::tab { border: none; padding: 4px 7px; margin: 8px 4px 8px 0; }
QTabBar::tab:selected, BackgroundRoot QTabBar::tab:selected { border: none; background: #ffffff; color: #0a12b4; }
QTabBar::tab:hover:!selected { border: none; color: #44ffff; }
QDialog QLabel#muted { color: #44ffff; }
QHeaderView::section { background: #3b43e0; color: #ffffff; }
QSlider::groove:horizontal { height: 12px; background: #3b43e0; }
QSlider::handle:horizontal { background: #ffffff; border: none; width: 10px; margin: -5px 0; border-radius: 0; }
QSlider::handle:horizontal:focus { border: 2px solid #ff4b42; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: #44ffff; }
QMenu, QToolTip { border: 2px solid #ffffff; }
QCheckBox::indicator { border: 2px solid #44ffff; }
QDialog QCheckBox::indicator:checked, QCheckBox::indicator:checked { border: 2px solid #ffffff; }
QProgressBar { background: #3b43e0; color: #ffffff; }
QProgressBar::chunk { background: #e8261c; }
""",
    "post": """
QPushButton, QToolButton { background: #111111; color: #ffffff; border: 2px solid #111111; border-radius: 0; font-family: "Impact";
    font-size: 16px; font-weight: normal; padding: 8px 13px; }
QPushButton:hover, QToolButton:hover { background: #3d3d3d; }
QPushButton:focus, QToolButton:focus { border: 2px solid #ff3d7f; }
QPushButton:pressed, QToolButton:pressed { background: #5f6661; padding: 8px 13px; border-width: 2px; }
QPushButton:checked, QPushButton#primary { background: #ff3d7f; color: #111111; border-color: #111111; }
QPushButton:checked:hover, QPushButton#primary:hover { background: #ff79a6; }
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled { background: #d4d8d5; color: #555b57; border-color: #a5aba7; }
QWidget#side { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff3d7f, stop:0.24 #ff8a1f, stop:0.5 #ffe81f, stop:1 #8ff03c); }
QFrame#bar { background: #111111; }
QFrame#bar QLabel#muted { color: #dddddd; }
QFrame#bar QPushButton { background: #ffffff; color: #111111; border-color: #ffffff; }
QFrame#bar QPushButton:hover { background: #ffe81f; }
QFrame#bar QPushButton:focus { border-color: #ff3d7f; }
QFrame#bar QPushButton#play, QFrame#bar QPushButton:checked { background: #ff3d7f; border-color: #ff3d7f; }
QFrame#bar QPushButton#play:focus { border-color: #ffffff; }
QFrame#bar QPushButton#play:hover, QFrame#bar QPushButton:checked:hover { background: #ff79a6; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit { border: 2px solid #111111; border-radius: 0; }
QLineEdit#bigsearch { font-family: "Impact"; font-weight: normal; font-size: 20px; border: 2px solid #ffffff; }
QListWidget#tiles { background: transparent; padding: 0; }
QListWidget::item { border-bottom: 3px solid #111111; }
QSlider::groove:horizontal { background: #555555; }
QSlider::sub-page:horizontal { background: #ffe81f; }
QDialog QSlider::sub-page:horizontal { background: #ff3d7f; }
QCheckBox::indicator:focus, QDialog QCheckBox::indicator:focus { border: 2px solid #ff3d7f; }
""",
    "book": """
QPushButton, QToolButton { background: transparent; color: #ffffff; border: 2px solid #ffffff; border-radius: 0; padding: 7px 12px; }
QPushButton:hover, QToolButton:hover { background: rgba(255, 255, 255, 50); }
QPushButton:focus, QToolButton:focus { border: 2px solid #ffec5c; }
QPushButton:pressed, QToolButton:pressed { background: #ffec5c; color: #10131c; border-width: 2px; padding: 7px 12px; }
QDialog QPushButton, QDialog QToolButton, QListWidget QPushButton { color: #10131c; border-color: #10131c; }
QDialog QPushButton:hover, QListWidget QPushButton:hover { background: #10131c; color: #ffffff; }
QDialog QPushButton:focus, QListWidget QPushButton:focus { border-color: #1c47c2; }
QPushButton:checked, QPushButton#primary, QPushButton#play { background: #ffec5c; color: #10131c; border-color: #ffec5c; }
QPushButton:checked:hover, QPushButton#primary:hover, QPushButton#play:hover { background: #fff6b0; }
QPushButton#primary:focus, QPushButton#play:focus { border-color: #ffffff; }
QPushButton:disabled, QToolButton:disabled { background: transparent; color: #a9bcf0; border-color: #a9bcf0; }
QPushButton#primary:disabled { background: #b9c6ea; color: #454d63; border-color: #b9c6ea; }
QDialog QPushButton:disabled, QListWidget QPushButton:disabled { color: #6a7184; border-color: #a0a6b5; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit { border-radius: 0; }
QLineEdit#bigsearch { font-weight: normal; border: 2px solid #ffffff; }
QDialog QLineEdit:focus, QDialog QSpinBox:focus, QDialog QDoubleSpinBox:focus, QDialog QComboBox:focus { border: 2px solid #1c47c2; }
QListWidget#tiles { background: #ffffff; padding: 0; }
QListWidget::item { border-bottom: 1px solid #cfd5e2; }
QFrame#bar { background: #10131c; }
QFrame#bar QLabel#muted { color: #d5d9e6; }
QSlider::groove:horizontal { background: #555c70; }
QCheckBox::indicator { border-color: #10131c; }
QCheckBox::indicator:checked, QDialog QCheckBox::indicator:checked { border: 2px solid #10131c; }
QDialog QTabBar::tab:selected { border-bottom-color: #1c47c2; }
QDialog QSlider::sub-page:horizontal { background: #1c47c2; }
""",
}


def stylesheet(t: Theme, translucent: bool = False) -> str:
    """translucent: c'è un'immagine di sfondo, la vetrina la lascia intravedere."""
    _load_fonts()
    well = _rgba(t.well, 0.72) if translucent else t.well
    def _px(n): return int(n * t.text_scale)
    def _tpx(n): return int(n * t.title_scale)
    key = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #dfe4e6)"
    return f"""
* {{ font-family: "{t.text}"; font-size: {_px(14)}px; }}
QWidget {{ color: {t.on_dialog}; }}
QDialog, QMessageBox, QMainWindow {{ background: {t.dialog}; }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {t.muted}; }}
QLabel#heading {{ {t.title_css}; font-size: {_tpx(16)}px; }}
QLabel#now {{ {t.title_css}; font-size: {_tpx(15)}px; }}
QWidget#plain, QWidget#page {{ background: transparent; }}

BackgroundRoot QLabel, BackgroundRoot QCheckBox {{ color: {t.on_cab}; }}
BackgroundRoot QLabel#muted {{ color: {_rgba(t.on_cab, 0.86)}; }}
BackgroundRoot QDialog QLabel {{ color: {t.on_dialog}; }}  /* aperte dal mobile, ma con il fondo delle finestre */
BackgroundRoot QDialog QLabel#muted {{ color: {t.muted}; }}
QWidget#side {{ background: {t.panel}; }}
QWidget#side QLabel {{ color: {t.on_panel}; }}
QPushButton#flat {{ background: transparent; color: {t.on_cab}; border: none; border-bottom: 5px solid transparent; border-radius: 0;
    padding: 6px 0 3px 0; font-family: "{t.text}"; font-size: {_px(16)}px; font-weight: {600 if t.text == SIGN_FONT else 700 if t.look != "tele" else 400}; }}
QPushButton#flat:hover {{ background: transparent; border-bottom-color: {_rgba(t.on_cab, 0.4)}; }}
QPushButton#flat:focus {{ background: transparent; border: none; border-bottom: 5px solid {t.on_cab}; }}
QPushButton#flat:checked {{ background: transparent; color: {t.on_cab}; border-bottom-color: {t.on_cab_mark}; }}
QPushButton#flat::menu-indicator {{ image: none; }}
QWidget#who {{ background: {t.well}; }}
QWidget#who[on="true"] {{ background: {t.side if t.look != "tele" else "#000000"}; }}
QWidget#who QLabel {{ color: #ffffff; }}
QWidget#who[on="true"] QLabel {{ color: {t.on_side}; {t.title_css}; font-size: {_tpx(17)}px; }}
QWidget#who QPushButton {{ font-size: {_px(16)}px; padding-left: 11px; padding-right: 11px; min-height: 24px; }}
QWidget#side QPushButton {{ font-size: {_px(19)}px; min-height: 28px; }}
QWidget#side QWidget#tools QPushButton {{ font-size: {_px(15)}px; min-height: 22px; padding: 4px 8px; min-width: 14px; }}
QFrame#bar QPushButton {{ font-size: {_px(17)}px; min-height: 36px; }}
QFrame#bar QLabel {{ color: {t.on_bar}; }}

QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; border: none; border-bottom: 4px solid transparent; padding: 8px 2px 3px 2px;
    margin: 8px 24px 8px 0; {t.title_css}; font-size: {_tpx(15)}px; }}
BackgroundRoot QTabBar::tab {{ color: {t.on_cab}; min-height: {28 if t.look == "tele" else 21}px; }}  /* posto per il logo */
QTabBar::tab:selected {{ border-bottom: 4px solid {t.accent}; }}
BackgroundRoot QTabBar::tab:selected {{ border-bottom: 4px solid {t.on_cab_mark}; }}
BackgroundRoot QTabBar::tab:last {{ margin-right: 0; }}
QTabBar::tab:hover:!selected {{ border-bottom: 4px solid {CHROME_DARK}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{ background: {t.paper}; color: {t.ink};
    border: 2px solid {CHROME_DARK}; border-radius: 2px; padding: 6px 8px; min-height: 20px;
    selection-background-color: {t.accent}; selection-color: {t.on_accent}; }}
QLineEdit#bigsearch {{ font-size: {_px(18)}px; font-weight: bold; padding: 8px 14px; border-color: {t.well}; min-height: 28px; }}
QLineEdit QToolButton {{ min-height: 0; padding: 0; border: none; }}  /* la x: con le misure degli altri tasti finisce in basso */
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus,
QLineEdit#bigsearch:focus {{ border: 2px solid {t.on_cab_mark}; }}
QDialog QLineEdit:focus, QDialog QSpinBox:focus, QDialog QDoubleSpinBox:focus, QDialog QComboBox:focus,
QWidget#side QSpinBox:focus {{ border: 2px solid {t.accent}; }}
QSpinBox:disabled, QLineEdit:disabled, QComboBox:disabled {{ color: #5d6468; background: {CHROME}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_arrow("down", t.ink)});
    width: 14px; height: 14px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_arrow("up", t.ink)}); width: 14px; height: 14px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 24px; background: #cfd6d9; border: none; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; }}
QComboBox QAbstractItemView {{ background: {t.paper}; color: {t.ink}; border: 1px solid {CHROME_DARK};
    selection-background-color: {t.accent}; selection-color: {t.on_accent}; }}

QListWidget, QTableWidget, QTreeWidget {{ background: {t.paper}; color: {t.ink}; border: none; outline: none; padding: 0; }}
QListWidget QLabel, BackgroundRoot QListWidget QLabel {{ color: {t.ink}; }}
BackgroundRoot QListWidget QLabel#muted {{ color: {t.muted}; }}
QListWidget::item {{ padding: 9px 12px; border-bottom: 2px solid {t.accent}; }}
QListWidget::item:selected, QTableWidget::item:selected, QTreeWidget::item:selected {{ background: {t.accent}; color: {t.on_accent}; }}
QTreeWidget::item {{ padding: 6px 4px; }}
QListWidget#tiles {{ background: {well}; padding: 8px; }}
QListWidget#looks::item {{ border: none; padding: 6px; }}
QListWidget#tiles::item, QWidget#side QListWidget::item {{ padding: 0; border: none; }}
QWidget#side QListWidget {{ background: transparent; }}
QHeaderView, QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{ background: {CHROME}; color: {INK}; border: none; border-bottom: 2px solid {t.accent};
    padding: 8px 10px; font-weight: bold; }}

QPushButton, QToolButton {{ background: {key}; color: {INK}; border: 1px solid {CHROME_DARK}; border-bottom-width: 4px;
    border-radius: 3px; padding: 8px 14px; font-weight: bold; min-height: 20px; }}
QPushButton:hover, QToolButton:hover {{ background: #ffffff; }}
QPushButton:focus, QToolButton:focus {{ border: 2px solid {INK}; border-bottom-width: 4px; }}
QPushButton:pressed, QToolButton:pressed {{ background: #cfd6d9; border-bottom-width: 1px; padding-top: 11px; }}
QPushButton:checked, QToolButton:checked, QPushButton#primary, QPushButton#play {{ background: {t.accent};
    color: #ffffff; border-color: #7a0d11; }}
QPushButton#primary:hover, QPushButton#play:hover, QPushButton:checked:hover {{ background: #b51b21; }}
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled {{ color: #5d6468; background: #cfd6d9;
    border-color: #a5aeb2; }}
QToolButton::menu-indicator {{ image: none; }}
QMenu {{ background: {t.paper}; border: 1px solid {CHROME_DARK}; padding: 4px; }}
QMenu::item {{ padding: 8px 24px; }}
QMenu::item:selected {{ background: {t.accent}; color: {t.on_accent}; }}
QMenu::separator {{ height: 2px; background: {t.accent}; margin: 4px 8px; }}

QCheckBox {{ spacing: 8px; min-height: 24px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid {CHROME_DARK}; background: {t.paper}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border: 2px solid {PAPER}; image: url({_arrow("check", t.on_accent)}); }}
QDialog QCheckBox::indicator:checked {{ border: 2px solid {INK}; }}
QCheckBox::indicator:focus {{ border: 2px solid {t.on_cab_mark}; }}
QSlider {{ min-height: 24px; background: transparent; }}
QSlider::groove:horizontal {{ height: 8px; background: {INK}; }}
QSlider::sub-page:horizontal {{ background: {t.accent}; }}
QSlider::handle:horizontal {{ background: #ffffff; border: 1px solid #4c5458; width: 12px; margin: -7px 0;
    border-radius: 2px; }}
QSlider::handle:horizontal:focus {{ border: 2px solid {INK}; }}
QSlider::sub-page:horizontal:disabled {{ background: {CHROME_DARK}; }}
QProgressBar {{ background: {INK}; color: #ffffff; border: none; text-align: center; height: 18px; font-weight: bold; }}
QProgressBar::chunk {{ background: {t.accent}; }}
QScrollBar:vertical {{ background: transparent; width: 14px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {CHROME_DARK}; min-height: 36px; margin: 0 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 14px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {CHROME_DARK}; min-width: 36px; margin: 2px 0; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QStatusBar {{ background: {INK}; color: #ffffff; }}
QToolTip {{ background: {t.paper}; color: {t.ink}; border: 1px solid {INK}; padding: 4px; }}
""" + re.sub("@([a-z]+)", lambda m: well if translucent and m[1] == "cab" else getattr(t, m[1]), EXTRA[t.look]) + f"""
QDialog#mixer {{ background: #1d1b1a; }}
QDialog#mixer QLabel, QDialog#mixer QCheckBox {{ color: #ffffff; }}
QDialog#mixer QLabel#muted {{ color: #d8d4cb; }}
QDialog#mixer QFrame#rule {{ background: #3a3836; }}
QDialog#mixer QSlider {{ min-height: 230px; }}
QDialog#mixer QPushButton {{ background: #3a3836; color: #ffffff; border-color: #3a3836; }}
QDialog#mixer QPushButton:hover {{ background: #5a5753; }}
QDialog#mixer QPushButton:focus {{ border-color: #ffffff; }}
QDialog#mixer QPushButton:checked {{ background: #c4161d; border-color: #c4161d; color: #ffffff; }}
QDialog#mixer QPushButton:disabled {{ background: #2b2927; color: #8d887f; border-color: #2b2927; }}
"""

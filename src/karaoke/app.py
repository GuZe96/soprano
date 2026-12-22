"""Avvio: python -m karaoke [file]"""
from __future__ import annotations

import ctypes
import sqlite3
import sys
import threading
import time
import traceback
from pathlib import Path

import truststore
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from karaoke import __version__, deps, i18n, updates
from karaoke.config import Settings, default_config_path, default_library_dir, migrate_old_config
from karaoke.i18n import tr
from karaoke.library.db import Library
from karaoke.player.mpv_player import MpvPlayer, MpvUnavailable
from karaoke.ui.branding import NAME, make_icon
from karaoke.ui.console import Console


MAX_LOG = 1_000_000


def log_errors(path: Path) -> None:
    """L'exe non ha una console: gli errori imprevisti si scrivono in un file, da leggere quando qualcosa non va."""
    if path.is_file() and path.stat().st_size > MAX_LOG:
        path.unlink(missing_ok=True)

    def write(kind, error, tb) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                if f.tell() <= MAX_LOG:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  Soprano {__version__}\n")
                    traceback.print_exception(kind, error, tb, file=f)
        except OSError:
            pass
        sys.__excepthook__(kind, error, tb)
    sys.excepthook = write
    threading.excepthook = lambda a: write(a.exc_type, a.exc_value, a.exc_traceback)


def ask_library(root: Path, error: Exception) -> str | None:
    """La cartella dei brani non si apre. None = esci, "" = riprova, altrimenti la cartella da usare."""
    box = QMessageBox(QMessageBox.Warning, NAME, tr("Non riesco ad aprire la cartella dei brani:\n{}\n\n{}", root, error))
    box.setInformativeText(tr("Se è su un disco esterno o di rete, collegalo e premi «Riprova»."))
    box.addButton(tr("Riprova"), QMessageBox.AcceptRole)
    other = box.addButton(tr("Scegli un'altra cartella…"), QMessageBox.ActionRole)
    leave = box.addButton(tr("Esci"), QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is other:
        return QFileDialog.getExistingDirectory(None, tr("Cartella dei brani"))
    return None if box.clickedButton() is leave else ""


def open_library(settings: Settings, config_path: Path, ask=ask_library) -> Library | None:
    while True:
        root = Path(settings.library_dir) if settings.library_dir else default_library_dir()
        try:
            library = Library(root)
            library.rescan()  # l'indice si ricostruisce dalle cartelle, anche se la libreria arriva da un altro PC
            return library
        except (OSError, sqlite3.Error) as e:
            folder = ask(root, e)
        if folder is None:
            return None
        if folder:
            settings.library_dir = folder
            settings.save(config_path)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if len(argv) == 4 and argv[1] == updates.FLAG:  # siamo l'exe nuovo: installa e riapre il programma
        return updates.apply(argv[2:])
    log_errors(default_config_path().with_name("errori.txt"))
    # certificati controllati da Windows: su un PC nuovo OpenSSL non trova ancora quello di GitHub
    truststore.inject_into_ssl()
    if sys.platform == "win32":  # senza, la barra di Windows mostra l'icona di Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Soprano")
    app = QApplication(argv)
    app.setApplicationName(NAME)
    app.setWindowIcon(make_icon())
    migrate_old_config()
    settings = Settings.load()
    i18n.set_language(settings.language)
    if todo := deps.missing():
        from karaoke.ui.setup_dialog import SetupDialog
        if SetupDialog(todo).exec() != QDialog.Accepted:
            return 0
    deps.activate()
    library = open_library(settings, default_config_path())
    if library is None:
        return 0
    try:
        player = MpvPlayer()
    except MpvUnavailable as e:
        QMessageBox.critical(None, NAME, str(e))
        return 1
    console = Console(player, settings, library, config_path=default_config_path())
    room = console.screen().availableSize()
    console.showMaximized() if room.width() < 1200 or room.height() < 860 else console.show()  # il fondo non deve finire fuori
    if settings.broken:
        console.say(tr("Le impostazioni erano rovinate: si riparte da quelle iniziali. Quelle di prima sono in {}", settings.broken))
    if library.broken:
        console.say(tr("L'elenco dei brani era rovinato: l'ho rifatto dalle cartelle ({} brani). Quello di prima è in {}",
                       library.count(), library.broken))
    if getattr(sys, "frozen", False):  # dai sorgenti si aggiorna con git
        console.use_updater(updates.Updater(updates.app_dir(), console))
        if why := updates.take_failure(updates.app_dir()):
            console.say(tr("Aggiornamento non riuscito: {}", why))
    if len(argv) > 1:
        console.open_path(argv[1])
    QTimer.singleShot(3000, lambda: console.sync_all(quiet=True))  # i testi già in libreria con i soli tempi di riga
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

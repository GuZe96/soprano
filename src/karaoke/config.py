"""Impostazioni salvate per ogni PC (audio, ritardo testo, volumi)."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import get_type_hints

MIC = {"input": str, "volume": int, "muted": bool}


def portable_dir() -> Path | None:
    """Versione portable: se accanto all'exe c'è il file `portable.txt`, impostazioni e libreria stanno nella cartella `dati`
    accanto all'exe (si porta tutto su una chiavetta o un altro PC copiando la cartella)."""
    import sys
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
        if (base / "portable.txt").exists():
            return base / "dati"
    return None


def default_library_dir() -> Path:
    pd = portable_dir()
    return pd / "Libreria" if pd else Path.home() / "Karaoke"


def default_config_path() -> Path:
    override = os.environ.get("KARAOKE_CONFIG_DIR")
    pd = portable_dir()
    if pd and not override:
        return pd / "config.json"
    base = Path(override) if override else Path(os.environ.get("APPDATA", Path.home())) / "Soprano"
    return base / "config.json"


def migrate_old_config() -> None:
    """Il programma si chiamava «Karaoke in famiglia»: le impostazioni di allora si copiano una volta sola."""
    new = default_config_path()
    old = Path(os.environ.get("APPDATA", Path.home())) / "KaraokeFamiglia" / "config.json"
    if portable_dir() is None and old.is_file() and not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(old, new)


@dataclass
class Settings:
    mic_mode: str = "usb"  # "usb" = microfono nel PC; "mixer" = solo musica al mixer
    mics: list | None = None  # fino a 4: {"input": nome dell'ingresso, "volume": 0-100, "muted": bool}
    mic_input_device: int | None = None  # fino alla 1.2.2: il numero dell'unico microfono (diventa il Microfono 1)
    mic_output_device: str | int | None = None  # nome (un numero fino alla 1.2.2)
    music_output_device: str = "auto"  # nome dispositivo mpv
    karaoke_screen: str = ""  # nome e numero di serie; vuoto = il primo che non è il principale
    lyrics_delay_ms: int = 0  # >0: il testo compare più tardi
    base_volume: int = 80
    mic_volume: int = 60  # volume generale dei microfoni
    reverb: int = 25
    mic_muted: bool = False
    theme: str = "Rosso"
    simple_view: bool = False  # finestra principale con meno cose: un elenco, un tasto per canzone, la coda
    language: str = ""  # "it", "en" o vuoto = lingua di Windows
    background: str = ""  # immagine di sfondo della console (vuoto = nessuna)
    background_opacity: int = 60  # 0-100: quanto si vede l'immagine
    lyrics_bg_image: str = ""  # immagine dietro al testo in TV (vuoto = il colore della grafica)
    lyrics_case: str = "normale"  # testo karaoke: normale (com'è scritto), maiuscolo, minuscolo
    duet_auto: bool = False  # duetto automatico: righe alterne di due colori
    mic_gate: int = 30  # noise gate: 0 = spento, 100 = molto severo
    mic_feedback: bool = True  # filtro anti-ritorno
    library_dir: str = ""  # vuoto = cartella predefinita
    sites: list | None = None  # siti di basi karaoke (None = i due predefiniti)
    broken = None  # il file rovinato messo da parte da `load` (senza tipo: non è un'impostazione, non si salva)

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        """Un valore del tipo sbagliato torna a quello predefinito: con le impostazioni rovinate Soprano deve partire lo stesso."""
        path = path or default_config_path()
        s = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return s
        except (OSError, ValueError):  # illeggibile o rovinato
            data = None
        if not isinstance(data, dict):
            aside = path.with_name(path.name + ".rovinato")
            try:
                os.replace(path, aside)
                s.broken = aside
            except OSError:
                pass
            return s
        for name, kind in get_type_hints(cls).items():
            v = data.get(name)
            if isinstance(v, kind) and (kind is bool or not isinstance(v, bool)):
                setattr(s, name, v)
        if data.get("lyrics_bg", "immagine") != "immagine":  # fino alla 1.4.0 l'immagine si vedeva solo scegliendola fra gli sfondi
            s.lyrics_bg_image = ""
        if s.mics is not None:
            s.mics = [{k: v for k, v in m.items() if isinstance(v, MIC.get(k, ()))} if isinstance(m, dict) else {} for m in s.mics]
        s.mic_mode = s.mic_mode if s.mic_mode in ("usb", "mixer") else "usb"
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or default_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_name(path.name + ".tmp")  # se si interrompe a metà restano le impostazioni di prima
        new.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(new, path)

# Soprano (karaoke per Windows, Python 3.12 + PySide6)

Fino alla 1.0.0 si chiamava «Karaoke in famiglia»; il pacchetto Python si chiama ancora `karaoke`.

- Specifica originale: `docs/progetto-karaoke.md`. Cronaca, misure e scelte superate: `docs/storia-sviluppo.md` (leggerla solo se serve il perché di una scelta).
- **Questo file resta corto**: solo comandi, regole e decisioni valide oggi. La cronaca del lavoro va in `docs/storia-sviluppo.md`.

## Comandi

```powershell
.\.venv\Scripts\python -m karaoke [file]      # avvio
.\.venv\Scripts\python -m pytest              # test
.\.venv\Scripts\python tools\make_samples.py  # brani di prova in samples\ (serve FFmpeg)
```

## Regole

- **Non aprire i dispositivi audio del PC nelle prove** senza chiedere all'utente: una prova sul cavo virtuale VB-CABLE gli ha fatto
  arrivare un suono fortissimo (il cavo era sia ingresso sia uscita: un anello). Usare simulazioni.
- **Non reintrodurre la separazione base/voce** senza chiedere: la base risultava rovinata. Anche isolare la voce solo per l'analisi va chiesto.
- Testi dell'interfaccia in italiano dentro `tr(...)`, inglese in `i18n.py: EN`: ogni testo nuovo va aggiunto lì (`tests/test_i18n.py` lo controlla).
- Niente emoji nella grafica: le icone sono disegnate in `ui/icons.py`. L'utente ha rifiutato lo stile «app scura con riquadri arrotondati».
- L'app non si blocca mai: download ed elaborazioni in un thread, errori leggibili che non fermano la coda.
- Importazione: si **copia** (originali intatti), mai eseguibili, ZIP senza percorsi pericolosi. La rimozione cancella solo cartelle dentro la libreria.
- Versioni delle dipendenze fissate in `pyproject.toml`. Ricostruire l'exe solo su richiesta.

## Dove sta cosa (`src/karaoke/`)

- `library/db.py`: SQLite in `<libreria>/karaoke.db`, brani in `songs/<Artista - Titolo>/`, percorsi relativi; `rescan()` ricostruisce l'indice dai
  `meta.json`. Stessa base dati per coda (si svuota man mano, niente cronologia) e `wishlist`, che è la coda interna dei download.
  Ricerca e doppioni usano `make_key` (ogni alfabeto). Un indice rovinato va da parte (`karaoke.db.rovinato`) e si rifà.
- `importer/importer.py`: file, cartelle, ZIP; abbina `.lrc`/`.cdg` con lo stesso nome, anche da soli se il brano è già in libreria. Doppione =
  stesso artista+titolo normalizzati.
- `player/`: mpv e decoder CD+G; `failed` dice se non suona per colpa del file (si passa al prossimo) o dell'uscita audio (la coda resta).
- `ui/console.py` è la finestra principale: `song_list.py` (i brani), `who_bar.py` («chi la canta?»), `queue_panel.py` (microfono e
  coda), `mixer.py`, `song_bar.py`. `ui/karaoke_window.py` è la finestra della TV, disegnata da `lyrics_view.py`. Il modo serata non c'è più.
- `downloads/` + `jobs/download_manager.py`: YouTube (video fino a 1080p, H.264 se c'è, o MP3), un brano alla volta. Nell'exe «Aggiorna downloader»
  mette yt-dlp in `bin\yt-dlp-<versione>`, usato dalla prossima apertura: yt-dlp si prende sempre da `youtube_dl()`.
- `sites/` + `ui/site_browser.py`: siti di basi in un browser interno senza profilo su disco (nessuna password o cookie salvati).
- `web/guest_server.py` e `guest_page.py`: telefoni; server acceso solo a richiesta, codice casuale obbligatorio. Gli ospiti possono solo cercare, mettere in
  coda e chiedere un download (chiesto dall'utente): solo risultati di una loro ricerca, con limiti di durata e numero. Mai cancellare o far partire.
- `library/covers.py`: copertine da iTunes e Deezer, `cover.jpg` nella cartella del brano. `jobs/covers.py`: copertine e testi mancanti, in sottofondo.
- `ui/task.py`: funzioni lente fuori dall'interfaccia. Non un `QThread`: distrutto mentre gira fa chiudere l'app con un errore.
- `updates.py` (solo exe): guarda l'ultima release all'avvio e ogni 5 minuti, serve l'asset `Soprano-portable.zip`; mai il riavvio mentre qualcuno canta.
- `deps.py`, `deps.json`: libmpv, FFmpeg e Deno non sono nell'exe, si scaricano dalla release `librerie-1` (deve restare pre-release). Si preparano con
  `tools\make_deps.py`.

## Cose da sapere

- **Impostazioni**: `%APPDATA%\Soprano`; libreria `~/Karaoke` (o `library_dir`). Con `portable.txt` accanto all'exe stanno entrambe in `dati\`.
  Lì c'è anche `errori.txt`, con gli errori imprevisti: è il primo file da leggere quando qualcosa non va.
- **mpv**: le proprietà si leggono con `getattr(mpv, "time_pos")`, non `mpv["time-pos"]`. Parte con `load_scripts=no`, `ytdl=no`, `sub_auto=no`. Chiudere
  la finestra karaoke deve solo nasconderla: distruggerla uccide mpv (`MpvPlayer._ensure` lo ricrea).
- **Testo**: la riga da cantare e quella dopo, che sale al suo posto. `.lrc` a parole, con sillabe `<t>al<t>tri`; prefissi `M:`/`F:`/`D:` (o `v1:`/`v2:`/`v3:`) per i duetti.
  Il ritardo testo (ms, anche negativo) si applica al tempo del lettore, anche per il CDG.
- **Tempi parola per parola** (`lyrics/aligner.py`, `word_timing.py`, `ctc.py`): modello ONNX da 197 MB scaricato al primo uso, solo processore: un core a priorità minima
  (circa un minuto a brano), perché gira mentre si usa il programma. Parte da solo quando si salva un testo con i tempi di riga. Una riga cambia solo se riconosciuta bene (`MIN_SCORE`), un brano solo se lo è almeno 1 riga su 4
  (`MIN_GOOD`). Prima il testo si sposta sulla voce di questa registrazione, anche a pezzi (`shift.py`); se non basta prova gli altri di LRCLIB. All'avvio
  parte da solo per i brani con i soli tempi di riga (`sync_all(quiet=True)`); quelli già provati hanno `[re:Soprano]` nel file.
- **Testi senza tempi**: WhisperX, facoltativo (`tools\install_ai.py`) ed escluso dall'exe. Con i ritornelli ripetuti sbaglia: i tempi vanno controllati.
- **Microfoni** (`audio/mic_engine.py`): modo USB (WASAPI condiviso) o mixer (solo musica). Fino a 4 in `Settings.mics`; il primo apparecchio che si apre
  lavora nel flusso dell'uscita, gli altri passano da `DriftBuffer`. Se uno si scollega si prosegue con gli altri; per riaverlo si riavvia l'app.
  `mic_input_device` serve solo a convertire le impostazioni fino alla 1.2.2. Al primo avvio nessun microfono è scelto, e lo stesso cavo virtuale come
  ingresso e uscita è rifiutato (`devices.same_cable`): non togliere queste due difese. L'anti-ritorno spegne i fischi, non è un cancellatore d'eco:
  taglia subito, poi riapre se era una nota tenuta. Si prova con la stanza simulata di `tests/test_audio.py`, non con un tono fisso.
- **Vista semplice** (`Settings.simple_view`, spenta di fabbrica): stesse parti della finestra, disegnate in modo uguale in tutte le grafiche; `Console._apply_view`
  nasconde il resto. Chiesta perché quella completa confondeva: non aggiungerle altro. Un tasto nuovo nella finestra va provato in tutte e due.
- **Grafiche**: juke-box (4 colori, predefinito), Musicassette, Televideo, Manifesti, Librone; si cambiano dal vivo in Impostazioni, salvate in `theme`. Colori e
  caratteri in `theme.THEMES`, QSS proprio in `theme.EXTRA`, disegni in `ui/looks.py`. Caratteri in `fonts/` (Archivo, VT323), copiati anche dallo spec.
- **Codice brano** (`db.song_code`, colonna `code`, anche nel `meta.json`): non cambia mai, è stampato nel libretto (`ui/booklet.py`).
- **Un solo `QPainter` alla volta** su un widget: due insieme fanno chiudere l'app senza messaggi.
- **Test**: `faulthandler` è spento apposta (eccezioni interne di libmpv, innocue).
- Nel PC sotto la TV c'è una GTX 970 (CUDA 12.6); su quello di sviluppo una RTX 5070 Ti.

## Non ancora provato dal vero

Più microfoni insieme, «Parlaci dentro», la canzone che parte dalla voce, anti-ritorno, la pagina e i download da un telefono vero, CDG commerciali, accesso e download dai siti di basi, «Aggiorna downloader»
nell'exe, GTX 970 e PC senza GPU.

## Pubblicare una versione

Alzare `__version__` in `src/karaoke/__init__.py`, `installer\build.ps1`, release `vX.Y.Z` con `release\Soprano-portable.zip`.
Licenza GPL-3.0-or-later, obbligata da pedalboard. README in inglese (`README.md`) e italiano (`README.it.md`): vanno aggiornati entrambi.

## Ripartire da un clone (PC nuovo)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" PyInstaller==6.22.3
```

- `vendor\libmpv-2.dll` non è in git: pacchetto `mpv-dev-x86_64` da github.com/zhongfly/mpv-winbuild/releases (o da `dati\bin\` di una portable).
- FFmpeg (`ffmpeg`, `ffprobe`) nel PATH: `winget install Gyan.FFmpeg`. Motore AI facoltativo: `.\.venv\Scripts\python tools\install_ai.py`.
- Brani, impostazioni e la portable (`release\`) non sono in git.

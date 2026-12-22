"""Italiano e inglese. Nel codice i testi sono in italiano dentro `tr(...)`; qui c'è la loro traduzione.

`tr("Errore: {}", e)` traduce il modello e poi inserisce i valori. Un testo che manca da EN resta in italiano
(tests/test_i18n.py controlla che non ne manchi nessuno).
"""
from __future__ import annotations

LANGUAGES = {"it": "Italiano", "en": "English"}
_lang = "it"
_qt = None  # (lingua, QTranslator) dei testi di Qt


def system_language() -> str:
    from PySide6.QtCore import QLocale
    return "it" if QLocale.system().language() == QLocale.Language.Italian else "en"


def set_language(code: str) -> str:
    """Vuoto o sconosciuto = lingua di Windows (inglese se non è l'italiano)."""
    global _lang
    _lang = code if code in LANGUAGES else system_language()
    _translate_qt()
    return _lang


def _translate_qt() -> None:
    """I pulsanti standard di Qt («Annulla», «Salva»…), che da soli sono in inglese."""
    global _qt
    from pathlib import Path

    import PySide6
    from PySide6.QtCore import QCoreApplication, QTranslator
    app = QCoreApplication.instance()
    if app is None or (_qt is not None and _qt[0] == _lang):
        return
    if _qt is not None:
        app.removeTranslator(_qt[1])
    words = QTranslator()
    if words.load(f"qtbase_{_lang}.qm", str(Path(PySide6.__file__).parent / "translations")):
        app.installTranslator(words)
    _qt = (_lang, words)


def language() -> str:
    return _lang


def tr(text: str, *args) -> str:
    out = EN.get(text, text) if _lang == "en" else text
    return out.format(*args) if args else out


def retranslate(root) -> None:
    """Traduce nella lingua attuale i testi fissi dei widget già aperti (quelli con valori si aggiornano da soli)."""
    from PySide6.QtCore import QObject
    from PySide6.QtWidgets import QComboBox, QLineEdit, QTabWidget
    table = EN if _lang == "en" else {v: k for k, v in EN.items()}
    for w in [root, *root.findChildren(QObject)]:
        for get, put in (("text", "setText"), ("toolTip", "setToolTip"), ("placeholderText", "setPlaceholderText"),
                         ("windowTitle", "setWindowTitle"), ("accessibleName", "setAccessibleName"),
                         ("prefix", "setPrefix"), ("suffix", "setSuffix"), ("hint", "set_hint"),
                         ("message", "set_message")):
            if get == "text" and isinstance(w, QLineEdit):
                continue  # quello che ha scritto l'utente non si tocca
            if hasattr(w, get) and hasattr(w, put) and callable(getattr(w, get)):
                new = table.get(getattr(w, get)())
                if new is not None:
                    getattr(w, put)(new)
        if isinstance(w, QComboBox):
            for i in range(w.count()):
                w.setItemText(i, table.get(w.itemText(i), w.itemText(i)))
        elif isinstance(w, QTabWidget):
            for i in range(w.count()):
                w.setTabText(i, table.get(w.tabText(i), w.tabText(i)))


EN: dict[str, str] = {
    # barra, schede, libreria
    "Impostazioni": "Settings",
    "Play / Pausa": "Play / Pause",
    "Importa file…": "Import files…",
    "Importa cartella…": "Import folder…",
    "Cerca copertine mancanti": "Find missing covers",
    "Togli testo": "Remove lyrics",
    "Questo brano non ha un testo da togliere.": "This song has no lyrics to remove.",
    "Non riesco a togliere il testo: {}": "The lyrics can't be removed: {}",
    "{}: testo tolto. Per riaverlo: «Cerca testo…».": "{}: lyrics removed. To get them back: “Find lyrics…”.",
    "Sincronizza i testi di tutti i brani": "Sync the lyrics of every song",
    "Sincronizzo {} brani in background: puoi continuare a cantare.":
        "Syncing {} songs in the background: you can keep singing.",
    "Tutti i testi sono già sincronizzati.": "All lyrics are already synced.",
    "Preferito sì/no": "Favorite on/off",
    "Modifica dati…": "Edit details…",
    "Cerca testo…": "Find lyrics…",
    "Sincronizza testo…": "Sync lyrics…",
    "Editor tempi…": "Timing editor…",
    "Cambia copertina…": "Change cover…",
    "Rimuovi dalla libreria": "Remove from library",
    "Doppio clic: in coda  ·  clic destro: altre azioni  ·  trascina qui i file":
        "Double click: add to queue  ·  right click: more  ·  drop files here",
    "In coda": "Queue",
    "Gli ospiti scelgono i brani dal telefono (QR)": "Guests pick songs from their phone (QR code)",
    "Togli": "Remove",
    "Svuota": "Clear",
    "Sposta su": "Move up",
    "Sposta giù": "Move down",
    "Tocca a": "Get ready",
    "Il prossimo": "Up next",
    "Scegli un brano e mettilo in coda": "Pick a song and add it to the queue",
    "In coda: {}": "Added to queue: {}",
    "Scegli prima un brano nella libreria (un clic sul brano)": "Pick a song in the library first (one click)",
    "Niente da suonare: scegli un brano e mettilo in coda": "Nothing to play: pick a song and add it to the queue",
    "File mancante: {}": "Missing file: {}",
    "File mancante.": "Missing file.",
    "{}: il file è rovinato, non si può suonare.": "{}: the file is damaged and can't be played.",
    "Scegli un brano": "Choose a song",
    "Brano": "Song",
    "Formato non supportato o file mancante.": "Unsupported format or missing file.",
    "Brani karaoke ({});;Tutti i file (*)": "Karaoke songs ({});;All files (*)",
    "Brani e archivi ({})": "Songs and archives ({})",
    "Immagini ({})": "Images ({})",
    "Errore: {}": "Error: {}",
    # modifica e rimozione
    "Modifica brano": "Edit song",
    "Titolo": "Title",
    "Artista": "Artist",
    "Genere": "Genre",
    "Lingua": "Language",
    "Annulla": "Cancel",
    "Modifica": "Edit",
    "Titolo vuoto, oppure esiste già un brano uguale.": "Empty title, or the same song is already there.",
    "Rimuovi": "Remove song",
    "Tolgo «{}» dalla libreria e cancello la sua copia?\nIl file originale da cui l'hai importato non viene toccato.":
        "Remove “{}” from the library and delete its copy?\nThe original file you imported is not touched.",
    "Seleziona un brano della libreria.": "Select a song in the library.",
    # impostazioni
    "Aspetto": "Look",
    "Volume microfoni": "Volume of all microphones",
    "Muto": "Mute",
    "Volume musica": "Song volume",
    "Muto microfoni": "Mute microphones",
    " semitoni": " semitones",
    "Grafica": "Design",
    "Juke-box rosso": "Red jukebox",
    "Juke-box verde": "Green jukebox",
    "Juke-box blu": "Blue jukebox",
    "Juke-box nero": "Black jukebox",
    "Musicassette": "Cassette tapes",
    "Televideo": "Teletext",
    "Manifesti": "Posters",
    "Librone": "Songbook",
    "BRANI IN LIBRERIA": "SONGS IN THE LIBRARY",
    "In onda": "On air",
    "Stasera canta": "Singing tonight",
    "Dopo, sul lato B": "Next, on side B",
    "E dopo": "And then",
    "Scegli immagine…": "Choose image…",
    "Trasparenza: a sinistra l'immagine quasi non si vede, a destra si vede tutta":
        "Opacity: the image is faint on the left and fully visible on the right",
    "Sfondo del programma": "App background",
    "Visibilità dello sfondo": "Background visibility",
    "Testo della canzone": "Song lyrics",
    "Come nel testo": "As written",
    "TUTTO MAIUSCOLO": "ALL UPPERCASE",
    "tutto minuscolo": "all lowercase",
    "Duetto: alterna due colori riga per riga (se il testo non ha M:/F:/D:)":
        "Duet: alternate two colors line by line (if the lyrics have no M:/F:/D:)",
    "Microfono USB nel PC": "USB microphone in this PC",
    "Mixer (al PC va solo la musica)": "Mixer (this PC only plays the music)",
    "Modo": "Mode",
    "Uscita musica": "Music output",
    "Microfono 1": "Microphone 1",
    "Microfono 2": "Microphone 2",
    "Microfono 3": "Microphone 3",
    "Microfono 4": "Microphone 4",
    "Nessuno": "None",
    "Uscita microfoni": "Microphone output",
    "Predefinito": "Default",
    "Audio microfono non disponibile: {}": "Microphone audio not available: {}",
    "Immagine non trovata: {}": "Image not found: {}",
    "Immagine per la finestra karaoke": "Image for the karaoke window",
    "Scegli lo sfondo": "Choose the background",
    "Microfoni attivi: {}": "Microphones on: {}",
    "Microfoni non collegati: {}. Ricollegali e riavvia Soprano.":
        "Microphones not connected: {}. Plug them in and restart Soprano.",
    "Microfono non avviato: {}": "Microphone not started: {}",
    "Microfono spento": "Microphone off",
    "{}: è lo stesso cavo virtuale dell'uscita microfoni, farebbe un fischio fortissimo. Resta spento.":
        "{}: this is the same virtual cable as the microphone output, it would howl very loudly. It stays off.",
    "Uscita scelta (non collegata)": "Chosen output (not connected)",
    "Automatico (il secondo schermo)": "Automatic (the second screen)",
    "Schermo scelto (non collegato)": "Chosen screen (not connected)",
    "L'uscita della musica scelta non è collegata: uso quella predefinita.":
        "The chosen music output is not connected: using the default one.",
    "Le impostazioni erano rovinate: si riparte da quelle iniziali. Quelle di prima sono in {}":
        "The settings were damaged: starting again from the initial ones. The old ones are in {}",
    "Modo mixer: solo musica": "Mixer mode: music only",
    "Prova audio non riuscita: {}": "Sound test failed: {}",
    "Musica": "Music",
    "da 1 a {} ingressi": "1 to {} inputs",
    # importazione
    "Nessuna importazione in corso": "No import in progress",
    "Annulla importazione": "Cancel import",
    "Importa brani": "Import songs",
    "Importa cartella": "Import folder",
    "C'è già un'importazione in corso": "An import is already in progress",
    "Importazione…": "Importing…",
    "Importazione {}/{}: {}": "Importing {}/{}: {}",
    "già presente: {}": "already there: {}",
    "{} importati": "{} imported",
    "{} testi aggiunti": "{} lyrics added",
    "{} già presenti": "{} already there",
    "{} ignorati": "{} skipped",
    "{} errori": "{} errors",
    "ZIP troppo grande": "ZIP too large",
    "ZIP protetto da password": "ZIP protected by a password",
    "{}: non trovato": "{}: not found",
    # copertine
    "Tutti i brani hanno già la copertina.": "Every song already has a cover.",
    "Cerca testi mancanti": "Find missing lyrics",
    "Cerco {} testi…": "Looking for {} lyrics…",
    "Tutti i brani hanno già il testo.": "Every song already has its lyrics.",
    "Testi: {} trovati, {} non trovati.": "Lyrics: {} found, {} not found.",
    "Cerco {} copertine…": "Looking for {} covers…",
    "Non riesco a usare questa immagine.": "This image can't be used.",
    "Ricerca interrotta: nessuna connessione o servizio occupato, riprova più tardi.":
        "Search stopped: no connection or the service is busy, try again later.",
    "Copertine: {} trovate, {} non trovate.": "Covers: {} found, {} not found.",
    "Nessuna connessione, o servizi occupati: riprova più tardi.": "No connection, or the services are busy: try again later.",
    "Cambia copertina": "Change cover",
    "Cerca": "Search",
    "Usa questa": "Use this one",
    "Da file…": "From file…",
    "Togli copertina": "Remove cover",
    "Cerco…": "Searching…",
    "Niente trovato: prova a cambiare le parole.": "Nothing found: try different words.",
    "Scarico la copertina…": "Downloading the cover…",
    "Non sono riuscito a scaricarla.": "The download failed.",
    "Copertina": "Cover",
    # testi
    "Sincronizza testo": "Sync lyrics",
    "Lavoro avviato in background: puoi continuare a cantare.": "Working in the background: you can keep singing.",
    "Questo brano non ha un testo con i tempi: usa «Cerca testo…» o «Sincronizza testo…».":
        "This song has no timed lyrics: use “Find lyrics…” or “Sync lyrics…”.",
    "Non riesco a salvare il testo: {}": "The lyrics can't be saved: {}",
    "Testo salvato ({}).": "Lyrics saved ({}).",
    "Salvato solo il testo senza tempi ({}): serve la sincronizzazione per usarlo.":
        "Saved the lyrics without timing ({}): they need syncing before use.",
    "Cerca testo (LRCLIB)": "Find lyrics (LRCLIB)",
    "Durata": "Length",
    "Tempi": "Timing",
    "Usa questo testo": "Use these lyrics",
    "sì": "yes",
    "no (solo testo)": "no (text only)",
    "Nessun testo trovato: prova a cambiare le parole, oppure importa a mano un file .lrc.":
        "No lyrics found: try different words, or import an .lrc file yourself.",
    "LRCLIB ha risposto con errore {}.": "LRCLIB answered with error {}.",
    "Nessuna connessione a internet (o LRCLIB non risponde).": "No internet connection (or LRCLIB is not answering).",
    "Risposta di LRCLIB non leggibile.": "LRCLIB's answer can't be read.",
    "Errore inatteso: {}": "Unexpected error: {}",
    "Brano non trovato.": "Song not found.",
    "ripristinato il testo originale con i tempi (non serve altro)": "original timed lyrics restored (nothing else to do)",
    "il testo è stato cambiato nel frattempo, lo lascio com'è": "the lyrics were changed in the meantime, left as they are",
    "Scarico il modello per i tempi delle parole: {}% (solo la prima volta)":
        "Downloading the word timing model: {}% (only the first time)",
    "Manca il testo: usa prima «Cerca testo…».": "No lyrics: use “Find lyrics…” first.",
    "Il testo è vuoto.": "The lyrics are empty.",
    "Sincronizzo il testo parola per parola…": "Syncing the lyrics word by word…",
    "Sincronizzazione: {}": "Syncing: {}",
    "Non sono riuscito ad allineare il testo: controlla che sia quello giusto.":
        "The lyrics couldn't be matched to the song: check that they are the right ones.",
    "testo sincronizzato": "lyrics synced",
    "Memoria della scheda video esaurita.": "The graphics card ran out of memory.",
    "Impossibile scaricare il modello (nessuna connessione?).": "The model can't be downloaded (no connection?).",
    "Sincronizzazione non riuscita: {}": "Sync failed: {}",
    "Il motore AI non è installato su questo PC (mancano: {}). Esegui:  .\\.venv\\Scripts\\python tools\\install_ai.py":
        "The AI engine is not installed on this PC (missing: {}). Run:  .\\.venv\\Scripts\\python tools\\install_ai.py",
    # editor dei tempi
    "Editor dei tempi — {}": "Timing editor — {}",
    "Editor dei tempi — {} (salvato)": "Timing editor — {} (saved)",
    "Riproduci, poi premi «Segna adesso» quando la riga selezionata inizia: passa alla successiva. "
    "Doppio clic sul testo per correggerlo.":
        "Play, then press “Mark now” when the selected line starts: it moves on to the next one. "
        "Double click the text to correct it.",
    "Inizio (s)": "Start (s)",
    "Testo": "Text",
    "Ascolta la riga": "Play the line",
    "Segna adesso": "Mark now",
    "Sposta tutto": "Shift everything",
    "Sposta da questa riga in poi": "Shift from this line on",
    "Elimina riga": "Delete line",
    "Sposta di": "Shift by",
    "Salva": "Save",
    "Chiudi": "Close",
    "Editor dei tempi": "Timing editor",
    "Salvare le modifiche?": "Save the changes?",
    "Svuoto la coda? Brani in attesa: {}": "Empty the queue? Songs waiting: {}",
    "Il brano in corso si ferma. Apro lo stesso l'editor?": "The song that is playing will stop. Open the editor anyway?",
    # trova online
    "in coda": "queued",
    "in corso": "downloading",
    "non scaricato": "not downloaded",
    "pronto": "ready",
    "errore": "error",
    "in pausa": "paused",
    "interrotto: riprova": "interrupted: try again",
    "titolo vuoto": "empty title",
    "già in libreria": "already in the library",
    "già nella lista": "already in the list",
    "Scarica solo ciò che hai il diritto di avere: i termini di YouTube vietano i download non autorizzati. "
    "Per le basi dei siti karaoke accedi e paga tu sul sito.":
        "Only download what you have the right to: YouTube's terms forbid unauthorized downloads. "
        "For backing tracks from karaoke sites, sign in and pay on the site yourself.",
    "Aggiungi sito": "Add site",
    "Nome": "Name",
    "Indirizzo del sito": "Site address",
    "Indirizzo di ricerca (con {titolo})": "Search address (with {titolo})",
    "Scarica solo audio (MP3)": "Download audio only (MP3)",
    "Scarica video (MP4)": "Download video (MP4)",
    "Scarica": "Download",
    "Scarica {}: {}": "Download {}: {}",
    "Riprova": "Retry",
    "Mostra:": "Show:",
    "Versione karaoke": "Karaoke version",
    "Originale": "Original",
    "In scaricamento": "Downloads",
    "Nessun brano in scaricamento.": "No downloads.",
    "Cerca sul sito": "Search the site",
    "Aggiungi sito…": "Add site…",
    "Aggiorna downloader": "Update downloader",
    "Siti karaoke:": "Karaoke sites:",
    "Il link non sembra di YouTube. Per gli altri siti usa «Cerca sul sito».":
        "This doesn't look like a YouTube link. For other sites use “Search the site”.",
    "Ricerca non riuscita.": "Search failed.",
    "Nessun risultato.": "No results.",
    "Non scaricato: {}.": "Not downloaded: {}.",
    "In coda: scarico un brano alla volta.": "Queued: songs download one at a time.",
    "{}: testo non trovato. Clic destro sul brano, «Cerca testo…».":
        "{}: no lyrics found. Right click the song, “Find lyrics…”.",
    "{}: testo trovato.": "{}: lyrics found.",
    "{}: testo senza tempi, serve «Sincronizza testo…».": "{}: lyrics without timing, use “Sync lyrics…”.",
    "Browser interno non disponibile: {}": "Built-in browser not available: {}",
    "Aggiorno il downloader…": "Updating the downloader…",
    "Downloader aggiornato (yt-dlp {}): vale dalla prossima apertura di Soprano.":
        "Downloader updated (yt-dlp {}): it will be used the next time you open Soprano.",
    "Il downloader è già l'ultimo (yt-dlp {}).": "The downloader is already the latest (yt-dlp {}).",
    "Per il downloader nuovo serve una versione più recente di Soprano.": "The new downloader needs a newer version of Soprano.",
    "Nessuna connessione a internet (o il sito non risponde).": "No internet connection (or the site is not answering).",
    "Il video non è più disponibile.": "The video is no longer available.",
    "Il video richiede l'accesso per l'età: non si può scaricare.": "The video is age-restricted: it can't be downloaded.",
    "YouTube chiede un controllo: riprova più tardi.": "YouTube asks for a check: try again later.",
    "Il video è bloccato (diritti o paese).": "The video is blocked (copyright or country).",
    "FFmpeg non trovato: serve per unire audio e video.": "FFmpeg not found: it is needed to join audio and video.",
    "Motore JavaScript (Deno) mancante o downloader da aggiornare: usa «Aggiorna downloader».":
        "JavaScript engine (Deno) missing or downloader out of date: use “Update downloader”.",
    "Indirizzo non supportato.": "Unsupported address.",
    "Il sito ha rifiutato la richiesta: riprova più tardi, o usa «Aggiorna downloader».":
        "The site refused the request: try again later, or use “Update downloader”.",
    "Spazio su disco esaurito.": "The disk is full.",
    "Download non riuscito: {}": "Download failed: {}",
    ", ancora {} s": ", {} s left",
    "Download terminato ma il file non c'è.": "The download ended but the file is missing.",
    "Aggiornamento non riuscito: {}": "Update failed: {}",
    "Scarico: {}": "Downloading: {}",
    "importo in libreria…": "adding to the library…",
    "Pronto: {}": "Ready: {}",
    "Già in libreria: {}": "Already in the library: {}",
    "file non importabile": "the file can't be imported",
    "Annullato: {}": "Canceled: {}",
    "In pausa: {}": "Paused: {}",
    "Errore: {}: {}": "Error: {}: {}",
    "Manca il nome.": "The name is missing.",
    "L'indirizzo del sito": "The site address",
    "L'indirizzo di ricerca": "The search address",
    "{} deve iniziare con https:// (o http://).": "{} must start with https:// (or http://).",
    "L'indirizzo di ricerca deve contenere {titolo}.": "The search address must contain {titolo}.",
    "{} — accedi e scarica qui": "{} — sign in and download here",
    "Indietro": "Back",
    "Sito": "Site",
    "Accedi e paga sul sito se serve. Qui non viene salvata nessuna password. "
    "Dai pulsanti di download del sito i file vanno in libreria da soli.":
        "Sign in and pay on the site if needed. No password is saved here. "
        "Files from the site's download buttons go straight into the library.",
    "Rifiutato «{}»: non è un formato supportato (solo video, audio, LRC, CDG, ZIP).":
        "Refused “{}”: unsupported format (only video, audio, LRC, CDG, ZIP).",
    "Scarico «{}»…": "Downloading “{}”…",
    "Download di «{}» non riuscito.": "Download of “{}” failed.",
    "Importo «{}»…": "Importing “{}”…",
    "«{}» tenuto da parte: entra in libreria quando scarichi qui il suo brano.":
        "“{}” set aside: it goes into the library when you download its song here.",
    # finestra karaoke
    "Scegli un brano dalla console": "Choose a song to start",
    "File non supportato o mancante:\n{}": "Unsupported or missing file:\n{}",
    "Testo non trovato (manca il file .lrc)": "No lyrics (the .lrc file is missing)",
    # serata
    "Poi": "Then",
    # cellulare
    "Coda da cellulare": "Phone queue",
    "Non riesco ad accendere il servizio: {}": "The service can't start: {}",
    "Spegni": "Turn off",
    "Accendi": "Turn on",
    "Spento. Quando lo accendi, gli ospiti sul tuo Wi-Fi potranno mettere brani in coda dal telefono. "
    "Windows può chiedere di consentire la rete: scegli «reti private».":
        "Off. When you turn it on, guests on your Wi-Fi can add songs from their phone. "
        "Windows may ask to allow the network: choose “private networks”.",
    "Codice non valido: rileggi il QR.": "Invalid code: scan the QR again.",
    "Non trovato": "Not found",
    "Richiesta non valida": "Invalid request",
    "Piano, un brano alla volta!": "Easy, one song at a time!",
    "La coda è piena.": "The queue is full.",
    "Nessun brano trovato": "No songs found",
    "Ce ne sono altri: scrivi cosa cerchi": "There are more: type what you are looking for",
    "Brano non trovato": "Song not found",
    "Dal cellulare: {} ha messo in coda {}": "From a phone: {} added {}",
    "Nessuna porta libera ({})": "No free port ({})",
    "Il tuo nome": "Your name",
    "Cerca un brano o un artista…": "Search for a song or an artist…",
    "In coda adesso": "In the queue now",
    "Canta": "Sing",
    # vista semplice
    "Finestra principale": "Main window",
    "Completa": "Full",
    "Semplice": "Simple",
    "Metti in coda": "Add to queue",
    "Prossima canzone": "Next song",
    "Scegli dal telefono": "Choose from a phone",
    "In coda {}": "In the queue: {}",
    "Nessuna canzone in coda": "No songs in the queue",
    "Togli dalla TV": "Hide from TV",
    "Mostra in TV": "Show on TV",
    "Canta {}": "{} is singing",
    "Tra poco": "Coming up",
    "La prossima": "Next up",
    "e premi Canta": "and press Sing",
    "Cerca una canzone": "Search for a song",
    "Non trovi una canzone? Scrivi il titolo in alto: si può cercare su YouTube.":
        "Can't find a song? Type its title above: you can search YouTube.",
    "Scrivi prima il tuo nome": "Type your name first",
    "Aggiunto in coda!": "Added to the queue!",
    "Errore": "Error",
    # avvio e aggiornamento
    "Preparo Soprano: scarico i programmi per video e musica ({} MB). Succede solo la prima volta.":
        "Getting Soprano ready: downloading the video and music programs ({} MB). This only happens once.",
    "Esci": "Quit",
    "Non riesco ad aprire la cartella dei brani:\n{}\n\n{}": "The songs folder can't be opened:\n{}\n\n{}",
    "Se è su un disco esterno o di rete, collegalo e premi «Riprova».":
        "If it is on an external or network drive, connect it and press “Retry”.",
    "Scegli un'altra cartella…": "Choose another folder…",
    "Cartella dei brani": "Songs folder",
    "Cambia cartella dei brani…": "Change the songs folder…",
    "Cartella nuova dalla prossima apertura di Soprano. I brani di adesso restano in {}":
        "New folder from the next time you open Soprano. The current songs stay in {}",
    "L'elenco dei brani era rovinato: l'ho rifatto dalle cartelle ({} brani). Quello di prima è in {}":
        "The list of songs was damaged: it was rebuilt from the folders ({} songs). The old one is in {}",
    "Il file scaricato non è quello atteso: riprova.": "The downloaded file is not the expected one: try again.",
    "Scarico la versione {}: {}%": "Downloading version {}: {}%",
    "Aggiorna alla versione {}": "Update to version {}",
    "La nuova versione di Soprano è pronta. Riavvio adesso?": "The new version of Soprano is ready. Restart now?",
    "Riavvia adesso": "Restart now",
    "Più tardi": "Later",
    "elaborazione…": "processing…",
    "{}: testo trovato, ma di una versione di durata diversa. Se non va a tempo scegline un altro con «Cerca testo…».":
        "{}: lyrics found, but for a version of a different length. If they are out of time pick others with “Find lyrics…”.",
    "Il tuo brano dura {}:{:02d}: scegli un testo con la stessa durata.":
        "Your song is {}:{:02d} long: pick lyrics with the same length.",
    "libmpv non trovata. Copia libmpv-2.dll nella cartella 'vendor' del progetto.":
        "libmpv not found. Copy libmpv-2.dll into the project's 'vendor' folder.",
    # console
    "Titolo, artista, codice o link di YouTube": "Title, artist, code or YouTube link",
    "Tutte {}": "All {}",
    "Preferite {}": "Favorites {}",
    "Nuove {}": "New {}",
    "In arrivo {}": "On the way {}",
    "Aggiungi brani": "Add songs",
    "Cerca su YouTube e sui siti…": "Search YouTube and karaoke sites…",
    "Suona un file senza aggiungerlo…": "Play a file without adding it…",
    "Libretto da stampare…": "Songbook to print…",
    "Libretto Soprano.pdf": "Soprano songbook.pdf",
    "Non riesco a scrivere il libretto: {}": "Can't write the songbook: {}",
    "Libretto salvato: {}": "Songbook saved: {}",
    "Scegli la canzone e di' il codice a chi sta al computer": "Pick a song and tell the code to whoever is at the computer",
    "il file è aperto in un altro programma, o la cartella non si può scrivere":
        "the file is open in another program, or the folder can't be written to",
    "Senza artista": "No artist",
    "Altre canzoni di questo artista…": "More songs by this artist…",
    "un'altra di {}?": "another one by {}?",
    "senza parole": "no lyrics",
    "Qui ci saranno i tuoi brani.\nScrivi un titolo in alto e premi Invio, o trascina qui i file.":
        "Your songs will be here.\nType a title above and press Enter, or drop files here.",
    "Libreria": "Library",
    "Schermo della TV": "TV screen",
    "Sfondo della TV": "TV background",
    "Nessuna immagine": "No picture",
    "mancano {}": "{} left",
    "Posizione nel brano": "Position in the song",
    "Pausa": "Pause",
    "Microfoni": "Microphones",
    "TV accesa": "TV on",
    "TV spenta": "TV off",
    "Microfono libero": "Free microphone",
    "Chi canta?": "Who sings?",
    "L'uscita della musica non risponde: controllala nel Mixer.": "The music output is not answering: check it in the Mixer.",
    "Per cantare al microfono sceglilo nel Mixer.": "To sing with a microphone, choose it in the Mixer.",
    # coda e chi canta
    "Ha il microfono": "Has the microphone",
    "Passa il microfono": "Pass the microphone",
    "Ferma la canzone e chiama il prossimo": "Stop the song and call the next singer",
    "Mostra il QR in TV": "Show the QR on TV",
    "Abbassa il tono": "Lower the key",
    "Alza il tono": "Raise the key",
    "tono {}": "key {}",
    "Togli dalla coda": "Remove from the queue",
    "Pausa dopo questa canzone": "Pause after this song",
    "Svuota la coda…": "Clear the queue…",
    "{}, chi la canta?": "{}, who sings it?",
    "Non c'è?": "Not there?",
    "Cerca «{}» su YouTube": "Search “{}” on YouTube",
    "Nome di chi canta": "Singer's name",
    "Nome di chi canta, poi Invio": "Singer's name, then Enter",
    "Un altro nome": "Another name",
    "Torna ai brani": "Back to the songs",
    "Online": "Online",
    "Scrivi un titolo in alto e premi Invio: qui scegli la versione da scaricare.":
        "Type a title above and press Enter: here you pick the version to download.",
    "Dal cellulare: {} ha chiesto {}": "From a phone: {} asked for {}",
    # mixer
    "Mixer": "Mixer",
    "Microfoni, musica, eco, tono e ritardo del testo": "Microphones, music, echo, key and lyrics delay",
    "Ingresso: {}": "Input: {}",
    "libero": "free",
    "Riaccendi": "Unmute",
    "Parlaci dentro": "Talk into it",
    "Ti ascolto…": "Listening…",
    "Trovato: {}": "Found: {}",
    "Ascolta tutti gli ingressi per qualche secondo e sceglie quello in cui stai parlando":
        "Listens to every input for a few seconds and picks the one you are talking into",
    "Non ci sono altri microfoni collegati.": "No other microphone is connected.",
    "Non ho sentito nessuno: riprova più vicino al microfono, o sceglilo dall'elenco.":
        "I heard nobody: try again closer to the microphone, or pick it from the list.",
    "Eco": "Echo",
    "Rumori": "Noise",
    "spento": "off",
    "poco": "a little",
    "medio": "medium",
    "tanto": "a lot",
    "lasciati": "left in",
    "tagliati poco": "cut a little",
    "tagliati": "cut",
    "tagliati molto": "cut a lot",
    "Ferma i fischi dalle casse": "Stop whistles from the speakers",
    "Prova le casse": "Test the speakers",
    "Suona una nota breve nell'uscita dei microfoni": "Plays a short note on the microphone output",
    "Tono della canzone": "Song key",
    "Velocità": "Speed",
    "Ritardo del testo": "Lyrics delay",
    "Vale per tutte le canzoni: serve se la TV mostra l'immagine in ritardo (+ = testo più tardi)":
        "For every song: useful when the TV shows the picture late (+ = lyrics later)",
    # TV
    "Testo tolto": "Lyrics removed",
    "Applausi per {}": "A round of applause for {}",
    "Applausi": "Applause",
    "Intro": "Intro",
    "Assolo": "Solo",
    "{} secondi": "{} seconds",
    "Adesso": "Now",
    "Poi {}": "Then {}",
    "Poi {}, {}": "Then {}, {}",
    "Parte appena canti nel microfono.": "It starts as soon as you sing into the microphone.",
    "Da sola, fra {} secondi.": "By itself, in {} seconds.",
    "Il microfono": "The microphone",
    "è libero": "is free",
    "Inquadra, scegli, canta": "Scan, choose, sing",
    "Per cominciare": "To get started",
    # tempi del testo
    "la voce non si distingue abbastanza dalla musica, il testo resta com'era":
        "the voice can't be told apart from the music well enough, the lyrics stay as they were",
    "testo a tempo con la voce, {} righe su {} parola per parola": "lyrics in time with the voice, {} lines out of {} word by word",
    # cellulare: turno e download
    "Scegli una canzone": "Pick a song",
    "Scegline un'altra": "Choose another one",
    "Guarda la coda ({})": "See the queue ({})",
    "canta {}": "is singing {}",
    "{}, tu": "{}, you",
    "{}, canta!": "{}, sing!",
    "{}, tocca a te!": "{}, it's your turn!",
    "{}, sei il prossimo": "{}, you're next",
    "{}, tocca a te fra una canzone": "{}, your turn after one song",
    "{}, tocca a te fra {} canzoni": "{}, your turn after {} songs",
    "circa {} minuti": "about {} minutes",
    "Nessuno in coda: tocca a te!": "Nobody in the queue: your turn!",
    "Dopo non c'è nessuno: tocca a te!": "Nobody after that: your turn!",
    "Scegli la versione: il PC la scarica e ti mette in coda. Solo canzoni che hai il diritto di scaricare.":
        "Pick the version: the PC downloads it and puts you in the queue. Only songs you have the right to download.",
    "Scaricala sul PC": "Download it on the PC",
    "Le parole le cerca il PC.": "The PC looks for the lyrics.",
    "Il PC la scarica, poi sei in coda": "The PC downloads it, then you're in the queue",
    "aspetta il suo turno": "waiting for its turn",
    "il PC la scarica: {}%": "the PC is downloading it: {}%",
    "cerco le parole…": "looking for the lyrics…",
    "fermata": "stopped",
    "Non la voglio più": "I don't want it any more",
    "Sto già cercando per qualcun altro: riprova fra poco.": "Already searching for someone else: try again in a moment.",
    "Servono il titolo e il tuo nome.": "The title and your name are needed.",
    "Ricerca scaduta: cercala di nuovo.": "That search has expired: search again.",
    "Ce ne sono già altre in arrivo: aspetta che finiscano.": "Others are already on the way: wait for them to finish.",
    "Gli ospiti inquadrano il QR (stesso Wi-Fi di questo PC), scrivono il nome e scelgono il brano. Se non c'è, possono farlo scaricare a questo PC da YouTube. Non possono cancellare né far partire niente.":
        "Guests scan the QR (same Wi-Fi as this PC), type their name and pick a song. If it isn't there, they can have this PC download it from YouTube. They can't delete or start anything.",
}

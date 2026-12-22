# Storia dello sviluppo

Copia integrale delle note di `CLAUDE.md` fino alla 1.3.0 (16 dicembre 2026). Serve per ritrovare il perché di una scelta:
non è aggiornata e in più punti descrive cose poi tolte. Vale `CLAUDE.md`. Le note nuove di cronaca si aggiungono in fondo.

---

# Soprano (Windows, Python + PySide6)

Fino alla 1.0.0 si chiamava «Karaoke in famiglia». Il pacchetto Python si chiama ancora `karaoke`.

Specifica completa: `docs/progetto-karaoke.md`. Si lavora una fase alla volta; ogni fase deve funzionare prima della successiva.

## Comandi

```powershell
.\.venv\Scripts\python -m karaoke [file]      # avvio
.\.venv\Scripts\python -m pytest              # test
.\.venv\Scripts\python tools\make_samples.py  # brani di prova in samples\ (serve FFmpeg)
```

## Stato del lavoro

**Fase 1 — completata** (11 dicembre 2026): console, finestra karaoke, MP4/MKV/WEBM e audio+LRC con testo a tempo,
microfono (modo USB e modo mixer), ritardo testo per PC. `vendor\libmpv-2.dll` presente
(build zhongfly/mpv-winbuild 2026-12-11, x86_64, non in git). Verificata a mano dall'utente.

**Fase 2 — completata e provata a mano dall'utente** (aggiungi in coda e play funzionano; corretti bug di coda e Play).
Prova automatica con mpv vero (uscita nulla): import dei campioni, coda di 3 brani (LRC, CDG, CDG da ZIP) in sequenza.

Fatto nella fase 2:
- `library/db.py`: `Library` (SQLite in `<libreria>/karaoke.db`, file in `<libreria>/songs/<Artista - Titolo>/`,
  percorsi relativi = libreria portatile). Ricerca, filtri (artista, genere, lingua, preferiti), modifica, rimozione
  (cancella solo cartelle dentro la libreria), `rescan()` che ricostruisce l'indice da `meta.json` (all'avvio dell'app).
  Coda nella stessa base dati: aggiungi, togli, svuota, sposta, riordina, `queue_pop`; ogni voce ha cantante e `tone`.
- `importer/importer.py`: importa file, cartelle (ricorsivo) e ZIP **copiando** (originali intatti), in un thread.
  Abbina `.lrc`/`.cdg` allo stesso nome. Doppioni = stesso artista+titolo normalizzati (segnalati, non copiati).
  ZIP: solo file multimediali/LRC/CDG, niente percorsi con `..`, assoluti o unità; limiti 4 GB / 2000 file.
  Mai eseguibili. Nomi `Artista - Titolo` (anche `01 - ` iniziale); altrimenti titolo = nome file.
  TXT UltraStar, ASS, KAR/MID vengono ignorati (fasi future).
- `player/cdg.py`: decoder CD+G (palette, preset, bordo, tile normale/XOR, scroll). `ui/cdg_view.py` lo mostra a
  proporzioni corrette. Un `.mp3/.wav/...` con `.cdg` accanto è di tipo CDG (`lyrics/media.py`).
- Console: ricerca, filtri, lista libreria (doppio clic = in coda), importa file/cartella o trascina sulla finestra,
  coda riordinabile (trascinando o con Su/Giù), cantante per brano, «Salta / Avanti», avanzamento automatico a fine
  brano, cartello con cantante e titolo tra un brano e l'altro (3 s). Il canto parte con «Salta / Avanti».
- Impostazioni: `library_dir` (vuoto = `~/Karaoke`).

**Fase 3 — completata nel codice, 84 test passano** (11 dicembre 2026; non ancora provata a mano).
- Scheda «Da scaricare» (`ui/downloads_tab.py`): aggiungi titolo/artista/link, importa CSV/TXT (anche export Exportify di Spotify),
  lista di Natale iniziale modificabile, doppioni segnalati (già in lista / già in libreria), «Cerca su YouTube» con scelta
  (nome, durata, canale), «Scarica selezionati», Pausa/Riprendi, Annulla, Riprova, «Aggiorna downloader» (pip -U yt-dlp).
  Stati: da scaricare / in coda / in corso / pronto / errore. Un link YouTube incollato nella ricerca + Invio va in lista.
- `downloads/ytdlp_backend.py` (yt-dlp 2026.12.6 + FFmpeg + Deno 2.9.9 via pip, errori tradotti in italiano),
  `jobs/download_manager.py` (un brano alla volta, thread, mai bloccante, errori non fermano la coda; all'avvio le voci
  interrotte tornano «da scaricare»), tabella `wishlist` in `karaoke.db`.
- `sites/sites.py` + `ui/site_browser.py`: Karaoke Version e SongService predefiniti, «Aggiungi sito» (nome, indirizzo,
  ricerca con `{titolo}`; salvati in config). Browser interno Qt WebEngine **senza profilo su disco** (nessuna password o
  cookie salvati; si accede e si paga sul sito). I download del sito entrano in libreria solo se video/audio/LRC/CDG/ZIP; il resto è rifiutato.
- Verificato: ricerca YouTube reale (yt-dlp+Deno). NON provati: download reale da YouTube, browser interno sui siti veri
  (login/pagamento/pulsante download), «Aggiorna downloader». Gli indirizzi di ricerca dei siti sono stati letti dai loro moduli
  il 11/12/2026 e possono cambiare (si correggono con «Aggiungi sito»); Karaoke Version mostra una verifica anti-bot a curl.

**Fase 4 — completata nel codice, 92 test passano** (11 dicembre 2026; provata a mano dall'utente).
- «Cerca testo…» (LRCLIB, `lyrics/lrclib.py`, `ui/lyrics_dialog.py`): salva `.lrc` se ha i tempi, altrimenti `.txt`.
  Un `.lrc` di LRCLIB con i tempi è già pronto: la riga si riempie a parole in modo uniforme.
- «Sincronizza testo…» (`jobs/processing.py`, in background): solo per testi SENZA tempi (`.txt`): WhisperX (`lyrics/whisper_backend.py`)
  sente le parole sul brano intero e `lyrics/align.py` le abbina al testo -> `.lrc` a parole. Se esiste un `.lrc.orig` (residuo del vecchio
  flusso) lo ripristina. Motore AI facoltativo: `tools\install_ai.py` (sceglie PyTorch 2.8 cu128 / cu126 / CPU in `separation/hardware.py`).
- **RIMOSSA la separazione base/voce** (audio-separator): la base risultava rovinata (decisione dell'utente, 11/12/2026, per alleggerire l'app).
  Non reintrodurla senza chiedere. Alternative discusse e NON fatte: servizio online a pagamento con chiave API; abbassare solo la voce
  (richiederebbe comunque gli stem separati). Il brano DArkSide dell'utente è stato riportato all'originale.
- Causa del testo che «non andava avanti»: l'abbinamento WhisperX su brani interi con ritornelli ripetuti ammassava le righe finali in pochi
  secondi. Con i tempi di LRCLIB non succede; per i testi senza tempi i tempi vanno controllati (editor dei tempi: fase 5).
- Finestra karaoke: **due righe a schermo** (pagina 2k, 2k+1); restano finché finiscono entrambe e poi cambiano insieme (`CursorState.top/bottom`).

**Fase 4 — completata nel codice, 92 test passano** (11 dicembre 2026; non ancora provata a mano nell'interfaccia).
- «Cerca testo…» (LRCLIB, `lyrics/lrclib.py`, `ui/lyrics_dialog.py`): salva `.lrc` se ha i tempi, altrimenti `.txt`.
- «Prepara karaoke…» (`jobs/processing.py`, un lavoro alla volta in background): voce e/o testo.
  Voce: `separation/separator.py` (audio-separator, modello Roformer, FLAC); l'originale va in `originale/`, la base prende il suo
  posto (`Library.set_media`), la voce guida in `voce/`. Solo brani audio (video/CDG sono già karaoke).
  Testo: `lyrics/whisper_backend.py` (WhisperX, tempi per parola sulla voce) + `lyrics/align.py` (abbina il testo noto alle parole
  sentite con difflib, interpola i buchi) -> `.lrc` a parole; il vecchio `.lrc` resta come `.lrc.orig`.
- Hardware (`separation/hardware.py`, `tools/install_ai.py`): sceglie PyTorch 2.8 cu128 (NVIDIA recente, driver >= 570), cu126
  (NVIDIA vecchia come la GTX 970, o driver vecchio) o CPU. Il motore AI è facoltativo (`pip install -e ".[ai]"` non basta: usare
  `tools\install_ai.py`); senza, l'app funziona e «Prepara karaoke» spiega cosa fare. WhisperX: modello medium se VRAM >= 6 GB, altrimenti
  small, int8 su schede vecchie, ripiego su CPU se la scheda fallisce (la separazione NON ha ancora il ripiego).
- Provato con modelli veri su questo PC (RTX 5070 Ti): clip di 75 s separata e sincronizzata in 84 s (modelli compresi), `.lrc` plausibile ma con
  qualche tratto compresso dove le parole non sono state sentite (WhisperX sul canto non è perfetto: serve l'editor dei tempi, fase 5).
  NON provato: GTX 970, CPU, AMD/Intel, uso dal pulsante nell'interfaccia, brano intero. Modelli scaricati al primo uso in `<libreria>/_models`.

- Microfono (`audio/effects.py`): taglio sotto 100 Hz, **noise gate** (cursore 0-100, 0 = spento; impostazione `mic_gate`) e **anti-ritorno**
  (`mic_feedback`): trova fischi persistenti e li spegne con filtri stretti (max 6). NON è un vero cancellatore d'eco (servirebbe il segnale
  della musica come riferimento): contro l'eco dalle casse aiutano anche microfono lontano dalle casse e volume mic più basso. Non provato con microfono vero.

Decisioni:
- La coda si svuota man mano che i brani partono (nessuna cronologia: arriverà dopo).
- Modo USB: microfono dal PC (sounddevice, WASAPI condiviso). Modo mixer: solo musica; uscita musica = dispositivi di mpv.
- Ritardo testo (ms, anche negativo) applicato al tempo del lettore; vale anche per il CDG.
- Versioni fissate (verificate su PyPI il 11/12/2026): yt-dlp[default] 2026.12.6, deno 2.9.9, PySide6 6.12.1, python-mpv 1.0.8, sounddevice 0.5.6,
  pedalboard 0.9.26, numpy 2.5.5, pytest 9.2.0, pytest-qt 4.5.0.
- python-mpv 1.0.8: le proprietà di runtime si leggono con `getattr(mpv, "time_pos")`, non con `mpv["time-pos"]`.
  mpv parte con `load_scripts=no` e `ytdl=no`. In pytest `faulthandler` è spento (eccezioni SEH interne e innocue).
- Questo PC ha una RTX 5070 Ti; la GTX 970 (CUDA 12.6, PyTorch <= 2.14) è nel PC sotto la TV: conta dalla fase 4.

Da fare / aperto:
- Provare a mano la fase 2 con CDG veri (lo schermo 300x216 e i colori sono testati solo con file sintetici).
- Nessuna durata brano nella libreria (verrà con la fase 3, per i risultati di ricerca).
- Genere e lingua si inseriscono a mano («Modifica…»); non c'è riconoscimento automatico.
- Lingua/genere si perdono se si cambia il nome della cartella del brano a mano; `meta.json` li conserva se si copia tutta la libreria.
- Domanda aperta: il mixer ha un'uscita USB o solo analogica? Modalità WASAPI esclusiva/ASIO non ancora tentate.

**Fase 5 — completata nel codice, da provare a mano** (11 dicembre 2026; 107 test passano; NON provata a mano).
- Tonalità e velocità: `MpvPlayer.set_pitch/set_speed` (rubberband `pitch-scale`, velocità con correzione tonalità; verificato con libmpv vera, uscita nulla).
  In coda ogni brano ha la sua tonalità (casella «Tonalità del brano selezionato», `Library.queue_set_tone`), applicata quando parte; scheda Audio:
  «Tonalità» e «Velocità» del brano in corso (a ogni nuovo brano tornano a tonalità della coda e 100 %).
- Editor dei tempi («Editor tempi…», `ui/timing_editor.py`, `lyrics/editor_model.py`): ascolti, «Segna adesso» per la riga selezionata, sposta tutto o da una riga in poi,
  modifica/elimina righe, salva `.lrc` a parole (copia unica `.lrc.bak` dell'originale). Solo per brani che hanno già un `.lrc`.
- **Grafica rifatta** (`ui/theme.py`, 6 temi: Notte, Chiaro, Natale, Neon, Oceano, Tramonto; scelta in alto a destra, salvata in `theme`, colora anche il testo karaoke):
  due schede «Cantare» (libreria + coda) e «Scaricare» (tutta la scheda download di prima); barra di riproduzione sempre visibile in basso;
  azioni sul brano nei menu «Importa» e «Brano selezionato»; audio, dispositivi e attività nella finestra «Impostazioni». Gli attributi dei widget sono rimasti gli stessi.
  L'exe in `dist\` è stato ricostruito con la nuova grafica (si avvia, 10 s senza errori).
- Non fatti (nella specifica originale): voce guida regolabile (cade con la separazione), volume uniforme tra brani, sfondi a tema.

**Ritocchi dopo la fase 5** (11 dicembre 2026; 111 test; non provati a mano):
- Video con `.lrc`: mpv parte con `sub_auto=no` (niente sottotitoli automatici); il testo è disegnato da noi a due righe con riempimento
  a parole in una finestra trasparente sopra il video (`LyricsOverlay` in `ui/karaoke_window.py`, segue la finestra karaoke).
- Download da YouTube: prima di scaricare si sceglie Video (MP4) o Solo audio (MP3); per il video la qualità (`DownloadOptionsDialog`,
  `quality_choices`: mai sotto 1080p, se il video non li ha mostra quelle disponibili). Scelta salvata nella voce (`wishlist.fmt/height`).
- «Scaricare»: Formato (MP4/MP3) e Qualità sempre visibili accanto a «Scarica selezionati» (qualità lette dal video scelto); colonne ordinabili (clic = ordina, altro clic = inverte); Invio conferma nella scelta del risultato YouTube.
- «Finestra karaoke» apre/chiude la finestra; acceso con il colore del tema quando è aperta.
- Testo sui video al centro dello schermo. «Scaricare»: colonna «Aggiunto» (data, ordina per tempo), apertura in ordine A-Z.
- Grafica (v4, `ui/delegates.py`): righe brano e coda disegnate a mano (titolo grande, artista sotto, badge LRC/CDG/Video, numero in cerchio, cantante), barra di riproduzione con pulsante Play rotondo e tempo; schede a pillola, «card» arrotondate; pulsanti sobri (bordo sottile), primario = colore del tema.
- Sfondo: Impostazioni > Aspetto: immagine a scelta (`background`, `background_opacity` 0-100) disegnata da `ui/background.py` (`BackgroundRoot`); con lo sfondo i pannelli diventano semitrasparenti. Settimo tema «Liquid Glass» (`Theme.glass`: superfici di vetro bianche trasparenti su sfondo sfumato; niente sfocatura vera).

**Nuove funzioni** (11 dicembre 2026; 118 test; NON provate a mano):
- Duetti e cori: nel `.lrc` un prefisso `M:`/`F:`/`D:` (o `v1:`/`v2:`/`v3:`) sulla riga dà un colore a ogni cantante (`Line.voice`, blu/rosa/verde);
  l'editor tempi lo conserva. Impostazione `duet_auto`: senza prefissi alterna voce 1/2 riga per riga.
- Sfondi animati nella finestra karaoke (`ui/lyrics_bg.py`, impostazione `lyrics_bg`: classico, aurora, note che salgono, onde, immagine; `lyrics_bg_image`), scelta in Impostazioni > Aspetto.
- Coda da cellulare (`web/guest_server.py`, `ui/guest_dialog.py`, `ui/qr_widget.py`; dipendenza `qrcode==8.2`): pulsante «Coda da cellulare» nel pannello coda.
  Server http (stdlib) acceso SOLO a richiesta, porta 8765+, codice casuale `k` nell'indirizzo/QR obbligatorio; gli ospiti possono solo cercare e aggiungere in coda
  (nome max 30 caratteri, 1 aggiunta ogni 2 s per telefono, coda max 100). Windows chiede il permesso di rete la prima volta. Non provato con un telefono vero.
- Modo serata (`ui/party_window.py`, pulsante «Serata» nella barra): schermo intero con chi canta, prossimo, coda e QR; «Pausa serata» ferma il brano e impedisce
  l'avanzamento automatico finché non si riprende; Esc o «Esci» chiude.

**Grafica v5** (11 dicembre 2026; 118 test): scheda «Cantare» rifatta in stile KaraFun/Singa: ricerca grande a pillola, filtri a «chip»,
libreria a **copertine colorate** (`TileDelegate`, pulsante «Elenco/Copertine» per tornare alla lista), scheda grande **«In scena»** (`ui/now_card.py`:
chi canta, brano, poi) sopra la coda compatta. Modo serata: aggiunto il pulsante «Finestra karaoke». Anche «Scaricare» è rifatta: campi grandi a pillola, lista con stati colorati a sinistra, a destra riepilogo («Da scaricare», contatori) e schede «Scarica» / «Trova online».

**Marchio** (11 dicembre 2026): niente emoji nella grafica (icone disegnate in `ui/icons.py`). Logo e icona in `ui/branding.py`: microfono con onde su badge
viola-rosa; le onde pulsano mentre suona la musica. `installer/karaoke.ico` si rigenera con `write_ico` (usato da `karaoke.spec`).
Il tema (e lo sfondo) ora si salvano davvero: `app.py` passava la console senza `config_path`.

**Solo portable** (12/12: l'installer Inno Setup è stato abbandonato ed eliminato). `installer\build.ps1` costruisce
`karaoke final\KaraokeFamiglia\` e lo `.zip` nella stessa cartella (senza `dati\`). Con `portable.txt` impostazioni e libreria stanno in `dati\` accanto all'exe (`config.portable_dir`).
«Sincronizza testo…» non è disponibile nell'exe (PyTorch/WhisperX esclusi). Ricostruire solo su richiesta.

## Prossime fasi
4. Prova sulla GTX 970 (CUDA 12.6) e su un PC senza GPU.
5. Chiudere la fase 5: provare a mano, provare la portable.

**Revisione del codice e correzioni** (12 dicembre 2026; 120 test; non provate a mano):
- Download: nomi con `[ ]` ora trovati; l'app installata porta con sé `ffmpeg`, `ffprobe`, `deno` in `_internal\bin` (lo spec li copia dal PC che costruisce e si ferma se mancano).
  «Aggiorna downloader» è nascosto nell'exe (non c'è pip): per aggiornare yt-dlp si ricostruisce (superato: vedi la revisione del 22 dicembre).
- Play sul cartello fa partire subito il brano annunciato; in «Pausa serata» il brano aspetta.
- Editor tempi: legge anche `.lrc` non UTF-8, chiede se salvare prima di chiudere. «Cerca testo…» tiene una copia del testo sostituito (`.old`, `.old2`…).
- Tolti `DownloadOptionsDialog` e `Library.set_media` (non usati). `.gitignore` esclude `build/`, `dist/`, `release/`.
- «Download» (12/12): tolto il riquadro «Scarica»; comandi sotto la lista. Formato e qualità si chiedono in una finestra (`DownloadOptionsDialog`) dopo la scelta del video. Exe/installer non ancora ricostruiti.
- Volumi musica/microfono e «Muto» nella barra in basso e nel modo serata (`ui/volume_controls.py`), allineati con Impostazioni > Audio.
- «Brani»: tolti i filtri artista/genere/lingua (resta «Preferiti»). Muto = icona del microfono (rosso barrato). `app.py` imposta l'AppUserModelID per l'icona nella barra di Windows.
- Azioni sul brano: clic destro sulla libreria (tolto il pulsante «Brano selezionato»).
- Copertine (`library/covers.py`, `jobs/covers.py`): ricerca iTunes (IT), `cover.jpg` nella cartella del brano; automatica solo per i brani nuovi, «Importa > Cerca copertine mancanti», clic destro «Cambia copertina…» (`ui/cover_dialog.py`: proposte iTunes + Deezer, da file, togli). Tessere quadrate. Non mostrate in vista elenco e in «In scena».
- **Scheda «Download» rifatta** (12/12): niente più lista visibile, CSV/TXT, Lista di Natale né Spotify. Una ricerca (o link) fa due ricerche YouTube; tendina «Mostra» sopra i risultati (Versione karaoke / Originale); «Video»/«MP3» → conferma artista e titolo → scarica (video fino a 1080p). Per gli originali il testo si cerca da solo su LRCLIB. Sotto, «In scaricamento» (Annulla/Riprova/Togli); la tabella `wishlist` resta come coda interna. Eliminati `wishlist_io.py`, `spotify.py` e i loro test; dove sopra si parla di lista, CSV/TXT, Lista di Natale o Spotify è storia.
- Tolti dalla coda il campo «Chi canta?» e il pulsante «In coda»: si aggiunge con doppio clic o Invio sul brano; il nome del cantante arriva solo dal cellulare.

## Versione 1.1.0: Soprano (15 dicembre 2026)

Dove le note sopra la contraddicono, vale questa parte.
- **Nome**: Soprano (`ui/branding.py: NAME`), versione in `karaoke/__init__.py`. Impostazioni in `%APPDATA%\Soprano` (quelle di `KaraokeFamiglia` si
  copiano una volta, `config.migrate_old_config`); la libreria resta `~/Karaoke`. Logo: la S è il filo di un microfono, disegnata in codice.
- **Grafica juke-box** (scelta dell'utente; rifiutate le versioni «app scura con riquadri arrotondati»): Arial Black per i titoli, Arial per il resto.
  `ui/theme.py` ha 4 colori del mobile (Rosso, Verde, Blu, Nero); i vecchi 7 temi non ci sono più. Libreria a etichette con codice
  (`delegates.song_code`, dall'id del brano: scritto nella ricerca + Invio mette in coda); disco e coda a destra, visibili in tutte le schede.
  Finestra karaoke: striscia di carta con due righe, cantante in alto, il prossimo in basso. `lyrics_case`: come nel testo / maiuscolo / minuscolo.
- **Due lingue** (`i18n.py`): nel codice i testi sono in italiano dentro `tr(...)`, l'inglese sta in `EN`. Ogni testo nuovo va aggiunto lì
  (`tests/test_i18n.py` lo controlla). Tasto IT/EN in alto, cambia dal vivo; al primo avvio vale la lingua di Windows.
- **Chiusura della finestra karaoke**: la X nascondeva distruggendo la finestra nativa, e con lei moriva mpv. Ora `closeEvent` nasconde soltanto, e
  `MpvPlayer._ensure` ricrea mpv se il core è morto.
- **Programmi al primo avvio** (`deps.py`, `deps.json`, `ui/setup_dialog.py`): libmpv, FFmpeg e Deno non sono nell'exe; si scaricano dalla release
  `librerie-1` (pre-release, così non conta come versione) in `dati\bin` o `%LOCALAPPDATA%\Soprano\bin`. Si preparano con `tools\make_deps.py`.
- **Aggiornamento automatico** (`updates.py`, solo exe): controllo all'avvio e ogni 5 minuti sull'ultima release; serve l'asset `Soprano-portable.zip`.
  Scarica e prepara in `_aggiornamento\`, poi chiede il riavvio (mai mentre qualcuno canta).
- **Testi**: fra i risultati di LRCLIB si sceglie quello con la durata più vicina al brano. 
- **Tempi parola per parola** (1.2.0, `lyrics/aligner.py`, `word_timing.py`, `ctc.py`): modello MMS in ONNX (197 MB, CC-BY-NC, scaricato da Hugging
  Face la prima volta in `bin\allineatore.onnx`), solo processore, 20-25 s a brano, nessuna separazione voce/base. Parte da solo quando si salva un testo
  con i tempi di riga e da «Sincronizza testo…». Una riga cambia solo se è riconosciuta bene (`MIN_SCORE`), un brano solo se lo è almeno 1 riga su 4
  (`MIN_GOOD`). Misurato su parlato montato con musica: errore mediano da 0,4-0,5 s a 0,05 s. Sui brani dell'utente (metal, k-pop) passa solo
  DArkSide (17 righe su 52).
  1.2.1: il colore si ferma con la voce (prima strisciava fino alla parola dopo) e segue le sillabe (`Word.steps`, LRC `<t>al<t>tri`); se il testo
  non combacia si provano gli altri di LRCLIB (`lrclib.versions`) e si riaggancia alla voce (`word_timing.relocate`: solo se righe vicine concordano
  sullo spostamento). «Importa > Sincronizza i testi di tutti i brani». Prova automatica: a posto 4 brani su 7 (Lauro 47/50, Spinnin 21/57,
  DArkSide 17/52, Ranieri 11/30 riagganciato di 19 s); Whiplash, METALI!! e Love Shot restano a tempi di riga. Per gli altri servirebbe isolare la voce solo per l'analisi: da chiedere all'utente.
- **Grafiche** (1.3.0, 16/12/2026): oltre al juke-box (4 colori, predefinito) ci sono Musicassette, Televideo, Manifesti, Librone.
  Tasto «Grafica» in alto (`Console.show_looks`, miniature): cambia tutto dal vivo, salvato in `theme`. Colori e caratteri in `theme.THEMES`, QSS
  proprio di ogni grafica in `theme.EXTRA`, disegni (righe, «In scena», coda, miniature) in `ui/looks.py`. Librone: ordine per titolo e linguette con
  le lettere. Il Televideo usa il carattere VT323 (OFL, `src/karaoke/fonts/`, copiato anche dallo spec). Bozzetti: `docs/bozzetti/grafiche-nuove.html`.
- **Pubblicare una versione**: alzare `__version__`, `installer\build.ps1`, release `vX.Y.Z` con `release\Soprano-portable.zip`.
- Licenza GPL-3.0-or-later, obbligata da pedalboard (GPLv3). README in inglese (`README.md`) e italiano (`README.it.md`).

## Fino a 4 microfoni (1.3.0, 16 dicembre 2026, non provato con più microfoni veri)

- `Settings.mics` (4 voci: ingresso per nome, volume, muto); `mic_input_device` serve solo a convertire le impostazioni fino alla 1.2.2.
- `audio/mic_engine.py`: il primo apparecchio che si apre lavora nello stesso flusso dell'uscita; gli altri passano da `DriftBuffer`
  (riserva 15-40 ms che compensa gli orologi diversi). Microfono scollegato: `lost` -> si riparte con gli altri; quando torna serve riavviare l'app.
- **Non aprire i dispositivi audio del PC nelle prove** senza chiedere all'utente: una prova sul cavo virtuale VB-CABLE gli ha fatto
  arrivare un suono fortissimo (il cavo era sia ingresso sia uscita: un anello). Usare simulazioni.

## Versione 1.4.0: revisione del codice (22 dicembre 2026)

Corretti 21 problemi, ognuno con il suo test. Tutto provato con simulazioni: mai aperti microfoni e uscite audio, mai usati telefoni e siti veri.

- **Microfoni**: al primo avvio se ne apriva uno da solo, con le casse accese. Ora la scelta parte da «Nessuno» con un avviso in basso. Lo stesso cavo
  virtuale come microfono e come uscita è rifiutato (`devices.same_cable`). Un microfono che non si apre si riprova solo cambiando una scelta, non a
  ogni scatto di un cursore. Un'uscita scollegata resta scelta per quando torna; intanto si usa quella predefinita.
- **Filtro anti-ritorno**: tagliava anche le note tenute. Un fischio e una nota tenuta hanno lo stesso spettro, quindi guardarlo meglio non basta
  (provato con le armoniche: scartato). Regola nuova: si taglia subito; due letture dopo (0,2 s) un fischio è morto, perché vive del giro
  casse-microfono, mentre una voce si sente ancora e allora il taglio si toglie. Misure in 6 stanze simulate, 9 s di canto: senza ritorno la voce
  tagliata scende da 8,1 s a 0,8 s; con ritorno di 6 dB oltre la soglia i fischi passano da 0,3 a 0,5 s e la voce tagliata da 6,4 a 1,5 s.
- **Un brano che non si apre** fermava la coda: ora si passa al prossimo. Se invece non risponde l'uscita audio, il brano torna in coda e ci si ferma.
- **Libreria**: ricerca e doppioni funzionavano solo con le lettere dalla a alla z (due titoli in cirillico erano «lo stesso brano»). Indice rovinato:
  va da parte e si rifà dai `meta.json`; coda e lista dei download, che stanno solo lì, si perdono. Cartella dei brani assente (disco scollegato): si
  chiede cosa fare, invece di partire vuoti.
- **Impostazioni**: scrittura su un file provvisorio poi scambiato; un valore del tipo sbagliato torna a quello iniziale da solo.
- **Chiusura**: una ricerca o un'importazione in corso facevano bloccare o cadere il programma (`QThread` distrutti mentre giravano). Al loro posto
  `ui/task.py`, con thread normali.
- **Memoria**: l'allineamento parola per parola teneva in memoria tutte le probabilità del brano (gigabyte per i brani lunghi), ora un fotogramma alla
  volta con lo stesso risultato. Le copertine si leggono già ridotte: al massimo circa 100 MB.
- **Video**: a parità di righe si scarica H.264 (`VIDEO_SORT`) e lo decodifica la scheda video (`hwdec=auto-safe`). Prima arrivava AV1, tutto sul
  processore.
- **yt-dlp nell'exe**: «Aggiorna downloader» scarica da PyPI i pacchetti di yt-dlp e yt-dlp-ejs, ne controlla l'impronta e li mette in
  `bin\yt-dlp-<versione>`. Dalla prossima apertura si usa quella cartella; se non parte si butta via e si torna alla versione inclusa. Provato con un
  piccolo programma fatto con PyInstaller, non ancora con l'exe di Soprano.
- **Finestra**: entra in 1020x600, sugli schermi piccoli si apre a tutto schermo. Elenco e coda tengono posizione e selezione quando si aggiornano.
  Le finestre aperte da «Trova online» (artista e titolo, nuovo sito, sito di basi) avevano le scritte bianche del mobile su fondo chiaro.
- **Aggiunte**: registro `errori.txt`, schermo sempre acceso mentre si canta, ricerca e coda da tastiera, parola cantata evidenziata nel Televideo,
  «Schermo del karaoke» e «Cambia cartella dei brani…» in Impostazioni, «Cerca testi mancanti».
- **Lasciati fuori**: livellare il volume fra i brani (3,1 dB fra i 4 dell'utente, non serve), ritrovare i microfoni ricollegati senza riavviare,
  prove automatiche su GitHub, dividere `console.py`, impedire di aprire Soprano due volte.

## Versione 1.5.0: revamp grafico, testo a tempo e download dal telefono (22 dicembre 2026)

Richiesta dell'utente: il revamp grafico, sui bozzetti che ha approvato, e capire perché il testo va spesso fuori tempo. Durante il lavoro ha chiesto
anche i download dal telefono. Provato con simulazioni e su 19 brani veri copiati fuori dalla libreria; mai aperti microfoni e uscite audio.

- **Perché il testo andava fuori tempo**: (1) i tempi di LRCLIB sono di un'altra edizione del disco: un video comincia prima o dopo, o ha pezzi in più;
  (2) i brani già in libreria con i soli tempi di riga non venivano mai sincronizzati; (3) in coreano e giapponese le lettere venivano buttate via;
  (4) in TV le due righe cambiavano insieme, e la seconda arrivava troppo tardi. L'orologio di mpv non c'entra: errore massimo 25 ms.
- **Rimedio**: `lyrics/shift.py` cerca lo spostamento del testo lungo tutto il brano, con salti dove la registrazione ha un pezzo in più. Scarto rimasto
  circa 0 s in quasi tutti i 19 brani; righe riconosciute: Monster 21 -> 39, Numb 11 -> 15, Volare 9 -> 15, Come mai 63 -> 68, Dancing Queen 4 -> 6. I brani
  sincronizzati dalle versioni di prima con tempi misti non si rifanno da soli: clic destro, «Sincronizza testo…».
- **Finestra**: un solo campo per cercare; etichette da juke-box con due canzoni dello stesso artista; «chi la canta?» con i nomi di stasera; la coda sul
  filo del microfono; la barra mostra i pezzi cantati. Il mixer prende il posto delle impostazioni audio, «Parlaci dentro» trova il microfono. Il modo
  serata è stato tolto: quello che faceva lo fa la TV (microfono libero, QR) e «Pausa dopo questa canzone».
- **TV**: la riga da cantare e quella dopo, gli assoli con il conto alla rovescia, «Tocca a» che finisce appena si sente la voce (o dopo 12 s).
- **Codici**: prima venivano dall'id e cambiavano rifacendo l'indice; ora sono salvati nel `meta.json`, perché il libretto stampato resti giusto. Il tono si
  ricorda per persona e canzone.
- **Download dal telefono**: il telefono cerca passando dal PC e può chiedere solo un risultato di quella ricerca. Limiti: 15 minuti, 2 per telefono, 10 in
  tutto. Se la canzone c'è già va subito in coda; se la chiedono in due si scarica una volta. Provato con un YouTube finto e il browser in formato telefono.
- **Carattere**: Archivo (OFL), scaricato con il permesso dell'utente, al posto di Arial Black.
- Un link incollato non faceva mai cercare il testo: ora decide il titolo del video (`NOT_ORIGINAL`).

## Versione 1.6.0: vista semplice (22 dicembre 2026)

Chi usa il programma ha trovato la finestra principale troppo confusa. L'utente ha chiesto una versione semplificata da scegliere al posto di quella attuale.

- **Cosa confondeva**: due canzoni per etichetta su più colonne, i codici, «un'altra di…?», la domanda «chi la canta?» prima di poter fare altro, la coda sul
  filo del microfono, «TV accesa» che dice com'è la TV e non cosa fa il tasto.
- **Cosa fa la semplice**: una canzone per riga, in ordine di titolo, con un tasto. Se non canta nessuno «Canta» la fa partire senza conto alla rovescia, altrimenti
  «Metti in coda». A destra la canzone di adesso e la coda. Il muto dei microfoni compare solo se è acceso. Mixer dietro «Microfoni», in alto.
- Si sceglie in Impostazioni > Aspetto > Finestra principale. Vale con tutte le grafiche; di fabbrica resta quella completa.

## Versione 1.6.1: etichette a una canzone, programma più leggero (22 dicembre 2026)

- **Etichette del juke-box**: una canzone per etichetta, su richiesta dell'utente. Via «un'altra di…?» e la geometria a due metà: ora le disegna
  `looks._juke_strip` come le altre grafiche. «Altre canzoni di questo artista…» resta nel menu del brano.
- **La x della ricerca** finiva in basso perché prendeva altezza e margini degli altri `QToolButton`.
- **Telefono**: i risultati di YouTube si dividono con due tasti, «Versione karaoke» e «Originale».
- **Pesantezza**: dopo l'aggiornamento la 1.6.0 ha risincronizzato da sola 7 brani dalle 18:00 alle 18:03. Misurato su «Love shot»: 30 s con 3,4 core e
  1,3 GB. Con un thread solo, a priorità minima e senza arena di memoria: 54 s, 1 core, 860 MB, testo identico. Numpy (OpenBLAS) riservava altri 500 MB
  all'avvio: programma fermo da 600 a 100 MB. CD+G e canzone in pausa si ridisegnavano 21 volte al secondo anche senza novità: ora no.
  Provato e scartato: ridisegnare solo la fascia del testo sopra i video (nessun guadagno).

## Ripartire da un clone (PC nuovo)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" PyInstaller==6.22.3
```

- `vendor\libmpv-2.dll` non è in git: scaricare il pacchetto `mpv-dev-x86_64` da github.com/zhongfly/mpv-winbuild/releases
  (oppure copiarlo da `dati\bin\` di una portable).
- FFmpeg (`ffmpeg`, `ffprobe`) deve essere nel PATH: `winget install Gyan.FFmpeg`.
- Motore AI facoltativo: `.\.venv\Scripts\python tools\install_ai.py`.
- Brani, impostazioni e la portable (`release\`) non sono in git.

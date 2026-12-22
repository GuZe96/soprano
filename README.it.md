Italiano | [English](README.md)

# Soprano

![Console di Soprano](docs/images/console-it.png)

## Cos'è

Programma di karaoke per Windows: una libreria di brani tua, testo a tempo su una seconda finestra o sulla TV, una coda dei cantanti, e gli ospiti che aggiungono brani dal telefono.

Se ti è utile, puoi offrirmi un caffè:

[![Offrimi un caffè](https://img.shields.io/badge/Offrimi%20un%20caff%C3%A8-Ko--fi-ff5e5b?logo=ko-fi&logoColor=white)](https://ko-fi.com/guze96)

## Installazione

Windows 10 o 11, a 64 bit.

1. Vai alla pagina [Releases](https://github.com/GuZe96/soprano/releases/latest) e scarica `Soprano-portable.zip`.
2. Estrailo in una cartella dove si possono scrivere file (non in `Programmi`).
3. Apri `Soprano.exe`.

Non serve installare altro. Al primo avvio Soprano scarica da solo libmpv, FFmpeg e Deno (circa 170 MB, una volta sola).

Windows SmartScreen può avvisare che il programma non è firmato. Clicca «Ulteriori informazioni» e poi «Esegui comunque».

Brani e impostazioni stanno nella cartella `dati`, accanto al programma. Per tenere i brani altrove, per esempio su un disco esterno: **Impostazioni > Attività > Cambia cartella dei brani…**

## Aggiornamenti

Soprano controlla se c'è una versione nuova all'avvio e poi ogni 5 minuti. Se c'è, la scarica e la prepara da solo. Chiede conferma prima di riavviarsi. La cartella `dati` non viene mai toccata.

## Come si usa

### Brani

- Usa **Importa file…** e **Importa cartella…** nel menu **Importa**, oppure trascina file, cartelle o archivi ZIP sulla finestra. I file vengono copiati: gli originali non cambiano.
- Formati supportati: MP4, MKV, WEBM; MP3, M4A, FLAC o WAV con un file di testo LRC; MP3 con un file CDG.
- Un file LRC o CDG importato da solo va al brano con lo stesso nome che è già in libreria.
- Doppio clic su un brano per metterlo in coda. Da tastiera: scrivi nella ricerca e premi Invio quando resta un solo brano, oppure scrivi il suo codice di etichetta (per esempio `B3`). La freccia giù passa all'elenco.
- Clic destro su un brano per altre azioni: **Cerca testo…** (da LRCLIB), **Editor tempi…**, **Modifica dati…**, **Cambia copertina…**, **Rimuovi dalla libreria**.
- Ogni brano in coda può avere la sua tonalità. Selezionalo in coda per cambiarne la tonalità in semitoni.
- Quando aggiungi un testo, Soprano ne sincronizza da solo le parole in background. Se quel testo è di un'altra registrazione, prova gli altri disponibili e lo riaggancia alla voce. Per i brani che hai già: **Importa** > **Sincronizza i testi di tutti i brani**, oppure clic destro, **Sincronizza testo…**
- Per i brani audio senza testo: **Importa** > **Cerca testi mancanti**. Prende da LRCLIB solo i testi con i tempi, fatti per una versione lunga come la tua.
- Se il video ha già le parole scritte: clic destro, **Togli testo**. I brani scaricati come **Versione karaoke** non ricevono il testo di Soprano.
- Per correggere i tempi del testo apri **Editor tempi…**: fai partire il brano e premi **Segna adesso** quando la riga selezionata inizia.

### Finestra karaoke

![Finestra karaoke](docs/images/karaoke-it.png)

- Aprila con **Finestra karaoke**: va da sola sul secondo schermo. Se ne hai altri, o la TV è lo schermo principale, scegli quello giusto in **Impostazioni > Dispositivi**.
- Si vedono due righe alla volta. Le parole cambiano colore a tempo con la musica. Tra un brano e l'altro si vedono il prossimo cantante e il titolo.
- F11: schermo intero. Spazio: pausa. Esc: esce dallo schermo intero, oppure chiude la finestra.

### Microfono

- **Microfono USB nel PC**: fino a 4 microfoni collegati al PC. La prima volta sono tutti spenti: scegli il tuo in **Impostazioni > Dispositivi**. In **Impostazioni > Audio** ognuno ha il suo volume e il suo muto. Soprano aggiunge riverbero, noise gate e filtro anti-ritorno (contro fischi ed eco dalle casse). Per silenziarli usa **Muto microfoni**.
- **Mixer (al PC va solo la musica)**: i microfoni vanno al mixer, e il PC manda al mixer solo la musica.
- Il filtro anti-ritorno non è un cancellatore d'eco. Tieni il microfono lontano dalle casse e il volume non troppo alto.

### Coda dal cellulare

Accendi la **Coda da cellulare** per mostrare un codice QR. Gli ospiti lo inquadrano con il telefono mentre sono sullo stesso Wi-Fi del PC, cercano un brano e lo mettono in coda. Non possono fare altro. Con **Spegni** la coda si ferma. Windows può chiedere di consentire la rete: scegli «reti private».

### Modo serata

**Serata** mostra tutto lo schermo con chi canta, il prossimo, la coda e il codice QR. **Pausa serata** ferma il brano e impedisce il passaggio automatico al successivo finché non riprendi. Per uscire usa **Esci dal modo serata** o Esc.

### Aspetto e lingua

**Grafica**, in alto a destra, cambia subito l'aspetto di tutto il programma, anche mentre qualcuno canta: Juke-box (in quattro colori), Musicassette, Televideo, Manifesti o Librone. La scelta resta salvata.

In **Impostazioni**, nella scheda **Aspetto**, c'è la stessa scelta e decidi se il testo della canzone resta com'è scritto, tutto maiuscolo o tutto minuscolo. C'è anche un'opzione per lo sfondo.

Il tasto in alto a destra, **IT** o **EN**, cambia la lingua.

## Trova online

Usa la scheda **Trova online**. Scrivi un titolo e premi Invio, oppure incolla un link di YouTube. Puoi cercare su YouTube o sui siti karaoke nell'elenco (**Cerca sul sito**). Aggiungi un sito con **Aggiungi sito…**.

Sotto **Mostra:** scegli **Versione karaoke** o **Originale**. Poi scarica con **Video** (MP4) o **MP3** (solo audio). Per gli originali il testo si cerca da solo su LRCLIB.

YouTube cambia spesso. Se i download smettono di funzionare premi **Aggiorna downloader**, poi chiudi e riapri Soprano.

Scarica solo ciò che hai il diritto di avere: i termini di YouTube vietano i download non autorizzati. Sui siti karaoke accedi e paga tu sul sito: Soprano non salva nessuna password. Chi usa il programma è responsabile di ciò che scarica.

## Privacy

Nessun account e nessuna statistica.

Internet si usa solo per:

- GitHub: aggiornamenti e programmi scaricati al primo avvio.
- YouTube e i siti che scegli.
- LRCLIB: testi.
- Hugging Face: il modello per i tempi delle parole (circa 200 MB, solo la prima volta che serve).
- iTunes e Deezer: copertine dei brani.
- PyPI: il downloader nuovo, quando premi **Aggiorna downloader**.

La coda dal cellulare funziona solo sul tuo Wi-Fi locale.

## Se qualcosa non va

- Gli errori imprevisti sono scritti nel file `errori.txt`, accanto alle impostazioni (nella versione portable, nella cartella `dati`).
- Se le impostazioni o l'elenco dei brani si rovinano, Soprano parte lo stesso: mette da parte il file rovinato (`.rovinato`) e rifà l'elenco dalle cartelle dei brani.

## Limiti noti

- I testi presi da LRCLIB hanno di solito solo il tempo di ogni riga. Soprano ascolta il brano e trova il tempo di ogni parola, ma solo dove la voce si distingue bene dalla musica. Con voci urlate, basi molto forti o testi in alfabeti non latini l'avanzamento dentro la riga resta uniforme.
- I testi senza nessun tempo non si possono sincronizzare nella versione portable.
- Solo Windows.

## Per sviluppatori

Da PowerShell:

```powershell
git clone https://github.com/GuZe96/soprano.git
cd soprano
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" PyInstaller==6.22.3
.\.venv\Scripts\python -m karaoke
.\.venv\Scripts\python -m pytest
installer\build.ps1
```

- `installer\build.ps1` costruisce la versione portable nella cartella `release\`.
- FFmpeg deve essere nel PATH: `winget install Gyan.FFmpeg`.
- `libmpv-2.dll` va nella cartella `vendor\`. Non è in git: scarica il pacchetto `mpv-dev-x86_64` dalle [release di mpv-winbuild](https://github.com/zhongfly/mpv-winbuild/releases).
- Il codice e i commenti sono in italiano. I testi dell'interfaccia si traducono in `src/karaoke/i18n.py`.
- Progetto: [docs/project-design.md](docs/project-design.md). Specifica completa: [docs/progetto-karaoke.md](docs/progetto-karaoke.md).

## Licenza

GPL-3.0-or-later, vedi il file [LICENSE](LICENSE). Il programma include pedalboard, che è GPLv3, quindi l'intero programma è distribuito con la GPL.

Il modello per i tempi delle parole, [mms-300m-1130-forced-aligner](https://huggingface.co/onnx-community/mms-300m-1130-forced-aligner-ONNX), non fa parte del programma e ha una licenza per uso non commerciale (CC-BY-NC-4.0).

Componenti di terzi:

- Qt / PySide6 (LGPL/GPL): [qt.io](https://www.qt.io/qt-for-python)
- mpv (GPL): [mpv.io](https://mpv.io)
- FFmpeg (GPL): [ffmpeg.org](https://ffmpeg.org)
- Deno (MIT): [deno.com](https://deno.com)
- yt-dlp (Unlicense): [github.com/yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp)
- python-mpv: [github.com/jaseg/python-mpv](https://github.com/jaseg/python-mpv)
- sounddevice: [python-sounddevice.readthedocs.io](https://python-sounddevice.readthedocs.io)
- onnxruntime (MIT): [onnxruntime.ai](https://onnxruntime.ai)
- numpy: [numpy.org](https://numpy.org)
- qrcode: [github.com/lincolnloop/python-qrcode](https://github.com/lincolnloop/python-qrcode)
- pedalboard (GPLv3): [github.com/spotify/pedalboard](https://github.com/spotify/pedalboard)

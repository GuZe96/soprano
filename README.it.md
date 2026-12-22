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

Brani e impostazioni stanno nella cartella `dati`, accanto al programma. Per tenere i brani altrove, per esempio su un disco esterno: **Impostazioni > Libreria > Cambia cartella dei brani…**

## Aggiornamenti

Soprano controlla se c'è una versione nuova all'avvio e poi ogni 5 minuti. Se c'è, la scarica e la prepara da solo. Chiede conferma prima di riavviarsi. La cartella `dati` non viene mai toccata.

## Come si usa

### Brani

- Usa **Importa file…** e **Importa cartella…** nel menu **Aggiungi brani**, oppure trascina file, cartelle o archivi ZIP sulla finestra. I file vengono copiati: gli originali non cambiano.
- Formati supportati: MP4, MKV, WEBM; MP3, M4A, FLAC o WAV con un file di testo LRC; MP3 con un file CDG.
- Un file LRC o CDG importato da solo va al brano con lo stesso nome che è già in libreria.
- Ogni brano ha un codice, per esempio `B3`, che non cambia più. **Aggiungi brani** > **Libretto da stampare…** fa un PDF con tutti i codici, da lasciare sul tavolo.
- Un solo campo in alto per tutto: titolo, artista, codice o link di YouTube. Invio mette in coda quando resta un solo brano, e cerca su YouTube quando non ce n'è nessuno. La freccia giù passa all'elenco.
- Clic destro su un brano per altre azioni: **Cerca testo…** (da LRCLIB), **Sincronizza testo…**, **Editor tempi…**, **Modifica dati…**, **Cambia copertina…**, **Rimuovi dalla libreria**.

### Chi canta e la coda

- Clicca un brano: sotto l'elenco Soprano chiede chi lo canta, con i nomi di stasera già pronti. Un clic sul nome e quella persona è in coda. Con doppio clic il brano va in coda senza nome.
- Scegli una riga della coda per alzare o abbassare il tono, o per toglierla. Trascina le righe per cambiare l'ordine. Soprano ricorda il tono di ogni persona per ogni canzone.
- **Passa il microfono** ferma la canzone e chiama il prossimo. In TV compare «Tocca a» con il nome: la canzone parte da sola dopo 12 secondi, o appena la persona canta nel microfono.
- Clic destro sulla coda: **Pausa dopo questa canzone** e **Svuota la coda…**

### Testo a tempo

- Quando aggiungi un testo, Soprano lo mette a tempo con la voce da solo, in background. Se il testo è di un'altra registrazione lo sposta sulla voce, anche a pezzi, oppure prova gli altri testi disponibili.
- I brani già in libreria che hanno solo il tempo di ogni riga vengono sincronizzati da soli all'avvio. Per rifarne uno: clic destro, **Sincronizza testo…**
- Per i brani audio senza testo: **Aggiungi brani** > **Cerca testi mancanti**. Prende da LRCLIB solo i testi con i tempi, fatti per una versione lunga come la tua.
- Se il video ha già le parole scritte: clic destro, **Togli testo**. Le versioni karaoke scaricate non ricevono il testo di Soprano.
- Per correggere i tempi a mano apri **Editor tempi…**: fai partire il brano e premi **Segna adesso** quando la riga selezionata inizia.
- Se è la TV a mostrare l'immagine in ritardo: **Mixer** > **Ritardo del testo**.

### TV

![Finestra della TV](docs/images/karaoke-it.png)

- Aprila con **TV spenta** / **TV accesa**: va da sola sul secondo schermo. Se ne hai altri, o la TV è lo schermo principale, scegli quello giusto in **Impostazioni > Aspetto > Schermo della TV**.
- Si vedono la riga da cantare e quella dopo. Le parole cambiano colore a tempo con la musica. Sotto c'è la canzone intera, con i pezzi cantati e gli assoli.
- Quando non canta nessuno si vedono il codice QR per i telefoni, se è acceso, e qualche canzone per cominciare.
- F11: schermo intero. Spazio: pausa. Esc: esce dallo schermo intero, oppure chiude la finestra.

### Microfoni e mixer

- **Mixer**, in basso, ha un canale per ogni microfono, fino a 4, con il nome di chi canta, il volume, il muto e il livello della voce.
- La prima volta i microfoni sono tutti spenti. Premi **Parlaci dentro** e parla nel microfono: Soprano lo trova da solo. Oppure sceglilo dall'elenco sotto il canale.
- **Eco** e **Rumori** sono le due manopole. **Ferma i fischi dalle casse** è il filtro anti-ritorno: non è un cancellatore d'eco, quindi tieni il microfono lontano dalle casse e il volume non troppo alto.
- Se i microfoni vanno a un mixer vero, scegli il modo **Mixer (al PC va solo la musica)**: il PC manda al mixer solo la musica.

### Telefoni

Premi **Mostra il QR in TV**. Gli ospiti inquadrano il codice con il telefono mentre sono sullo stesso Wi-Fi del PC, scrivono il nome e scelgono il brano. Sul telefono vedono fra quante canzoni tocca a loro.

Se una canzone non c'è possono cercarla su YouTube, scegliere fra la versione karaoke e l'originale, e farla scaricare al PC: quando è pronta va in coda a loro nome. Dal telefono si vede a che punto è e si può rinunciare. Ogni telefono può averne 2 in arrivo, in tutto 10, e ogni canzone dura al massimo 15 minuti.

Gli ospiti non possono cancellare né far partire niente. Con **Spegni** il servizio si ferma. Windows può chiedere di consentire la rete: scegli «reti private».

### Aspetto e lingua

**Troppe cose sullo schermo?** In **Impostazioni > Aspetto > Finestra principale** scegli **Semplice**: un elenco di canzoni con un tasto su ogni riga. **Canta** la fa partire subito; se qualcuno sta già cantando il tasto diventa **Metti in coda**. Microfoni, eco e tono si regolano da **Microfoni**, in alto. Con **Completa** torna tutto come prima.

![Finestra semplice](docs/images/simple-it.png)

In **Impostazioni > Aspetto** scegli anche la grafica, che cambia subito anche mentre qualcuno canta: Juke-box (in quattro colori), Musicassette, Televideo, Manifesti o Librone. Lì ci sono anche la lingua, le maiuscole del testo e le immagini di sfondo.

## Scaricare i brani

Scrivi un titolo nel campo in alto e premi Invio, oppure incolla un link di YouTube, o usa **Aggiungi brani** > **Cerca su YouTube e sui siti…** Puoi cercare su YouTube o sui siti karaoke nell'elenco (**Cerca sul sito**). Aggiungi un sito con **Aggiungi sito…**.

Sotto **Mostra:** scegli **Versione karaoke** o **Originale**. Poi scarica con **Video** (MP4) o **MP3** (solo audio). Per gli originali il testo si cerca da solo su LRCLIB e si mette a tempo con la voce.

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

La pagina per i telefoni funziona solo sul tuo Wi-Fi locale. Quando un ospite cerca su YouTube, il telefono prende da YouTube le anteprime dei video.

## Se qualcosa non va

- Gli errori imprevisti sono scritti nel file `errori.txt`, accanto alle impostazioni (nella versione portable, nella cartella `dati`).
- Se le impostazioni o l'elenco dei brani si rovinano, Soprano parte lo stesso: mette da parte il file rovinato (`.rovinato`) e rifà l'elenco dalle cartelle dei brani.

## Limiti noti

- I testi presi da LRCLIB hanno di solito solo il tempo di ogni riga. Soprano ascolta il brano e trova il tempo di ogni parola, ma solo dove la voce si distingue bene dalla musica. Con voci urlate, basi molto forti o alfabeti che non riconosce (legge quello latino, il coreano e il giapponese in kana) l'avanzamento dentro la riga resta uniforme.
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

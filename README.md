[Italiano](README.it.md) | English

# Soprano

![Soprano console](docs/images/console-en.png)

## What it is

Karaoke program for Windows: your own song library, timed lyrics on a second window or on the TV, a queue of singers, and guests who add songs from their phone.

If you find it useful, you can buy me a coffee:

[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-Ko--fi-ff5e5b?logo=ko-fi&logoColor=white)](https://ko-fi.com/guze96)

## Installation

Windows 10 or 11, 64-bit.

1. Go to the [Releases page](https://github.com/GuZe96/soprano/releases/latest) and download `Soprano-portable.zip`.
2. Extract it to a folder where you can write files (not in `Program Files`).
3. Open `Soprano.exe`.

You do not need to install anything else. On the first start, Soprano downloads by itself libmpv, FFmpeg and Deno (about 170 MB, only once).

Windows SmartScreen may warn that the program is not signed. Click "More info" and then "Run anyway".

Songs and settings are kept in the `dati` folder next to the program. To keep the songs somewhere else, for example on an external disk: **Settings > Library > Change the songs folder…**

## Updates

Soprano checks for a new version when it starts and then every 5 minutes. If there is one, it downloads and prepares it by itself. It asks you before restarting. The `dati` folder is never touched.

## How to use

### Songs

- Use **Import files…** and **Import folder…** in the **Add songs** menu, or drag files, folders or ZIP archives onto the window. Files are copied; your originals are not changed.
- Supported formats: MP4, MKV, WEBM; MP3, M4A, FLAC or WAV with an LRC lyrics file; MP3 with a CDG file.
- An LRC or CDG file imported on its own goes to the song with the same name that is already in the library.
- Every song has a code, for example `B3`, that never changes. **Add songs** > **Songbook to print…** makes a PDF with all the codes, to leave on the table.
- One box at the top does everything: title, artist, code or YouTube link. Enter adds the song to the queue when only one is left, and searches YouTube when there is none. The down arrow moves to the list.
- Right-click a song for more actions: **Find lyrics…** (from LRCLIB), **Sync lyrics…**, **Timing editor…**, **Edit details…**, **Change cover…**, **Remove from library**.

### Who sings, and the queue

- Click a song: below the list Soprano asks who sings it, with tonight's names ready. One click on a name and that person is in the queue. A double click adds the song without a name.
- Select a row of the queue to raise or lower the key, or to remove it. Drag the rows to change the order. Soprano remembers each person's key for each song.
- **Pass the microphone** stops the song and calls the next singer. The TV shows the name, and the song starts by itself after 12 seconds, or as soon as that person sings into the microphone.
- Right-click the queue: **Pause after this song** and **Clear the queue…**

### Lyrics in time

- When you add lyrics, Soprano puts them in time with the voice by itself, in the background. If the lyrics come from another recording it moves them onto the voice, in pieces if needed, or tries the other lyrics available.
- Songs already in the library that only have a time for each line are synced by themselves at startup. To redo one: right click, **Sync lyrics…**
- For audio songs without lyrics: **Add songs** > **Find missing lyrics**. It takes from LRCLIB only lyrics that have times and were made for a version as long as yours.
- If the video already shows the words: right click, **Remove lyrics**. Downloaded karaoke versions don't get Soprano's lyrics.
- To fix the timing by hand, open **Timing editor…**: play the song and press **Mark now** when the selected line starts.
- If it is the TV that shows the picture late: **Mixer** > **Lyrics delay**.

### TV

![TV window](docs/images/karaoke-en.png)

- Open it with **TV off** / **TV on**: it goes to the second screen by itself. If you have more screens, or the TV is the main one, choose the right one in **Settings > Look > TV screen**.
- It shows the line to sing and the next one. The words change colour in time with the music. Below is the whole song, with the sung parts and the solos.
- When nobody is singing it shows the QR code for the phones, if it is on, and a few songs to start with.
- F11: full screen. Space: pause. Esc: leaves full screen, or closes the window.

### Microphones and mixer

- **Mixer**, at the bottom, has one channel for each microphone, up to 4, with the singer's name, the volume, the mute and the level of the voice.
- The first time all the microphones are off. Press **Talk into it** and speak into the microphone: Soprano finds it by itself. Or choose it from the list below the channel.
- **Echo** and **Noise** are the two knobs. **Stop whistles from the speakers** is the feedback filter: it is not an echo canceller, so keep the microphone away from the speakers and the volume not too high.
- If your microphones go to a real mixer, choose the mode **Mixer (this PC only plays the music)**: the PC sends only the music to it.

### Phones

Press **Show the QR on TV**. Guests scan the code with their phone while on the same Wi-Fi as the PC, type their name and pick a song. The phone tells them how many songs are left before their turn.

If a song is not there they can search YouTube, choose between the karaoke version and the original, and have the PC download it: when it is ready it goes in the queue under their name. The phone shows the progress, and they can change their mind. Each phone can have 2 songs on the way, 10 in all, and each song can be up to 15 minutes long.

Guests can't delete or start anything. Use **Turn off** to stop the service. Windows may ask to allow the network: choose private networks.

### Look and language

**Too many things on the screen?** In **Settings > Look > Main window** choose **Simple**: a list of songs with one button on each row. **Sing** starts it at once; if someone is already singing the button becomes **Add to queue**. Microphones, echo and key are under **Microphones**, at the top. **Full** brings everything back.

![Simple window](docs/images/simple-en.png)

In **Settings > Look** you also choose the design, which changes at once even while someone is singing: Jukebox (in four colors), Cassette tapes, Teletext, Posters or Songbook. The language, the case of the lyrics and the background pictures are there too.

## Downloading songs

Type a title in the box at the top and press Enter, or paste a YouTube link, or use **Add songs** > **Search YouTube and karaoke sites…** You can search YouTube or the karaoke sites in the list (**Search the site**). Add a site with **Add site…**.

Under **Show:** choose **Karaoke version** or **Original**. Then download with **Video** (MP4) or **MP3** (audio only). For originals, the lyrics are searched for on LRCLIB and put in time with the voice by themselves.

YouTube changes often. If downloads stop working, press **Update downloader**, then close Soprano and open it again.

Download only what you have the right to download. YouTube's terms forbid unauthorised downloads. For karaoke sites, sign in and pay on the site yourself: Soprano does not save any password. Whoever uses the program is responsible for what they download.

## Privacy

There are no accounts and no statistics.

The internet is used only for:

- GitHub: updates and the programs downloaded on the first start.
- YouTube and the sites you choose.
- LRCLIB: lyrics.
- Hugging Face: the word timing model (about 200 MB, only the first time it is needed).
- iTunes and Deezer: album covers.
- PyPI: the new downloader, when you press **Update downloader**.

The page for the phones works only on your own local Wi-Fi. When a guest searches YouTube, the phone loads the video previews from YouTube.

## If something goes wrong

- Unexpected errors are written to the file `errori.txt`, next to the settings (in the portable version, in the `dati` folder).
- If the settings or the list of songs get damaged, Soprano still starts: it puts the damaged file aside (`.rovinato`) and rebuilds the list from the song folders.

## Known limits

- Lyrics from LRCLIB usually have a time only for each line. Soprano listens to the song and finds the time of every word, but only where the voice stands out from the music. With screamed vocals, very loud backing or scripts it can't read (it reads Latin, Korean and Japanese kana), the highlight still moves at an even pace inside the line.
- Lyrics with no timing at all can't be synced in the portable version.
- Windows only.

## For developers

From PowerShell:

```powershell
git clone https://github.com/GuZe96/soprano.git
cd soprano
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" PyInstaller==6.22.3
.\.venv\Scripts\python -m karaoke
.\.venv\Scripts\python -m pytest
installer\build.ps1
```

- `installer\build.ps1` builds the portable version in the `release\` folder.
- FFmpeg must be in the PATH: `winget install Gyan.FFmpeg`.
- `libmpv-2.dll` goes in the `vendor\` folder. It is not in git: download the `mpv-dev-x86_64` package from [mpv-winbuild releases](https://github.com/zhongfly/mpv-winbuild/releases).
- The code and the comments are in Italian. The interface texts are translated in `src/karaoke/i18n.py`.
- Design: [docs/project-design.md](docs/project-design.md). Full specification (in Italian): [docs/progetto-karaoke.md](docs/progetto-karaoke.md).

## License

GPL-3.0-or-later, see the [LICENSE](LICENSE) file. The program includes pedalboard, which is under GPLv3, so the whole program is released under the GPL.

The word timing model, [mms-300m-1130-forced-aligner](https://huggingface.co/onnx-community/mms-300m-1130-forced-aligner-ONNX), is not part of the program and is licensed for non-commercial use (CC-BY-NC-4.0).

Third-party components:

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

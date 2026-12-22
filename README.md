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

Songs and settings are kept in the `dati` folder next to the program. To keep the songs somewhere else, for example on an external disk: **Settings > Activity > Change the songs folder…**

## Updates

Soprano checks for a new version when it starts and then every 5 minutes. If there is one, it downloads and prepares it by itself. It asks you before restarting. The `dati` folder is never touched.

## How to use

### Songs

- Use **Import files…** and **Import folder…** in the **Import** menu, or drag files, folders or ZIP archives onto the window. Files are copied; your originals are not changed.
- Supported formats: MP4, MKV, WEBM; MP3, M4A, FLAC or WAV with an LRC lyrics file; MP3 with a CDG file.
- An LRC or CDG file imported on its own goes to the song with the same name that is already in the library.
- Double-click a song to add it to the queue. From the keyboard: type in the search box and press Enter when only one song is left, or type its label code (for example `B3`). The down arrow moves to the list.
- Right-click a song for more actions: **Find lyrics…** (from LRCLIB), **Timing editor…**, **Edit details…**, **Change cover…**, **Remove from library**.
- Each song in the queue can have its own key. Select it in the queue to change its key in semitones.
- When you add lyrics, Soprano syncs the words by itself in the background. If those lyrics come from another recording, it tries the others available and moves them onto the voice. For songs you already have: **Import** > **Sync the lyrics of every song**, or right click, **Sync lyrics…**
- For audio songs without lyrics: **Import** > **Find missing lyrics**. It takes from LRCLIB only lyrics that have times and were made for a version as long as yours.
- If the video already shows the words: right click, **Remove lyrics**. Songs downloaded as **Karaoke version** don't get Soprano's lyrics.
- To fix the timing of the lyrics, open **Timing editor…**: play the song and press **Mark now** when the selected line starts.

### Karaoke window

![Karaoke window](docs/images/karaoke-en.png)

- Open it with **Karaoke window**: it goes to the second screen by itself. If you have more screens, or the TV is the main one, choose the right screen in **Settings > Devices**.
- Two lines are shown at a time. The words change colour in time with the music. Between songs, the next singer and the title are shown.
- F11: full screen. Space: pause. Esc: leaves full screen, or closes the window.

### Microphone

- **USB microphone in this PC**: up to 4 microphones plugged into the PC. The first time they are all off: choose yours in **Settings > Devices**. In **Settings > Sound** each one has its own volume and mute. Soprano adds reverb, a noise gate and a feedback filter (against whistles and echo from the speakers). Use **Mute microphones** to mute them.
- **Mixer (this PC only plays the music)**: the microphones go to a mixer, and the PC sends only the music to it.
- The feedback filter is not an echo canceller. Keep the microphone away from the speakers and the volume not too high.

### Phone queue

Turn on **Phone queue** to show a QR code. Guests scan it with their phone while on the same Wi-Fi as the PC, then search for a song and add it to the queue. Guests can do nothing else. Use **Turn off** to stop it. Windows may ask to allow the network: choose private networks.

### Party mode

**Party** shows the whole screen with who is singing, who is next, the queue and the QR code. **Pause the party** stops the current song and stops the automatic move to the next one until you resume. Leave with **Leave party mode** or Esc.

### Look and language

**Design**, at the top right, changes the look of the whole program at once, even while someone is singing: Jukebox (in four colors), Cassette tapes, Teletext, Posters or Songbook. Your choice is remembered.

In **Settings**, the **Look** tab has the same choice, and sets whether the lyrics are shown as written, in all uppercase or in all lowercase. There is also a background option.

The button at the top right, **IT** or **EN**, switches the language.

## Find online

Use the **Find online** tab. Type a title and press Enter, or paste a YouTube link. You can search YouTube or the karaoke sites in the list (**Search the site**). Add a site with **Add site…**.

Under **Show:** choose **Karaoke version** or **Original**. Then download with **Video** (MP4) or **MP3** (audio only). For originals, the lyrics are searched for by themselves on LRCLIB.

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

The phone queue works only on your own local Wi-Fi.

## If something goes wrong

- Unexpected errors are written to the file `errori.txt`, next to the settings (in the portable version, in the `dati` folder).
- If the settings or the list of songs get damaged, Soprano still starts: it puts the damaged file aside (`.rovinato`) and rebuilds the list from the song folders.

## Known limits

- Lyrics from LRCLIB usually have a time only for each line. Soprano listens to the song and finds the time of every word, but only where the voice stands out from the music. With screamed vocals, very loud backing or lyrics in non-Latin scripts, the highlight still moves at an even pace inside the line.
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

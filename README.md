# Jarvis

A voice assistant for your computer. Clap twice and he wakes up, greets you with the weather, answers you out loud in a calm British voice, and opens your apps when you ask. His brain is Claude, through your own Claude Code login, so you don't need an API key.

```
You:    👏 👏
Jarvis: Good evening, sir. It's currently 8 degrees with light rain in London. Expect a high
        of 10 and a low of 5, with a 70 percent chance of rain. You may want an umbrella.
        How may I help?
You:    Open Spotify.
Jarvis: Opening Spotify, sir.
You:    Who won the football last night?
Jarvis: Arsenal beat Chelsea two-one at the Emirates, sir.
You:    Thanks, that's all.
Jarvis: Very good, sir.          (back to sleep until the next double clap)
```

Works on **macOS, Windows and Linux**.

## The easy way

1. Install **Python**:
   - Windows: open PowerShell and paste `winget install Python.Python.3.13`
   - Mac: download it from https://www.python.org/downloads/
2. Install **Claude Code**, then open it once and log in:
   - Windows: open PowerShell and paste `irm https://claude.ai/install.ps1 | iex`
   - Mac: open Terminal and paste `curl -fsSL https://claude.ai/install.sh | bash`
   - Then type `claude`, press Enter, and log in. Close the window when done.
3. Double-click **Start Jarvis (Windows).bat** or **Start Jarvis (Mac).command**.
   (Mac may say it's from an unidentified developer: right-click it, choose Open, then Open.)
4. The Jarvis window opens. Clap twice, press **Wake**, or just type to him.

The glowing circle shows what he's doing: dim blue while he's asleep, cyan while he's listening, amber while he's thinking, and bright while he's speaking.

## Setup (manual)

1. **Python 3.11 or newer.** Check with `python3 --version` (on Windows: `py --version`).
2. **Claude Code**, installed and logged in. Run `claude` once in a terminal and sign in. Jarvis uses that same login.
3. **Install Jarvis:**

   ```bash
   git clone <this repo> jarvis && cd jarvis
   python3 -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   On Linux, also install PortAudio: `sudo apt install libportaudio2`. On macOS and Windows it comes bundled.

4. **Run him:**

   ```bash
   python -m jarvis
   ```

   The first time, your computer will ask whether the terminal may use the microphone. Say yes. On macOS that's in System Settings → Privacy & Security → Microphone.

## Using Jarvis

| Say… | Jarvis… |
|---|---|
| 👏👏 | Wakes up and tells you the weather |
| "Open Chrome" / "Launch VS Code" | Opens the app right away |
| "Open YouTube" / "Pull up the BBC News site" | Opens the website |
| Any question | Answers out loud. He can search the web for news, scores and other current information |
| "That's all" / "Goodbye" / silence | Goes back to sleep |

Within one conversation he remembers what you said earlier. Each time he wakes, he starts fresh.

### Handy options

```bash
python -m jarvis --test-clap      # shows mic levels, to tune the clap sensitivity
python -m jarvis --say "Hello"    # hear his voice
python -m jarvis --no-clap        # press Enter to wake him instead of clapping
python -m jarvis --console        # run in the terminal instead of the window
python -m jarvis --text           # terminal, typing instead of talking (he still speaks)
```

## Settings

Copy `config.example.toml` to `config.toml` and edit it. Things you might want to change:

- **`address_as`**: "sir", "ma'am", your name…
- **`city`**: set this if the weather location is wrong. By default your location is guessed from your IP address.
- **`edge_voice`**: other British voices include `en-GB-ThomasNeural` and `en-GB-SoniaNeural`.
- **`clap.sensitivity`**: raise it if he wakes by accident, lower it if he misses your claps.
- **`brain.model`**: `haiku` is fastest, `opus` is smartest. Leave it blank to use your Claude Code default.
- **`[apps]`**: your own shortcuts, e.g. `music = "Spotify"` or `email = "https://mail.google.com"`.

## How it works

| Part | File | What it uses |
|---|---|---|
| Clap detection | `jarvis/clap.py` | Listens for two short, sharp bursts of sound 0.1 to 0.9 seconds apart. Speech and music last too long to count. |
| Listening | `jarvis/listen.py` | Records until you pause, then transcribes with Google's free speech recognition. For offline transcription, use Whisper (`pip install faster-whisper`, then set `engine = "whisper"`). |
| Voice | `jarvis/speak.py` | Microsoft's neural "Ryan" voice via `edge-tts` (free). Falls back to your system's British voice (Daniel on macOS) if that's unavailable. |
| Weather | `jarvis/weather.py` | Open-Meteo, which is free and needs no key. |
| Brain | `jarvis/brain.py` | Runs `claude -p` with your Claude Code login and gets back structured JSON: what to say, plus which apps or websites to open. Claude only gets web search. It can't run commands or touch your files. |
| Apps | `jarvis/apps.py` | Finds installed apps (`/Applications` on macOS, the Start Menu on Windows, `.desktop` files on Linux) and matches what you said, e.g. "chrome" → Google Chrome. |

Simple "open X" requests are handled on your computer without waiting for Claude, so they're instant.

## Troubleshooting

- **He doesn't wake up.** Run `python -m jarvis --test-clap` and clap. If the bar doesn't cross the `|`, lower `sensitivity` or `min_level` in your config.
- **"I'm not signed in to Claude Code."** Run `claude` in a terminal and log in.
- **He can't find an app.** Add it under `[apps]` in your config, using its exact name or full path.
- **No sound.** Check your default output device. `python -m jarvis --say "test"` should speak.

## Tests

```bash
pip install pytest && python -m pytest
```

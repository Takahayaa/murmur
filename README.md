# Murmur: local voice dictation

Hold a key, speak, let go. Clean, punctuated text appears wherever your cursor is (any app). Everything runs offline on CPU, and it's light enough for old laptops.

**[Project page](https://murmur-ten-sigma.vercel.app)** · **[Download for Windows](https://github.com/Takahayaa/murmur/releases/latest)** · MIT licence

```
mic (always-on 0.4 s ring buffer) -> key held: record (+0.25 s tail)
  -> speech check (Silero VAD) -> gain normalise + silence pad
  -> Whisper tiny/base (int8 CPU, beam 5, vocabulary + recent context)
  -> hallucination filter -> rule formatter (fillers, commands, lists, grammar)
  -> your replacements -> [optional tiny local LLM] -> paste
```

## Install

Run `dist\Murmur-Setup-1.0.0.exe` (about 258 MB; it includes both speech models, so nothing is downloaded later).
- It installs for your user only, so it doesn't ask for admin rights.
- The installer offers "Start Murmur when Windows starts".
- Murmur runs in the system tray: grey while loading, dark when ready, red while listening, amber while writing.
- Right-click the tray icon for **Settings**, **Restart (apply settings)**, **View log**, **Start with Windows** and **Quit**.
- Settings and the log live in `%APPDATA%\Murmur\`. Uninstalling keeps them, so a reinstall keeps your vocabulary.
- Installed size is about 485 MB, and it uses about 180 MB of RAM while running.

Windows SmartScreen may warn that the installer is from an unknown publisher, because it isn't code-signed. Click **More info**, then **Run anyway**.

## Run from source

```powershell
.\run.bat
```

`run.bat` runs in the terminal and prints each dictation. `python main.py` without `--console` shows the tray icon, like the installed app.

To build the installer yourself (needs [Inno Setup 6](https://jrsoftware.org/isdl.php)):

```powershell
.\build.bat
```

**Hold Right Ctrl**, talk, then release. Pressing Right Ctrl with another key (e.g. Right Ctrl+C) still works as a normal shortcut, and dictation is cancelled.

## Which model for which PC

| model | RAM | speed on an 8-core desktop | use when |
|---|---|---|---|
| `tiny.en` | ~150 MB idle / ~250 MB peak | ~0.35 s per dictation | old/low-end laptop, 4 GB RAM, dual core |
| `base.en` (default) | ~180 MB idle / ~340 MB peak | ~0.7 s per dictation | anything from the last ~8 years |

Set `"model"` in `config.json`. On a very slow CPU also set `"beam_size": 1` (≈30% faster, slightly less accurate). Bigger Whisper models were deliberately left out.

Moonshine (a model built for edge devices) was also benchmarked. It was faster but used more RAM (370–570 MB), got stuck repeating itself on short clips, and can't take a vocabulary list. Whisper tiny/base won.

## What makes the output good

Benchmark: 72 push-to-talk clips, 3 voices, 2 speeds, scored as clean audio and as noisy audio from a quiet mic (WER = word error rate, lower is better):

| | clean WER | noisy + quiet mic WER |
|---|---|---|
| tiny.en, old pipeline | 8.8% | 18.1% |
| **tiny.en, new pipeline** | **5.2%** | **9.4%** |
| base.en, old pipeline | 7.1% | 13.3% |
| **base.en, new pipeline** | **5.2%** | **8.0%** |

Silence and pure noise produce no text.

- **No clipped first word**: the mic keeps a 0.4 s rolling buffer, so audio from just before your key press is kept. Windows will show the mic-in-use icon while Murmur runs. Set `"keep_mic_open": false` to turn this off; the mic then only opens on key press, and the first word may get clipped.
- **No clipped last word**: recording continues 0.25 s after you release.
- **Quiet mic fix**: audio is gain-normalised before recognition.
- **No invented text**: silence/noise is detected and skipped, and typical Whisper hallucinations ("Thank you for watching") are dropped when the audio is doubtful.
- **Names spelled right**: add them to `vocabulary`; recent dictations are also fed back as context.
- **Always-fix list**: `replacements` rewrites words Whisper keeps getting wrong.

## What it does to your speech

| You say | You get |
|---|---|
| "um so i think uh we should go" | So I think we should go. |
| "I I want the the report" | I want the report. |
| "meet at 5. scratch that. meet at 6" | Meet at 6. |
| "are you coming question mark" | Are you coming? |
| "hi john new paragraph thanks" | Hi John.⏎⏎Thanks. |
| "tasks bullet point buy milk bullet point call mom" | Tasks:⏎• Buy milk⏎• Call mom |
| "I need three things. First, … Second, … Finally, …" | Numbered list 1. 2. 3. |
| "send it by Thursday, no wait, Friday" | Send it by Friday. |
| "rename it to camel case user name" | Rename it to userName. |
| "my email" (with a snippet set) | me@example.com |

## It adapts to the app you're typing in

When you press the key, Murmur checks which app has focus. It reads the window's program name and title, which takes under 1 ms and needs no extra packages. Browsers are judged by the site in the tab title, so Gmail in Chrome counts as email.

| App type | Examples | Default style |
|---|---|---|
| `email` | Outlook, Gmail, Thunderbird | `normal`, plus the greeting and sign-off on their own lines |
| `work` | Slack, Teams, Google Chat | `casual`: no final period, no semicolons |
| `personal` | WhatsApp, Telegram, Discord | `casual` |
| `code` | VS Code, Cursor, terminals | `casual`, and the AI polish is skipped |
| `other` | everything else | `normal` |

Styles you can choose in `tones`:
- `normal`: as dictated, cleaned up
- `formal`: spells out contractions ("I will"), except in questions
- `casual`: drops the final period and semicolons
- `very_casual`: all lowercase and no periods, like texting, but names in `vocabulary` and acronyms keep their capitals

Each paste ends with a space, so back-to-back dictations don't run together.

**Voice commands:**
- Layout: `new line`, `new paragraph`
- Bullets: `bullet point`, `new bullet`, `next bullet`, `new pointer`, `next pointer`
- Punctuation: `comma`, `full stop`, `question mark`, `exclamation mark`, `semicolon`, `open/close bracket`
- Corrections: `scratch that` / `delete that` removes the previous sentence. `no wait`, `wait no`, `sorry I meant` and `actually no` swap in the correction.
- Code names: `camel case`, `snake case`, `pascal case`, `kebab case`, `constant case`, `dot case`, `path case` and `all caps`, followed by up to 5 words

## Config: `config.json`

In the installed app, open it from the tray menu (**Settings**). When running from source, copy `packaging/default_config.json` to `config.json` in the project folder. Any key you leave out uses its default.

```json
"vocabulary":   ["Priya", "Kubernetes", "Murmur"],
"replacements": {"Kubernetis": "Kubernetes"},
"snippets":     {"my email": "me@example.com", "my calendar link": "https://cal.example.com/me"},
"tones":        {"personal": "very_casual", "work": "casual", "email": "formal"},
"hold_key":     "right ctrl",
"model":        "base.en",
"beam_size":    5
```

- `hotkey_mode`: `"hold"` (push-to-talk) or `"toggle"`, which uses `toggle_hotkey`
- `use_context`: feed the last dictation back as context, which helps names and topic stay consistent
- `format.*`: switch each cleanup rule on or off
- `app_aware`: set to `false` to use the `other` style everywhere
- `llm_polish`: optional AI grammar fixes with a tiny local model through [Ollama](https://ollama.com). The default is LiquidAI LFM2.5-350M: about 380 MB to download, about 440 MB of RAM once loaded, and 0.1–0.4 s per dictation. Install it with the command below, then set `"enabled": true`.
  - Tiny models sometimes answer the text, drop sentences or swap words. So every AI result is checked, and it's only used if it keeps all your real words; at most it removes fillers or fixes word forms like was → were. Otherwise the rule-based text is used.
  - The model loads in the background when Murmur starts and stays loaded for 30 minutes. If it takes longer than `timeout` (4 s), the rule-based text is used, so a dictation is never delayed for long.
  - It's skipped in code editors.

```powershell
ollama pull hf.co/LiquidAI/LFM2.5-350M-GGUF:Q8_0
```

## Credits

The app lists, tone rules, no-speech thresholds, trailing-space rule and the choice of cleanup model are adapted from [OpenWhispr](https://github.com/OpenWhispr/openwhispr) (MIT). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Tips for accuracy

- Start speaking right after you press the key, and keep the mic close.
- Clips under about 1 second ("six", "yes") are the hardest for any small model. Saying a few words at once works much better than single words.
- Add every name you use often to `vocabulary`.

## Test without a mic

```powershell
.venv\Scripts\python main.py --text "um first buy milk second call mom"
```
```powershell
.venv\Scripts\python main.py --file recording.wav
```
```powershell
.venv\Scripts\python main.py --text "Hi John, thanks for the slides. Best regards, Sam." --app email
```
```powershell
.venv\Scripts\python -m unittest discover tests
```

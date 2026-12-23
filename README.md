<p align="center">
  <img src="banner.png" alt="My-Skydive Banner" width="100%" />
</p>

<h1 align="center">My-Skydive</h1>

<p align="center">
  <strong>Open-source, ultra-clean Windows alternative to OpenAI Skydive.</strong><br/>
  Powered by <b>Gemini Live</b> (`gemini-4-live`) with Set-of-Marks DPI grid pointing, click-through screen overlays, Windows UI Automation, real action verification, and a tiny transparent floating pill.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4?style=flat-square&logo=windows" alt="Windows" />
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/model-Gemini%204%20Live-38bdf8?style=flat-square" alt="Gemini 4 Live" />
  <img src="https://img.shields.io/badge/license-MIT-22c55e?style=flat-square" alt="MIT License" />
</p>

---

## Live Demo

<p align="center">
  <img src="demo.gif" alt="My-Skydive Demo" width="90%" />
</p>

> If you find **My-Skydive** useful, consider giving it a ⭐ on GitHub!

---

## Why My-Skydive?

Most open-source Skydive clones are either **macOS-only**, **too heavy**, or suffer from **inaccurate clicking**, **false "done" claims**, and **ugly console windows**. **My-Skydive** combines the strongest ideas from the community into a lean, hackable Python agent built specifically for **Windows**:

| Feature | My-Skydive |
| --- | --- |
| **Tiny Transparent Pill HUD** | Smooth stadium-capsule pill (`224×42`), draggable, auto-fading caption bubble |
| **Silent Background Launch** | Runs via `pythonw.exe` + `Start-MySkydive.vbs` (zero console window clutter) |
| **Click-Through Visual Annotations** | Circles, boxes, arrows & floating labels drawn directly over any app (`WDA_EXCLUDEFROMCAPTURE`) |
| **DPI-Exact Set-of-Marks Grid** | Subtle `0.1–0.9` coordinate grid rendered *only* on frames sent to the model — invisible to you, accurate for the AI |
| **Windows UI Automation** | `list_ui_elements` & `click_ui_element` click real button centers instead of guessing pixels |
| **Real Action Verification** | `launch_app`, `open_url`, `close_window`, and `close_browser_tab` verify state changes before claiming success |
| **Silent Text-First or Live Voice** | Starts muted with crisp live captions on screen; toggle **🔇 / 🔊** anytime with instant barge-in |
| **Self-Learning Memory** | `remember_lesson` saves user corrections to `lessons.json` and injects them on every future session |
| **No Endless Confirm Popups** | Fast, decisive execution (e.g., opens Chrome `--profile-directory=Default` & snaps windows side-by-side) |
| **Arabic & English Ready** | Full Unicode typing via clipboard paste + natural Arabic/English captions & voice |

---

## Quick Start (3 Steps)

### 1. Clone & install dependencies
```powershell
git clone https://github.com/vvmohamed21/my-skydive.git
cd my-skydive
pip install -r requirements.txt
```

### 2. Add your Gemini API key
Get a free key from [Google AI Studio](https://aistudio.google.com/apikey), then create a `.env` file in the project root:
```env
GEMINI_API_KEY="YOUR_API_KEY_HERE"
```

### 3. Run!
- **Silent background mode (recommended):** double-click **`Start-MySkydive.vbs`**
- **Debug / console mode:** double-click **`Start-MySkydive.bat`** (or `python app.py`)

> **Emergency stop:** click **`✕`** on the floating pill or press **`Esc` twice**.

---

## Example Commands
- *"Open Camera on the left and Paint on the right"*
- *"Take a photo"* (uses `camera_take_photo` — UI Automation shutter / `Space`)
- *"Draw a circle around the search button"*
- *"Open YouTube"* (opens directly in Chrome Default profile without pausing on account pickers)
- *"Close the current tab"* (verifies title changed before confirming)
- *"Next time I ask for X, do Y instead"* (saved automatically to `lessons.json`)

---

## Configuration (Optional)
| Env Variable | Default | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(required)* | Your Google AI Studio API key |
| `SKYDIVE_MODEL` | `gemini-4-live` | Gemini Live model ID |
| `SKYDIVE_SCREEN_FPS` | `1.0` | Live screen frame rate sent to the model |
| `SKYDIVE_VOICE` | `0` | Set `1` to start with voice output enabled (default is silent on-screen captions) |

---

## Project Structure
- `app.py` — Gemini Live full-duplex async engine, tool router, single-instance mutex & double-Esc stop
- `tools.py` — Fast Windows desktop automation, Set-of-Marks grid capture, UI Automation & verified actions
- `overlay.py` — Per-Monitor DPI-aware transparent pill HUD, caption bubble & click-through drawing canvas
- `memory.py` — Persistent self-learning `lessons.json` store
- `Start-MySkydive.vbs` — Zero-console background launcher
- `Start-MySkydive.bat` — Console launcher for debugging

---

## Safety Disclaimer
> **Use at your own risk.** My-Skydive grants an AI model direct control over your Windows mouse, keyboard, applications, URLs, and PowerShell **without per-step confirmation dialogs**. Press **`Esc` twice** or click **`✕`** on the pill at any time to stop immediately. Never commit your `.env` file or API keys.

---

## Inspiration & Credits
Built from scratch in Python for Windows, inspired by the open-source Skydive ecosystem including [Freefall](https://github.com/walidboulanouar/freefall) (MIT), [DeskDive](https://github.com/lymvista/DeskDive) (Apache-2.0), and [Opensky](https://github.com/saadkamal/opensky) (MIT).

## License
[MIT](LICENSE) © 2026 [vvmohamed21](https://github.com/vvmohamed21)

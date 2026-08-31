# 🎭 Realtime Emotion Analyzer

Real-time facial emotion recognition from a webcam feed, with a modern glass-panel
HUD overlay, session statistics, and an emotion history graph — built with
**DeepFace**, **YuNet**, and **MediaPipe**.

![Python](https://img.shields.io/badge/python-3.9%20--%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)

<p align="center">
  <img src="assets/dashboard.png" alt="Live analysis dashboard" width="100%">
</p>

<details>
<summary>Startup screen (shown while the camera connects and models load)</summary>
<p align="center">
  <img src="assets/startup.png" alt="Startup / loading screen" width="70%">
</p>
</details>

> **Just want to run it?**
> Download the ZIP, double-click **`kur.bat`** once, then **`calistir.bat`**.
> No Python setup, no pip commands — see [Installation](#installation).

## Features

- **Real-time emotion detection** for 7 emotions (happy, sad, angry, fear, surprise,
  neutral, disgust) using [DeepFace](https://github.com/serengil/deepface)
- **Accurate face detection** via OpenCV's YuNet ONNX model, with automatic
  fallback to Haar cascades if the model is unavailable
- **False-positive suppression**: a MediaPipe Face Landmarker blendshape check
  cross-validates the "happy" prediction against actual smile strength, and an
  EMA + confidence-margin filter prevents label flicker between frames
- **Face quality gating**: sharpness, lighting, size, and pose are scored before
  a frame is sent to the model, with live feedback on what to fix
- **Non-blocking pipeline**: capture, face detection, and DeepFace inference all
  run on separate threads so the UI stays smooth regardless of model latency
- **Resilient camera handling**: the window opens immediately; if the camera
  fails to open, an in-window diagnostic screen explains why and auto-retries
  as soon as a device becomes available (no more silent console-only failures)
- **Session analytics**: live emotion distribution panel and a 100-frame
  emotion history chart
- **Screenshot capture, mirror mode, and session reset**, all via hotkeys
- **One-click setup**: `kur.bat` builds an isolated environment, installs every
  dependency and warms the model cache; `calistir.bat` runs it — and falls back
  to running the setup itself if the packages are missing

## How it works

```
Webcam / video file
      │
      ▼
YuNet face detection ──► face tracker (IoU matching + EMA smoothing)
      │
      ▼
Face quality gate (sharpness / lighting / size / pose)
      │  (only proceeds if the face is good enough to trust)
      ▼
DeepFace CNN (emotion) ──┐
                         ├─► calibration (MediaPipe smile cross-check)
MediaPipe Face Landmarker┘        │
                                   ▼
                     EMA smoothing + confidence-margin gate
                                   │
                                   ▼
                      HUD overlay + session history
```

Capture, face detection, and the DeepFace worker each run on their own thread,
so a slow model inference never blocks camera reads or UI rendering.

## Requirements

- Windows 10/11 (uses DirectShow/Media Foundation for camera access and a
  Win32 call to fix the window title; the core pipeline is otherwise
  cross-platform)
- Python **3.9 – 3.12**, 3.12 recommended — but you don't have to pick one
  yourself: `kur.bat` finds a suitable interpreter, and tells you where to get
  one if none is installed
- A webcam (or a video file, see [Usage](#usage))
- ~1 GB of disk space and an internet connection for the first setup
  (TensorFlow and the model weights)

## Installation

### Windows — one-click setup (recommended)

No Python experience required. Three steps:

1. **Get the project.** Click the green **Code** button at the top of this page
   → **Download ZIP**, then right-click the ZIP → *Extract All* (put it
   somewhere simple, like `C:\duygu-analizi` or your Desktop).
   Prefer git? `git clone https://github.com/mrctnd/realtime-emotion-analyzer.git`
2. **Double-click `kur.bat`.** It creates an isolated `.venv` environment,
   installs every dependency into it, and pre-downloads the emotion model so
   the first launch is fast. Nothing is installed system-wide and your other
   Python projects are untouched. Expect 5–15 minutes on the first run.
3. **Double-click `calistir.bat`.** The app opens.

That's it. A few things the scripts handle for you:

| Situation | What happens |
|---|---|
| Python isn't installed | `kur.bat` stops with the exact download link and the one checkbox you must tick during Python's installer (*Add python.exe to PATH*) |
| You have several Python versions | The right one (3.12 → 3.9) is picked automatically |
| You skipped `kur.bat` | `calistir.bat` notices the missing packages and runs the setup itself |
| Setup was interrupted | Just run `kur.bat` again — it resumes and only installs what's missing |
| You already installed the packages globally | `calistir.bat` detects and uses that interpreter, no `.venv` needed |

To update later, download/pull the new version and run `kur.bat` once more.

### Manual install (any OS, or if you prefer a shell)

```bash
git clone https://github.com/mrctnd/realtime-emotion-analyzer.git
cd realtime-emotion-analyzer

python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate    # macOS / Linux

pip install -r requirements.txt
python duygu_analiz.py
```

## Usage

Double-click `calistir.bat`, or from a terminal:

```bash
calistir.bat            # Windows — uses the environment kur.bat created
python duygu_analiz.py  # if you installed the packages yourself
```

Both accept the same flags — `calistir.bat` passes everything straight
through, e.g. `calistir.bat --kamera 1`.

| Flag | Description | Default |
|---|---|---|
| `--kamera INDEX` | Camera index to use | `0` |
| `--kaynak PATH` | Play a video file instead of a live camera | — |
| `--genislik WIDTH` | Requested capture width | `1280` |
| `--yukseklik HEIGHT` | Requested capture height | `720` |
| `--ayna-kapali` | Start with mirror mode off | mirror on |
| `--kamera-tara` | Scan and list all working camera indexes, then exit | — |

No webcam handy? Test the full pipeline against a video file:

```bash
calistir.bat --kaynak sample.mp4
```

### Controls

| Key | Action |
|---|---|
| `Q` / `Esc` | Quit |
| `S` | Save a screenshot to `screenshots/` |
| `M` | Toggle mirror mode |
| `H` | Toggle the emotion history graph |
| `R` | Reset session statistics (or reconnect the camera, on the error screen) |

## Project structure

```
.
├── kur.bat              # One-click setup: venv + dependencies + model cache
├── calistir.bat         # Launcher: finds a working Python (or installs it all) and runs the app
├── duygu_analiz.py      # Main application (capture, inference, UI — single file)
├── requirements.txt
├── models/
│   ├── face_detection_yunet_2023mar.onnx
│   ├── face_landmarker.task
│   └── README.md        # Model sources & checksums
└── assets/              # README screenshots
```

## Troubleshooting

**"Python bulunamadi" / setup can't find Python**
Install Python 3.12 from
[python.org](https://www.python.org/downloads/release/python-3129/) — on the
installer's first screen, tick **Add python.exe to PATH** before clicking
*Install Now*. Then run `kur.bat` again.

**Setup fails while installing packages**
Re-run `kur.bat`; pip resumes and only fetches what's missing. If it keeps
failing: check your connection (a corporate network or VPN often blocks
PyPI), and make sure your Python is 3.12 or older — TensorFlow/MediaPipe
wheels may not exist yet for the newest releases. As a last resort, delete
the `.venv` folder and run `kur.bat` from scratch.

**Windows SmartScreen / antivirus blocks the `.bat` file**
Right-click the file → *Properties* → tick **Unblock** → *OK*. This happens
to any script downloaded from the internet.

**Window doesn't open at all**
Start the app with `calistir.bat` rather than by running the `.py` directly —
it guarantees the interpreter it uses actually has the dependencies. If you
launched it manually, make sure that exact interpreter has them
(`pip install -r requirements.txt`).

**"Görüntü kaynağı açılamadı" / camera won't open**
The app now shows this as an in-window screen instead of failing silently,
with the same suggestions listed below:
- Close other apps that might be holding the camera (Zoom, Teams, Discord,
  browser tabs with camera access)
- Check Windows Settings → Privacy & Security → Camera → allow desktop apps
- Unplug/replug the USB camera or try a different port
- Try another index: `python duygu_analiz.py --kamera 1`
- Or run `python duygu_analiz.py --kamera-tara` to see which index/backend
  actually works on your machine
- To develop or demo without a camera at all: `--kaynak your_video.mp4`

## A note on language

The on-screen UI text, and most identifiers/comments in the source, are in
**Turkish** (the author's native language) — this is a deliberate choice for
this project. Documentation and this README are in English so the project
remains approachable for a broader audience. Contributions that improve
either are welcome.

## Roadmap

- [ ] Cross-platform camera backend selection (Linux/macOS)
- [ ] Optional headless/API mode for integrating the pipeline elsewhere
- [ ] Export session history (CSV/JSON)

## Credits

- [DeepFace](https://github.com/serengil/deepface) — emotion recognition
- [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) — face detection
- [MediaPipe](https://github.com/google-ai-edge/mediapipe) — face landmarks & blendshapes

## License

MIT — see [LICENSE](LICENSE).

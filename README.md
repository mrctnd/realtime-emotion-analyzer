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
- Python **3.9 – 3.12** (3.12 recommended — MediaPipe/TensorFlow wheels may
  not yet support newer versions)
- A webcam (or a video file, see [Usage](#usage))

## Installation

```bash
git clone https://github.com/<your-username>/realtime-emotion-analyzer.git
cd realtime-emotion-analyzer

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
```

> If you have multiple Python versions installed on Windows and aren't sure
> which one has the dependencies, just double-click **`calistir.bat`** — it
> automatically finds a working interpreter and launches the app.

## Usage

```bash
python duygu_analiz.py
```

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
python duygu_analiz.py --kaynak sample.mp4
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
├── duygu_analiz.py     # Main application (capture, inference, UI — single file)
├── calistir.bat         # Windows launcher: finds a working Python and runs the app
├── requirements.txt
├── models/
│   ├── face_detection_yunet_2023mar.onnx
│   ├── face_landmarker.task
│   └── README.md        # Model sources & checksums
└── assets/              # README screenshots
```

## Troubleshooting

**Window doesn't open at all**
Make sure the interpreter running the script actually has the dependencies
installed (`pip install -r requirements.txt`) — if you have several Python
installs, run with the exact one you installed into, or use `calistir.bat`.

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

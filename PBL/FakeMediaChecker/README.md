# FakeMediaChecker

An offline tool that looks at an image (or a few frames of a video) and reports **how likely it is to have been
manipulated**, as a score from 0 to 100, with a plain-language reason for every number and a heat map showing
*where* it looks suspicious.

It is a **heuristic indicator, not proof**. See [EXPLAIN.md](EXPLAIN.md) for how it works, honest accuracy
numbers and limitations.

Everything runs on your own computer. Nothing is uploaded anywhere.

Project group (PBL 1, Group 18): Vyankatesh Rohokale, Bhoomi Rai, Shreyanshi Singh.

---

## Prerequisites

| Need | Notes |
|---|---|
| Python 3.10 or newer | `python3 --version` to check (developed on 3.13) |
| Internet, first run only | to download the Python packages (numpy, pillow, scikit-learn, flask, opencv) |
| ffmpeg (optional) | only used as a fallback for odd video files and to read video metadata |

Works on macOS and Linux with the scripts below. On Windows use the manual steps in
[Without the scripts](#without-the-scripts).

## Quickstart (3 commands)

```bash
cd FakeMediaChecker      # the folder this README is in
./run.sh                 # creates .venv, installs, starts the GUI and opens your browser
# 3) drop an image onto the page
```

The GUI is at <http://127.0.0.1:5000>. Stop it with `Ctrl+C`.

Want to see it work straight away, with no files of your own?

```bash
./run_demo.sh            # analyses the bundled sample images, then opens the GUI
```

The samples are in `samples/` (an untouched photo, a cloned region, a pasted-in patch, a removed object, a
file tagged "Photoshop") and `samples/reference/` holds the original photo for the offline "reverse search".

Useful options: `PORT=8080 ./run.sh`, `NO_BROWSER=1 ./run.sh`, `./run.sh --reference path/to/known/images`.

## Using the GUI

1. Drop an image or video on the page (JPG, PNG, WebP, BMP, TIFF, MP4, MOV, AVI, MKV, WebM; up to 80 MB).
2. Press **Analyse**.
3. You get:
   - a **gauge** with the 0 to 100 score and a verdict,
   - the **original next to the heat map** (warm colours = regions behind the suspicious signals),
   - a **per-signal breakdown**: score, weight, contribution and a sentence of explanation for each signal,
   - **export**: download an HTML report, download the JSON, or print / save as PDF.

## Using the command line

```bash
source .venv/bin/activate            # once per terminal (created by run.sh)

fmc analyze photo.jpg                          # readable report in the terminal
fmc analyze photo.jpg --heatmap heat.png       # also save the heat-map overlay
fmc analyze photo.jpg --json                   # machine-readable
fmc analyze photo.jpg --reference ./originals  # compare with known/original images (offline)
fmc analyze clip.mp4 --frames 12               # video: sample 12 frames
fmc serve --port 5000 --reference ./originals  # start the GUI yourself
fmc demo --out ./samples                       # rebuild the demo images and analyse them
fmc train -n 100                               # (optional) retrain the small model on synthetic images
```

`--reference DIR` points at a folder of images you trust (originals, an archive of known images). If an
upload is a near-duplicate of one of them, the tool tells you whether it is identical (a re-used image) or an
edited copy, and highlights what changed.

## Without the scripts

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e .                     # add ".[dev]" to get pytest
fmc serve                            # GUI on http://127.0.0.1:5000
```

## Run the tests

```bash
source .venv/bin/activate
pip install pytest
python -m pytest -q                  # about 20 seconds
```

They cover each signal on deliberately edited images, scoring, video input, and the GUI endpoints (upload
limits, wrong file types, corrupt files, local-only access).

## Project layout

```
fmc/signals.py     the six forensic signals
fmc/analyzer.py    combines signals into one score + heat map; image and video entry points
fmc/web.py         local Flask GUI (templates/ and static/ hold the page)
fmc/cli.py         the `fmc` command
fmc/synth.py       synthetic tampered/untampered images and the demo set
fmc/model.py       optional small scikit-learn model (synthetic data)
fmc/online_hook.py disabled-by-default stub for online fact-check lookups
samples/           bundled demo images; samples/reference/ is the reference folder
tests/             pytest suite
```

## Privacy and security

- Analysis is fully offline. The optional online fact-check hook (`fmc/online_hook.py`) is a stub that is
  **switched off**; nothing in this project makes network requests.
- The GUI only answers on `127.0.0.1`; requests with another Host or a cross-site Origin are refused.
- Uploads: allow-listed file types, 80 MB cap, content must really decode as an image or video, the client's
  file name is never used, and temporary files are deleted straight after analysis.

## Troubleshooting

| Problem | Fix |
|---|---|
| `permission denied: ./run.sh` | `chmod +x run.sh run_demo.sh` |
| `Address already in use` | another program uses port 5000 (macOS AirPlay often does): `PORT=8080 ./run.sh` |
| `python3: command not found` | install Python 3.10+ from python.org, then rerun |
| `pip` fails / no internet on first run | connect once so the packages can download; later runs are offline |
| `ModuleNotFoundError: fmc` | activate the venv (`source .venv/bin/activate`) and run `pip install -e .` |
| Video says "Could not read any frames" | convert it to MP4 (`ffmpeg -i in.mov out.mp4`) or install ffmpeg |
| Score looks high for a normal photo | normal for heavily compressed, re-saved or screenshot images. Read the per-signal explanation. This is a heuristic |
| Heat map is just the original | no signal was strong enough to highlight anything |
| Big images look less sensitive | for speed, pixel signals run on an image of at most 1024 px (copy-move on 640 px) |
| "Model probability" is missing | the optional model file is absent; run `fmc train` or ignore it, the main score does not depend on it |

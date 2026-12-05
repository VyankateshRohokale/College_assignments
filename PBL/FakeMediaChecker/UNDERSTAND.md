# UNDERSTAND.md: how FakeMediaChecker really works

Read this after `README.md` (how to run it) and before `EXPLAIN.md` (the panel Q&A). This file is the
"I want to actually understand every line" guide. Everything here was checked against the code in `fmc/`,
the tests in `tests/` and real runs on the bundled `samples/`.

Authors: Vyankatesh Rohokale, Bhoomi Rai, Shreyanshi Singh (PBL 1, Group 18).

Contents

1. [Plain-English summary](#1-plain-english-summary)
2. [The big picture](#2-the-big-picture)
3. [File-by-file tour](#3-file-by-file-tour)
4. [One image, step by step](#4-one-image-analysed-step-by-step)
5. [The signals, the score and the model](#5-the-signals-the-score-and-the-model)
6. [How the GUI talks to the backend](#6-how-the-gui-talks-to-the-backend)
7. [Why this tech stack (and why not the others)](#7-why-this-tech-stack-and-why-not-the-others)
8. [What we would change with more time](#8-what-we-would-change-with-more-time)
9. [Glossary](#9-glossary)
10. [Try it yourself](#10-try-it-yourself)

---

## 1. Plain-English summary

FakeMediaChecker looks at a picture (or a few frames of a video) and answers one question: **"does this file
show the technical traces that editing usually leaves behind?"** It does not understand what is *in* the
picture. It never asks "is this person real?". Instead it runs six small checks (we call them *signals*),
for example "is one patch of the image an exact copy of another patch?" or "does the file say it was saved
by Photoshop?". Each check gives a number between 0 and 1. A fixed formula mixes the numbers into one score from 0 to
100 and a heat map shows *where* the suspicious regions are. Everything runs on your own computer and the
file is deleted right after analysis. The result is a **heuristic hint, not proof**: innocent things (cropping,
re-saving, social-media upload) can raise the score, and a careful forger can keep it low. We measured this
honestly and the numbers are modest (section 5.8).

---

## 2. The big picture

```
 browser (index.html + app.js)                         Python process (Flask, 127.0.0.1 only)
 ─────────────────────────────                         ────────────────────────────────────────
  user drops a file ──POST /──────────────────────────▶ web.py  guard()  (Host/Origin check)
  (app.js checks type/size first)                         │  run(): extension allow-list,
                                                          │  save to a temp dir under a random name
                                                          ▼
                                                      analyzer.analyze(path, reference_index)
                                                          │  video extension?  ── yes ─▶ analyze_video (section 5.9)
                                                          │  no
                                                          ▼
                                                      analyzer.analyze_image
                                                          │
                          signals.load_image ◀────────────┤  decode, read EXIF + JPEG quant tables
                          li.analysis()  ◀────────────────┤  downscale so longest side <= 1024
                                                          ▼
                       ┌───────────── six signals (signals.py) ─────────────┐
                       │ copy_move │ ela │ noise │ jpeg │ metadata │ reference │
                       └──────┬───────────────────────────────────────────┬──┘
                              │ each: score 0..1, weight, text, heat map  │
                              ▼                                           ▼
                  analyzer.combine (noisy-OR) ─▶ score 0..100     build_heatmap (JET overlay)
                  analyzer.verdict_for ─▶ text                    model.predict_proba (7 numbers
                              │                                    ─▶ secondary "model probability")
                              ▼
                        Report object  ──to_dict() / heatmap──▶  index.html (Jinja) renders:
                                                                  gauge, original + heat map,
                                                                  "Why this score" table,
                                                                  export HTML / JSON / print-to-PDF
                                                          temp file deleted when run() returns
```

The same `analyzer.analyze()` is used by the command line (`fmc analyze`, `fmc demo`), by the web GUI and by the
tests. The GUI is only a thin skin over it.

---

## 3. File-by-file tour

All code is in `fmc/` (about 1,200 lines). Tests are in `tests/`.

### `fmc/signals.py` (the heart, ~500 lines)
One function per forensic check. Every check returns a `SignalResult` dataclass:

| field | meaning |
|---|---|
| `name`, `label` | short id (`"ela"`) and display name |
| `score` | 0..1, or `None` = "not applicable" (for example JPEG checks on a PNG) |
| `weight` | how much we trust this signal, fixed by hand in the code |
| `detail` | the plain-language sentence shown in the GUI |
| `heat` | optional float map 0..1 showing where the signal fired |
| `raw` | raw measurements, reused by the ML model |

Key pieces:
- `LoadedImage` and `load_image(source)`: opens a path or raw bytes with Pillow, keeps the format, EXIF dict,
  `info` dict, first 256 KB of raw bytes (to sniff XMP) and the JPEG quantisation tables. `li.analysis()` returns
  the RGB image scaled down so the longest side is at most `ANALYSIS_MAX_SIDE = 1024`.
- `signal_copy_move`, `signal_ela`, `signal_noise`, `signal_jpeg`, `signal_metadata`, `signal_reference`: the
  six signals (section 5).
- Helpers: `_block_mean`, `_upsample`, `_norm`, `_clip01` (turn per-block numbers into a full-size heat map and
  squash values into 0..1); `estimate_jpeg_quality`; `phash`, `hamming`; `ReferenceIndex` (hashes every image in a
  local folder).

### `fmc/analyzer.py` (orchestration and scoring, ~210 lines)
- `analyze(path, reference, ...)`: front door. Rejects missing files (`AnalysisError`), sends video extensions
  to `analyze_video`, everything else to `analyze_image`.
- `analyze_image`: loads, runs the six signals, calls `combine`, adds notes (large image downscaled, PNG skips
  JPEG signals), builds the heat map and the model probability, returns a `Report`.
- `combine(sigs)`: the scoring formula (noisy-OR, section 5.7). `verdict_for(score)`: the three bands.
- `build_heatmap`: merges the per-signal heat maps into one coloured overlay.
- `analyze_video`, `_sample_frames`, `_container_tags`: video support (section 5.9).
- `Report` dataclass with `to_dict()` (JSON for the GUI) and `heatmap_png()`.

### `fmc/model.py` (optional ML, ~110 lines)
- `features(sigs)`: turns the signals' raw numbers into a 7-number vector.
- `train(n)`: builds a synthetic dataset, fits a `GradientBoostingClassifier`, measures held-out and cross-source
  performance, writes `fmc/model/fmc_model.joblib` and `metrics.json`.
- `predict_proba(sigs)`: loads the saved model once (cached) and returns a probability. Returns `None` if the model file is missing.

### `fmc/synth.py` (fake data factory, ~200 lines)
Makes authentic and tampered images on purpose: `splice`, `copy_move`, `retouch` (blur or inpaint) on top of
either a patch of a real sample photo (scikit-learn ships two) or a procedural image. Used for the tests, for the ML
training and for `write_demo_set`, which creates the five files in `samples/`.

### `fmc/web.py` (Flask app, ~110 lines)
`create_app(reference_dir)` with a `before_request` guard, a shared `run(upload)` helper, routes `GET /`,
`POST /` (HTML form) and `POST /api/analyze` (JSON), a 413 handler and an `after_request` that adds security headers (section 6).

### `fmc/templates/index.html`, `fmc/static/app.js`, `fmc/static/app.css`
The page. The template renders the gauge, the side-by-side images, the signal table and the export buttons. `app.js`
checks the file client-side, animates the gauge and builds the HTML/JSON downloads. No framework, no build step.

### `fmc/cli.py`
`fmc analyze FILE [--reference DIR] [--heatmap out.png] [--json] [--no-model]`, `fmc serve`, `fmc train`, `fmc demo`.

### `fmc/online_hook.py`
A deliberately **disabled stub** (`ENABLED = False`) where an online reverse-image or fact-check service could be
plugged in later. It would only ever send the 64-bit hash, never the image. It is called from `signal_reference`
via `maybe_lookup`, which returns `None` unless somebody turns it on.

### `tests/`
`test_signals.py` checks the maths and behaviour (noisy-OR arithmetic, clone detected, untouched photo has no clone,
Photoshop tag found, reference matching, hash survives resize, PNG skips JPEG signal, corrupt input raises, video works).
`test_gui.py` checks the page, headers, uploads, bad extensions, fake images, size limit, filename never used,
foreign Host and cross-site POST refused. `conftest.py` builds the demo images once per test run. 24 tests pass.

### Scripts
`run.sh` creates `.venv`, installs and starts the GUI. `run_demo.sh` runs `fmc demo` in the terminal, then starts
the GUI with `samples/reference` loaded.

---

## 4. One image analysed step by step

We follow `samples/edited_clone.jpg` (a 512x384 photo of a pagoda in which an 96x88-pixel patch of the upper-left
was copied to the lower right, saved as JPEG quality 92). We run it **with** the reference folder, as
`fmc analyze samples/edited_clone.jpg --reference samples/reference` does.

1. **Entry.** `cli.cmd_analyze` calls `analyzer.analyze`. (In the GUI the path is the same except that
   `web.run` first saves the upload to a temporary folder under a random name.)
2. **Dispatch.** `.jpg` is not in `VIDEO_EXT`, so `analyze_image` runs.
3. **Load.** `signals.load_image` opens the file with Pillow. Format = `JPEG`. EXIF dict is empty. The JPEG
   quantisation table is read from `im.quantization`.
4. **Resize check.** Longest side 512 is under 1024, so `li.analysis()` returns the image unchanged. It is also under
   `COPY_MOVE_MAX_SIDE = 640`, so copy-move runs at full size.
5. **Six signals run** (order in the code: copy_move, ela, noise, jpeg, metadata, reference). Real output:

   | signal | score | weight | contribution (weight x score) | what it saw |
   |---|---|---|---|---|
   | Copy-move | 1.00 | 0.90 | 0.900 | 1058 near-identical 16 px blocks share the offset (364, 178) px |
   | ELA | 0.00 | 0.30 | 0.000 | most-changed blocks only 2.0x the typical error: nothing stands out |
   | Noise | 0.00 | 0.20 | 0.000 | no region with an odd noise level |
   | JPEG grid | 0.00 | 0.30 | 0.000 | 7% of regions off-grid, periodicity 0.22: nothing unusual |
   | Metadata | 0.08 | 0.45 | 0.036 | JPEG has no EXIF at all (mild hint) |
   | Reference | 0.85 | 0.80 | 0.680 | near-duplicate of `original.jpg` (hash distance 6) but 4.1% of the area differs |

6. **Combine.** `combine` multiplies `(1 - contribution)` for all signals:
   `0.1 x 1.0 x 1.0 x 1.0 x 0.964 x 0.32 = 0.0309`, so score = `100 x (1 - 0.0309) = 96.9`, shown as **97**.
   `verdict_for(97)` is "Strong signs of possible manipulation".
7. **Heat map.** `build_heatmap` takes each signal whose score is at least 0.15 (copy-move and reference here), keeps
   the strongest value per pixel, blurs it, applies the JET colour scale and blends it over the photo. Both the
   source patch and the pasted patch glow.
8. **Model.** `model.predict_proba` feeds 7 numbers to the gradient-boosting model and returns 0.95. This is
   shown as a secondary chip and does **not** change the 97.
9. **Output.** The CLI prints the table. The GUI renders `index.html` with `report.to_dict()`, the original and the
   heat map as base64 images.

Without the reference folder (what the GUI does when started without `--reference`) the reference signal is `n/a`, and the
score is `100 x (1 - 0.1 x 0.964) = 90`. That is the 90 you see in the browser. The clone alone is enough to cross the "strong" line at 60.

---

## 5. The signals, the score and the model

Every signal outputs a score from 0 (nothing suspicious) to 1 (very suspicious). The thresholds below are our own choices,
found by trying the signals on the demo and synthetic images. They are not laws of physics.

### 5.1 Error Level Analysis, ELA (`signal_ela`, weight 0.30)

**Idea.** JPEG throws away detail every time it saves. If you re-save a picture, areas that were already
compressed change little, while areas that were pasted in or edited recently change more. So re-save the image
once more and look at how much each block changes.

**In the code.**
1. Guess the file's JPEG quality (`estimate_jpeg_quality` compares its quantisation table with the standard tables
   for quality 1..100). Re-save at roughly that quality minus 10 (limited to 30..90).
2. `ImageChops.difference` between the original and the re-saved copy, take the maximum over R/G/B.
3. Average over 16x16 blocks (`_block_mean`). `med` = median block error, `p99` = 99th percentile.
4. `ratio = p99 / (med + 0.5)`. `score = clip((ratio - 3) / 8) x clip(p99 / 5)`.

**Tiny example.** `authentic_untouched.jpg`: ratio 5.1, p99 = 11.9, so `(5.1 - 3) / 8 = 0.26` and `p99/5` is above 1, so the score is
0.26 (the 0.26 in its report). If the file's own quality is 70 or lower the score is multiplied by 0.6 because ELA
is less informative on already very lossy files. ELA is skipped for video frames.

**Weakness.** Textured areas and sharp edges naturally have bigger errors, so a high ratio is not proof.

### 5.2 Metadata (`signal_metadata`, weight 0.45)

**Idea.** Files often admit they were edited: the *Software* EXIF tag, an XMP block, or generation parameters.

**In the code.** It gathers text from the EXIF Software tag, from the image `info` dict, and from `CreatorTool` fields
found by a regex in the first 256 KB. Then it adds up evidence:
- names an AI generator (`_AI_TOOLS` regex, or keys like `prompt`/`parameters`): +0.8
- names an editor (`_EDITORS` regex: photoshop, gimp, snapseed, canva ...): +0.55
- Photoshop-style XMP block without a known editor name: +0.3
- modification time differs from capture time by over 60 s: +0.25
- JPEG with no EXIF at all: +0.08 (common after social-media upload, so only a whisper)
- EXIF present but camera make and model missing: +0.1

The total is clipped to 1.

**Tiny example.** `tagged_photoshop.jpg` has Software = "Adobe Photoshop 25.1": 0.55 + 0.1 (no make/model) = **0.65**, contribution
0.65 x 0.45 = 0.29. That alone moves a clean file from 32 to 50.

**Weakness.** Metadata is trivially stripped or forged. Absence proves nothing, and most social apps strip it anyway.

### 5.3 Noise-level inconsistency (`signal_noise`, weight 0.20)

**Idea.** A camera sensor adds a characteristic amount of random noise everywhere in a photo. A patch pasted from another photo brings its own noise level.

**In the code.**
1. Convert to grey and take a one-level **Haar wavelet** diagonal sub-band: for each 2x2 pixel group compute
   `(a - b - c + d) / 2`. This removes smooth image content and leaves mostly noise.
2. Cut it into 16x16 blocks (32x32 image pixels). Estimate noise per block with the robust formula
   `sigma = median(|band|) / 0.6745`.
3. Take logs, compute a robust z-score using the median and the **MAD** (median absolute deviation).
4. Blocks with `|z| > 2.5` are outliers. Find the biggest connected cluster of outlier blocks
   (`cv2.connectedComponentsWithStats`). `score = clip((fraction_of_image - 0.03) / 0.30)`.

**Tiny example.** If the biggest outlier cluster covers 3% of the image or less, the score is 0. At 33% or more it is 1. On the bundled `authentic_untouched.jpg` the outlier region covers 39.6%, so
the score is 1.0 even though the file is untouched. Our best guess is that this flower photo has a sharp
subject and a smooth, blurred background that differ naturally in noise. This is a **false positive** and a good
example of why the final score is only a hint.

**Weakness.** Heavy compression, blur, noise reduction and mixed-lighting scenes all change noise legitimately.

### 5.4 Copy-move detection (`signal_copy_move`, weight 0.90)

**Idea.** A common edit is to hide something by copying another part of the *same* image over it (clone stamp).
A photo almost never contains two large, pixel-level-identical regions. So look for duplicated blocks.

**In the code.**
1. Scale down so the longest side is at most 640 px (big images are slow), grey, light Gaussian blur.
2. Slide a 16x16 window with step 2. Skip flat blocks (`std < 3`). For every other block compute a 2-D **DCT**
   (`cv2.dct`) and keep the top-left 4x4 coefficients = 16 numbers describing the block's coarse pattern.
3. Put the 16-number features in a **KD-tree** (`sklearn.neighbors.KDTree`) and ask for every pair of blocks whose features are within
   radius 14. Drop blocks with more than 400 matches (blank sky and wall match everything).
4. For each matching pair compute the offset between them. Throw away pairs closer than 28 px apart (neighbouring
   blocks are naturally similar).
5. A real clone makes **many pairs share the same offset**. Find the most common offset and keep those pairs, and
   double-check each pair with the mean pixel difference (must be below 6).
6. A real cloned region is a compact 2-D patch. If the matched blocks form only thin lines (an edge or a repeating
   texture) the score is cut to a quarter.
7. `score = clip((matches - 150) / 450)`, times 1 if compact else 0.25.

**Tiny example.** `edited_clone.jpg`: 1058 matching blocks, so `(1058 - 150) / 450 = 2.0`, clipped to 1.0. `authentic_untouched.jpg`: 86 pairs, below 150, so 0.

**Weakness.** It finds exact or near-exact copies. A clone that was rotated, scaled or heavily blurred is missed
(this detector uses no rotation-invariant features). Repeating patterns (windows, tiles, a fence) can fool it, which is why step 6 exists.
Large images are scaled down, which weakens exact duplicates.

### 5.5 JPEG grid and double compression (`signal_jpeg`, weight 0.30)

**Background.** JPEG cuts the image into 8x8 blocks and quantises each one. This leaves a faint "grid" at multiples of 8 px.

**Part (a), grid alignment.** Split the image into 64x64 regions. In each region `_blockiness` measures how the
neighbour-pixel differences repeat with period 8 and which offset (0..7) is strongest. In an unedited JPEG nearly
all regions agree on the offset. A patch pasted at an offset that isn't a multiple of 8 has a different grid.
`grid_score = clip((fraction_of_off_grid_regions - 0.08) / 0.22)`.

**Part (b), double quantisation.** `_double_quant_periodicity` takes DCT coefficients of every 8x8 block, divides by the
quantisation step and looks at the histogram of the results. A picture compressed twice with different
qualities leaves a comb-like pattern (some bins over-full, neighbours emptier). The code measures how
uneven neighbouring bins are. `dq_score = clip((periodicity - 0.5) / 1.2)`.

**Final.** `score = max(grid_score, 0.6 x dq_score)`. The 0.6 reduces trust in part (b) because innocent
re-saves also double-compress. Not applicable to non-JPEGs.

**Tiny example.** `edited_splice.jpg` has periodicity 2.28, so `dq_score = clip((2.28 - 0.5) / 1.2) = 1` and the signal scores 0.6.
That is the only signal that fires on the splice and it contributes 0.18.

### 5.6 Offline "reverse search" against a reference folder (`signal_reference`, weight 0.80)

**Idea.** If you already have the original picture, compare the suspect against it.

**Perceptual hash (`phash`).** Shrink the image to 32x32 grey, take the DCT, keep the top-left 8x8 coefficients (64
numbers), set each bit to 1 if the coefficient is above the median. The result is a 64-bit fingerprint that stays almost the same
after resizing or recompression (a test checks that the distance stays at 8 or below). `hamming(a, b)` counts the differing bits.

**In the code.** `ReferenceIndex` hashes every image in the folder once. For the suspect image find the nearest hash.
- distance > 10: not related, score 0.
- otherwise compare the two images at 128x128: the blurred absolute difference, and the share of pixels differing by more than 35.
  - under 1% different: "visually identical", score 0.15 (a re-used image, not an edited one).
  - 1% to 50%: "likely an edited version of a known image", score **0.85**.
  - above 50%: 0.5.
- This signal also provides its own heat map (where it differs from the original).

**Tiny example.** `edited_clone.jpg` vs `reference/original.jpg`: distance 6, 4.1% of the area differs, score 0.85.

**Weakness.** It can only recognise images you put in the folder. It is not Google Lens. A reference
folder of one photo can only help for that one photo.

### 5.7 How the signals become one score (`analyzer.combine`)

```
contribution_i = weight_i x score_i
final score    = 100 x (1 - (1 - c_1) x (1 - c_2) x ... x (1 - c_n))
```

This is called **noisy-OR**: think of each signal as an independent "alarm" that goes off with probability
`c_i`, and the score is the chance at least one alarm goes off. Properties (and tested in `test_noisy_or_combination`):
- one very strong signal can dominate (copy-move at 1.0 x 0.9 = 0.9 already gives 90),
- several weak signals add up,
- a signal that is `n/a` (score `None`) contributes 0 and is simply left out,
- it can never exceed 100.

Verdict bands (`verdict_for`): under 35 "No strong signs", 35 to 59 "Some suspicious signals", 60 and above "Strong signs".

**Honest caveat.** The weights (0.9, 0.8, 0.45, 0.3, 0.3, 0.2) were chosen by hand based on how reliable each
signal seemed, not fitted to data, so the 0..100 number is a *ranking-style score*, not a calibrated probability. "70" does
not mean "70% chance it is fake".

**Example of the blend on a clean photo.** `authentic_untouched.jpg` contributions are 0.079 (ELA), 0.200 (noise), 0.042
(JPEG), 0.036 (metadata): `1 - 0.921 x 0.8 x 0.958 x 0.964 = 0.32`, so **32**. That sits just below the 35 line mainly because of the noise false positive described above.

### 5.8 The ML model and what the measured numbers honestly mean (`model.py`)

**What it is.** A small `GradientBoostingClassifier` (150 trees, depth 3) from scikit-learn. It sees **7 numbers**
taken from the pixel signals (ELA ratio and p99, noise outlier fraction, copy-move score and log match count,
JPEG off-grid fraction and periodicity). It does **not** see metadata. Its output is shown as the "synthetic-data
model" chip and does **not** change the 0..100 score.

**Training data.** There is no big real dataset on this laptop, so `synth.py` makes one: authentic images (a patch of one of two
sample photos or a procedural image, JPEG-saved once, 30% re-saved innocently) and tampered ones (splice, copy-move, or
retouch by blur / inpainting, then re-saved as JPEG).

**Measured numbers** (`fmc/model/metrics.json`):

| test | n | model accuracy | model AUC | rule-based AUC |
|---|---|---|---|---|
| held-out, mixed sources | 180 | 0.76 | 0.80 | 0.64 |
| train on procedural images, test on photos | 300 | 0.56 | 0.58 | 0.61 |
| train on photos, test on procedural images | 300 | 0.53 | 0.59 | 0.67 |

Share flagged by the model on the held-out set: 19% of authentic images (false alarms), copy-move 82%, splice 69%, retouch 60%.

**How to read this.**
- **AUC** is the chance that a random tampered image gets a higher score than a random untouched one. 0.5 = coin flip, 1.0 = perfect.
  So 0.64 for the rule-based score is only a little better than guessing.
- The 0.80 is on images that look like the training data. When the *kind* of image changes (photos vs procedural), the model
  falls to about 0.58 to 0.59. That is what "does not generalise" looks like, and it is the realistic expectation for a model trained on synthetic data.
- The rule-based "accuracy 0.65" uses the best threshold picked on the very same data, which is optimistic.
- The data is synthetic and small, the tamper types are only three, and it is not a real-world benchmark. We did not
  evaluate on public forgery datasets.

**Why accuracy is modest.** (1) Classical signals each catch only one kind of edit: clones are caught well, but a splice
that was re-compressed (like `edited_splice.jpg`, which scores 21) leaves almost no trace. (2) Innocent processing
makes the same traces, so authentic images get flagged about one time in five. (3) Weights are hand-set, not learned.
(4) Evaluation is on synthetic images. This is why the GUI and docs always say "heuristic, not proof".

### 5.9 Video (`analyze_video`)

Eight frames spread evenly across the clip are read with OpenCV (`cv2.VideoCapture`); if that fails and `ffmpeg` is installed, it extracts frames instead.
Each frame is run through only **copy-move, noise and reference** (ELA and JPEG are skipped because video codecs create compression
noise that looks like manipulation). Per-frame scores are combined as `0.6 x max + 0.4 x mean`. Container tags (encoder, software) are read with `ffprobe`
if available and scored with the metadata rules; the two parts are merged with noisy-OR. The heat map shown is the most suspicious frame. The
model is not used. Video results are much less reliable than image results, and the page says so.

---

## 6. How the GUI talks to the backend

**Routes** (`web.py`)

| route | does |
|---|---|
| `GET /` | shows the upload page |
| `POST /` | the HTML form posts here; runs the analysis and re-renders the page with the result (gauge, original + heat map as base64 images, signal table) |
| `POST /api/analyze` | same analysis but returns JSON (including `heatmap_jpeg_base64`); handy for scripts and used by the tests |

**Client side (`app.js`).** Checks the file type and size before upload, supports drag-and-drop, animates the gauge,
and builds the exports: HTML (inlines the CSS), JSON, and "Print / save as PDF" via the browser print dialog.

**Safety, in the order a request meets it**
1. **Bound to localhost.** `fmc serve` runs Flask on `127.0.0.1` only, so other computers on the network cannot reach it.
2. **Host check** (`guard`). A request whose Host header is not `127.0.0.1`, `localhost` or `[::1]` gets 403. This defends against *DNS rebinding* (a web page tricking your browser into talking to a local server).
3. **Origin check.** A POST from another site's origin gets 403. This blocks cross-site request forgery.
4. **Size cap.** `MAX_CONTENT_LENGTH` is 80 MB and the 413 handler gives a clean error.
5. **Extension allow-list** (`ALLOWED`), then the bytes must actually decode as an image or video. A text file renamed `.jpg` gets "Could not read image" (HTTP 422).
6. **The client's file name is never used.** The upload is saved as `uuid4().hex + extension` inside `tempfile.TemporaryDirectory()`, which is deleted as soon as `run()` finishes, so files do not pile up and path tricks (`../../x`) are impossible.
7. **Reference folder fixed at start-up** (`create_app(reference_dir)`), so a web user cannot point the server at arbitrary folders.
8. **Response headers** (`after_request`): `Content-Security-Policy` (only own scripts and styles, no framing), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Cache-Control: no-store`.
9. Jinja auto-escapes text, so a malicious file name or tag cannot inject HTML.

`tests/test_gui.py` checks each of these.

**Known small rough edge.** The message for a non-image file includes a Python detail ("cannot identify image file <_io.BytesIO ...>"). It is safe but not pretty.

---

## 7. Why this tech stack (and why not the others)

We were a three-person, one-semester team with laptops (no GPU) and no labelled forgery dataset. That shaped every choice.

### Python + NumPy + Pillow + OpenCV + scikit-learn
The actual dependencies are in `pyproject.toml`: `numpy`, `pillow`, `scikit-learn`, `flask`, `opencv-python-headless`.
- **Why Python.** Free, runs everywhere, and the image and ML libraries we needed already exist. Fast to experiment, which matters when thresholds
  are found by trial.
- **Why Pillow *and* OpenCV.** They do different jobs. Pillow gives easy access to what we need for forensics: the **JPEG quantisation tables**
  (`im.quantization`), EXIF, the format, and re-saving at a chosen JPEG quality (ELA). OpenCV does not expose quantisation tables. OpenCV supplies the fast
  numeric pieces: `cv2.dct`, Gaussian blur, connected components, inpainting for the synthetic data, the colour map for heat maps and video reading.
  Using only OpenCV would lose the JPEG internals. Using only Pillow/NumPy would make DCT, blur and video handling longer and slower.
  The headless build avoids dragging in a desktop GUI toolkit.
- **Why not MATLAB.** Much of the image-forensics research code is written in it, but it needs a licence, cannot be shipped as a free
  open-source tool and is harder to wrap in a web UI. Honest downside: we lose ready-made research code.
- **Why not C++/Java.** Faster at run time, but slower to write and change. Honest downside: our pure-Python block loops are slow (the copy-move
  double loop calls `cv2.dct` for tens of thousands of blocks), so we limit pixel signals to 1024 px and copy-move to 640 px. That costs sensitivity on large images (the report says so in a note).

### Classical forensic signals vs a deep-learning detector
- **The alternative.** Train a CNN or transformer (for example Xception, EfficientNet, a Vision Transformer) to classify real vs fake, as most deepfake detectors do.
- **Why we did not.**
  - **Data.** These need tens of thousands of labelled images (FaceForensics++, CASIA, DFDC style datasets). They are large, mostly licensed or request-only, and we had none.
  - **Compute.** Training needs a GPU for hours or days. We had laptops.
  - **Generalisation.** A detector trained on one generator or one editing tool often drops sharply on the next one. Our own measured drop from 0.80 to 0.58 AUC on a *tiny* model shows the same problem in miniature.
  - **Explainability.** A neural network says "87% fake" and cannot say why. Our system shows which signal fired and where. That is easy to defend in front of faculty.
  - **Different targets.** Most deepfake detectors look at faces and AI-generated content. Our focus is classic edits: clone, splice, retouch, re-save.
- **Honest downside.** A well-trained deep model would almost certainly beat our accuracy on the kinds of fakes it was trained on, and it is the only approach with a real chance against AI-generated images. Ours is weak against those and says so.

### Local and offline vs cloud or third-party APIs
- **The alternative.** Upload the image to a service (reverse image search, a fact-check API, a hosted detection model).
- **Why local.** **Privacy.** The photos people want checked are often personal or sensitive, and uploading them leaks them. Also no API keys, no cost, no rate limits, and it works without internet (except the first install).
- **Honest downside.** No real reverse-image search. We cannot find the original of a viral photo on the internet. Only a local reference folder works. That is why `online_hook.py` exists as a clearly disabled stub: if added later it would send only a hash, and only with consent.

### Flask vs FastAPI vs Streamlit vs React
- **Flask (chosen).** One small dependency, server-rendered Jinja page, about 100 lines, no build step. It gave us full control over
  the localhost guard, security headers and the exports, which are the parts we care about.
- **FastAPI.** Better for typed, async, high-traffic APIs. We have one user on one machine, so its extras buy nothing, and it adds a server (uvicorn) to install.
- **Streamlit.** The fastest way to a demo, but less control over headers, request checks, layout and exports, and it runs its own server model that is harder to lock down.
- **React (or another SPA).** Needs Node, a bundler and a separate API. Far too heavy for one page. Honest downside of our choice: the page is plain JavaScript, less fancy, and Flask's built-in development server handles one request at a time per thread, fine for a local tool but not for a public website.

### scikit-learn gradient boosting vs a neural network or logistic regression
Only 7 numeric features and a few hundred rows: a tree ensemble handles this well, trains in seconds and needs no GPU. scikit-learn was already a dependency for the `KDTree` in copy-move. A neural net would overfit this tiny synthetic set. Logistic regression would miss the non-linear interactions between signals. Honest downside: as measured, it does not generalise across image types.

### Hand-set noisy-OR vs a learned combiner
Noisy-OR can be recomputed on paper (the GUI prints the formula), one strong signal can dominate, and a missing signal is simply skipped.
A learned combiner would need real labelled data we do not have. Honest downside: the weights are our judgement, so the score is not a calibrated probability.

---

## 8. What we would change with more time

1. **Real evaluation.** Run on public forgery datasets (for example CASIA v2, Columbia, CoMoFoD for copy-move) and report precision and recall per tamper type instead of synthetic-only numbers.
2. **Fit the weights** (and thresholds) on that real data, and calibrate the score so that it is closer to a true probability.
3. **Stronger copy-move.** Use rotation- and scale-invariant keypoints (SIFT or ORB, with RANSAC) so rotated or resized clones are found, and speed up the block loop.
4. **Better splice detection.** Add camera-fingerprint (PRNU) and CFA-demosaicing consistency checks, which survive re-compression better than ELA.
5. **AI-generated image signals.** A small trained model on frequency-domain artefacts, clearly labelled as a separate signal.
6. **Video.** Temporal checks (frame-to-frame consistency, duplicated frames) instead of only per-frame image signals.
7. **Optional online lookup** through `online_hook.py`, with explicit consent and hash-only queries.
8. **Product polish.** A friendlier message for invalid files, a progress bar for slow images, and packaging with `pipx`/a desktop wrapper.

---

## 9. Glossary

- **Manipulation / tampering**: changing an image's content (splice, clone, retouch, object removal).
- **Splice**: pasting a piece of one image into another.
- **Copy-move / clone**: copying part of an image onto another part of the same image.
- **Retouch / inpainting**: smoothing or filling a region (for example, removing an object by filling it from the surroundings).
- **Heuristic**: a rule of thumb that is usually right but gives no guarantee.
- **Signal**: one forensic check producing a 0..1 suspicion score.
- **JPEG**: lossy image format that splits the picture into 8x8 pixel blocks.
- **DCT (Discrete Cosine Transform)**: re-writes a block of pixels as a mix of smooth and detailed patterns. Low-frequency (top-left) coefficients describe the coarse look.
- **Quantisation**: JPEG's rounding step that throws detail away. The **quantisation table** says how coarsely, and that is what "JPEG quality" controls.
- **Double compression**: saving a JPEG, decoding it and saving again. It leaves measurable patterns.
- **ELA (Error Level Analysis)**: re-save at a known quality and look at how much each area changes.
- **EXIF**: metadata stored in a photo (camera, time, software). **XMP**: another, XML-based metadata block (Photoshop uses it).
- **Noise residual**: what remains after removing the smooth image content; mostly sensor noise.
- **Haar wavelet**: a simple way to split an image into smooth parts and detail parts.
- **MAD (median absolute deviation)**: a robust spread measure that outliers do not distort. **z-score**: how many spreads a value is from the middle.
- **Connected component**: a group of touching marked pixels or blocks forming one region.
- **KD-tree**: a data structure for fast "find all points near this point" searches.
- **Perceptual hash (pHash)**: a short fingerprint of how an image *looks*, stable under resizing and recompression. **Hamming distance**: the number of differing bits between two hashes.
- **Heat map**: a colour overlay (warm = suspicious) showing where signals fired.
- **Noisy-OR**: a way to combine independent evidence: `1 - product of (1 - evidence)`.
- **False positive / false negative**: flagging an untouched image / missing a tampered one.
- **AUC (ROC curve)**: chance that a random tampered image scores higher than a random untouched one; 0.5 is guessing.
- **Synthetic data**: images we generated ourselves with known edits, so the label is certain, but they may not behave like real-world edits.
- **Gradient boosting**: an ML method that builds many small decision trees, each correcting the previous ones.
- **DNS rebinding / CSRF**: attacks where a malicious web page makes your browser send requests to a local server. Our Host and Origin checks block them.

---

## 10. Try it yourself

Run these from the project folder after `./run.sh` has created `.venv` (or use `.venv/bin/fmc ...`). Make a prediction first, then run it.

1. **Reference matters.** Run `fmc analyze samples/edited_clone.jpg --no-model` and again with
   `--reference samples/reference`. Expected: about 90, then about 97. Which signal explains the 7-point gap? (Answer: Reference,
   contribution 0.68.)
2. **Metadata alone.** Compare `samples/authentic_untouched.jpg` (32) with `samples/tagged_photoshop.jpg` (50). The pixels are identical; only
   the EXIF differs. Look at the metadata row of each table.
3. **Lose the JPEG signals.** Convert a sample to PNG:
   `python -c "from PIL import Image; Image.open('samples/edited_clone.jpg').save('/tmp/clone.png')"` then `fmc analyze /tmp/clone.png --no-model`.
   Expected: the JPEG-grid signal shows `n/a` and a note says JPEG-specific signals were skipped. Does copy-move still fire? (It should: it works on pixels.)
4. **Break the clone detector.** Open `samples/edited_clone.jpg` in any editor, blur or rotate the pasted patch (lower right) slightly, save it as a
   new JPEG and analyse it. Does the copy-move score drop? Why does rotation hurt a block-matching method? (Section 5.4.)
5. **Why did the splice slip through?** Run `fmc analyze samples/edited_splice.jpg --no-model`. It scores only about 21. Find the one
   signal that fired (JPEG, double-compression periodicity 2.28), then explain why a pasted patch that was re-compressed
   afterwards hides from ELA, noise and copy-move. Then open `samples/edited_splice_heatmap.png` to see what the heat map shows.

Bonus (optional): in the GUI, start with `./run_demo.sh`, drop each file from `samples/` in turn and read the "Why this score" table before looking at the number.
Note: do not run `fmc train` unless you want to overwrite the shipped model files in `fmc/model/`.

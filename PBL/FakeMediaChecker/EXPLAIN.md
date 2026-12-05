# FakeMediaChecker: explanation for the panel

Group 18: Vyankatesh Rohokale, Bhoomi Rai, Shreyanshi Singh. PBL 1, Symbiosis Institute of Technology.

---

## 1. The problem

Edited and recycled images spread on social media faster than anyone can fact-check them. Typical cases:

- a photo with an object removed or a face pasted in,
- a crowd or a flame "cloned" to look bigger,
- an old photo re-posted as if it were new,
- a picture produced by an image generator and passed off as a real photograph.

Most checking tools are either **online** (you upload your image to someone else's server), **manual** (you
have to interpret raw forensic pictures yourself), or **black-box** (a cloud model says "87% fake" without
saying why).

**Our goal:** a tool that runs on your own computer, gives one understandable score, shows *where* it is
suspicious, and explains *every* number so a person can judge it. The score is a lead for a human fact-checker,
never a verdict.

Target users: students, journalists, moderators of community groups, anyone who wants a first-pass check
without uploading the photo.

## 2. Architecture

```
                       +------------------------------+
   image / video  ---> |  Input layer (analyzer.py)   |  JPG PNG WebP ... | MP4 MOV AVI ...
   (file or bytes)     |  load, EXIF, downscale;      |  video: sample N frames with OpenCV
                       |  video -> N sampled frames   |
                       +--------------+---------------+
                                      |
        +-------------+-------------+-+-----------+--------------+-------------+
        |             |             |             |              |             |
  +-----v-----+ +-----v-----+ +-----v-----+ +-----v------+ +-----v-----+ +-----v--------+
  | Copy-move | |   ELA     | |  Noise    | | JPEG grid /| | Metadata  | | Reference    |
  | cloned    | | re-save   | | level     | | double     | | EXIF/XMP  | | pHash match  |
  | blocks    | | error     | | per block | | compression| | editor tag| | (local dir)  |
  +-----+-----+ +-----+-----+ +-----+-----+ +-----+------+ +-----+-----+ +-----+--------+
        |   each returns: score 0..1 (or "n/a"), fixed weight, explanation, heat map
        +-------------+-------------+-------------+--------------+-------------+
                                      |
                       +--------------v---------------+
                       |  Scoring (transparent)       |   score = 100 * (1 - PRODUCT(1 - w_i * s_i))
                       |  + heat-map fusion           |   heat map = strongest regions overlaid on the image
                       +--------------+---------------+
                                      |
                  +-------------------+--------------------+
                  |                                        |
          +-------v--------+                      +--------v---------+
          |  CLI  (fmc)    |                      |  Flask GUI       |  127.0.0.1 only
          |  text / JSON   |                      |  gauge, heat map,|  safe uploads, export
          +----------------+                      |  breakdown       |
                                                  +------------------+

   Optional side path: a small scikit-learn model (trained on synthetic images) prints a second
   "model probability". It does NOT change the main score.
```

Why this shape: each forensic cue is independent and fails in different ways, so we keep them as separate
signals and combine them with a simple rule anyone can recompute by hand.

## 3. One analysis, end to end

We take `samples/edited_clone.jpg`: a real photo where a 96 x 88 px patch was copied to another spot and
saved as JPEG. We also point the tool at `samples/reference/`, which holds the unedited original.

1. **Load.** The file is decoded; EXIF and the first bytes of the file are kept (for XMP tags); the JPEG
   quantisation tables are read. The image is at most 1024 px wide so no downscale is needed.
2. **Copy-move.** The image is cut into 16 x 16 px blocks every 2 px. Each block is summarised by a few
   low-frequency DCT numbers. Blocks with nearly the same numbers are paired up, and each pair "votes" for the
   shift between the two blocks. **1058** pairs vote for the same shift (364, 178) px, the pairs are verified
   against the actual pixels and form a compact 2-D patch (not a thin line), so the signal says 1.00.
3. **Other signals.** ELA 0.00, noise 0.00, JPEG grid 0.00, metadata 0.08 (no EXIF at all). Nothing else is
   suspicious, which is honest: the clone was copied from the same photo, so noise and compression match.
4. **Reference match.** The perceptual hash of the image is within distance 6 of `original.jpg` in the
   reference folder, but 4.1 % of the pixels differ, so: "likely an edited version of a known image", 0.85.
5. **Score.** contributions = weight x score: copy-move 0.9 x 1.00 = 0.90; metadata 0.45 x 0.08 = 0.036;
   reference 0.8 x 0.85 = 0.68; the rest 0.
   `score = 100 x (1 - (1-0.90)(1-0.036)(1-0.68)) = 100 x (1 - 0.1 x 0.964 x 0.32) = 96.9`, shown as **97**.
6. **Heat map.** The pixels behind the two cloned patches (and the changed area vs the reference) are painted
   red/yellow over the image, shown next to the original.
7. **Output.** Gauge, verdict "Strong signs of possible manipulation", the per-signal table with the sentence
   for each signal, and export buttons (HTML / JSON / PDF).

## 4. How each signal works (plain words)

| Signal | Idea in one line | What it is good at | Common innocent causes of a false alarm |
|---|---|---|---|
| **Copy-move** | If a region was cloned, many blocks inside it have an exact twin elsewhere in the same picture, all shifted by the same amount. | Cloned crowds, hidden objects, duplicated patches. | Repeating patterns (windows, tiles, fences), flat regions, symmetry. |
| **Error Level Analysis (ELA)** | Re-save the JPEG at a slightly lower quality and look at how much each region changes; regions with a different editing history react differently. | Pasted or retouched areas in otherwise uniformly compressed pictures. | Sharp edges and textures always change more; low-quality files; screenshots. |
| **Noise inconsistency** | Every camera adds a typical amount of fine noise. A pasted or blurred region often has a different noise level than the rest. | Spliced regions from another camera, smoothed-out (airbrushed) areas. | Sky vs foliage naturally differ; denoising; JPEG smoothing. |
| **JPEG grid / double compression** | JPEG works on 8 x 8 pixel blocks. If part of the image sits on a different 8 x 8 grid, or the numbers show the "compressed twice" fingerprint, it was probably moved or re-saved. | Pasted patches, crops, re-saved files. | Any ordinary re-save or social-media upload compresses twice. Treated as a weak hint. |
| **Metadata** | EXIF / XMP may name editing software ("Adobe Photoshop") or an image generator, or show the file was changed after it was shot. | Honest, un-scrubbed files. | Missing EXIF is normal after social-media upload; a Photoshop tag only means it was *processed*, not that the content is false. |
| **Reference match** | A perceptual hash is a 64-bit fingerprint of how an image looks. Compare against a folder of known originals you supply. | Re-used old photos, edited copies of a known image (and shows which area changed). | Different crops or heavy resizing of the same photo may not match. |

Scoring: each signal has a fixed weight (copy-move 0.9, reference 0.8, metadata 0.45, ELA 0.3, JPEG 0.3,
noise 0.2). Weights are higher for cues that rarely fire by accident and lower for cues that fire often on
innocent images. Combining by `1 - product(1 - w x s)` means several weak hints add up while one strong
signal can dominate, and a signal that does not apply (for example the JPEG test on a PNG) is ignored.

Verdict bands: below 35 "No strong signs", 35 to 60 "Some suspicious signals", 60 and above "Strong signs".

## 5. Honest accuracy

We have no large set of real, labelled forgeries, so we measured on **synthetic** images we can label
ourselves: patches of two sample photos plus procedurally drawn images, saved as JPEG; tampered versions had a
splice, a cloned patch, or a retouch (blur / inpaint) followed by a second JPEG save at a random quality.
Authentic images included a 30 % share that were innocently re-saved. 180 held-out images; two further
tests train on one image source and test on the other. Numbers come from `fmc train` (saved in
`fmc/model/metrics.json`).

| Test | Rule-based score | Small ML model |
|---|---|---|
| Held-out, same image mix (n = 180) | AUC 0.64; best-threshold accuracy 65 % | AUC 0.80; accuracy 76 % |
| Train on drawn images, test on photos (n = 300) | AUC 0.61 | AUC 0.58 |
| Train on photos, test on drawn images (n = 300) | AUC 0.67 | AUC 0.59 |

(AUC 0.5 is a coin toss, 1.0 is perfect.)

Per tamper type, held-out, model at 0.5: flags 82 % of copy-move, 69 % of splices, 60 % of retouches, and
wrongly flags 19 % of authentic images.

How to read this honestly:

- **Overall accuracy is modest.** On hard synthetic cases (the edit is followed by a second compression, which
  hides many traces) the rule-based score is only moderately better than chance, and the ML model does not
  transfer between image sources (AUC 0.58 to 0.59). We therefore keep the transparent rule-based score as
  the main output and show the model only as a secondary number.
- **It is reliable for a few specific things:** an exact clone of a textured region (the bundled clone scores
  97 and the signal fired on a 1058-pair match), editor/generator tags in metadata, and near-duplicates of
  images in your reference folder.
- **It misses things.** The bundled `edited_splice.jpg` (a patch pasted in, then recompressed) scores only 21
  and is *missed*. We show that file on purpose.
- These are not real-world accuracy figures. They would change on real forgeries.

## 6. Limitations and false positives

- **Heuristic, not proof.** A high score means "look closer", a low score does not mean "authentic".
- **False positives:** heavy compression, screenshots, re-saves, filters, panoramas, HDR merges, repeating
  patterns, and natural scenes whose regions have very different noise (sky next to grass) can all raise the
  score. About 1 in 5 authentic synthetic images was flagged by the model.
- **False negatives:** careful forgeries, edits followed by heavy recompression or resizing, clones that were
  rotated/scaled/blurred, edits in flat areas (the copy-move step ignores featureless blocks), and
  fully synthetic images from modern generators with no metadata.
- **Not a deepfake detector.** It does not analyse faces, voices or lip-sync, and does not recognise
  generated images by their look.
- **Video is weak.** We sample a few frames and use only copy-move, noise and reference/metadata cues, because
  video codecs create artefacts that look like tampering.
- **Large images** are downscaled for analysis (1024 px; 640 px for copy-move), so small edits can vanish.
- **Ethics:** a wrong "manipulated" label on a genuine photo can harm a real person (an activist, a victim, a
  journalist). Use it to prioritise human review, show the explanation with the score, and never publish the
  number alone as a verdict.

## 7. How it differs from existing tools

| Tool type (examples) | What they do | How ours differs |
|---|---|---|
| Online ELA / forensics sites, browser forensic toolkits | Show raw forensic images; you interpret them. Online ones need you to upload the picture. | We run offline, combine six cues into one score, and explain each in a sentence. |
| Reverse image search (Google Lens, TinEye) | Find where an image appeared on the web. Needs the internet and uploading. | Our reference match is offline and tells you whether the copy is identical or edited and where. (We do *not* search the web.) |
| Cloud deepfake / AI-image detectors | A trained neural network gives a probability, often with no explanation. | We are rule-based and inspectable. We do not claim to detect generated faces. |
| Content provenance standards (C2PA / Content Credentials) | Signed history embedded when the file is created. Great when present. | We work on files that have no provenance data, which is most of the web. The two are complementary. |

Our contribution is the combination: offline, explainable, local reference matching, honest numbers.

## 8. Ten likely panel questions

**1. Is this a deepfake detector?**
No. It looks for traces of editing in pixels, compression and metadata. Deepfakes made by face-swap or
generative models need different, trained detectors. We say so in the tool.

**2. How accurate is it?**
On our synthetic benchmark the rule-based score has an AUC of about 0.61 to 0.67 and the small model about
0.80 on matching data but 0.58 to 0.59 across image sources. It is strong only for exact clones of textured
regions, metadata tags and reference-folder matches. We report these numbers openly.

**3. Why not just train a big neural network?**
We have no large labelled set of real forgeries, such models are black boxes (the user can't check them), and
they generalise poorly to new editing tools. Our small model shows exactly that: it does not transfer. A
transparent score a person can verify is more useful for a first-pass check.

**4. Where does the score come from? Can I check it?**
Yes: `100 x (1 - product(1 - weight x score))`. Every weight, score and contribution is displayed, so you can
recompute it with a calculator (section 3 does this for one image).

**5. How were the weights chosen?**
By reasoning plus the synthetic experiments: cues that rarely fire by accident (clones, reference matches)
get high weight; cues that fire on innocent images (noise, ELA, double compression) get low weight. They
are fixed, visible, and easy to change in `signals.py`. We do not claim they are optimal.

**6. What are the false positives?**
Re-saved, screenshotted or heavily compressed images, repeating patterns, and scenes with naturally different
noise levels. About 19 % of our authentic synthetic images were flagged by the model. That is why the
verdict is worded "possible" and the explanation is always shown.

**7. Can someone fool it?**
Yes. Re-scaling, rotating or blurring a clone, adding noise to a pasted patch, or heavy recompression can
hide the traces. Forensics is an arms race; we do not claim it catches determined forgers.

**8. What happens to the uploaded files? Privacy?**
They stay on the computer. The server only answers on 127.0.0.1, the file is read into a temporary
folder under a random name and deleted straight after. The one hook for online lookups is a disabled stub, and
nothing in the project makes network calls.

**9. Is the web interface secure?**
Local-only binding, allow-listed extensions, 80 MB limit, the file must really decode as an image/video,
client file names are never used, Host/Origin checks against cross-site and DNS-rebinding requests, and
security headers. These are covered by automated tests.

**10. What is multidisciplinary or future work?**
Journalism and media students could supply real misinformation samples to build a proper labelled test set;
law and policy students could advise on how such scores should be presented so they are not misused. Technical
next steps: robust clone detection under rotation/scale, tracking edits across video frames, reading C2PA
provenance data, and evaluating on public forensics datasets.

## 9. Three-minute demo script

Setup before the panel: open a terminal in the project folder; run `./run_demo.sh` once so the page is open.

**0:00 to 0:30, the pitch.** "Edited and recycled images spread faster than they can be checked. Our tool
runs fully offline, gives a 0 to 100 likelihood and explains every number. It is a lead for a human, not a
verdict."

**0:30 to 1:15, a clear catch.** In the GUI drop `samples/edited_clone.jpg`. Point at the gauge (97), then the
side-by-side: "the heat map lights up two matching patches". Open the breakdown: "copy-move found 1058
matching blocks shifted by the same amount; the reference match says it is a near-duplicate of our original
with 4 % of the area changed."

**1:15 to 1:50, metadata and the reference folder.** Drop `tagged_photoshop.jpg`: "the metadata names
Photoshop, which adds to the score but only proves it was processed." Drop `edited_object_removed.jpg`:
"it matches the original and highlights where the object was removed."

**1:50 to 2:20, honesty.** Drop `edited_splice.jpg` (scores low) and `authentic_untouched.jpg`: "this one we
miss, and ordinary photos can score in the 30s. Measured on synthetic data our overall accuracy is
modest: AUC about 0.6 to 0.7. That is why it says 'possible' and shows its reasoning."

**2:20 to 2:45, safety and export.** "Local only, safe uploads, tested." Click *Download report (HTML)*.
Mention the 24 automated tests (`python -m pytest -q`).

**2:45 to 3:00, close.** "Next steps: a real labelled dataset with the media department, robustness to
rotated or scaled clones, and video-aware checks."

Backup if the GUI fails: `fmc demo` prints the same results in the terminal.

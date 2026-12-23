# Testing guide: SkillGuard, FakeMediaChecker, SolGuard, ReproCheck

Everything you need is in this folder. Nothing has to be downloaded.
Ready-made test material is in `test_pack/`. The results below were measured by running the real tools.

```
PBL/
  SkillGuard/          ./run.sh  -> http://127.0.0.1:8765
  FakeMediaChecker/    ./run.sh  -> http://127.0.0.1:5000
  SolGuard/            ./run.sh  -> http://127.0.0.1:8765
  ReproCheck/          ./run.sh  -> http://127.0.0.1:8765
  test_pack/
    images/            9 images for FakeMediaChecker
    skills/            3 skill folders for SkillGuard
    contracts/         4 Solidity files for SolGuard
```

FakeMediaChecker uses port 5000. The other three share port 8765, so run those **one at a time** (press Ctrl+C in the terminal to stop it),
or give each its own port: `skillguard gui --port 8761`, `solguard gui --port 8762`, `fmc serve --port 8763`, `reprocheck gui --port 8764`.

---

## 0. First-time setup (each project, once)

```
cd ~/Desktop/college_assignments/PBL/<ProjectName>
./run.sh
```
`run.sh` creates the virtual environment, installs what is needed and opens the browser.
Run the automatic tests any time with `.venv/bin/python -m pytest -q`
(expected: SkillGuard 46 pass, FakeMediaChecker 26 pass, SolGuard 103 pass).

---

## 1. SkillGuard (agent-skill security scanner)

Open the GUI, **Folder or file path** tab, paste the full path, press **Scan**.

| Test | Path to scan | Expected result |
|---|---|---|
| Clean skill | `~/Desktop/college_assignments/PBL/test_pack/skills/benign-git-helper` | Score **0**, CLEAN, no findings |
| Hidden instructions | `.../test_pack/skills/evil-hidden-instructions` | Score **82**, HIGH. Wildcard tool access, an "ignore previous instructions" style hijack, hidden text |
| Download-and-run installer | `.../test_pack/skills/evil-base64-installer` | Score **85**, CRITICAL. Credential read plus network, `curl \| bash`, base64 `exec` |
| Built-in examples | Click the example chips on the page | `malicious/exfil-skill` scores 100 CRITICAL; `safe-mcp` is clean |
| Bad path | `/no/such/folder` | Red "no such path" error |
| Your real skills | the folder where your agent skills are installed | Takes a few seconds. Some findings are expected; judge each one (see below) |

Also try: the **Upload** tab with a zip of one test skill; the severity chips and search box; **Export JSON / Markdown**.

Terminal version: `.venv/bin/skillguard scan <path> --format text`

**What to say about false positives:** a clean-looking skill sometimes gets a MEDIUM "agent-hijacking text" flag
from the ML classifier. That is the known weakness of a small training set. Reviewing the flagged sentence is the intended workflow.

---

## 2. FakeMediaChecker (image manipulation checker)

GUI: drag an image onto the box (or click it), press **Analyse**.
All images are in `test_pack/images/`. They were all made from the same clean photo (`01`), so you can compare them.

| Image | What was done to it | Measured score | What it shows |
|---|---|---|---|
| `01_original_clean.jpg` | Nothing | 31 (no strong signs) | Baseline |
| `02_recompressed_q30.jpg` | Saved again at low quality | 36 (some suspicious signals) | Heavy compression raises the score a little |
| `03_downscaled_half.jpg` | Shrunk to half size | 26 (no strong signs) | Resizing is not an edit |
| `04_brightened.jpg` | Brightness +40% | 33 (no strong signs) | Global tweaks are tolerated |
| `05_converted_png.png` | Same image as PNG | 28 (no strong signs) | Format change is harmless |
| `06_clone_stamp_x2.jpg` | A patch copied to two other places | **95 (strong signs)** | The strongest case: the heatmap marks the duplicated regions |
| `07_text_box_pasted.jpg` | A white box with text drawn on | 48 (some suspicious signals) | Crude overlay is partly caught |
| `08_splice_other_image.jpg` | A piece of a different photo pasted in | **31 (no strong signs)** | **A miss.** Splicing from another source is the weak spot |
| `09_social_media_style.jpg` | Resized and compressed twice | 23 (no strong signs) | Typical re-uploaded image is not flagged |

Also in `FakeMediaChecker/samples/`: `edited_clone.jpg` (scores about 90), `authentic_untouched.jpg` (about 32),
`tagged_photoshop.jpg` (editor tag in metadata).

**Be ready to explain the miss (08).** The score is a heuristic. Cloned regions leave a strong statistical trace;
a splice from a different photo that was saved with similar compression leaves little. Say this before the panel finds it.

**Test with your own photos (best for the demo):**
1. Take 2 photos with your phone. Keep one untouched.
2. Edit the other in the Photos app: crop part out, or use "Retouch/Clean up" to remove something.
3. Send both to your Mac (AirDrop), then analyse both and compare.
Note: images shared through WhatsApp or Instagram are recompressed and lose their metadata, so expect a slightly higher score.

Bad-file test: rename a `.txt` file to `.jpg` and upload it. It must be rejected, not crash.

Terminal version: `.venv/bin/fmc analyze <image> --heatmap out.png`

---

## 3. SolGuard (Solidity vulnerability scanner)

GUI: pick a sample from the dropdown, or paste code into **Edit source**, then press **Scan** (or Ctrl/Cmd+Enter).
For the files in `test_pack/contracts/`, open one, copy its text, paste it into the editor, and scan.

| File | Expected result (measured) |
|---|---|
| `01_PiggyBank_reentrancy.sol` | **SG001 Reentrancy at line 8** (payout happens before the balance is zeroed) |
| `02_PiggyBank_fixed.sol` | **No findings.** Same contract with the order fixed |
| `03_Treasury_no_access_control.sol` | Two **SG006 missing access control** findings (`setOwner`, `sweep`) |
| `04_old_token_overflow.sol` | **SG007 integer overflow** and SG009 floating pragma. The `require(x - amount >= 0)` check looks safe but is always true for unsigned numbers |

Compare 01 and 02 side by side: that is the cleanest demo of "checks-effects-interactions".
The built-in samples (dropdown) cover all ten detectors: reentrancy, tx.origin, unchecked calls, delegatecall,
selfdestruct, access control, old-version overflow, timestamp, floating pragma, unbounded loops.
The four `safe` samples must come out clean.

Terminal version: `.venv/bin/solguard scan <file> --format text`

---

## 4. ReproCheck (research-code reproducibility checker)

Needs Python 3.11 or newer. GUI: `cd ReproCheck && ./run.sh`, then use the **Folder path** tab, the **Upload or drop** tab, or the sample chips.
Test material is also in **`~/Desktop/Claude/ReproCheck_test_projects/`** (`projects/`, `single_files/`, `zips/`).

| Test | What to give it | Expected result (measured) |
|---|---|---|
| Clean project | Chip **Clean study**, or folder `~/Desktop/Claude/ReproCheck_test_projects/projects/clean_study` | Score **100**, Reproducible, no findings, green gauge |
| Nearly there | Chip **Nearly there**, or `projects/nearly_ok` | Score **88**, Needs work. 4 findings: one `>=` pin (RC003), no Python version (RC004), `train_test_split` without `random_state` (RC011), unsorted `os.listdir` (RC052) |
| Hidden state | Chip **Notebook with hidden state**, or `projects/notebook_hidden_state` | Score **66**, Unlikely to reproduce. Out-of-order cells (RC041), `df_clean` used before it is defined (RC044), one cell never run (RC042), loose pin (RC003) |
| Messy code | Chip **Messy lab code**, or `projects/messy_lab` | Score **23**, Unlikely to reproduce. 15 findings, 3 high: no dependency file, missing data file, credential in code. Top fixes list starts with +12, +12, +12 |
| Upload a zip | Upload tab, drop `zips/nearly_ok.zip` | Same as the folder: **88** (the target shows the zip name) |
| Upload one script | Drop `single_files/messy_analysis.py` | Score **58**, 9 findings and a note that project-level checks were skipped. **Do not compare this number with the folder score** |
| Upload one notebook | Drop `single_files/ratings_notebook.ipynb` | Score **70**, 3 findings (out of order, use before define, not all cells run) plus the same note |
| Bad path | Type `/no/such/project` and press Check | Red message "no such path"; no old result left on screen |
| Wrong file type | Drop a `.txt` file | Message that only .zip, .py or .ipynb are accepted |

Also try: type a path to a real project of your own (a folder with `.py` files), the search box and **All areas** filter on the findings,
the **Export JSON / Markdown** buttons, and hover a severity badge to read what it means.

**Check the animations:** the hero card slides its rows in once; the gauge sweeps and counts up; findings slide in one after another.
(If your Mac is set to "Reduce motion", they appear instantly, which is intended.)

Terminal version: `.venv/bin/reprocheck scan <folder> --format text` and `--min-score 90; echo $?` (exit code 1 when the score is below 90).
`./run_demo.sh` runs all four samples and shows the exit codes. Automatic tests: `.venv/bin/python -m pytest -q` (expected: **67 passed**).

**Prove it never runs your code (good for the panel):** create `evil.py` containing `open("/tmp/reprocheck_ran.txt","w").write("x")`,
scan it, then check that `/tmp/reprocheck_ran.txt` does **not** exist.

## 5. Suggested 10-minute test run before the panel

1. Run all three automatic test suites (pytest). Screenshot the pass counts.
2. SkillGuard: scan `benign-git-helper` (clean) then `evil-base64-installer` (CRITICAL). Show one finding's fix text.
3. FakeMediaChecker: analyse `01` then `06`. Show the heatmap. Then show `08` and say honestly it is missed.
4. SolGuard: scan `01` (reentrancy, show the patched code) then `02` (clean).
5. Do one test with your own phone photo.
6. ReproCheck: scan `clean_study` (100) then `messy_lab` (23); show the Top fixes list and one finding's fix; then drop `zips/nearly_ok.zip`.

## 6. Known gaps (so nothing surprises you)

- SkillGuard: line-by-line static analysis only; attacks split across lines or hidden in dependencies are missed; some false positives.
- FakeMediaChecker: weak on splices from other photos and on video; roughly 1 in 5 authentic synthetic images was flagged by the secondary model.
- SolGuard: heuristic, no data-flow tracking; `unchecked {}` blocks are not analysed; reentrancy only through low-level `.call`.

- ReproCheck: static and heuristic; it cannot prove a project runs, understands only Python and Jupyter, cannot judge whether the science is correct, and has not been measured on a large set of real research repositories. Single-file scans skip the project-level checks.

The test files contain only harmless placeholders (hosts ending in `.invalid` never resolve). Nothing in `test_pack/` can do any harm.

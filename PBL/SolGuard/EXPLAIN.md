# SolGuard: presentation notes

Team: Vyankatesh Rohokale, Bhoomi Rai, Shreyanshi Singh. PBL 1, Group 18.
Read this once, then use sections 9 and 10 (questions and demo script) before the panel.

**One-sentence pitch:** SolGuard is an open-source scanner that reads Solidity smart contracts, points at
the exact line of common security bugs, explains the bug in plain language, shows the fixed code, and
uses a small machine-learning model to rank how likely each finding is real. It runs on any laptop,
with no compiler setup.

---

## 1. Concepts in 60 seconds (for a panel that does not know Solidity)

- **Smart contract:** a program stored on a blockchain (here, Ethereum) that holds and moves money
  by itself. Once deployed it **cannot be patched**, and anyone can call its public functions.
- **Solidity:** the programming language for Ethereum contracts. Files end in `.sol`.
- **Why bugs are expensive:** a bug is not a crash, it is someone emptying the contract's funds,
  and the transaction cannot be reversed.
- **Reentrancy:** a contract sends money to an attacker *before* updating its own records. The
  attacker's code runs when it receives the money and calls `withdraw` again, so the old (not yet reduced)
  balance is paid out again and again. This is the pattern behind the 2016 DAO attack (about 3.6 million
  ETH, worth tens of millions of dollars then).
- **Static analysis:** checking code by reading it, without running it.

## 2. The problem

- Reported losses from smart-contract exploits run into the billions of dollars (figures differ by source).
- The usual defence is a professional audit, which commonly costs thousands to tens of thousands of
  dollars. Students and small teams cannot afford that and often ship unreviewed code.
- Existing free analyzers such as Slither and Mythril are strong, but need a working compiler
  toolchain, give short technical output and do not explain the fix. Beginners struggle to act on them.

**Our angle:** a friendly first pass that runs anywhere Python runs, explains every finding, shows the
fixed code and gives a confidence estimate. It is for learning, CI and early review, not a replacement
for an audit.

## 3. What the tool does

- Input: one `.sol` file, a pasted contract, or a whole folder.
- Output per finding: rule ID, severity, line number, the contract and function, a plain-language **why**,
  a **fix**, a **patched code snippet** built from the user's own lines, and an **ML likelihood %**.
- Interfaces: a command line (`solguard scan`) and a local web GUI (`solguard gui`) with highlighted
  source and JSON/Markdown export.
- It detects 10 bug classes (section 6).

## 4. Architecture

```
 .sol source
     |
     v
 lexer.py        turns text into tokens (comments blanked, line numbers kept)
     |
     v
 parser.py       builds a structural view: pragmas, contracts, inheritance, state variables,
     |           functions (visibility, mutability, modifiers). Function bodies stay as tokens.
     v
 analysis.py     answers one question per fact for every function: low-level calls, state writes,
     |           order of call vs write, access control, guards, loops, pragma range, tx.origin use ...
     |
     +--------------------------+
     v                          v
 detectors.py               features.py
 10 detectors turn          the same facts become 31 numbers per function
 facts into Findings              |
 (+ fixes.py builds               v
  the patched code)           ml.py   logistic regression -> "72% likely vulnerable"
     |                          |
     +------------+-------------+
                  v
            scanner.py   collects files, runs everything, sorts by severity then ML score
                  |
        +---------+----------+
        v                    v
   report.py (text/JSON/MD)  gui/app.py (Flask, 127.0.0.1 only) -> browser page
```

Design choices worth saying out loud:

- **One definition of every fact.** Detectors and the ML features both read the same `analysis.py` output,
  so "what counts as a call before a state update" is defined once.
- **No compiler.** The parser is our own and never crashes on malformed input. It understands structure
  (what is a function, a modifier, a state variable) and leaves bodies as tokens.
- **Nothing ships pre-trained.** The model trains in about 0.1 s from the bundled dataset each time it is
  needed, so there is no opaque model file.
- **The GUI is a thin layer.** It calls the same `scan_source` and `render` functions as the CLI, so the
  two cannot disagree.

## 5. End-to-end walk-through: scanning a reentrancy contract

Take `samples/vulnerable/EtherBank.sol` (a classic DAO-style bank). The key function, with its real line numbers:

```solidity
15  function withdraw(uint256 amount) external {
16      require(balances[msg.sender] >= amount, "insufficient balance");
17      (bool sent, ) = msg.sender.call{value: amount}("");   // pays out first
18      require(sent, "transfer failed");
19      balances[msg.sender] -= amount;                        // updates the record afterwards
20  }
```

1. **Lexer.** Splits the file into tokens, blanks comments, keeps line numbers.
2. **Parser.** Finds `contract EtherBank`, the state variable `balances` (a mapping), and the functions
   `deposit`, `withdraw`, `totalHeld`, with their visibility and mutability.
3. **Analysis of `withdraw`.** Splits the body into statements and records: a low-level `.call{value: ...}` on
   line 17, and a write to the state variable `balances` on line 19, **after** the call. It also checks for a
   guard (`nonReentrant` modifier or a lock variable) and finds none.
4. **Detector SG001.** "Low-level call, then a state write, no guard" means reentrancy. It creates a
   high-severity finding anchored at the call (line 17) and writes the explanation using the real line numbers.
5. **Fix builder.** Takes the user's own source lines and moves the state update above the call, giving the
   checks-effects-interactions version shown in the GUI under *Show patched code*.
6. **ML layer.** Turns `withdraw` into 31 numbers (1 low-level call, 1 write after the call, no access
   control, no guard, ...). The logistic regression returns about **0.72**, shown as "72% likely vulnerable".
7. **Report.** The finding goes to the CLI or the GUI. The GUI highlights line 17 in red and shows the card
   with *Why*, *Fix*, the ML bar and the patched code. A second, low-severity finding (SG009, floating pragma
   `^0.8.0`) is also reported.

**Why the 72% and not 99%?** The model sees only 31 structural features, and this function is the simplest
possible form of the bug. Treat the percentage as a **ranking score, not a calibrated probability**; the
model is trained with class balancing, which also makes the raw numbers uncalibrated.

## 6. The ten detectors, in plain words

| ID | Bug | How we detect it | Why it is dangerous |
|---|---|---|---|
| SG001 | Reentrancy | `.call` followed by a write to contract state in the same function; skipped if a reentrancy guard is present | attacker re-enters and withdraws repeatedly |
| SG002 | `tx.origin` authorization | `tx.origin` used in a `require`/`if` (high); `tx.origin == msg.sender` is ignored | a malicious contract can trick the owner into authorizing it |
| SG003 | Unchecked low-level call | `.call`/`.send`/`.delegatecall` result ignored, or captured and never checked | a failed transfer is silently ignored while the balance is already debited |
| SG004 | Delegatecall to user-controlled target | the target is a parameter, `msg.sender`, or a variable a public unprotected function can set | attacker runs their code with the contract's storage |
| SG005 | Unprotected `selfdestruct` | reachable from a public function without an owner/role check | anyone can destroy the contract and take its balance |
| SG006 | Missing access control | public function with no check that changes owner/admin, sends the whole balance, or mints | anyone can take over or drain the contract |
| SG007 | Integer overflow/underflow | pragma allows Solidity before 0.8, no SafeMath, arithmetic not range-checked | numbers wrap around (e.g. a balance becomes huge) |
| SG008 | Timestamp dependence | `block.timestamp`/`now` used for randomness or equality | miners can nudge the timestamp |
| SG009 | Floating or missing pragma | `^`, `>=`, ranges, or none | the deployed compiler version may differ from the tested one |
| SG010 | Unbounded loop | loop bounded by a growing storage array; high if it makes external calls | the function can run out of gas and block everyone |

Every detector has at least one positive and one negative test (a safe version that must **not** be flagged),
for example reentrancy guarded by a modifier, owner-only `selfdestruct`, and SafeMath on old compilers.

## 7. How the ML ranker works (plain words)

- **The idea.** Rules say "this pattern is present". They cannot say "how convincing is it here".
  The model learns from labelled examples which combinations of facts usually mean a real bug.
- **Input.** For each function that triggered a detector: 31 numbers such as the number of low-level calls,
  writes after the first call, whether there is access control or a reentrancy guard, loop shape and
  the pragma range.
- **Model.** Standardized logistic regression (scikit-learn). It is simple, fast and interpretable. We also
  compared gradient boosting and random forest.
- **Output.** A number between 0 and 1, shown as a percentage and as `likely` (at or above 50%) or
  `unlikely`. It **never deletes a finding** unless the user asks for `--confirmed-only`.
- **What it is not.** It does not discover new bug types. The features come from the same facts the detectors
  use, so the model learns how to *weigh* evidence.

**Training data.** 54 hand-written contract templates (23 vulnerable, 31 safe, including hard negatives),
each in 3 naming variants: **162 samples**. Cross-validation keeps all variants of one template in the
same fold, so renaming cannot leak the label.

## 8. The honest numbers (from `solguard evaluate`)

Positive class = "this function is vulnerable". Dataset: 162 samples, 54 templates, 69 vulnerable / 93 safe.

| Method | Precision | Recall | F1 |
|---|---|---|---|
| Rule-based detectors only (**in-sample**) | 1.000 | 0.986 | 0.993 |
| Logistic regression, 5-fold grouped CV (**default**) | 0.816 | 0.899 | 0.855 |
| Gradient boosting, 5-fold grouped CV | 0.903 | 0.812 | 0.855 |
| Random forest, 5-fold grouped CV | 0.754 | 0.667 | 0.708 |
| Logistic regression, leave-one-template-out | 0.844 | 0.942 | 0.890 |
| Gradient boosting, leave-one-template-out | 0.898 | 0.768 | 0.828 |
| Random forest, leave-one-template-out | 0.730 | 0.667 | 0.697 |

How to read them without overclaiming:

- **The dataset is small and was written by us, alongside the detectors.** The 0.99 for the rules is
  *in-sample*: the detectors were built against these templates, so it shows consistency with our labels,
  not a real-world detection rate.
- The ML rows are the fairer test: the model never saw the held-out template. F1 around 0.85-0.89 means the
  features carry real signal, but with 54 templates the estimates are noisy.
- Logistic regression is the default because it is simple and did best on the strictest split. Its regularization
  strength was not tuned on the test folds.
- **Known weak spot:** timestamp-randomness bugs score low (the bundled `Lottery.sol` gets about 27%) because
  the training set has only two such templates.
- **No real-world benchmark was run** (for example SmartBugs or real exploit contracts). That is the first
  thing to do next.

## 9. Limitations (say these before the panel finds them)

- **Heuristic, not sound.** No type system, data flow, call graph or symbolic execution. It will miss bugs
  and sometimes flag safe code.
- **Reentrancy** covers only low-level `.call` followed by a state write in the same function. Not covered:
  cross-function or cross-contract reentrancy, read-only reentrancy, and high-level calls such as token
  transfers with hooks. `.send` and `.transfer` are treated as non-reentrant (2300 gas).
- **Access control** is recognized by common patterns (comparing `msg.sender` to an owner variable,
  role mappings, `onlyX` modifiers, `hasRole`). Custom schemes can be misjudged; imported modifiers are judged by name.
- **Overflow (SG007)** assumes arithmetic is safe if an earlier `require`/`if` compares the same variable.
  `unchecked {}` blocks in 0.8+ are not analyzed.
- **Scope:** inheritance is resolved only inside one file; imports are not followed. Assembly, signature
  replay, oracle manipulation, front-running and business-logic or economic bugs are out of scope.
- **Slither cross-check** (`--slither`) is implemented and tested against fixture JSON only, because Slither
  was not installed on the development machine.
- **Not a substitute for an audit.**

## 10. How it differs from Slither and Mythril

| | SolGuard | Slither | Mythril |
|---|---|---|---|
| Needs `solc` / build setup | no | yes | yes |
| Analysis | token and statement heuristics | compiler AST + intermediate representation, data flow | symbolic execution of bytecode |
| Depth and accuracy | shallow, 10 detectors | deep, many more detectors | deep, path-sensitive, slow |
| Explanations and fixed code | plain language + patched snippet | terse | terse |
| ML confidence per finding | yes (small model) | no | no |
| Works on a snippet or a file that does not compile | yes | needs compilable code | needs compiled code |

Position: SolGuard is a fast, friendly first pass for learning and CI. For contracts that hold real money,
use Slither/Mythril **and** a human auditor.

## 11. Ten likely panel questions, with answers

**1. Why not just use Slither?**
Slither is better at depth and we say so. SolGuard targets a different gap: it needs no compiler setup, works
on a pasted snippet, explains each finding in plain language, shows the patched code and adds an ML
confidence. It is a teaching and first-pass tool, and it can run alongside Slither (`--slither`).

**2. How accurate is it?**
On our own dataset the ML layer reaches about 0.85-0.89 F1 under grouped cross-validation, and the rules agree
with our labels at 0.99 in-sample. Because we wrote the data ourselves, these are not real-world accuracy. We
have not yet run a benchmark such as SmartBugs, and we list that as the next step.

**3. What does the machine learning actually add? Could you do this with rules only?**
The rules decide *whether a pattern is present*. The model estimates *how convincing it is in this function*
and ranks findings, so the user looks at the most likely real bug first. Nothing is hidden unless the user
asks (`--confirmed-only`). With 54 templates the benefit is a ranking aid, not a breakthrough.

**4. Why logistic regression?**
Small data, interpretable, fast, and it did best on the strictest split (leave-one-template-out F1 0.89 against
0.83 and 0.70 for gradient boosting and random forest). A bigger model would overfit 162 samples.

**5. Where did the training data come from? Isn't that circular?**
We wrote 54 templates, including hard negatives (guarded reentrancy, owner-only selfdestruct, SafeMath). It is
partly circular for the rule-based row, which is why we label it in-sample. For the ML rows we split by template
so renamed copies cannot leak labels. The honest fix is real data: audit reports and public exploit sets.

**6. What bugs will it miss?**
Cross-function and cross-contract reentrancy, oracle manipulation, front-running, signature replay, business-logic
and economic bugs, anything in assembly, and bugs that need data-flow or symbolic reasoning. See section 9.

**7. How do you detect reentrancy without compiling?**
Our parser finds each function and its statements. For every function we look for a low-level `.call` and a later
write to contract state, and we skip it when a guard exists (a `nonReentrant`-style modifier or a lock variable).
The finding points at the call line and the explanation names the line of the late state update.

**8. Why write your own parser instead of using `solc`?**
So the tool works anywhere, on partial or non-compiling code, with no toolchain. The cost is depth: we get
structure and statement-level facts but no types or data flow. We accepted that trade-off on purpose.

**9. What is new in your work?**
The combination: a zero-setup scanner that explains findings in plain language, generates the patched code from
the user's own lines, ranks findings with a small ML model, and offers both a CLI and a local GUI. We do not
claim better detection than Slither or Mythril.

**10. Is the GUI safe to run? Does my code leave the computer?**
No code leaves the computer. The server listens on `127.0.0.1` only, refuses requests whose Host header is not
local, accepts JSON only, limits input to 256 KB, escapes all text it displays and stores nothing.

**Bonus (also likely): what would you do next?**
Benchmark on SmartBugs and real exploit contracts, follow imports and inheritance across files, add
cross-function reentrancy, produce SARIF output for GitHub code scanning, and grow the labelled set from real
audit reports.

## 12. Three-minute demo script

**Before the panel:** run `./run.sh` once so the dependencies are installed, then close it. Start it again
about a minute before you present, so the GUI is open on screen. Backup if anything fails: `./run_demo.sh` in
a terminal shows the same results as text.

| Time | Do | Say |
|---|---|---|
| 0:00 | Slide or terminal: one sentence of the problem. | "Smart contracts can't be patched after deployment and bugs lose real money. Audits are expensive, so we built a free first-pass scanner." |
| 0:25 | GUI is open with `EtherBank.sol` loaded. Point at `withdraw`. | "This is a classic bank contract. It pays first and updates the balance afterwards." |
| 0:45 | Press **Scan**. | "SolGuard parses the contract itself, no compiler needed." |
| 0:55 | Point at the red line 17 and the first card. | "It found reentrancy at line 17, explains why in plain language, and the ML model says 72% likely vulnerable." |
| 1:20 | Click **Show patched code**. | "It also shows the fix: update the balance before sending money. That is the standard checks-effects-interactions pattern." |
| 1:40 | Pick `safe/SafeBank.sol`, **Scan**. | "The safe version scans clean, so it is not flagging everything." |
| 1:55 | Pick `vulnerable/UnprotectedAdmin.sol`, **Scan**, click a severity chip. | "Different bugs get different severities. Anyone can call these functions, so access control is missing. We can filter by severity." |
| 2:15 | Click **Export Markdown**. | "Reports export as JSON or Markdown, and the command line has a `--fail-on` option for CI." |
| 2:30 | Back to one slide with the numbers. | "On our own dataset the ML ranker gets about 0.85 to 0.89 F1 under cross-validation. That dataset is small and written by us, so we are not claiming real-world accuracy yet." |
| 2:50 | Close. | "Next step is benchmarking on real exploit contracts. It is a first-pass tool, not a replacement for an audit. Questions?" |

**Tips.** Keep the dropdown names handy: `vulnerable/EtherBank.sol`, `vulnerable/UnprotectedAdmin.sol`,
`safe/SafeBank.sol`. If asked for a live example, paste a contract that uses `tx.origin` for ownership checks
and scan it. If the GUI will not start, say so calmly and switch to `./run_demo.sh`.

## 13. Quick reference: what each sample triggers

| Sample | Findings |
|---|---|
| `vulnerable/EtherBank.sol` | SG001 (line 17), SG009 |
| `vulnerable/LegacyBank.sol` | SG001, SG007, SG009 |
| `vulnerable/TxOriginWallet.sol` | SG002 |
| `vulnerable/UncheckedCalls.sol` | SG003 (two places) |
| `vulnerable/DelegateProxy.sol` | SG004 (two places) |
| `vulnerable/SelfDestructable.sol` | SG005 (two places) |
| `vulnerable/UnprotectedAdmin.sol` | SG006 (three places) |
| `vulnerable/OverflowToken.sol` | SG007, SG009 |
| `vulnerable/Lottery.sol` | SG008 (ML only about 27%, the known weak spot) |
| `vulnerable/Payout.sol` | SG010 |
| `safe/*` (4 contracts) | no findings |

Total over the 10 vulnerable samples: 19 findings (10 high, 6 medium, 3 low).

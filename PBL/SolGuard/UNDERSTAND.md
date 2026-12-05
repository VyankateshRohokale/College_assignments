# SolGuard: understand it properly

This file is for the three of us. Read it top to bottom once, then use it as a reference. Every function, file and number below comes from the real code in this folder. If you change the code, fix this file too.

Related files: `README.md` (how to run), `EXPLAIN.md` (what to say to the panel), this file (how it actually works and why).

---

## 1. Plain-English summary

A smart contract is a small program that lives on a blockchain and often holds real money. Once deployed it usually cannot be patched, so one bug can drain everything. Professional audits find such bugs but cost a lot, so students and small teams often skip them.

SolGuard reads a Solidity file and flags ten common kinds of bugs, such as sending money before updating the balance (reentrancy). For each bug it tells you the line, explains why it is dangerous in plain words, and shows a patched version of the code. It also runs a small machine-learning model that gives each flagged function a "% likely vulnerable" number, which is used to rank the findings.

It has no compiler dependency: it contains its own tokenizer and parser. It runs as a command line tool (`solguard scan`) and as a local web page (`solguard gui`). Nothing leaves your computer.

What it is not: a replacement for a real audit. It is a heuristic first-pass scanner and can both miss bugs and raise false alarms.

---

## 2. The big picture

```
 Solidity text (.sol or pasted)
        |
        v
 lexer.strip_comments()   blank out comments, keep newlines so line numbers stay right
        |
        v
 lexer.tokenize()         text -> list of Token(kind, text, line)
        |
        v
 parser.parse()           tokens -> SourceUnit
        |                   pragmas, contracts, state variables,
        |                   functions (body kept as a raw token list), modifiers
        v
 analysis.iter_contexts() one FunctionContext per function with a body
        |                   (the "facts" layer: reentrancy, unchecked calls, access control ...)
        v
 detectors.*              9 function detectors + floating_pragma  -> Finding objects
        |                   (each Finding carries id, severity, line, why, fix, patched snippet)
        |                   fixes.py builds the patched snippet from the user's own lines
        v
 ml.Scorer.score(ctx)     features.function_features(ctx): 31 numbers
        |                   -> logistic regression -> P(vulnerable)  (only for functions that
        |                   already have a finding)
        v
 scanner.sort_findings()  severity first, then ML score, then file/line
        |
        v
 report.render()          text | JSON | Markdown       (CLI)
 gui/app.py               JSON over HTTP -> browser      (GUI)
```

The key idea: **the rules decide what is a finding; the ML only scores it.** The model never invents a new bug class. It only learns how much to trust each rule's hit.

---

## 3. File-by-file tour

All source is in `solguard/`. Sizes are lines of code.

| File | Lines | One-line job |
|---|---|---|
| `syntax.py` | 83 | Plain data classes: `Token`, `Param`, `StateVar`, `Function`, `Contract`, `Pragma`, `SourceUnit` |
| `lexer.py` | 47 | `strip_comments()` and `tokenize()` |
| `parser.py` | 293 | `parse()`: tokens -> `SourceUnit` |
| `analysis.py` | 687 | `FunctionContext`: all the "facts" about one function |
| `detectors.py` | 272 | Turn facts into `Finding`s with text and fixes |
| `fixes.py` | 135 | Build the "suggested code" snippets |
| `findings.py` | 37 | `Finding` dataclass, severity ordering |
| `features.py` | 94 | 31 numeric features per function |
| `dataset.py` | 550 | The hand-written labelled training set |
| `ml.py` | 125 | Train, score, cross-validate |
| `scanner.py` | 85 | Collect files, run everything, sort |
| `report.py` | 102 | Text, JSON and Markdown output |
| `cli.py` | 133 | `scan`, `evaluate`, `detectors`, `gui` commands |
| `slither_xcheck.py` | 73 | Optional cross-check with Slither |
| `gui/app.py` | 128 | Flask backend |
| `gui/static/` | 424 | `index.html`, `app.css`, `app.js` |

### 3.1 `lexer.py`: text to tokens

- `strip_comments(text)` uses one regex that matches comments **and** string literals. Strings are kept as they are (so a `//` inside a string is not mistaken for a comment); comments are replaced by spaces, **but newlines are kept**. That is why line numbers in findings are correct.
- `tokenize(clean)` runs a big verbose regex with named groups `ws`, `str`, `num`, `ident`, `op`. For each match it creates `Token(kind, text, line)` and counts newlines to track the line number. Whitespace is dropped.

### 3.2 `parser.py`: tokens to structure

It is deliberately **lenient**: it understands the outline of a file but not full expressions.

- `parse()` scans the top level for `contract` / `interface` / `library` / `abstract contract` and hands each to `_parse_contract()`. It records every `pragma solidity ...;` with its line, and sets `uses_safemath` if the word `SafeMath` appears.
- `_parse_contract()` walks the contract body. It handles `function`, `constructor`, `fallback`, `receive`, `modifier`, skips `event`/`error`/`using`/`struct`/`enum`, and treats anything else as a state variable (`_parse_state_var`).
- `_parse_function()` reads the name, parameters, visibility (`public`...), mutability (`view`...), modifiers, and keeps the body as a **list of tokens** (`Function.body`). It does not build an expression tree.
- Bracket helpers used everywhere: `match_close`, `match_open`, `split_top` (split on a separator only at nesting depth 0).
- Unknown constructs are skipped instead of raising an error, so a weird file never crashes the scan.

### 3.3 `analysis.py`: the facts layer

This is the heart of the project. `FunctionContext(unit, contract, fn)` wraps one function and exposes **cached properties**, each answering one question:

| Property | Question it answers |
|---|---|
| `stmts` | The body split into statements (`split_statements`) |
| `family`, `state_vars`, `modifier_defs` | Includes variables/modifiers inherited from base contracts **in the same file** |
| `locals`, `writable_state` | Local names, and state variables that are not `constant`/`immutable` and not shadowed |
| `has_access_control` | Is there an owner/role check, as a modifier or inside the body? |
| `has_reentrancy_guard` | `nonReentrant`-style modifier, or a modifier that writes a lock variable |
| `has_initializer_guard` | `initializer`-style guard on `init*` functions |
| `reentrancy` | A low-level `.call` followed by a state write (details in section 5) |
| `tx_origin_uses` | Each use of `tx.origin`, and whether it is used for authorization |
| `unchecked_calls` | `.call`/`.send`/... whose result is ignored |
| `delegatecalls` | `delegatecall` with a caller-controlled target |
| `selfdestructs` | `selfdestruct` in a public function |
| `privileged_ops` | Public function that changes owner/admin variables, sends the whole balance, or mints |
| `arithmetic` | Unchecked `+ - *` where the compiler does not check overflow |
| `timestamp_uses` | `block.timestamp` / `now` as randomness, in `==`, or in a comparison |
| `loops` | `for`/`while` bounded by a growing storage array or counter |

Helper functions used by those properties:

- `split_statements(body)`: cuts the token list at `;`, `{`, `}` at bracket depth 0. `_option_braces` makes sure the `{value: x}` in `a.call{value: x}("")` is **not** treated as a block.
- `low_level_calls(toks)`: finds `.call`, `.delegatecall`, `.staticcall`, `.callcode`, `.send`, `.transfer`, handling both the new `call{value: x}(...)` and the old `call.value(x)(...)` syntax. It ignores `token.transfer(to, amount)` (two arguments), which is an ERC-20 call, not an ether transfer.
- `state_writes(toks, names)`: finds assignments to state variables (`=`, `+=`, `-=`, `++`, `delete`, `.push()`), skipping `[...]` index parts, so `balances[msg.sender] -= x` counts as a write to `balances`.
- `version_range`, `overflow_mode`: read the pragma and decide whether the compiler range is `"definite"` (all < 0.8), `"possible"` (some < 0.8) or `None` (0.8+ checks overflow itself).

### 3.4 `detectors.py` and `fixes.py`

Each detector is a small function: take a `FunctionContext`, read the matching fact, return a list of `Finding`. They only add text. The list `FUNCTION_DETECTORS` has nine of them; `floating_pragma(unit)` is separate because it works on the whole file.

`fixes.py` builds the patched snippet from **the user's own source lines**: for reentrancy it literally moves the state-update line above the call line (`reorder_effects_first`); for `tx.origin` it replaces the word with `msg.sender`; for unchecked calls it adds a `require(success, ...)`.

### 3.5 `features.py`, `dataset.py`, `ml.py`: the ML layer

- `features.py`: `function_features(ctx)` returns 31 numbers in the fixed order of `FEATURE_NAMES` (for example `n_writes_after_call`, `has_access_control`, `n_low_calls`, `uses_tx_origin`, `pragma_pre08_definite`). They come from the same facts the detectors use.
- `dataset.py`: a hand-written labelled set. About 54 templates (vulnerable and safe contracts), each instantiated with three naming variants (`@C@`, `@bal@`, `@wd@` placeholders), giving **162 samples** (69 vulnerable, 93 safe). Each sample names one **target function** and a label 1/0.
- `ml.py`:
  - `make_model("logreg")`: `StandardScaler` then `LogisticRegression(C=0.5, class_weight="balanced")`.
  - `Scorer` trains on the whole dataset when first needed (about 0.1 s), so **no model file is shipped**. `get_scorer()` caches it.
  - `Scorer.score(ctx)` returns a probability; `THRESHOLD = 0.5` turns it into the verdict "likely" / "unlikely".
  - `cross_validate`, `rule_baseline`, `evaluate`: produce the honest numbers (section 5.3).

### 3.6 `scanner.py`, `report.py`, `cli.py`

- `scan_source(text, path, use_ml)`: the single function that does the whole pipeline for one source string. It is used by both the CLI and the GUI. ML is only invoked for functions that already have a finding, and the scorer is created lazily.
- `scan_paths(paths)`: walks files and folders (`collect_files` skips `node_modules`, `.git`, `.venv` etc.), catches per-file errors so one bad file does not stop the scan.
- `sort_findings`: severity first (high to info), then higher ML score, then file and line.
- `report.render(res, fmt)`: `to_text`, `to_json`, `to_markdown`.
- `cli.py` defines the four commands. `--fail-on high` makes the exit code 1 when a finding at that severity exists (useful in CI). `--no-ml`, `--confirmed-only`, `--min-severity`, `-o file` are the other options.

### 3.7 `slither_xcheck.py`

If the `slither` program is installed, `--slither` runs it, maps Slither's check names to our IDs (`SLITHER_TO_SG`), and marks each finding "confirmed" or "not reported". If Slither is missing, the scan prints a note and carries on. This path is tested only with fixture JSON, not against real Slither output.

---

## 4. One contract traced through the real code

Take `samples/vulnerable/EtherBank.sol` (a classic DAO-style bank). The key function:

```solidity
function withdraw(uint256 amount) external {
    require(balances[msg.sender] >= amount, "insufficient balance");   // line 16
    (bool sent, ) = msg.sender.call{value: amount}("");                // line 17
    require(sent, "transfer failed");                                  // line 18
    balances[msg.sender] -= amount;                                    // line 19  <- too late
}
```

**Step 1, lexer.** `strip_comments` blanks the `// too late...` comment (keeping the newline), `tokenize` produces tokens like `Token("ident","require",16)`, `Token("op","(",16)` ...

**Step 2, parser.** `parse()` records the pragma `^0.8.0` on line 2 and one contract `EtherBank` with state variable `balances` (a mapping) and three functions: `deposit` (external, payable, lines 10-13), `withdraw` (external, lines 15-20), `totalHeld` (external, view). We checked this by running the parser: `withdraw.body` is just the token list between its braces.

**Step 3, statements.** `iter_contexts` yields one `FunctionContext` per function. For `withdraw`, `split_statements` gives four statements (lines 16, 17, 18, 19). The `{value: amount}` inside the `.call` statement is protected by `_option_braces`, so statement 17 stays in one piece:

```
( bool sent , ) = msg . sender . call { value : amount } ( "" )
```

**Step 4, the reentrancy fact.** `FunctionContext.reentrancy` walks the statements in order:
1. It is not read-only, has no reentrancy guard, is not a constructor, so it continues.
2. Statement 16 has no state write and no call.
3. Statement 17: `low_level_calls` finds `.call` (it sees the `.`, the name `call`, the `{value: ...}` option block, then the `(`). It has a call, so this is `first`.
4. Statements 18 and 19 come after. `state_writes` finds `balances[msg.sender] -= amount` (identifier `balances`, skip `[...]`, next token `-=` is an assignment operator). So `later = [(stmt19, "balances")]`.
5. A call, then a write afterwards, and no lock variable was set before the call: it returns `ReentrancyFact(call_stmt=17, writes=[(19, "balances")])`.

`deposit` and `totalHeld` return `None` (no low-level call).

**Step 5, the detector.** `detectors.reentrancy` turns the fact into `Finding(id="SG001", severity="high", line=17, ...)`. The description is built from real values: "withdraw() makes a low-level call (line 17) and only afterwards updates balances (line 19)...". `fixes.checks_effects_interactions` calls `reorder_effects_first`, which moves line 19 above line 17 in the function's own source text. That is the patched code you see in the GUI.

`floating_pragma` separately flags `^0.8.0` as SG009 (low) at line 2.

**Step 6, ML.** Because `withdraw` has a finding, `scanner.scan_source` asks the scorer for it. `function_features` produces 31 numbers; the ones that are non-zero for `withdraw` are: `n_statements=4`, `n_checks=2`, `n_low_calls=1`, `n_state_writes=1`, `n_writes_after_call=1`, `is_public=1`, `uses_msg_value=1`, `n_msg_sender=3`. The model returns **0.716**, shown as "72% likely vulnerable (likely)".

**Step 7, sort and show.** `sort_findings` puts the high one first. Run it yourself:

```
solguard scan samples/vulnerable/EtherBank.sol --no-snippets
```

---

## 5. How the decisions are made

### 5.1 The ten detectors, as implemented

| ID | What it flags | How the code decides | Notes |
|---|---|---|---|
| SG001 Reentrancy (high) | Money sent, then state changed | A low-level `.call` statement, followed by a state write in a later statement, with no reentrancy guard and no lock variable set before the call | Only low-level `.call` counts; not every external call |
| SG002 `tx.origin` (high if used in `require`/`if`/`assert` comparison, else medium) | Authorization with `tx.origin` | Any statement using `tx.origin`; skipped if it is compared with `msg.sender` in the same statement | `tx.origin == msg.sender` is the "no contracts allowed" idiom, not an auth bypass |
| SG003 Unchecked call (medium) | Failure ignored | A `.call/.send/...` statement not inside `require`/`if`/`return`, and either the return value is dropped or the `success` flag is never used later | `.transfer` is excluded because it reverts by itself |
| SG004 Delegatecall (high) | Caller controls the target | Target is `msg.sender`, or a public function's parameter, or a state variable that an unprotected public function can write | Needs sibling functions to be in the same file |
| SG005 Unprotected selfdestruct (high) | Anyone can destroy the contract | `selfdestruct(...)` in a public function with no access control and no initializer guard | |
| SG006 Missing access control (high/medium) | Privileged action open to everyone | Public, non-read-only function with no access check that writes an owner/admin-like variable, sends the whole balance, or mints | Name-based (regex on names such as `owner`, `admin`) |
| SG007 Overflow (medium/low) | Old compilers wrap silently | Pragma range below 0.8, no SafeMath, arithmetic in the function that is not range-checked by an earlier `require` | Medium if all admitted compilers are < 0.8; low if the range also admits 0.8+ |
| SG008 Timestamp (medium/low) | Time used as randomness or exact value | `block.timestamp`/`now` with `%` or a hash (medium), with `==`/`!=` (medium), or in `<`/`>` (low) | |
| SG009 Pragma (low) | Compiler not pinned | Pragma contains `^ ~ < > ||`, or no pragma at all | Whole-file check |
| SG010 Unbounded loop (high with external call in the loop, else medium) | Gas denial of service | `for`/`while` whose bound is `array.length` of a storage dynamic array, or a growing counter variable, with no independent cap | |

Everything here is a pattern match over tokens, not real program analysis. It has no types, no data-flow and no call graph.

### 5.2 How the ML scoring works, in simple words

1. **Turn a function into numbers.** For `withdraw` above: "4 statements, 2 checks, 1 low-level call, 1 write after the call, is public, ..." (31 numbers).
2. **Training data.** The 162 hand-labelled samples are turned into the same 31 numbers, each with a label (vulnerable = 1, safe = 0).
3. **Logistic regression** learns one weight per feature. To score a new function it standardizes the numbers, multiplies by the weights, adds a bias, and squashes the total through the sigmoid function to get a probability between 0 and 1.

**Worked example (real numbers for `EtherBank.withdraw`).** The bias is -0.43. The biggest contributions (standardized value times weight) are:

| Feature | Contribution |
|---|---|
| `n_writes_after_call` (1 write after the call) | +2.09 |
| `n_low_calls` (1) | +0.80 |
| `has_access_control` (none) | +0.52 |
| `n_msg_sender` (3) | +0.36 |
| `n_checks` (2 checks) | -0.88 |
| `n_privileged_ops` | -0.28 |

All 31 contributions plus the bias add up to a logit of **0.92**, and `1 / (1 + e^-0.92) = 0.716`, so 72%. The write-after-call feature does most of the work, which is exactly what a reentrancy detector should rely on.

**What the learned weights look like.** The largest weights are `has_access_control` (-1.24, protects), `n_privileged_ops` (+1.04), `n_unchecked_arith` (+1.03), `n_writes_after_call` (+0.99), `n_unchecked_calls` (+0.99), `delegatecall_flagged` (+0.94). One looks odd: `n_state_writes` has a negative weight (-0.87). That is an artifact of features being correlated and the dataset being tiny. If the panel asks, say so honestly.

**Where the score is used:** it sorts findings within the same severity, shows as a bar in the GUI, and `--confirmed-only` hides findings with verdict "unlikely" (score under 0.5).

### 5.3 What the measured numbers mean

Dataset: 162 samples, 54 templates, 69 vulnerable and 93 safe, 31 features. Positive class = "vulnerable function".

| Method | Precision | Recall | F1 |
|---|---|---|---|
| Rule-based detectors only (in-sample) | 1.00 | 0.99 | 0.99 |
| ML logistic regression, 5-fold grouped cross-validation | 0.82 | 0.90 | 0.86 |
| ML logistic regression, leave-one-template-out | 0.84 | 0.94 | 0.89 |
| ML gradient boosting, 5-fold grouped | 0.90 | 0.81 | 0.86 |
| ML random forest, 5-fold grouped | 0.75 | 0.67 | 0.71 |

- **Precision 0.82** means: when the model says "vulnerable", it is right about 82% of the time on data it has not seen. **Recall 0.90** means: it catches about 90% of the truly vulnerable functions.
- **Grouped cross-validation** keeps the three renamed variants of one template together, so the model can never be tested on a renamed copy of something it trained on. Without that, the scores would be inflated.
- **The rule-based 0.99 is not impressive.** The detectors were written while looking at these same templates, so it only proves the code agrees with our own labels. Do not present it as accuracy.
- **Why logistic regression:** F1 is the same as gradient boosting (0.86), it is simple, and its weights can be explained. Gradient boosting has higher precision but lower recall; the forest is clearly worse on this tiny set.
- **The honest limit:** the dataset is small and written by us. No real-world benchmark such as SmartBugs was run. These numbers are optimistic.

Reproduce them: `solguard evaluate`.

---

## 6. How the GUI talks to the backend

`gui/app.py` is a thin Flask layer; `gui/static/app.js` is plain JavaScript with no framework.

**Routes**

| Method and path | What it does |
|---|---|
| `GET /` | Serves `index.html` |
| `GET /static/<name>` | Serves `app.css`, `app.js` |
| `GET /api/samples` | Lists the bundled sample contracts (from `samples/`) |
| `GET /api/samples/<group>/<name>` | Returns one sample's source (only names that are in the list, so no path tricks) |
| `POST /api/scan` | Body `{source, filename, use_ml}` -> findings, severity summary, errors |
| `POST /api/export?format=json|md` | Same scan, returned as a downloadable report |

**Flow of one scan.** You press Scan (or Ctrl/Cmd+Enter) -> `app.js` `scan()` sends the editor text to `/api/scan` -> the server calls `scan_source` (the same function the CLI uses) -> JSON comes back -> `renderCards` builds one card per finding and `renderViewer` shows the source with the flagged lines coloured; clicking a coloured line jumps to its card.

**Safety measures (all in `app.py`)**

- Listens on `127.0.0.1` only.
- `_local_only` rejects any request whose `Host` header is not `127.0.0.1` or `localhost` (stops DNS-rebinding attacks from other websites).
- POST routes accept **JSON only**. A web page on another site cannot send JSON to us without a CORS preflight, which we never grant.
- Input capped at 256 KB (`MAX_SOURCE_BYTES`); the filename is sanitized (`_display_name`).
- Errors come back as JSON, and any analyzer exception is caught and reported instead of crashing the server.
- The browser code writes all scanned text with `textContent`, never `innerHTML`, so a malicious contract cannot inject HTML into the page.
- Nothing is saved to disk and nothing is sent anywhere.

---

## 7. Why this tech stack, and why not the others

For each choice: what we picked, the real reason, and the honest downside.

### Python (vs JavaScript/TypeScript or Rust)
- **Why:** the ML part (scikit-learn) is Python. Using one language for the parser, the model and the web backend keeps the project small enough for three students to fully understand. It is also our strongest language.
- **Not JS/TS:** Solidity tooling does exist in JS (the Solidity parser used by Prettier, Hardhat), but our ML would have needed a different language or a separate service.
- **Not Rust:** much faster and good for real tools, but slow to write, and our files are tiny (a scan takes well under a second). Speed is not our bottleneck.
- **Downside:** Python is slower on very large codebases and we have no static typing guarantees.

### Our own tokenizer/parser (vs `solc`, ANTLR, tree-sitter)
- **Why:** `solc` (the real compiler) gives an exact syntax tree, but it needs the right compiler version installed for each file, resolved imports and valid code. Our tool works on a pasted snippet with no setup, and never fails on code that does not compile. Writing it also taught us how the language is structured, which suits a course project.
- **Not ANTLR / tree-sitter:** existing Solidity grammars exist. They would give a fuller syntax tree, at the price of a new dependency, a generated parser or native build step, and a grammar to learn. For ten pattern-based detectors we only needed statements and a few facts.
- **Downside (important):** our parser is lenient and approximate. It does not build expression trees, resolve imports, or understand types, so it can misread unusual syntax. A real tool like Slither is more precise because it uses the compiler's own tree.

### Rule-based detectors (vs symbolic execution, fuzzing, formal verification)
- **Why:** fast, easy to explain line by line, and each finding can say exactly why. That matters for a tool meant to teach.
- **Symbolic execution (e.g. Mythril):** explores execution paths with a constraint solver and can prove a bug is reachable. It works on compiled bytecode, needs a compiler, and is much slower. It was beyond what we could build and explain in a semester.
- **Fuzzing (e.g. Echidna, Foundry):** runs the contract with random inputs against properties you write. It needs a test harness per contract, so it is not a point-and-scan tool.
- **Formal verification (e.g. Certora, Solidity's SMTChecker):** proves properties mathematically, but you have to write the specification, and it is the most expensive of all.
- **Downside:** pattern rules only see what we taught them. They have no data-flow and no types, so they miss bugs that need real reasoning and can flag safe code.

### scikit-learn logistic regression (vs deep learning, graph neural networks, LLM auditing)
- **Why:** we have 162 samples. A deep model or GNN would memorize that, not generalize, and cannot be explained to a panel. Logistic regression trains in about 0.1 s, needs no GPU, and we can show which feature pushed a score up or down (section 5.2).
- **Not an LLM auditor:** an LLM can read code more flexibly, but it needs an external service or a large local model, can invent findings that are not there, and is not reproducible. Our tool must run offline with the same answer every time.
- **Not gradient boosting / random forest:** we compared them (section 5.3). Boosting has similar F1 with different trade-offs; the forest was worse. Logistic regression won on simplicity.
- **Downside:** a linear model can only add up feature weights. It cannot model interactions, and with so little data some weights are odd (the negative `n_state_writes`).

### Flask + plain JavaScript (vs React/Next.js)
- **Why:** the GUI needs only a handful of behaviours (editor, results, filters, export). Flask is already enough for the API, and plain JS means no `node`/`npm`, no build step, nothing to install except Python. The user can start it with `./run.sh`.
- **Downside:** no component framework, so `app.js` is hand-written DOM code; it would get messy if the interface grew much bigger.

### Slither as an optional cross-check (vs depending on it)
- **Why optional:** Slither is the established tool for this job and it uses the compiler, so it is more precise. But it requires Solidity compiler setup, which would break our "paste and scan" simplicity. So `--slither` just annotates our findings with "confirmed"/"not reported" when Slither is installed.
- **Downside:** we tested this path only with fixture JSON, not against real Slither output, because Slither is not installed on this machine.

### Why we do not claim to beat Slither or Mythril
They are mature, widely used, and have far more detectors and precision. SolGuard's real contributions are: zero setup, explanations and patched code written for beginners, a local GUI, and an honest ML ranking layer. Say that; do not claim more.

---

## 8. What we would change with more time

1. **A real syntax tree.** Swap the lenient parser for tree-sitter or the compiler's AST so detectors reason on real expressions, not token patterns.
2. **Follow imports and inheritance across files.** Right now base contracts are resolved only within one file.
3. **Real-world data.** Evaluate on a public benchmark (for example SmartBugs) and retrain on real vulnerable contracts instead of our own templates.
4. **Real data-flow.** Track whether a value comes from the caller, to cut false positives in access control and delegatecall.
5. **More detectors.** Cross-function reentrancy, read-only reentrancy, signature replay, price-oracle manipulation.
6. **Test Slither integration for real** and add a comparison table in the report.
7. **Small GUI polish.** For example, the file title still shows the sample name after you paste your own code.

---

## 9. Beginner glossary

- **Blockchain / Ethereum:** a shared public ledger. Ethereum can also run small programs called smart contracts.
- **Smart contract:** code stored on the chain at an address. It can hold ether (the currency) and runs exactly as written. Usually it cannot be changed after deployment.
- **Solidity:** the main programming language for Ethereum contracts.
- **`pragma solidity ^0.8.0;`:** says which compiler versions the file allows. `^0.8.0` means "0.8.0 or higher, below 0.9". A floating pragma like this means the compiler used on deploy may differ from the one you tested.
- **State variable:** data stored permanently on the chain, such as `mapping(address => uint) balances`.
- **`msg.sender`:** the address that directly called the function. **`msg.value`:** the ether sent along with the call.
- **`tx.origin`:** the original wallet that started the whole chain of calls. Using it for permission checks is dangerous because a malicious contract in the middle keeps the real owner's `tx.origin`.
- **Reentrancy:** while your contract is in the middle of sending money, the receiver (if it is a contract) calls back into your function before you have updated your records, and withdraws again. The 2016 DAO hack worked this way.
- **Checks-Effects-Interactions:** the safe ordering rule. First check conditions, then update your own state, and only then interact with outside addresses.
- **Low-level call (`.call`, `.send`, `.delegatecall`):** raw ways of sending ether or calling another contract. `.call` and `.send` return `false` on failure instead of reverting, so ignoring the result is a bug.
- **`delegatecall`:** runs another contract's code **inside your own storage**. If an attacker picks the target, they can overwrite your variables or destroy the contract.
- **`selfdestruct`:** deletes the contract and sends its ether to a chosen address. If anyone can call it, anyone can wipe it.
- **Access control / `onlyOwner`:** a check that only an allowed address (such as the owner) may run a function.
- **Integer overflow/underflow:** numbers have a fixed size. Before Solidity 0.8, `0 - 1` silently became a huge number. 0.8 and later revert instead. **SafeMath** was the library used to get that check on older versions.
- **Block timestamp:** the time the miner/validator puts on the block. It can be nudged by a few seconds, so it is a poor source of randomness.
- **Gas:** the fee for running code. A transaction that needs more than the block's gas limit can never run, so a loop over an ever-growing array can freeze a function forever (denial of service).
- **Modifier:** a reusable check attached to a function, like `onlyOwner`.
- **Static analysis:** examining code without running it.
- **Precision / recall / F1:** precision = of the things we flagged, how many were truly bad; recall = of the truly bad things, how many we flagged; F1 combines both.

---

## 10. Try it yourself (five small experiments)

Run these from the `SolGuard` folder after `./run.sh` or `pip install -e .` (activate the `.venv`).

1. **Fix the bug and watch the finding disappear.** Copy `samples/vulnerable/EtherBank.sol` to a new file. Move `balances[msg.sender] -= amount;` above the `.call` line, then run `solguard scan yourfile.sol`. SG001 should vanish. Now add `nonReentrant`-style modifier code and see why that also silences it (`has_reentrancy_guard` in `analysis.py`).
2. **Break a safe contract.** Take `samples/safe/SafeBank.sol` and swap the order so the call comes before the update. Predict the severity and the line before you run it.
3. **See the ML score move.** Run `solguard scan samples/vulnerable/EtherBank.sol` with and without `--no-ml`. Then add a few extra harmless statements to `withdraw` and check whether the percentage changes (`n_statements` and `n_checks` are features).
4. **Read the evaluation.** Run `solguard evaluate`. Find the rows for logistic regression, gradient boosting and random forest and explain, in your own words, why grouped cross-validation gives lower numbers than the in-sample rule row.
5. **Find a false positive or a miss.** Write a tiny contract with a pattern you think should be flagged but is not (for example, a reentrancy through `token.transfer`) or a safe pattern that gets flagged. Open the matching property in `analysis.py` and point to the exact line that causes it. That is the best way to be ready for the panel question "what can your tool not do?".

---

*Keep this file honest. If the code changes, update the numbers above (`solguard evaluate` regenerates the table in section 5.3).*

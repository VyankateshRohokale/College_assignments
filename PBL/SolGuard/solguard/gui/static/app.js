"use strict";

const SEV_ORDER = ["high", "medium", "low", "info"];
const SEV_MEANING = {
  high: "High: attackers could steal funds or take control of the contract.",
  medium: "Medium: can be abused under some conditions, or can silently break payments.",
  low: "Low: poor practice that raises risk but is not directly exploitable.",
  info: "Info: worth knowing about.",
};
const ML_MEANING = "A small model trained on example functions rates how much this function resembles known vulnerable code. " +
  "It ranks findings to help you decide what to read first. It is a hint, not proof.";

// Plain-language labels for the bundled examples, plus the detector ids each one should trigger.
const SAMPLE_INFO = {
  "vulnerable/EtherBank.sol": ["Reentrancy bank", "SG001, SG009"],
  "vulnerable/LegacyBank.sol": ["Old bank: reentrancy and overflow", "SG001, SG007, SG009"],
  "vulnerable/TxOriginWallet.sol": ["Wallet that trusts tx.origin", "SG002"],
  "vulnerable/UncheckedCalls.sol": ["Ignores failed payments", "SG003"],
  "vulnerable/DelegateProxy.sol": ["Proxy that runs anyone's code", "SG004"],
  "vulnerable/SelfDestructable.sol": ["Contract anyone can destroy", "SG005"],
  "vulnerable/UnprotectedAdmin.sol": ["Admin functions anyone can call", "SG006"],
  "vulnerable/OverflowToken.sol": ["Token that can wrap around", "SG007, SG009"],
  "vulnerable/Lottery.sol": ["Lottery using block time", "SG008"],
  "vulnerable/Payout.sol": ["Payout loop that can get stuck", "SG010"],
  "safe/SafeBank.sol": ["Bank that updates before paying", "no findings"],
  "safe/SafeVault.sol": ["Vault with guarded withdrawals", "no findings"],
  "safe/SafeToken.sol": ["Token with safe arithmetic", "no findings"],
  "safe/Governed.sol": ["Owner-only controls done right", "no findings"],
};
const DEFAULT_SAMPLE = "vulnerable/EtherBank.sol";
const PASTED_NAME = "pasted.sol";

const $ = (id) => document.getElementById(id);
const els = {
  file: $("file"), useMl: $("useMl"), scan: $("scanBtn"), scanLabel: $("scanLabel"),
  exportJson: $("exportJson"), exportMd: $("exportMd"), editor: $("editor"), gutter: $("gutter"), editorWrap: $("editorWrap"),
  viewer: $("viewer"), fileName: $("fileName"), toggle: $("toggleView"), status: $("status"),
  summaryRow: $("summaryRow"), summary: $("summary"), findings: $("findings"), legend: $("legend"), legendBtn: $("legendBtn"),
  samplesBad: $("samplesBad"), samplesGood: $("samplesGood"), heroScan: $("heroScan"), grid: document.querySelector(".grid"),
};
const state = { origin: null, result: null, hidden: new Set(), mode: "edit", busy: false };
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const behavior = () => (reducedMotion() ? "auto" : "smooth");

// Every piece of text from the scanned source or the report goes through textContent, never innerHTML.
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}
function setStatus(msg) { els.status.textContent = msg || ""; }

async function api(path, opts) {
  const r = await fetch(path, opts);
  let data = null;
  try { data = await r.json(); } catch (_) { /* non-JSON (export) is handled by the caller */ }
  if (!r.ok) throw new Error((data && data.error) || `Request failed (${r.status})`);
  return { r, data };
}
const apiName = () => (state.origin ? state.origin.name : PASTED_NAME);
function body() { return JSON.stringify({ source: els.editor.value, filename: apiName(), use_ml: els.useMl.checked }); }
const postJson = () => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: body() });

/* ---------- file name shown above the code ---------- */
function refreshName() {
  const o = state.origin;
  let label;
  if (!o) label = "Pasted code";
  else label = els.editor.value === o.text ? o.name : `${o.name} (edited)`;
  els.fileName.textContent = label;
  els.fileName.title = label;
  document.querySelectorAll(".sample").forEach((btn) => {
    btn.setAttribute("aria-pressed", String(!!o && o.id === btn.dataset.id && els.editor.value === o.text));
  });
}

// True when at least 40% of the non-blank lines in `now` already existed in `then` (a small edit, not a replacement).
function mostlySame(now, then) {
  const old = new Set(then.split("\n").map((l) => l.trim()).filter(Boolean));
  const lines = now.split("\n").map((l) => l.trim()).filter(Boolean);
  if (!lines.length) return false;
  return lines.filter((l) => old.has(l)).length / lines.length >= 0.4;
}

/* ---------- editor with a line-number gutter ---------- */
function updateGutter() {
  const n = els.editor.value.split("\n").length;
  let s = "";
  for (let i = 1; i <= n; i++) s += i + (i < n ? "\n" : "");
  els.gutter.textContent = s;
  els.gutter.scrollTop = els.editor.scrollTop;
}
els.editor.addEventListener("scroll", () => { els.gutter.scrollTop = els.editor.scrollTop; });
els.editor.addEventListener("input", () => {
  // The old result no longer describes this code, and the file name must not stay stale.
  if (!els.editor.value.trim() || (state.origin && !mostlySame(els.editor.value, state.origin.text))) state.origin = null; // new code, not an edit
  updateGutter();
  if (state.result) clearResults("Source changed. Press Scan to check it again.");
  refreshName();
});
els.editor.addEventListener("paste", () => { state.origin = null; }); // pasted code is "Pasted code", not the sample it replaced
els.editor.addEventListener("keydown", (e) => {
  if (e.key === "Tab") {
    e.preventDefault();
    const { selectionStart: s, selectionEnd: t, value } = els.editor;
    els.editor.value = value.slice(0, s) + "    " + value.slice(t);
    els.editor.selectionStart = els.editor.selectionEnd = s + 4;
    els.editor.dispatchEvent(new Event("input"));
  }
});
document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") scan(); });

function showEditor() {
  state.mode = "edit";
  els.editorWrap.hidden = false;
  els.viewer.hidden = true;
  els.toggle.hidden = true;
}
function showViewer() {
  state.mode = "view";
  els.editorWrap.hidden = true;
  els.viewer.hidden = false;
  els.toggle.hidden = false;
}
els.toggle.addEventListener("click", () => { showEditor(); els.editor.focus(); });

function setSource(text, origin) {
  state.origin = origin;
  els.editor.value = text;
  updateGutter();
  els.editor.scrollTop = 0;
  clearResults();
  showEditor();
  refreshName();
}

/* ---------- samples and upload ---------- */
function sampleButton(s) {
  const [title, expect] = SAMPLE_INFO[s.id] || [s.name.replace(/\.sol$/, ""), ""];
  const b = el("button", `sample ${s.group === "safe" ? "safe" : "bad"}`);
  b.type = "button";
  b.title = s.name;
  b.dataset.id = s.id;
  b.setAttribute("aria-pressed", "false");
  b.append(el("span", "s-title", title), el("span", "s-meta", expect || s.name));
  b.addEventListener("click", () => loadSample(s.id, true));
  return b;
}

async function loadSamples() {
  try {
    const { data } = await api("/api/samples");
    for (const s of data.samples) (s.group === "safe" ? els.samplesGood : els.samplesBad).appendChild(sampleButton(s));
    await loadSample(DEFAULT_SAMPLE, false);
  } catch (e) {
    els.samplesBad.appendChild(el("p", "error", "Examples could not be loaded. You can still paste your own code."));
  }
}

async function loadSample(id, andScan) {
  try {
    const { data } = await api(`/api/samples/${id}`);
    setSource(data.source, { id, name: id.split("/")[1], text: data.source });
    if (andScan) await scan();
  } catch (e) { setStatus(e.message); }
}

els.file.addEventListener("change", () => {
  const f = els.file.files[0];
  if (!f) return;
  if (f.size > 250 * 1024) { setStatus("That file is larger than 250 KB."); els.file.value = ""; return; }
  const rd = new FileReader();
  rd.onload = () => { const text = String(rd.result); setSource(text, { id: "upload:" + f.name, name: f.name, text }); };
  rd.readAsText(f);
  els.file.value = "";
});

/* ---------- viewer ---------- */
function worstByLine(findings) {
  const m = new Map();
  for (const f of findings) {
    const cur = m.get(f.line);
    if (cur === undefined || SEV_ORDER.indexOf(f.severity) < SEV_ORDER.indexOf(cur)) m.set(f.line, f.severity);
  }
  return m;
}

function renderViewer(findings) {
  const sev = worstByLine(findings);
  els.viewer.textContent = "";
  els.editor.value.split("\n").forEach((text, i) => {
    const n = i + 1;
    const row = el("div", "line");
    row.id = `L${n}`;
    row.appendChild(el("span", "ln", String(n)));
    row.appendChild(el("span", "code", text === "" ? " " : text));
    if (sev.has(n)) {
      row.classList.add("hit", `sev-${sev.get(n)}`);
      row.title = "Click to jump to the finding";
      row.addEventListener("click", () => focusCard(n));
    }
    els.viewer.appendChild(row);
  });
}

function focusLine(n) {
  const row = $(`L${n}`);
  if (!row) return;
  const box = els.viewer;
  const target = row.offsetTop - box.clientHeight / 2 + row.offsetHeight / 2;
  box.scrollTo({ top: Math.max(0, target), behavior: behavior() });
  row.classList.remove("pulse");
  void row.offsetWidth;
  row.classList.add("pulse");
}

function focusCard(line) {
  const card = els.findings.querySelector(`.card[data-line="${line}"]`);
  if (!card) return;
  markActive(card);
  card.scrollIntoView({ block: "nearest", behavior: behavior() });
}
function markActive(card) {
  els.findings.querySelectorAll(".card.active").forEach((c) => c.classList.remove("active"));
  card.classList.add("active");
}

/* ---------- results ---------- */
function clearResults(message) {
  state.result = null;
  state.hidden.clear();
  els.summary.textContent = "";
  els.summaryRow.hidden = true;
  els.legend.hidden = true;
  els.legendBtn.setAttribute("aria-expanded", "false");
  els.findings.textContent = "";
  els.findings.appendChild(el("p", "empty", "Pick an example or paste a contract, then press Scan. Findings appear here, and the matching lines light up in your code."));
  els.exportJson.disabled = els.exportMd.disabled = true;
  setStatus(message || "");
  if (state.mode === "view") showEditor();
}

els.legendBtn.addEventListener("click", () => {
  const open = els.legend.hidden;
  els.legend.hidden = !open;
  els.legendBtn.setAttribute("aria-expanded", String(open));
});

function renderSummary(summary) {
  els.summary.textContent = "";
  let any = false;
  for (const s of SEV_ORDER) {
    if (!summary[s]) continue;
    any = true;
    const chip = el("button", `chip ${s}${state.hidden.has(s) ? " off" : ""}`, `${summary[s]} ${s}`);
    chip.type = "button";
    chip.title = `${SEV_MEANING[s]} Click to show or hide.`;
    chip.setAttribute("aria-pressed", String(!state.hidden.has(s)));
    chip.addEventListener("click", () => {
      state.hidden.has(s) ? state.hidden.delete(s) : state.hidden.add(s);
      renderSummary(summary);
      renderCards(state.result.findings, false);
    });
    els.summary.appendChild(chip);
  }
  els.summaryRow.hidden = !any;
}

function checkIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(ns, "path");
  p.setAttribute("d", "M4 12.5l5 5L20 6.5");
  svg.appendChild(p);
  return svg;
}

function growBars() { els.findings.querySelectorAll(".bar > span").forEach((b) => { b.style.width = b.dataset.w; }); }

function renderCards(findings, animate) {
  els.findings.textContent = "";
  if (!findings.length) {
    const c = el("div", "clean");
    c.appendChild(checkIcon());
    const t = el("div");
    t.append(el("strong", "", "No findings"), el("p", "", "SolGuard did not spot any of its 10 bug patterns. That does not prove the contract is safe: it is a heuristic check, not an audit."));
    c.appendChild(t);
    els.findings.appendChild(c);
    return;
  }
  const shown = findings.filter((f) => !state.hidden.has(f.severity));
  if (!shown.length) els.findings.appendChild(el("p", "empty", "Every finding is hidden by the filter above. Click a level to show it again."));
  shown.forEach((f, i) => {
    const c = card(f);
    if (animate) c.style.setProperty("--i", String(i)); else c.style.animation = "none";
    els.findings.appendChild(c);
  });
  if (animate && !reducedMotion()) requestAnimationFrame(() => requestAnimationFrame(growBars));
  else growBars();
}

function card(f) {
  const c = el("article", `card ${f.severity}`);
  c.dataset.line = f.line;
  const head = el("button", "card-head");
  head.type = "button";
  head.setAttribute("aria-label", `${f.title}, line ${f.line}. Show it in the code.`);
  const badge = el("span", `badge ${f.severity}`, f.severity[0].toUpperCase() + f.severity.slice(1));
  badge.title = SEV_MEANING[f.severity] || "";
  head.append(badge, el("span", "card-title", `${f.id} ${f.title}`));
  head.appendChild(el("span", "where", `line ${f.line}${f.contract ? ", " + f.contract + (f.function ? "." + f.function : "") : ""}`));
  head.addEventListener("click", () => { markActive(c); if (state.mode !== "view") showViewer(); focusLine(f.line); });
  c.appendChild(head);

  const why = el("p");
  why.append(el("span", "label", "Why it matters: "), document.createTextNode(f.description));
  c.appendChild(why);
  const fix = el("p", "fixline");
  fix.append(el("span", "label", "How to fix: "), document.createTextNode(f.fix));
  c.appendChild(fix);

  if (f.ml_score !== null && f.ml_score !== undefined) {
    const pct = Math.round(f.ml_score * 100);
    const ml = el("div", "ml");
    const bar = el("span", "bar");
    const fill = el("span");
    fill.dataset.w = `${pct}%`;
    bar.appendChild(fill);
    const hint = el("button", "hint-btn mini", "?");
    hint.type = "button";
    hint.setAttribute("aria-label", "What does this percentage mean?");
    hint.setAttribute("aria-expanded", "false");
    hint.title = ML_MEANING;
    const tip = el("p", "ml-hint", ML_MEANING);
    tip.hidden = true;
    hint.addEventListener("click", () => {
      tip.hidden = !tip.hidden;
      hint.setAttribute("aria-expanded", String(!tip.hidden));
    });
    ml.append(bar, el("span", "", `ML estimate: ${pct}% likely vulnerable (${f.ml_verdict})`), hint, tip);
    c.appendChild(ml);
  }

  if (f.snippet) {
    const d = document.createElement("details");
    d.appendChild(el("summary", "", "Show the patched code"));
    const wrap = el("div", "snip");
    const copy = el("button", "btn ghost copy", "Copy");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(f.snippet); copy.textContent = "Copied"; }
      catch (_) { copy.textContent = "Copy failed"; }
      setTimeout(() => (copy.textContent = "Copy"), 1500);
    });
    wrap.append(el("pre", "", f.snippet), copy);
    d.appendChild(wrap);
    c.appendChild(d);
  }
  return c;
}

function showSkeleton() {
  els.findings.textContent = "";
  for (let i = 0; i < 2; i++) els.findings.appendChild(el("div", "skel"));
}

// Bring the two panels into view only if part of them is off screen (for example after a click far above).
function revealPanels() {
  const r = els.grid.getBoundingClientRect();
  if (r.top < 70 || r.top > window.innerHeight * 0.55) els.grid.scrollIntoView({ block: "start", behavior: behavior() });
}

async function scan() {
  if (state.busy) return;
  if (!els.editor.value.trim()) { setStatus("Paste or choose some Solidity first."); return; }
  if (state.mode === "view") showEditor(); // the editor is the source of truth
  state.busy = true;
  els.scan.disabled = true;
  els.scan.classList.add("busy");
  els.scanLabel.textContent = "Scanning";
  setStatus("Scanning...");
  const skel = setTimeout(showSkeleton, 140);
  try {
    const { data } = await api("/api/scan", postJson());
    clearTimeout(skel);
    state.result = data;
    state.hidden.clear();
    renderSummary(data.summary);
    renderCards(data.findings, true);
    renderViewer(data.findings);
    showViewer();
    els.exportJson.disabled = els.exportMd.disabled = false;
    const n = data.findings.length;
    setStatus(n ? `${n} finding${n === 1 ? "" : "s"}` : "No findings");
    for (const err of data.errors) els.findings.prepend(el("p", "error", err));
    revealPanels();
    if (data.findings[0]) setTimeout(() => focusLine(data.findings[0].line), 350);
  } catch (e) {
    clearTimeout(skel);
    clearResults();
    els.findings.textContent = "";
    els.findings.appendChild(el("p", "error", e.message));
  } finally {
    state.busy = false;
    els.scan.disabled = false;
    els.scan.classList.remove("busy");
    els.scanLabel.textContent = "Scan contract";
  }
}
els.scan.addEventListener("click", scan);
els.heroScan.addEventListener("click", async () => {
  const o = state.origin;
  if (!o || o.id !== DEFAULT_SAMPLE || els.editor.value !== o.text) await loadSample(DEFAULT_SAMPLE, false);
  await scan();
});

/* ---------- export ---------- */
async function exportReport(fmt) {
  try {
    const r = await fetch(`/api/export?format=${fmt}`, postJson());
    if (!r.ok) throw new Error((await r.json()).error || `Export failed (${r.status})`);
    const url = URL.createObjectURL(await r.blob());
    const a = el("a");
    a.href = url;
    a.download = `solguard-report.${fmt}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) { setStatus(e.message); }
}
els.exportJson.addEventListener("click", () => exportReport("json"));
els.exportMd.addEventListener("click", () => exportReport("md"));

updateGutter();
loadSamples();

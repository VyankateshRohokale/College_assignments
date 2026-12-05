"use strict";
// All finding text comes from scanned (untrusted) files, so it is only ever put in the page with textContent.

const SEVERITIES = ["critical", "high", "medium", "low", "info"];
const SEVERITY_HELP = {
  critical: "Critical: almost certainly malicious. Do not install.",
  high: "High: a dangerous pattern that is rarely legitimate. Review before use.",
  medium: "Medium: risky or hard to audit. Check it.",
  low: "Low: minor, or it looks like documentation.",
  info: "Info: context only, adds nothing to the score.",
};
const $ = (id) => document.getElementById(id);
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const state = { result: null, active: new Set(SEVERITIES), query: "", rule: "" };

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function setStatus(message, kind) {
  const s = $("status");
  s.textContent = message;
  s.className = kind ? `status ${kind}` : "status";
}

// ---- input tabs ----------------------------------------------------------
function selectTab(which) {
  const isPath = which === "path";
  $("tab-path").setAttribute("aria-selected", String(isPath));
  $("tab-upload").setAttribute("aria-selected", String(!isPath));
  $("tab-path").tabIndex = isPath ? 0 : -1;
  $("tab-upload").tabIndex = isPath ? -1 : 0;
  $("tab-path").parentElement.setAttribute("data-sel", which);
  $("form-path").hidden = !isPath;
  $("form-upload").hidden = isPath;
}
$("tab-path").addEventListener("click", () => selectTab("path"));
$("tab-upload").addEventListener("click", () => selectTab("upload"));

// ---- scanning ------------------------------------------------------------
function clearResults() {
  state.result = null;
  $("results").hidden = true;
  $("findings").replaceChildren();
}

async function runScan(request, busyButtons, scrollToResult = true) {
  clearResults();
  setStatus("Reading the files...", "busy");
  busyButtons.forEach((b) => { b.disabled = true; b.classList.add("busy"); });
  try {
    const resp = await fetch("/api/scan", request);
    let data = {};
    try { data = await resp.json(); } catch (_) { /* non-JSON error page */ }
    if (!resp.ok) throw new Error(data.error || `Scan failed (HTTP ${resp.status})`);
    state.result = data;
    state.active = new Set(SEVERITIES);
    state.query = "";
    state.rule = "";
    $("search").value = "";
    renderAll();
    setStatus(`Scanned ${data.files_scanned} file(s) and found ${data.findings.length} issue(s).`, "");
    if (scrollToResult) $("results").scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
  } catch (err) {
    clearResults();
    setStatus(err.message, "error");
  } finally {
    busyButtons.forEach((b) => { b.disabled = false; b.classList.remove("busy"); });
  }
}

$("form-path").addEventListener("submit", (e) => {
  e.preventDefault();
  runScan({
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path: $("path").value }),
  }, [e.target.querySelector("button")]);
});

$("form-upload").addEventListener("submit", (e) => {
  e.preventDefault();
  const file = $("file").files[0];
  if (!file) { clearResults(); setStatus("Choose a file first.", "error"); return; }
  const body = new FormData();
  body.append("file", file);
  runScan({ method: "POST", body }, [e.target.querySelector("button")]);
});

function demoRequest(id) {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ demo: id }) };
}

async function loadDemos() {
  try {
    const resp = await fetch("/api/demos");
    const { demos } = await resp.json();
    if (!demos || !demos.length) return;
    const list = $("demo-list");
    demos.forEach((id) => {
      const bad = id.startsWith("malicious");
      const b = el("button", `demo ${bad ? "bad" : "good"}`, id);
      b.type = "button";
      b.title = bad ? "A bundled example that is malicious on purpose" : "A bundled example that is safe";
      b.addEventListener("click", () => runScan(demoRequest(id), [b]));
      list.append(b);
    });
    $("demos").hidden = false;

    const heroDemo = demos.find((id) => id === "malicious/exfil-skill") || demos.find((id) => id.startsWith("malicious"));
    if (heroDemo) {
      const btn = $("hero-demo");
      btn.hidden = false;
      btn.addEventListener("click", () => runScan(demoRequest(heroDemo), [btn]));
    }
  } catch (_) { /* demos are optional */ }
}

// ---- rendering -----------------------------------------------------------
function gaugeClass(score) {
  if (score >= 75) return "gauge bad";
  if (score >= 50) return "gauge high";
  if (score >= 25) return "gauge warn";
  return "gauge";
}

function countUp(node, target) {
  if (reduceMotion || target === 0) { node.textContent = String(target); return; }
  const start = performance.now();
  const duration = 900;
  node.textContent = "0";
  const tick = (now) => {
    const t = Math.min(1, (now - start) / duration);
    node.textContent = String(Math.round(target * (1 - Math.pow(1 - t, 3))));
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function renderSummary(r) {
  $("results").hidden = false;
  $("target").textContent = r.target;
  $("files").textContent = String(r.files_scanned);
  $("gauge").setAttribute("class", gaugeClass(r.score));
  $("gauge").setAttribute("aria-label", `Risk score ${r.score} out of 100`);
  // pathLength=100, so the dash offset is simply the unfilled share. Set through the CSSOM (allowed by the
  // CSP) because a stylesheet rule would override an SVG attribute.
  const fill = $("g-fill");
  fill.style.strokeDashoffset = "100";
  fill.style.opacity = r.score === 0 ? "0" : "1"; // a zero-length round cap would otherwise show as a dot
  requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.strokeDashoffset = String(100 - r.score); }));
  countUp($("g-num"), r.score);
  $("rating").textContent = `Rating: ${r.rating}`;

  const chips = $("chips");
  chips.replaceChildren();
  SEVERITIES.forEach((sev) => {
    const n = r.counts[sev] || 0;
    const chip = el("button", `chip sev-${sev}`);
    chip.type = "button";
    chip.title = SEVERITY_HELP[sev];
    chip.setAttribute("aria-pressed", String(state.active.has(sev)));
    chip.append(el("span", "", sev.toUpperCase()), el("span", "n", String(n)));
    chip.addEventListener("click", () => {
      state.active.has(sev) ? state.active.delete(sev) : state.active.add(sev);
      chip.setAttribute("aria-pressed", String(state.active.has(sev)));
      renderFindings(false);
    });
    chips.append(chip);
  });

  const select = $("rule");
  select.replaceChildren(new Option("All rules", ""));
  [...new Set(r.findings.map((f) => f.rule_id))].sort().forEach((id) => select.append(new Option(id, id)));
}

function visible(f) {
  if (!state.active.has(f.severity)) return false;
  if (state.rule && f.rule_id !== state.rule) return false;
  if (!state.query) return true;
  return `${f.rule_id} ${f.file} ${f.message} ${f.fix}`.toLowerCase().includes(state.query);
}

// animate=true only for a fresh scan, so typing in the search box does not replay the entrance.
function renderFindings(animate) {
  const list = $("findings");
  list.replaceChildren();
  list.classList.toggle("enter", Boolean(animate) && !reduceMotion);
  const all = state.result.findings;
  const shown = all.filter(visible);
  $("count").textContent = `Showing ${shown.length} of ${all.length} finding(s)`;
  if (!shown.length) {
    list.append(el("li", "empty", all.length ? "No findings match the current filters." : "No issues found. This is a static scan; it does not prove a skill is safe."));
    return;
  }
  shown.forEach((f, i) => {
    const li = el("li", `finding f-${f.severity}`);
    li.style.setProperty("--i", String(Math.min(i, 12)));
    const head = el("div", "f-head");
    head.append(
      el("span", `badge sev-${f.severity}`, f.severity.toUpperCase()),
      el("span", "f-rule", f.rule_id),
      el("code", "f-loc", `${f.file}:${f.line}`),
    );
    const fix = el("p", "f-fix");
    fix.append(el("strong", "", "Fix: "), document.createTextNode(f.fix));
    li.append(head, el("p", "f-why", f.message), fix);
    list.append(li);
  });
}

function renderAll() { renderSummary(state.result); renderFindings(true); }

$("search").addEventListener("input", (e) => { state.query = e.target.value.trim().toLowerCase(); if (state.result) renderFindings(false); });
$("rule").addEventListener("change", (e) => { state.rule = e.target.value; if (state.result) renderFindings(false); });

// ---- export --------------------------------------------------------------
function download(name, mime, text) {
  const url = URL.createObjectURL(new Blob([text], { type: mime }));
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("exp-json").addEventListener("click", () => {
  if (!state.result) return;
  const { markdown, ...report } = state.result;
  download("skillguard-report.json", "application/json", JSON.stringify(report, null, 2) + "\n");
});
$("exp-md").addEventListener("click", () => {
  if (state.result) download("skillguard-report.md", "text/markdown", state.result.markdown);
});

// ---- hero: replay the example scan ---------------------------------------
$("replay").addEventListener("click", () => {
  const doc = $("doc");
  doc.classList.remove("play");
  void doc.offsetWidth; // restart the CSS animations
  doc.classList.add("play");
});

loadDemos();

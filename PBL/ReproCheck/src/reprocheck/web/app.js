"use strict";
// ReproCheck GUI. All scanned text is inserted with textContent only (never innerHTML).
(function () {
  const $ = (id) => document.getElementById(id);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SEV_TIP = {
    high: "High: the project will probably fail to run, or the results cannot be trusted. Costs 12 points.",
    medium: "Medium: likely to change results or cause trouble on another machine. Costs 6 points.",
    low: "Low: a small risk worth tidying up. Costs 2 points.",
    info: "Info: good practice, no points taken off.",
  };
  const FAMILY_ORDER = ["Environment", "Randomness", "Data", "Notebooks", "Project", "Safety"];
  const SAMPLE_TONE = { clean_study: "good", nearly_ok: "ok", notebook_hidden_state: "bad", messy_lab: "bad" };

  let last = null;          // last scan result
  let rafId = 0;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  // ---------------------------------------------------------------- hero mock
  function playMock() {
    const m = document.querySelector(".mock");
    m.classList.remove("play");
    void m.offsetWidth;                      // restart the CSS animation
    m.classList.add("play");
  }
  playMock();
  $("replay").addEventListener("click", playMock);

  // ---------------------------------------------------------------- tabs
  const tabs = [$("tab-path"), $("tab-up")];
  const slider = document.querySelector(".tab-slider");
  function moveSlider() {
    const on = tabs.find((t) => t.classList.contains("on"));
    slider.style.width = on.offsetWidth + "px";
    slider.style.transform = "translateX(" + (on.offsetLeft - 4) + "px)";
  }
  function selectTab(which) {
    tabs.forEach((t) => {
      const active = t === which;
      t.classList.toggle("on", active);
      t.setAttribute("aria-selected", String(active));
      $(t.getAttribute("aria-controls")).hidden = !active;
    });
    moveSlider();
  }
  tabs.forEach((t) => t.addEventListener("click", () => selectTab(t)));
  window.addEventListener("resize", moveSlider);
  moveSlider();

  // ---------------------------------------------------------------- scanning
  function setBusy(busy) {
    $("scanBtn").disabled = busy;
    $("scanBtn").classList.toggle("loading", busy);
    document.querySelectorAll(".chip").forEach((c) => (c.disabled = busy));
  }
  function setStatus(text, isErr) {
    const s = $("status");
    s.textContent = text;
    s.classList.toggle("err", !!isErr);
  }
  function clearResults() {
    last = null;
    $("results").hidden = true;
  }

  async function runScan(init, shown) {
    clearResults();
    setBusy(true);
    setStatus("Reading " + shown + " ...");
    try {
      const r = await fetch("/api/scan", init);
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(data.error || "The check failed (HTTP " + r.status + ").");
      setStatus("Done. " + data.files_scanned + " file(s) read, " + data.findings.length + " finding(s).");
      show(data);
    } catch (err) {
      setStatus(err.message || "Could not reach the local server.", true);
    } finally {
      setBusy(false);
    }
  }
  const scanPath = (p) => runScan({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: p }) }, p);
  const scanSample = (id) => runScan({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sample: id }) }, "sample " + id);
  function scanFile(file) {
    const fd = new FormData();
    fd.append("file", file);
    $("dropName").textContent = file.name + " (" + Math.max(1, Math.round(file.size / 1024)) + " KB)";
    return runScan({ method: "POST", body: fd }, file.name);
  }

  $("pathForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = $("pathInput").value.trim();
    if (!v) { setStatus("Type a folder path first, or try one of the samples below.", true); return; }
    scanPath(v);
  });
  const drop = $("drop");
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) scanFile(f); });
  drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("fileInput").click(); } });
  $("fileInput").addEventListener("change", (e) => { const f = e.target.files[0]; if (f) scanFile(f); e.target.value = ""; });
  $("heroSample").addEventListener("click", () => { document.getElementById("scanner").scrollIntoView({ behavior: reduce ? "auto" : "smooth" }); scanSample("messy_lab"); });

  // ---------------------------------------------------------------- showing a result
  function tone(score) { return score >= 90 ? "good" : score >= 70 ? "mid" : "low"; }

  function animateGauge(score) {
    const arc = $("gArc"), num = $("gNum");
    arc.setAttribute("class", "g-arc " + (tone(score) === "good" ? "" : tone(score)));
    cancelAnimationFrame(rafId);
    if (reduce) { arc.style.strokeDasharray = score + " 100"; num.textContent = String(score); return; }
    const t0 = performance.now(), dur = 1100;
    const step = (now) => {
      const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      const v = score * e;
      arc.style.strokeDasharray = v.toFixed(2) + " 100";
      num.textContent = String(Math.round(v));
      if (p < 1) rafId = requestAnimationFrame(step);
    };
    arc.style.strokeDasharray = "0 100";
    rafId = requestAnimationFrame(step);
  }

  function show(data) {
    last = data;
    $("results").hidden = false;
    const t = tone(data.score);
    const rating = $("rating");
    rating.textContent = data.rating;
    rating.className = "rating " + t;
    $("target").textContent = data.target;
    $("sub").textContent = data.findings.length === 0
      ? "No issues found. A clean static check does not prove the results are correct."
      : data.findings.length + " thing(s) that could stop someone else rerunning this. Fix the top ones first.";
    animateGauge(data.score);

    const counts = $("counts");
    counts.replaceChildren();
    ["high", "medium", "low", "info"].forEach((s) => {
      const b = el("span", "badge " + s, s + " " + data.counts[s]);
      b.tabIndex = 0;
      b.setAttribute("data-tip", SEV_TIP[s]);
      counts.appendChild(b);
    });

    const notes = $("notes");
    notes.replaceChildren();
    data.notes.forEach((n) => notes.appendChild(el("p", "note", n)));

    const fixBox = $("fixBox"), fixList = $("fixList");
    fixList.replaceChildren();
    fixBox.hidden = data.checklist.length === 0;
    data.checklist.forEach((c, i) => {
      const li = el("li");
      li.style.animationDelay = reduce ? "0ms" : 250 + i * 90 + "ms";
      li.appendChild(el("span", "pts", "+" + c.points));
      const d = el("div");
      d.appendChild(el("b", "", c.title + (c.count > 1 ? " (" + c.count + " places)" : "")));
      d.appendChild(el("span", "f", c.fix));
      li.appendChild(d);
      fixList.appendChild(li);
    });

    $("search").value = "";
    $("family").value = "";
    renderFindings();
    $("results").scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }

  const familyOf = {};          // rule id -> area, filled from /api/rules

  function where(f) {
    return f.file + (f.cell != null ? " cell " + f.cell : "") + (f.line ? ":" + f.line : "");
  }

  function renderFindings() {
    const box = $("findings");
    box.replaceChildren();
    if (!last) return;
    const q = $("search").value.trim().toLowerCase();
    const fam = $("family").value;
    const rows = last.findings.filter((f) =>
      (!fam || familyOf[f.rule_id] === fam) &&
      (!q || (f.rule_id + " " + f.title + " " + f.message + " " + where(f)).toLowerCase().includes(q)));
    $("showing").textContent = last.findings.length ? "Showing " + rows.length + " of " + last.findings.length + " finding(s)" : "";
    if (!last.findings.length) {
      box.appendChild(el("p", "empty", "Nothing to fix. Nice work."));
      return;
    }
    rows.forEach((f, i) => {
      const card = el("article", "finding " + f.severity);
      card.style.animationDelay = reduce ? "0ms" : Math.min(i, 14) * 55 + "ms";
      const top = el("div", "f-top");
      const sev = el("span", "badge " + f.severity, f.severity);
      sev.setAttribute("data-tip", SEV_TIP[f.severity]);
      top.append(sev, el("span", "f-title", f.rule_id + "  " + f.title), el("code", "f-where", where(f)));
      card.appendChild(top);
      card.appendChild(el("p", "f-why", f.message));
      const fix = el("p", "f-fix");
      fix.append(el("b", "", "Fix: "), document.createTextNode(f.fix));
      card.appendChild(fix);
      box.appendChild(card);
    });
  }
  $("search").addEventListener("input", renderFindings);
  $("family").addEventListener("change", renderFindings);

  function download(name, text, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  $("expJson").addEventListener("click", () => {
    if (!last) return;
    const { markdown, ...rest } = last;
    download("reprocheck-report.json", JSON.stringify(rest, null, 2), "application/json");
  });
  $("expMd").addEventListener("click", () => last && download("reprocheck-report.md", last.markdown, "text/markdown"));

  // ---------------------------------------------------------------- samples and the rule grid
  async function init() {
    try {
      const [s, r] = await Promise.all([fetch("/api/samples").then((x) => x.json()), fetch("/api/rules").then((x) => x.json())]);
      const chips = $("chips");
      s.samples.forEach((sm) => {
        const b = el("button", "chip " + (SAMPLE_TONE[sm.id] || ""));
        b.type = "button";
        b.append(el("i"), document.createTextNode(sm.label));
        b.addEventListener("click", () => scanSample(sm.id));
        chips.appendChild(b);
      });
      if (!s.samples.length) chips.appendChild(el("span", "hint", "Samples are only available in the source folder."));

      const rules = r.rules.filter((x) => x.id !== "RC099");
      rules.forEach((x) => (familyOf[x.id] = x.family));
      const families = FAMILY_ORDER.filter((f) => rules.some((x) => x.family === f));
      const grid = $("grid");
      rules.sort((a, b) => FAMILY_ORDER.indexOf(a.family) - FAMILY_ORDER.indexOf(b.family));
      rules.forEach((x) => {
        const tile = el("article", "tile");
        tile.tabIndex = 0;
        const fam = el("div", "fam");
        fam.append(el("span", "sev " + x.severity), document.createTextNode(x.family));
        tile.append(fam, el("span", "id", x.id), el("h3", "", x.title), el("p", "", x.what), el("p", "why", "Why it matters: " + x.why));
        grid.appendChild(tile);
      });
      $("gridLead").textContent = rules.length + " rules in " + families.length + " areas. Hover or tap a card to see why it matters.";
      const sel = $("family");
      families.forEach((f) => { const o = el("option", "", f); o.value = f; sel.appendChild(o); });
    } catch (e) {
      $("chips").appendChild(el("span", "hint", "Could not load samples from the local server."));
    }
  }
  init();
})();

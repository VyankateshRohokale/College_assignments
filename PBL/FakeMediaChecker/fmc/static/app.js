(function () {
  "use strict";
  var MAX = 80 * 1024 * 1024;
  var OK = /\.(jpe?g|png|bmp|webp|tiff?|mp4|mov|avi|mkv|webm|m4v|mpe?g)$/i;
  var VIDEO = /\.(mp4|mov|avi|mkv|webm|m4v|mpe?g)$/i;
  var LIMITS = "JPG, PNG, WebP, BMP, TIFF, MP4, MOV, AVI, MKV or WebM, up to 80 MB";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var form = document.getElementById("upload-form");
  var input = document.getElementById("file");
  var drop = document.getElementById("drop");
  var btn = document.getElementById("go");
  var msg = document.getElementById("client-error");
  var status = document.getElementById("status");
  var empty = document.getElementById("drop-empty");
  var ready = document.getElementById("drop-ready");
  var thumb = document.getElementById("thumb");
  var thumbVideo = document.getElementById("thumb-video");
  var thumbFile = document.getElementById("thumb-file");
  var thumbBox = document.getElementById("thumb-box");
  var fname = document.getElementById("fname");
  var fsize = document.getElementById("fsize");
  var out = document.getElementById("result");
  var current = null, busy = false, lastReport = null;

  var WHAT = {
    copy_move: "Looks for parts of the picture that were copied and pasted somewhere else in the same picture.",
    ela: "Re-saves the image and checks which areas react differently, a hint that they were edited at another time.",
    noise: "Compares the camera's natural grain across the picture. A patch with different grain may come from another photo.",
    jpeg: "Checks whether the 8 by 8 JPEG tiles line up everywhere. Pasted or resized areas often break the pattern.",
    metadata: "Reads the hidden file details (camera, date, editing software) for gaps or editor tags.",
    reference: "Compares the file with your folder of known originals to spot a changed copy."
  };
  var PLAIN = {
    low: "Nothing stood out. That does not prove the file is untouched, only that these checks found no clear sign of editing.",
    mid: "A few checks raised flags. Look at the highlighted areas before you trust this file.",
    high: "Several checks point to parts of this file having been altered. Look at the highlighted areas."
  };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function show(el, on) { el.toggleAttribute("hidden", !on); }   // works for SVG too (no .hidden property there)
  function size(n) { return n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }
  function band(score) { return score < 35 ? "low" : (score < 60 ? "mid" : "high"); }
  function strength(s) {
    if (s < 0.15) return ["Nothing found", "low"];
    if (s < 0.4) return ["Weak hint", "low"];
    if (s < 0.7) return ["Noticeable", "mid"];
    return ["Strong", "high"];
  }

  /* ---------- upload box ---------- */
  function problem(f) {
    if (!f) return "Choose a file first.";
    if (!OK.test(f.name)) return "This file type is not supported. Choose a JPG, PNG, WebP, BMP, TIFF or common video file.";
    if (f.size > MAX) return "This file is larger than 80 MB. Choose a smaller one.";
    return "";
  }
  function showError(t) { msg.textContent = t; msg.hidden = !t; }
  function setFile(f) {
    var p = problem(f);
    showError(f && p ? p : "");
    if (!f || p) { current = null; show(empty, true); show(ready, false); btn.disabled = true; return; }
    current = f;
    fname.textContent = f.name;
    fsize.textContent = size(f.size);
    show(empty, false); show(ready, true);
    show(thumbFile, false);
    if (VIDEO.test(f.name)) { show(thumb, false); show(thumbVideo, true); }
    else {
      show(thumbVideo, false); show(thumb, true); thumb.removeAttribute("src");
      var r = new FileReader();
      r.onload = function () { if (current === f) thumb.src = r.result; };
      r.readAsDataURL(f);
    }
    btn.disabled = busy;
    if (out.innerHTML) out.classList.add("stale");   // the result on screen belongs to the previous file
  }
  thumb.addEventListener("error", function () { show(thumb, false); show(thumbFile, true); });
  function setBusy(b) {
    busy = b;
    btn.disabled = b || !current;
    btn.classList.toggle("busy", b);
    btn.querySelector(".btn-label").textContent = b ? "Checking" : "Analyse";
    thumbBox.classList.toggle("scanning", b);
    status.textContent = b ? "Running 6 checks on this computer. This can take a few seconds." : LIMITS;
  }

  if (form) {
    input.addEventListener("change", function () { setFile(input.files[0]); input.value = ""; });
    ["dragenter", "dragover"].forEach(function (e) { drop.addEventListener(e, function (ev) { ev.preventDefault(); drop.classList.add("over"); }); });
    ["dragleave", "drop"].forEach(function (e) { drop.addEventListener(e, function (ev) { ev.preventDefault(); drop.classList.remove("over"); }); });
    drop.addEventListener("drop", function (ev) { if (ev.dataTransfer.files.length) setFile(ev.dataTransfer.files[0]); });
    ["dragover", "drop"].forEach(function (e) { window.addEventListener(e, function (ev) { ev.preventDefault(); }); });
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (busy) return;
      var p = problem(current);
      if (p) { showError(p); return; }
      analyse(current);
    });
  }

  function analyse(f) {
    showError(""); setBusy(true);
    var fd = new FormData(); fd.append("file", f, f.name);
    fetch("/api/analyze", { method: "POST", body: fd })
      .then(function (r) { return r.json().catch(function () { return { error: "The server sent an unreadable answer. Try again." }; }).then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (!x.ok) { showError(x.d.error || "Something went wrong. Try another file."); return; }
        render(x.d, true);
      })
      .catch(function () { showError("Could not reach the local app. Check that it is still running, then try again."); })
      .then(function () { setBusy(false); });
  }

  /* ---------- result ---------- */
  function render(d, scroll) {
    lastReport = d;
    var b = band(d.score), sc = Math.round(d.score);
    var FULL = 314.16;
    var h = '<div class="result-head"><h2>Result</h2><span class="chip">' + esc(d.kind) + '</span>' +
      (d.model_probability != null ? '<span class="chip" title="A small model trained on synthetic images. A second opinion, not the score.">second opinion: ' + esc(d.model_probability) + '</span>' : '') + '</div>';
    h += '<div class="verdict-card band-' + b + '"><div class="gauge" role="img" aria-label="Manipulation likelihood ' + sc + ' out of 100">' +
      '<svg viewBox="0 0 240 130"><path class="g-bg" d="M20 120 A100 100 0 0 1 220 120"/>' +
      '<path class="g-fg" d="M20 120 A100 100 0 0 1 220 120" stroke-dasharray="' + FULL + '" stroke-dashoffset="' + FULL + '" data-target="' + (FULL * (1 - d.score / 100)).toFixed(2) + '"/></svg>' +
      '<div class="g-num"><span id="count" data-to="' + sc + '">0</span><small>/100</small></div></div>' +
      '<div><p class="verdict">' + esc(d.verdict) + '</p><p class="plain">' + PLAIN[b] + '</p><p class="disc">' + esc(d.disclaimer) + '</p></div></div>';

    if (d.heatmap_jpeg_base64 && d.preview_jpeg_base64) {
      h += '<div class="block"><h3>Where the checks found something</h3>' +
        '<p class="hint">Drag the slider. On the right, coloured areas are where the checks found something. The redder the colour, the stronger the sign.</p>' +
        '<div class="compare" id="compare" style="--pos:100%">' +
        '<img src="data:image/jpeg;base64,' + d.preview_jpeg_base64 + '" alt="The image as it was analysed">' +
        '<img class="c-top" src="data:image/jpeg;base64,' + d.heatmap_jpeg_base64 + '" alt="The same image with suspicious areas coloured">' +
        '<span class="tag l">Original</span><span class="tag r">Suspicious areas</span><span class="c-handle"></span>' +
        '<input type="range" min="0" max="100" value="100" aria-label="Slide to compare the original with the highlighted areas"></div></div>';
    }

    h += '<div class="block"><h3>Why this score</h3><p class="hint">Six checks, each looking for a different trace of editing.</p><div class="sig-list">';
    d.signals.forEach(function (s, i) {
      var st = s.applicable ? strength(s.score) : ["Not used this time", "na"];
      var cls = s.applicable ? "s-" + st[1] : "s-na";
      var pct = s.applicable ? Math.round(s.score * 100) : 0;
      h += '<div class="sig ' + cls + '" style="--i:' + i + '"><div><h4>' + esc(s.label) + '</h4><p class="what">' + esc(WHAT[s.name] || "") + '</p>' +
        '<p class="found">' + esc(s.detail) + '</p></div><div class="meter"><span class="word">' + esc(st[0]) + '</span>' +
        '<div class="bar-track"><i class="bar-fill" data-w="' + pct + '"></i></div>' +
        '<span class="meta">' + (s.applicable ? 'strength ' + pct + '%, weight ' + esc(s.weight) + ', adds ' + esc(s.contribution) : 'did not apply to this file') + '</span></div></div>';
    });
    h += '</div><details class="calc"><summary>How the score is calculated</summary><p>Score = 100 &times; (1 &minus; &prod;(1 &minus; weight &times; strength)), taken over the checks that applied. Every number above is shown, so you can check it by hand.</p></details></div>';

    if (d.frames && d.frames.length) {
      h += '<div class="block"><h3>Sampled frames</h3><div class="frames">' +
        d.frames.map(function (f) { return '<span class="chip">frame ' + esc(f.frame) + ': ' + esc(f.score) + '</span>'; }).join("") + '</div></div>';
    }
    if (d.notes && d.notes.length) h += '<div class="notes">' + d.notes.map(function (n) { return '<p>Note: ' + esc(n) + '</p>'; }).join("") + '</div>';
    h += '<div class="export noprint"><button type="button" id="dl-html">Download report (HTML)</button><button type="button" id="dl-json">Download JSON</button><button type="button" id="print">Print or save as PDF</button></div>';

    out.innerHTML = h; out.hidden = false; out.classList.remove("stale");
    animate(sc);
    wireCompare();
    document.getElementById("dl-json").addEventListener("click", function () { save("fmc-report.json", JSON.stringify(strip(d), null, 2), "application/json"); });
    document.getElementById("dl-html").addEventListener("click", exportHtml);
    document.getElementById("print").addEventListener("click", function () { window.print(); });
    if (scroll) out.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }

  function animate(score) {
    var fg = out.querySelector(".g-fg"), count = document.getElementById("count");
    var to = parseFloat(fg.getAttribute("data-target"));
    var fills = out.querySelectorAll(".bar-fill");
    function setFills() { fills.forEach(function (f) { f.style.width = f.getAttribute("data-w") + "%"; }); }
    if (reduce) { fg.setAttribute("stroke-dashoffset", to); count.textContent = score; setFills(); return; }
    requestAnimationFrame(function () { requestAnimationFrame(function () { fg.setAttribute("stroke-dashoffset", to); setFills(); }); });
    var t0 = null, dur = 1100;
    function step(t) {
      if (t0 === null) t0 = t;
      var k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      count.textContent = Math.round(score * e);
      if (k < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function wireCompare() {
    var c = document.getElementById("compare");
    if (!c) return;
    var r = c.querySelector("input");
    function set(v) { c.style.setProperty("--pos", v + "%"); }
    r.addEventListener("input", function () { set(r.value); });
    if (reduce) { r.value = 50; set(50); return; }
    var t0 = null, dur = 1100;   // one sweep from 100% to 50% so people see it can be dragged
    function step(t) {
      if (t0 === null) t0 = t;
      var k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3), v = 100 - 50 * e;
      if (!c.dataset.touched) { r.value = v; set(v); }
      if (k < 1 && !c.dataset.touched) requestAnimationFrame(step);
    }
    r.addEventListener("pointerdown", function () { c.dataset.touched = "1"; });
    r.addEventListener("keydown", function () { c.dataset.touched = "1"; });
    setTimeout(function () { requestAnimationFrame(step); }, 500);
  }

  /* ---------- export ---------- */
  function strip(d) { var c = JSON.parse(JSON.stringify(d)); delete c.heatmap_jpeg_base64; delete c.preview_jpeg_base64; return c; }
  function save(name, text, type) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: type }));
    a.download = name; document.body.appendChild(a); a.click(); a.remove();
  }
  function exportHtml() {
    fetch("/static/app.css").then(function (r) { return r.text(); }).then(function (css) {
      var el = out.cloneNode(true);
      el.querySelectorAll(".noprint").forEach(function (n) { n.remove(); });
      var g = el.querySelector(".g-fg"); if (g) g.setAttribute("stroke-dashoffset", g.getAttribute("data-target"));
      var cnt = el.querySelector("#count"); if (cnt) cnt.textContent = cnt.getAttribute("data-to");
      el.querySelectorAll(".bar-fill").forEach(function (f) { f.style.width = f.getAttribute("data-w") + "%"; });
      el.querySelectorAll(".sig").forEach(function (s) { s.style.animation = "none"; });
      var cmp = el.querySelector("#compare");
      if (cmp) {
        var imgs = cmp.querySelectorAll("img");
        cmp.outerHTML = '<div class="pair"><figure><img alt="Original" src="' + imgs[0].src + '"><figcaption>Original</figcaption></figure>' +
          '<figure><img alt="Suspicious areas" src="' + imgs[1].src + '"><figcaption>Suspicious areas</figcaption></figure></div>';
      }
      var extra = ".pair{display:grid;grid-template-columns:1fr 1fr;gap:1rem}.pair img{width:100%;border-radius:10px}.pair figure{margin:0}.pair figcaption{color:var(--mute);font-size:.85rem;margin-top:.3rem}";
      save("fmc-report.html", "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>FakeMediaChecker report</title><style>" + css + extra + "</style><main class=wrap><section class=result>" + el.innerHTML + "</section></main>", "text/html");
    });
  }

  /* ---------- page loaded with a result already attached (plain form post) ---------- */
  var boot = document.getElementById("boot");
  if (boot) { try { render(JSON.parse(boot.textContent), false); } catch (e) { /* ignore */ } }
})();

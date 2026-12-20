/* Release Delta front end: count-up numbers, clickable rows, record viewer, browse and search. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var fmt = function (n) { return Number(n).toLocaleString("en-US"); };
  var BAND = { 3: "Major", 2: "Notable", 1: "Minor" };
  var KIND = { r: "Revealed", h: "Hidden again", i: "Area revealed", hi: "Area hidden again" };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- numbers that count up once they come into view ---- */
  function countUp(el) {
    var end = +el.getAttribute("data-count"), t0 = null, dur = 1400;
    if (reduce) { el.textContent = fmt(end); return; }
    function step(t) {
      if (!t0) t0 = t;
      var p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(Math.round(end * e));
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }
  var counters = $$("[data-count]");
  if (counters.length) {
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (ents) {
        ents.forEach(function (en) { if (en.isIntersecting) { countUp(en.target); io.unobserve(en.target); } });
      }, { threshold: 0.4 });
      counters.forEach(function (c) { c.textContent = "0"; io.observe(c); });
    } else counters.forEach(function (c) { c.textContent = fmt(c.getAttribute("data-count")); });
  }

  /* ---- feature wipes on the landing page ---- */
  $$(".wipe").forEach(function (st) {
    var sl = $(".slider", st), old = $(".old", st), h = $(".handle", st);
    if (!sl) return;
    sl.addEventListener("input", function () { old.style.clipPath = "inset(0 " + (100 - sl.value) + "% 0 0)"; h.style.left = sl.value + "%"; });
  });

  /* ---- landing wipe: drag 1:1, a short spring nudge on load shows that it moves ---- */
  $$(".xwipe").forEach(function (w) {
    var r = $("input", w), stop = false;
    function set(x) { w.style.setProperty("--x", x + "%"); }
    r.addEventListener("input", function () { stop = true; set(r.value); });
    r.addEventListener("pointerdown", function () { stop = true; w.classList.add("drag"); });
    ["pointerup", "pointercancel", "blur"].forEach(function (ev) { r.addEventListener(ev, function () { w.classList.remove("drag"); }); });
    if (reduce || !w.classList.contains("hint")) return;
    var t0 = null, started = false;
    function step(t) {
      if (stop) return;
      if (t0 === null) t0 = t;
      var s = (t - t0) / 1000 - 0.6;
      if (s < 0) { requestAnimationFrame(step); return; }
      var x = 50 + 16 * Math.exp(-4.2 * s) * Math.sin(9 * s);
      set(x); r.value = x;
      if (s < 1.6) requestAnimationFrame(step); else { set(50); r.value = 50; }
    }
    function go() { if (!started) { started = true; requestAnimationFrame(step); } }
    if ("IntersectionObserver" in window) {
      var o = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { go(); o.disconnect(); } }, { threshold: 0.5 });
      o.observe(w);
    } else go();
  });

  /* ---- phone menu ---- */
  var mb = $(".mb"), mn = $("#mnav");
  if (mb && mn) mb.addEventListener("click", function () {
    var open = mb.getAttribute("aria-expanded") !== "true";
    mb.setAttribute("aria-expanded", open); mn.hidden = !open;
    if (open) { var i = $("input", mn); if (i) i.focus(); }
  });

  /* ---- whole table rows act as links ---- */
  document.addEventListener("click", function (e) {
    var tr = e.target.closest && e.target.closest("tr.go[data-href]");
    if (tr && !e.target.closest("a")) location.href = tr.getAttribute("data-href");
  });

  /* ---- record page ---- */
  var recEl = $("#rec-data");
  if (recEl) record(JSON.parse(recEl.textContent));

  function record(R) {
    var tabs = $$(".tabs button"), work = $("#work"), note = $("#note"), links = $("#links");
    var state = { comp: null, page: null, filter: "all", sel: null, pos: 50, boxes: true, mode: "wipe", view: "one", zoom: 1 };
    try { state.mode = localStorage.ovMode || "wipe"; state.view = localStorage.ovView || "one"; } catch (e) {}
    var ZOOMS = [0.6, 0.8, 1, 1.5, 2, 3], io = null;
    var IC = {
      prev: '<path d="M11 4L6 9l5 5"/>', next: '<path d="M7 4l5 5-5 5"/>',
      wipe: '<rect x="2.5" y="2.5" width="13" height="13"/><path d="M9 1v16"/><path d="M5.5 9h-1M13.5 9h-1"/>',
      side: '<rect x="1.5" y="3.5" width="6.5" height="11"/><rect x="10" y="3.5" width="6.5" height="11"/>',
      one: '<rect x="4.5" y="1.5" width="9" height="15"/><path d="M7 5h4M7 8h4M7 11h3"/>',
      all: '<rect x="4.5" y="1.5" width="9" height="6"/><rect x="4.5" y="10.5" width="9" height="6"/>',
      zin: '<circle cx="8" cy="8" r="5.5"/><path d="M12 12l4.5 4.5M5.5 8h5M8 5.5v5"/>',
      zout: '<circle cx="8" cy="8" r="5.5"/><path d="M12 12l4.5 4.5M5.5 8h5"/>',
      boxes: '<rect x="2.5" y="2.5" width="13" height="13" stroke-dasharray="2.5 2"/><rect x="6" y="6" width="6" height="6" fill="currentColor" stroke="none"/>',
      fs: '<path d="M2 7V2h5M11 2h5v5M16 11v5h-5M7 16H2v-5"/>', fsx: '<path d="M7 2v5H2M16 7h-5V2M11 16v-5h5M2 11h5v5"/>'
    };
    function ic(n) { return '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">' + IC[n] + "</svg>"; }
    function ib(attr, icon, label, pressed) { return '<button class="ib" ' + attr + ' title="' + label + '" aria-label="' + label + '"' + (pressed == null ? "" : ' aria-pressed="' + pressed + '"') + ">" + ic(icon) + "</button>"; }
    function step(d) {
      var ps = pagesOf(state.comp), i = ps.indexOf(state.page);
      var n = ps[Math.max(0, Math.min(ps.length - 1, (i < 0 ? 0 : i) + d))];
      if (n != null && n !== state.page) { state.sel = null; goPage(n, true); drawList(); }
    }
    document.addEventListener("keydown", function (e) {
      if (!$("#viewer")) return;
      var t = e.target && e.target.tagName;
      if (t === "INPUT" || t === "SELECT" || t === "TEXTAREA") return;
      if (e.key === "ArrowRight" || e.key === "PageDown" || e.key === "j") { step(1); e.preventDefault(); }
      if (e.key === "ArrowLeft" || e.key === "PageUp" || e.key === "k") { step(-1); e.preventDefault(); }
      if (e.key === "+" || e.key === "=") zoom(1);
      if (e.key === "-") zoom(-1);
      if (e.key === "Escape") closeReader();
      if (e.key === "Escape" && $(".pseudo-fs")) $(".pseudo-fs").classList.remove("pseudo-fs");
    });
    document.addEventListener("fullscreenchange", function () { var b = $("#fsb"); if (b) { b.innerHTML = ic(document.fullscreenElement ? "fsx" : "fs"); b.title = document.fullscreenElement ? "Exit full screen" : "Full screen"; } });
    function zoom(d) {
      var i = ZOOMS.indexOf(state.zoom); i = Math.max(0, Math.min(ZOOMS.length - 1, i + d));
      state.zoom = ZOOMS[i];
      var sw = $("#stagewrap"); if (sw) sw.style.setProperty("--z", state.zoom);
      var zl = $("#zl"); if (zl) zl.textContent = Math.round(state.zoom * 100) + "%";
    }
    function pick(key) {
      var c = R.comps.filter(function (x) { return x.key === key; })[0] || R.comps[0];
      state.comp = c; state.sel = null;
      tabs.forEach(function (b) { b.setAttribute("aria-selected", b.getAttribute("data-key") === c.key ? "true" : "false"); });
      var pages = pagesOf(c);
      state.page = pages.length ? pages[0] : null;
      if (c.findings.length && c.findings[0].p != null) state.page = c.findings[0].p;
      drawNote(); drawLinks(); drawWork();
      if (history.replaceState) history.replaceState(null, "", "#" + c.old + "-" + c.new + (c.key.split("__")[3] ? "-" + c.key.split("__")[3] : ""));
    }
    function pagesOf(c) {
      var s = {}; c.findings.forEach(function (f) { s[f.p] = 1; });
      return Object.keys(s).map(Number).sort(function (a, b) { return a - b; });
    }
    function drawNote() {
      var s = state.comp.summary;
      if (!s) { note.hidden = true; return; }
      note.hidden = false;
      note.innerHTML = '<div class="lbl">In plain words · written by Claude from the changed text, check it against the page</div>' +
        "<h3>" + esc(s.headline) + "</h3><p>" + esc(s.summary) + "</p>" + (s.why ? "<p><b>Why it may matter:</b> " + esc(s.why) + "</p>" : "") +
        (s.caveat ? '<p class="caveat">' + esc(s.caveat) + "</p>" : "");
    }
    function drawLinks() {
      var c = state.comp;
      links.innerHTML = (c.old_url ? '<a class="btn ghost" href="' + esc(c.old_url) + '" target="_blank" rel="noopener">Original ' + esc(c.ol || c.old) + " PDF</a>" : "") +
        (c.new_url ? '<a class="btn ghost" href="' + esc(c.new_url) + '" target="_blank" rel="noopener">Original ' + esc(c.nl || c.new) + " PDF</a>" : "") +
        (c.different ? '<span class="chip h">These two files differ a lot. They may not be the same document.</span>' : "");
    }
    function visible(f) {
      if (state.filter === "r") return f.k === "r" || f.k === "i";
      if (state.filter === "h") return f.k === "h" || f.k === "hi";
      if (state.filter === "big") return f.b >= 2;
      return true;
    }
    function drawWork() {
      var c = state.comp, pages = pagesOf(c);
      var nR = c.findings.filter(function (f) { return f.k === "r" || f.k === "i"; }).length;
      var nH = c.findings.length - nR;
      var nB = c.findings.filter(function (f) { return f.b >= 2; }).length;
      var kinds = {};
      c.findings.forEach(function (f) { kinds[f.p] = (kinds[f.p] || "") + (f.k === "h" || f.k === "hi" ? "h" : "r"); });
      var base = (R.img_base || "/img/jfk/") + encodeURIComponent(c.key) + "/";
      var thumbs = pages.map(function (p) {
        var im = c.img && c.img.p && c.img.p[String(p)], k = kinds[p] || "";
        var dot = k.indexOf("r") >= 0 && k.indexOf("h") >= 0 ? "rh" : k.indexOf("h") >= 0 ? "h" : "r";
        return '<button class="th" data-p="' + p + '" title="Page ' + (p + 1) + '">' + (im ? '<img loading="lazy" src="' + base + p + '.webp' + (im.length > 4 ? "?v=2" : "") + '" alt="">' : '<span class="ph"></span>') +
          '<span class="n"><i class="dot ' + dot + '"></i>' + (p + 1) + "</span></button>";
      }).join("");
      work.innerHTML =
        '<div class="viewer" id="viewer"><div class="vhead"><div class="vtools">' +
        '<div class="ig">' + ib('data-nav="-1"', "prev", "Previous page with changes") + '<span class="pgl" id="pgl"></span>' + ib('data-nav="1"', "next", "Next page with changes") + "</div>" +
        '<div class="ig">' + ib('data-mode="wipe"', "wipe", "Wipe between releases", state.mode === "wipe") + ib('data-mode="side"', "side", "Side by side", state.mode === "side") + "</div>" +
        '<div class="ig">' + ib('data-view="one"', "one", "One page at a time", state.view === "one") + ib('data-view="all"', "all", "Scroll through all changed pages", state.view === "all") + "</div>" +
        '<div class="ig">' + ib('data-z="-1"', "zout", "Smaller") + '<span class="zl" id="zl">' + Math.round(state.zoom * 100) + "%</span>" + ib('data-z="1"', "zin", "Larger") + "</div>" +
        '<div class="ig end">' + ib('id="bx"', "boxes", "Show boxes", state.boxes) + ib('id="fsb"', "fs", "Full screen") + "</div>" +
        '</div><div class="thumbs" id="thumbs">' + thumbs + '</div></div><div class="stagewrap" id="stagewrap"></div></div>' +
        '<div class="findings"><div class="fhead"><h2>What changed</h2><span>' + fmt(c.findings.length) + (c.findings.length === 1 ? " passage" : " passages") + '</span></div><div class="ffilter">' +
        btn("all", "All " + c.findings.length) + btn("big", "Major + notable " + nB) + btn("r", "Revealed " + nR) + (nH ? btn("h", "Hidden again " + nH) : "") +
        '</div><div class="flist" id="flist"></div></div>';
      function btn(k, t) { return '<button data-f="' + k + '" aria-pressed="' + (state.filter === k) + '">' + t + "</button>"; }
      $$(".th", work).forEach(function (b) { b.onclick = function () { state.sel = null; goPage(+b.getAttribute("data-p"), true); drawList(); }; });
      $$(".ffilter button", work).forEach(function (b) { b.onclick = function () { state.filter = b.getAttribute("data-f"); drawWork(); }; });
      $("#bx").onclick = function () { state.boxes = !state.boxes; this.setAttribute("aria-pressed", state.boxes); $$(".stage").forEach(function (st) { st.classList.toggle("noboxes", !state.boxes); }); };
      $$("[data-mode]", work).forEach(function (b) { b.onclick = function () { state.mode = b.getAttribute("data-mode"); try { localStorage.ovMode = state.mode; } catch (e) {} sync(); render(); }; });
      $$("[data-view]", work).forEach(function (b) { b.onclick = function () { state.view = b.getAttribute("data-view"); try { localStorage.ovView = state.view; } catch (e) {} sync(); render(); }; });
      $$("[data-nav]", work).forEach(function (b) { b.onclick = function () { step(+b.getAttribute("data-nav")); }; });
      $$("[data-z]", work).forEach(function (b) { b.onclick = function () { zoom(+b.getAttribute("data-z")); }; });
      $("#fsb").onclick = function () {
        var v = $("#viewer");
        if (document.fullscreenElement) document.exitFullscreen();
        else if (v.requestFullscreen) v.requestFullscreen(); else v.classList.toggle("pseudo-fs");
      };
      function sync() {
        $$("[data-mode]", work).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-mode") === state.mode); });
        $$("[data-view]", work).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-view") === state.view); });
      }
      drawList(); render();
    }
    function drawList() {
      var c = state.comp, fl = $("#flist");
      var items = c.findings.map(function (f, i) { return [f, i]; }).filter(function (x) { return visible(x[0]); });
      if (!items.length) { fl.innerHTML = '<div class="empty muted">Nothing in this group.</div>'; return; }
      fl.innerHTML = items.map(function (x) {
        var f = x[0], i = x[1], kc = f.k === "h" || f.k === "hi" ? "h" : "r";
        var tx = f.t ? esc(f.t) : (f.k === "hi" ? "A signature, stamp or picture area was covered in the newer release." : "A signature, stamp, handwriting or picture area became visible.");
        return '<button class="fitem' + (state.sel === i ? " on" : "") + '" data-i="' + i + '"><div class="top-l"><span class="chip ' + kc + '">' + KIND[f.k] + '</span><span class="chip b' + f.b + '">' + BAND[f.b] + '</span><span class="pg">Page ' + (f.p + 1) + "</span></div>" +
          '<div class="tx' + (f.t ? "" : " none") + '">' + tx + "</div>" + (f.c && f.c < 70 && f.t ? '<div class="why">Hard to read, the scan may be misread</div>' : "") + "</button>";
      }).join("");
      $$(".fitem", fl).forEach(function (b) {
        b.onclick = function () {
          var i = +b.getAttribute("data-i"), f = state.comp.findings[i];
          state.sel = i; $$(".fitem", fl).forEach(function (x) { x.classList.toggle("on", x === b); });
          if (state.page !== f.p || state.view === "all") goPage(f.p, false); else markSel();
          openReader(i);
          var st = $(".stage .box.on");
          if (st && window.innerWidth < 1000) $("#stagewrap").scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
          else if (st) st.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
        };
      });
    }
    function markSel() {
      $$(".stage .box").forEach(function (b) { b.classList.toggle("on", +b.getAttribute("data-i") === state.sel); });
    }
    function closeReader() { $$(".reader").forEach(function (x) { x.remove(); }); }
    function openReader(i, st) {
      closeReader();
      var f = state.comp.findings[i]; if (!f) return;
      st = st || $$('.stage .box[data-i="' + i + '"]').map(function (b) { return b.closest(".stage"); }).pop();
      if (!st) return;
      var bx = $('.box[data-i="' + i + '"]', st); if (!bx) return;
      var c = state.comp, hid = f.k === "h" || f.k === "hi";
      var txt = f.t ? esc(f.t) : (f.k === "hi" ? "A signature, stamp or picture area was covered in the newer release." : "A signature, stamp, handwriting or picture area became visible.");
      var where = hid ? "Readable in " + esc(c.ol || c.old) + ", covered in " + esc(c.nl || c.new) : "Covered in " + esc(c.ol || c.old) + ", readable in " + esc(c.nl || c.new);
      var d = document.createElement("div");
      d.className = "reader " + (hid ? "h" : "r");
      d.innerHTML = '<div class="rtop"><span class="chip ' + (hid ? "h" : "r") + '">' + KIND[f.k] + '</span><span class="chip b' + f.b + '">' + BAND[f.b] + '</span><span class="lbl plain muted">Page ' + (f.p + 1) + '</span><button class="ib rx" aria-label="Close" title="Close"><svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M2 2l10 10M12 2L2 12"/></svg></button></div>' +
        '<p class="rtext' + (f.t ? "" : " none") + '">' + txt + '</p><div class="rfoot"><span class="lbl plain muted">' + where + (f.c && f.c < 70 && f.t ? " · hard to read, may be misread" : "") + "</span>" +
        (f.t ? '<button class="rcopy lbl plain">Copy</button>' : "") + "</div>";
      st.appendChild(d);
      var top = bx.offsetTop + bx.offsetHeight + 8;
      if (top + 180 > st.clientHeight && bx.offsetTop > 200) top = Math.max(0, bx.offsetTop - d.offsetHeight - 8);
      d.style.top = top + "px";
      d.style.left = Math.max(8, Math.min(bx.offsetLeft, st.clientWidth - d.offsetWidth - 8)) + "px";
      $(".rx", d).onclick = function (e) { e.stopPropagation(); closeReader(); };
      d.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
      d.addEventListener("pointerup", function (e) { e.stopPropagation(); });
      var cp = $(".rcopy", d); if (cp) cp.onclick = function () { try { navigator.clipboard.writeText(f.t); cp.textContent = "Copied"; } catch (e) {} };
    }
    function hookStage(st) {
      var x0 = 0, y0 = 0, p0 = state.pos;
      st.addEventListener("pointerdown", function (e) { x0 = e.clientX; y0 = e.clientY; p0 = state.pos; });
      st.addEventListener("pointerup", function (e) {
        if (Math.abs(e.clientX - x0) > 6 || Math.abs(e.clientY - y0) > 6) return;
        var best = null, area = 1e12;
        $$(".box", st).forEach(function (b) {
          var r = b.getBoundingClientRect();
          if (e.clientX >= r.left - 4 && e.clientX <= r.right + 4 && e.clientY >= r.top - 4 && e.clientY <= r.bottom + 4 && r.width * r.height < area) { best = b; area = r.width * r.height; }
        });
        if (!best || !state.boxes) { closeReader(); return; }
        var i = +best.getAttribute("data-i"), sl = $(".slider", st);
        if (sl && +sl.value !== p0) { sl.value = p0; sl.oninput(); }
        state.sel = i; markSel();
        $$(".fitem").forEach(function (x) { var on = +x.getAttribute("data-i") === i; x.classList.toggle("on", on); if (on) { var fl = $("#flist"); if (fl) fl.scrollTop = x.offsetTop - fl.offsetTop - 40; } });
        openReader(i, st);
      });
    }
    function mark(p) {
      state.page = p;
      var ps = pagesOf(state.comp), i = ps.indexOf(p), l = $("#pgl");
      if (l) l.innerHTML = p == null ? "No pages" : "Page " + (p + 1) + ' <span class="muted">' + (i + 1) + "/" + ps.length + "</span>";
      $$(".th").forEach(function (b) {
        var on = +b.getAttribute("data-p") === p; b.setAttribute("aria-pressed", on);
        if (on) { var t = $("#thumbs"); if (t) t.scrollTo({ left: b.offsetLeft - t.clientWidth / 2 + b.clientWidth / 2, behavior: reduce ? "auto" : "smooth" }); }
      });
    }
    function goPage(p, scroll) {
      if (state.view === "all") {
        mark(p); markSel();
        var sec = $('.pgs[data-p="' + p + '"]');
        if (sec && scroll) sec.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      } else { state.page = p; render(); }
    }
    function showPage(p) { goPage(p, true); }
    function pageHTML(p) {
      var c = state.comp, im = c.img && c.img.p && c.img.p[String(p)];
      if (!im) return '<section class="pgs" data-p="' + p + '"><div class="noimg"><p class="lbl plain">Page ' + (p + 1) + ': image not ready yet</p><p class="muted" style="margin-top:8px">The list still shows every change. The original PDFs are linked below.</p></div></section>';
      var W = im[0], H = im[1], s = c.img.s, base = (R.img_base || "/img/jfk/") + encodeURIComponent(c.key) + "/" + p;
      var q = im.length > 4 ? "?v=2" : "";
      var aligned = im[2] !== 0 && !(im.length > 4 && im[4] < 0.6);
      var mode = aligned ? state.mode : "side";
      var boxes = c.findings.map(function (f, i) {
        if (f.p !== p || !f.bb || !visible(f)) return "";
        var pad = 4, x = f.bb[0] * s - pad, y = f.bb[1] * s - pad, w = f.bb[2] * s + 2 * pad, h = f.bb[3] * s + 2 * pad;
        return '<div class="box ' + f.k + '" data-i="' + i + '" style="left:' + (100 * x / W) + "%;top:" + (100 * y / H) + "%;width:" + (100 * w / W) + "%;height:" + (100 * h / H) + '%"></div>';
      }).join("");
      var cls = "stage" + (state.boxes ? "" : " noboxes"), ar = "aspect-ratio:" + W + "/" + H + ";--arw:" + W + ";--arh:" + H;
      var bx = '<div class="boxes">' + boxes + "</div>", lazy = state.view === "all" ? ' loading="lazy"' : "";
      var oldAlt = "Page " + (p + 1) + " in the " + esc(c.ol || c.old) + " release, lined up with the newer page", newAlt = "Page " + (p + 1) + " in the " + esc(c.nl || c.new) + " release";
      var head = '<div class="pgh"><span class="lbl plain">Page ' + (p + 1) + "</span>" + (aligned ? "" : '<span class="lbl plain muted">These two scans could not be lined up exactly, so they are shown side by side</span>') + "</div>";
      var html;
      if (mode === "side") {
        html = '<div class="pair" style="' + ar + '"><figure><figcaption class="lbl plain">' + esc(c.ol || c.old) + ' release</figcaption><div class="' + cls + '" style="' + ar + '"><img' + lazy + ' src="' + base + '-old.webp' + q + '" alt="' + oldAlt + '">' + (aligned ? bx : "") + "</div></figure>" +
          '<figure><figcaption class="lbl plain">' + esc(c.nl || c.new) + ' release</figcaption><div class="' + cls + '" style="' + ar + '"><img' + lazy + ' src="' + base + '.webp' + q + '" alt="' + newAlt + '">' + bx + "</div></figure></div>";
      } else {
        html = '<div class="' + cls + ' wipe-st" style="' + ar + '">' +
          '<img' + lazy + ' class="new" src="' + base + '.webp' + q + '" width="' + W + '" height="' + H + '" alt="' + newAlt + '">' +
          '<img' + lazy + ' class="old" src="' + base + '-old.webp' + q + '" width="' + W + '" height="' + H + '" alt="' + oldAlt + '">' + bx + '<div class="handle"></div>' +
          '<span class="side l lbl plain">' + esc(c.ol || c.old) + '</span><span class="side rr lbl plain">' + esc(c.nl || c.new) + '</span>' +
          '<input class="slider" type="range" min="0" max="100" value="' + state.pos + '" aria-label="Wipe between the ' + esc(c.ol || c.old) + " and " + esc(c.nl || c.new) + ' release"></div>';
      }
      return '<section class="pgs" data-p="' + p + '">' + head + html + "</section>";
    }
    function render() {
      var c = state.comp, sw = $("#stagewrap"), ps = pagesOf(c);
      if (io) { io.disconnect(); io = null; }
      if (state.page == null || ps.indexOf(state.page) < 0) state.page = ps.length ? ps[0] : null;
      sw.className = "stagewrap v-" + state.view + " mode-" + state.mode;
      sw.style.setProperty("--z", state.zoom);
      if (state.page == null) { sw.innerHTML = '<div class="noimg"><p class="lbl plain">No page-level changes to show</p></div>'; mark(null); return; }
      var list = state.view === "all" ? ps : [state.page];
      sw.innerHTML = list.map(pageHTML).join("") + '<p class="lbl plain muted vhint">' + (state.mode === "wipe" ? "Drag across a page to wipe between releases. " : "") + "Click a box to read its text. Green: revealed. Orange: hidden again. Arrow keys change page.</p>";
      $$(".wipe-st", sw).forEach(function (st) {
        var sl = $(".slider", st);
        var set = function (v) { state.pos = v; $(".old", st).style.clipPath = "inset(0 " + (100 - v) + "% 0 0)"; $(".handle", st).style.left = v + "%"; };
        sl.oninput = function () { set(+sl.value); };
        set(state.pos);
      });
      $$(".stage", sw).forEach(hookStage);
      mark(state.page); markSel();
      if (state.view === "all") {
        var first = true;
        io = new IntersectionObserver(function (es) {
          if (first) { first = false; return; }
          var best = null;
          es.forEach(function (e) { if (e.isIntersecting && (!best || e.boundingClientRect.top < best.boundingClientRect.top)) best = e; });
          if (best) mark(+best.target.getAttribute("data-p"));
        }, { root: document.fullscreenElement ? $("#viewer") : null, rootMargin: "-30% 0px -60% 0px" });
        $$(".pgs", sw).forEach(function (x) { io.observe(x); });
        var sec = $('.pgs[data-p="' + state.page + '"]', sw);
        if (sec && sec !== $(".pgs", sw)) setTimeout(function () { sec.scrollIntoView({ block: "start" }); }, 0);
      }
    }
    tabs.forEach(function (b) { b.onclick = function () { pick(b.getAttribute("data-key")); }; });
    var want = (location.hash || "").slice(1), start = R.topcomp;
    R.comps.forEach(function (c) { if (want && want.indexOf(c.old + "-" + c.new) === 0) start = c.key; });
    pick(start);
  }

  /* ---- browse ---- */
  var br = $("#browse");
  if (br) {
    fetch("/data/records.json").then(function (r) { return r.json(); }).then(function (D) {
      var rows = D.rows, q = $("#bq"), ag = $("#bag"), rel = $("#brel"), bd = $("#bband"), out = $("#btbody"), cnt = $("#bcount"), more = $("#bmore");
      var agencies = {}; var rels = {};
      rows.forEach(function (r) { if (r[2]) agencies[r[2]] = (agencies[r[2]] || 0) + 1; r[4].split(" ").forEach(function (x) { rels[x] = (rels[x] || 0) + 1; }); });
      Object.keys(agencies).sort(function (a, b) { return agencies[b] - agencies[a]; }).forEach(function (a) { ag.insertAdjacentHTML("beforeend", '<option value="' + esc(a) + '">' + esc(a) + " (" + agencies[a] + ")</option>"); });
      Object.keys(rels).sort().forEach(function (a) { rel.insertAdjacentHTML("beforeend", '<option value="' + esc(a) + '">' + esc(a.replace(">", " → ")) + " (" + rels[a] + ")</option>"); });
      var P = new URLSearchParams(location.search);
      if (P.get("q")) q.value = P.get("q"); if (P.get("agency")) ag.value = P.get("agency"); if (P.get("rel")) rel.value = P.get("rel"); if (P.get("band")) bd.value = P.get("band");
      var shown = 50, list = [];
      function apply() {
        var t = q.value.trim().toLowerCase(), a = ag.value, re = rel.value, b = +bd.value || 0;
        list = rows.filter(function (r) {
          return (!a || r[2] === a) && (!re || (" " + r[4] + " ").indexOf(" " + re + " ") >= 0) && r[5] >= b &&
            (!t || (r[0] + " " + r[1] + " " + r[2] + " " + r[8]).toLowerCase().indexOf(t) >= 0);
        });
        shown = 50; draw();
        var u = new URLSearchParams(); if (t) u.set("q", q.value.trim()); if (a) u.set("agency", a); if (re) u.set("rel", re); if (b) u.set("band", b);
        history.replaceState(null, "", "?" + u.toString());
      }
      function draw() {
        cnt.textContent = fmt(list.length) + " records";
        out.innerHTML = list.slice(0, shown).map(function (r) {
          var kc = r[9] === "h" || r[9] === "hi" ? "h" : "r";
          return '<tr class="go" data-href="/r/' + r[0] + '/"><td><a href="/r/' + r[0] + '/" class="t-title">' + esc(r[1] || r[0]) + '</a><div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">' + r[0] + "</div></td>" +
            '<td class="hide-s">' + esc(r[2]) + '</td><td class="hide-xs mono" style="font-size:13px">' + esc(r[3]) + '</td><td class="hide-s mono" style="font-size:13px">' + esc(r[4].replace(/>/g, "→").split(" ").join(", ")) + "</td>" +
            '<td><span class="chip b' + r[5] + '">' + BAND[r[5]] + '</span></td><td class="hide-xs"><span class="q ' + kc + '">' + esc(r[8]) + "</span></td></tr>";
        }).join("");
        more.hidden = shown >= list.length;
      }
      [q, ag, rel, bd].forEach(function (el) { el.addEventListener(el === q ? "input" : "change", apply); });
      more.onclick = function () { shown += 100; draw(); };
      apply();
    });
  }

  /* ---- search ---- */
  var se = $("#search");
  if (se) {
    var input = $("#sq"), res = $("#sres"), recs = null, cache = {};
    var STOP = " the and for was that with this from have are not but his her has had were which will been they their there would who what when into its than then them about also";
    function toks(s) { return (s.toLowerCase().match(/[a-z0-9]+/g) || []).filter(function (t) { return t.length >= 3 && STOP.indexOf(" " + t + " ") < 0 && STOP.slice(-t.length - 1) !== " " + t; }); }
    function shard(t) { var k = t.slice(0, 2); if (cache[k]) return Promise.resolve(cache[k]); return fetch("/data/s/" + k + ".json").then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; }).then(function (j) { cache[k] = j; return j; }); }
    function run() {
      var qs = input.value.trim(), ts = toks(qs);
      history.replaceState(null, "", qs ? "?q=" + encodeURIComponent(qs) : location.pathname);
      if (!ts.length) { if (ft) ft.innerHTML = ""; res.innerHTML = '<div class="empty muted">Type a name, place, agency or record number (at least 3 letters).</div>'; return; }
      var rifq = qs.match(/\d{3}-\d{5}-\d{5}/);
      Promise.all([recs || Promise.all([fetch("/data/records.json").then(function (r) { return r.json(); }), fetch("/data/xrows.json").then(function (r) { return r.ok ? r.json() : { rows: [] }; }).catch(function () { return { rows: [] }; }), fetch("/data/pages.json").then(function (r) { return r.ok ? r.json() : []; }).catch(function () { return []; })]).then(function (a) { recs = { rows: a[0].rows.concat(a[1].rows), pages: a[2] }; return recs; })].concat(ts.map(shard))).then(function (all) {
        var D = all[0], sh = all.slice(1), sets = ts.map(function (t, i) {
          var j = sh[i], hit = {}, exact = j[t];
          if (exact) exact.forEach(function (x) { hit[x] = 2; });
          Object.keys(j).forEach(function (k) { if (k !== t && k.indexOf(t) === 0) j[k].forEach(function (x) { if (!hit[x]) hit[x] = 1; }); });
          return hit;
        });
        var ids = Object.keys(sets[0]).filter(function (id) { return sets.every(function (s) { return s[id]; }); }).map(Number);
        ids.sort(function (a, b) { var sa = 0, sb = 0; sets.forEach(function (s) { sa += s[a]; sb += s[b]; }); return sb - sa || a - b; });
        var rows = ids.map(function (i) { return D.rows[i]; });
        if (rifq) rows = D.rows.filter(function (r) { return r[0] === rifq[0]; }).concat(rows.filter(function (r) { return r[0] !== rifq[0]; }));
        var onSite = {}; D.rows.forEach(function (r) { if (!r[11]) onSite[r[0]] = r; });
        ftRun(qs, ts, onSite);
        var pg = (D.pages || []).filter(function (p) { var w = (p[0] + " " + p[3]).toLowerCase().match(/[a-z0-9]+/g) || []; return ts.every(function (t) { return w.some(function (x) { return x.indexOf(t) === 0; }); }); }).map(function (p) { var w = p[0].toLowerCase().match(/[a-z0-9]+/g) || []; return [ts.every(function (t) { return w.some(function (x) { return x.indexOf(t) === 0; }); }) ? 0 : 1, p]; }).sort(function (a, b) { return a[0] - b[0]; }).map(function (x) { return x[1]; }).slice(0, 8);
        var pgh = pg.length ? '<div class="spages"><span class="lbl">Pages</span>' + pg.map(function (p) { return '<a href="' + p[1] + '"><b>' + esc(p[0]) + '</b><span>' + esc(p[2]) + (p[3] ? " · " + esc(p[3]) : "") + "</span></a>"; }).join("") + "</div>" : "";
        if (!rows.length) { res.innerHTML = pgh + '<div class="empty">No changed passages or record details match <b>' + esc(qs) + '</b>. Search covers record titles, record details and the passages that changed between releases, not every word of every page yet.</div>'; return; }
        var lim = 100;
        function draw() {
          res.innerHTML = pgh + '<div class="sect-h"><span class="lbl">' + fmt(rows.length) + " records" + (rows.length > lim ? ", showing " + lim : "") + "</span></div><table class=\"tbl\"><tbody>" + rows.slice(0, lim).map(function (r) {
            var kc = r[9] === "h" || r[9] === "hi" ? "h" : "r";
            var u = r[11] || "/r/" + r[0] + "/";
            return '<tr class="go" data-href="' + u + '"><td><a class="t-title" href="' + u + '">' + esc(r[1] || r[0]) + '</a><div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">' + r[0] + " · " + esc(r[10] || r[2]) + " · " + esc(r[4].replace(/>/g, "→").split(" ").join(", ")) + '</div></td><td><span class="chip b' + r[5] + '">' + BAND[r[5]] + '</span></td><td class="hide-xs"><span class="q ' + kc + '">' + esc(r[8]) + "</span></td></tr>";
          }).join("") + "</tbody></table>" + (rows.length > lim ? '<div class="pager"><button class="btn ghost" id="smore">Show more</button></div>' : "");
          var sm = $("#smore"); if (sm) sm.onclick = function () { lim += 200; draw(); };
        }
        draw();
      });
    }
    /* full text of every page (newest version of each record), from /ft/ */
    var ft = $("#sft"), ftc = {}, ftRecs = null, ftSeq = 0;
    function ftGet(u) { if (ftc[u]) return ftc[u]; ftc[u] = fetch(u).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); return ftc[u]; }
    function ftRun(qs, ts, onSite) {
      if (!ft) return;
      var seq = ++ftSeq;
      if (!ts.length) { ft.innerHTML = ""; return; }
      ft.innerHTML = '<div class="muted" style="padding:16px 0">Searching the full text of every page…</div>';
      Promise.all([ftRecs || ftGet("/ft/recs.json")].concat(ts.map(function (t) { return ftGet("/ft/" + t.slice(0, 2) + ".json"); }))).then(function (a) {
        if (seq !== ftSeq) return;
        if (!a[0]) { ft.innerHTML = ""; return; }
        ftRecs = a[0];
        var sets = ts.map(function (t, i) {
          var j = a[i + 1] || {}, hit = {};
          if (j[t]) j[t].forEach(function (x) { hit[x] = 2; });
          if (t.length >= 4) Object.keys(j).filter(function (k) { return k !== t && k.indexOf(t) === 0 && /^[a-z]{0,2}$|^(s|es|ed|ing|ian|ians)$/.test(k.slice(t.length)); }).forEach(function (k) { j[k].forEach(function (x) { if (!hit[x]) hit[x] = 1; }); });
          return hit;
        });
        var ids = Object.keys(sets[0]).filter(function (id) { return sets.every(function (s) { return s[id]; }); }).map(Number);
        var sc = function (i) { var v = 0; sets.forEach(function (s) { v += s[i]; }); return v; };
        ids.sort(function (x, y) { return sc(y) - sc(x) || (onSite[ftRecs[y][0]] ? 1 : 0) - (onSite[ftRecs[x][0]] ? 1 : 0) || x - y; });
        if (!ids.length) { ft.innerHTML = '<div class="sect-h"><span class="lbl">Full text</span></div><div class="empty">No page in the newest version of any record mentions <b>' + esc(qs) + "</b>.</div>"; return; }
        var lim = 50;
        function line(text, t0) {
          var lo = text.toLowerCase(), i = -1;
          ts.some(function (t) { i = lo.search(new RegExp("\\b" + t)); return i >= 0; });
          if (i < 0) return "";
          var s = Math.max(0, i - 90), e = Math.min(text.length, i + 140);
          var out = (s ? "…" : "") + text.slice(s, e).replace(/\s+/g, " ") + (e < text.length ? "…" : "");
          var h = esc(out); ts.forEach(function (t) { h = h.replace(new RegExp("\\b(" + t + "[a-z]*)", "gi"), "<mark>$1</mark>"); });
          return h;
        }
        function draw() {
          ft.innerHTML = '<div class="sect-h"><span class="lbl">Full text · ' + fmt(ids.length) + " record" + (ids.length === 1 ? "" : "s") + " mention " + esc(qs) + '</span></div><p class="muted" style="margin:-6px 0 14px;font-size:14px">Every page of the newest version of each record, read by text recognition. Spelling in old scans can be off.</p><div class="ilist">' +
            ids.slice(0, lim).map(function (i) {
              var r = ftRecs[i], ours = onSite[r[0]], u = ours ? "/r/" + r[0] + "/" : r[3];
              return '<a href="' + u + '"' + (ours ? "" : ' rel="noopener"') + ' data-ft="' + r[0] + '"><span class="tt">' + esc(ours ? (ours[1] || r[0]) : r[0]) + '</span><span class="bd"><span class="chip">' + (ours ? "Changed between releases" : "National Archives PDF") + '</span></span><span class="mm">' + r[0] + " · " + r[1] + " release · " + r[2] + " pages</span><span class=\"qq\"></span></a>";
            }).join("") + "</div>" + (ids.length > lim ? '<div class="pager"><button class="btn ghost" id="ftmore">Show more</button></div>' : "");
          var m = $("#ftmore"); if (m) m.onclick = function () { lim += 100; draw(); };
          [].slice.call(ft.querySelectorAll("[data-ft]")).slice(0, 12).forEach(function (el) {
            ftGet("/ft/text/" + el.dataset.ft + ".json").then(function (j) {
              if (!j || seq !== ftSeq) return;
              for (var p = 0; p < j.pages.length; p++) { var h = line(j.pages[p]); if (h) { el.querySelector(".qq").innerHTML = '<span class="mono muted" translate="no" style="font-size:12px">Page ' + (p + 1) + "</span> " + h; break; } }
            });
          });
        }
        draw();
      });
    }
    var tmr; input.addEventListener("input", function () { clearTimeout(tmr); tmr = setTimeout(run, 250); });
    var q0 = new URLSearchParams(location.search).get("q"); if (q0) input.value = q0;
    run();
  }
})();

/* hub tabs, pill filters, record filter rail */
document.querySelectorAll('[data-tabs]').forEach(function(g){var bs=g.querySelectorAll('[role=tab]');function pick(b,push){bs.forEach(function(x){x.setAttribute('aria-selected',x===b);var p=document.getElementById(x.getAttribute('aria-controls'));if(p)p.hidden=x!==b;});if(push)history.replaceState(null,'','#'+b.getAttribute('aria-controls'));}bs.forEach(function(b){b.addEventListener('click',function(){pick(b,true);});if(location.hash==='#'+b.getAttribute('aria-controls'))pick(b,false);});});
document.querySelectorAll('[data-filter]').forEach(function(g){var bs=g.querySelectorAll('.pill');bs.forEach(function(b){b.addEventListener('click',function(){bs.forEach(function(x){x.classList.toggle('on',x===b)});var y=b.dataset.y;document.querySelectorAll('[data-y]').forEach(function(el){if(el.classList.contains('pill'))return;el.hidden=!!y&&el.dataset.y!==y;});});});});

(function(){var X=document.getElementById('cdata');if(!X)return;var M=X.dataset.mode,D=JSON.parse(X.textContent),L=document.getElementById('clist'),C=document.getElementById('ccount'),P=document.getElementById('cmore'),n=20;
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
var KN={names:'People',code:'Code names',places:'Places',numbers:'Numbers',other:'Other'},BN={3:'Major',2:'Notable'};
function sel(nm){return [].map.call(document.querySelectorAll('input[name='+nm+']:checked'),function(i){return i.value})}
function draw(){var b=sel('b'),y=sel('y'),k=sel('k'),a=sel('a'),q=document.getElementById('cq').value.toUpperCase();
var R=D.filter(function(d){return(!b.length||b.indexOf(String(d.b))>=0)&&(!y.length||d.y.some(function(v){return y.indexOf(v)>=0}))&&(!k.length||d.k.some(function(v){return k.indexOf(v)>=0}))&&(!a.length||a.indexOf(d.a)>=0)&&(!q||(d.t+' '+d.q.join(' ')).toUpperCase().indexOf(q)>=0)});
C.textContent=R.length.toLocaleString()+' records';
L.innerHTML=R.slice(0,n).map(function(d){return '<div class="grp"><div class="gh"><a href="'+d.u+'">'+esc(d.t)+'</a><span class="chip b'+d.b+'">'+BN[d.b]+'</span></div><div class="gm">'+d.id+' · '+esc(d.a)+' · '+d.y.join(', ')+' · '+d.n+' passage'+(d.n>1?'s':'')+' · '+d.k.map(function(x){return KN[x]}).join(', ')+'</div><ul>'+d.q.map(function(t){return '<li><span class="q '+M+'">'+esc(t)+'</span></li>'}).join('')+'</ul></div>'}).join('');
P.hidden=R.length<=n;}
document.querySelectorAll('.rail input').forEach(function(i){i.addEventListener('input',function(){n=20;draw()})});P.addEventListener('click',function(){n+=20;draw()});draw();})();

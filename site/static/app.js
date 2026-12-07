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
    var state = { comp: null, page: null, filter: "all", sel: null, pos: 50, boxes: true, mode: "wipe", fit: "page" };
    try { state.mode = localStorage.ovMode || "wipe"; state.fit = localStorage.ovFit || "page"; } catch (e) {}
    function step(d) {
      var ps = pagesOf(state.comp), i = ps.indexOf(state.page);
      var n = ps[Math.max(0, Math.min(ps.length - 1, (i < 0 ? 0 : i) + d))];
      if (n != null && n !== state.page) { state.sel = null; showPage(n); drawList(); }
    }
    document.addEventListener("keydown", function (e) {
      if (!document.fullscreenElement && !$(".pseudo-fs")) return;
      if (e.key === "ArrowRight" || e.key === "PageDown") { step(1); e.preventDefault(); }
      if (e.key === "ArrowLeft" || e.key === "PageUp") { step(-1); e.preventDefault(); }
      if (e.key === "Escape" && $(".pseudo-fs")) $(".pseudo-fs").classList.remove("pseudo-fs");
    });
    document.addEventListener("fullscreenchange", function () { var b = $("#fsb"); if (b) b.textContent = document.fullscreenElement ? "Exit full screen ✕" : "Full screen ⤢"; });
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
      links.innerHTML = (c.old_url ? '<a class="btn ghost" href="' + esc(c.old_url) + '" target="_blank" rel="noopener">Original ' + esc(c.old) + " PDF</a>" : "") +
        (c.new_url ? '<a class="btn ghost" href="' + esc(c.new_url) + '" target="_blank" rel="noopener">Original ' + esc(c.new) + " PDF</a>" : "") +
        (c.different ? '<span class="chip h">These two files differ a lot. They may not be the same document.</span>' : "");
    }
    function visible(f) {
      if (state.filter === "r") return f.k === "r" || f.k === "i";
      if (state.filter === "h") return f.k === "h" || f.k === "hi";
      if (state.filter === "big") return f.b >= 2;
      return true;
    }
    function drawWork() {
      var c = state.comp, pages = pagesOf(c), img = c.img && c.img.p ? c.img : null;
      var nR = c.findings.filter(function (f) { return f.k === "r" || f.k === "i"; }).length;
      var nH = c.findings.length - nR;
      var nB = c.findings.filter(function (f) { return f.b >= 2; }).length;
      work.innerHTML =
        '<div class="viewer" id="viewer"><div class="vbar"><span class="lbl">Pages with changes</span><div class="pages">' +
        pages.map(function (p) { return '<button data-p="' + p + '">' + (p + 1) + "</button>"; }).join("") +
        '</div></div><div class="vtools"><div class="seg"><button data-nav="-1" aria-label="Previous page with changes">◀</button><button data-nav="1" aria-label="Next page with changes">▶</button></div>' +
        '<div class="seg">' + seg("mode", "wipe", "Wipe") + seg("mode", "side", "Side by side") + '</div>' +
        '<div class="seg">' + seg("fit", "page", "Whole page") + seg("fit", "width", "Full width") + '</div>' +
        '<label class="bxl"><input type="checkbox" id="bx"' + (state.boxes ? " checked" : "") + '> Boxes</label>' +
        '<button class="fsb" id="fsb">Full screen ⤢</button></div><div class="stagewrap" id="stagewrap"></div></div>' +
        '<div class="findings"><div class="ffilter">' +
        btn("all", "All " + c.findings.length) + btn("big", "Major + notable " + nB) + btn("r", "Revealed " + nR) + (nH ? btn("h", "Hidden again " + nH) : "") +
        '</div><div class="flist" id="flist"></div></div>';
      function seg(k, v, t) { return '<button data-' + k + '="' + v + '" aria-pressed="' + (state[k] === v) + '">' + t + "</button>"; }
      function btn(k, t) { return '<button data-f="' + k + '" aria-pressed="' + (state.filter === k) + '">' + t + "</button>"; }
      $$(".vbar .pages button", work).forEach(function (b) { b.onclick = function () { state.sel = null; showPage(+b.getAttribute("data-p")); drawList(); }; });
      $$(".ffilter button", work).forEach(function (b) { b.onclick = function () { state.filter = b.getAttribute("data-f"); drawWork(); }; });
      $("#bx").onchange = function () { state.boxes = this.checked; $$(".stage").forEach(function (st) { st.classList.toggle("noboxes", !state.boxes); }); };
      $$("[data-mode]", work).forEach(function (b) { b.onclick = function () { state.mode = b.getAttribute("data-mode"); try { localStorage.ovMode = state.mode; } catch (e) {} syncSeg(); showPage(state.page); }; });
      $$("[data-fit]", work).forEach(function (b) { b.onclick = function () { state.fit = b.getAttribute("data-fit"); try { localStorage.ovFit = state.fit; } catch (e) {} syncSeg(); showPage(state.page); }; });
      $$("[data-nav]", work).forEach(function (b) { b.onclick = function () { step(+b.getAttribute("data-nav")); }; });
      $("#fsb").onclick = function () {
        var v = $("#viewer");
        if (document.fullscreenElement) document.exitFullscreen();
        else if (v.requestFullscreen) v.requestFullscreen(); else v.classList.toggle("pseudo-fs");
      };
      function syncSeg() {
        $$("[data-mode]", work).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-mode") === state.mode); });
        $$("[data-fit]", work).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-fit") === state.fit); });
      }
      drawList(); showPage(state.page);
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
          if (state.page !== f.p) showPage(f.p); else markSel();
          var st = $(".stage .box.on");
          if (st && window.innerWidth < 1000) $("#stagewrap").scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
          else if (st) st.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
        };
      });
    }
    function markSel() {
      $$(".stage .box").forEach(function (b) { b.classList.toggle("on", +b.getAttribute("data-i") === state.sel); });
    }
    function showPage(p) {
      state.page = p;
      $$(".vbar .pages button").forEach(function (b) { b.setAttribute("aria-pressed", +b.getAttribute("data-p") === p ? "true" : "false"); });
      var c = state.comp, sw = $("#stagewrap"), im = c.img && c.img.p && c.img.p[String(p)];
      if (p == null || !im) {
        sw.innerHTML = '<div class="noimg"><p class="lbl plain">Page image not ready yet</p><p class="muted" style="margin-top:8px">The list on the right still shows every change. Open the original PDFs below to see the page.</p></div>';
        return;
      }
      var W = im[0], H = im[1], s = c.img.s, base = "/img/jfk/" + encodeURIComponent(c.key) + "/" + p;
      var boxes = c.findings.map(function (f, i) {
        if (f.p !== p || !f.bb || !visible(f)) return "";
        var pad = 4, x = f.bb[0] * s - pad, y = f.bb[1] * s - pad, w = f.bb[2] * s + 2 * pad, h = f.bb[3] * s + 2 * pad;
        return '<div class="box ' + f.k + '" data-i="' + i + '" style="left:' + (100 * x / W) + "%;top:" + (100 * y / H) + "%;width:" + (100 * w / W) + "%;height:" + (100 * h / H) + '%"></div>';
      }).join("");
      var cls = "stage" + (state.boxes ? "" : " noboxes"), ar = "aspect-ratio:" + W + "/" + H + ";--arw:" + W + ";--arh:" + H;
      var bx = '<div class="boxes">' + boxes + "</div>";
      var oldAlt = "Page " + (p + 1) + " in the " + esc(c.old) + " release, lined up with the newer page", newAlt = "Page " + (p + 1) + " in the " + esc(c.new) + " release";
      var html;
      if (state.mode === "side") {
        html = '<div class="pair"><figure><figcaption class="lbl plain">' + esc(c.old) + ' release</figcaption><div class="' + cls + '" style="' + ar + '"><img src="' + base + '-old.webp" alt="' + oldAlt + '">' + bx + "</div></figure>" +
          '<figure><figcaption class="lbl plain">' + esc(c.new) + ' release</figcaption><div class="' + cls + '" style="' + ar + '"><img src="' + base + '.webp" alt="' + newAlt + '">' + bx + "</div></figure></div>";
      } else {
        html = '<div class="' + cls + '" style="' + ar + '">' +
          '<img class="new" src="' + base + '.webp" width="' + W + '" height="' + H + '" alt="' + newAlt + '">' +
          '<img class="old" src="' + base + '-old.webp" width="' + W + '" height="' + H + '" alt="' + oldAlt + '">' + bx + '<div class="handle"></div>' +
          '<span class="side l lbl plain">◀ ' + esc(c.old) + ' release</span><span class="side rr lbl plain">' + esc(c.new) + ' release ▶</span>' +
          '<input class="slider" type="range" min="0" max="100" value="' + state.pos + '" aria-label="Wipe between the ' + esc(c.old) + " and " + esc(c.new) + ' release"></div>';
      }
      sw.className = "stagewrap fit-" + state.fit + " mode-" + state.mode;
      sw.innerHTML = html + '<p class="lbl plain muted vhint">Page ' + (p + 1) + " · " + (state.mode === "wipe" ? "Drag across the page to wipe between releases. " : "") + "Green: revealed. Coral: hidden again.</p>";
      var st = $(".stage", sw), sl = $(".slider", st);
      if (sl) {
        var set = function (v) { state.pos = v; $(".old", st).style.clipPath = "inset(0 " + (100 - v) + "% 0 0)"; $(".handle", st).style.left = v + "%"; };
        sl.oninput = function () { set(+sl.value); };
        set(state.pos);
      }
      markSel();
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
          return '<tr class="go" data-href="/r/' + r[0] + '/"><td><a href="/r/' + r[0] + '/" class="t-title">' + esc(r[1] || r[0]) + '</a><div class="mono muted" style="font-size:12px;margin-top:4px">' + r[0] + "</div></td>" +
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
      if (!ts.length) { res.innerHTML = '<div class="empty muted">Type a name, place, agency or record number (at least 3 letters).</div>'; return; }
      var rifq = qs.match(/\d{3}-\d{5}-\d{5}/);
      Promise.all([recs || fetch("/data/records.json").then(function (r) { return r.json(); }).then(function (j) { recs = j; return j; })].concat(ts.map(shard))).then(function (all) {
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
        if (!rows.length) { res.innerHTML = '<div class="empty">No records with changes match <b>' + esc(qs) + '</b>. Try fewer or shorter words.</div>'; return; }
        res.innerHTML = '<div class="sect-h"><span class="lbl">' + fmt(rows.length) + " records</span></div><table class=\"tbl\"><tbody>" + rows.slice(0, 200).map(function (r) {
          var kc = r[9] === "h" || r[9] === "hi" ? "h" : "r";
          return '<tr class="go" data-href="/r/' + r[0] + '/"><td><a class="t-title" href="/r/' + r[0] + '/">' + esc(r[1] || r[0]) + '</a><div class="mono muted" style="font-size:12px;margin-top:4px">' + r[0] + " · " + esc(r[2]) + " · " + esc(r[4].replace(/>/g, "→").split(" ").join(", ")) + '</div></td><td><span class="chip b' + r[5] + '">' + BAND[r[5]] + '</span></td><td class="hide-xs"><span class="q ' + kc + '">' + esc(r[8]) + "</span></td></tr>";
        }).join("") + "</tbody></table>";
      });
    }
    var tmr; input.addEventListener("input", function () { clearTimeout(tmr); tmr = setTimeout(run, 250); });
    var q0 = new URLSearchParams(location.search).get("q"); if (q0) input.value = q0;
    run();
  }
})();

/* Archive map viewer: plain JS, no network. Reads window.GRAPH (written by the build). */
(function () {
  "use strict";
  var G = window.GRAPH || { nodes: [], edges: [], methods: {} };
  var $ = function (id) { return document.getElementById(id); };
  var UNKNOWN = "unknown";
  var show = function (v) { return (v === null || v === undefined || v === "") ? null : String(v); };

  var nodes = G.nodes || [];
  var edges = G.edges || [];
  var byId = {};
  nodes.forEach(function (n) { byId[n.id] = n; });
  var methods = Object.keys(G.methods || {});
  var state = { method: methods[0] || null, sel: null, path: [], pos: {}, edge: null, from: null, to: null, t: 0, playing: null };

  function methodLabel(m) {
    if (!m) return UNKNOWN;
    var lab = { dinov3: "DINOv3", siglip2: "SigLIP 2" }[m];
    if (lab) return lab;
    var mm = /^mix_(.*)$/.exec(m);
    return mm ? "mix " + mm[1] : m;
  }

  // ---------- layout ----------
  var noLayout = [];
  function target(n) {
    var L = n.layouts && state.method && n.layouts[state.method];
    if (L && L.length === 2 && isFinite(L[0]) && isFinite(L[1])) return { x: +L[0], y: +L[1] };
    if (noLayout.indexOf(n.id) < 0) noLayout.push(n.id);
    var i = nodes.indexOf(n), k = Math.max(nodes.length, 1);
    return { x: 0.5 + 0.42 * Math.cos(2 * Math.PI * i / k), y: 0.5 + 0.42 * Math.sin(2 * Math.PI * i / k) };
  }
  function box() {
    var r = $("map").getBoundingClientRect();
    var pad = 56;
    return { x0: pad, y0: pad, w: Math.max(r.width - 2 * pad, 1), h: Math.max(r.height - 2 * pad - 40, 1) };
  }
  function thumbBase() {
    // thumbnails shrink as the archive grows, so a few dozen works do not bury each other
    var r = $("map").getBoundingClientRect();
    return Math.round(Math.max(30, Math.min(96, 0.4 * Math.sqrt(r.width * r.height / Math.max(nodes.length, 1)))));
  }
  function thumbSize(n) {
    var B = thumbBase(), w = n.width, h = n.height;
    if (!w || !h) return { w: B, h: B };
    return w >= h ? { w: B, h: Math.max(12, Math.round(B * h / w)) } : { w: Math.max(12, Math.round(B * w / h)), h: B };
  }
  // Display-only relaxation: start from the projected positions and push overlapping thumbnails apart.
  // Deterministic (fixed node order, bounded iterations, no randomness). Links are untouched: they were
  // computed in each encoder's own space, never from these positions.
  function relaxed(raw) {
    var bx = box(), G = 4, P = nodes.map(function (n, i) {
      var s = thumbSize(n), q = raw[n.id];
      return { x: bx.x0 + q.x * bx.w, y: bx.y0 + q.y * bx.h, hw: s.w / 2 + G / 2, hh: s.h / 2 + G / 2 };
    });
    var r = $("map").getBoundingClientRect();
    var minX = 8, maxX = r.width - 8, minY = 8, maxY = r.height - 48;
    for (var it = 0; it < 400; it++) {
      var moved = false;
      for (var i = 0; i < P.length; i++) {
        for (var j = i + 1; j < P.length; j++) {
          var a = P[i], b = P[j];
          var dx = b.x - a.x, dy = b.y - a.y;
          var ox = a.hw + b.hw - Math.abs(dx), oy = a.hh + b.hh - Math.abs(dy);
          if (ox <= 0 || oy <= 0) continue;
          moved = true;
          if (ox < oy) {
            var sx = (dx > 0 || (dx === 0 && i < j)) ? 1 : -1;
            a.x -= sx * ox / 2; b.x += sx * ox / 2;
          } else {
            var sy = (dy > 0 || (dy === 0 && i < j)) ? 1 : -1;
            a.y -= sy * oy / 2; b.y += sy * oy / 2;
          }
        }
      }
      P.forEach(function (p) {
        p.x = Math.min(maxX - p.hw, Math.max(minX + p.hw, p.x));
        p.y = Math.min(maxY - p.hh, Math.max(minY + p.hh, p.y));
      });
      if (!moved) break;
    }
    var out = {};
    nodes.forEach(function (n, i) { out[n.id] = { x: (P[i].x - bx.x0) / bx.w, y: (P[i].y - bx.y0) / bx.h }; });
    return out;
  }
  function targets() {
    var raw = {};
    nodes.forEach(function (n) { raw[n.id] = target(n); });
    return relaxed(raw);
  }

  // ---------- map ----------
  var nodeEls = {};
  function buildNodes() {
    var host = $("nodes");
    host.textContent = "";
    nodes.forEach(function (n) {
      var b = document.createElement("button");
      b.className = "node";
      b.type = "button";
      b.dataset.id = n.id;
      var s = thumbSize(n);
      b.style.width = s.w + "px"; b.style.height = s.h + "px";
      if (n.src) {
        var im = document.createElement("img");
        im.src = n.src; im.alt = show(n.title) || UNKNOWN; im.loading = "eager";
        b.appendChild(im);
      } else {
        var m = document.createElement("span"); m.className = "missing"; m.textContent = "no image"; b.appendChild(m);
      }
      var tip = document.createElement("span"); tip.className = "tip"; tip.textContent = show(n.title) || UNKNOWN;
      b.appendChild(tip);
      b.addEventListener("click", function () { onNodeClick(n.id); });
      host.appendChild(b);
      nodeEls[n.id] = b;
    });
  }
  function visibleEdges() {
    var out = [];
    edges.forEach(function (e, i) {
      if (e.source === "curator" || (e.source === "model" && e.method === state.method)) out.push(i);
    });
    return out;
  }
  function draw() {
    var bx = box();
    var px = function (p) { return { x: bx.x0 + p.x * bx.w, y: bx.y0 + p.y * bx.h }; };
    var mapW = $("map").getBoundingClientRect().width;
    nodes.forEach(function (n) {
      var p = px(state.pos[n.id]);
      var el = nodeEls[n.id];
      el.style.left = p.x + "px"; el.style.top = p.y + "px";
      el.classList.toggle("tip-r", p.x > mapW - 140); el.classList.toggle("tip-l", p.x < 140);
    });
    var svg = $("edges");
    var ns = "http://www.w3.org/2000/svg";
    svg.textContent = "";
    var scores = visibleEdges().map(function (i) { return edges[i].score; }).filter(function (s) { return typeof s === "number"; });
    var lo = Math.min.apply(null, scores.concat([0])), hi = Math.max.apply(null, scores.concat([1]));
    visibleEdges().forEach(function (i) {
      var e = edges[i];
      var a = px(state.pos[e.a]), b = px(state.pos[e.b]);
      var l = document.createElementNS(ns, "line");
      l.setAttribute("x1", a.x); l.setAttribute("y1", a.y); l.setAttribute("x2", b.x); l.setAttribute("y2", b.y);
      l.setAttribute("class", e.source + (prepared(e) ? " prepared" : "") + ((state.sel && (e.a === state.sel || e.b === state.sel)) ? " lit" : ""));
      l.dataset.edge = i;
      if (e.source === "model") {
        var s = typeof e.score === "number" && hi > lo ? (e.score - lo) / (hi - lo) : 0.5;
        l.style.opacity = (0.28 + 0.5 * s).toFixed(2);
      } else { l.style.opacity = "0.9"; }
      svg.appendChild(l);
    });
    svg.classList.toggle("has-sel", !!state.sel);
    $("map").classList.toggle("has-sel", !!state.sel);
  }
  var anim = null;
  function animateTo() {
    var start = {}, goal = {}, t0 = performance.now(), D = 750;
    var T = targets();
    nodes.forEach(function (n) { start[n.id] = state.pos[n.id] || T[n.id]; goal[n.id] = T[n.id]; });
    if (anim) cancelAnimationFrame(anim);
    function step(now) {
      var k = Math.min(1, (now - t0) / D), e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      nodes.forEach(function (n) {
        var a = start[n.id], b = goal[n.id];
        state.pos[n.id] = { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e };
      });
      draw();
      anim = k < 1 ? requestAnimationFrame(step) : null;
    }
    anim = requestAnimationFrame(step);
  }

  function buildMethods() {
    var host = $("methods");
    host.textContent = "";
    methods.forEach(function (m) {
      var b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "radio"); b.dataset.method = m;
      b.textContent = methodLabel(m);
      b.addEventListener("click", function () { setMethod(m); });
      host.appendChild(b);
    });
    if (!methods.length) host.hidden = true;
  }
  function setMethod(m) {
    state.method = m;
    Array.prototype.forEach.call($("methods").children, function (b) { b.setAttribute("aria-checked", b.dataset.method === m ? "true" : "false"); });
    $("legend-method").textContent = methodLabel(m);
    animateTo();
    if (state.sel) renderPanel();
    updateNotice();
  }
  function updateNotice() {
    var el = $("notice");
    var missing = nodes.filter(function (n) { return !(n.layouts && n.layouts[state.method]); });
    if (missing.length) {
      el.hidden = false;
      el.textContent = missing.length + " of " + nodes.length + " works have no position for " + methodLabel(state.method) + " in the graph file; they are placed on a ring, not by similarity.";
    } else { el.hidden = true; }
  }

  // ---------- selection & panel ----------
  function neighbours(id) {
    var out = [];
    edges.forEach(function (e, i) {
      if (e.a !== id && e.b !== id) return;
      if (e.source === "model" && e.method !== state.method) return;
      out.push({ i: i, other: e.a === id ? e.b : e.a, e: e });
    });
    out.sort(function (p, q) {
      if (p.e.source !== q.e.source) return p.e.source === "curator" ? -1 : 1;
      return (q.e.score == null ? -1 : q.e.score) - (p.e.score == null ? -1 : p.e.score);
    });
    return out;
  }
  function onNodeClick(id) {
    if (state.sel && id !== state.sel) {
      var nb = neighbours(state.sel).filter(function (x) { return x.other === id; })[0];
      if (nb) { openPlayer(state.sel, id, nb.i); return; }
    }
    select(id, true);
  }
  function select(id, fresh) {
    state.sel = id;
    if (fresh) state.path = id ? [id] : [];
    Object.keys(nodeEls).forEach(function (k) { nodeEls[k].classList.toggle("sel", k === id); });
    var near = id ? neighbours(id).map(function (x) { return x.other; }) : [];
    Object.keys(nodeEls).forEach(function (k) { nodeEls[k].classList.toggle("near", near.indexOf(k) >= 0); });
    $("panel").scrollTop = 0;
    renderPanel(); renderCrumbs(); draw();
  }
  function credit(n) { return show(n.required_credit) || "credit unknown"; }
  function renderPanel() {
    var n = byId[state.sel];
    $("panel-empty").hidden = !!n; $("panel-body").hidden = !n;
    if (!n) return;
    var img = $("orig-img");
    if (n.src) { img.src = n.src; img.hidden = false; } else { img.removeAttribute("src"); img.hidden = true; }
    img.alt = show(n.title) || UNKNOWN;
    $("m-title").textContent = show(n.title) || "Untitled (title unknown)";
    var dl = $("meta"); dl.textContent = "";
    var rows = [["Creator", n.creator], ["Date / version", n.date_or_version], ["Archive", n.archive], ["Record", n.record_url],
      ["Rights", n.rights_label], ["Permission", n.permission_status], ["Credit", n.required_credit], ["Notes", n.notes]];
    rows.forEach(function (r) {
      var dt = document.createElement("dt"); dt.textContent = r[0];
      var dd = document.createElement("dd"); var v = show(r[1]);
      if (v === null) { dd.textContent = UNKNOWN; dd.className = "unknown"; }
      else if (r[0] === "Record" && /^https?:\/\//.test(v)) {
        var a = document.createElement("a"); a.href = v; a.textContent = v.replace(/^https?:\/\//, ""); a.target = "_blank"; a.rel = "noopener"; dd.appendChild(a);
      } else dd.textContent = v;
      dl.appendChild(dt); dl.appendChild(dd);
    });
    var ol = $("dests"); ol.textContent = "";
    var nb = neighbours(n.id);
    if (!nb.length) { var li0 = document.createElement("li"); li0.className = "none"; li0.textContent = "No passage from this work under " + methodLabel(state.method) + "."; ol.appendChild(li0); }
    nb.forEach(function (x) {
      var o = byId[x.other];
      var li = document.createElement("li");
      var b = document.createElement("button"); b.type = "button"; b.dataset.dest = o.id;
      var th = document.createElement("span"); th.className = "d-thumb";
      if (o.src) { var im = document.createElement("img"); im.src = o.src; im.alt = ""; th.appendChild(im); }
      var mid = document.createElement("span");
      var t = document.createElement("div"); t.className = "d-title"; t.textContent = show(o.title) || UNKNOWN;
      var s = document.createElement("div"); s.className = "d-src";
      var sw = document.createElement("i"); if (x.e.source === "curator") sw.className = "curator";
      s.appendChild(sw);
      s.appendChild(document.createTextNode(x.e.source === "curator" ? "chosen by the curator" : "proposed by the model (" + methodLabel(x.e.method) + ")"));
      if (prepared(x.e)) {
        var pp = document.createElement("span"); pp.className = "d-prep";
        pp.textContent = " \u00b7 passage prepared (" + passagesOf(x.e).filter(function (t) { return t.kind !== "crossfade"; }).map(passageName).join(", ") + ")";
        s.appendChild(pp);
      }
      mid.appendChild(t); mid.appendChild(s);
      var sc = document.createElement("span"); sc.className = "d-score";
      sc.textContent = typeof x.e.score === "number" ? x.e.score.toFixed(3) : "";
      b.appendChild(th); b.appendChild(mid); b.appendChild(sc);
      b.addEventListener("click", function () { openPlayer(n.id, o.id, x.i); });
      li.appendChild(b); ol.appendChild(li);
    });
  }
  function renderCrumbs() {
    var c = $("crumbs"); c.textContent = "";
    state.path.forEach(function (id, k) {
      if (k) { var s = document.createElement("span"); s.className = "sep"; s.textContent = "→"; c.appendChild(s); }
      var last = k === state.path.length - 1;
      var el = document.createElement(last ? "span" : "button");
      if (last) el.className = "here";
      el.textContent = show(byId[id].title) || UNKNOWN;
      if (!last) el.addEventListener("click", function () { closePlayer(); state.path = state.path.slice(0, k + 1); select(id, false); });
      c.appendChild(el);
    });
  }

  // ---------- player ----------
  function prepared(e) { return passagesOf(e).some(function (t) { return t.kind === "computed" || t.kind === "generated"; }); }
  function passagesOf(e) { return (e.transitions && e.transitions.length) ? e.transitions : [e.transition || { kind: "crossfade" }]; }
  function passageName(tr) {
    if (tr.kind === "computed") return "Computed" + (tr.method ? ": " + tr.method : "");
    if (tr.kind === "generated") return "Generated" + (tr.model ? ": " + tr.model : "");
    return "Crossfade";
  }
  function openPlayer(a, b, i, k) {
    var e = edges[i];
    state.from = a; state.to = b; state.edge = i; state.t = 0; stopPlay();
    var A = byId[a], B = byId[b];
    $("layerA").src = A.src || ""; $("layerB").src = B.src || "";
    $("layerA").alt = show(A.title) || UNKNOWN; $("layerB").alt = show(B.title) || UNKNOWN;
    state.reversed = (e.a !== a);
    var host = $("passages"); host.textContent = "";
    var P = passagesOf(e);
    host.hidden = P.length < 2;
    P.forEach(function (tr, j) {
      var btn = document.createElement("button"); btn.type = "button"; btn.dataset.k = j;
      btn.textContent = passageName(tr);
      btn.addEventListener("click", function () { setPassage(j); });
      host.appendChild(btn);
    });
    $("endA").textContent = show(A.title) || UNKNOWN; $("endB").textContent = show(B.title) || UNKNOWN;
    $("player").hidden = false;
    $("slider").value = 0;
    setPassage(k || 0, 0);
    $("slider").focus();
  }
  function setPassage(k, t) {
    var P = passagesOf(edges[state.edge]);
    state.pk = Math.max(0, Math.min(P.length - 1, k));
    var tr = P[state.pk];
    state.frames = null;
    var V = $("layerV");
    $("layerF").hidden = true; V.hidden = true; V.removeAttribute("src");
    if (tr.frames && tr.frames.length) {
      state.frames = tr.frames.slice();
      if (state.reversed) state.frames.reverse();
      state.frames.forEach(function (src) { var im = new Image(); im.src = src; }); // preload
    } else if (tr.clip_src) {
      V.src = tr.clip_src;
    }
    Array.prototype.forEach.call($("passages").children, function (b) { b.setAttribute("aria-pressed", +b.dataset.k === state.pk ? "true" : "false"); });
    setT(t === undefined ? state.t : t);
  }
  function closePlayer() { stopPlay(); $("player").hidden = true; state.edge = null; }
  function transitionLabel(tr) {
    if (tr.label) return tr.label;
    if (tr.kind === "computed") return "Computed passage: " + (show(tr.method) || "method unknown") + ", run " + (show(tr.run_id) || UNKNOWN) + " (not generated)";
    if (tr.kind === "generated") return "Model output: " + (show(tr.model) || "model unknown") + ", run " + (show(tr.run_id) || UNKNOWN);
    return "Baseline crossfade (not generated)";
  }
  function setT(t) {
    t = Math.max(0, Math.min(1, t));
    state.t = t;
    var e = edges[state.edge], tr = passagesOf(e)[state.pk || 0];
    var A = byId[state.from], B = byId[state.to];
    var LA = $("layerA"), LB = $("layerB"), F = $("layerF"), V = $("layerV"), seam = $("seam");
    var gen = !!(state.frames || tr.clip_src);
    var cap = $("caption");
    cap.textContent = "";
    var kind = document.createElement("span"); kind.className = "kind";
    var txt = document.createElement("span");
    if (t === 0 || t === 1) {
      var N = t === 0 ? A : B;
      LA.style.opacity = t === 0 ? "1" : "0"; LB.style.opacity = t === 1 ? "1" : "0";
      F.hidden = true; V.hidden = true; seam.hidden = true;
      kind.textContent = "Archival source";
      txt.textContent = (show(N.title) || "title unknown") + ", " + credit(N);
    } else if (gen) {
      LA.style.opacity = "0"; LB.style.opacity = "0";
      if (state.frames) {
        var k = Math.min(state.frames.length - 1, Math.floor(t * state.frames.length));
        F.src = state.frames[k]; F.hidden = false;
      } else {
        V.hidden = false;
        if (V.duration && isFinite(V.duration)) V.currentTime = (state.reversed ? 1 - t : t) * V.duration;
      }
      seam.hidden = false;
      if (tr.kind === "computed") {
        seam.textContent = "Computed passage — not an archival image, not generated";
        kind.className = "kind comp"; kind.textContent = "Computed passage, not generated";
      } else {
        seam.textContent = "Generated interpretation — not an archival image";
        kind.className = "kind gen"; kind.textContent = "Model output";
      }
      txt.textContent = transitionLabel(tr);
    } else {
      LA.style.opacity = String(1 - t); LB.style.opacity = String(t);
      F.hidden = true; V.hidden = true; seam.hidden = true;
      kind.textContent = "Crossfade";
      txt.textContent = transitionLabel(tr);
    }
    cap.dataset.state = t === 0 ? "a" : t === 1 ? "b" : "between";
    cap.appendChild(kind); cap.appendChild(txt);
    $("slider").value = t;
    $("play").textContent = t >= 1 ? "Reverse" : "Play";
    // arrival: the work at the end you stand on is the selected one
    if (t === 1 && state.sel !== state.to) {
      if (state.path[state.path.length - 1] !== state.to) state.path.push(state.to);
      select(state.to, false);
    } else if (t === 0 && state.sel !== state.from) {
      if (state.path[state.path.length - 1] === state.to && state.path[state.path.length - 2] === state.from) state.path.pop();
      select(state.from, false);
    }
  }
  function stopPlay() { if (state.playing) cancelAnimationFrame(state.playing); state.playing = null; }
  function togglePlay() {
    if (state.playing) { stopPlay(); $("play").textContent = state.t >= 1 ? "Reverse" : "Play"; return; }
    var dir = state.t >= 1 ? -1 : 1, D = 5000, last = performance.now();
    $("play").textContent = "Pause";
    function step(now) {
      var t = state.t + dir * (now - last) / D; last = now;
      if (t >= 1 || t <= 0) { stopPlay(); setT(t >= 1 ? 1 : 0); return; }
      setT(t); $("play").textContent = "Pause";
      state.playing = requestAnimationFrame(step);
    }
    state.playing = requestAnimationFrame(step);
  }

  // ---------- wiring ----------
  $("slider").addEventListener("input", function () { stopPlay(); setT(parseFloat(this.value)); });
  $("play").addEventListener("click", togglePlay);
  $("close").addEventListener("click", closePlayer);
  document.addEventListener("keydown", function (ev) {
    if ($("player").hidden) return;
    if (ev.key === "Escape") { closePlayer(); ev.preventDefault(); }
    else if (ev.key === " ") { togglePlay(); ev.preventDefault(); }
    else if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
      if (document.activeElement === $("slider")) return; // the range input moves itself
      stopPlay(); setT(Math.round((state.t + (ev.key === "ArrowRight" ? 0.02 : -0.02)) * 1000) / 1000); ev.preventDefault();
    }
  });
  window.addEventListener("resize", function () {
    nodes.forEach(function (n) { var s = thumbSize(n); nodeEls[n.id].style.width = s.w + "px"; nodeEls[n.id].style.height = s.h + "px"; });
    var T = targets(); nodes.forEach(function (n) { state.pos[n.id] = T[n.id]; }); draw();
  });

  var p = G.projection || {};
  $("foot").textContent = "The map is a display projection (" + (show(p.algorithm) || "algorithm unknown") + ", seed " + (show(p.seed) || UNKNOWN) +
    ") of each encoder's embeddings, positions nudged apart for legibility; links are computed in the encoder's own space, not on this map. Model similarity is not evidence of historical influence." +
    (nodes.length ? " " + nodes.length + " works, " + edges.length + " links." : " The graph is empty.");

  buildMethods();
  buildNodes();
  (function () { var T = targets(); nodes.forEach(function (n) { state.pos[n.id] = T[n.id]; }); })();
  if (state.method) setMethod(state.method); else { $("legend-method").textContent = "no method in file"; draw(); updateNotice(); }
  renderPanel();
  window.VIEWER = { state: state, setT: setT, setPassage: setPassage, select: select, openPlayer: openPlayer, setMethod: setMethod };
})();

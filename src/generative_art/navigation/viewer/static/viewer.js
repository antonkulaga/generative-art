/* Archive map viewer: plain JS, no network. Reads window.GRAPH (written by the build). */
(function () {
  "use strict";
  var G = window.GRAPH || { nodes: [], edges: [], methods: {} };
  var $ = function (id) { return document.getElementById(id); };
  var UNKNOWN = "unknown";
  var show = function (v) { return (v === null || v === undefined || v === "") ? null : String(v); };

  var nodes = G.nodes || [];
  var fileEdges = G.edges || [];
  var edges = [];  // the links in view: curator links and the model's links for the current method or balance
  var SIM = (G.similarity && G.similarity.ids && G.similarity.dinov3 && G.similarity.siglip2) ? G.similarity : null;
  var byId = {};
  nodes.forEach(function (n) { byId[n.id] = n; });
  var methods = Object.keys(G.methods || {});
  var state = { alpha: 0.5, method: SIM ? null : (methods[0] || null), sel: null, path: [], pos: {}, edge: null, from: null, to: null, t: 0, playing: null };

  function methodLabel(m) {
    if (m === "balance") return balanceLabel(state.alpha);
    if (!m) return UNKNOWN;
    var lab = { dinov3: "DINOv3", siglip2: "SigLIP 2" }[m];
    if (lab) return lab;
    var mm = /^mix_(.*)$/.exec(m);
    return mm ? "mix " + mm[1] : m;
  }

  function balanceLabel(a) {
    if (a >= 1) return "DINOv3";
    if (a <= 0) return "SigLIP 2";
    return "balance " + a.toFixed(2) + " DINOv3 / " + (1 - a).toFixed(2) + " SigLIP 2";
  }

  // ---------- passages of a pair (union over every file edge of the pair, baseline first) ----------
  var pairP = {};
  function pairKey(a, b) { return a < b ? a + "\u0000" + b : b + "\u0000" + a; }
  fileEdges.forEach(function (e) {
    var k = pairKey(e.a, e.b), L = pairP[k] || (pairP[k] = [{ kind: "crossfade", label: "Baseline crossfade (not generated)", asset: null }]);
    var list = (e.transitions && e.transitions.length) ? e.transitions : [e.transition || {}];
    list.forEach(function (t) {
      if (t.kind === "crossfade" || !t.kind) return;
      var j = JSON.stringify(t);
      if (!L.some(function (u) { return JSON.stringify(u) === j; })) L.push(t);
    });
  });
  function viewEdge(e) {
    var c = {}; Object.keys(e).forEach(function (k) { c[k] = e[k]; });
    c.transitions = pairP[pairKey(e.a, e.b)] || [{ kind: "crossfade", label: "Baseline crossfade (not generated)", asset: null }];
    c.transition = c.transitions[0];
    return c;
  }

  // ---------- links for a balance: k nearest by alpha*z(dino) + (1-alpha)*z(siglip) ----------
  var Z = null;
  function standardise(M) {
    var n = M.length, s = 0, s2 = 0, c = 0, i, j;
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) if (i !== j) { s += M[i][j]; s2 += M[i][j] * M[i][j]; c++; }
    var mu = c ? s / c : 0, sd = c ? Math.sqrt(Math.max(s2 / c - mu * mu, 0)) : 1;
    if (!(sd > 0)) sd = 1;
    return M.map(function (row) { return row.map(function (v) { return (v - mu) / sd; }); });
  }
  function balanceLinks(alpha) {
    if (!Z) Z = { d: standardise(SIM.dinov3), s: standardise(SIM.siglip2) };
    var ids = SIM.ids, n = ids.length, k = SIM.k || 3, out = {};
    for (var i = 0; i < n; i++) {
      var cand = [];
      for (var j = 0; j < n; j++) if (j !== i) cand.push({ j: j, v: alpha * Z.d[i][j] + (1 - alpha) * Z.s[i][j] });
      cand.sort(function (p, q) { return (q.v - p.v) || (ids[p.j] < ids[q.j] ? -1 : ids[p.j] > ids[q.j] ? 1 : 0); });
      cand.slice(0, k).forEach(function (c) {
        var a = ids[i] < ids[c.j] ? ids[i] : ids[c.j], b = ids[i] < ids[c.j] ? ids[c.j] : ids[i];
        out[a + "\u0000" + b] = { a: a, b: b, source: "model", method: "balance", alpha: alpha, score: c.v, note: null };
      });
    }
    return Object.keys(out).sort().map(function (key) { return out[key]; });
  }
  function refreshEdges() {
    var cur = fileEdges.filter(function (e) { return e.source === "curator"; });
    var model = SIM ? balanceLinks(state.alpha) : fileEdges.filter(function (e) { return e.source === "model" && e.method === state.method; });
    edges = cur.concat(model).map(viewEdge);
  }

  // ---------- layout ----------
  var noLayout = [];
  function target(n) {
    if (SIM) {
      var D = n.layouts && n.layouts.dinov3, S = n.layouts && n.layouts.siglip2;
      if (D && S) return { x: state.alpha * D[0] + (1 - state.alpha) * S[0], y: state.alpha * D[1] + (1 - state.alpha) * S[1] };
    }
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
      out.push(i);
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
  function animateTo(D) {
    var start = {}, goal = {}, t0 = performance.now();
    D = D || 750;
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
  function buildBalance() {
    var host = $("methods");
    host.textContent = ""; host.classList.add("balance"); host.removeAttribute("role");
    var l = document.createElement("span"); l.className = "bal-end"; l.textContent = "language-associated meaning (SigLIP 2)";
    var r = document.createElement("span"); r.className = "bal-end"; r.textContent = "visual resemblance (DINOv3)";
    var input = document.createElement("input");
    input.type = "range"; input.min = "0"; input.max = "1"; input.step = "0.01"; input.id = "balance";
    input.setAttribute("list", "balance-snaps"); input.setAttribute("aria-label", "Balance between the two encoders");
    var dl = document.createElement("datalist"); dl.id = "balance-snaps";
    [0, 0.5, 1].forEach(function (v) { var o = document.createElement("option"); o.value = v; dl.appendChild(o); });
    input.addEventListener("input", function () {
      var v = parseFloat(this.value);
      [0, 0.5, 1].forEach(function (s) { if (Math.abs(v - s) <= 0.04) v = s; });
      setAlpha(v, 300);
    });
    host.appendChild(l); host.appendChild(input); host.appendChild(dl); host.appendChild(r);
  }
  function setAlpha(a, D) {
    state.alpha = Math.max(0, Math.min(1, a));
    var input = $("balance"); if (input) input.value = state.alpha;
    $("legend-method").textContent = balanceLabel(state.alpha);
    refreshEdges();
    animateTo(D);
    if (state.sel) select(state.sel, false);
  }
  function setMethod(m) {
    if (SIM) {  // a graph with similarity tables: the named methods are points on the balance
      var al = (G.methods && G.methods[m] && typeof G.methods[m].alpha === "number") ? G.methods[m].alpha : 0.5;
      setAlpha(al); return;
    }
    state.method = m;
    refreshEdges();
    Array.prototype.forEach.call($("methods").children, function (b) { b.setAttribute("aria-checked", b.dataset.method === m ? "true" : "false"); });
    $("legend-method").textContent = methodLabel(m);
    animateTo();
    if (state.sel) renderPanel();
    updateNotice();
  }
  function updateNotice() {
    var el = $("notice");
    var missing = nodes.filter(function (n) { return SIM ? !(n.layouts && n.layouts.dinov3 && n.layouts.siglip2) : !(n.layouts && n.layouts[state.method]); });
    if (missing.length) {
      el.hidden = false;
      el.textContent = missing.length + " of " + nodes.length + " works have no position for " + (SIM ? "both encoders" : methodLabel(state.method)) + " in the graph file; they are placed on a ring, not by similarity.";
    } else { el.hidden = true; }
  }

  // ---------- selection & panel ----------
  function neighbours(id) {
    var out = [];
    edges.forEach(function (e, i) {
      if (e.a !== id && e.b !== id) return;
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
    if (!nb.length) { var li0 = document.createElement("li"); li0.className = "none"; li0.textContent = "No passage from this work under " + (SIM ? balanceLabel(state.alpha) : methodLabel(state.method)) + "."; ol.appendChild(li0); }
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
      sc.textContent = typeof x.e.score === "number" ? (x.e.method === "balance" ? "z " + x.e.score.toFixed(2) : x.e.score.toFixed(3)) : "";
      if (x.e.method === "balance") sc.title = "standardised mixture score, not a cosine";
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
  function openPair(a, b, k) {
    var i = edges.findIndex(function (e) { return pairKey(e.a, e.b) === pairKey(a, b); });
    if (i < 0) {  // the pair is not linked under the current balance: open its file edge
      var fe = fileEdges.filter(function (e) { return pairKey(e.a, e.b) === pairKey(a, b); })[0];
      if (!fe) throw new Error("no edge between " + a + " and " + b);
      edges.push(viewEdge(fe)); i = edges.length - 1;
    }
    openPlayer(a, b, i, k);
  }
  function openPlayer(a, b, i, k) {
    var e = edges[i];
    state.from = a; state.to = b; state.edge = i; state.t = 0; stopPlay();
    var A = byId[a], B = byId[b];
    $("layerA").src = A.src || ""; $("layerB").src = B.src || "";
    $("layerA").alt = show(A.title) || UNKNOWN; $("layerB").alt = show(B.title) || UNKNOWN;
    var host = $("passages"); host.textContent = "";
    var P = passagesOf(e);
    host.hidden = P.length < 2;
    P.forEach(function (tr, j) {
      var btn = document.createElement("button"); btn.type = "button"; btn.dataset.k = j;
      btn.textContent = passageButtonText(tr, P);
      btn.addEventListener("click", function () { setPassage(j); });
      host.appendChild(btn);
    });
    $("endA").textContent = show(A.title) || UNKNOWN; $("endB").textContent = show(B.title) || UNKNOWN;
    $("player").hidden = false;
    $("slider").value = 0;
    exEnds(A, B);
    document.body.classList.add("playing");
    setPassage(k || 0, 0);
    (isEx() ? $("expath") : $("slider")).focus();
    relayout();
  }
  function setPassage(k, t) {
    var P = passagesOf(edges[state.edge]);
    state.pk = Math.max(0, Math.min(P.length - 1, k));
    var tr = P[state.pk];
    // a prepared passage's frames run from its `start` work; an older file without it runs from the edge's a
    state.reversed = (tr.start || edges[state.edge].a) !== state.from;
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
  function closePlayer() {
    stopPlay(); $("player").hidden = true; state.edge = null;
    document.body.classList.remove("playing"); setInfo(false); relayout();
  }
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
      // A true crossfade on one canvas: A stays opaque underneath, B (with the stage ground in its
      // letterbox) is laid over it at t, so every pixel is (1-t)*A + t*B, never darkened by the stage.
      LA.style.opacity = "1"; LB.style.opacity = String(t);
      F.hidden = true; V.hidden = true; seam.hidden = true;
      kind.textContent = "Crossfade";
      txt.textContent = transitionLabel(tr);
    }
    cap.dataset.state = t === 0 ? "a" : t === 1 ? "b" : "between";
    cap.appendChild(kind); cap.appendChild(txt);
    exUpdate(t, tr, gen);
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
  function stopPlay() {
    if (state.playing) { if (state.playingTimer) clearTimeout(state.playing); else cancelAnimationFrame(state.playing); }
    state.playing = null; state.playingTimer = false;
    if ($("explay")) $("explay").textContent = "Play";
  }
  function togglePlay() {
    if (state.playing) { stopPlay(); $("play").textContent = state.t >= 1 ? "Reverse" : "Play"; return; }
    var dir = state.t >= 1 ? -1 : 1, D = 5000, last = performance.now();
    $("play").textContent = "Pause"; $("explay").textContent = "Pause";
    function step(now) {
      // a frame stamp can precede the press: never step backwards in time, and stop only at the end it runs to
      var t = state.t + dir * Math.max(0, now - last) / D; last = Math.max(now, last);
      if ((dir > 0 && t >= 1) || (dir < 0 && t <= 0)) {
        stopPlay(); setT(t >= 1 ? 1 : 0);
        // Exhibition plays there and back: rest on the far original, then return to the first
        if (isEx() && dir === 1) {
          $("explay").textContent = "Pause";
          state.playing = setTimeout(function () { state.playing = null; state.playingTimer = false; togglePlay(); }, 1400);
          state.playingTimer = true;
        }
        return;
      }
      setT(t); $("play").textContent = "Pause";
      state.playing = requestAnimationFrame(step);
    }
    state.playing = requestAnimationFrame(step);
  }

  // ---------- exhibition ----------
  // The same player, staged: the passage as a sheet between its two originals, the scrubber drawn as the
  // path between them, one quiet evidence line always visible, the technical label one tap away behind (i).
  function isEx() { return document.body.classList.contains("exhibition"); }
  function relayout() { window.dispatchEvent(new Event("resize")); }
  function shortModel(m) {
    var s = show(m);
    if (!s) return "model unknown";
    return s.split(" ")[0].split("/").pop();
  }
  function passageButtonText(tr, P) {
    if (!isEx()) return passageName(tr);
    var kind = tr.kind === "computed" || tr.kind === "generated" ? tr.kind : "crossfade";
    var same = P.filter(function (u) { return (u.kind || "crossfade") === kind; });
    return same.length > 1 ? kind + " " + (same.indexOf(tr) + 1) : kind;
  }
  function relabelPassages() {
    if (state.edge === null || state.edge === undefined) return;
    var P = passagesOf(edges[state.edge]);
    Array.prototype.forEach.call($("passages").children, function (b) { b.textContent = passageButtonText(P[+b.dataset.k], P); });
  }
  function exEnds(A, B) {
    [["exA", A], ["exB", B]].forEach(function (x) {
      var fig = $(x[0]), n = x[1], im = fig.querySelector("img");
      if (n.src) { im.src = n.src; im.hidden = false; } else { im.removeAttribute("src"); im.hidden = true; }
      im.alt = show(n.title) || UNKNOWN;
      fig.querySelector(".ex-title").textContent = show(n.title) || "Untitled (title unknown)";
      var who = show(n.creator) || "creator unknown", when = show(n.date_or_version) || "date unknown";
      fig.querySelector(".ex-meta").textContent = who + ", " + when + " · " + (show(n.rights_label) || "rights unknown");
    });
  }
  function quietLine(t, tr, gen) {
    if (t === 0 || t === 1) return { cls: "arch", text: "Archival original" };
    if (!gen) return { cls: "xf", text: "Crossfade, not generated" };
    if (tr.kind === "computed") return { cls: "comp", text: "Computed passage, not generated" };
    return { cls: "gen", text: "Generated interpretation: " + shortModel(tr.model) };
  }
  function exUpdate(t, tr, gen) {
    var q = quietLine(t, tr, gen);
    var el = $("quiet");
    el.textContent = q.text; el.className = "ex-only q-" + q.cls;
    var pct = (t * 100).toFixed(2) + "%";
    $("exfill").style.width = pct; $("exknob").style.left = pct;
    var path = $("expath");
    path.setAttribute("aria-valuenow", String(t)); path.setAttribute("aria-valuetext", q.text);
    path.dataset.t = String(t);
    $("exA").classList.toggle("here", t === 0); $("exB").classList.toggle("here", t === 1);
    if (!$("infopanel").hidden) renderInfo();
  }
  function renderInfo() {
    var host = $("infopanel");
    host.textContent = "";
    if (state.edge === null || state.edge === undefined) return;
    var e = edges[state.edge], tr = passagesOf(e)[state.pk || 0], A = byId[state.from], B = byId[state.to];
    var h = document.createElement("div"); h.className = "info-h"; h.textContent = "Technical label"; host.appendChild(h);
    var dl = document.createElement("dl");
    var rows = [["Passage", transitionLabel(tr)]];
    if (tr.kind === "generated") rows.push(["Model", show(tr.model) || "model unknown"]);
    if (tr.kind === "computed") rows.push(["Method", show(tr.method) || "method unknown"]);
    if (tr.kind === "generated" || tr.kind === "computed") {
      rows.push(["Run", show(tr.run_id) || UNKNOWN]);
      rows.push(["Frames", state.frames ? String(state.frames.length) : (tr.clip_src ? "one clip" : "none in the site")]);
    }
    rows.push(["Link", e.source === "curator" ? "chosen by the curator" : "proposed by the model (" + methodLabel(e.method) + ")"]);
    rows.push(["Encoder balance", SIM ? balanceLabel(state.alpha) + " (the map's current setting)" : methodLabel(state.method)]);
    rows.push(["From", credit(A)]);
    rows.push(["To", credit(B)]);
    rows.forEach(function (r) {
      var dt = document.createElement("dt"); dt.textContent = r[0];
      var dd = document.createElement("dd"); dd.textContent = r[1];
      dl.appendChild(dt); dl.appendChild(dd);
    });
    host.appendChild(dl);
    var p = document.createElement("p"); p.className = "info-foot"; p.textContent = $("foot-method").textContent;
    host.appendChild(p);
  }
  function setInfo(open) {
    $("infopanel").hidden = !open;
    $("info").setAttribute("aria-expanded", open ? "true" : "false");
    if (open) renderInfo();
  }
  function setMode(m) {
    var ex = m === "exhibition";
    document.body.classList.toggle("exhibition", ex);
    Array.prototype.forEach.call($("modes").children, function (b) { b.setAttribute("aria-pressed", b.dataset.mode === (ex ? "exhibition" : "study") ? "true" : "false"); });
    // the passage choices sit under the path in Exhibition, above the caption in Study
    if (ex) $("exrow").appendChild($("passages")); else $("player").insertBefore($("passages"), $("caption"));
    relabelPassages();
    if (!ex) setInfo(false);
    try {
      var u = new URL(window.location.href);
      u.searchParams.set("mode", ex ? "exhibition" : "study");
      window.history.replaceState(null, "", u.toString());
    } catch (err) { /* file:// may refuse; the mode still changes */ }
    relayout();
  }
  (function wirePath() {
    var path = $("expath"), drag = false;
    function at(ev) {
      var r = path.getBoundingClientRect();
      var t = (ev.clientX - r.left) / Math.max(r.width, 1);
      t = Math.max(0, Math.min(1, t));
      if (t < 0.012) t = 0; else if (t > 0.988) t = 1;  // the ends are easy to land on
      stopPlay(); setT(t);
    }
    path.addEventListener("pointerdown", function (ev) { drag = true; try { path.setPointerCapture(ev.pointerId); } catch (err) {} at(ev); ev.preventDefault(); });
    path.addEventListener("pointermove", function (ev) { if (drag) at(ev); });
    path.addEventListener("pointerup", function () { drag = false; });
    path.addEventListener("pointercancel", function () { drag = false; });
  })();
  $("explay").addEventListener("click", togglePlay);
  $("ex-map").addEventListener("click", closePlayer);
  $("info").addEventListener("click", function () { setInfo($("infopanel").hidden); });
  Array.prototype.forEach.call($("modes").children, function (b) { b.addEventListener("click", function () { setMode(b.dataset.mode); }); });

  // ---------- wiring ----------
  $("slider").addEventListener("input", function () { stopPlay(); setT(parseFloat(this.value)); });
  $("play").addEventListener("click", togglePlay);
  $("close").addEventListener("click", closePlayer);
  document.addEventListener("keydown", function (ev) {
    if ($("player").hidden) return;
    if (ev.key === "Escape") { if (!$("infopanel").hidden) setInfo(false); else closePlayer(); ev.preventDefault(); }
    else if ((ev.key === "Home" || ev.key === "End") && isEx()) { stopPlay(); setT(ev.key === "End" ? 1 : 0); ev.preventDefault(); }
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
  var foot = "The map is a display projection (" + (show(p.algorithm) || "algorithm unknown") + ", seed " + (show(p.seed) || UNKNOWN) + ") of each encoder's embeddings, positions nudged apart for legibility" +
    (SIM ? " and, between the ends of the balance, interpolated between the two encoders' layouts (display only). Links: each work's " + (SIM.k || 3) +
      " nearest under alpha\u00b7z(DINOv3) + (1\u2212alpha)\u00b7z(SigLIP 2), z standardising each encoder's off-diagonal cosine similarities, computed in the encoders' own spaces, not on this map."
      : "; links are computed in the encoder's own space, not on this map.") +
    " Model similarity is not evidence of historical influence.";
  $("foot-method").textContent = foot +
    (nodes.length ? " " + nodes.length + " works, " + fileEdges.length + " links in the file." : " The graph is empty.");

  if (!SIM) buildMethods();
  buildNodes();
  (function () { var T = targets(); nodes.forEach(function (n) { state.pos[n.id] = T[n.id]; }); })();
  if (SIM) { buildBalance(); setAlpha(state.alpha); updateNotice(); }
  else if (state.method) setMethod(state.method); else { $("legend-method").textContent = "no method in file"; refreshEdges(); draw(); updateNotice(); }
  renderPanel();
  // Study is the default; a build with --mode exhibition opens on Exhibition; ?mode= in the URL wins over both
  var qm = null;
  try { qm = new URLSearchParams(window.location.search).get("mode"); } catch (err) { qm = null; }
  if ((qm === "exhibition" || qm === "study") ? qm === "exhibition" : window.VIEWER_MODE === "exhibition") setMode("exhibition");
  window.VIEWER = { state: state, setT: setT, setPassage: setPassage, setAlpha: setAlpha, openPair: openPair,
    links: function () { return edges.filter(function (e) { return e.source === "model"; }).map(function (e) { return [e.a, e.b]; }); }, select: select, openPlayer: openPlayer, setMethod: setMethod,
    setMode: setMode, setInfo: setInfo };
})();

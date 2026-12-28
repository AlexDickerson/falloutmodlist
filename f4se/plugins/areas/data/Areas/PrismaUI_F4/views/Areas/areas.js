"use strict";
(function () {
  // The game provides gameTravel, gameArrived and gameClose, and calls showAreas and arrive.
  var EDGE = 106496;  // half the width of the Commonwealth, in the game's units
  var data = null, stops = [], at = 0;

  // A journey. The mark sets out while the game still stands still. Then the game loads, for nobody knows how long, so the mark
  // gets slower and slower and never reaches the end by itself. It covers the rest when the game says that the player is there.
  var SET_OUT = 1500, FIRST = 0.25, LIMIT = 0.92, LAST = 900;     // ms, shares of the way
  var trip = null;

  function $(s) { return document.querySelector(s); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function call(name, text) { if (window[name]) window[name](text || ""); }

  // Where places of the game lie on the picture, which is 128.6 wide and 100 high: game x, game y, picture x, picture y.
  // The game squeezes the real land, so these are the real places. Between them the picture bends to fit.
  var KNOWN = [
    [-58000, 72000, 26.3, 27.1],  // Concord
    [-33000, 38000, 47.9, 30.1],  // Lexington
    [-28900, 10170, 63.4, 46.9],  // Cambridge, police station: west of Harvard Square
    [-12000, 6000, 68.9, 49.4],   // Cambridge, Central Square
    [-15000, -30500, 70, 53.8],   // Diamond City, Fenway Park
    [32759, -10066, 77.6, 50.9],  // Custom House Tower
    [53000, -2000, 85.2, 49.3],   // Boston Airport
    [31000, -86000, 86.5, 75.8],  // Quincy
    [93000, 80000, 104.8, 13.2]   // Salem
  ];
  // The best straight fit through all of them.
  function straight(x, y) {
    x /= EDGE; y /= EDGE;
    return [48.62 * x - 10.77 * y + 66.38, -3.63 * x - 37.26 * y + 46.79];
  }
  function place(x, y) {
    var at = straight(x, y), sum = 0, dx = 0, dy = 0;
    KNOWN.forEach(function (k) {
      var fit = straight(k[0], k[1]), weight = 1 / (Math.pow(x - k[0], 2) + Math.pow(y - k[1], 2) + 1.6e7);     // 4000 units, or an outline near a place would bend around it
      sum += weight; dx += weight * (k[2] - fit[0]); dy += weight * (k[3] - fit[1]);
    });
    return [at[0] + dx / sum, at[1] + dy / sum];
  }
  // The neighborhoods of Boston are close together. A journey between two of them shows only this part, enlarged.
  var CITY = { x0: -33000, x1: 62000, y0: -60000, y1: 22000, left: 58, top: 38.5, zoom: 3.4 };
  var near = false;
  function inCity(p) { return p.x > CITY.x0 && p.x < CITY.x1 && p.y > CITY.y0 && p.y < CITY.y1; }
  function spot(x, y) {
    var p = place(x, y);
    return near ? [(p[0] - CITY.left) * CITY.zoom, (p[1] - CITY.top) * CITY.zoom] : p;
  }
  function frame() {
    var box = $("#map"), zoom = near ? CITY.zoom : 1;
    box.style.overflow = "hidden";
    box.style.backgroundSize = 100 * zoom + "% " + 100 * zoom + "%";
    box.style.backgroundPosition = near ? -CITY.left / 128.6 * zoom * box.clientWidth + "px " + -CITY.top / 100 * zoom * box.clientHeight + "px" : "0 0";
  }
  // A dot as a box of the page: PrismaUI breaks up the rim of small circles in an SVG.
  function dot(kind, p) { return '<i class="dot ' + kind + '" style="left:' + p[0] / 1.286 + "%;top:" + p[1] + '%"></i>'; }
  function pair(p) { return p[0].toFixed(2) + "," + p[1].toFixed(2); }

  function clock(hours) {
    var minutes = Math.round(hours * 60) % 1440, h = Math.floor(minutes / 60), m = minutes % 60;
    return (h % 12 || 12) + ":" + (m < 10 ? "0" : "") + m + (h < 12 ? " AM" : " PM");
  }
  function length(hours) {
    var minutes = Math.max(Math.round(hours * 4), 1) * 15;
    return (minutes >= 60 ? Math.floor(minutes / 60) + " h " : "") + (minutes % 60 ? minutes % 60 + " min" : "");
  }

  function row(name, value) { return '<div class="kv"><span>' + name + "</span><b>" + value + "</b></div>"; }

  // Puts the names next to their marks, each on the side where it covers the least.
  function placeNames() {
    var box = $("#map"), W = box.clientWidth, H = box.clientHeight, gap = W * 0.014, taken = [];
    stops.concat([data]).forEach(function (s) {
      var p = spot(s.x, s.y), cx = p[0] / 128.6 * W, cy = p[1] / 100 * H, r = gap * 0.7;
      taken.push([cx - r, cy - r, cx + r, cy + r]);
    });
    [].forEach.call(document.querySelectorAll(".name"), function (n) {
      var w = n.offsetWidth, h = n.offsetHeight, cx = n.dataset.x / 128.6 * W, cy = n.dataset.y / 100 * H, best = null;
      [[cx - w / 2, cy - gap - h], [cx - w / 2, cy + gap], [cx + gap, cy - h / 2], [cx - gap - w, cy - h / 2],
       [cx + gap * 0.6, cy - gap * 0.6 - h], [cx + gap * 0.6, cy + gap * 0.6], [cx - gap * 0.6 - w, cy - gap * 0.6 - h], [cx - gap * 0.6 - w, cy + gap * 0.6]].forEach(function (c) {
        var l = Math.min(Math.max(c[0], 4), W - w - 4), t = Math.min(Math.max(c[1], 4), H - h - 4), covered = 0;
        taken.forEach(function (b) {
          covered += Math.max(0, Math.min(l + w, b[2]) - Math.max(l, b[0])) * Math.max(0, Math.min(t + h, b[3]) - Math.max(t, b[1]));
        });
        if (!best || covered < best[2] - 1) best = [l, t, covered];
      });
      n.style.left = best[0] + "px";
      n.style.top = best[1] + "px";
      taken.push([best[0], best[1], best[0] + w, best[1] + h]);
    });
  }

  function draw() {
    var to = stops[at], svg = "", dots = "", names = "", me;
    near = !!to && inCity(to) && inCity(data);
    frame();
    me = spot(data.x, data.y);
    data.areas.forEach(function (a) {
      var first = a.entries[0], p = first && spot(first.x, first.y), goal = to && to.area === a ? " to" : "";
      if (a.outline.length) svg += '<polygon class="area' + goal + '" points="' + a.outline.map(function (o) { return pair(spot(o[0], o[1])); }).join(" ") + '"/>';
      // On the whole map one name stands for the city.
      if (p && (near ? inCity(first) : !inCity(first) || goal)) names += '<div class="name' + goal + '" data-x="' + p[0] + '" data-y="' + p[1] + '">' + esc(a.name) + "</div>";
    });
    if (!near && !(to && inCity(to))) {
      var city = spot(17000, -14000);
      names += '<div class="name" data-x="' + city[0] + '" data-y="' + city[1] + '">Boston</div>';
    }
    if (to) svg += '<path class="way" d="M' + pair(me) + "L" + pair(spot(to.x, to.y)) + '"/><path class="done" d=""/>';
    stops.forEach(function (s, n) {
      dots += dot(n === at ? "stop sel" : "stop", spot(s.x, s.y));
    });
    dots += dot("me", me);
    $("#map").innerHTML = '<svg viewBox="0 0 128.6 100">' + svg + "</svg>" + dots + names;
    placeNames();

    // An area with one way in is one line. The title is only there when there is a choice. Boston's neighborhoods share one.
    var list = "<h1>Destination</h1><div id=\"stops\">", group = null;
    stops.forEach(function (s, n) {
      var several = s.area.entries.length > 1;
      var title = several ? s.area.name : inCity(s) ? "Boston" : "";
      if (title && group !== title) list += "<h2>" + esc(title) + "</h2>";
      group = title;
      list += '<button class="opt' + (n === at ? " sel" : "") + (title ? " in" : "") + '" data-stop="' + n + '"><span>' + esc(several ? s.name : s.area.name) + "</span><span>" + length(s.hours) + "</span></button>";
    });
    list += "</div>";
    if (to) list += '<div id="time">' + row("Journey", length(to.hours)) + row("Now", '<i id="now">' + clock(data.hour) + "</i>") + row("Arrival", clock(data.hour + to.hours) + (data.hour + to.hours >= 24 ? ", next day" : "")) + "</div>";
    var seen = $("#stops") ? $("#stops").scrollTop : 0;
    $("#list").innerHTML = list;
    var box = $("#stops"), chosen = $(".opt.sel");
    box.scrollTop = seen;
    if (chosen) box.scrollTop = Math.max(Math.min(box.scrollTop, chosen.offsetTop), chosen.offsetTop + chosen.offsetHeight - box.clientHeight);
  }

  function share(now) {
    var t = now - trip.start, p = FIRST * t / SET_OUT;
    if (t > SET_OUT) p = LIMIT - (LIMIT - FIRST) * Math.exp(-(t - SET_OUT) * FIRST / SET_OUT / (LIMIT - FIRST));
    return p;
  }
  function step() {
    if (!trip) return;
    var now = Date.now(), p = share(now), to = stops[at], a = spot(data.x, data.y), b = spot(to.x, to.y);
    if (!trip.left && now - trip.start >= SET_OUT) {
      trip.left = true;
      call("gameTravel", String(to.id));
    }
    if (trip.end) {
      var t = Math.min((now - trip.end) / LAST, 1);
      p = trip.from + (1 - trip.from) * t * (2 - t);
    }
    var c = [a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p], me = $(".me");
    me.style.left = c[0] / 1.286 + "%";
    me.style.top = c[1] + "%";
    $(".done").setAttribute("d", "M" + pair(a) + "L" + pair(c));
    $("#now").textContent = clock(data.hour + to.hours * p);
    if (p >= 1) {
      trip = null;
      call("gameArrived");
    } else requestAnimationFrame(step);
  }

  function go() {
    if (trip || !stops[at]) return;
    trip = { start: Date.now() };
    document.body.className = "away";
    step();
  }
  function stay() {
    if (trip) {     // on second thought, as long as the game hasn't left
      trip = null;
      document.body.className = "";
      draw();
    } else call("gameClose");
  }

  window.arrive = function () {
    if (!trip || trip.end) return;
    trip.end = Date.now();
    trip.from = share(trip.end);
  };

  window.showAreas = function (json) {
    data = JSON.parse(json);
    document.documentElement.style.setProperty("--g", data.color.join(","));
    stops = [];
    data.areas.forEach(function (a) {
      if (!a.here) a.entries.forEach(function (e) { e.area = a; stops.push(e); });
    });
    // Boston's neighborhoods stand together, where the first of them is.
    var first = stops.findIndex(inCity), city = stops.filter(inCity);
    if (city.length) stops = stops.slice(0, first).concat(city, stops.slice(first).filter(function (s) { return !inCity(s); }));
    at = 0;
    trip = null;
    document.body.className = "";
    draw();
  };

  document.addEventListener("keydown", function (e) {
    if (!data) return;
    var k = e.keyCode;
    if (k === 27 || k === 9) { if (!trip || !trip.left) stay(); }
    else if (trip) return;
    else if (k === 69 || k === 13) go();
    else if ((k === 38 || k === 87) && at > 0) { --at; draw(); }
    else if ((k === 40 || k === 83) && at < stops.length - 1) { ++at; draw(); }
    else return;
    e.preventDefault();
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b || (trip && (trip.left || b.dataset.act !== "close"))) return;
    if (b.dataset.act === "go") go();
    else if (b.dataset.act === "next") { at = (at + 1) % stops.length; draw(); }
    else if (b.dataset.act === "close") stay();
    else if (b.dataset.stop) {
      if (+b.dataset.stop === at) go();
      else { at = +b.dataset.stop; draw(); }
    }
  });
})();

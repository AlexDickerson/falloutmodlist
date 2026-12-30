"use strict";
(function () {
  // The game provides gamePouch, gameAid, gameAdd, gameRemove, gameWear, gameRefresh and gameClose, and calls showRig.
  var SLOTS = ["Primary 1", "Primary 2", "Sidearm"];
  var KIND = { magazine: 0, stimpak: 1, aid: 2, grenade: 3 };
  var LARGE = 40;  // Rules.h
  var svg = function (v, b) { return '<svg viewBox="0 0 ' + v + '">' + b + "</svg>"; };
  var art = {
    rifle: svg("34 60", '<path d="M8 4H26V22C26 36 29 46 33 54L15 59C10 48 8 36 8 22z" opacity=".75"/><path d="M10 0H20L24 4H10zM11 24H23V27H11zM12 34H24V37H12zM15 44H27V47H15z"/>'),
    pistol: svg("20 60", '<path d="M4 6H16V52H4z" opacity=".75"/><path d="M5 1H12L16 6H5zM3 52H18V57H3zM7 16H9V46H7z"/>'),
    drum: svg("50 60", '<circle cx="25" cy="38" r="20" opacity=".75"/><path d="M17 4H33V20H17zM19 0H29L31 4H19z"/><circle cx="25" cy="38" r="6"/>'),
    stim: svg("26 60", '<path d="M8 18H18V44H8z" opacity=".7"/><path d="M6 13H20V18H6zM11 6H15V13H11zM7 3H19V6H7zM10 44H16V49H10zM12.2 49H13.8V60H12.2z"/>'),
    grenade: svg("30 60", '<path d="M4 30C4 22 9 18 15 18S26 22 26 30V42C26 50 21 55 15 55S4 50 4 42z" opacity=".7"/><path d="M10 10H20V18H10zM8 5H24L28 9V24H25V11L22 9H8zM4 32H26V34H4zM4 41H26V43H4z"/>'),
    pill: svg("40 60", '<path d="M8 20H32V56H8z" opacity=".7"/><path d="M6 8H34V18H6zM12 30H28V34H12zM12 38H28V41H12z"/>')
  };
  var data = null, cells = [], at = 1, choice = 0, options = [], later = 0;

  function $(s) { return document.querySelector(s); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function call(name, text) { if (window[name]) window[name](text || ""); }
  function times(n, f) { var out = ""; for (var i = 0; i < n; ++i) out += f(i); return out; }
  function many(n, one) { return n + " " + one + (n === 1 ? "" : "s"); }
  function gunIn(slot) { return data.guns.filter(function (g) { return g.slot === slot; })[0]; }
  function left(id) { return data.left[id] || 0; }
  // The ammo in a pouch, or null if its gun has only one kind. A choice for a gun that isn't there any more is none.
  function loadOf(i) {
    var g = data.pouches[i] ? gunIn(data.pouches[i] - 1) : null, types = g && g.types || [];
    return types.length > 1 ? types.filter(function (t) { return t.id === (data.loads || [])[i]; })[0] || types.filter(function (t) { return !t.id; })[0] : null;
  }
  function filling(i) { return !!(data.packing && data.packing[i]); }
  // A line for each gun slot, or for each kind of ammo its gun can load.
  function uses(i) {
    var out = [];
    SLOTS.forEach(function (s, n) {
      var g = gunIn(n), mine = data.pouches[i] === n + 1, load = mine && loadOf(i);
      if (!g || !g.types || g.types.length < 2) out.push({ text: s, side: g ? g.name : "Empty", now: mine, use: n + 1, ammo: 0 });
      else g.types.forEach(function (t) {
        out.push({ text: s + ": " + t.name, side: "x" + t.count, now: !!load && load.id === t.id, use: n + 1, ammo: t.id, off: !data.ammoHere && (data.loads[i] || 0) !== t.id });
      });
    });
    out.push({ text: "Nothing", side: "", now: !data.pouches[i], use: 0, ammo: 0 });
    return out;
  }

  function grenadesLeft() { var g = data.grenades; return data.fight ? Math.min(g.left, g.carried) : Math.min(g.most, g.carried); }

  function findCells() {
    cells = [{ kind: "rig" }];
    if (!data.rig) return;
    cells.push({ kind: "stimpak", own: !data.stimpaks.pouches });
    cells.push({ kind: "grenade", own: !data.grenades.pouches });
    data.aid.forEach(function (a, i) { cells.push({ kind: "aid", i: i, own: i < data.rig.aid }); });
    data.pouches.forEach(function (p, i) { cells.push({ kind: "magazine", i: i, own: i < data.rig.magazines }); });
    for (var i = data.added; i < data.rig.extra; ++i) cells.push({ kind: "free" });
  }

  // What can be chosen for the selected cell. "send" is the message to the game.
  function findOptions() {
    var c = cells[at], out = [];
    if (c.kind === "rig") {
      out = data.rigs.map(function (r) {
        var on = data.rig && data.rig.id === r.id;
        return { text: r.name, side: on ? "Worn" : r.magazines + " / " + r.stimpaks + " / " + r.grenades + " / " + r.aid, now: on, send: ["gameWear", r.id] };
      });
    } else if (c.kind === "magazine") {
      out = uses(c.i).map(function (u) { return { text: u.text, side: u.side, now: u.now, off: u.off, send: ["gamePouch", c.i + " " + u.use + " " + u.ammo] }; });
    } else if (c.kind === "aid") {
      var order = { chem: 0, other: 1, food: 2 }, has = data.aid[c.i];
      out = data.carried.slice().sort(function (a, b) { return order[a.kind] - order[b.kind] || a.name.localeCompare(b.name); }).map(function (a) {
        return { text: a.name, side: "\u00d7" + a.count, now: !!has && has.id === a.id, send: ["gameAid", c.i + " " + a.id] };
      });
      if (has && !has.count) out.unshift({ text: has.name, side: "\u00d70", now: true, send: ["gameAid", c.i + " " + has.id] });
      out.unshift({ text: "Nothing", side: "", now: !has, send: ["gameAid", c.i + " 0"] });
    } else if (c.kind === "free") {
      out = [["Magazine pouch", "1 magazine", 0], ["Stimpak pouch", "2 Stimpaks", 1], ["Grenade pouch", "1 grenade", 3], ["Consumable pouch", "2 of one item", 2]].map(function (k) {
        return { text: k[0], side: k[1], off: !data.spare, send: ["gameAdd", k[2]] };
      });
    }
    out.forEach(function (o) { o.off = o.off || data.fight; });
    return out;
  }

  function drawGuns() {
    var c = cells[at], lit = c.kind === "magazine" ? data.pouches[c.i] - 1 : -1;
    var html = SLOTS.map(function (s, i) {
      var g = gunIn(i), text = "";
      if (!data.slots) text = '<div class="dim">The weapon slots are off</div>';
      else if (!g) text = '<div class="n dim">Empty</div>';
      else {
        text = '<div class="n">' + esc(g.name) + "</div>";
        if (g.spares < 0) text += '<div class="dim">' + (g.ammo ? "Loads without magazines, so it needs no pouch" : "Needs no pouch") + "</div>";
        else text += '<div class="m"><b>' + g.spares + "</b><span>spare " + (g.spares === 1 ? "magazine" : "magazines") + (data.fight ? " when full" : " of " + g.capacity) + "</span></div>" +
          '<div class="dim">' + esc(g.ammo) + ": " + g.rounds + " carried</div>" + (data.pouches.indexOf(i + 1) < 0 ? '<div class="dim">No pouch, so one in a pocket</div>' : "");
      }
      return '<div class="gun' + (i === lit ? " on" : "") + '"><div class="t">' + s + "</div>" + text + "</div>";
    }).join("");
    var s = data.stimpaks;
    html += '<div class="gun' + (c.kind === "stimpak" ? " on" : "") + '"><div class="t">Stimpaks</div><div class="m"><b>' +
      (data.fight ? left(s.id) : Math.min(s.most, s.carried)) + "</b><span>" + (data.fight ? "left within reach" : "within reach in a fight") + '</span></div><div class="dim">' + s.carried + " carried</div></div>";
    var n = data.grenades;
    html += '<div class="gun' + (c.kind === "grenade" ? " on" : "") + '"><div class="t">Grenades and mines</div><div class="m"><b>' + grenadesLeft() + "</b><span>" +
      (data.fight ? "left within reach" : "within reach in a fight") + '</span></div><div class="dim">' + n.carried + " carried, " + (n.name ? esc(n.name) + " equipped" : "none equipped") + "</div></div>";
    $("#guns").innerHTML = '<h2>In a fight</h2><div class="in">' + html + "</div>";
  }

  // Not a button: PrismaUI doesn't stretch or center what is in one.
  function cell(c, n) {
    var what = "", label = "", flap = c.own === false ? "added" : "", extra = "";
    if (c.kind === "magazine") {
      var use = data.pouches[c.i], g = use ? gunIn(use - 1) : null;
      if (!use) { what = "<em>Empty</em>"; label = "<b>Not used</b>"; }
      else {
        var big = g && g.capacity > LARGE, side = use === 3;
        what = g && g.spares < 0 ? "<em>Not needed</em>" : big ? art.drum : side ? art.pistol + art.pistol : art.rifle;
        var load = loadOf(c.i);
        label = "<b>" + SLOTS[use - 1] + "</b>" + (g && g.spares < 0 ? "" : filling(c.i) ? "being filled" : load ? esc(load.name) : big ? "half a large one" : side ? "2 magazines" : "1 magazine");
      }
    } else if (c.kind === "stimpak") {
      var s = data.stimpaks, have = data.fight ? left(s.id) : Math.min(s.most, s.carried);
      extra = " stim";
      what = times(Math.min(s.most, 6), function (i) { return i < have ? art.stim : art.stim.replace("<svg", '<svg class="gone"'); });
      label = "<b>Stimpaks</b>" + have + " of " + s.most;
      flap = s.pouches ? s.pouches + " added" : "";
    } else if (c.kind === "grenade") {
      var grenades = data.grenades, ready = grenadesLeft();
      extra = " grenade";
      what = times(Math.min(grenades.most, 6), function (i) { return i < ready ? art.grenade : art.grenade.replace("<svg", '<svg class="gone"'); });
      label = "<b>Grenades</b>" + ready + " of " + grenades.most;
      flap = grenades.pouches ? grenades.pouches + " added" : "";
    } else if (c.kind === "aid") {
      var a = data.aid[c.i];
      if (!a) { what = "<em>Empty</em>"; label = "<b>Consumable</b>2 of one item"; }
      else {
        // Two pouches of the same item share what is left.
        var before = data.aid.slice(0, c.i).filter(function (x) { return x && x.id === a.id; }).length;
        var got = Math.max(0, Math.min(2, (data.fight ? left(a.id) : a.count) - before * 2));
        what = times(2, function (i) { return i < got ? art.pill : art.pill.replace("<svg", '<svg class="gone"'); });
        label = "<b>" + esc(a.name) + "</b>" + got + " of 2";
      }
    } else {
      extra = " free";
      what = "<em>" + (data.spare ? "+" : "Free") + "</em>";
      label = "<b>" + (data.spare ? "Add a pouch" : "Needs a pouch") + "</b>";
    }
    return '<div class="cell' + extra + (n === at ? " sel" : "") + '" data-cell="' + n + '"><div class="flap">' + flap + '</div><div class="what">' + what + '</div><div class="l">' + label + "</div></div>";
  }

  function drawRig() {
    var top = [], pouches = [];
    cells.forEach(function (c, n) {
      if (c.kind === "stimpak" || c.kind === "grenade" || c.kind === "aid") top.push(cell(c, n));
      else if (c.kind !== "rig") pouches.push(cell(c, n));
    });
    var lines = [], tight = pouches.length > 8 || top.length > 4, most = tight ? 5 : 4;
    while (top.length) lines.push('<div class="line top">' + top.splice(0, most).join("") + "</div>");
    // Even rows look better than a full one and a single pouch.
    var rows = Math.ceil(pouches.length / most), wide = Math.ceil(pouches.length / rows);
    while (pouches.length) lines.push('<div class="line">' + pouches.splice(0, wide).join("") + "</div>");
    var wear = '<button class="wear' + (at === 0 ? " sel" : "") + '" data-cell="0"><b>' + (data.rig ? esc(data.rig.name) : "No rig") + "</b><span>" +
      (data.rig ? many(data.pouches.length, "magazine pouch").replace("pouchs", "pouches") : "Choose one") + "</span></button>";
    var straps = '<div class="straps">' + svg("100 24", '<path d="M22 24C22 14 27 6 34 1H42C38 8 36 15 36 24M78 24C78 14 73 6 66 1H58C62 8 64 15 64 24M36 17H64M36 20H64"/>').replace("<svg", '<svg preserveAspectRatio="none"') + "</div>";
    $("#rig").innerHTML = "<h2>Rig</h2><div class=\"in\">" + wear + (data.rig ?
      '<div class="vest' + (tight ? " tight" : "") + '">' + straps + '<div class="body">' + times(9, function (i) { return '<div class="web" style="top:' + (5 + i * 11) + '%"></div>'; }) +
        lines.join("") + "</div></div>" :
      '<div class="none">Without a rig, a fight leaves you with<br>one spare magazine for each gun, one Stimpak and one grenade.</div>') + "</div>";
  }

  function drawChoices() {
    var c = cells[at], title = { rig: "Rigs you carry", magazine: "Magazines for", stimpak: "Stimpak pouch", grenade: "Grenade pouches", aid: "Consumable", free: "Add a pouch" }[c.kind];
    var note = {
      rig: "Magazine pouches / Stimpaks / grenades / consumable pouches. Rigs of one kind share their setup. A rig goes over any armor and doesn't show on your body.",
      magazine: "A pouch holds one magazine for a primary or two for a sidearm. Magazines over 40 rounds take two pouches." + (data.ammoHere === false ? " Their ammo can only be changed at a settlement." : ""),
      stimpak: "Holds " + many(data.stimpaks.most, "Stimpak") + ". It fills itself from your backpack after a fight.",
      grenade: "Hold " + many(data.grenades.most, "grenade") + " or mines, of whatever kind you have equipped. You can't throw more in one fight. They fill themselves from your backpack afterwards.",
      aid: "Holds two. In a fight you can use nothing else from your backpack. It fills itself after the fight.",
      free: data.spare ? "You carry " + many(data.spare, "rig pouch").replace("pouchs", "pouches") + ". It can come off again." : "You need a rig pouch for this. You carry none."
    }[c.kind];
    if (c.own === false) note += " R takes " + (c.kind === "stimpak" || c.kind === "grenade" ? "an added pouch" : "this pouch") + " off.";
    if (!data.limit && (c.kind === "aid" || c.kind === "stimpak")) note = "The limit on aid is off in the mod settings, so this does nothing now.";
    if (!data.grenades.limit && c.kind === "grenade") note = "The limit on grenades is off in the mod settings, so this does nothing now.";
    options = findOptions();
    var html = options.map(function (o, i) {
      return '<button class="opt' + (o.now ? " cur" : "") + (i === choice ? " sel" : "") + (o.off ? " off" : "") + '" data-opt="' + i + '"><span>' + esc(o.text) + "</span><span>" + esc(o.side) + "</span></button>";
    }).join("");
    if (c.kind === "rig" && !options.length) html = '<div class="note">You carry no rig.</div>';
    var list = $("#pick .list"), scroll = list ? list.scrollTop : 0;
    $("#pick").innerHTML = "<h2>" + title + '</h2><div class="in"><div class="list">' + html + '</div><div class="note">' + note + "</div></div>";
    $("#pick .list").scrollTop = scroll;
    $("[data-act=remove]").style.display = c.own === false && !data.fight ? "" : "none";
    $("[data-act=use]").style.display = $("#choice").style.display = options.length && !data.fight ? "" : "none";
  }

  function draw() { drawGuns(); drawRig(); drawChoices(); $(".fight").style.display = data.fight ? "" : "none"; }

  function current() { return Math.max(0, findOptions().map(function (o) { return !!o.now; }).indexOf(true)); }

  function select(n) {
    if (!Number.isInteger(n) || n < 0 || n >= cells.length) return;
    at = n;
    choice = current();
    draw();
    $("#pick .list").scrollTop = 0;
    show();
  }
  function choose(n) {
    if (n < 0 || n >= options.length || n === choice) return;
    choice = n;
    drawChoices();
  }
  function show() { var el = $(".opt.sel"); if (el) el.scrollIntoView({ block: "nearest" }); }

  var actions = {
    use: function () {
      var o = options[choice];
      if (!o || o.off || o.now && o.send[0] !== "gameWear") return;
      call(o.send[0], String(o.send[1]));
      // Putting something on finishes a moment later.
      if (o.send[0] === "gameWear") { clearTimeout(later); later = setTimeout(function () { call("gameRefresh"); }, 400); }
    },
    remove: function () {
      var c = cells[at];
      if (c.own === false && !data.fight) call("gameRemove", KIND[c.kind] + " " + (c.i || 0));
    },
    close: function () { call("gameClose"); }
  };

  window.showRig = function (json) {
    var old = data && cells[at], first = !data;
    data = JSON.parse(json);
    document.documentElement.style.setProperty("--g", data.color.join(","));
    findCells();
    // Stay on the same pouch. An added one appears at the end of its row, before the free places.
    var same = old ? cells.map(function (c) { return c.kind === old.kind && c.i === old.i; }).indexOf(true) : -1;
    at = same >= 0 ? same : first ? Math.min(1, cells.length - 1) : Math.min(at, cells.length - 1);
    choice = Math.min(current(), Math.max(0, findOptions().length - 1));
    draw();
    show();
  };

  document.addEventListener("click", function (e) {
    var b = e.target.closest("button, .cell");
    if (!b || !data) return;
    if (b.dataset.act) actions[b.dataset.act]();
    else if (b.dataset.cell) select(Number(b.dataset.cell));
    else if (b.dataset.opt) { choose(Number(b.dataset.opt)); actions.use(); }
  });
  // Only when the mouse itself moves. The arrow keys scroll the list under a still one.
  var mouse = "";
  document.addEventListener("mousemove", function (e) {
    var now = e.clientX + " " + e.clientY, o = e.target.closest && e.target.closest("[data-opt]");
    if (now === mouse) return;
    mouse = now;
    if (o) choose(Number(o.dataset.opt));
  });
  document.addEventListener("keydown", function (e) {
    var key = { 27: "close", 9: "close", 72: "close", 69: "use", 13: "use", 82: "remove" }[e.keyCode];
    var step = { 37: -1, 39: 1 }[e.keyCode], by = { 38: -1, 40: 1 }[e.keyCode];
    if (!key && !step && !by) return;
    e.preventDefault();
    if (key) { if (!e.repeat && (data || key === "close")) actions[key](); }
    else if (step && data) select(at + step);
    else if (data) { choose(choice + by); show(); }
  });
})();

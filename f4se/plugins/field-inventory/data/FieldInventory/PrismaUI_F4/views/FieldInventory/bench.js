"use strict";
// The workbenches and crafting stations. The game's own menu runs hidden underneath and keeps the rules (src/Bench.cpp).
// It calls showBench with
//   { station, title, color, guns: [{ index, name, slots, health }], gun, now, then, slots: [{ name, now, count }], slot,
//     mods: [{ name, about, fitted, loose, can, tagged, changes, perks: [{ id, name, rank, locked }], carried, makes }], mod,
//     needs: [{ name, have, need }], figure: { models, swaps }, effects, card: [[label, value, change]], repair, core }
// "guns" are what the station works on: weapons, armor, or the pieces of a power armor or a robot. "now" is the chosen
// one as it is and "then" with the chosen part on it, both as src/Items.h writes an item.
// At a station of the kind "recipes" the slots are kinds of things and the mods are recipes, and "then" is the product.
(function () {
  var $ = function (s) { return document.querySelector(s); }, esc = Items.esc;
  var data = null, open = false;
  var inMods = false;     // choosing a part, not a slot
  var at = -1;            // the chosen part
  var onlyReady = false, finding = false, find = "";
  var wantFitted = false; // after another slot or gun, start at the part that is on it
  var wantList = -1;      // the slot whose parts to list as soon as the game has them
  var homes = {};            // and where it lay on the gun as built, which the nodes are arranged by
  var places = {}, placesOf; // where each slot's part showed last, for the gun it was. A part being tried has no place of its own.
  var later = 0, refused = 0;

  function call(text) {
    if (window.gameBench) window.gameBench(text);
    // The game puts parts on its copy of the gun, and builds, a little later than it answers.
    clearTimeout(later);
    later = setTimeout(function () { if (open) window.gameBench("state"); }, 300);
  }

  // Gun mods name their parts "[Barrel] Standard". The slot beside it says the first half already.
  function short(name) { return name.replace(/^\[[^\]]*\]\s*(?=.)/, ""); }
  function slotName(name) { var m = /^\[([^\]]+)\]/.exec(name); return m ? m[1] : name; }

  function making() { return data.station === "recipes"; }
  function locked(mod) { return mod.perks.some(function (k) { return k.locked; }); }
  function ready(mod) { return mod.fitted || !locked(mod) && (mod.loose || mod.can); }
  function visible() {
    var text = find.toLowerCase(), out = [];
    data.mods.forEach(function (m, i) {
      if ((!onlyReady || ready(m)) && m.name.toLowerCase().indexOf(text) >= 0) out.push(i);
    });
    return out;
  }
  function fitted() {
    for (var i = 0; i < data.mods.length; i++) if (data.mods[i].fitted) return i;
    return data.mods.length ? 0 : -1;
  }

  // ---- the gun's numbers, and what the chosen part does to them
  function facts(gun) {
    var own = gun.kind === "Weapons" ? Items.numbers(gun) : gun.kind === "Armor" ? [["Damage Threshold", gun.armor]].concat(gun.typed) : [];
    if (data.station === "power") return own.concat([["Condition", Math.round(piece().health * 100) + "%"], ["Weight", Items.num(gun.weight)]], data.core < 0 ? [] : [["Fusion core", data.core + "%"]]);
    return own.concat(gun.extra || [], [["Weight", Items.num(gun.weight)], ["Value", gun.value]]).map(function (r) {
      var needed = /^(Strength|Endurance) (\d+)$/.exec(r[1]);
      return needed ? [needed[1], needed[2]] : r;
    });
  }
  function difference(before, after) {
    var a = /^(-?[\d.]+)(.*)$/.exec(before), b = /^(-?[\d.]+)(.*)$/.exec(after);
    if (String(before) === String(after)) return "";
    if (!a || !b || a[2] !== b[2]) return String(after);
    var by = Math.round((b[1] - a[1]) * 10) / 10;
    return (by > 0 ? "+" : "") + by + a[2];
  }
  // More is better, except for these.
  function worse(label, change) { return /^[+-]/.test(change) && /^(weight|noise|requires|strength|endurance)/i.test(label) === (change.charAt(0) === "+"); }

  function line(label, value, change) {
    // Long texts, such as the ammo, take the room of the change if there is none.
    if (!change && String(value).length > 8) return '<div class="kv long"><span>' + esc(label) + "</span><b>" + esc(value) + "</b></div>";
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + esc(value) + "</b><i" + (worse(label, change) ? ' class="worse"' : "") + ">" + esc(change) + "</i></div>";
  }

  function numbers() {
    if (!data.now) return data.card.map(function (r) { return line(r[0], r[1], r[2] ? (r[2] > 0 ? "+" : "") + Items.num(r[2]) : ""); }).join("");
    var then = inMods && data.then && data.mods[at] && !data.mods[at].fitted ? facts(data.then) : null, now = facts(data.now);
    var find = function (list, label) { return list.filter(function (r) { return r[0] === label; })[0]; };
    return now.map(function (r) {
      var other = then && find(then, r[0]);
      return line(r[0], r[1], other ? difference(r[1], other[1]) : "");
    }).join("") + (then || []).filter(function (r) { return !find(now, r[0]); }).map(function (r) { return line(r[0], "", String(r[1])); }).join("");
  }

  // ---- the parts for the chosen slot, with a column for each number that differs between them
  function columns() {
    var out = [];
    data.mods.forEach(function (m) { m.changes.forEach(function (c) { if (out.indexOf(c[0]) < 0) out.push(c[0]); }); });
    return ["Base damage", "Magazine", "Range", "Damage Threshold", "Energy Threshold", "Weight"].filter(function (c) { return out.indexOf(c) >= 0; }).slice(0, 3);
  }
  var SHORT = { "Base damage": "Damage", Magazine: "Rounds", "Damage Threshold": "Armor", "Energy Threshold": "Energy", Weight: "Wt" };

  function parts() {
    var cols = columns(), shown = visible();
    var style = ' style="--n:' + cols.length + '"';
    var head = '<div class="pick modhead mod"' + style + "><span>Mod</span>" + cols.map(function (c) { return "<span>" + (SHORT[c] || c) + "</span>"; }).join("") + "</div>";
    var lines = shown.map(function (i) {
      var m = data.mods[i];
      return '<button class="pick mod' + (inMods && i === at ? " sel" : "") + (m.fitted ? " fitted" : "") + (ready(m) ? "" : " off") + '" data-mod="' + i + '"' + style + '><span class="nm">' + esc(short(m.name)) + (m.tagged ? " *" : "") + "</span>" +
        cols.map(function (c) {
          var change = m.changes.filter(function (x) { return x[0] === c; })[0];
          return change ? "<span" + (worse(c, change[1]) ? ' class="worse"' : "") + ">" + esc(change[1]) + "</span>" : '<span class="none">-</span>';
        }).join("") + "</button>";
    }).join("") || '<div class="text">' + (data.mods.length ? "Nothing matches" : "No mods for this slot") + "</div>";
    var about = inMods && data.mods[at] ? data.mods[at].about : "";
    return head + '<div class="picks scroll">' + lines + "</div>" + (about ? '<div class="about">' + esc(about) + "</div>" : "");
  }

  function recipes() {
    return '<div class="pick modhead mod"><span>Item</span><span>Carried</span><span>Can make</span></div><div class="picks scroll">' + (visible().map(function (i) {
      var m = data.mods[i];
      return '<button class="pick mod' + (inMods && i === at ? " sel" : "") + (ready(m) ? "" : " off") + '" data-mod="' + i + '"><span class="nm">' + esc(m.name) + (m.tagged ? " *" : "") + "</span><span>" + m.carried + "</span><span>" + (ready(m) ? m.makes : "-") + "</span></button>";
    }).join("") || '<div class="text">' + (data.mods.length ? "Nothing matches" : "Nothing to make here") + "</div>") + "</div>" +
      (inMods && data.mods[at] && data.mods[at].about ? '<div class="about">' + esc(data.mods[at].about) + "</div>" : "");
  }

  // What the chosen recipe makes, once the game has switched to it.
  function product() { return making() && inMods && data.mod === at ? data.then : null; }

  function productFacts(i) {
    var effects = (data.effects[i.id] || []).map(function (e) {
      return [e.name, [e.size ? Items.num(e.size) : "", e.seconds ? "for " + Items.time(e.seconds) : ""].filter(Boolean).join(" ") || "Yes"];
    });
    var own = i.kind === "Weapons" ? Items.numbers(i) : i.kind === "Armor" ? [["Damage Threshold", i.armor]].concat(i.typed) : effects;
    return own.concat(i.extra || [], [["Carried", data.mods[at].carried], ["Weight", Items.num(i.weight)], ["Value", i.value]]).map(function (r) {
      return '<div class="kv"><span>' + esc(r[0]) + "</span><b>" + esc(r[1]) + "</b></div>";
    }).join("");
  }

  // The game's own drawing for a perk, from its interface files. Perks of mods may have none.
  var arts = {};
  function vaultBoy(id) {
    var file = "Components\\VaultBoys\\Perks\\PerkClip_" + (id || 0).toString(16) + ".swf", art = arts[file];
    if (!art && id && window.gameArt) { arts[file] = "asked"; window.gameArt(file); }
    if (!art || !art.draw) return "";
    return '<svg viewBox="' + art.box().join(" ") + '">' + art.draw("", 0) + "</svg>";
  }
  window.showArt = function (json) {
    var got = JSON.parse(json);
    try {
      if (got.file) arts[got.name] = window.readSwf(Uint8Array.from(atob(got.file), function (c) { return c.charCodeAt(0); }));
      else console.log("no drawing " + got.name);
    } catch (e) { console.log("drawing " + got.name + " can't be read: " + e.message); }
    if (open) draw();
  };

  function materials(list) {
    return list.map(function (n) {
      return '<div class="kv"><span>' + esc(n.name) + "</span><b" + (n.have < n.need ? ' class="short"' : "") + ">" + n.have + " / " + n.need + "</b></div>";
    }).join("");
  }

  function needs() {
    var mod = inMods && data.mods[at];
    if (!mod) return damaged() ? materials(data.repair) : "";
    if (mod.fitted) return '<div class="free">On it now</div>';
    // The game's list belongs to the part it has switched to, which may still be the one before.
    var list = mod.loose ? '<div class="free">You carry this mod</div>' : data.mod !== at ? "" : materials(data.needs);
    return list + mod.perks.map(function (k) {
      return '<div class="perk' + (k.locked ? " locked" : "") + '">' + vaultBoy(k.id) + "<b>" + esc(k.name) + "</b><span>" + (k.rank > 0 ? "Rank " + k.rank + " " : "") + (k.locked ? "needed" : "learned") + "</span></div>";
    }).join("");
  }

  // ---- the figure, and which of its places a piece belongs to
  var PLACES = [["head", "Head", 19, 5.6], ["body", "Torso", 1.4, 5.6], ["rarm", "Right arm", .2, 31.2], ["larm", "Left arm", 20.6, 31.2], ["rleg", "Right leg", .2, 36.4], ["lleg", "Left leg", 20.6, 36.4]];

  function piece() { return data.guns.filter(function (g) { return g.index === data.gun; })[0] || { name: "", slots: 0, health: 1 }; }
  function damaged() { return data.station === "power" && piece().health < 1; }
  function placeOf(p) {
    if (p.slots) return (p.slots >>> 11) & 1 ? "body" : (p.slots >>> 12) & 1 ? "larm" : (p.slots >>> 13) & 1 ? "rarm" : (p.slots >>> 14) & 1 ? "lleg" : (p.slots >>> 15) & 1 ? "rleg" : Items.covers(p, Items.HEAD) ? "head" : "";
    var n = (p.name || "").toLowerCase(), side = /left/.test(n) ? "l" : /right/.test(n) ? "r" : "";
    return /head|helm/.test(n) ? "head" : /torso|body|chest/.test(n) ? "body" : /arm|hand/.test(n) && side ? side + "arm" : /leg|foot/.test(n) && side ? side + "leg" : "";
  }
  function label(place) { return place[0] === "head" && data.station === "power" ? "Helmet" : place[1]; }
  function placeName() {
    if (data.station === "armor") {
      var worn = data.now || piece();
      if (Items.covers(worn, Items.OUTFIT)) return "Outfit";
      worn = placeOf(worn);
      return (PLACES.filter(function (p) { return p[0] === worn; })[0] || ["", "Armor"])[1];
    }
    var at = placeOf(piece()), place = PLACES.filter(function (p) { return p[0] === at; })[0];
    return place ? label(place) : piece().name || "Robot";
  }
  function stage() {
    var state = {}, tags = "";
    if (data.station !== "armor") PLACES.forEach(function (p) {
      var here = data.guns.filter(function (g) { return placeOf(g) === p[0]; })[0];
      if (!here) return;
      var hurt = here.health < .3, on = here.index === data.gun;
      state[p[0]] = on ? "on" : hurt ? "hurt" : "";
      tags += '<button class="limbtag' + (hurt ? " hurt" : on ? " on" : "") + '" data-gun="' + here.index + '" style="left:' + p[2] + "rem;top:" + p[3] + 'rem">' + label(p) +
        (data.station === "power" ? '<u><i style="width:' + Math.round(here.health * 100) + '%"></i></u>' : "") + "</button>";
    });
    return '<div class="stage">' + title() + '<div class="art" data-id="bench" data-model="figure">' + (data.station === "armor" ? Items.picture(data.now || {}) : Figures[data.station](state)) + "</div>" + tags + "</div>";
  }
  function title() {
    var turn = function (by, sign) { return data.guns.length > 1 ? '<button data-turn="' + by + '">' + sign + "</button>" : ""; };
    return '<div class="gunname">' + turn(-1, "&lt;") + esc(data.now ? data.now.name : piece().name) + turn(1, "&gt;") + "</div>";
  }

  function panel(id, title, body) { return '<div class="pan" id="' + id + '"><h2><span>' + esc(title) + '</span></h2><div class="in">' + body + "</div></div>"; }

  function keys() {
    var mod = data.mods[at], list;
    if (finding) list = [["Enter", "Done", "done"], ["Esc", "Clear", "clear"]];
    else if (making()) list = inMods ? [["E", "Make", "act"], ["T", mod && mod.tagged ? "Remove tag" : "Tag for search", "tag"], ["C", onlyReady ? "Show all" : "Only what I can make", "ready"], ["F", "Search", "find"], ["Tab", "Back", "back"]] :
      [["E", "Choose", "act"], ["P", "Game's menu", "own"], ["Tab", "Leave", "back"]];
    else if (inMods) list = [["E", mod && mod.loose ? "Attach mod" : "Build mod", "act"], ["T", mod && mod.tagged ? "Remove tag" : "Tag for search", "tag"], ["C", onlyReady ? "Show all" : "Only what I can build", "ready"], ["F", "Search", "find"], ["Tab", "Back", "back"]];
    else list = [["E", data.station === "weapon" ? "Choose part" : "Choose mod", "act"]].concat(data.guns.length > 1 ? [["< >", { weapon: "Other gun", armor: "Other armor" }[data.station] || "Other piece", "next"]] : [], damaged() ? [["R", "Repair", "repair"]] : [], [["P", "Game's menu", "own"], ["Tab", "Leave", "back"]]);
    $("#keys").innerHTML = (finding ? '<span class="ask">Search: ' + esc(find) + "_</span>" : "") + list.map(function (k) {
      return '<button data-act="' + k[2] + '"><b>' + esc(k[0]) + "</b>" + esc(k[1]) + "</button>";
    }).join("");
  }

  // ---- the weapon bench: the gun large, with a node for each slot set off from the part it names
  function bigGun() {
    return title() + '<div class="art gunart" data-id="bench" data-model="gun">' + Items.picture(data.now) + "</div>" +
      '<div id="spots"></div><div class="stats gunstats">' + numbers() + "</div>" +
      (inMods ? '<div class="col gunlist">' + panel("mods", slotName(data.slots[data.slot].name), parts()) + panel("needs", "Requires", needs()) + "</div>" : "");
  }

  function layout() {
    var box = $("#spots");
    if (!box || !data || !data.now) return;
    if (placesOf !== data.gun) { placesOf = data.gun; places = {}; homes = {}; }
    var trying = inMods && data.then && data.then.models.length;
    var rem = parseFloat(getComputedStyle(document.documentElement).fontSize), frame = $("#bench").getBoundingClientRect();
    var geo = Models.spots("bench"), width = frame.width, middle = 17.8 * rem;
    var nodes = data.slots.map(function (s, i) {
      var path = (trying && i === data.slot && s.tried) || s.part || s.spare || (/receiver/i.test(s.name) && data.now.models[0]), r = geo && path && geo.parts[path];
      if (r) places[s.name] = r;
      else if (geo) r = places[s.name];
      var across = function (u) { return geo.x - frame.left + u * geo.size; }, down = function (v) { return geo.y - frame.top + v * geo.size; };
      var node = { i: i, slot: s, rect: r && { left: across(r[0]), top: down(r[1]), right: across(r[2]), bottom: down(r[3]) } };
      // The line ends on the part's own outline, above or below it.
      if (r) node.ends = [{ x: across(r[4]), y: down(r[5]) }, { x: across(r[6]), y: down(r[7]) }];
      // A gun that PrismaUI draws over the page would cover a mark on it, so the line stops just short of the gun.
      if (r && !Models.inPage("bench")) node.ends = [{ x: across(r[4]), y: down(r[8]) - .4 * rem }, { x: across(r[6]), y: down(r[9]) + .4 * rem }];
      node.x = node.rect ? (node.rect.left + node.rect.right) / 2 : width * (i + .5) / data.slots.length;
      // What has no place on the gun goes below it.
      node.high = node.rect ? (node.rect.top + node.rect.bottom) / 2 - middle : 1e4;
      // Trying a part must not move the nodes about.
      if (trying && homes[s.name]) { node.x = homes[s.name].x; node.high = homes[s.name].high; }
      else homes[s.name] = { x: node.x, high: node.high };
      return node;
    });
    // Half above and half below, the higher parts above.
    var ordered = nodes.slice().sort(function (a, b) { return a.high - b.high; }), half = Math.ceil(ordered.length / 2);
    var rows = [ordered.slice(0, half), ordered.slice(half)], gap = .6 * rem, high = 3.7 * rem;
    var wide = Math.min(17 * rem, (width - gap * Math.max(0, half - 1)) / Math.max(1, half));
    var lines = "", hits = [], boxes = "";
    rows.forEach(function (row, below) {
      var top = (below ? 29.6 : 2.5) * rem;
      row.sort(function (a, b) { return a.x - b.x; });
      var edge = 0;
      row.forEach(function (n) { n.left = Math.max(edge, Math.min(n.x - wide / 2, width - wide)); edge = n.left + wide + gap; });
      edge = width;
      row.slice().reverse().forEach(function (n) { n.left = Math.min(n.left, edge - wide); edge = n.left - gap; });
      row.forEach(function (n) {
        var on = n.i === data.slot ? " on" : "", empty = !n.slot.part && n.slot.spare !== undefined && (!n.slot.now || /^(\[[^\]]*\]\s*)?(no|none)\b/i.test(n.slot.now));
        boxes += '<button class="node' + on + (empty ? " empty" : "") + '" data-node="' + n.i + '" style="left:' + n.left + "px;top:" + top + "px;width:" + wide + 'px"><i>' + esc(slotName(n.slot.name)) + "</i><span>" + esc(n.slot.now ? short(n.slot.now) : "Empty") + "</span></button>";
        if (!n.rect) return;
        var x = Math.min(n.ends[below].x, width), y = below ? Math.min(n.ends[below].y, top - .4 * rem) : Math.max(n.ends[below].y, top + high + .4 * rem);
        lines += '<g class="' + on + '" data-line="' + n.i + '"><line x1="' + x + '" y1="' + y + '" x2="' + (n.left + wide / 2) + '" y2="' + (below ? top : top + high) + '"/><circle cx="' + x + '" cy="' + y + '" r="' + .3 * rem + '"/></g>';
        hits.push({ i: n.i, on: on, rect: n.rect, area: (n.rect.right - n.rect.left) * (n.rect.bottom - n.rect.top) });
      });
    });
    // The smallest on top, so that a part on another can still be picked.
    hits.sort(function (a, b) { return b.area - a.area; });
    box.innerHTML = '<svg width="' + frame.width + '" height="' + frame.height + '">' + lines + "</svg>" + hits.map(function (h) {
      return '<button class="hit' + h.on + '" data-node="' + h.i + '" style="left:' + h.rect.left + "px;top:" + h.rect.top + "px;width:" + (h.rect.right - h.rect.left) + "px;height:" + (h.rect.bottom - h.rect.top) + 'px"></button>';
    }).join("") + boxes;
  }

  function draw() {
    if (!data) return;
    var scrolled = $("#slots .scroll"), top = scrolled ? scrolled.scrollTop : 0, list = $("#mods .scroll"), down = list ? list.scrollTop : 0;
    $("#station").textContent = data.title;
    var slot = data.slots[data.slot], slotLines = function (text) {
      return '<div class="scroll">' + data.slots.map(function (s, i) { return '<button class="slotline' + (i === data.slot ? " on" : "") + '" data-slot="' + i + '">' + text(s) + "</button>"; }).join("") + "</div>";
    };
    var slotText = function (s) { return "<i>" + esc(slotName(s.name)) + '</i><span class="nm2">' + esc(s.now ? short(s.now) : "Empty") + "</span>"; };
    var modsTitle = slot ? slotName(slot.name) : "Mods";
    if (making()) {
      var item = product();
      $("#bench").innerHTML = '<div class="cols recipes"><div class="pan" id="kinds" style="width:18rem"><h2><span>Kinds</span></h2><div class="in" id="slots">' + slotLines(function (s) { return "<span>" + esc(s.now || s.name) + "</span><b>" + s.count + "</b>"; }) + "</div></div>" +
        '<div class="pan" id="mods" style="width:39rem"><h2><span>' + esc(slot ? slot.now || slot.name : "") + '</span></h2><div class="in">' + recipes() + "</div></div>" +
        '<div class="col" style="width:27.5rem"><div><div class="art" data-id="bench" data-model="product">' + (item ? Items.picture(item) : "") + '</div><div class="numbers">' + (item ? productFacts(item) : "") + "</div></div>" + panel("needs", "Requires", needs()) + "</div></div>";
    } else if (!data.slots.length && !data.now) {
      // Something without a single slot still shows its name and the way to the next one.
      $("#bench").innerHTML = data.guns.length ? title() : '<div class="gunname">You carry nothing that can be modified here</div>';
    } else if (data.station !== "weapon") {
      $("#bench").innerHTML = '<div class="cols">' + stage() + '<div class="col" style="width:35rem">' + panel("slots", placeName(), slotLines(slotText)) + '<div class="pan" id="mods" style="flex:1"><h2><span>' + esc(modsTitle) + '</span></h2><div class="in">' + parts() + "</div></div></div>" +
        '<div class="col" style="width:22rem"><div class="numbers">' + numbers() + "</div>" + panel("needs", !inMods && damaged() ? "Repair" : "Requires", needs()) + "</div></div>";
    } else {
      $("#bench").innerHTML = bigGun();
    }
    if (data.now || data.slots.length) {
      if ($("#slots .scroll")) $("#slots .scroll").scrollTop = top;
      if ($("#mods .scroll")) $("#mods .scroll").scrollTop = down;
    }
    keys();
    layout();
    Models.draw();
  }

  function see(selector) { var el = $(selector); if (el) el.scrollIntoView({ block: "nearest" }); }

  // ---- choosing
  function toMod(i) {
    if (i === undefined || i < 0 || i === at && data.mod === at) return;
    at = i;
    call("mod " + i);
    draw();
    see(".mod.sel");
  }
  // A click on a part or its node lists what fits there.
  function choose(i) {
    if (i === data.slot) { if (!inMods) enterMods(); return; }
    toSlot(i);
    wantList = i;
  }
  function toSlot(i) {
    if (i < 0 || i >= data.slots.length || i === data.slot) return;
    leaveMods();
    data.slot = i;
    wantFitted = true;
    call("slot " + i);
    draw();
    see(".slotline.on");
  }
  function enterMods() {
    if (inMods || !data.mods.length) return;
    inMods = true;
    var shown = visible(), start = fitted();
    toMod(shown.indexOf(start) >= 0 ? start : shown[0]);
    draw();
  }
  function leaveMods() {
    if (!inMods) return;
    inMods = finding = false;
    find = "";
    at = -1;
    call("revert");
  }
  function toGun(index) {
    if (index === data.gun) return;
    leaveMods();
    data.gun = index;
    wantFitted = true;
    call("gun " + index);
  }
  function turn(by) {
    var n = data.guns.length;
    if (n < 2) return;
    var place = data.guns.map(function (g) { return g.index; }).indexOf(data.gun);
    toGun(data.guns[(place + by + n) % n].index);
  }
  function refilter() {
    var shown = visible();
    if (shown.length && shown.indexOf(at) < 0) toMod(shown[0]);
    draw();
  }

  var actions = {
    act: function () {
      if (!inMods) { enterMods(); return; }
      var mod = data.mods[at];
      if (!mod || mod.fitted || visible().indexOf(at) < 0) return;
      if (locked(mod)) window.showRefusal("You don't have the perk this needs");
      else call("build");
    },
    tag: function () { if (inMods && data.mods[at]) call("tag"); },
    ready: function () { onlyReady = !onlyReady; refilter(); },
    find: function () { finding = true; draw(); },
    done: function () { finding = false; draw(); },
    clear: function () { finding = false; find = ""; draw(); },
    next: function () { turn(1); },
    repair: function () { if (!inMods && damaged()) call("repair"); },
    own: function () { if (window.gameBench) window.gameBench("own"); },
    back: function () {
      if (inMods) { leaveMods(); draw(); }
      else if (window.gameBench) window.gameBench("close");
    }
  };

  window.showBench = function (json) {
    var old = data;
    data = JSON.parse(json);
    document.documentElement.style.setProperty("--g", data.color.join(","));
    if (!open) { open = true; inMods = finding = onlyReady = false; find = ""; at = -1; Models.watch(); if (data.slot < 0 && data.slots.length) { call("slot 0"); return; } }
    if (old && wantFitted) { wantFitted = false; at = -1; }
    if (at >= data.mods.length) at = data.mods.length - 1;
    if (inMods && at < 0) inMods = false;
    draw();
    if (wantList === data.slot) { wantList = -1; enterMods(); }
  };
  window.showRefusal = function (text) {
    $("#refusal").textContent = text;
    $("#refusal").style.display = "";
    clearTimeout(refused);
    refused = setTimeout(function () { $("#refusal").style.display = "none"; }, 4000);
  };
  window.onClose = function () {
    open = false;
    clearTimeout(later);
    clearTimeout(refused);
    $("#refusal").style.display = "none";
    Models.hide();
  };

  Models.use({
    // The chosen part shows on the gun before it is built.
    item: function (what) {
      if (!data) return null;
      if (what === "product") return product();
      if (what === "figure") {
        // A robot is put together from its skeleton's places. People and suits of armor stand in them already.
        var robot = data.station === "robot";
        return data.figure && { kind: robot ? "Armor" : "Figure", models: data.figure.models, swaps: data.figure.swaps, standing: robot, built: robot };
      }
      var trying = inMods && data.then && data.then.models.length, gun = trying ? data.then : data.now;
      if (data.station !== "weapon" || !gun) return gun;
      return Object.assign({}, gun, { also: data.slots.map(function (s) { return s.spare; }).filter(Boolean), stays: data.gun, trying: !!trying });
    },
    placed: layout,
    open: function () { return open; },
    color: function () { return data ? data.color : [18, 255, 21]; }
  });

  document.addEventListener("click", function (e) {
    if (!open || !data) return;
    var hit = function (name) { var el = e.target.closest("[data-" + name + "]"); return el && el.dataset[name]; };
    var act = hit("act"), slot = hit("slot"), mod = hit("mod"), by = hit("turn"), gun = hit("gun"), node = hit("node");
    if (act) actions[act]();
    else if (node) choose(Number(node));
    else if (slot) toSlot(Number(slot));
    else if (by) turn(Number(by));
    else if (gun) toGun(Number(gun));
    else if (mod) {
      // The first click chooses, the second builds.
      if (inMods && Number(mod) === at) actions.act();
      else { inMods = true; toMod(Number(mod)); }
    }
  });
  // The part, its line and its node light up together.
  document.addEventListener("mouseover", function (e) {
    if (!open) return;
    var over = e.target.closest("[data-node]"), id = over && over.dataset.node;
    document.querySelectorAll("#spots [data-node],#spots [data-line]").forEach(function (el) {
      el.classList.toggle("hot", id !== null && (el.dataset.node || el.getAttribute("data-line")) === id);
    });
  });
  document.addEventListener("keydown", function (e) {
    if (!open || !data) return;
    var k = e.keyCode;
    if (finding) {
      e.preventDefault();
      if (k === 13) actions.done();
      else if (k === 27 || k === 9) actions.clear();
      else if (k === 8) { find = find.slice(0, -1); refilter(); }
      else if (k === 32 || k >= 48 && k <= 90) { find += String.fromCharCode(k).toLowerCase(); refilter(); }
      return;
    }
    if (k === 38 || k === 40) {
      e.preventDefault();
      if (!inMods) toSlot(data.slot + k - 39);
      else { var shown = visible(); toMod(shown[shown.indexOf(at) + k - 39]); }
      return;
    }
    if (k === 37 || k === 39) {
      e.preventDefault();
      if (!e.repeat && !inMods) turn(k - 38);
      return;
    }
    var name = inMods ? { 69: "act", 13: "act", 84: "tag", 67: "ready", 70: "find", 9: "back", 27: "back" }[k] : { 69: "act", 13: "act", 80: "own", 82: "repair", 9: "back", 27: "back" }[k];
    if (name) { e.preventDefault(); if (!e.repeat) actions[name](); }
  });
})();

"use strict";
// The workbenches and crafting stations. The game's own menu runs hidden underneath and keeps the rules (src/Bench.cpp).
// It calls showBench with
//   { station, title, color, guns: [{ index, name, slots, health }], gun, now, then, slots: [{ name, now, count }], slot,
//     mods: [{ name, misfit, about, fitted, loose, can, tagged, changes, perks: [{ id, name, rank, locked }], carried, makes }], mod,
//     needs: [{ name, have, need }], figure: { models, swaps }, effects, card: [[label, value, change]], repair, core }
// "guns" are what the station works on: weapons, armor, or the pieces of a power armor or a robot. "now" is the chosen
// one as it is and "then" with the chosen part on it, both as src/Items.h writes an item.
// At a station of the kind "recipes" the slots are kinds of things and the mods are recipes, and "then" is the product.
(function () {
  var $ = function (s) { return document.querySelector(s); }, esc = Items.esc;
  var data = null, open = false;
  var inMods = false;     // choosing a part, not a slot
  var picking = -1;       // choosing another gun or piece of armor: the place in the list, else -1
  var resting = 0, pointed = -1; // the wait before the part under the mouse goes on the gun, and which it is
  var asked = -1, previewing = 0;  // the one the game was last asked for, and the wait before the next
  var at = -1;            // the chosen part
  var onlyReady = false, finding = false, find = "";
  var wantFitted = false; // after another slot or gun, start at the part that is on it
  var wantList = -1;      // the slot whose parts to list as soon as the game has them
  var homes = {};            // and where it lay on the gun as built, which the nodes are arranged by
  var hover = null, lighting = 0, glow = "";  // the slot under the mouse, and the part that glows for it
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
  function passes(m) { return !m.misfit && (!onlyReady || ready(m)) && m.name.toLowerCase().indexOf(find.toLowerCase()) >= 0; }
  function visible() {
    var out = [], seen = [];
    data.mods.forEach(function (m, i) {
      if (m.also) return;
      if (!m.group) { if (passes(m)) out.push(i); return; }
      if (seen.indexOf(m.group) >= 0) return;
      seen.push(m.group);
      var shown = lengthsOf(m.group);
      if (shown.length) out.push(standing(shown));
    });
    return out;
  }
  function fitted() {
    for (var i = 0; i < data.mods.length; i++) if (data.mods[i].fitted) break;
    if (i === data.mods.length) return data.mods.length ? 0 : -1;
    var group = data.mods[i].group || data.mods[i].also, shown = group ? lengthsOf(group) : [];
    return shown.length ? standing(shown) : i;
  }

  // ---- adjustable stocks. Each length is a part of its own, and lengths.json says which belong together:
  // [{ name, mods: [{ mod: "file.esp|00ABCD", label }], also: ["file.esp|00ABCD"] }]. They are listed as one, with a
  // picker under it. "also" are older versions of the stock: never listed, but a gun may carry one.
  var groups = [], groupsFrom = "";
  function keyOf(text) { var at = String(text).split("|"); return at[0].toLowerCase() + "|" + parseInt(at[1], 16); }
  function group() {
    if ((data.lengths || "") !== groupsFrom) {
      groupsFrom = data.lengths || "";
      groups = [];
      try {
        groups = JSON.parse(groupsFrom || "[]").map(function (g) {
          return { name: g.name, mods: g.mods.map(function (m) { return { key: keyOf(m.mod), label: m.label }; }), also: (g.also || []).map(keyOf) };
        });
      } catch (e) { console.log("lengths.json can't be read: " + e.message); }
    }
    data.mods.forEach(function (m) {
      if (!m.key) return;
      var key = keyOf(m.key);
      groups.forEach(function (g) {
        if (g.also.indexOf(key) >= 0) m.also = g;
        g.mods.forEach(function (one, n) { if (one.key === key) { m.group = g; m.order = n; m.label = one.label; } });
      });
    });
    // Without a listed length there is nothing to stand for an older version, so it stays in the list.
    data.mods.forEach(function (m) { if (m.also && !lengthsIn(m.also).length) delete m.also; });
  }
  function lengthsIn(g) {
    return data.mods.map(function (m, i) { return i; }).filter(function (i) { return data.mods[i].group === g; })
      .sort(function (a, b) { return data.mods[a].order - data.mods[b].order; });
  }
  function lengthsOf(g) { return lengthsIn(g).filter(function (i) { return passes(data.mods[i]); }); }
  // The one the row stands for: the one being looked at, else the one on the gun, else the longest.
  function standing(shown) {
    if (inMods && shown.indexOf(at) >= 0) return at;
    var on = shown.filter(function (i) { return data.mods[i].fitted; })[0];
    return on === undefined ? shown[shown.length - 1] : on;
  }
  function has(g) { return data.mods.some(function (m) { return (m.group === g || m.also === g) && m.fitted; }); }
  function picker(i) {
    var g = data.mods[i].group, shown = g ? lengthsOf(g) : [];
    if (!inMods || i !== at || shown.length < 2) return "";
    // A gun with an older version has none of these lengths, so none is marked until another is chosen.
    var older = data.mods.some(function (m) { return m.also === g && m.fitted; }) && i === shown[shown.length - 1];
    return '<div class="lengths"><span>Length</span>' + shown.map(function (j) {
      return '<button data-len="' + j + '"' + (j === i && !older ? ' class="on"' : "") + ">" + esc(data.mods[j].label) + "</button>";
    }).join("") + "</div>";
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

  var NARROW = { "Damage Threshold": "Armor", "Energy Threshold": "Energy", "Endurance (full set)": "Set endur.", "Of which blast": "Blast" };
  function line(label, value, change) {
    // Long texts, such as the ammo, take the room of the change if there is none.
    // The stats under the model are narrow.
    var narrow = listed();
    if (narrow) label = NARROW[label] || label;
    if (!change && String(value).length > (narrow ? 6 : 8)) return '<div class="kv long"><span>' + esc(label) + "</span><b>" + esc(value) + "</b></div>";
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
    // The benches show what a part changes in the stats alone.
    if (listed()) return out;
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
      return '<button class="pick mod' + (inMods && i === at ? " sel" : "") + (m.fitted || m.group && has(m.group) ? " fitted" : "") + (ready(m) ? "" : " off") + '" data-mod="' + i + '"' + style + '><span class="nm">' + esc(m.group ? m.group.name : short(m.name)) + (m.tagged ? " *" : "") + "</span>" +
        cols.map(function (c) {
          var change = m.changes.filter(function (x) { return x[0] === c; })[0];
          return change ? "<span" + (worse(c, change[1]) ? ' class="worse"' : "") + ">" + esc(change[1]) + "</span>" : '<span class="none">-</span>';
        }).join("") + "</button>" + picker(i);
    }).join("") || '<div class="text">' + (data.mods.length ? "Nothing matches" : "No mods for this slot") + "</div>";
    var about = inMods && data.mods[at] ? data.mods[at].about : "";
    var left = data.mods.filter(function (m) { return m.misfit; }).length;
    return head + '<div class="picks scroll">' + lines + "</div>" + (left ? '<div class="misfits">' + left + " not shown: " + (left > 1 ? "they don't" : "it doesn't") + " fit the other parts on this gun</div>" : "") + (about ? '<div class="about">' + esc(about) + "</div>" : "");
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
    // A free mod still gets one entry, "None" with nothing needed.
    return list.filter(function (n) { return n.need > 0; }).map(function (n) {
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
    // Where the list is beside the model, the armor bench needs no arrows.
    var turn = function (by, sign) { return data.guns.length > 1 && data.station !== "armor" ? '<button data-turn="' + by + '">' + sign + "</button>" : ""; };
    return '<div class="gunname">' + turn(-1, "&lt;") + esc(data.now ? data.now.name : piece().name) + turn(1, "&gt;") + "</div>";
  }

  function panel(id, title, body) { return '<div class="pan" id="' + id + '"><h2><span>' + esc(title) + '</span></h2><div class="in">' + body + "</div></div>"; }

  function keys() {
    var mod = data.mods[at], list;
    if (finding) list = [["Enter", "Done", "done"], ["Esc", "Clear", "clear"]];
    else if (making()) list = inMods ? [["E", "Make", "act"], ["T", mod && mod.tagged ? "Remove tag" : "Tag for search", "tag"], ["C", onlyReady ? "Show all" : "Only what I can make", "ready"], ["F", "Search", "find"], ["Esc", "Back", "back"], ["Tab", "Leave", "leave"]] :
      [["E", "Choose", "act"], ["P", "Game's menu", "own"], ["Tab", "Leave", "back"]];
    else if (picking >= 0) list = [["E", data.station === "armor" ? "Choose armor" : "Choose gun", "act"], ["Tab", "Leave", "back"]];
    else if (inMods) list = [["E", mod && mod.loose ? "Attach mod" : "Build mod", "act"]].concat(mod && mod.group && lengthsOf(mod.group).length > 1 ? [["< >", "Length", "longer"]] : [], [["T", mod && mod.tagged ? "Remove tag" : "Tag for search", "tag"], ["C", onlyReady ? "Show all" : "Only what I can build", "ready"], ["F", "Search", "find"]], listed() ? [["Tab", "Back", "back"]] : [["Esc", "Back", "back"], ["Tab", "Leave", "leave"]]);
    else list = [["E", data.station === "weapon" ? "Choose part" : "Choose mod", "act"]].concat(data.guns.length > 1 ? [["< >", { weapon: "Other gun", armor: "Other armor" }[data.station] || "Other piece", "next"]] : [], damaged() ? [["R", "Repair", "repair"]] : [], [["P", "Game's menu", "own"], ["Tab", listed() && data.guns.length > 1 ? (data.station === "armor" ? "Armor" : "Guns") : "Leave", "back"]]);
    // A bench that was opened standing has no way out of the game's menu, so it isn't offered.
    if (data.standing) list = list.filter(function (k) { return k[2] !== "own"; });
    $("#keys").innerHTML = (finding ? '<span class="ask">Search: ' + esc(find) + "_</span>" : "") + list.map(function (k) {
      return '<button data-act="' + k[2] + '"><b>' + esc(k[0]) + "</b>" + esc(k[1]) + "</button>";
    }).join("");
  }

  // ---- the weapon and armor benches: the model large, a list beside it of what to work on, then of its slots, then of
  // the mods for one. At the weapon bench each part of the gun picks its slot too.
  function listed() { return data.station === "weapon" || data.station === "armor"; }
  function bigGun() {
    var armor = data.station === "armor";
    var rows = data.slots.map(function (s, i) {
      return '<button class="slotline' + (i === data.slot ? " on" : "") + '" data-node="' + i + '"><i>' + esc(slotName(s.name)) + '</i><span class="nm2">' + esc(!s.now || /select me$/i.test(s.now) ? "None" : short(s.now)) + "</span></button>";
    }).join("");
    var guns = data.guns.map(function (g, i) {
      return '<button class="slotline' + (i === picking ? " on" : "") + '" data-gun="' + g.index + '"><span class="nm2">' + esc(g.name) + "</span></button>";
    }).join("");
    var side = picking >= 0 ? panel("slots", armor ? "Armor" : "Guns", '<div class="scroll">' + guns + "</div>") : inMods ? '<button class="slotline gunback" data-act="back">&lt; All parts</button>' + panel("mods", slotName(data.slots[data.slot].name), parts()) :
      panel("slots", "Parts", '<div class="scroll">' + rows + "</div>");
    var model = armor ? '<div class="art suitart" data-id="bench" data-model="figure">' + Items.picture(data.now || {}) + "</div>" :
      '<div class="art gunart" data-id="bench" data-model="gun">' + Items.picture(data.now) + '</div><div id="spots"></div>';
    var wanted = inMods ? '<div class="gunneeds">' + panel("needs", "Requires", needs()) + "</div>" : "";
    var stats = '<div class="gunstats">' + panel("nums", "Stats", '<div class="numbers">' + numbers() + "</div>") + "</div>";
    // A person is tall and narrow, so at the armor bench both go in a column on the right. A gun is wide.
    return title() + model + '<div class="gunside">' + side + "</div>" +
      (armor ? '<div class="gunright">' + stats + wanted + "</div>" : wanted + stats);
  }

  function layout() {
    var box = $("#spots");
    if (!box || !data || !data.now) return;
    if (placesOf !== data.gun) { placesOf = data.gun; places = {}; }
    var trying = inMods && data.then && data.then.models.length;
    var rem = parseFloat(getComputedStyle(document.documentElement).fontSize), frame = $("#bench").getBoundingClientRect();
    var geo = Models.spots("bench"), hits = [];
    data.slots.forEach(function (s, i) {
      var path = (trying && i === data.slot && s.tried) || s.part || s.spare || (/receiver/i.test(s.name) && data.now.models[0]), r = geo && path && geo.parts[path];
      if (r) places[s.name] = r;
      else if (geo) r = places[s.name];
      var on = (i === data.slot ? " on" : "") + (Models.glows("bench", path) ? " glows" : "") + (String(i) === hover ? " hot" : "");
      if (!r) return;
      var rect = { left: geo.x - frame.left + r[0] * geo.size, top: geo.y - frame.top + r[1] * geo.size, width: (r[2] - r[0]) * geo.size, height: (r[3] - r[1]) * geo.size };
      // Where nothing is fitted there is nothing to light up, so no box either.
      var there = (trying && i === data.slot && s.tried) || s.part || (s.spare === undefined && /receiver/i.test(s.name));
      hits.push({ i: i, on: there ? on : " empty", rect: rect, area: rect.width * rect.height });
    });
    // The smallest on top, so that a part on another can still be picked.
    hits.sort(function (a, b) { return b.area - a.area; });
    box.innerHTML = hits.map(function (h) {
      return '<button class="hit' + h.on + '" data-node="' + h.i + '" style="left:' + h.rect.left + "px;top:" + h.rect.top + "px;width:" + h.rect.width + "px;height:" + h.rect.height + 'px"></button>';
    }).join("");
  }

  function draw() {
    if (!data) return;
    var scrolled = $("#slots .scroll"), top = scrolled ? scrolled.scrollTop : 0, list = $("#mods .scroll"), down = list ? list.scrollTop : 0;
    $("#station").textContent = data.title;
    var slot = data.slots[data.slot], slotLines = function (text) {
      return '<div class="scroll">' + data.slots.map(function (s, i) { return '<button class="slotline' + (i === data.slot ? " on" : "") + '" data-slot="' + i + '">' + text(s) + "</button>"; }).join("") + "</div>";
    };
    var slotText = function (s) { return "<i>" + esc(slotName(s.name)) + '</i><span class="nm2">' + esc(!s.now || /select me$/i.test(s.now) ? "None" : short(s.now)) + "</span>"; };
    var modsTitle = slot ? slotName(slot.name) : "Mods";
    if (making()) {
      var item = product();
      $("#bench").innerHTML = '<div class="cols recipes"><div class="pan" id="kinds" style="width:18rem"><h2><span>Kinds</span></h2><div class="in" id="slots">' + slotLines(function (s) { return "<span>" + esc(s.now || s.name) + "</span><b>" + s.count + "</b>"; }) + "</div></div>" +
        '<div class="pan" id="mods" style="width:39rem"><h2><span>' + esc(slot ? slot.now || slot.name : "") + '</span></h2><div class="in">' + recipes() + "</div></div>" +
        '<div class="col" style="width:27.5rem"><div><div class="art" data-id="bench" data-model="product">' + (item ? Items.picture(item) : "") + '</div><div class="numbers">' + (item ? productFacts(item) : "") + "</div></div>" + panel("needs", "Requires", needs()) + "</div></div>";
    } else if (!data.slots.length && !data.now) {
      // Something without a single slot still shows its name and the way to the next one.
      $("#bench").innerHTML = data.guns.length ? title() : '<div class="gunname">You carry nothing that can be modified here</div>';
    } else if (!listed()) {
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
    if (picking >= 0) see(".slotline.on");
  }

  function see(selector) { var el = $(selector); if (el) el.scrollIntoView({ block: "nearest" }); }

  // ---- choosing
  function toMod(i, still) {
    clearTimeout(resting);
    pointed = -1;
    if (i === undefined || i < 0 || i === at && data.mod === at) return;
    at = i;
    call("mod " + i);
    draw();
    // Under the mouse the list stays where it is.
    if (!still) see(".mod.sel");
  }
  // The part or recipe under the mouse is shown, after a moment, so that going down the list doesn't load every one.
  function pointMod(i) {
    if (i === pointed) return;
    clearTimeout(resting);
    pointed = i;
    document.querySelectorAll(".pick.mod[data-mod]").forEach(function (el) { el.classList.toggle("sel", Number(el.dataset.mod) === i); });
    if (inMods && i === at) return;  // back on the one that is shown: the one passed over isn't loaded
    resting = setTimeout(function () { if (open && !finding) { inMods = true; toMod(i, true); } }, 150);
  }
  // A click on a part or its node lists what fits there.
  function choose(i) {
    picking = -1;  // a part on the gun was clicked while the guns were listed
    if (i === data.slot && !inMods) draw();
    if (i === data.slot) { if (!inMods) enterMods(); return; }
    toSlot(i);
    wantList = i;
  }
  function toSlot(i) {
    if (i < 0 || i >= data.slots.length || i === data.slot) return;
    leaveMods();
    data.slot = i;
    data.mods = [];  // the rows of the last place can't be clicked while the game answers
    at = -1;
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
    clearTimeout(resting);
    pointed = -1;
    if (!inMods) return;
    inMods = finding = false;
    find = "";
    at = -1;
    call("revert");
  }
  function ask(index) {
    if (index === asked) return;
    asked = index;
    leaveMods();
    wantFitted = true;
    call("gun " + index);
  }
  function toGun(index) {
    picking = -1;
    clearTimeout(previewing);
    if (index === asked) draw();
    else ask(index);
  }
  // In the list, what is under the mouse or the arrows shows on the right. It waits a moment, so that going down the
  // list doesn't load every one on the way.
  function point(i) {
    if (i === picking) return;
    picking = i;
    document.querySelectorAll(".slotline[data-gun]").forEach(function (el, n) { el.classList.toggle("on", n === i); });
    clearTimeout(previewing);
    previewing = setTimeout(function () { if (open && picking >= 0) ask(data.guns[picking].index); }, 150);
  }
  function turn(by) {
    var n = data.guns.length;
    if (n < 2) return;
    var place = data.guns.map(function (g) { return g.index; }).indexOf(asked);
    toGun(data.guns[(place + by + n) % n].index);
  }
  function refilter() {
    var shown = visible();
    if (shown.length && shown.indexOf(at) < 0) toMod(shown[0]);
    draw();
  }

  // To the next length of the stock that is looked at. The hint in the bar goes round, the arrows stop at the ends.
  function stretch(by, round) {
    var mod = data.mods[at];
    if (!inMods || !mod || !mod.group) return;
    var shown = lengthsOf(mod.group), to = shown.indexOf(at) + by;
    if (round) to = (to + shown.length) % shown.length;
    if (shown[to] !== undefined) toMod(shown[to]);
  }

  var actions = {
    act: function () {
      if (picking >= 0) { toGun(data.guns[picking].index); return; }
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
    longer: function () { stretch(1, true); },
    repair: function () { if (!inMods && damaged()) call("repair"); },
    own: function () { if (window.gameBench) window.gameBench("own"); },
    back: function () {
      if (inMods) { leaveMods(); draw(); }
      else if (picking < 0 && listed() && data.guns.length > 1) {
        picking = Math.max(0, data.guns.map(function (g) { return g.index; }).indexOf(data.gun));
        draw();
      }
      else actions.leave();
    },
    leave: function () { if (window.gameBench) window.gameBench("close"); }
  };

  window.showBench = function (json) {
    var old = data;
    data = JSON.parse(json);
    group();
    asked = data.gun;
    document.documentElement.style.setProperty("--g", data.color.join(","));
    if (picking >= data.guns.length) picking = data.guns.length - 1;
    if (!open) { open = true; inMods = finding = onlyReady = false; picking = -1; find = ""; at = -1; Models.watch(); if (data.slot < 0 && data.slots.length) { call("slot 0"); return; } }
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
    clearTimeout(lighting);
    hover = null;
    glow = "";
    open = false;
    clearTimeout(previewing);
    clearTimeout(resting);
    pointed = -1;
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
      return Object.assign({}, gun, { also: data.slots.map(function (s) { return s.spare; }).filter(Boolean), stays: data.gun, trying: !!trying, glow: glow });
    },
    placed: layout,
    open: function () { return open; },
    color: function () { return data ? data.color : [18, 255, 21]; }
  });

  document.addEventListener("click", function (e) {
    if (!open || !data) return;
    var hit = function (name) { var el = e.target.closest("[data-" + name + "]"); return el && el.dataset[name]; };
    var act = hit("act"), slot = hit("slot"), mod = hit("mod"), by = hit("turn"), gun = hit("gun"), node = hit("node"), len = hit("len");
    // Like a click on a part, one on a length builds it.
    if (len) { toMod(Number(len), true); actions.act(); }
    else if (act) actions[act]();
    else if (node) choose(Number(node));
    else if (slot) toSlot(Number(slot));
    else if (by) turn(Number(by));
    else if (gun) toGun(Number(gun));
    else if (mod) {
      // The mouse has shown it already, so one click builds it.
      inMods = true;
      toMod(Number(mod), true);
      actions.act();
    }
  });
  // The part under the mouse, or named by the row under it, glows. It waits a moment, so that moving down the list
  // doesn't load a gun for each row on the way.
  function light(id) {
    if (id === hover) return;
    hover = id;
    clearTimeout(lighting);
    lighting = setTimeout(function () {
      if (!open || !data || data.station !== "weapon") return;
      var s = hover === null ? null : data.slots[hover];
      var part = !s ? "" : (inMods && Number(hover) === data.slot && s.tried) || s.part || (s.spare === undefined && /receiver/i.test(s.name) && data.now ? data.now.models[0] : "") || "";
      if (part === glow) return;
      glow = part;
      Models.draw();
    }, 120);
  }
  // Only a mouse that moves points: a list drawn again under a resting one doesn't.
  document.addEventListener("mousemove", function (e) {
    if (!open || !data) return;
    var row = e.target.closest(".slotline[data-gun]"), part = e.target.closest(".pick.mod[data-mod]");
    if (row && picking >= 0) point(data.guns.map(function (g) { return g.index; }).indexOf(Number(row.dataset.gun)));
    if (part && !finding) pointMod(Number(part.dataset.mod));
  });
  // The part on the gun and its row light up together.
  document.addEventListener("mouseover", function (e) {
    if (!open) return;
    var over = e.target.closest("[data-node]"), id = over ? over.dataset.node : null;
    light(id);
    document.querySelectorAll("#bench [data-node]").forEach(function (el) {
      el.classList.toggle("hot", id !== null && el.dataset.node === id);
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
    if (picking >= 0) {
      e.preventDefault();
      if (k === 38 || k === 40) { point(Math.max(0, Math.min(data.guns.length - 1, picking + k - 39))); see(".slotline.on"); }
      else if (!e.repeat && (k === 69 || k === 13)) actions.act();
      else if (!e.repeat && (k === 9 || k === 27)) actions.back();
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
      if (!e.repeat) { if (inMods) stretch(k - 38); else turn(k - 38); }
      return;
    }
    // Tab closes a station that has no list to go back to, from wherever it is.
    if (k === 9 && !listed()) { e.preventDefault(); if (!e.repeat) actions.leave(); return; }
    var name = inMods ? { 69: "act", 13: "act", 84: "tag", 67: "ready", 70: "find", 9: "back", 27: "back" }[k] : { 69: "act", 13: "act", 80: "own", 82: "repair", 9: "back", 27: "back" }[k];
    if (name) { e.preventDefault(); if (!e.repeat) actions[name](); }
  });
})();

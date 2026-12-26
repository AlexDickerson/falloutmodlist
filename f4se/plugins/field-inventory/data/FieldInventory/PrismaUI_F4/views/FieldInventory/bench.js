"use strict";
// The weapon workbench. The game's own menu runs hidden underneath and keeps the rules (src/Bench.cpp). It calls showBench with
//   { color, guns: [{ index, name }], gun, now, then, slots: [{ name, now }], slot,
//     mods: [{ name, about, fitted, loose, can, tagged, changes, perks: [{ name, rank, locked }] }], mod, needs: [{ name, have, need }] }
// "now" is the gun as it is and "then" with the chosen part on it, both as src/Items.h writes an item.
(function () {
  var $ = function (s) { return document.querySelector(s); }, esc = Items.esc;
  var data = null, open = false;
  var inMods = false;     // choosing a part, not a slot
  var at = -1;            // the chosen part
  var onlyReady = false, finding = false, find = "";
  var wantFitted = false; // after another slot or gun, start at the part that is on it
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
    return Items.numbers(gun).concat(gun.extra || [], [["Weight", Items.num(gun.weight)], ["Value", gun.value]]).map(function (r) {
      var strength = /^Strength (\d+)$/.exec(r[1]);
      return strength ? ["Strength", strength[1]] : r;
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
  function worse(label, change) { return /^[+-]/.test(change) && /^(weight|noise|requires|strength)/i.test(label) === (change.charAt(0) === "+"); }

  function numbers() {
    var then = inMods && data.then && data.mods[at] && !data.mods[at].fitted ? facts(data.then) : null, now = facts(data.now);
    var line = function (label, value, change) {
      // Long texts, such as the ammo, take the room of the change if there is none.
      if (!change && String(value).length > 8) return '<div class="kv long"><span>' + esc(label) + "</span><b>" + esc(value) + "</b></div>";
      return '<div class="kv"><span>' + esc(label) + "</span><b>" + esc(value) + "</b><i" + (worse(label, change) ? ' class="worse"' : "") + ">" + esc(change) + "</i></div>";
    };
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
    return ["Base damage", "Magazine", "Range", "Weight"].filter(function (c) { return out.indexOf(c) >= 0; }).slice(0, 3);
  }
  var SHORT = { "Base damage": "Damage", Magazine: "Rounds", Weight: "Wt" };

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

  function needs() {
    var mod = inMods && data.mods[at];
    if (!mod) return "";
    if (mod.fitted) return '<div class="free">On the gun now</div>';
    // The game's list belongs to the part it has switched to, which may still be the one before.
    var list = mod.loose ? '<div class="free">You carry this mod</div>' : data.mod !== at ? "" : data.needs.map(function (n) {
      return '<div class="kv"><span>' + esc(n.name) + "</span><b" + (n.have < n.need ? ' class="short"' : "") + ">" + n.have + " / " + n.need + "</b></div>";
    }).join("");
    return list + mod.perks.map(function (k) {
      return '<div class="perk' + (k.locked ? " locked" : "") + '"><b>' + esc(k.name) + "</b><span>" + (k.rank > 0 ? "Rank " + k.rank + " " : "") + (k.locked ? "needed" : "learned") + "</span></div>";
    }).join("");
  }

  function panel(id, title, body) { return '<div class="pan" id="' + id + '"><h2><span>' + esc(title) + '</span></h2><div class="in">' + body + "</div></div>"; }

  function keys() {
    var mod = data.mods[at], list;
    if (finding) list = [["Enter", "Done", "done"], ["Esc", "Clear", "clear"]];
    else if (inMods) list = [["E", mod && mod.loose ? "Attach mod" : "Build mod", "act"], ["T", mod && mod.tagged ? "Remove tag" : "Tag for search", "tag"], ["Q", onlyReady ? "Show all" : "Only what I can build", "ready"], ["F", "Search", "find"], ["Tab", "Back", "back"]];
    else list = [["E", "Choose mod", "act"]].concat(data.guns.length > 1 ? [["< >", "Other gun", "next"]] : [], [["P", "Game's menu", "own"], ["Tab", "Leave", "back"]]);
    $("#keys").innerHTML = (finding ? '<span class="ask">Search: ' + esc(find) + "_</span>" : "") + list.map(function (k) {
      return '<button data-act="' + k[2] + '"><b>' + esc(k[0]) + "</b>" + esc(k[1]) + "</button>";
    }).join("");
  }

  function draw() {
    if (!data) return;
    var scrolled = $("#slots .scroll"), top = scrolled ? scrolled.scrollTop : 0, list = $("#mods .scroll"), down = list ? list.scrollTop : 0;
    if (!data.now) {
      $("#bench").innerHTML = '<div class="gunname">' + (data.guns.length ? "" : "You carry no weapon that can be modified") + "</div>";
    } else {
      var turn = function (by, sign) { return data.guns.length > 1 ? '<button data-turn="' + by + '">' + sign + "</button>" : ""; };
      var slot = data.slots[data.slot];
      $("#bench").innerHTML = '<div class="gunname">' + turn(-1, "&lt;") + esc(data.now.name) + turn(1, "&gt;") + "</div>" +
        '<div class="art" data-id="bench" data-model="gun">' + Items.picture(data.now) + "</div>" +
        '<div class="board"><div class="stats">' + numbers() + "</div>" +
        panel("slots", "Weapon", '<div class="scroll">' + data.slots.map(function (s, i) {
          return '<button class="slotline' + (i === data.slot ? " on" : "") + '" data-slot="' + i + '"><i>' + esc(slotName(s.name)) + '</i><span class="nm2">' + esc(s.now ? short(s.now) : "Empty") + "</span></button>";
        }).join("") + "</div>") +
        panel("mods", slot ? slotName(slot.name) : "Mods", parts()) + panel("needs", "Requires", needs()) + "</div>";
      if ($("#slots .scroll")) $("#slots .scroll").scrollTop = top;
      if ($("#mods .scroll")) $("#mods .scroll").scrollTop = down;
    }
    keys();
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
  function turn(by) {
    var n = data.guns.length;
    if (n < 2) return;
    leaveMods();
    wantFitted = true;
    var place = data.guns.map(function (g) { return g.index; }).indexOf(data.gun);
    call("gun " + data.guns[(place + by + n) % n].index);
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
    item: function () { return data && (inMods && data.then && data.then.models.length ? data.then : data.now); },
    open: function () { return open; },
    color: function () { return data ? data.color : [18, 255, 21]; }
  });

  document.addEventListener("click", function (e) {
    if (!open || !data) return;
    var hit = function (name) { var el = e.target.closest("[data-" + name + "]"); return el && el.dataset[name]; };
    var act = hit("act"), slot = hit("slot"), mod = hit("mod"), by = hit("turn");
    if (act) actions[act]();
    else if (slot) toSlot(Number(slot));
    else if (by) turn(Number(by));
    else if (mod) {
      // The first click chooses, the second builds.
      if (inMods && Number(mod) === at) actions.act();
      else { inMods = true; toMod(Number(mod)); }
    }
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
    var name = inMods ? { 69: "act", 13: "act", 84: "tag", 81: "ready", 70: "find", 9: "back", 27: "back" }[k] : { 69: "act", 13: "act", 80: "own", 9: "back", 27: "back" }[k];
    if (name) { e.preventDefault(); if (!e.repeat) actions[name](); }
  });
})();

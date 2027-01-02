"use strict";
// The rig's page: what is ready in a fight, the pouches, and what can go into the chosen one.
// Rig.dll keeps the rules and gives the data (Rig_State in rig/include/RigAPI.h). It runs a change by name (Rig_Command).
window.rigPage = function (p) {
  var SLOTS = ["Primary 1", "Primary 2", "Sidearm"], KIND = { magazine: 0, stimpak: 1, aid: 2, grenade: 3 };
  var LARGE = 40;  // a magazine over this size takes two pouches, as in the rig's Rules.h
  var svg = function (v, b) { return '<svg viewBox="0 0 ' + v + '" fill="currentColor">' + b + "</svg>"; };
  var art = {
    rifle: svg("34 60", '<path d="M8 4H26V22C26 36 29 46 33 54L15 59C10 48 8 36 8 22z" opacity=".75"/><path d="M10 0H20L24 4H10zM11 24H23V27H11zM12 34H24V37H12zM15 44H27V47H15z"/>'),
    pistol: svg("20 60", '<path d="M4 6H16V52H4z" opacity=".75"/><path d="M5 1H12L16 6H5zM3 52H18V57H3zM7 16H9V46H7z"/>'),
    drum: svg("50 60", '<circle cx="25" cy="38" r="20" opacity=".75"/><path d="M17 4H33V20H17zM19 0H29L31 4H19z"/><circle cx="25" cy="38" r="6"/>'),
    stim: svg("26 60", '<path d="M8 18H18V44H8z" opacity=".7"/><path d="M6 13H20V18H6zM11 6H15V13H11zM7 3H19V6H7zM10 44H16V49H10zM12.2 49H13.8V60H12.2z"/>'),
    grenade: svg("30 60", '<path d="M4 30C4 22 9 18 15 18S26 22 26 30V42C26 50 21 55 15 55S4 50 4 42z" opacity=".7"/><path d="M10 10H20V18H10zM8 5H24L28 9V24H25V11L22 9H8zM4 32H26V34H4zM4 41H26V43H4z"/>'),
    pill: svg("40 60", '<path d="M8 20H32V56H8z" opacity=".7"/><path d="M6 8H34V18H6zM12 30H28V34H12zM12 38H28V41H12z"/>')
  };
  var data = null, cells = [], at = 1;
  var fitted = [];  // the module in each slot, by id, 0 for none. A new one takes the place of the one it pushed out.

  function implant() { var m = data.implant; return m && m.on ? m : null; }
  function moduleOf(id) { return implant().modules.filter(function (m) { return m.id === id; })[0]; }
  function place() {
    var now = implant() ? implant().modules.filter(function (m) { return m.fitted; }).map(function (m) { return m.id; }) : [];
    var kept = fitted.map(function (id) { return now.indexOf(id) < 0 ? 0 : id; });
    var rest = now.filter(function (id) { return kept.indexOf(id) < 0; });
    fitted = [];
    for (var i = 0; i < (implant() ? implant().slots : 0); i++) fitted.push(kept[i] || rest.shift() || 0);
  }

  function gunIn(slot) { return data.guns.filter(function (g) { return g.slot === slot; })[0]; }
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

  function many(n, one, more) { return n + " " + (n === 1 ? one : more || one + "s"); }
  function gone(drawing) { return drawing.replace("<svg", '<svg class="gone"'); }
  function row(drawing, have, most) { for (var out = "", i = 0; i < Math.min(most, 6); i++) out += i < have ? drawing : gone(drawing); return out; }
  // In a fight only what is left on the rig counts.
  function ready(kind) {
    var s = data[kind], left = kind === "grenades" ? s.left : data.left[s.id] || 0;
    return Math.min(data.fight ? left : s.most, s.carried);
  }

  function findCells() {
    cells = [{ kind: "rig" }];
    if (data.rig) rigCells();
    place();
    fitted.forEach(function (id, i) { cells.push({ kind: "module", i: i }); });
  }
  function rigCells() {
    cells.push({ kind: "stimpak", own: !data.stimpaks.pouches }, { kind: "grenade", own: !data.grenades.pouches });
    data.aid.forEach(function (a, i) { cells.push({ kind: "aid", i: i, own: i < data.rig.aid }); });
    data.pouches.forEach(function (u, i) { cells.push({ kind: "magazine", i: i, own: i < data.rig.magazines }); });
    for (var i = data.added; i < data.rig.extra; i++) cells.push({ kind: "free" });
  }

  // What can be chosen for the selected cell. send is the change's name and text.
  function options() {
    var c = cells[at], out = [];
    if (c.kind === "module") {
      var here = fitted[c.i], can = implant().swap;
      var choose = function (id) { return function () { fitted[c.i] = id; p.swap("swap " + here + " " + id); }; };
      out = implant().modules.map(function (m) {
        var slot = fitted.indexOf(m.id);
        return { text: m.name, side: slot < 0 ? "" : "Slot " + (slot + 1), now: m.id === here, off: !can || (slot >= 0 && slot !== c.i),
          verb: "Fit", send: "fit", run: choose(m.id) };
      });
      out.push({ text: "Take it out", side: "", off: !can || !here, verb: "Take out", send: "out", run: choose(0) });
    } else if (c.kind === "rig") {
      out = data.rigs.map(function (r) {
        var on = data.rig && data.rig.id === r.id;
        return { text: r.name, side: on ? "Worn" : many(r.magazines, "pouch", "pouches"), now: on, verb: on ? "Take off" : "Put on", send: "gameWear " + r.id };
      });
    } else if (c.kind === "magazine") {
      // An older Rig.dll sends no ammo and wants only the slot.
      out = uses(c.i).map(function (u) { return { text: u.text, side: u.side, now: u.now, off: u.off, send: "gamePouch " + c.i + " " + u.use + (data.loads ? " " + u.ammo : "") }; });
    } else if (c.kind === "aid") {
      var order = { chem: 0, other: 1, food: 2 }, has = data.aid[c.i];
      out = data.carried.slice().sort(function (a, b) { return order[a.kind] - order[b.kind] || a.name.localeCompare(b.name); }).map(function (a) {
        return { text: a.name, side: "x" + a.count, now: !!has && has.id === a.id, send: "gameAid " + c.i + " " + a.id };
      });
      if (has && !has.count) out.unshift({ text: has.name, side: "x0", now: true });
      out.unshift({ text: "Nothing", side: "", now: !has, send: "gameAid " + c.i + " 0" });
    } else if (c.kind === "free") {
      out = [["Magazine pouch", "1 magazine", 0], ["Stimpak pouch", "2 Stimpaks", 1], ["Grenade pouch", "1 grenade", 3], ["Consumable pouch", "2 of one item", 2]].map(function (k) {
        return { text: k[0], side: k[1], off: !data.spare, verb: "Add", send: "gameAdd " + k[2] };
      });
    }
    return out;
  }

  function cell(c, n) {
    var what = "", name = "", more = "";
    if (c.kind === "module") {
      var m = moduleOf(fitted[c.i]);
      return '<div class="slot module' + (n === at ? " sel" : "") + (m ? "" : " vac") + '" data-cell="' + n + '"><span class="t">Slot ' + (c.i + 1) + '</span><b>' + p.esc(m ? m.name : "Empty") + '</b><span class="n">' + p.esc(m ? m.what : "") + "</span></div>";
    }
    if (c.kind === "magazine") {
      var use = data.pouches[c.i], g = use ? gunIn(use - 1) : null, none = g && g.spares < 0, big = g && g.capacity > LARGE;
      name = use ? SLOTS[use - 1] : "Not used";
      what = !use ? gone(art.rifle) : none ? "" : big ? art.drum : use === 3 ? art.pistol + art.pistol : art.rifle;
      more = !use ? "Empty" : none ? "Not needed" : filling(c.i) ? "Being filled" : loadOf(c.i) ? p.esc(loadOf(c.i).name) : big ? "Half a large one" : use === 3 ? "2 magazines" : "1 magazine";
    } else if (c.kind === "stimpak" || c.kind === "grenade") {
      var s = data[c.kind + "s"], have = ready(c.kind + "s");
      name = c.kind === "stimpak" ? "Stimpaks" : "Grenades";
      what = row(c.kind === "stimpak" ? art.stim : art.grenade, have, s.most);
      more = have + " of " + s.most;
    } else if (c.kind === "aid") {
      var a = data.aid[c.i];
      // Two pouches of the same item share what is left.
      var before = a ? data.aid.slice(0, c.i).filter(function (x) { return x && x.id === a.id; }).length : 0;
      var got = a ? Math.max(0, Math.min(2, (data.fight ? data.left[a.id] || 0 : a.count) - before * 2)) : 0;
      name = a ? a.name : "Consumable";
      what = row(art.pill, got, 2);
      more = a ? got + " of 2" : "Empty";
    } else {
      name = data.spare ? "Add a pouch" : "Free place";
      more = data.spare ? "" : "Needs a rig pouch";
    }
    var added = c.own === false ? "<u>Added</u>" : "";
    return '<div class="slot pouch' + (c.kind === "free" ? " vac" : "") + (n === at ? " sel" : "") + '" data-cell="' + n + '"><span class="t">' + p.esc(name) + "</span>" + added + '<div class="what">' + what + '</div><span class="n">' + more + "</span></div>";
  }

  // Which small picture a pouch beside the character has.
  function pouchModel(c) {
    if (c.kind === "aid") return "ifak";
    if (c.kind !== "magazine") return "empty";
    var use = data.pouches[c.i], g = use ? gunIn(use - 1) : null;
    return !use || g && g.spares < 0 ? "empty" : use === 3 ? "pistol" : "mag";
  }
  function box(c, n) {
    var title, under;
    if (c.kind === "magazine") {
      var use = data.pouches[c.i];
      title = use ? SLOTS[use - 1] : "Not used";
      under = filling(c.i) ? "Being filled" : loadOf(c.i) ? p.esc(loadOf(c.i).name) : c.own === false ? "Added pouch" : use === 3 ? "2 magazines" : use ? "1 magazine" : "Empty";
    } else if (c.kind === "aid") {
      var a = data.aid[c.i], before = a ? data.aid.slice(0, c.i).filter(function (x) { return x && x.id === a.id; }).length : 0;
      title = a ? a.name : "Consumable";
      under = a ? Math.max(0, Math.min(2, (data.fight ? data.left[a.id] || 0 : a.count) - before * 2)) + " of 2" : "Empty";
    } else {
      title = data.spare ? "Add a pouch" : "Free place";
      under = data.spare ? "" : "Needs a rig pouch";
    }
    var picture = c.kind === "free" ? "" : '<div class="art" data-model="rig:' + pouchModel(c) + '" data-id="rig-pouch-' + n + '"></div>';
    return '<div class="slot inset' + (c.kind === "free" ? " vac" : "") + (n === at ? " sel" : "") + '" data-cell="' + n + '"><span class="t">' + p.esc(title) + "</span>" + picture + '<span class="n">' + under + "</span></div>";
  }
  // The character wearing the rig. The first three magazine pouches are the ones on its front, and the Stimpaks and
  // grenades sit on its chest. Every other pouch has its own picture at a side.
  function man() {
    var front = "", left = [], right = [];
    cells.forEach(function (c, n) {
      if (c.kind === "stimpak" || c.kind === "grenade") {
        var s = data[c.kind + "s"];
        front += '<button class="tag ' + c.kind + (n === at ? " on" : "") + '" data-cell="' + n + '">' + (c.kind === "stimpak" ? "Stimpaks" : "Grenades") + "<small>" + ready(c.kind + "s") + " of " + s.most + "</small></button>";
      } else if (c.kind === "magazine" && c.i < 3) {
        var use = data.pouches[c.i];
        front += '<button class="tag front p' + c.i + (n === at ? " on" : "") + '" data-cell="' + n + '">' + (use ? SLOTS[use - 1] : "Not used") + (filling(c.i) || loadOf(c.i) ? "<small>" + (filling(c.i) ? "Being filled" : p.esc(loadOf(c.i).name)) + "</small>" : "") + "</button>";
      } else if (c.kind === "magazine" || c.kind === "aid" || c.kind === "free") {
        (c.kind === "aid" || c.kind === "magazine" && data.pouches[c.i] === 3 ? left : right).push(box(c, n));
      }
    });
    // Four fit at a side.
    while (right.length > 4 && left.length < 4) left.push(right.pop());
    while (left.length > 4 && right.length < 4) right.push(left.pop());
    return '<div class="man"><div class="who" data-model="rig:figure" data-id="rig-figure"></div>' + front +
      '<div class="flank">' + left.join("") + '</div><div class="flank end">' + right.join("") + "</div></div>";
  }

  function line(label, value, note) { return p.kv(label, value) + (note ? '<div class="from">' + p.esc(note) + "</div>" : ""); }
  function fight() {
    return SLOTS.map(function (s, i) {
      var g = gunIn(i);
      if (!data.slots) return line(s, "", "The weapon slots are off");
      if (!g) return line(s, "Empty");
      if (g.spares < 0) return '<div class="sub">' + s + "</div>" + line(p.esc(g.name), "", "Needs no pouch");
      return '<div class="sub">' + s + "</div>" + line(p.esc(g.name), many(g.spares, "spare"), g.capacity + " rounds each. " + g.ammo + ": " + g.rounds + " carried." + (data.pouches.indexOf(i + 1) < 0 ? " No pouch, so one in a pocket." : ""));
    }).join("") + '<div class="sub">Aid and grenades</div>' + line("Stimpaks", ready("stimpaks"), data.stimpaks.carried + " carried") +
      line("Grenades", ready("grenades"), data.grenades.carried + " carried, " + (data.grenades.name ? data.grenades.name + " equipped" : "none equipped"));
  }

  function note(c) {
    if (c.kind === "module") {
      if (data.fight) return "Locked in a fight.";
      if (!implant().swap) return "Modules can only be swapped at a settlement.";
      return implant().modules.length ? implant().modules.map(function (m) { return m.name + ": " + m.what.toLowerCase() + "."; }).join(" ") : "You have found no modules.";
    }
    if (data.fight) return "Locked in a fight.";
    if (!data.limit && (c.kind === "aid" || c.kind === "stimpak")) return "The limit on aid is off in the mod settings, so this does nothing now.";
    if (!data.grenades.limit && c.kind === "grenade") return "The limit on grenades is off in the mod settings, so this does nothing now.";
    return {
      rig: data.rigs.length ? "Rigs of one kind share their setup. A rig goes over any armor." : "You carry no rig.",
      magazine: "Holds one magazine for a primary or two for a sidearm. Magazines over 40 rounds take two pouches." + (data.ammoHere === false ? " Their ammo can only be changed at a settlement." : ""),
      stimpak: "Fills itself from your backpack after a fight.",
      grenade: "Holds grenades or mines, whichever you have equipped. Fills itself from your backpack after a fight.",
      aid: "Holds two. In a fight you can't use other aid from your backpack.",
      free: data.spare ? "You carry " + many(data.spare, "rig pouch", "rig pouches") + ". It can come off again." : "You need a rig pouch for this. You carry none."
    }[c.kind];
  }

  function removable() { var c = cells[at]; return !!data && !data.fight && !!c && c.own === false; }

  return {
    // A new state from the DLL. Stays on the same pouch.
    take: function (got) {
      var old = data && cells[at];
      data = got;
      findCells();
      var same = old ? cells.map(function (c) { return c.kind === old.kind && c.i === old.i; }).indexOf(true) : -1;
      at = same >= 0 ? same : Math.min(old ? at : 1, cells.length - 1);
    },
    // The option in use now, to begin with.
    current: function () { return data ? Math.max(0, options().map(function (o) { return !!o.now; }).indexOf(true)) : 0; },
    turn: function (by) { return this.go(at + by); },
    go: function (n) { if (n < 0 || n >= cells.length || n === at) return false; at = n; return true; },
    removable: removable,
    remove: function () { var c = cells[at]; if (removable()) p.send("gameRemove " + KIND[c.kind] + " " + (c.i || 0)); },
    draw: function () {
      p.start();
      var c = cells[at], title = { rig: "Rigs you carry", magazine: "Magazines for", stimpak: "Stimpaks", grenade: "Grenades", aid: "Consumable", free: "Add a pouch", module: "Modules" }[c.kind];
      var lines = options().map(function (o) {
        var use = !data.fight && !o.off && o.send && (!o.now || c.kind === "rig") && (o.verb || "Choose");
        var side = o.now && c.kind !== "rig" && c.kind !== "module" ? "In use" : o.side;
        return p.pick(o.text, side, !use && !o.now, use, o.run || function () { p.send(o.send); });
      }).join("");
      var chest = [], rest = [];
      cells.forEach(function (c, n) { if (n && c.kind !== "module") (c.kind === "magazine" || c.kind === "free" ? rest : chest).push(cell(c, n)); });
      var grid = function (list) { return '<div class="pouches" style="grid-template-columns:repeat(' + Math.max(3, Math.min(5, list.length > 8 ? 5 : Math.ceil(list.length / Math.ceil(list.length / 4)))) + ',1fr)">' + list.join("") + "</div>"; };
      var slots = [];
      cells.forEach(function (c, n) { if (c.kind === "module") slots.push(cell(c, n)); });
      var modules = slots.length ? '<div class="sub">Implant<i>' + fitted.filter(Boolean).length + " of " + fitted.length + ' slots</i></div><div class="pouches" style="grid-template-columns:repeat(' + Math.max(2, Math.min(4, slots.length)) + ',1fr)">' + slots.join("") + "</div>" : "";
      return '<div class="pan" style="width:24rem"><h2><span>Ready in a fight</span></h2><div class="in"><div class="scroll rigged">' + fight() + "</div></div></div>" +
        '<div class="pan" style="width:39.5rem"><h2><span>' + p.esc(data.rig ? data.rig.name : "No rig") + '</span></h2><div class="in"><div class="scroll"><button class="wear' + (at ? "" : " on") + '" data-cell="0">' + (data.rig ? "Change rig" : "Choose a rig") + "</button>" +
        (data.rig ? p.models() ? man() : grid(chest) + '<div class="sub">Magazine pouches</div>' + grid(rest) : '<div class="text">Without a rig, a fight leaves you with one spare magazine for each gun, one Stimpak and one grenade.</div>') + modules + "</div></div></div>" +
        '<div class="pan" style="width:21rem"><h2><span>' + title + '</span></h2><div class="in"><div class="picks scroll">' + lines + '</div><div class="text">' + p.esc(note(c)) + "</div></div></div>";
    }
  };
};

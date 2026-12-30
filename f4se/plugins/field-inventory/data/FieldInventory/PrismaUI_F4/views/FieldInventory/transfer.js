"use strict";
// Containers, companions and vendors: your list, the item, the other list. The game's own menu runs unseen behind this
// page and does the work, so this only shows what the DLL sends and asks it to move things. While the page is open, no
// key or click reaches panel.js.
(function () {
  var N = Items, esc = N.esc, num = N.num, kv = N.kv;
  // From the DLL: kind (container, steal, companion, workshop, pickpocket or vendor), title, items (each with its side,
  // "you" or "them", and "moved" while it is part of a trade), and the numbers under the lists.
  var data = { items: [] };
  var open = false, leaving = false, side = "them", chosen = -1, tab = "All", sort = "type", turned = false;
  var find = "", typing = false;  // the search
  var ask = null;                 // the question in the bar of keys
  var dropped = 0;                // when a new list last took a question away
  var pause = 0, mouse = "";

  var screen = {
    item: function (row) { return row === "worn" ? (selected() || {}).figure : data.items[row]; }, open: function () { return open; }, color: function () { return data.color; }
  };

  function $(s) { return document.querySelector(s); }
  function call(name, text) { if (window[name]) window[name](text || ""); }
  function big(n) { return Math.round(n).toLocaleString("en-US"); }
  function vendor() { return data.kind === "vendor"; }
  function dps(i) { return i.gun && i.rate ? Math.round(i.damage * i.rate / 60) : 0; }

  // The columns, and what each sorts by. Names go up, numbers down, and a second click turns that around.
  var COLUMNS = {
    name: ["Item", N.byName],
    count: ["Qty", function (a, b) { return b.count - a.count; }],
    damage: ["Dmg", function (a, b) { return (b.damage || 0) - (a.damage || 0); }],
    dps: ["DPS", function (a, b) { return dps(b) - dps(a); }],
    weight: ["Wt", function (a, b) { return b.weight * b.count - a.weight * a.count; }],
    value: ["Value", function (a, b) { return b.value * b.count - a.value * a.count; }]
  };
  // How many a row's weight and value are for: all of the stack, but one of a weapon on its own tab, which has no count.
  function each(i) { return tab === "Weapons" ? 1 : i.count; }
  function columns() { return tab === "Weapons" ? ["name", "damage", "dps", "weight", "value"] : ["name", "count", "weight", "value"]; }
  function cell(i, c) {
    return c === "damage" ? num(i.damage || 0) : c === "dps" ? dps(i) || "" : c === "count" ? i.count : c === "weight" ? num(i.weight * each(i)) : big(i.value * each(i));
  }

  function visible(which) {
    var by = sort === "type" ? N.SORTS[0][1] : COLUMNS[sort][1], text = find.toLowerCase();
    return data.items.filter(function (i) {
      return i.side === which && (tab === "All" || i.kind === tab) && i.name.toLowerCase().indexOf(text) >= 0;
    }).sort(function (a, b) { return !!b.moved - !!a.moved || (turned ? -1 : 1) * by(a, b) || N.byName(a, b); });
  }
  function selected() { return data.items[chosen]; }

  function row(i) {
    return '<button class="row' + (i.row === chosen ? " sel" : "") + (i.equipped ? " worn" : "") + (i.moved ? " moved" : "") + '" data-row="' + i.row + '">' + N.picture(i) +
      '<span class="nm">' + esc(i.name) + (tab === "Weapons" && i.count > 1 ? " (" + i.count + ")" : "") + "</span>" +
      columns().slice(1).map(function (c) { return "<span>" + cell(i, c) + "</span>"; }).join("") + "</button>";
  }
  function rows(which) {
    var part = "", list = visible(which);
    if (!list.length) return '<div class="none">' + (find ? "Nothing found" : "Empty") + "</div>";
    return list.map(function (i) {
      var now = i.moved ? which === "you" ? "Buying" : "Selling" : part && (which === "you" ? "Yours" : "For sale"), head = "";
      if (now !== part) { head = '<div class="part-of">' + now + "</div>"; part = now; }
      return head + row(i);
    }).join("");
  }

  var BAG = N.svg("20 20", N.P("M7 6A3.4 3.4 0 1 1 13 6H15L18 18H2L5 6zM8.6 6H11.4A1.6 1.6 0 1 0 8.6 6z"));
  function load(who) { return "<span>" + BAG + Math.round(who.weight) + " / " + Math.round(who.capacity) + "</span>"; }
  function foot(which) {
    if (which === "you") return load(data) + "<span>" + big(data.caps) + " caps</span>";
    if (vendor()) return "<span>" + big(data.theirs.caps) + " caps</span>";
    if (data.theirs.capacity) return load(data.theirs);
    var count = 0, weight = 0;
    data.items.forEach(function (i) { if (i.side === "them") { count += i.count; weight += i.count * i.weight; } });
    return "<span>" + big(count) + (count === 1 ? " item" : " items") + "</span>" + (data.kind === "steal" ? '<span class="worse">Owned</span>' : "<span>" + big(weight) + " weight</span>");
  }
  function list(which) {
    var guns = tab === "Weapons" ? " guns" : "";
    return '<div class="pan side' + (which === "them" ? " theirs" : "") + (side === which ? "" : " off") + '" data-side="' + which + '"><h2><span>' + (which === "you" ? "You" : esc(data.title)) + '</span></h2><div class="in"><div class="tabs">' +
      ["All"].concat(N.KINDS).map(function (t) { return '<button data-tab="' + t + '"' + (t === tab ? ' class="on"' : "") + ">" + t + "</button>"; }).join("") + "</div>" +
      (side === which && (typing || find) ? '<div class="find"><b>Search</b>' + esc(find) + (typing ? "_" : "") + "</div>" : "") +
      '<div class="' + guns + '"><div class="hd"><span></span>' + columns().map(function (c) {
        return '<button data-sort="' + c + '"><span' + (sort === c ? ' class="by"' : "") + ">" + (c === "value" && vendor() ? "Price" : COLUMNS[c][0]) + "</span></button>";
      }).join("") + '</div></div><div class="list' + guns + '">' + rows(which) + '</div><div class="foot">' + foot(which) + "</div></div></div>";
  }

  // What the item would take the place of: the gun in hand, or what is worn on the same part of the body. A companion's
  // things are compared with what the companion wears.
  function rival(i) {
    if (!N.wearable(i) || i.equipped) return null;
    var who = data.kind === "companion" ? i.side : "you";
    return data.items.filter(function (o) {
      return o.side === who && o.equipped && o.kind === i.kind && (i.kind === "Weapons" ? !!o.gun === !!i.gun && !o.thrown === !i.thrown : (o.slots & i.slots) !== 0);
    })[0] || null;
  }

  function card() {
    var i = selected();
    if (!i) return '<div class="pan" id="cardT"><h2><span>Nothing selected</span></h2></div>';
    var old = rival(i), out = "", types = function (o) {
      var t = {};
      (o && o.typed || []).forEach(function (r) { t[r[0]] = Number(r[1]); });
      return t;
    };
    var add = function (label, value, other, less) {
      var by = old && other !== undefined ? Math.round((value - other) * 10) / 10 : null;
      out += '<div class="kv"><span>' + esc(label) + "</span><b>" + num(value) + "</b>" +
        (by === null ? "" : '<i' + ((less ? by > 0 : by < 0) ? ' class="worse"' : "") + ">" + (by > 0 ? "+" : "") + (by || "=") + "</i>") + "</div>";
    };
    var typed = function () {
      var mine = types(i), his = types(old);
      Object.keys(mine).concat(Object.keys(his).filter(function (t) { return mine[t] === undefined; })).forEach(function (t) { add(t, mine[t] || 0, his[t] || 0); });
    };
    var o = old || {};
    if (i.kind === "Weapons") {
      add("Base damage", i.damage, o.damage);
      typed();
      if (i.gun) {
        if (i.rate) { add("DPS", dps(i), o.rate ? dps(o) : undefined); add("Fire rate", i.rate, o.rate || undefined); }
        add("Magazine", i.magazine, o.magazine);
        add("Range, m", Math.round(i.range / 70), old ? Math.round(o.range / 70) : undefined);
      }
      if (i.ammo) {
        var rounds = data.items.filter(function (r) { return r.side === "you" && r.kind === "Ammo" && r.name === i.ammo && !r.moved; })[0];
        out += kv("Ammo", i.ammo + " (" + (rounds ? rounds.count : 0) + ")");
      }
    } else if (i.kind === "Armor") {
      add("Damage Threshold", i.armor, o.armor);
      typed();
    } else if (i.kind === "Aid") {
      out += ((data.effects || {})[i.id] || []).map(function (e) {
        return kv(e.name, [e.size ? num(e.size) : "", e.seconds ? "for " + N.time(e.seconds) : ""].filter(Boolean).join(" ") || "Yes");
      }).join("");
    }
    out += N.rows(i.extra);
    if (i.chance !== undefined) out += kv("Chance", i.chance + "%");
    if (i.quest) out += kv("Quest item", "Yes");
    add("Weight", i.weight, o.weight, true);
    out += kv(vendor() ? "Price" : "Value", i.value);
    if (old) out += '<div class="from">Compared with ' + (data.kind === "companion" && i.side === "them" ? esc(data.title) + "'s " : "your ") + esc(old.name) + "</div>";
    var parts = i.parts.map(N.part).join("");
    if (parts) out += '<div class="sub">Attachments</div>' + parts;
    if (i.mod || i.author) out += '<div class="from">' + esc([i.mod, i.author && "by " + i.author].filter(Boolean).join(" ")) + "</div>";
    return '<div class="pan" id="cardT"><h2><span>' + esc(i.name) + '</span></h2><div class="in"><div class="art' + (worn(i) ? " worn" : "") + '" data-id="item" data-model="' + (worn(i) ? "worn" : i.row) + '">' + N.picture(i) + '</div><div class="scroll">' + out + "</div></div></div>";
  }

  // What the trade comes to. A vendor pays no more than it has.
  function trading() { return data.items.some(function (i) { return i.moved; }); }
  function deal() {
    if (!vendor() || !trading()) return "";
    var buying = 0, selling = 0, get = -data.owed, short = get - data.theirs.caps;
    data.items.forEach(function (i) { if (i.moved) { if (i.side === "you") buying += i.value * i.count; else selling += i.value * i.count; } });
    if (short > 0) get = data.theirs.caps;
    return '<div class="deal"><div class="sub">Trade</div>' + (buying ? kv("Buying", big(buying)) : "") + (selling ? kv("Selling", big(selling)) : "") +
      '<div class="kv total"><span>' + (get < 0 ? "You pay" : "You get") + "</span><b>" + big(Math.abs(get)) + " caps</b></div>" + kv("Your caps after", big(data.caps + get)) + "</div>";
  }

  function draw() {
    if (!open) return;
    clearTimeout(pause);
    var tops = [].map.call(document.querySelectorAll("#transfer .list"), function (l) { return l.scrollTop; });
    $("#transfer").className = "cols" + (data.kind === "steal" ? " theft" : "");
    $("#transfer").innerHTML = list("you") + '<div class="mid">' + card() + deal() + "</div>" + list("them");
    document.querySelectorAll("#transfer .list").forEach(function (l, n) { l.scrollTop = tops[n] || 0; });
    drawKeys();
    preview();
  }
  // Armor is shown on the player, except at a vendor. The game says what that takes, and sends no models for what can't be
  // shown that way. Then the item itself is shown.
  function worn(i) { return i.kind === "Armor" && !vendor() && !!window.gameTransferFigure && !(i.figure && !i.figure.models.length); }
  function preview() {
    var i = selected();
    if (i && worn(i) && !i.figure && !i.asked) { i.asked = true; call("gameTransferFigure", data.list + " " + i.row); }
    Models.draw();
  }
  window.showFigure = function (json) {
    var f = JSON.parse(json);
    if (!open || f.list !== data.list) return;
    data.items[f.row].figure = { kind: "Figure", models: f.models, swaps: f.swaps };
    if (f.row !== chosen) return;
    if (f.models.length) preview(); else draw();
  };
  function drawMiddle() { $("#transfer .mid").innerHTML = card() + deal(); }

  function key(act, name, label) { return '<button data-act="' + act + '"><b>' + name + "</b>" + esc(label) + "</button>"; }
  function drawKeys() {
    var i = selected(), h = "";
    if (ask) {
      h = '<span class="ask">' + esc(ask.text) + "</span>";
      if (ask.most) h += key("less", "&lt;", "Less") + '<span class="ask">' + ask.count + " / " + ask.most + "</span>" + key("more", "&gt;", "More") + key("most", "A", "All");
      h += key("yes", "Enter", ask.yes) + key("no", "Esc", ask.no || "Cancel");
    } else {
      if (i && !stuck(i)) h += key("move", "E", verb(i));
      if (canEquip(i)) h += key("equip", "T", i.equipped ? "Unequip" : data.kind === "companion" && i.side === "them" ? "Equip on " + data.title : "Equip");
      if (vendor()) {
        if (trading()) h += key("accept", "R", "Accept trade") + key("clear", "X", "Clear trade");
        if (data.invest) h += key("invest", "I", "Invest");
      } else if (data.kind !== "pickpocket") {
        h += key("all", "R", (data.kind === "steal" ? "Steal all" : "Take all") + (tab === "All" ? "" : " " + tab.toLowerCase()));
        if (data.kind !== "steal") h += key("matching", "G", "Store matching");
      }
      h += key("find", "F", "Search") + key("sort", "S", "Sort") + key("other", "Q", "Other side") + key("close", "Tab", "Close");
    }
    $("#keys3").innerHTML = h;
  }
  function verb(i) {
    if (i.moved) return "Take back";
    if (vendor()) return i.side === "you" ? "Sell" : "Buy";
    if (i.side === "you") return data.kind === "companion" ? "Give" : data.kind === "pickpocket" ? "Plant" : "Store";
    return data.kind === "steal" || data.kind === "pickpocket" ? "Steal" : "Take";
  }
  function stuck(i) { return i.quest && i.side === "you"; }
  function canEquip(i) { return !!i && N.wearable(i) && !vendor() && data.kind !== "pickpocket" && !i.moved; }

  function move(i, count) { ask = null; call("gameTransfer", data.list + " " + i.row + " " + count); }
  function moveMany(items) {
    if (items.length) call("gameTransferMany", data.list + " " + items.map(function (i) { return i.row; }).join(","));
  }
  function question(text, yes, then, no) { ask = { text: text, yes: yes, then: then, no: no }; drawKeys(); }

  function howMany(i, count) { ask = { text: verb(i) + " how many?", yes: verb(i), most: i.count, count: count, then: function () { move(i, ask.count); } }; }

  var actions = {
    move: function (e) {
      var i = selected();
      if (!i || stuck(i)) return;
      if (data.kind === "pickpocket" || i.count === 1 || e && e.shiftKey) { move(i, 1); return; }
      if (e && e.ctrlKey) { move(i, i.count); return; }
      howMany(i, i.count);
      drawKeys();
    },
    equip: function () { var i = selected(); if (canEquip(i)) call("gameTransferEquip", data.list + " " + i.row); },
    all: function () {
      if (vendor()) { actions.accept(); return; }
      if (data.kind === "pickpocket") return;
      var items = visible("them"), whole = tab === "All" && !find, go = function () { if (whole) call("gameTakeAll", String(data.list)); else moveMany(items); };
      if (!items.length) return;
      // The game asks this above a number of items that its settings hold.
      if (data.askFrom && items.length >= data.askFrom) question((data.kind === "steal" ? "Steal" : "Take") + " all " + items.length + " kinds of items?", "Yes", go); else go();
    },
    // Everything of which the container already has some. Not what is worn.
    matching: function () {
      if (vendor() || data.kind === "steal" || data.kind === "pickpocket") return;
      var there = {};
      data.items.forEach(function (i) { if (i.side === "them") there[i.id] = true; });
      moveMany(visible("you").filter(function (i) { return there[i.id] && !i.equipped && !i.quest; }));
    },
    accept: function () {
      if (!vendor() || !trading()) return;
      var short = -data.owed - data.theirs.caps;
      if (data.owed > data.caps) { refuse("You need " + big(data.owed - data.caps) + " more caps"); return; }
      // The DLL trades only if the vendor is no shorter than what was agreed to here.
      if (short > 0) question(data.title + " is " + big(short) + " caps short. Trade anyway?", "Accept", function () { call("gameTrade", "accept " + short); }, "Back");
      else call("gameTrade", "accept 0");
    },
    clear: function () { if (vendor() && trading()) call("gameTrade", "clear"); },
    invest: function () { if (vendor() && data.invest) question("Invest " + big(data.invest) + " caps?", "Invest", function () { call("gameTrade", "invest"); }); },
    find: function () { typing = true; draw(); },
    sort: function () { var all = ["type"].concat(columns()); sort = all[(all.indexOf(sort) + 1) % all.length]; turned = false; draw(); show(); },
    other: function () { go(side === "you" ? "them" : "you"); },
    close: function () {
      if (vendor() && trading()) question("Leave without trading?", "Leave", function () { call("gameTransferClose"); }, "Back");
      else call("gameTransferClose");
    },
    less: function () { many(-1); }, more: function () { many(1); }, most: function () { many(Infinity); },
    yes: function () { var then = ask.then; then(); ask = null; drawKeys(); },
    no: function () { ask = null; drawKeys(); }
  };
  function many(by) {
    if (!ask || !ask.most) return;
    ask.count = Math.max(1, Math.min(ask.most, ask.count + by));
    drawKeys();
  }
  function go(to) {
    var first = visible(to)[0];
    if (!first) return;
    side = to;
    chosen = first.row;
    draw();
    show();
  }
  function step(by) {
    var all = visible(side), at = all.indexOf(selected()), next = all[at < 0 ? 0 : Math.max(0, Math.min(all.length - 1, at + by))];
    if (!next) return;
    chosen = next.row;
    draw();
    show();
  }
  function show() { var el = $("#transfer .row.sel"); if (el) el.scrollIntoView({ block: "nearest" }); }
  function setTab(to) { tab = to; if (!COLUMNS[sort] || columns().indexOf(sort) < 0) sort = "type"; settle(); draw(); }
  // Keeps the choice on something that is shown, on this side if there is anything.
  function settle() {
    var i = selected();
    if (i && visible(i.side).indexOf(i) >= 0) { side = i.side; return; }
    var next = visible(side)[0] || visible(side === "you" ? "them" : "you")[0];
    chosen = next ? next.row : -1;
    if (next) side = next.side;
  }
  function refuse(text) { window.showRefusal(text); }

  window.showTransfer = function (json) {
    var old = selected(), at = old ? visible(old.side).indexOf(old) : -1, was = open;
    data = JSON.parse(json);
    data.items.forEach(function (i, n) { i.row = n; });
    document.documentElement.style.setProperty("--g", data.color.join(","));
    if (!was) { leaving = false; side = "them"; tab = "All"; sort = "type"; turned = false; find = ""; typing = false; old = null; }
    var asked = ask;
    ask = null;
    open = true;
    chosen = -1;
    if (old) {
      // The same item on the same side. Once it is all gone, its neighbor, so that E can be pressed again.
      var same = data.items.filter(function (i) { return i.side === old.side && i.id === old.id && i.name === old.name && !i.moved === !old.moved && i.parts.join() === old.parts.join(); })[0];
      var left = visible(old.side), next = same || left[Math.min(Math.max(at, 0), left.length - 1)];
      if (next) chosen = next.row;
      // "How many" stays while its item does. A key meant for any question must not land on the neighbor.
      if (asked) {
        if (asked.most && same) howMany(same, Math.min(asked.count, same.count));
        else dropped = Date.now();
      }
    }
    settle();
    frame(true);
    if (!was) { Models.use(screen); Models.watch(); }
    draw();
    if (!was) document.querySelectorAll("#transfer .list").forEach(function (l) { l.scrollTop = 0; });
  };
  window.closeTransfer = function () {
    if (!open) return;
    open = false;
    ask = null;
    clearTimeout(pause);
    Models.hide();
    frame(false);
  };

  // The device shows this page or the panel's own.
  function frame(on) {
    $("#transfer").style.display = on ? "" : "none";
    $("#keys3").style.display = on ? "" : "none";
    if (!on) return;
    ["#main", "#page", "#keys", "#keys2", "#drop"].forEach(function (s) { $(s).style.display = "none"; });
    $(".pages").innerHTML = '<button class="on">' + ({ vendor: "Trade", companion: "Trade", steal: "Steal", pickpocket: "Steal" }[data.kind] || "Container") + "</button>";
    $(".subs").innerHTML = "";
    var minutes = Math.floor((data.hour || 0) * 60 + 0.01);
    $(".now").innerHTML = esc(data.place || "") + "<b>" + Math.floor(minutes / 60) + ":" + ("0" + minutes % 60).slice(-2) + "</b>";
  }

  function hover(row) {
    chosen = row;
    side = selected().side;
    document.querySelectorAll("#transfer [data-row]").forEach(function (el) { el.classList.toggle("sel", Number(el.dataset.row) === row); });
    document.querySelectorAll("#transfer .side").forEach(function (el) { el.classList.toggle("off", el.dataset.side !== side); });
    Models.drop("item");
    drawMiddle();
    drawKeys();
    clearTimeout(pause);
    pause = setTimeout(function () { if (open) preview(); }, 120);
  }

  // On the window and before the page, so that panel.js doesn't see what is meant for this screen.
  function mine(name, handler) {
    window.addEventListener(name, function (e) { if (open) { e.stopImmediatePropagation(); handler(e); } }, true);
  }
  mine("click", function (e) {
    var b = e.target.closest && e.target.closest("button");
    if (!b) return;
    var d = b.dataset;
    // The second click of a double click: the first moved the item, and another one may be under the mouse now.
    if (d.row && e.detail > 1) return;
    if (ask && !d.act) { ask = null; drawKeys(); }
    typing = false;  // a click ends the search, or its keys would go on to the quantity
    if (d.act) actions[d.act](e);
    else if (d.tab) setTab(d.tab);
    else if (d.sort) { turned = sort === d.sort && !turned; sort = d.sort; draw(); show(); }
    else if (d.row) {
      chosen = Number(d.row);
      side = selected().side;
      draw();
      actions.move(e);
    }
  });
  mine("mousedown", function () {});
  mine("mouseup", function () {});
  // Only when the mouse itself moves. The arrow keys scroll the list under a still one.
  mine("mousemove", function (e) {
    var at = e.clientX + " " + e.clientY, el = e.target.closest && e.target.closest("#transfer [data-row]");
    if (at === mouse) return;
    mouse = at;
    if (el && !ask && Number(el.dataset.row) !== chosen) hover(Number(el.dataset.row));
  });
  mine("keydown", function (e) {
    var k = e.keyCode, act = "";
    leaving = false;
    if (typing) {
      e.preventDefault();
      if (k === 27) { find = ""; typing = false; } else if (k === 13 || k === 9) typing = false;
      else if (k === 8) find = find.slice(0, -1);
      else if (k === 38 || k === 40) { typing = false; step(k - 39); return; }
      else if (e.key && e.key.length === 1 && !e.ctrlKey) find += e.key;
      settle();
      draw();
      return;
    }
    if (ask) {
      e.preventDefault();
      var by = { 37: -1, 39: 1, 38: 10, 40: -10, 65: Infinity }[k];
      if (by) many(by);
      else if (!e.repeat && (k === 13 || k === 69)) actions.yes();
      else if (!e.repeat && (k === 27 || k === 9)) actions.no();
      return;
    }
    if (k === 38 || k === 40) { e.preventDefault(); step(k - 39); return; }
    if (k === 37 || k === 39) {
      var tabs = ["All"].concat(N.KINDS), to = tabs[tabs.indexOf(tab) + k - 38];
      e.preventDefault();
      if (to) setTab(to);
      return;
    }
    // Tab closes when it is let go. Closing on the press would leave the release to the game, which opens things on it.
    if (k === 9) { e.preventDefault(); leaving = true; return; }
    act = { 27: "close", 81: "other", 13: "move", 69: "move", 84: "equip", 82: "all", 71: "matching", 88: "clear", 73: "invest", 70: "find", 83: "sort" }[k];
    if (!act) return;
    e.preventDefault();
    if (act === "move" && Date.now() - dropped < 800) return;
    if (!e.repeat) actions[act](e);
  });
  mine("keyup", function (e) {
    if (e.keyCode !== 9 || !leaving) return;
    leaving = false;
    e.preventDefault();
    actions.close();
  });
})();

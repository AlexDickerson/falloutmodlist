"use strict";
(function () {
  // The game provides gameEquip, gameDrop, gameClose, gameRefresh and more, and calls showList and onClose.
  var P = function (d, o) { return '<path d="' + d + '" opacity="' + (o || 1) + '"/>'; };
  var svg = function (v, b) { return '<svg viewBox="0 0 ' + v + '" fill="currentColor">' + b + "</svg>"; };
  var art={
    ak:svg('200 70',P('M2 24 46 19V31L14 45H3z',.55)+P('M46 17H108V34H46zM50 13H100V17H50z')+P('M58 34H71L64 55H53z',.55)+P('M80 34H97C99 46 104 54 113 61L99 67C88 58 82 47 80 34z',.8)+P('M109 19H144V31H109z',.55)+P('M109 14H146V17H109zM144 22H198V26H144zM174 11H179V22H174zM190 20H199V28H190z')),
    mini:svg('200 70',P('M4 20H60V48H4z',.7)+P('M14 6H50V12H20V20H14z')+P('M60 16H190V21H60zM60 24H194V29H60zM60 32H194V37H60zM60 40H190V45H60z')+P('M84 12H92V49H84zM140 12H148V49H140zM182 13H188V48H182z',.75)+P('M18 48H50V66H18z',.5)),
    pist:svg('100 70',P('M8 14H92V30H8z')+P('M12 30H60V37H40L34 38 30 64H10L16 38z',.65)+P('M40 37H56V41L48 48H38z',.35)),
    blade:svg('200 70',P('M52 27H176L196 35 176 43H52z')+P('M44 17H53V53H44z',.8)+P('M4 29H44V41H4z',.55)),
    helm:svg('100 80',P('M14 52C10 20 30 6 50 6S90 20 86 52L74 56C74 44 66 40 50 40S26 44 26 56z')+P('M28 58C30 48 70 48 72 58L66 72H34z',.45)),
    vest:svg('100 110',P('M26 6H38C42 18 58 18 62 6H74L92 22 84 44 80 40V104H20V40L16 44 8 22z',.55)+P('M28 34H72V58H28z')+P('M28 64H41V86H28zM44 64H57V86H44zM60 64H72V86H60z',.85)+P('M20 92H80V98H20z')),
    limb:svg('100 80',P('M36 8H66L62 40 58 72H40L34 40z',.6)+P('M36 24H64V36H37z')),
    gren:svg('100 80',P('M50 24C70 24 76 40 74 54S62 76 50 76 28 68 26 54 30 24 50 24z',.75)+P('M42 10H60V24H42zM60 10 80 20 78 40 73 39 74 24 60 18z')),
    stim:svg('100 80',P('M30 34H74V50H30z',.7)+P('M74 38H84V46H74zM84 41H98V43H84zM22 28H30V56H22zM8 38H22V46H8zM4 30H8V54H4z')),
    ammo:svg('100 80',P('M12 34H88V72H12z',.6)+P('M20 14H28V34H20zM34 14H42V34H34zM48 14H56V34H48zM62 14H70V34H62zM76 14H84V34H76zM22 44H78V60H22z')),
    junk:svg('100 80',P('M50 12 58 24 74 20 74 36 88 44 76 54 78 70 62 66 50 76 40 64 24 68 26 52 12 42 28 36 28 20 42 24z',.8)+'<circle cx="50" cy="44" r="10" fill="#041004"/>')};
  var KINDS = ["Weapons", "Armor", "Ammo", "Aid", "Misc"];
  var SORTS = [
    ["type", function (a, b) { return KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind) || byName(a, b); }],
    ["name", byName],
    ["weight", function (a, b) { return b.weight * b.count - a.weight * a.count; }],
    ["value", function (a, b) { return b.value - a.value; }]
  ];
  // Bits of the game's body slots, counted from slot 30.
  var HEAD = [0, 1, 16, 17, 19], OUTFIT = [3], PIECES = [["Chest", 11], ["L arm", 12], ["R arm", 13], ["L leg", 14], ["R leg", 15]];

  var data = { list: 0, items: [], slots: [], weight: 0, capacity: 0, caps: 0 };
  var refused = 0;
  var dropping = 0;  // how many to drop, while asking
  var selected = -1, tab = "All", sort = 0, later = 0, pause = 0, open = false;

  function $(s) { return document.querySelector(s); }
  function byName(a, b) { return a.name.localeCompare(b.name); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function time(s) { return s < 60 || s % 60 && s < 600 ? s + " s" : Math.round(s / 60) + " min"; }
  function num(n) { return String(Math.round(n * 10) / 10); }
  function call(name, text) { if (window[name]) window[name](text || ""); }
  function usable(i) { return wearable(i) || i && i.kind === "Aid"; }
  function wearable(i) { return i && (i.kind === "Weapons" || i.kind === "Armor"); }

  function picture(i) {
    if (i.kind === "Weapons") return i.thrown ? art.gren : !i.gun ? art.blade : i.heavy ? art.mini : i.pistol ? art.pist : art.ak;
    if (i.kind === "Armor") return covers(i, HEAD) ? art.helm : covers(i, [3, 11, 29]) ? art.vest : art.limb;
    return i.kind === "Ammo" ? art.ammo : i.kind === "Aid" ? art.stim : art.junk;
  }
  function covers(i, bits) { return bits.some(function (b) { return (i.slots >>> b) & 1; }); }

  function visible() {
    return data.items.filter(function (i) { return tab === "All" || i.kind === tab; }).sort(SORTS[sort][1]);
  }

  function kv(label, value) { return '<div class="kv"><span>' + label + "</span><b>" + esc(value) + "</b></div>"; }

  function rows(list) { return (list || []).map(function (r) { return kv(esc(r[0]), r[1]); }).join(""); }

  // Gun mods name their parts "[Barrel] Standard". Leave out the ones that say nothing.
  function part(name) {
    var m = /^\[([^\]]*)\]\s*(.*)$/.exec(name), text = (m ? m[2] : name).trim();
    if (!text || /^(none|standard)$/i.test(text)) return "";
    return '<div class="part">' + (m ? "<i>" + esc(m[1]) + "</i>" : "") + "<span>" + esc(text) + "</span></div>";
  }

  // The numbers of a weapon that its attachments can change, and its ammo.
  function numbers(i) {
    return [["Base damage", num(i.damage)]].concat(i.typed || [], i.gun ? [["Range", Math.round(i.range / 70) + " m"], ["Magazine", i.magazine]] : [], i.ammo ? [["Ammo", i.ammo]] : []);
  }

  function drawCard() {
    var i = data.items[selected];
    if (!i) { $("#card").innerHTML = "<h2><span>Nothing selected</span></h2>"; return; }
    var h = "";
    if (i.kind === "Weapons") h += rows(numbers(i));
    if (i.kind === "Armor") h += kv("Damage Threshold", i.armor) + rows(i.typed);
    if (i.kind === "Aid") h += ((data.effects || {})[i.id] || []).map(function (e) {
      return kv(e.name, [e.size ? num(e.size) : "", e.seconds ? "for " + time(e.seconds) : ""].filter(Boolean).join(" ") || "Yes");
    }).join("");
    h += rows(i.extra);
    if (i.quest) h += kv("Quest item", "Can't be dropped");
    h += kv("Weight", num(i.weight)) + kv("Value", i.value);
    var parts = i.parts.map(part).join("");
    if (parts) h += '<div class="sub">Attachments</div><div class="parts">' + parts + "</div>";
    if (i.mod || i.author) h += '<div class="from">' + esc([i.mod, i.author && "by " + i.author].filter(Boolean).join(" ")) + "</div>";
    $("#card").innerHTML = "<h2><span>" + esc(i.name) + '</span></h2><div class="in"><div class="art" data-id="item" data-model="' + i.row + '">' + picture(i) + "</div>" + h + "</div>";
  }

  // 3D models, drawn by PrismaUI over the page. The drawings stay where a model fails.
  // Each place that wants one is an element with data-model (the row) and data-id (its name for PrismaUI).
  var SHARP = 700;       // PrismaUI draws at twice this size (iRTSize), so smaller models are zoomed out, not shrunk
  var shown = {};        // what PrismaUI was asked for, by place
  var waiting = {};      // places whose model isn't finished
  var sources = {};      // the model files to use, by the files the game lists; the DLL sorts them
  var giveUp = 0, ticking = false;

  function drawModels() {
    var preview = window.__prismaUI_modelPreview, places = {};
    if (!preview) return;
    document.querySelectorAll("[data-model]").forEach(function (el) {
      if (!el.getClientRects().length) return;  // on a page that isn't shown
      var i = el.dataset.model === "codex" ? codex.model() : data.items[el.dataset.model], key = i && i.models.length ? i.models.join("|") + (i.swaps ? ">" + i.swaps : "") : "", id = el.dataset.id;
      if (!key) return;
      if (!sources[key]) {
        if (!window.gameModels) sources[key] = { files: i.models, dim: false };
        else { sources[key] = "asked"; call("gameModels", key); }
      }
      if (sources[key] === "asked") return;
      places[id] = true;
      var want = place(el, i, sources[key]), text = JSON.stringify(want), old = shown[id];
      if (old && old.text === text) { el.classList.toggle("model", old.ok); return; }
      if (old && old.key !== key) preview.hide({ id: id });
      var same = old && old.key === key;
      shown[id] = { text: text, key: key, ok: same && old.ok };
      el.classList.toggle("model", !!shown[id].ok);
      if (!same) waiting[id] = true;  // PrismaUI reports only on a new model
      preview.show(want);
    });
    Object.keys(shown).forEach(function (id) {
      if (!places[id]) { preview.hide({ id: id }); delete shown[id]; delete waiting[id]; }
    });
    keepDrawing();
  }

  function place(el, i, source) {
    var box = el.getBoundingClientRect(), gun = i.kind === "Weapons" && !i.thrown, upright = el.classList.contains("gun");
    // How large the square around the model should be. Guns are long and low, so theirs may be larger than the box.
    var size = !gun ? Math.min(box.width, box.height) * (el.classList.contains("slot") ? 0.72 : 1)
      : upright ? (i.pistol ? box.width * 1.15 : box.height * 0.92)
      : Math.min(box.width, box.height * 1.4);
    if (gun && source.along && source.across) {
      // The DLL measured how much of the square the weapon fills, so make it as large as fits, clear of the labels.
      var slot = el.classList.contains("slot"), along = upright ? box.height * 0.82 : box.width * 0.9, across = upright ? box.width * 0.9 : box.height * (slot ? 0.58 : 0.86);
      size = Math.min(along / source.along, across / source.across);
    }
    var side = Math.max(size, SHARP), px = Math.round;
    return {
      id: el.dataset.id, nifPaths: source.files, matSwap: source.swaps || "", formType: i.kind === "Weapons" ? "WEAP" : i.kind === "Armor" ? "ARMO" : i.kind === "Ammo" ? "AMMO" : "MISC",
      x: px(box.left + (box.width - side) / 2), y: px(box.top + (box.height - side) / 2), w: px(side), h: px(side),
      clipX: px(box.left), clipY: px(box.top), clipW: px(box.width), clipH: px(box.height),
      // The camera looks down at 35 degrees. Tilting a gun back by as much shows it from the side, and a person from the front.
      zoom: size / side, pitch: gun || i.standing ? -35 : 0, roll: upright ? -90 : 0, yaw: 0, spin: 0, brightness: source.dim ? 0.35 : 1
    };
  }

  // PrismaUI only works on models in frames where the page has changed. On a still page a model that is ready
  // would wait for the next mouse move, so change something nobody can see until all are done.
  function keepDrawing() {
    giveUp = Date.now() + 10000;
    if (ticking) return;
    ticking = true;
    var spare = 5, on = false;
    (function tick() {
      if (Object.keys(waiting).length) spare = 5; else spare--;
      if (spare < 0 || Date.now() > giveUp) { ticking = false; return; }
      on = !on;
      $("#tick").style.opacity = on ? 0.02 : 0.01;
      setTimeout(tick, 16);
    })();
  }

  // The DLL's answer to gameModels.
  window.showModels = function (json) {
    var m = JSON.parse(json);
    sources[m.key] = { files: m.files, swaps: m.swaps, dim: m.dim, along: m.along, across: m.across };
    if (open) drawModels();
  };

  function hideModels() {
    if (window.__prismaUI_modelPreview) window.__prismaUI_modelPreview.hide({});
    shown = {}; waiting = {};
  }

  function watchModels() {
    var preview = window.__prismaUI_modelPreview;
    if (!preview || !preview.onStatus || watchModels.done) return;
    watchModels.done = true;
    preview.onStatus(function (s) {
      var place = shown[s.id], el = document.querySelector('[data-id="' + s.id + '"]');
      if (!place) return;
      if (s.phase !== "loaded") delete waiting[s.id];
      place.ok = !!s.ok;
      if (el) el.classList.toggle("model", place.ok);
      if (!s.ok) console.log("3D model failed: " + s.error + " (" + place.key + ")");
    });
  }

  // Empty places show a faint picture of a real model, which the DLL draws from the installed files. More sets of files
  // may follow; the first that is installed is used. Until it arrives, or without any, the drawing stays.
  var AK = "Weapons\\ZavodArms\\Kalakpack\\", M4 = "WarfightersWorkshop\\MWR\\M4A1\\", M9 = "M9A1NV\\", COMBAT = "Armor\\CombatArmor\\";
  var each = function (folder, names) { return names.split(" ").map(function (n) { return folder + n + ".nif"; }).join("|"); };
  var GHOSTS = {
    ar: ["side", 640, "Weapons\\HandMade\\Recievers\\DummyReciever.nif|" + each(M4, "Body Barrel Stock PGrip Mag Muzzle")],
    ak: ["side", 640, "Weapons\\HandMade\\Recievers\\DummyReciever.nif|" + each(AK, "AK74M_Receiver Attachments\\AKS74U_PistolGrip_STD Attachments\\AK74M_Stock_STD Attachments\\AK74M_Handguard_STD Attachments\\AK74_Muzzle_STD Attachments\\AK74_Mag_30_STD")],
    m9: ["side", 400, each(M9, "M9_Receiver Barrels\\M9_Barrel_Light Grips\\M9_Grip M9_Magazine")],
    knife: ["top", 400, "Weapons\\Knife\\1stPersonKnife.nif|Weapons\\Knife\\Blade.nif"],
    grenade: ["side", 300, "Weapons\\Grenade\\GrenadeFrag.nif"],
    helmet: ["front", 400, each(COMBAT, "M_Helmet")], outfit: ["front", 400, "Armor\\ArmyFatigues\\FatiguesM.nif"],
    chest: ["front", 300, each(COMBAT, "M_Torso_Lite")], arm: ["side", 300, each(COMBAT, "M_Arm_Lite_R")], leg: ["side", 300, each(COMBAT, "M_Leg_Lite_R")]
  };
  var ghosts = {}, asking = "";

  function ghost(name, drawing, cls) { return '<span class="ghost ' + (cls || "") + '" data-ghost="' + name + '">' + drawing + "</span>"; }

  function drawGhosts() {
    var next = "";
    document.querySelectorAll("[data-ghost]").forEach(function (el) {
      var name = el.dataset.ghost, g = ghosts[name];
      if (!g) { next = next || name; return; }
      if (!g.width || el.querySelector("canvas")) return;
      var canvas = document.createElement("canvas"), to = canvas.getContext("2d");
      canvas.width = g.width; canvas.height = g.height;
      var picture = to.createImageData(g.width, g.height), color = data.color;
      for (var i = 0; i < g.mask.length; i++) {
        picture.data[i * 4] = color[0]; picture.data[i * 4 + 1] = color[1]; picture.data[i * 4 + 2] = color[2];
        picture.data[i * 4 + 3] = g.mask.charCodeAt(i);
      }
      to.putImageData(picture, 0, 0);
      el.replaceChildren(canvas);
    });
    // One at a time, so that the game never stops for long.
    if (next && !asking && window.gameGhost) { asking = next; call("gameGhost", [next].concat(GHOSTS[next]).join(">")); }
  }

  window.showGhost = function (json) {
    var g = JSON.parse(json);
    ghosts[g.name] = { width: g.width, height: g.height, mask: atob(g.mask) };
    asking = "";
    if (open) drawGhosts();
  };

  function slot(label, i, vacant, cls) {
    return '<button class="slot ' + (cls || "") + (i ? "" : " vac") + (i && i.row === selected ? " sel" : "") + (i && i.equipped && i.kind === "Weapons" ? " held" : "") + '"' + (i ? ' data-row="' + i.row + '" data-model="' + i.row + '" data-id="' + label + '"' : "") + ">" +
      (i ? picture(i) : vacant) + '<span class="t">' + label + "</span>" + (i ? '<span class="n">' + esc(i.name) + "</span>" : "") + "</button>";
  }

  function drawEquip() {
    var worn = data.items.filter(function (i) { return i.equipped; });
    var find = function (test) { return worn.filter(test)[0]; };
    var piece = function (bits) { return find(function (i) { return i.kind === "Armor" && covers(i, bits); }); };
    var outfit = piece(OUTFIT), covered = outfit && PIECES.every(function (p) { return piece([p[1]]) === outfit; });
    var weapon = function (n) { return data.items[data.slots[n]]; };
    $("#equip").innerHTML = '<h2><span>Equipment</span></h2><div class="in"><div class="doll">' +
      slot("Primary 1", weapon(0), ghost("ar", art.ak), "tall gun") +
      slot("Primary 2", weapon(1), ghost("ak", art.ak), "tall gun") +
      slot("Head", piece(HEAD), ghost("helmet", art.helm)) + slot("Outfit", outfit, ghost("outfit", art.vest)) + '</div><div class="trio">' +
      slot("Sidearm", weapon(2), ghost("m9", art.pist)) +
      slot("Melee", weapon(3), ghost("knife", art.blade)) +
      slot("Thrown", weapon(4), ghost("grenade", art.gren, "stand")) + '</div><div class="sub">Armor pieces' + (covered ? "<i>all covered by the outfit</i>" : "") + '</div><div class="five">' +
      PIECES.map(function (p) {
        var i = piece([p[1]]), vacant = ghost(p[1] === 11 ? "chest" : p[1] < 14 ? "arm" : "leg", art.limb, p[0][0] === "L" ? "left" : "");
        return i && i === outfit ? '<div class="slot vac cover">' + vacant + '<span class="t">' + p[0] + "</span></div>" : slot(p[0], i, vacant);
      }).join("") + "</div></div>";
  }

  function drawList() {
    var list = $(".list"), top = list.scrollTop;
    $(".tabs").innerHTML = ["All"].concat(KINDS).map(function (t) { return '<button data-tab="' + t + '"' + (t === tab ? ' class="on"' : "") + ">" + t + "</button>"; }).join("");
    list.innerHTML = visible().map(function (i) {
      return '<button class="row' + (i.row === selected ? " sel" : "") + (i.equipped ? " worn" : "") + '" data-row="' + i.row + '">' + picture(i) +
        '<span class="nm">' + esc(i.name) + "</span><span>" + i.count + "</span><span>" + num(i.weight * i.count) + "</span><span>" + i.value + "</span></button>";
    }).join("");
    list.scrollTop = top;
    $(".foot").innerHTML = "<span>" + svg("20 20", P("M7 6A3.4 3.4 0 1 1 13 6H15L18 18H2L5 6zM8.6 6H11.4A1.6 1.6 0 1 0 8.6 6z")) + Math.round(data.weight) + " / " + Math.round(data.capacity) + "</span><span>" + data.caps + " caps</span>";
  }

  function draw() {
    clearTimeout(pause);
    if (page !== "inventory") return;
    drawEquip(); drawGhosts(); drawList(); drawCard(); drawModels(); drawKeys();
  }

  // The mouse is on another item. The list stays as it is, so a click that is under way still counts, and the
  // model waits until the mouse rests, or crossing the list would load every one.
  function hover(row) {
    selected = row;
    document.querySelectorAll("[data-row]").forEach(function (el) { el.classList.toggle("sel", Number(el.dataset.row) === row); });
    if (shown.item) { window.__prismaUI_modelPreview.hide({ id: "item" }); delete shown.item; delete waiting.item; }
    drawCard(); drawKeys();
    clearTimeout(pause);
    pause = setTimeout(function () { if (open) drawModels(); }, 120);
  }

  function drawKeys() {
    var i = data.items[selected];
    var gun = i && i.kind === "Weapons", locked = gun && data.limit && data.combat, slotted = inSlot(i);
    var show = function (act, on) { $("[data-act=" + act + "]").style.display = on ? "" : "none"; };
    $("[data-act=equip]").style.visibility = usable(i) ? "" : "hidden";
    $("#verb").textContent = i && i.kind === "Aid" ? "Use" : !gun ? (i && i.equipped ? "Unequip" : "Equip") : i.equipped ? "Put away" : slotted || !data.limit ? "Draw" : locked ? "Locked in combat" : "Equip";
    show("primary1", gun && i.fits === 0 && data.limit && !data.combat);
    show("primary2", gun && i.fits === 0 && data.limit && !data.combat);
    show("unslot", slotted && data.limit && !data.combat);
    show("drop", i && !i.quest);
    $("#keys").style.display = dropping ? "none" : "";
    $("#drop").style.display = dropping ? "" : "none";
    if (dropping) $("#many").textContent = dropping + " / " + i.count;
  }

  function swappable(i) { return !!i && i.kind === "Weapons" && !!i.gun; }
  // The guns in the weapon slots, for the attachments page.
  function slotted() { return data.slots.filter(function (row, n) { return data.slots.indexOf(row) === n && swappable(data.items[row]); }); }
  function showGun(row) {
    selected = row;
    picked = 0;
    call("gameAttach", data.list + " " + row);
  }

  // The key that puts a gun in a primary slot is the one that draws from it in the game. Without one it is 2 or 3 here.
  function slotKey(n) { return data.slotKeys && data.slotKeys[n] || 50 + n; }
  function keyName(code) { return { 189: "-", 187: "=", 20: "Caps", 192: "`", 164: "Alt" }[code] || String.fromCharCode(code); }

  function inSlot(i) { return !!i && data.slots.indexOf(i.row) >= 0; }

  // After an equip the game may merge or split stacks, so the row numbers change. Keep the same item selected.
  function sameItem(old) {
    var like = function (i) { return i.id === old.id && i.name === old.name && i.parts.join() === old.parts.join(); };
    var all = data.items.filter(like);
    return all.filter(function (i) { return i.equipped === old.equipped; })[0] || all[0];
  }

  window.showList = function (json) {
    var old = data.items[selected], at = visible().indexOf(old);
    data = JSON.parse(json);
    data.items.forEach(function (i, n) { i.row = n; });
    document.documentElement.style.setProperty("--g", data.color.join(","));
    $("#keys [data-act=primary1] b").textContent = keyName(slotKey(0));
    $("#keys [data-act=primary2] b").textContent = keyName(slotKey(1));
    var next = old && sameItem(old), rest = visible();
    if (!next || next.quest) dropping = 0;
    else dropping = Math.min(dropping, next.count);
    // Once the last one is used or dropped, go on to its neighbor, as the Pip-Boy does.
    next = next || open && at >= 0 && rest[Math.min(at, rest.length - 1)] || data.items.filter(function (i) { return i.equipped && i.kind === "Weapons"; })[0] || visible()[0];
    selected = next ? next.row : -1;
    if (!open) { page = "inventory"; last = {}; }
    if (!logCanvas.done) logCanvas();
    open = true;
    watchModels();
    drawPages();
    draw();
  };
  // Why the game didn't equip or use something. Its own message is behind the panel.
  window.showRefusal = function (text) {
    $("#refusal").textContent = text;
    $("#refusal").style.display = "";
    clearTimeout(refused);
    refused = setTimeout(function () { $("#refusal").style.display = "none"; }, 4000);
  };
  window.onClose = function () {
    clearTimeout(refused);
    $("#refusal").style.display = "none";
    clearTimeout(later);
    clearTimeout(pause);
    clearTimeout(again);
    stopMoving();
    drag = null;
    armed = -1;
    note = "";
    codex.reset();
    open = false;
    dropping = 0;
    hideModels();
  };

  // The other pages show what the game's Pip-Boy shows. The names of the values are the game's own.
  // A tab at the top has one page or several, with tabs of their own.
  var TABS = [["inventory", ["inventory", "attachments", "rig"]], ["status", ["status"]], ["data", ["quests", "workshops", "statistics"]], ["codex", ["bestiary", "weapons", "armor", "ammo"]], ["map", ["map"]], ["radio", ["radio"]]];
  var NAMES = { inventory: "Gear", attachments: "Attachments", rig: "Rig", quests: "Quests", workshops: "Workshops", statistics: "Stats", bestiary: "Bestiary", weapons: "Weapons", armor: "Armor", ammo: "Ammo" };
  var last = {};  // the page each top tab was left on
  var page = "inventory", seen = {}, picked = 0, picks = [], again = 0;

  function tabOf(name) { return TABS.filter(function (t) { return t[1].indexOf(name) >= 0; })[0]; }
  function subs() { return tabOf(page)[1].filter(function (p) { return p !== "rig" || data.rig; }); }

  function goTo(name) {
    if (name === page) return;
    // Without the rig's data its plugin has its own screen.
    if (name === "rig" && !data.rigPage) { actions.rig(); return; }
    if (name === "attachments") { actions.attach(); return; }
    var changed = page === "rig";  // it may have used up a pouch or put a rig on
    dropping = 0;
    leave(name);
    drawPages();
    if (changed) call("gameRefresh");
    if (page === "inventory") draw();
    else { hideModels(); drawPage(); if (page === "rig") call("gameRigState"); else if (codex.has(page)) call("gameCodex"); else call("gameTab", page); }
  }
  function goToTab(by) {
    var at = TABS.indexOf(tabOf(page)) + by;
    if (TABS[at]) goTo(last[TABS[at][0]] || TABS[at][1][0]);
  }
  // Puts another page in place of this one. What was chosen on it is forgotten.
  function leave(name) {
    page = name;
    if (name === "rig") seen.rig = null;
    if (name !== "attachments" && name !== "rig") last[tabOf(name)[0]] = name;
    picked = 0;
    picks = [];
    armed = -1;
    note = "";
    codex.leave();
    clearTimeout(pause);
    clearTimeout(again);
    stopMoving();
  }

  function drawPages() {
    var main = page === "inventory", top = tabOf(page), more = subs();
    $(".pages").innerHTML = TABS.map(function (t) { return '<button data-page="' + (last[t[0]] || t[1][0]) + '"' + (t === top ? ' class="on"' : "") + ">" + t[0] + "</button>"; }).join("");
    $(".subs").innerHTML = more.length < 2 ? "" : more.map(function (p) { return '<button data-page="' + p + '"' + (p === page ? ' class="on"' : "") + ">" + NAMES[p] + "</button>"; }).join("");
    $(".now").innerHTML = esc(data.place || "") + (data.hour === undefined ? "" : "<b>" + clock(data.hour) + "</b>");
    $("#main").style.display = main ? "" : "none";
    $("#page").style.display = main ? "none" : "block";
    $("#keys").style.display = main ? "" : "none";
    $("#keys2").style.display = main ? "none" : "";
    document.querySelectorAll("[data-act=next]").forEach(function (b) { b.style.display = more.length < 2 ? "none" : ""; });
    $("#drop").style.display = "none";
  }
  function clock(hour) { var m = Math.floor(hour * 60 + 0.01); return Math.floor(m / 60) + ":" + ("0" + m % 60).slice(-2); }

  // The DLL's answer to gameAttach and gameFit, right after a new list. Without a row the gun is gone.
  window.showAttachments = function (json) {
    var got = JSON.parse(json);
    if (!open || page !== "attachments") return;
    if (got.row === undefined) { leaveAttachments(); return; }
    selected = got.row;
    seen.attachments = got;
    drawPage();
    if (picked >= picks.length && picks.length) { picked = picks.length - 1; drawPage(); }
    drawModels();
  };
  function leaveAttachments() {
    hideModels();
    leave("inventory");
    drawPages();
    draw();
  }

  // The DLL's answer to gameRigState and gameRigDo. Empty if Rig.dll has nothing to show yet.
  window.showRigState = function (json) {
    if (!open || page !== "rig") return;
    var got = json ? JSON.parse(json) : null, first = !seen.rig, at = picked;
    if (!got) { goTo("inventory"); actions.rig(); return; }
    rig.take(got);
    seen.rig = got;
    picked = first ? rig.current() : at;
    drawPage();
    if (picked >= picks.length) { picked = Math.max(0, picks.length - 1); drawPage(); }
  };
  function toPouch(moved) {
    if (moved) { picked = rig.current(); drawPage(); }
    return moved;
  }

  // The DLL's answer to gameTab.
  window.showTab = function (json) {
    var got = JSON.parse(json);
    seen[got.tab] = got;
    if (!open || got.tab !== page) return;
    if (wanted && page === "map") {
      // Another page asked to see this place on the map.
      outside = true;
      drawPage();
      picked = Math.max(0, places().map(function (l) { return l.LocationMarkerFormId; }).indexOf(wanted));
      wanted = 0;
      drawPage();
      showPlace();
      return;
    }
    drawPage();
  };
  var wanted = 0;  // the map marker to show once the map is here

  function panel(title, cls, body) { return '<div class="pan ' + cls + '"><h2><span>' + esc(title) + '</span></h2><div class="in">' + body + "</div></div>"; }
  function scroll(body) { return '<div class="scroll">' + body + "</div>"; }
  function list(value) { return Array.isArray(value) ? value : []; }
  function known(label, value, unit) { return value === undefined || value === null ? "" : kv(label, (typeof value === "number" ? num(value) : value) + (unit || "")); }

  function drawPage() {
    var got = seen[page], old = $("#page .scroll"), top = old ? old.scrollTop : 0, floor = $("#floor");
    var body = got ? drawers[page](got) : panel(page, "half", '<div class="text">Loading</div>');
    $("#page").innerHTML = page === "map" && got || page === "attachments" && got && !got.none ? body : '<div class="cols">' + body + "</div>";
    var now = $("#page .scroll"), book = codex.has(page);
    if (now) now.scrollTop = top;
    $("#page").className = book ? "codex" : "";
    var pick = picks[picked], verb = pick && pick.verb;
    $("#keys2 [data-act=act]").style.display = verb ? "" : "none";
    $("#verb2").textContent = verb || "";
    $("#keys2 [data-act=variant]").style.display = book && got && codex.variants() > 1 ? "" : "none";
    $("#keys2 [data-act=find]").style.display = book ? "" : "none";
    $("#keys2 [data-act=pipboy]").style.display = book ? "none" : "";
    var floors = page === "map" && !!plan();
    $("#keys2 [data-act=off]").style.display = page === "rig" && got && rig.removable() ? "" : "none";
    $("#keys2 [data-act=mark]").style.display = page === "map" && (!floors || outside) ? "" : "none";
    $("#keys2 [data-act=floor]").style.display = floors ? "" : "none";
    $("#other").textContent = outside ? "Floor plan" : "World map";
    if (page === "map" && got && $("#map")) {
      // The picture and the floor take long to draw, so the ones that are there are used again.
      if (floor && $("#floor") && drawn && drawn.el === floor && drawn.plan === plan()) $("#floor").replaceWith(floor);
      var picture = pictures[got.map && got.map.WorldMapTexture];
      if (!$("#floor") && picture && picture.nodeType) $("#sheet").appendChild(picture);
      placeMap();
    }
    if (page === "status" && got) moveBoy();
    if (page === "radio" && got) showRadio();
    if (book && got) showFigure();
  }
  // The model of the encyclopedia's entry. It waits until the choice rests, or going down the list would load every one.
  function showFigure() {
    var line = $(".pick.sel"), i = codex.model(), key = i && i.models.join("|") + (i.swaps ? ">" + i.swaps : "");
    if (codex.reveal() && line) line.scrollIntoView({ block: "nearest" });
    if (shown.codex && shown.codex.key !== key) { window.__prismaUI_modelPreview.hide({ id: "codex" }); delete shown.codex; delete waiting.codex; }
    clearTimeout(pause);
    pause = setTimeout(function () { if (open) drawModels(); }, 120);
  }

  // A line of a list the mouse or the arrow keys can select. verb is what E does, run does it.
  function pick(left, right, dim, verb, run) { return pickRow("<span>" + esc(left) + "</span><span>" + esc(right) + "</span>", dim ? "off" : "", verb, run); }
  function pickRow(cells, cls, verb, run) {
    var n = picks.push({ verb: verb, run: run }) - 1;
    return '<button class="pick ' + cls + (n === picked ? " sel" : "") + '" data-pick="' + n + '">' + cells + "</button>";
  }
  // Red when there is little left, unless it is calm.
  function bar(part, calm) { return '<div class="bar' + (part < 0.3 && !calm ? " low" : "") + '"><i style="width:' + Math.round(Math.max(0, Math.min(1, part || 0)) * 100) + '%"></i></div>'; }

  // The game's own drawings, from its interface files. The DLL sends a file, swf.js reads it.
  var arts = {};
  function artOf(file) {
    if (!arts[file]) { arts[file] = "asked"; call("gameArt", file); }
    return arts[file].draw ? arts[file] : null;
  }
  window.showArt = function (json) {
    var got = JSON.parse(json);
    arts[got.name] = "none";
    try {
      if (got.file) arts[got.name] = window.readSwf(Uint8Array.from(atob(got.file), function (c) { return c.charCodeAt(0); }));
      else console.log("no drawing " + got.name);
    } catch (e) { console.log("drawing " + got.name + " can't be read: " + e.message); }
    if (open && (page === "status" || page === "map") && seen[page]) drawPage();
  };

  // The Vault Boys on the status page move.
  var moving = 0, beat = 0;
  function stopMoving() { clearTimeout(moving); scope.stop(); }
  function moveBoy() {
    clearTimeout(moving);
    var s = seen.status.stats || {}, body = artOf("Components\\ConditionClips\\Condition_Body_" + (s.BodyFlags || 0) + ".swf"), head = artOf("Components\\ConditionClips\\Condition_Head.swf");
    var stat = list(seen.status.special)[picked], figure = stat && FIGURES[picked] ? artOf("Components\\VaultBoys\\Special\\" + FIGURES[picked] + ".swf") : null;
    var frame = function (el, art, room, inside) {
      if (!el || !art) return;
      var b = art.box();
      el.innerHTML = '<svg viewBox="' + [b[0], b[1] - room, b[2], b[3] + room].join(" ") + '">' + art.draw("", beat % art.frames(), inside) + "</svg>";
    };
    (function step() {
      if (!open || page !== "status") return;
      frame($("#boy .body"), body, 62, { Head_mc: head ? head.draw("", s.HeadFlags || 0) : "" });
      frame($(".fig"), figure, 0);
      beat++;
      if (body || figure) moving = setTimeout(step, 42);
    })();
  }
  // In the order the game lists them.
  var FIGURES = ["Strength", "Perception", "Endurance", "Charisma", "Intelligence", "Agility", "Luck"];

  var scope = window.radioScope();
  function stations() {
    return list(seen.radio && seen.radio.radio).slice().sort(function (a, b) { return (b.inRange ? 1 : 0) - (a.inRange ? 1 : 0) || String(a.text).localeCompare(String(b.text)); });
  }
  // The station that plays, or else the one chosen in the list.
  function tuned() { return stations().filter(function (r) { return r.active; })[0] || stations()[picked]; }
  function showRadio() {
    var r = tuned();
    scope.show(data.color.join(","), r && r.frequency, stations().map(function (r) { return r.frequency; }), !!r && !!r.active);
  }

  // The numbers the game gives to kinds of damage.
  var RESISTS = { 1: "Damage Threshold", 2: "Poison Resistance", 3: "Fire Threshold", 4: "Energy Threshold", 5: "Cold Threshold", 6: "Radiation Resistance" };

  // The map. Its picture covers the square between the world's corners (Extents), so a place's share of the way
  // across is where it goes. view is the middle of what is shown, in those shares, and how far it is zoomed in.
  var pictures = {}, view = { x: 0.5, y: 0.5, zoom: 1 }, viewOf = "", armed = -1, note = "", drag = null, pointer = null;

  function share(world, x, y) {
    var e = world.Extents;
    return { x: (x - e.NWX) / (e.NEX - e.NWX), y: (y - e.NWY) / (e.SWY - e.NWY) };
  }
  // Inside, the map page starts with a floor plan. L switches to the world map and back. The plan is a square world
  // of its own, around the floor, with the ways out as its places.
  var outside = false;
  function plan() { return seen.map && seen.map.plan; }
  function world() {
    var p = plan();
    if (!p || outside) return seen.map && seen.map.map && seen.map.map.World;
    if (!p.world) {
      var low = [Infinity, Infinity], high = [-Infinity, -Infinity];
      for (var i = 0; i < p.points.length; i++) if (i % 3 < 2) { low[i % 3] = Math.min(low[i % 3], p.points[i]); high[i % 3] = Math.max(high[i % 3], p.points[i]); }
      var half = Math.max(high[0] - low[0], high[1] - low[1], 100) * 0.54, x = (low[0] + high[0]) / 2, y = (low[1] + high[1]) / 2;
      p.world = {
        Extents: { NWX: x - half, NEX: x + half, NWY: y + half, SWY: y - half }, Player: { X: p.me[0], Y: p.me[1], Rotation: p.me[3] },
        Locations: list(p.exits).map(function (e) { return { Name: e.to ? "To " + e.to : e.name, X: e.at[0], Y: e.at[1], Visible: true, Discovered: true, exit: true }; })
      };
    }
    return p.world;
  }

  // Draws the floor in the size it has now, so its lines stay sharp. What is on the player's level stands out.
  var LEVEL = 130;  // about the height of a man
  var drawn = null, soon = 0;  // where the floor on show was drawn
  function placeFloor(left, top, side) {
    clearTimeout(soon);
    if (!drawn || drawn.el !== $("#floor")) { drawFloor(left, top, side); return; }
    // Drawing a large place takes a while. So move and stretch what is there, and draw it anew once the mouse rests.
    var by = side / drawn.side;
    drawn.el.style.transform = "translate(" + (left - drawn.left * by) + "px," + (top - drawn.top * by) + "px) scale(" + by + ")";
    soon = setTimeout(function () { if (open && page === "map" && $("#floor")) drawFloor(left, top, side); }, 120);
  }
  function drawFloor(left, top, side) {
    var el = $("#floor"), p = plan(), box = $("#map").getBoundingClientRect(), at = p.points, f = p.faces, e = p.world.Extents, scale = side / (e.NEX - e.NWX);
    if (el.width !== Math.round(box.width) || el.height !== Math.round(box.height)) { el.width = Math.round(box.width); el.height = Math.round(box.height); }
    var pen = el.getContext("2d"), color = "rgba(" + data.color.join(",") + ",";
    var x = function (n) { return left + (at[n * 3] - e.NWX) * scale; }, y = function (n) { return top + (e.NWY - at[n * 3 + 1]) * scale; };
    pen.clearRect(0, 0, el.width, el.height);
    el.style.transform = "none";
    drawn = { el: el, plan: p, left: left, top: top, side: side };
    [false, true].forEach(function (here) {
      var faces = [];
      for (var i = 0; i < f.length; i += 4) {
        var high = (at[f[i] * 3 + 2] + at[f[i + 1] * 3 + 2] + at[f[i + 2] * 3 + 2]) / 3 - p.me[2];
        if (Math.abs(high) < LEVEL === here) faces.push(i);
      }
      pen.beginPath();
      faces.forEach(function (i) { pen.moveTo(x(f[i]), y(f[i])); pen.lineTo(x(f[i + 1]), y(f[i + 1])); pen.lineTo(x(f[i + 2]), y(f[i + 2])); pen.closePath(); });
      pen.fillStyle = color + (here ? 0.26 : 0.08) + ")";
      pen.fill();
      pen.beginPath();
      faces.forEach(function (i) {
        for (var k = 0; k < 3; k++) if (f[i + 3] >> k & 1) { pen.moveTo(x(f[i + k]), y(f[i + k])); pen.lineTo(x(f[i + (k + 1) % 3]), y(f[i + (k + 1) % 3])); }
      });
      pen.lineWidth = here ? 2.5 : 1.2;
      pen.strokeStyle = color + (here ? 1 : 0.35) + ")";
      pen.stroke();
      // Dashes where it goes on to a part you haven't been to.
      pen.beginPath();
      faces.forEach(function (i) {
        for (var k = 0; k < 3; k++) if (f[i + 3] >> k & 8) { pen.moveTo(x(f[i + k]), y(f[i + k])); pen.lineTo(x(f[i + (k + 1) % 3]), y(f[i + (k + 1) % 3])); }
      });
      pen.lineWidth = 1.2;
      pen.strokeStyle = color + (here ? 0.7 : 0.25) + ")";
      pen.setLineDash([4, 5]);
      pen.stroke();
      pen.setLineDash([]);
    });
  }
  function places() {
    // From the nearest on, so the arrow keys walk away from the player and back.
    var w = world() || {}, me = w.Player || { X: 0, Y: 0 }, far = function (l) { return Math.pow(l.X - me.X, 2) + Math.pow(l.Y - me.Y, 2); };
    return list(w.Locations).filter(function (l) { return l.Visible; }).sort(function (a, b) { return far(a) - far(b); });
  }

  function mapSize() { var box = $("#map").getBoundingClientRect(); return { box: box, side: Math.min(box.width, box.height) * view.zoom }; }

  // Puts the picture and everything on it where they belong. Moves what is there instead of drawing anew.
  function placeMap() {
    var el = $("#map");
    if (!el) return;
    var m = mapSize(), limit = function (at, room) { var half = room / m.side / 2; return half >= 0.5 ? 0.5 : Math.max(half, Math.min(1 - half, at)); };
    view.x = limit(view.x, m.box.width);
    view.y = limit(view.y, m.box.height);
    var left = m.box.width / 2 - view.x * m.side, top = m.box.height / 2 - view.y * m.side, sheet = $("#sheet");
    sheet.style.left = left + "px";
    sheet.style.top = top + "px";
    sheet.style.width = sheet.style.height = m.side + "px";
    if ($("#floor")) placeFloor(left, top, m.side);
    el.querySelectorAll("[data-x]").forEach(function (d) {
      d.classList.toggle("flip", left + d.dataset.x * m.side > m.box.width * 0.72);
      d.style.left = left + d.dataset.x * m.side + "px";
      d.style.top = top + d.dataset.y * m.side + "px";
    });
  }

  function zoomMap(by, at) {
    var m = mapSize(), dx = at.x - m.box.left - m.box.width / 2, dy = at.y - m.box.top - m.box.height / 2, old = m.side;
    view.zoom = Math.max(1, Math.min(8, view.zoom * by));
    var side = mapSize().side;
    view.x += dx / old - dx / side;
    view.y += dy / old - dy / side;
    placeMap();
  }

  // The DLL's answer to gameMapPicture.
  window.showMapPicture = function (json) {
    var got = JSON.parse(json);
    pictures[got.name] = "none";
    if (got.picture) {
      pictures[got.name] = new Image();
      pictures[got.name].src = "data:image/jpeg;base64," + got.picture;
    }
    if (open && page === "map") drawPage();
  };
  window.showNote = function (text) {
    note = text;
    armed = -1;
    if (open && page === "map") drawPage();
  };

  // The player's own marker: puts it under the mouse, or takes it away when the mouse is on it.
  function mark() {
    var w = world(), el = $("#map");
    if (!w || !el || !pointer || $("#floor")) return;
    var m = mapSize(), box = m.box, e = w.Extents;
    if (pointer.x < box.left || pointer.x > box.right || pointer.y < box.top || pointer.y > box.bottom) return;
    var x = view.x + (pointer.x - box.left - box.width / 2) / m.side, y = view.y + (pointer.y - box.top - box.height / 2) / m.side;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    var old = w.Custom || {}, at = old.Visible && share(w, old.X, old.Y);
    if (at && Math.abs(at.x - x) * m.side < 14 && Math.abs(at.y - y) * m.side < 14) {
      w.Custom = { Visible: false };
      call("gameMark", "");
    } else {
      w.Custom = { Visible: true, X: Math.round(e.NWX + x * (e.NEX - e.NWX)), Y: Math.round(e.NWY + y * (e.SWY - e.NWY)) };
      call("gameMark", w.Custom.X + " " + w.Custom.Y);
    }
    drawPage();
  }

  var drawers = {
    map: function (got) {
      picks = [];
      var inside = got.plan && !outside, w = world(), e = w && w.Extents;
      if (!e || e.NEX === e.NWX || e.SWY === e.NWY) return '<div class="cols">' + panel("Map", "half", '<div class="text">No map here</div>') + "</div>";
      var name = inside ? "" : got.map.WorldMapTexture || "", me = w.Player && share(w, w.Player.X, w.Player.Y);
      if (viewOf !== (inside ? "plan " + got.plan.name : name)) {
        viewOf = inside ? "plan " + got.plan.name : name;
        view = { x: me && !inside ? me.x : 0.5, y: me && !inside ? me.y : 0.5, zoom: inside ? 1 : 2.4 };
      }
      if (name && !pictures[name]) { pictures[name] = "asked"; call("gameMapPicture", name); }
      var dot = function (cls, x, y, more, inner) {
        var at = share(w, x, y);
        return at.x < 0 || at.x > 1 || at.y < 0 || at.y > 1 ? "" : '<div class="dot ' + cls + '" data-x="' + at.x.toFixed(5) + '" data-y="' + at.y.toFixed(5) + '" ' + (more || "") + ">" + (inner || "") + "</div>";
      };
      var dots = "", icons = inside ? null : artOf("Pipboy_MapPage.swf");
      places().forEach(function (l, n) {
        var chosen = n === picked, own = l.WorkshopOwned, kind = icons && MARKERS[l.type] && MARKERS[l.type] + "Marker", state = own ? "Settlement" : l.ClearedStatus ? "Cleared" : l.Discovered ? "" : "Not visited";
        var icon = kind && icons.frames(kind) ? '<svg viewBox="' + icons.box(kind).join(" ") + '">' + icons.draw(kind, l.Discovered ? 0 : 1) + "</svg>" : "";
        dots += dot((icon ? "icon " : "") + (l.Discovered ? "" : "new ") + (own ? "own " : "") + (chosen ? "sel" : ""), l.X, l.Y, 'data-pick="' + n + '"',
          icon + (chosen ? '<div class="tag">' + esc(l.Name) + (state ? "<i>" + state + "</i>" : "") + "</div>" : ""));
        picks.push({ verb: !l.exit && l.Discovered && (armed === n ? "Press again to travel" : "Fast travel"), run: function () {
          if (armed !== n) { armed = n; note = ""; drawPage(); return; }
          armed = -1;
          call("gameTravel", String(l.LocationMarkerFormId));
        } });
      });
      list(w.Quests).forEach(function (q) { dots += dot("goal2", q.X, q.Y); });
      if (w.Custom && w.Custom.Visible) dots += dot("flag", w.Custom.X, w.Custom.Y, "", '<svg viewBox="0 0 20 26"><path d="M10 1C5 1 1 5 1 10C1 16 10 25 10 25C10 25 19 16 19 10C19 5 15 1 10 1Z"/><circle cx="10" cy="10" r="3.6"/></svg>');
      if (me) dots += dot("me", w.Player.X, w.Player.Y, "", '<svg viewBox="-10 -10 20 20" style="transform:rotate(' + Math.round(w.Player.Rotation || 0) + 'deg)"><path d="M0-9L7 8L0 4L-7 8Z"/></svg>');
      var empty = picks.length ? "" : inside ? "No ways out found" : "No places found yet";
      return '<div id="map">' + (inside ? '<canvas id="floor"></canvas>' : "") + '<div id="sheet"></div>' + dots + "<h2>" + esc(inside ? got.plan.name || "Floor plan" : got.map.CurrWorldspace || "Map") + "</h2>" +
        (note || empty ? '<div class="note">' + esc(note || empty) + "</div>" : "") + '<div class="edge"></div></div>';
    },
    status: function (got) {
      var p = got.player || {}, s = got.stats || {}, pair = function (a, b) { return a === undefined ? undefined : Math.round(a) + " / " + Math.round(b); };
      picks = [];
      var left = known("Stimpaks", s.StimpakCount) + known("RadAway", s.RadawayCount) + known("Weight", pair(p.CurrWeight, p.MaxWeight)) + known("Caps", p.Caps) + known("Perk points", p.PerkPoints) +
        list(p.TotalResists).map(function (r) { return known(RESISTS[r.type] || "Resistance " + r.type, r.Value); }).join("");
      var limb = function (name, key, x, y) {
        var now = s[key + "Condition"];
        return now === undefined ? "" : '<div class="limb' + (now < 30 ? " low" : "") + '" style="left:' + x + "rem;top:" + y + 'rem"><b>' + name + "</b>" + bar(now / 100) + "</div>";
      };
      var vital = function (label, value, part, calm) { return "<div><p>" + label + "<b>" + value + "</b></p>" + bar(part, calm) + "</div>"; };
      // Seen from the front, his right side is on the left.
      var boy = '<div id="boy"><div class="body"></div>' + limb("Head", "Head", 24, 3) + limb("Torso", "Torso", 0, 6.6) + limb("Right arm", "RArm", 0, 15) + limb("Left arm", "LArm", 26.4, 14) + limb("Right leg", "RLeg", 0.4, 29) + limb("Left leg", "LLeg", 26, 29) +
        '<div class="vitals">' + vital("HP", pair(p.CurrHP, p.MaxHP), p.CurrHP / p.MaxHP) + vital("Level " + (p.XPLevel || ""), Math.round((p.XPProgressPct || 0) * 100) + "%", p.XPProgressPct, true) + vital("AP", pair(p.CurrAP, p.MaxAP), p.CurrAP / p.MaxAP) + "</div></div>";
      var special = list(got.special).map(function (v) {
        return pickRow("<span>" + esc(v.Name) + "</span><span>" + (v.Modifier ? (v.Modifier > 0 ? "+" : "") + num(v.Modifier) : "") + "</span><span>" + num(v.Value) + "</span>", "");
      }).join("");
      var chosen = list(got.special)[picked];
      var effects = list(s.ActiveEffects).map(function (group) {
        var lines = list(group.Effects).filter(function (e) { return e.IsActive !== false; }).map(function (e) {
          var size = e.Value ? (e.Value > 0 ? "+" : "") + num(e.Value) + (e.ShowAsPercent ? "%" : "") : "";
          return e.CustomDesc ? '<div class="text">' + esc(e.Name) + "</div>" : kv(esc(e.Name), [size, e.Duration ? "for " + time(Math.round(e.Duration)) : ""].filter(Boolean).join(" ") || "Yes");
        }).join("");
        return lines && '<div class="sub group">' + esc(group.Source || "Other") + "</div>" + lines;
      }).join("");
      return '<div class="pan" style="width:26rem"><h2><span>' + esc(p.PlayerName || "Status") + '</span></h2><div class="in">' + left + '<div class="sub">Effects</div>' + (effects ? scroll(effects) : '<div class="text">No active effects</div>') + "</div></div>" + boy +
        '<div class="pan special" style="width:27.5rem"><h2><span>Special</span></h2><div class="in"><div class="picks">' + special + '</div><div class="fig"></div>' + (chosen ? '<div class="text">' + esc(chosen.Description || "") + "</div>" : "") + "</div></div>";
    },
    quests: function (got) {
      picks = [];
      var quests = list(got.quests).filter(function (q) { return q.text; });
      quests = quests.filter(function (q) { return q.enabled; }).concat(quests.filter(function (q) { return !q.enabled; }));
      var chosen = quests[picked] || quests[picked = 0];
      var lines = quests.map(function (q) {
        return pick(q.text, !q.enabled ? "Done" : q.active ? "Following" : "", !q.enabled, q.enabled && (q.active ? "Stop following" : "Follow"), function () {
          call("gameQuest", q.formID + " " + q.instance + " " + q.type);
        });
      }).join("");
      var goals = chosen ? list(chosen.objectives).map(function (o) {
        var done = o.completed || o.failed;
        return '<div class="goal' + (done ? " done" : "") + '">' + (o.failed ? "Failed: " : o.completed ? "Done: " : "") + esc(o.text) + "</div>";
      }).join("") : "";
      return panel("Quests", "half", lines ? '<div class="picks scroll">' + lines + "</div>" : '<div class="text">No quests</div>') +
        (chosen ? panel(chosen.text, "half", (chosen.desc ? '<div class="text">' + esc(chosen.desc) + "</div>" : "") + (goals && '<div class="sub">Objectives</div>' + '<div class="scroll">' + goals + "</div>")) : "");
    },
    // What the game counts, sorted by the player's settlements. The columns are the game's own.
    workshops: function (got) {
      picks = [];
      var shops = list(got.workshops).filter(function (w) { return w.text; }), heads = [];
      shops.forEach(function (w) { list(w.workshopData).forEach(function (v) { if (heads.indexOf(v.text) < 0) heads.push(v.text); }); });
      if (!shops.length) return panel("Workshops", "half", '<div class="text">No workshops yet</div>');
      var width = ' style="--n:' + heads.length + '"';
      var lines = shops.map(function (w) {
        var cells = heads.map(function (h) {
          var v = list(w.workshopData).filter(function (v) { return v.text === h; })[0];
          return "<span" + (v && v.rating < 0 ? ' class="worse"' : "") + ">" + (v ? esc(num(v.value)) : "") + "</span>";
        }).join("");
        return pickRow("<span>" + esc(w.text) + "</span>" + cells, "shop", w.mapMarkerID && "Show on map", function () { wanted = w.mapMarkerID; goTo("map"); }).replace("<button", "<button" + width);
      }).join("");
      return '<div class="pan" style="width:89.3rem"><h2><span>Workshops</span></h2><div class="in"><div class="hd shop"' + width + "><span>Settlement</span>" + heads.map(function (h) { return "<span>" + esc(h) + "</span>"; }).join("") + '</div><div class="picks scroll">' + lines + "</div></div></div>";
    },
    statistics: function (got) {
      picks = [];
      var kinds = list(got.statistics).filter(function (k) { return k.text; }), chosen = kinds[picked] || kinds[picked = 0];
      if (!chosen) return panel("Stats", "half", '<div class="text">Nothing counted yet</div>');
      var lines = kinds.map(function (k) { return pick(k.text, ""); }).join("");
      return '<div class="pan" style="width:26rem"><h2><span>Stats</span></h2><div class="in"><div class="picks">' + lines + '</div></div></div><div class="pan" style="width:60.9rem"><h2><span>' + esc(chosen.text) + '</span></h2><div class="in">' +
        scroll(list(chosen.statArray).filter(function (v) { return v.value || v.showIfZero; }).map(function (v) { return known(esc(v.text), v.value); }).join("") || '<div class="text">Nothing counted yet</div>') + "</div></div>";
    },
    radio: function (got) {
      picks = [];
      var lines = stations().map(function (r) {
        return pick(r.text, r.active ? "Playing" : r.inRange ? Number(r.frequency).toFixed(1) : "Out of range", !r.inRange, r.active ? "Turn off" : r.inRange && "Listen", function () {
          call("gameRadio", String(Math.round(r.frequency * 100)));
        });
      }).join("");
      var now = tuned();
      return '<div class="pan" style="width:34rem"><h2><span>Stations</span></h2><div class="in">' + (lines ? '<div class="picks scroll">' + lines + "</div>" : '<div class="text">No stations</div>') + "</div></div>" +
        '<div class="pan" style="width:52.9rem"><h2><span>' + esc(now ? now.text : "Radio") + '</span></h2><div class="in"><div class="wave"><canvas id="wave"></canvas></div><div class="freq"><b>' + (now ? Number(now.frequency).toFixed(1) : "--") +
        "<small>MHz</small></b><span>" + (!now ? "" : now.active ? "Playing" : now.inRange ? "Off" : "Out of range") + '</span></div><div class="dial"><canvas id="dial"></canvas></div></div></div>';
    }
  };

  // The map's icons by the number the game gives to a kind of place, as in its own map page.
  var MARKERS = ("Cave City DiamondCity Encampment Factory Monument Metro MilitaryBase Landmark Office TownRuins UrbanRuins SancHills Settlement Sewer Vault Airfield BunkerHill Camper Car Church CountryClub CustomHouse DriveIn " +
    "ElevatedHighway FaneuilHall Farm FillingStation Forested Goodneighbor Graveyard Hospital IndustrialDome IndustrialStacks Institute IrishPride Junkyard Observatory Pier PondLake Quarry RadioactiveArea RadioTower Salem School " +
    "Shipwreck Submarine SwanPond SynthHead Town BoS Brownstone Bunker Castle Skyscraper Libertalia LowRise Minutemen PoliceStation Prydwen RailroadFaction Railroad Satellite Sentinel USSConstitution Mechanist RaiderSettlement " +
    "VassalSettlement PotentialVassalSettlement BottlingPlant Galactic Hub KiddieKingdom Monorail Rides Safari WildWest POI Disciples Operators Pack").split(" ");

  if (window.attachmentsPage) {
    drawers.attachments = window.attachmentsPage({
      start: function () { picks = []; }, picked: function () { return picked; },
      item: function (row) { return data.items[row] || {}; }, guns: slotted,
      picture: function (row) { return data.items[row] ? picture(data.items[row]) : ""; },
      numbers: function (i) { return numbers(i).filter(function (r) { return r[0] !== "Ammo"; }).concat([["Weight", num(i.weight)]]); }, pick: pick, panel: panel, list: list, esc: esc, call: call
    });
  }

  var rig = window.rigPage({
    start: function () { picks = []; }, pick: pick, kv: kv, esc: esc,
    send: function (change) {
      call("gameRigDo", change);
      // Putting a rig on finishes a moment later.
      if (/^gameWear/.test(change)) { clearTimeout(again); again = setTimeout(function () { if (open && page === "rig") call("gameRigState"); }, 400); }
    }
  });
  drawers.rig = rig.draw;

  var codex = window.codexPage({
    start: function () { picks = []; }, picked: function () { return picked; }, choose: function (n) { picked = n; },
    draw: function () { if (open && codex.has(page)) drawPage(); }, pick: pick, kv: kv, esc: esc, call: call
  });
  Object.keys(NAMES).filter(codex.has).forEach(function (name) { drawers[name] = function () { return codex.draw(name); }; });
  // The DLL's answer to gameCodex.
  window.showCodex = function (json) {
    codex.show(JSON.parse(json));
    Object.keys(NAMES).filter(codex.has).forEach(function (name) { seen[name] = true; });
    if (open && codex.has(page)) drawPage();
  };

  function act() {
    var chosen = picks[picked];
    if (!chosen || !chosen.verb) return;
    chosen.run();
    if (page === "map" || page === "workshops" || page === "rig") return;
    clearTimeout(again);
    if (page === "attachments") {
      again = setTimeout(function () { if (open && page === "attachments") call("gameAttach", data.list + " " + selected); }, 400);
      return;
    }
    again = setTimeout(function () { if (open && page !== "inventory") call("gameTab", page); }, 300);
  }

  function choose(n) {
    if (n === picked || n < 0 || n >= picks.length) return;
    picked = n;
    armed = -1;
    drawPage();
    if (page === "attachments") drawModels();
  }

  function refreshSoon() {
    // Some changes finish a moment later.
    clearTimeout(later);
    later = setTimeout(function () { call("gameRefresh"); }, 400);
  }
  function changeSlot(name, i) {
    if (!i || i.kind !== "Weapons" || !data.limit || data.combat || name !== "gameUnslot" && i.fits !== 0) return;
    call(name, data.list + " " + i.row);
    refreshSoon();
  }

  var actions = {
    equip: function () {
      var i = data.items[selected];
      if (!usable(i) || i.kind === "Weapons" && data.limit && data.combat && !i.equipped && !inSlot(i)) return;
      call("gameEquip", data.list + " " + i.row);
      refreshSoon();
    },
    // One item goes at once. For a stack, ask how many.
    drop: function () {
      var i = data.items[selected];
      if (!i || i.quest) return;
      if (i.count > 1 && !dropping) { dropping = 1; draw(); return; }
      call("gameDrop", data.list + " " + i.row + " " + (dropping || 1));
      dropping = 0;
      draw();
      refreshSoon();
    },
    less: function () { many(-1); },
    more: function () { many(1); },
    all: function () { many(Infinity); },
    keep: function () { dropping = 0; draw(); },
    primary1: function () { changeSlot("gameSlot1", data.items[selected]); },
    primary2: function () { changeSlot("gameSlot2", data.items[selected]); },
    unslot: function () { if (inSlot(data.items[selected])) changeSlot("gameUnslot", data.items[selected]); },
    sort: function () { sort = (sort + 1) % SORTS.length; draw(); },
    act: act,
    mark: mark,
    floor: function () { if (page !== "map" || !plan()) return; outside = !outside; picked = 0; armed = -1; note = ""; drawPage(); },
    pipboy: function () { call("gamePipboy"); },
    rig: function () { if (data.rigPage && page !== "rig") goTo("rig"); else if (data.rig && !data.rigPage) call("gameRig"); },
    off: function () { if (page === "rig" && seen.rig) rig.remove(); },
    attach: function () {
      // From a gun in the list this is about that gun. Otherwise it is about the one in hand, or the first in a slot.
      var guns = slotted(), held = guns.filter(function (row) { return data.items[row].equipped; });
      var row = page === "inventory" && swappable(data.items[selected]) ? selected : held.concat(guns)[0];
      hideModels();
      leave("attachments");
      seen.attachments = row === undefined ? { none: true } : null;
      drawPages();
      drawPage();
      if (row !== undefined) showGun(row);
    },
    variant: function () { codex.turn(1); },
    find: function () { codex.find(); },
    next: function () { var all = subs(); if (all.length > 1) goTo(all[(all.indexOf(page) + 1) % all.length]); },
    back: function () { if (page === "attachments") leaveAttachments(); else if (page === "rig") goTo("inventory"); },
    close: function () { call("gameClose"); }
  };
  // On the attachments page: the next gun in a weapon slot. False if there is no other.
  function turn(by) {
    var guns = slotted(), at = guns.indexOf(selected) + by, next = guns[at < 0 ? guns.length - 1 : at % guns.length];
    if (next === undefined || next === selected) return false;
    showGun(next);
    return true;
  }
  function many(by) {
    dropping = Math.max(1, Math.min(data.items[selected].count, dropping + by));
    draw();
  }
  function step(by) {
    var rows = visible(), at = rows.map(function (i) { return i.row; }).indexOf(selected);
    var next = rows[at < 0 ? 0 : Math.max(0, Math.min(rows.length - 1, at + by))];
    if (!next) return;
    selected = next.row;
    draw();
    var el = $(".row.sel");
    if (el) el.scrollIntoView({ block: "nearest" });
  }

  // For the log: PrismaUI falls back to Arial without a word.
  if (document.fonts) document.fonts.load("16px Field").then(function (f) { console.log("font: " + (f.length ? "loaded" : "missing")); }, function (e) { console.log("font failed: " + e); });

  // For the log: what a map could be drawn with. PrismaUI logs nothing while the page loads, so this waits for the first list.
  function logCanvas() {
    logCanvas.done = true;
    console.log("canvas: " + ["2d", "webgl", "webgl2"].map(function (kind) {
      var got = null;
      try { got = document.createElement("canvas").getContext(kind); } catch (e) { return kind + " failed (" + e + ")"; }
      return kind + (got ? " yes" : " no");
    }).join(", "));
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (dropping && !b.closest("#drop")) dropping = 0;
    if (b.dataset.act) actions[b.dataset.act]();
    else if (b.dataset.turn) turn(Number(b.dataset.turn));
    else if (b.dataset.goto) choose(Number(b.dataset.goto));
    else if (b.dataset.page) goTo(b.dataset.page);
    else if (b.dataset.variant) codex.variant(Number(b.dataset.variant));
    else if (b.dataset.pick) { choose(Number(b.dataset.pick)); if (e.detail === 2) act(); }
    else if (b.dataset.tab) { tab = b.dataset.tab; $(".list").scrollTop = 0; draw(); }
    else if (b.dataset.row) {
      var row = Number(b.dataset.row), again = e.detail === 2 && row === selected;
      selected = row;
      if (again) actions.equip(); else draw();
    }
  });
  // The place chosen in the list, in the middle of the map.
  function showPlace() {
    var l = places()[picked], w = world();
    if (!l || !w) return;
    var at = share(w, l.X, l.Y);
    view.x = at.x;
    view.y = at.y;
    placeMap();
  }

  document.addEventListener("click", function (e) {
    var place = e.target.closest(".dot[data-pick]"), pouch = page === "rig" && e.target.closest("[data-cell]");
    if (pouch) toPouch(rig.go(Number(pouch.dataset.cell)));
    if (!place) return;
    choose(Number(place.dataset.pick));
    if (e.detail === 2) act();
  });
  document.addEventListener("mousedown", function (e) {
    if (e.button === 0 && e.target.closest("#map")) { drag = { x: e.clientX, y: e.clientY }; e.preventDefault(); }
  });
  document.addEventListener("mouseup", function () { drag = null; });
  document.addEventListener("mousemove", function (e) {
    pointer = { x: e.clientX, y: e.clientY };
    if (!drag || page !== "map" || !$("#map")) return;
    var side = mapSize().side;
    view.x -= (e.clientX - drag.x) / side;
    view.y -= (e.clientY - drag.y) / side;
    drag = pointer;
    placeMap();
  });
  document.addEventListener("wheel", function (e) {
    if (!e.target.closest("#map")) return;
    e.preventDefault();
    zoomMap(e.deltaY < 0 ? 1.25 : 0.8, { x: e.clientX, y: e.clientY });
  }, { passive: false });
  // Only when the mouse itself moves. The arrow keys scroll the list under a still one.
  var mouse = "";
  document.addEventListener("mousemove", function (e) {
    var at = e.clientX + " " + e.clientY, el = e.target.closest && e.target.closest("[data-row]");
    if (at === mouse || drag) return;
    mouse = at;
    var line = e.target.closest && e.target.closest("[data-pick]");
    if (line) choose(Number(line.dataset.pick));
    if (el && !dropping && Number(el.dataset.row) !== selected) hover(Number(el.dataset.row));
  });
  document.addEventListener("keydown", function (e) {
    if (dropping && e.keyCode !== 9 && e.keyCode !== 122) {
      var by = { 37: -1, 39: 1, 38: 10, 40: -10, 65: Infinity }[e.keyCode];
      e.preventDefault();
      if (by) many(by);
      else if (!e.repeat && (e.keyCode === 13 || e.keyCode === 69)) actions.drop();
      else if (!e.repeat && (e.keyCode === 27 || e.keyCode === 82)) actions.keep();
      return;
    }
    if (codex.has(page) && seen[page] && codex.key(e.keyCode, e.repeat)) { e.preventDefault(); return; }
    if ((page === "attachments" || page === "rig") && e.keyCode === 65 || page === "rig" && e.keyCode === 72) {
      e.preventDefault();
      if (!e.repeat) actions.back();
      return;
    }
    if (e.keyCode === 37 || e.keyCode === 39) {
      e.preventDefault();
      // The guns come first on the attachments page. With one gun the keys go to the next tab, as everywhere.
      if (page === "rig" && seen.rig) toPouch(rig.turn(e.keyCode - 38));
      else if (!e.repeat && !(page === "attachments" && turn(e.keyCode - 38))) goToTab(e.keyCode - 38);
      return;
    }
    if (page !== "inventory") {
      var name = { 27: "close", 9: "close", 122: "close", 80: "pipboy", 81: "next", 69: "act", 13: "act" }[e.keyCode] || (page === "map" && { 77: "mark", 76: "floor" }[e.keyCode] || page === "rig" && e.keyCode === 82 && "off" || "");
      if (name) { e.preventDefault(); if (!e.repeat) actions[name](); }
      else if (e.keyCode === 38 || e.keyCode === 40) {
        e.preventDefault();
        choose(picked + e.keyCode - 39);
        var line = $(".pick.sel");
        if (line) line.scrollIntoView({ block: "nearest" });
        if (page === "map") showPlace();
      }
      return;
    }
    var key = { 27: "close", 9: "close", 122: "close", 69: "equip", 13: "equip", 82: "drop", 83: "sort", 80: "pipboy", 81: "next", 72: "rig", 65: "attach", 88: "unslot" }[e.keyCode] || ["primary1", "primary2"][[0, 1].map(slotKey).indexOf(e.keyCode)];
    if (key) { e.preventDefault(); if (!e.repeat) actions[key](); }
    else if (e.keyCode === 38 || e.keyCode === 40) { e.preventDefault(); step(e.keyCode === 38 ? -1 : 1); }
  });
})();

"use strict";
// 3D models and faint pictures on the pages. src/Models.h does the DLL's part.
window.Models = (function () {
  // The screen that is open. It says what stands behind a place on the page, and in what color to draw.
  var host = { item: function () {}, open: function () { return false; }, color: function () { return [255, 255, 255]; } };

  // 3D models, drawn by PrismaUI over the page. The drawings stay where a model fails.
  // Each place that wants one is an element with data-model (the row) and data-id (its name for PrismaUI).
  var SHARP = 700;       // PrismaUI draws at twice this size (iRTSize), so smaller models are zoomed out, not shrunk
  var shown = {};        // what PrismaUI was asked for, by place
  var waiting = {};      // places whose model isn't finished
  var sources = {};      // the model files to use, by the files the game lists; the DLL sorts them
  var giveUp = 0, atLeast = 0, ticking = false;
  var stood = {};        // by place: how the gun as it is was laid out, which one being tried keeps

  function drawModels() {
    var preview = window.__prismaUI_modelPreview, places = {};
    if (window.GameGun) window.GameGun.cut();
    if (!preview) return;
    document.querySelectorAll("[data-model]").forEach(function (el) {
      if ((el.dataset.model === "gun" || el.classList.contains("suitart")) && window.GameGun && window.GameGun.on()) return;  // the game draws it
      if (!el.getClientRects().length) return;  // on a page that isn't shown
      if (el.dataset.model === "rig:figure" && el.parentNode.classList.contains("game")) return;  // the game draws it
      var i = host.item(el.dataset.model);
      if (i && host.list && window.GameItems && window.GameItems.takes(el, i, host.list())) return;  // the game draws it
      var key = i && i.models.length ? (i.kind === "Figure" ? "*" : "") + i.models.join("|") + (i.standing ? ">" + (i.swaps || "") + (i.built ? ">built" : ">standing") : i.also ? ">" + (i.swaps || "") + ">also:" + i.also.join("|") : i.swaps ? ">" + i.swaps : "") : "", id = el.dataset.id;
      if (!key) return;
      if (!sources[key]) {
        if (!window.gameModels) sources[key] = { files: i.models, dim: false };
        else { sources[key] = "asked"; window.gameModels(key); }
      }
      // The gun on the bench stays up while another part is fetched and loaded. PrismaUI swaps the model once it has it.
      var keeps = el.dataset.model === "gun" && shown[id];
      if (sources[key] === "asked") {
        if (keeps) { places[id] = true; el.classList.toggle("model", !!keeps.ok); picture(el, keeps); }
        return;
      }
      places[id] = true;
      var want = place(el, i, sources[key]), text = JSON.stringify(want), old = shown[id];
      // The gun on the workbench comes as a picture of the page, if PrismaUI can, so that lines and dots lie on it.
      // Where it can't, PrismaUI draws it over the page as it does the others.
      // So do the rig's character and pouches, so that their names lie on them and their cards cut them off.
      if (host.pictures || el.dataset.model === "gun" || /^rig:/.test(el.dataset.model)) want.imageSource = true;
      text = JSON.stringify(want);
      // Where the picture is on the page, for what is drawn around it.
      var at = { x: want.x + want.w / 2, y: want.y + want.h / 2, size: want.w * want.zoom, parts: sources[key].at || {} };
      if (old && old.text === text) { el.classList.toggle("model", old.ok); old.spots = at; picture(el, old); return; }
      if (old && old.key !== key && !keeps) preview.hide({ id: id });
      var same = old && old.key === key, loads = !same || old.want.nifPaths.join("|") !== want.nifPaths.join("|");
      var next = { text: text, key: key, ok: (same || !!keeps) && old.ok, spots: at, want: want, src: same || keeps ? old.src : "", drawn: old && old.drawn, loaded: old && old.loaded };
      // PrismaUI moves and sizes the model it has at once, but loads another one later. So the gun on the bench
      // keeps the old size and place until the new one is there, and doesn't jump.
      if (keeps && (loads || old.sent)) {
        var was = old.sent || old.want;
        if (["x", "y", "w", "h", "zoom"].some(function (k) { return was[k] !== want[k]; })) {
          next.sent = Object.assign({}, want, { x: was.x, y: was.y, w: was.w, h: was.h, zoom: was.zoom });
          // In case PrismaUI says nothing about the new one.
          setTimeout(function () { if (shown[id] === next) settle(id); }, 2000);
        }
      }
      shown[id] = next;
      picture(el, shown[id]);
      el.classList.toggle("model", !!shown[id].ok);
      if (loads) {
        waiting[id] = true;  // PrismaUI reports only on a new model
        // The report may still be about the model before it, for the same place. So don't stop at the first one.
        atLeast = Date.now() + 3000;
      }
      preview.show(shown[id].sent || want);
    });
    Object.keys(shown).forEach(function (id) {
      if (!places[id]) { preview.hide({ id: id }); delete shown[id]; delete waiting[id]; }
    });
    if (window.GameItems) window.GameItems.drawn();
    keepDrawing();
    if (host.placed) host.placed();
  }

  // Gives a model that was held at the old one's size and place its own.
  function settle(id) {
    var place = shown[id], el = document.querySelector('[data-id="' + id + '"]');
    if (!place || !place.sent) return;
    place.sent = null;
    window.__prismaUI_modelPreview.show(place.want);
    if (el) picture(el, place);
    keepDrawing();
  }

  // The files to draw, with the glowing copy of one of them in its place.
  function glowing(source, part) {
    var lit = part && source.lit && source.lit[part];
    return lit ? source.files.map(function (f) { return f === lit[0] ? lit[1] : f; }) : source.files;
  }

  function place(el, i, source) {
    var box = el.getBoundingClientRect(), gun = i.kind === "Weapons" && !i.thrown, upright = el.classList.contains("gun"), stands = i.kind === "Figure" || i.kind === "Rig";
    // How large the square around the model should be. Guns are long and low, so theirs may be larger than the box.
    var size = !gun ? Math.min(box.width, box.height) * (el.classList.contains("slot") ? 0.72 : 1)
      : upright ? (i.pistol ? box.width * 1.15 : box.height * 0.92)
      : Math.min(box.width, box.height * 1.4);
    if (gun && source.along && source.across) {
      // The DLL measured how much of the square the weapon fills, so make it as large as fits, clear of the labels.
      var slot = el.classList.contains("slot"), along = upright ? box.height * 0.82 : box.width * 0.9, across = upright ? box.width * 0.9 : box.height * (slot ? 0.58 : 0.86);
      size = Math.min(along / source.along, across / source.across);
    }
    if (stands) size = box.height;
    // A part being tried can make the gun longer or shorter. What stays on it keeps its size and its place.
    var across = 0, down = 0, frame = source.frame, id = el.dataset.id;
    if (i.stays !== undefined && frame && frame.length === 3) {
      var was = stood[id], same = was && was.gun === i.stays && was.w === box.width && was.h === box.height;
      if (!i.trying) stood[id] = { gun: i.stays, w: box.width, h: box.height, size: size, frame: frame };
      else if (same) {
        var each = was.size / (2.24 * was.frame[0]);  // pixels to one unit of the model
        size = was.size * frame[0] / was.frame[0];
        across = (frame[1] - was.frame[1]) * each;
        down = (was.frame[2] - frame[2]) * each;
      }
    }
    // The rig's character is shown from the helmet to the bottom of its magazine pouches, much larger than its box and
    // cut off around the chest, so that the names have room beside and under it: PrismaUI draws it over the page.
    // panel.css places the names by the same numbers. A pouch at a side is fitted into its card.
    var cx = box.left + box.width / 2, cy = box.top + box.height / 2, cut = box;
    if (el.dataset.model === "rig:figure") {
      size = box.height * 2.33;
      cy = box.top + box.height * 1.037;
      cut = { left: cx - size * 0.0787, top: box.top, width: size * 0.1574, height: cy - size * 0.096 - box.top };
    } else if (i.kind === "Rig") {
      var card = el.parentNode.getBoundingClientRect(), rem = window.innerWidth / 100;
      cut = { left: card.left + rem, top: card.top + 1.7 * rem, width: card.width - 2 * rem, height: card.height - 3.4 * rem };
      size = Math.min(cut.width, cut.height) * 1.1;
      cx = cut.left + cut.width / 2; cy = cut.top + cut.height / 2;
    }
    var side = Math.max(size, SHARP), px = Math.round;
    return {
      id: el.dataset.id, nifPaths: glowing(source, i.glow), matSwap: source.swaps || "",
      // An attachment lies as on the gun, so it shows its side as a gun does.
      // As WORLD, a model keeps the way up it was made with. PrismaUI lays long creatures on end and turns boxes of ammo over.
      formType: stands || i.standing || i.kind === "Ammo" ? "WORLD" : i.kind === "Weapons" || i.attachment ? "WEAP" : i.kind === "Armor" ? "ARMO" : "MISC",
      x: px(cx - side / 2 + across), y: px(cy - side / 2 + down), w: px(side), h: px(side),
      clipX: px(cut.left), clipY: px(cut.top), clipW: px(cut.width), clipH: px(cut.height),
      // The camera looks down at 35 degrees. Tilting a gun back by as much shows it from the side, and a person from the front.
      // Bodies stand with their back to it, unless the DLL has turned them. The star in front of the files tells it to put worn things in place.
      zoom: size / side, pitch: gun || i.attachment || stands || i.standing ? -35 : 0, roll: upright ? -90 : 0, yaw: stands || i.kind === "Ammo" ? 180 : 0, spin: 0, brightness: source.dim ? 0.35 : 1
    };
  }

  // Puts the model's picture where PrismaUI would have drawn it.
  function picture(el, place) {
    if (!place.src || !place.want || !place.want.imageSource) return;
    var img = el.querySelector("img.render"), box = el.getBoundingClientRect(), want = place.want;
    if (!img) {
      img = document.createElement("img");
      img.className = "render";
      el.appendChild(img);
    }
    if (img.getAttribute("src") !== place.src) {
      // Drawing the page again makes a new element. A picture that loaded once still counts.
      if (place.loaded !== place.src) place.drawn = false;
      img.onload = function () {
        if (place.loaded === place.src) return;
        place.drawn = true; place.loaded = place.src;
        console.log("gun picture loaded " + img.naturalWidth + "x" + img.naturalHeight);
        if (host.placed) host.placed();
        keepDrawing();
      };
      img.onerror = function () { console.log("gun picture failed to load: " + place.src); };
      img.setAttribute("src", place.src);
    }
    want = place.sent || want;
    img.style.cssText = "position:absolute;max-width:none;max-height:none;left:" + (want.x - box.left) + "px;top:" + (want.y - box.top) + "px;width:" + want.w + "px;height:" + want.h + "px";
  }

  // PrismaUI only works on models in frames where the page has changed. On a still page a model that is ready
  // would wait for the next mouse move, so change something nobody can see until all are done.
  function keepDrawing() {
    giveUp = Date.now() + 10000;
    if (ticking) return;
    ticking = true;
    var spare = 5, on = false;
    (function tick() {
      if (Object.keys(waiting).length || Date.now() < atLeast) spare = 5; else spare--;
      if (spare < 0 || Date.now() > giveUp) { ticking = false; return; }
      on = !on;
      document.querySelector("#tick").style.opacity = on ? 0.02 : 0.01;
      setTimeout(tick, 16);
    })();
  }

  // Takes one picture away at once, before the next draw.
  function drop(id) {
    if (window.GameItems) window.GameItems.drop(id);
    if (!shown[id]) return;
    window.__prismaUI_modelPreview.hide({ id: id });
    delete shown[id]; delete waiting[id];
  }

  // The DLL's answer to gameModels.
  window.showModels = function (json) {
    var m = JSON.parse(json);
    sources[m.key] = { files: m.files, swaps: m.swaps, dim: m.dim, along: m.along, across: m.across, at: m.at, frame: m.frame, lit: m.lit };
    if (host.open()) drawModels();
    // In the game the first answer can come before the page is laid out, and the screen's own marks would be missing.
    if (host.placed) [100, 500, 1500].forEach(function (wait) { setTimeout(function () { if (host.open()) { host.placed(); keepDrawing(); } }, wait); });
  };

  function hideModels() {
    if (window.GameItems) window.GameItems.hide();
    if (window.__prismaUI_modelPreview) window.__prismaUI_modelPreview.hide({});
    shown = {}; waiting = {}; atLeast = 0;
    asking = "";  // a faint picture that was asked for may never come
    // The DLL doesn't answer once the screen is closed, so ask again next time.
    Object.keys(sources).forEach(function (key) { if (sources[key] === "asked") delete sources[key]; });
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
      if (s.phase === "loaded") settle(s.id);
      if (place.want && place.want.imageSource) console.log("gun preview " + s.phase + ", picture " + (s.imgsrc || "none"));
      if (s.imgsrc) place.src = s.imgsrc;
      if (el) { el.classList.toggle("model", place.ok); picture(el, place); keepDrawing(); }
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

  function tinted(g, color) {
    var canvas = document.createElement("canvas"), to = canvas.getContext("2d");
    canvas.width = g.width; canvas.height = g.height;
    var picture = to.createImageData(g.width, g.height);
    for (var i = 0; i < g.mask.length; i++) {
      picture.data[i * 4] = color[0]; picture.data[i * 4 + 1] = color[1]; picture.data[i * 4 + 2] = color[2];
      picture.data[i * 4 + 3] = g.mask.charCodeAt(i);
    }
    to.putImageData(picture, 0, 0);
    return canvas;
  }

  function drawGhosts() {
    var next = "";
    document.querySelectorAll("[data-ghost]").forEach(function (el) {
      var name = el.dataset.ghost, g = ghosts[name];
      if (!g) { next = next || name; return; }
      if (!g.width || el.querySelector("canvas")) return;
      // The pages are drawn again often, and going through a mask pixel by pixel takes long. So do it once and copy it.
      var color = host.color(), tint = color.join(",");
      if (g.tint !== tint) { g.tint = tint; g.tinted = tinted(g, color); }
      var canvas = document.createElement("canvas");
      canvas.width = g.width; canvas.height = g.height;
      canvas.getContext("2d").drawImage(g.tinted, 0, 0);
      el.replaceChildren(canvas);
    });
    // One at a time, so that the game never stops for long.
    if (next && !asking && window.gameGhost) { asking = next; window.gameGhost([next].concat(GHOSTS[next]).join(">")); }
  }

  window.showGhost = function (json) {
    var g = JSON.parse(json);
    ghosts[g.name] = { width: g.width, height: g.height, mask: atob(g.mask) };
    asking = "";
    if (host.open()) drawGhosts();
  };

  return {
    use: function (screen) { host = screen; },
    spots: function (id) { return shown[id] ? shown[id].spots : null; },
    // Whether there is a glowing copy of this part to draw.
    glows: function (id, part) { var s = shown[id] && sources[shown[id].key]; return !!(s && s.lit && s.lit[part]); },
    // Whether the model is a picture in the page, so that marks can lie on it.
    inPage: function (id) { return !!(shown[id] && shown[id].drawn); },
    draw: drawModels, hide: hideModels, watch: watchModels, drop: drop, ghost: ghost, drawGhosts: drawGhosts
  };
})();

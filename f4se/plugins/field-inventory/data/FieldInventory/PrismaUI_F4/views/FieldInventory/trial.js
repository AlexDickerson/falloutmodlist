"use strict";
// A hole in the page through which the game's own picture of the gun shows, and the parts on it. src/GameGun.h does the DLL's part.
window.GameGun = (function () {
  var on = false, told = "";
  var glass = document.querySelector("#glass"), color = getComputedStyle(glass).backgroundColor;
  // The glass in four pieces around the hole.
  var pieces = [0, 1, 2, 3].map(function () {
    var el = document.createElement("div");
    el.style.cssText = "position:absolute;display:none;background:" + color;
    glass.appendChild(el);
    return el;
  });
  // The game's color grading changes its picture's background from place to place, so that never quite matches the
  // glass. The hole's edges fade into it instead.
  var fade = document.createElement("div"), clear = color.replace(/^rgb\((.*)\)$/, "rgba($1,");
  fade.style.cssText = "position:absolute;display:none;background:" + [["right", "4.5%"], ["left", "4.5%"], ["bottom", "9%"], ["top", "9%"]].map(function (side) {
    return "linear-gradient(to " + side[0] + "," + [[1, 0], [0.85, 0.25], [0.5, 0.5], [0.15, 0.75], [0, 1]].map(function (stop) { return clear + stop[0] + ") calc(" + side[1] + "*" + stop[1] + ")"; }).join(",") + ")";
  }).join(",");
  glass.appendChild(fade);
  var style = document.createElement("style");
  style.textContent = "body.gamegun .gunart>*,body.gamegun #spots{display:none}";
  document.head.appendChild(style);

  function cut() {
    var gun = document.querySelector(".gunart"), hole = on && gun, all = glass.getBoundingClientRect();
    document.body.classList.toggle("gamegun", !!hole);
    glass.style.background = hole ? "transparent" : "";
    pieces.concat([fade]).forEach(function (el) { el.style.display = hole ? "block" : "none"; });
    if (!gun) return;
    if (gun.nextSibling !== marks) gun.after(marks);  // each drawing of the page makes a new .gunart
    marks.style.cssText = "position:absolute;left:" + gun.offsetLeft + "px;top:" + gun.offsetTop + "px;width:" + gun.offsetWidth + "px;height:" + gun.offsetHeight + "px;display:" + (hole ? "block" : "none");
    mark();
    var box = gun.getBoundingClientRect(), px = Math.round;
    var l = px(box.left - all.left), t = px(box.top - all.top), r = px(box.right - all.left), b = px(box.bottom - all.top), w = px(all.width), h = px(all.height);
    [[0, 0, w, t], [0, t, l, b - t], [r, t, w - r, b - t], [0, b, w, h - b], [l, t, r - l, b - t]].forEach(function (at, i) {
      ["left", "top", "width", "height"].forEach(function (side, n) { (pieces[i] || fade).style[side] = Math.max(at[n], 0) + "px"; });
    });
    var text = "box " + [box.left / innerWidth, box.top / innerHeight, box.width / innerWidth, box.height / innerHeight].map(function (n) { return n.toFixed(5); }).join(" ");
    if (window.gameGun && text !== told) { told = text; window.gameGun(text); }
  }

  // ---- the parts of the gun: the one under the mouse lights up and can be clicked, the chosen one has an edge.
  // The DLL sends which part shows at each cell of the picture. The rest is bench.js's, through data-node.
  var marks = document.createElement("canvas"), paint = marks.getContext("2d");
  var map = null, slots = [], chosen = -1, hover = -1;

  // The slot whose part shows at a cell, or -1.
  function slotAt(x, y) {
    if (x < 0 || y < 0 || x >= map.w || y >= map.h) return -1;
    return map.slots[map.cells[y * map.w + x]];
  }
  function match() {
    if (map) map.slots = [-1].concat(map.points.map(function (point) { return slots.findIndex(function (s) { return s.point === point; }); }));
  }
  // The slot at a place on the page, or the nearest within two cells, for thin parts.
  function pick(x, y) {
    if (!map) return -1;
    var box = marks.getBoundingClientRect(), best = -1, near = 9;
    var cx = Math.floor((x - box.left) / box.width * map.w), cy = Math.floor((y - box.top) / box.height * map.h);
    for (var dy = -2; dy <= 2; dy++) for (var dx = -2; dx <= 2; dx++) {
      var far = dx * dx + dy * dy, slot = far < near ? slotAt(cx + dx, cy + dy) : -1;
      if (slot >= 0) { best = slot; near = far; }
    }
    return best;
  }
  function mark() {
    if (!map || !on) return;
    if (marks.width !== map.w || marks.height !== map.h) { marks.width = map.w; marks.height = map.h; }
    var picture = paint.createImageData(map.w, map.h), color = getComputedStyle(document.documentElement).getPropertyValue("--g").split(",").map(Number);
    for (var y = 0, i = 0; y < map.h; y++) for (var x = 0; x < map.w; x++, i += 4) {
      var slot = slotAt(x, y);
      if (slot < 0 || slot !== hover && slot !== chosen) continue;
      var edge = slotAt(x - 1, y) !== slot || slotAt(x + 1, y) !== slot || slotAt(x, y - 1) !== slot || slotAt(x, y + 1) !== slot;
      picture.data[i] = color[0];
      picture.data[i + 1] = color[1];
      picture.data[i + 2] = color[2];
      picture.data[i + 3] = slot === hover ? (edge ? 230 : 80) : (edge ? 110 : 0);
    }
    paint.putImageData(picture, 0, 0);
  }
  // Before bench.js looks at an event, the canvas names the slot under the mouse.
  function name(e) {
    if (e.target !== marks || !e.isTrusted) return;
    var slot = pick(e.clientX, e.clientY), now = slot < 0 ? undefined : String(slot);
    if (marks.dataset.node === now) return;
    if (now === undefined) delete marks.dataset.node;
    else marks.dataset.node = now;
    if (e.type === "mousemove") marks.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
  }
  ["mousemove", "mouseover", "click"].forEach(function (type) { document.addEventListener(type, name, true); });
  document.addEventListener("mouseover", function (e) {
    var over = e.target.closest && e.target.closest("[data-node]"), slot = over ? Number(over.dataset.node) : -1;
    if (slot !== hover) { hover = slot; mark(); }
  });

  window.showGunMap = function (json) {
    map = JSON.parse(json);
    map.cells = new Uint8Array(map.w * map.h);
    for (var i = 0, at = 0; i < map.runs.length; i += 2) { map.cells.fill(map.runs[i + 1], at, at + map.runs[i]); at += map.runs[i]; }
    match();
    mark();
  };
  var show = window.showBench;
  window.showBench = function (json) {
    var data = JSON.parse(json);
    slots = data.slots;
    chosen = data.slot;
    match();
    show(json);
  };

  window.setGameGun = function (text) {
    on = text === "1";
    told = "";
    console.log("gun picture from " + (on ? "the game" : "PrismaUI"));
    cut();
    window.Models.draw();
  };

  // Home switches between the two pictures.
  document.addEventListener("keydown", function (e) {
    if (e.keyCode === 36 && !e.repeat && window.gameGun) { e.preventDefault(); window.gameGun("switch"); }
  });

  return { on: function () { return on; }, cut: cut };
})();

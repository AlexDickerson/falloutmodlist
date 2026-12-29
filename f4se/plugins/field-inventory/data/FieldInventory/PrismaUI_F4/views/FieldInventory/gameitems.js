"use strict";
// The items on the inventory page drawn by the game: holes in the page where they show. src/GameItems.h does the DLL's part.
window.GameItems = (function () {
  var on = false, list = 0, ready = {}, failed = {};
  var numbers = {}, count = 0;     // each place on the page by its data-id
  var places = [], cut = "";       // those that the page shows now, and the holes there are
  var told = "", stepping = 0, giveUp = 0;
  var glass = document.querySelector("#glass"), color = getComputedStyle(glass).backgroundColor, pieces = [];
  var style = document.createElement("style");
  // The game's picture has the gray of a slot around the item, so the page leaves its own away.
  style.textContent = ".slot.game:not(.sel){background:none}";
  document.head.appendChild(style);

  // From drawModels, for each place with an item. True if the game draws it.
  function takes(el, item, number) {
    if (!on || !/^\d+$/.test(el.dataset.model)) return false;
    // The game shows a suit of several parts as it lies on the ground, with its first part alone.
    if (item.kind === "Armor" && item.models && item.models.length > 1) return false;
    // The game would show the crate that every loose attachment is, not the attachment.
    if (item.attachment) return false;
    var id = el.dataset.id, n = numbers[id];
    if (n === undefined) n = numbers[id] = count++;
    if (number !== list) { list = number; ready = {}; failed = {}; }
    if (failed[n] === item.row) return false;
    places.push({ el: el, id: id, n: n, item: item });
    return true;
  }

  function wish(place) {
    var el = place.el, box = el.getBoundingClientRect(), i = place.item, gun = i.kind === "Weapons" && !i.thrown, upright = gun && el.classList.contains("gun"), slot = el.classList.contains("slot");
    // How much of the place an item may fill, as in models.js.
    var top = box.top, high = box.height, name = el.querySelector(".n"), label = el.querySelector(".t");
    if (!gun && slot && name && label) {
      // Above the name, but never in less than about half of the slot.
      top = label.getBoundingClientRect().bottom;
      high = Math.min(Math.max(name.getBoundingClientRect().top - top, box.height * 0.55), box.bottom - top);
    }
    var room = !gun ? (slot ? [0.72, 0.95] : [0.9, 0.9]) : upright ? [0.9, 0.82] : [0.9, slot ? 0.58 : 0.86];
    return [place.n, i.row, gun ? 1 : 0, upright ? 1 : 0].concat([box.left / innerWidth, top / innerHeight, box.width / innerWidth, high / innerHeight, room[0], room[1]].map(function (n) { return n.toFixed(5); })).join(" ");
  }

  // The glass in pieces around the holes: rows between their upper and lower edges, and in each row what is left.
  function holes() {
    var all = glass.getBoundingClientRect(), px = Math.round, open = [];
    places.forEach(function (place) {
      var shows = on && ready[place.n] === place.item.row, box = place.el.getBoundingClientRect();
      place.el.classList.toggle("game", shows);
      place.el.classList.toggle("model", shows);
      if (shows) open.push([px(box.left - all.left), px(box.top - all.top), px(box.right - all.left), px(box.bottom - all.top)]);
    });
    // The rig's character, which the game draws too.
    var man = window.rigHole && window.rigHole();
    if (man) open.push([px(man.left - all.left), px(man.top - all.top), px(man.right - all.left), px(man.bottom - all.top)]);
    var text = JSON.stringify(open);
    if (text === cut) return;
    cut = text;
    var w = px(all.width), h = px(all.height), left = [];
    var edges = [0, h].concat.apply([0, h], open.map(function (o) { return [o[1], o[3]]; })).sort(function (a, b) { return a - b; });
    edges.forEach(function (top, n) {
      var bottom = edges[n + 1], x = 0;
      if (!(bottom > top)) return;
      open.filter(function (o) { return o[1] <= top && o[3] >= bottom; }).sort(function (a, b) { return a[0] - b[0]; }).concat([[w, 0, w, 0]]).forEach(function (o) {
        if (o[0] > x) left.push([x, top, o[0] - x, bottom - top]);
        x = Math.max(x, o[2]);
      });
    });
    glass.style.background = open.length ? "transparent" : "";
    if (!open.length) left = [];
    while (pieces.length < left.length) {
      var el = document.createElement("div");
      el.style.cssText = "position:absolute;background:" + color;
      glass.appendChild(el);
      pieces.push(el);
    }
    pieces.forEach(function (el, n) {
      el.style.display = left[n] ? "block" : "none";
      if (left[n]) ["left", "top", "width", "height"].forEach(function (side, k) { el.style[side] = left[n][k] + "px"; });
    });
  }

  // At the end of drawModels
  function drawn() {
    var now = places;
    holes();
    if (on) {
      var text = "show " + list + " " + now.map(wish).join(" ");
      if (text !== told) { told = text; window.gameItems(text); step(); }
    }
    places = [];
    last = now;
  }
  var last = [];

  // The game's part does nothing by itself while the panel has the game paused.
  function step() {
    giveUp = Date.now() + 10000;
    if (stepping) return;
    stepping = setInterval(function () {
      var open = last.some(function (place) { return ready[place.n] !== place.item.row && failed[place.n] !== place.item.row; });
      if (!on || !open || Date.now() > giveUp) { clearInterval(stepping); stepping = 0; return; }
      window.gameItems("step");
    }, 16);
  }

  // Closes one hole at once, before the next draw.
  function drop(id) {
    last = last.filter(function (place) { return place.id !== id; });
    places = last;
    holes();
    places = [];
  }
  function hide() {
    last = []; places = [];
    told = "";
    holes();
  }

  window.showGameItems = function (json) {
    var got = JSON.parse(json), was = on;
    on = got.on;
    // An answer about the list before this one says nothing about these rows.
    if (on && got.list !== list && was) return;
    ready = got.ready;
    var fails = Object.keys(got.failed).some(function (n) { return failed[n] !== got.failed[n]; });
    failed = got.failed;
    if (was !== on || fails) {
      if (was !== on) { told = ""; ready = {}; console.log("item pictures from " + (on ? "the game" : "PrismaUI")); }
      last = [];
      document.querySelectorAll(".game").forEach(function (el) { el.classList.remove("game", "model"); });
      window.Models.draw();
      return;
    }
    places = last;
    holes();
    places = [];
  };

  // Home switches between the two kinds of picture.
  document.addEventListener("keydown", function (e) {
    if (e.keyCode === 36 && !e.repeat && window.gameItems) { e.preventDefault(); window.gameItems("switch"); }
  });

  return { takes: takes, drawn: drawn, drop: drop, hide: hide };
})();

"use strict";
// Trial: a hole in the page through which the game's own picture of the gun shows. src/GameGun.h does the DLL's part.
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
  var style = document.createElement("style");
  style.textContent = "body.gamegun .gunart>*{display:none}";
  document.head.appendChild(style);

  function cut() {
    var gun = document.querySelector(".gunart"), hole = on && gun, all = glass.getBoundingClientRect();
    document.body.classList.toggle("gamegun", !!hole);
    glass.style.background = hole ? "transparent" : "";
    pieces.forEach(function (el) { el.style.display = hole ? "block" : "none"; });
    if (!gun) return;
    var box = gun.getBoundingClientRect(), px = Math.round;
    var l = px(box.left - all.left), t = px(box.top - all.top), r = px(box.right - all.left), b = px(box.bottom - all.top), w = px(all.width), h = px(all.height);
    [[0, 0, w, t], [0, t, l, b - t], [r, t, w - r, b - t], [0, b, w, h - b]].forEach(function (at, i) {
      ["left", "top", "width", "height"].forEach(function (side, n) { pieces[i].style[side] = Math.max(at[n], 0) + "px"; });
    });
    var text = "box " + [box.left / innerWidth, box.top / innerHeight, box.width / innerWidth, box.height / innerHeight].map(function (n) { return n.toFixed(5); }).join(" ");
    if (window.gameGun && text !== told) { told = text; window.gameGun(text); }
  }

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

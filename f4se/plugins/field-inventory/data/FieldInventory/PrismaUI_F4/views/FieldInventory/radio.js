"use strict";
// The radio page's two drawings: the wave on the scope, as in the Pip-Boy, and the dial from 70 to 110 MHz.
window.radioScope = function () {
  var MANY = 226, WAVES = 7.7;  // points across the scope, and waves among them
  var points = [], at = 0, shift = 1.2, before = 0, height = 70, on = false, timer = 0;

  // The Pip-Boy's own wave: it drifts a little, and most waves get a new height.
  function next() {
    var up = Math.sin(2 * Math.PI * WAVES * at / MANY + shift), y = 100 - height * up;
    shift += 0.025;
    if (before < 0 && up > 0 && Math.random() < 0.75) height = Math.random() * 60 + 40;
    before = up;
    at++;
    return y;
  }
  function pen(id) {
    var el = document.getElementById(id), box = el && el.getBoundingClientRect();
    if (!el || !box.width) return null;
    var w = Math.round(box.width), h = Math.round(box.height);
    if (el.width !== w || el.height !== h) { el.width = w; el.height = h; }
    var c = el.getContext("2d");
    c.clearRect(0, 0, w, h);
    return { c: c, w: w, h: h, u: h };
  }
  function line(c, x1, y1, x2, y2) { c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke(); }

  function wave(color) {
    var p = pen("wave");
    if (!p) return;
    var c = p.c, u = p.h / 453, r = p.w - 20 * u, b = p.h - 20 * u, i;
    var ink = function (a) { return "rgba(" + color + "," + a + ")"; };
    c.strokeStyle = ink(0.13);
    c.lineWidth = Math.max(1, u);
    for (i = 1; i < 10; i++) line(c, r * i / 10, 0, r * i / 10, b);
    for (i = 1; i < 6; i++) line(c, 0, b * i / 6, r, b * i / 6);
    c.strokeStyle = ink(0.75);
    c.lineWidth = 2.5 * u;
    c.beginPath(); c.moveTo(0, b); c.lineTo(r, b); c.lineTo(r, 0); c.stroke();
    c.lineWidth = 2 * u;
    for (i = 0; i <= 40; i++) line(c, r * i / 40, b, r * i / 40, b + (i % 5 ? 7 : 15) * u);
    for (i = 0; i <= 18; i++) line(c, r, b * i / 18, r + (i % 3 ? 7 : 15) * u, b * i / 18);
    c.lineJoin = "round";
    (on ? [[14, 0.16, 2.5], [7, 0.34, 3], [0, 1, 4]] : [[0, 1, 4]]).forEach(function (t) {
      c.strokeStyle = ink(t[1]);
      c.lineWidth = t[2] * u;
      c.beginPath();
      for (var n = 0; n < MANY; n++) c.lineTo(Math.max(0, n * r / (MANY - 1) - t[0] * 2 * u), (on ? points[n] : 100) / 200 * (b - 10 * u) + 5 * u);
      c.stroke();
    });
  }

  function dial(color, at, stations) {
    var p = pen("dial");
    if (!p) return;
    var c = p.c, u = p.h / 222, x = function (v) { return 25 * u + (Math.max(70, Math.min(110, v)) - 70) / 40 * (p.w - 50 * u); }, v;
    var arrow = function (px, y, wide, high) { c.beginPath(); c.moveTo(px, y); c.lineTo(px - wide, y - high); c.lineTo(px + wide, y - high); c.fill(); };
    c.fillStyle = "#141a15";
    c.fillRect(0, 35 * u, p.w, 125 * u);
    c.strokeStyle = "#a9aca6";
    c.fillStyle = "#f2f2ee";
    c.font = "700 " + Math.round(22 * u) + "px Field, monospace";
    c.textAlign = "center";
    for (v = 70; v <= 110; v += 0.5) {
      var big = v % 5 === 0;
      c.lineWidth = (big ? 3 : 1.5) * u;
      line(c, x(v), 160 * u, x(v), (160 - (big ? 44 : v % 1 ? 13 : 24)) * u);
      if (big) c.fillText(String(v), x(v), 196 * u);
    }
    c.fillStyle = "rgb(" + color + ")";
    stations.forEach(function (s) { arrow(x(s), 70 * u, 8.5 * u, 19 * u); });
    c.strokeStyle = "rgb(" + color + ")";
    c.lineWidth = 2.5 * u;
    line(c, 0, 35 * u, p.w, 35 * u);
    line(c, 0, 160 * u, p.w, 160 * u);
    if (at === undefined) return;
    c.fillStyle = "rgba(" + color + ",.1)";
    c.fillRect(x(at) - 27 * u, 35 * u, 54 * u, 125 * u);
    c.fillStyle = "#ff5a4d";
    c.fillRect(x(at) - 2 * u, 20 * u, 4 * u, 150 * u);
    arrow(x(at), 31 * u, 12 * u, 22 * u);
  }

  return {
    stop: function () { clearTimeout(timer); },
    // tuned: the frequency under the needle. The wave moves only while a station plays.
    show: function (color, tuned, stations, playing) {
      clearTimeout(timer);
      while (points.length < MANY) points.push(next());
      on = playing;
      dial(color, tuned, stations);
      (function step() {
        wave(color);
        if (!on || !document.getElementById("wave")) return;
        points.splice(0, 10);
        for (var i = 0; i < 10; i++) points.push(next());
        timer = setTimeout(step, 40);
      })();
    }
  };
};

"use strict";
(function () {
  // The game provides gameTravel and gameClose, and calls showAreas.
  var EDGE = 106496;  // half the width of the Commonwealth's map, in the game's units
  var data = null, stops = [], at = 0;

  function $(s) { return document.querySelector(s); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function call(name, text) { if (window[name]) window[name](text || ""); }
  function x(v) { return (v / EDGE * 50 + 64.3).toFixed(2); }
  function y(v) { return (50 - v / EDGE * 50).toFixed(2); }

  function clock(hours) {
    var minutes = Math.round(hours * 60) % 1440, h = Math.floor(minutes / 60), m = minutes % 60;
    return (h % 12 || 12) + ":" + (m < 10 ? "0" : "") + m + (h < 12 ? " AM" : " PM");
  }
  function length(hours) {
    var minutes = Math.round(hours * 4) * 15;
    return Math.floor(minutes / 60) + " h" + (minutes % 60 ? " " + minutes % 60 + " min" : "");
  }

  function draw() {
    var to = stops[at], svg = "", i;
    for (i = 0; i <= 128; i += 8) svg += '<path class="grid" d="M' + i + ' 0V100"/>';
    for (i = 4; i < 100; i += 8) svg += '<path class="grid" d="M0 ' + i + 'H128.6"/>';
    data.areas.forEach(function (a) {
      if (!a.outline.length) {
        a.entries.forEach(function (e) { svg += '<text class="name" x="' + x(e.x) + '" y="' + (y(e.y) - 1.6) + '">' + esc(a.name) + "</text>"; });
        return;
      }
      var top = Math.max.apply(null, a.outline.map(function (p) { return p[1]; }));
      var mid = a.outline.reduce(function (s, p) { return s + p[0]; }, 0) / a.outline.length;
      svg += '<polygon class="area' + (to && to.area === a ? " to" : "") + '" points="' + a.outline.map(function (p) { return x(p[0]) + "," + y(p[1]); }).join(" ") + '"/>';
      svg += '<text class="name" x="' + x(mid) + '" y="' + (y(top) - 1.2) + '">' + esc(a.name) + "</text>";
    });
    if (to) svg += '<path class="way" d="M' + x(data.x) + " " + y(data.y) + "L" + x(to.x) + " " + y(to.y) + '"/>';
    stops.forEach(function (s, n) {
      svg += '<circle class="stop' + (n === at ? " sel" : "") + '" cx="' + x(s.x) + '" cy="' + y(s.y) + '" r=".75"/>';
    });
    svg += '<circle class="me" cx="' + x(data.x) + '" cy="' + y(data.y) + '" r=".7"/>';
    $("#map").innerHTML = '<svg viewBox="0 0 128.6 100">' + svg + "</svg>";

    var list = "<h1>Travel</h1>", group = null;
    stops.forEach(function (s, n) {
      var title = s.area.outline.length ? s.area.name : "Places";
      if (title !== group) { group = title; list += "<h2>" + esc(title) + "</h2>"; }
      list += '<button class="opt' + (n === at ? " sel" : "") + '" data-stop="' + n + '"><span>' + esc(s.name) + "</span><span>" + length(s.hours) + "</span></button>";
    });
    if (to) list += '<div id="time">Now ' + clock(data.hour) + ", arrival " + clock(data.hour + to.hours) + (data.hour + to.hours >= 24 ? " the next day" : "") + "</div>";
    $("#list").innerHTML = list;
  }

  function go() { if (stops[at]) call("gameTravel", String(stops[at].id)); }

  window.showAreas = function (json) {
    data = JSON.parse(json);
    document.documentElement.style.setProperty("--g", data.color.join(","));
    stops = [];
    data.areas.forEach(function (a) {
      if (!a.here) a.entries.forEach(function (e) { e.area = a; stops.push(e); });
    });
    at = 0;
    draw();
  };

  document.addEventListener("keydown", function (e) {
    if (!data) return;
    var k = e.keyCode;
    if (k === 27 || k === 9) call("gameClose");
    else if (k === 69 || k === 13) go();
    else if ((k === 38 || k === 87) && at > 0) { --at; draw(); }
    else if ((k === 40 || k === 83) && at < stops.length - 1) { ++at; draw(); }
    else return;
    e.preventDefault();
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.act === "go") go();
    else if (b.dataset.act === "close") call("gameClose");
    else if (b.dataset.stop) {
      if (+b.dataset.stop === at) go();
      else { at = +b.dataset.stop; draw(); }
    }
  });
})();

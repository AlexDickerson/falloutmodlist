"use strict";
// The radial menu. The DLL (src/Radial.cpp) sends what is in it to showRadial and the chosen slice to showChosen; the page
// has no mouse of its own. One unit is a 1280th of the screen's width, and (0, 0) is the middle of the wheel.
(function () {
  var IN = 104, OUT = 262, RAD = Math.PI / 180;
  // Clockwise from the top, in the order of src/Wheel.h, with the row of the weapon slot (src/Slots.h).
  var SLICES = [{ row: 1 }, { row: 2 }, { row: 3 }, { stimpak: true }, { row: 4 }, { row: 0 }];
  var MODES = ["Single shot", "Semi-auto", "Burst", "Full auto", "Fast auto"];
  var STIMPAK_KEY = 5;
  var data = null, chosen = -1, esc = window.Items.esc;

  var icons = {
    stimpak: '<g transform="scale(1.05) rotate(35) translate(-13 -32)"><path d="M8 18H18V44H8z" opacity=".7"/><path d="M6 13H20V18H6zM11 6H15V13H11zM7 3H19V6H7zM10 44H16V49H10zM12.2 49H13.8V60H12.2z"/></g>',
    grenade: '<g transform="scale(1.05) translate(-15 -32)"><path d="M4 30C4 22 9 18 15 18S26 22 26 30V42C26 50 21 55 15 55S4 50 4 42z" opacity=".7"/><path d="M10 10H20V18H10zM8 5H24L28 9V24H25V11L22 9H8zM4 32H26V34H4zM4 41H26V43H4z"/></g>',
    pill: '<g transform="scale(.56) translate(-20 -31)"><path d="M8 20H32V56H8z" opacity=".7"/><path d="M6 8H34V18H6zM12 30H28V34H12zM12 38H28V41H12z"/></g>',
    light: '<g transform="scale(.68)"><path d="M-24 -7H2V7H-24zM4 -11H11V11H4z"/><path d="M15 -1.5H26V1.5H15zM14 -12L24 -18 25.5 -15.5 15.5 -9.5zM14 9L15.5 6.5 25.5 12.5 24 15z" opacity=".7"/></g>',
    goggles: '<g fill="none" stroke="currentColor" stroke-width="3"><circle cx="-8" cy="0" r="6"/><circle cx="8" cy="0" r="6"/><path d="M-12 -5v-4h24v4M-3 0h6"/></g>',
    laser: '<g transform="scale(.68)"><path d="M-26 -8H-6V8H-26z"/><path d="M-4 -1.3H16V1.3H-4z" opacity=".7"/><circle cx="21" cy="0" r="5"/></g>'
  };

  function at(r, turn) { return [r * Math.sin(turn * RAD), -r * Math.cos(turn * RAD)]; }
  function pt(r, turn) { return at(r, turn).map(function (n) { return n.toFixed(2); }).join(" "); }
  function short(text, most) { return text.length > most ? text.slice(0, most - 1).trim() + "…" : text; }
  function text(x, y, size, t, cls) { return '<text x="' + x + '" y="' + y + '" font-size="' + size + '" class="' + (cls || "") + '">' + esc(t) + "</text>"; }
  // The name of a Windows virtual key code, "" for none.
  function keyName(code) {
    return !code ? "" : { 20: "Caps", 164: "Alt", 192: "`", 189: "-", 187: "=" }[code] || String.fromCharCode(code);
  }
  function key(x, y, name) {
    var w = Math.max(18, 8 + name.length * 7.5);
    return name ? '<rect x="' + (x - w / 2) + '" y="' + (y - 9) + '" width="' + w + '" height="18" fill="none" stroke="#a9aca6" stroke-width="1.3"/>' + text(x, y + 4.5, 12.5, name) : "";
  }

  function weapon(row) { return row === undefined ? null : data.weapons.filter(function (w) { return w.row === row; })[0] || null; }

  // How many of an aid item can be used now: in a fight what is left on the rig, else what the pouches would hold.
  function aidCount(id, carried, most) {
    var rig = data.rig, left = rig && rig.limit && rig.fight ? rig.left[id] || 0 : most;
    return Math.min(carried, left);
  }

  function slice(s, n) {
    var a = n * 60 - 30, b = n * 60 + 30, go = Math.asin(5 / OUT) / RAD, gi = Math.asin(5 / IN) / RAD, gm = Math.asin(5 / (IN + 13)) / RAD;
    var w = weapon(s.row), pos = at(192, n * 60), low = "", top = "", ic = "", name = "", none = false;
    if (s.stimpak) {
      var most = data.rig ? data.rig.stimpaks.most : data.stimpaks, has = aidCount(data.rig ? data.rig.stimpaks.id : 0, data.stimpaks, most);
      ic = icons.stimpak; none = !has;
      low = data.rig ? has + " of " + most : String(has);
      name = data.aidKeys ? String(STIMPAK_KEY) : "";
    } else if (s.row === 4) {
      var g = data.rig && data.rig.grenades;
      var can = w ? (g && g.limit ? (data.rig.fight ? g.left : Math.min(g.most, w.count)) : w.count) : 0;
      ic = icons.grenade; none = !can;
      low = w ? (g && g.limit ? can + " of " + g.most : String(can)) : "";
    } else {
      none = !w;
      if (w && w.gun) top = w.charge ? String(w.loaded) : w.loaded + " / " + w.reserve;
      name = keyName(data.keys[s.row]);
    }
    var h = '<g class="slice' + (none ? " none" : "") + '" data-n="' + n + '">';
    h += '<path class="face" d="M' + pt(IN, a + gi) + "L" + pt(OUT, a + go) + "A" + OUT + " " + OUT + " 0 0 1 " + pt(OUT, b - go) + "L" + pt(IN, b - gi) + "A" + IN + " " + IN + " 0 0 0 " + pt(IN, a + gi) + 'Z"/>';
    h += '<path class="rim" d="M' + pt(OUT, a + go) + "A" + OUT + " " + OUT + " 0 0 1 " + pt(OUT, b - go) + '"/>';
    h += '<path class="mark" d="M' + pt(IN + 2, a + gi) + "L" + pt(IN + 17, a + gm) + "A" + (IN + 17) + " " + (IN + 17) + " 0 0 1 " + pt(IN + 17, b - gm) + "L" + pt(IN + 2, b - gi) + "A" + (IN + 2) + " " + (IN + 2) + " 0 0 0 " + pt(IN + 2, a + gi) + 'Z"/>';
    h += '<g transform="translate(' + pos[0].toFixed(2) + " " + pos[1].toFixed(2) + ')"><circle r="37" fill="rgba(0,0,0,.42)"/><g class="g ic">' + ic + "</g>" + (top ? text(0, -44, 17, top) : "") + (low ? text(0, 55, 15, low) : "") + "</g>";
    if (name) {
      var k = at(OUT - 14, n * 60 + (n === 0 || n > 2 ? -23 : 23));
      h += text(k[0].toFixed(2), (k[1] + 5).toFixed(2), 13, name, "d");
    }
    return h + "</g>";
  }

  function bullet(x) { return '<path d="M' + (x - 3) + " 9V-3Q" + (x - 2.5) + " -8 " + x + " -11Q" + (x + 2.5) + " -8 " + (x + 3) + ' -3V9z"/>'; }

  function kind(w, name) { return name === w.caliber ? "Standard" : short(name, 13); }

  // The middle of the wheel for one slice.
  function core(s, n) {
    var w = weapon(s.row), h = "";
    if (s.stimpak) h = text(0, -8, 18, "STIMPAK", "g") + text(0, 14, 14, "Use one");
    else if (!w) h = text(0, 5, 14, "Empty", "d");
    else if (!w.gun) h = text(0, 5, w.name.length > 16 ? 13 : 16, short(w.name, 22), "g");
    else {
      h = text(0, -44, w.name.length > 16 ? 12.5 : 16, short(w.name, 22), "g") + text(0, -24, 13, short(w.caliber, 20));
      // The mode on the left, the ammo on the right: what goes in at the next reload, where there is a choice, else what is in use.
      if (w.mode >= 0) {
        h += '<g class="g" transform="translate(-38 7)">' + (w.mode < 2 ? bullet(0) : bullet(-9) + bullet(0) + bullet(9)) + "</g>";
        h += text(-38, 34, 11, w.mode === 2 ? w.burst + "-round" : MODES[w.mode]) + (w.switches ? key(-38, 52, keyName(w.modeKey)) : "");
        if (w.switches) h += '<path class="d" d="M-62 3v10l-6 -5zM-14 3v10l6 -5z"/>';
      }
      h += '<g class="g" transform="translate(38 7)"><path d="M-14 -9H14V9H-14z" opacity=".35"/><path d="M-14 -9H14V-5H-14z"/></g>' + text(38, 34, 11, kind(w, w.next || w.round));
      if (w.next) h += '<path class="d" d="M14 3v10l-6 -5zM62 3v10l6 -5z"/>' + key(38, 52, keyName(w.ammoKey)) + text(0, 74, 10, "Next reload" + (w.nextMagazines > 0 ? ", " + w.nextMagazines + " left" : ""), "d");
    }
    return '<g class="core" data-n="' + n + '">' + h + "</g>";
  }

  // Shortcuts beside the wheel, each with a key of its own.
  function side(x, y, icon, name, state, keyText, off) {
    var left = x < 0;
    return '<g transform="translate(' + x + " " + y + ')" opacity="' + (off ? 0.7 : 1) + '"><rect x="-72" y="-20" width="144" height="40" fill="rgba(9,12,10,.82)"/><path d="M' + (left ? -72 : 72) + ' -20v40" stroke="rgb(var(--g))" stroke-width="2"/><g class="g" transform="translate(' + (left ? -53 : 48) + ' 0)">' + icon + "</g>" +
      '<g style="text-anchor:' + (left ? "start" : "end") + '"><text style="text-anchor:inherit" x="' + (left ? -36 : 24) + '" y="-1" font-size="13">' + esc(short(name, left ? 11 : 12)) + '</text><text class="d" style="text-anchor:inherit" x="' + (left ? -36 : 24) + '" y="14" font-size="11.5">' + esc(state) + "</text></g>" + key(left ? 57 : -57, 0, keyText) + "</g>";
  }

  // From the wheel's lower edge down, following its curve.
  var PLACES = [[322, 166], [292, 214], [262, 262], [232, 310]];

  function sides() {
    var h = "", rig = data.rig, row = 0;
    (rig && data.aidKeys ? rig.aid : []).slice(0, 4).forEach(function (a, i) {
      if (!a) return;
      var most = 2 * rig.aid.filter(function (b) { return b && b.id === a.id; }).length, n = aidCount(a.id, a.count, most), p = PLACES[row++];
      h += side(-p[0], p[1], icons.pill, a.name, n + " of " + most, String(STIMPAK_KEY + 1 + i), !n);
    });
    var l = data.lights;
    if (l) {
      h += side(PLACES[0][0], PLACES[0][1], icons.light, "Flashlight", l.hasLight ? (l.light ? "On" : "Off") : "Not on gun", keyName(l.lightKey), !l.hasLight);
      h += side(PLACES[1][0], PLACES[1][1], icons.laser, "Laser", l.hasLaser ? (l.laser ? "On" : "Off") : "Not on gun", keyName(l.laserKey), !l.hasLaser);
    }
    var v = data.vision;
    if (v) {
      var place = PLACES[l ? 2 : 0];
      h += side(place[0], place[1], icons.goggles, "Night vision", v.enabled ? "On" : "Off", keyName(v.key), false);
    }
    return h;
  }

  function pictures() {
    return SLICES.map(function (s, n) {
      var w = s.row === 4 ? null : weapon(s.row), pos = at(192, n * 60), wide = w && w.gun ? (w.pistol ? 74 : 132) : 104, high = 60;
      if (!w) return "";
      var u = function (v) { return "calc(var(--u)*" + v.toFixed(2) + ")"; };
      return '<div class="pic" data-model="' + w.row + '" data-id="wheel' + w.row + '" style="left:' + u(pos[0] - wide / 2) + ";top:" + u(pos[1] - high / 2) + ";width:" + u(wide) + ";height:" + u(high) + '">' + window.Items.picture(w) + "</div>";
    }).join("");
  }

  function mark() {
    document.querySelectorAll(".slice,.core").forEach(function (el) { el.classList.toggle("on", Number(el.dataset.n) === shownSlice(el)); });
  }
  // With nothing chosen yet, the middle is about the weapon in hand.
  function shownSlice(el) {
    if (chosen >= 0 || el.classList.contains("slice")) return chosen;
    return SLICES.findIndex(function (s) { var w = s.row === 4 ? null : weapon(s.row); return !!(w && w.equipped); });
  }

  window.showRadial = function (json) {
    data = JSON.parse(json);
    document.documentElement.style.setProperty("--g", data.color.join(","));
    document.getElementById("wheel").innerHTML = '<svg class="plate" viewBox="-640 -345 1280 720">' + SLICES.map(slice).join("") + '<circle r="94" fill="rgba(9,12,10,.86)"/>' + SLICES.map(core).join("") + sides() + "</svg>" + pictures();
    mark();
    window.Models.watch();
    window.Models.draw();
  };

  window.showChosen = function (n) {
    chosen = Number(n);
    if (data) mark();
  };

  window.Models.use({
    item: function (row) { return data && weapon(Number(row)); },
    open: function () { return !!data; },
    color: function () { return data ? data.color : [18, 255, 21]; },
    pictures: true
  });
})();

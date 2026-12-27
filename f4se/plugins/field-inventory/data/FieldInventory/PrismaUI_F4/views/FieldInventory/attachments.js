"use strict";
// The page for swapping the parts of one gun. panel.js opens it, and gives it what the other pages use.
// The DLL answers gameAttach with showAttachments, whose points are the gun's sights, muzzle, magazine and rails:
//   { list, row, combat, points: [{ point, label, now, off, stuck, parts: [{ id, name, count, changes: [[label, text]] }] }] }
// "off" says that the part on the gun can come off without another taking its place, "stuck" that only a workbench can.
window.attachmentsPage = function (p) {
  // The gun's numbers, and beside them what the chosen part would do to them.
  function numbers(rows, changes) {
    var left = changes.slice();
    var line = function (label, value, change) {
      var worse = change && (label === "Weight") === (change[1].charAt(0) === "+");
      return '<div class="kv"><span>' + p.esc(label) + "</span><b>" + p.esc(value) + "</b>" + (changes.length ? "<i" + (worse ? ' class="worse"' : "") + ">" + (change ? p.esc(change[1]) : "") + "</i>" : "") + "</div>";
    };
    return rows.map(function (r) {
      var change = left.filter(function (c) { return c[0] === r[0]; })[0];
      if (change) left.splice(left.indexOf(change), 1);
      return line(r[0], r[1], change);
    }).join("") + left.map(function (c) { return line(c[0], "", c); }).join("");
  }

  return function (got) {
    if (got.none) return p.panel("Attachments", "half", '<div class="text">No gun in your weapon slots</div>');
    // Each point lists what can go on it. The arrow keys walk through all of them, point by point.
    var n = 0, chosen = null;
    p.start();
    var points = got.points.map(function (point) {
      var first = n, mine = false, option = function (left, right, verb, part) {
        if (n++ === p.picked()) { mine = true; chosen = { point: point, part: part, off: verb === "Take off" }; }
        return p.pick(left, right, got.combat || !verb, !got.combat && verb, function () {
          p.call("gameFit", [got.list, got.row, point.point, part ? part.id : 0].join(" "));
        });
      };
      var fits = p.list(point.parts).map(function (part) { return option(part.name, part.count > 1 ? "x" + part.count : "", "Fit", part); }).join("") +
        (point.off ? option("Take off", "", "Take off", null) : "");
      if (!fits) fits = option(point.stuck ? "Only comes off at a workbench" : "Nothing you carry fits", "", "", null);
      else if (point.stuck) fits += '<div class="att-none">Without another part it only comes off at a workbench</div>';
      return { first: first, on: mine, fits: fits, point: point };
    });
    var on = points.filter(function (x) { return x.on; })[0] || points[0];
    var guns = p.guns(), gun = p.item(got.row);
    var body = !on ? '<div class="text">This gun has no parts that can be swapped here</div>' :
      '<div class="points scroll">' + points.map(function (x) {
        return '<button class="point' + (x === on ? " on" : "") + '" data-goto="' + x.first + '"><i>' + p.esc(x.point.label) + "</i><span>" + p.esc(x.point.now || "Empty") + "</span></button>";
      }).join("") + '</div><div class="fits"><div class="picks scroll">' + on.fits + "</div></div>";
    return '<div id="att"><div class="att-name">' + (guns.length > 1 ? '<button data-turn="-1">&lt;</button>' : "") + p.esc(gun.name) + (guns.length > 1 ? '<button data-turn="1">&gt;</button>' : "") + "</div>" +
      '<div class="art" data-id="attach" data-model="' + got.row + '">' + p.picture(got.row) + "</div>" +
      (got.combat ? '<div class="att-lock">Locked in combat</div>' : "") +
      '<div class="stats">' + numbers(p.numbers(gun), chosen && chosen.part ? p.list(chosen.part.changes) : []) + "</div>" +
      p.panel(on ? on.point.label : "Attachments", "", body) + "</div>";
  };
};

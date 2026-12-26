"use strict";
// The page for swapping the parts of one gun. panel.js opens it, and gives it what the other pages use.
// The DLL answers gameAttach with showAttachments, whose points are the gun's sights, muzzle, magazine and rails:
//   { list, row, combat, points: [{ point, label, now, off, stuck, parts: [{ id, name, count, changes: [[label, text]] }] }] }
// "off" says that the part on the gun can come off without another taking its place, "stuck" that only a workbench can.
window.attachmentsPage = function (p) {
  function change(c) { return p.kv(p.esc(c[0]), c[1]); }

  return function (got) {
    var chosen = null, n = 0;
    p.start();
    var add = function (left, right, verb, point, part) {
      if (n++ === p.picked()) chosen = { point: point, part: part };
      return p.pick(left, right, got.combat, !got.combat && verb, function () {
        p.call("gameFit", [got.list, got.row, point.point, part ? part.id : 0].join(" "));
      });
    };
    var lines = got.points.map(function (point) {
      var parts = p.list(point.parts);
      return '<div class="sub">' + p.esc(point.label) + '</div><div class="att-now">' + p.esc(point.now || "Empty") + "</div>" +
        parts.map(function (part) { return add(part.name, part.count > 1 ? "x" + part.count : "", "Fit", point, part); }).join("") +
        (point.off ? add("Take off", "", "Take off", point, null) : "") +
        (point.stuck ? '<div class="att-none">Only comes off at a workbench</div>' : parts.length || point.off ? "" : '<div class="att-none">Nothing you carry fits</div>');
    }).join("");
    // The guns in the weapon slots, to step through with the arrow keys, and this one if it isn't among them.
    var guns = p.guns().indexOf(got.row) < 0 ? [got.row].concat(p.guns()) : p.guns();
    var switcher = '<div class="att-guns">' + guns.map(function (row) {
      return '<button data-gun="' + row + '"' + (row === got.row ? ' class="on"' : "") + ">" + p.esc(p.item(row).name) + "</button>";
    }).join("") + "</div>";
    var changes = chosen && chosen.part ? p.list(chosen.part.changes) : [];
    var side = switcher + '<div class="art att-gun" data-id="attach" data-model="' + got.row + '">' + p.picture(got.row) + "</div>" +
      (got.combat ? '<div class="att-lock">Locked in combat</div>' : "") +
      (chosen ? '<div class="sub">' + p.esc(chosen.part ? chosen.part.name : "Take off " + chosen.point.now) + "</div>" +
        (changes.map(change).join("") || '<div class="att-none">' + (chosen.part ? "No change to the gun's numbers" : "Goes back to your bag") + "</div>") : "");
    return p.panel(p.item(got.row).name, "half", side) +
      p.panel("Attachments", "half", lines ? p.scroll(lines) : '<div class="text">This gun has no parts that can be swapped here</div>');
  };
};

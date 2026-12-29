"use strict";
// How the pages show items: their drawings, the rows of a list and the card. It takes the items as src/Items.h writes
// them, from any inventory. Each item also needs "row", its place in the list it came from.
window.Items = (function () {
  var P = function (d, o) { return '<path d="' + d + '" opacity="' + (o || 1) + '"/>'; };
  var svg = function (v, b) { return '<svg viewBox="0 0 ' + v + '" fill="currentColor">' + b + "</svg>"; };
  var art = {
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

  function byName(a, b) { return a.name.localeCompare(b.name); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function time(s) { return s < 60 || s % 60 && s < 600 ? s + " s" : Math.round(s / 60) + " min"; }
  function num(n) { return String(Math.round(n * 10) / 10); }

  var KINDS = ["Weapons", "Armor", "Ammo", "Aid", "Misc"];
  var SORTS = [
    ["type", function (a, b) { return KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind) || byName(a, b); }],
    ["name", byName],
    ["weight", function (a, b) { return b.weight * b.count - a.weight * a.count; }],
    ["value", function (a, b) { return b.value - a.value; }]
  ];

  // Bits of the game's body slots, counted from slot 30.
  var HEAD = [0, 1, 16, 17, 19], OUTFIT = [3], PIECES = [["Chest", 11], ["L arm", 12], ["R arm", 13], ["L leg", 14], ["R leg", 15]];

  function wearable(i) { return i && (i.kind === "Weapons" || i.kind === "Armor"); }

  function picture(i) {
    if (i.kind === "Weapons") return i.thrown ? art.gren : !i.gun ? art.blade : i.heavy ? art.mini : i.pistol ? art.pist : art.ak;
    if (i.kind === "Armor") return covers(i, HEAD) ? art.helm : covers(i, [3, 11, 29]) ? art.vest : art.limb;
    return i.kind === "Ammo" ? art.ammo : i.kind === "Aid" ? art.stim : art.junk;
  }
  function covers(i, bits) { return bits.some(function (b) { return (i.slots >>> b) & 1; }); }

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
    return [["Base damage", num(i.damage)]].concat(i.blast ? [["Of which blast", num(i.blast)]] : [], i.typed || [], i.gun ? [["Range", Math.round(i.range / 70) + " m"], ["Magazine", i.magazine]] : [], i.ammo ? [["Ammo", i.ammo]] : []);
  }

  // One line of a list, with the columns name, count, weight and value.
  function row(i, chosen) {
    return '<button class="row' + (chosen ? " sel" : "") + (i.equipped ? " worn" : "") + '" data-row="' + i.row + '">' + picture(i) +
      '<span class="nm">' + esc(i.name) + "</span><span>" + i.count + "</span><span>" + num(i.weight * i.count) + "</span><span>" + i.value + "</span></button>";
  }

  // The card of an item. The effects are those of the aid items in its list, by form.
  function card(i, effects) {
    var h = "";
    if (i.kind === "Weapons") h += rows(numbers(i));
    if (i.kind === "Armor") h += kv("Damage Threshold", i.armor) + rows(i.typed);
    if (i.kind === "Aid") h += ((effects || {})[i.id] || []).map(function (e) {
      return kv(e.name, [e.size ? num(e.size) : "", e.seconds ? "for " + time(e.seconds) : ""].filter(Boolean).join(" ") || "Yes");
    }).join("");
    h += rows(i.extra);
    if (i.quest) h += kv("Quest item", "Can't be dropped");
    // The row's value is that of the whole stack, like its weight column. The card is about one of them.
    h += kv("Weight", num(i.weight)) + kv("Value", i.count > 1 ? Math.round(i.value / i.count) : i.value);
    var parts = i.parts.map(part).join("");
    if (parts) h += '<div class="sub">Attachments</div><div class="parts">' + parts + "</div>";
    if (i.mod || i.author) h += '<div class="from">' + esc([i.mod, i.author && "by " + i.author].filter(Boolean).join(" ")) + "</div>";
    return "<h2" + (i.name.length > 24 ? ' class="long"' : "") + "><span>" + esc(i.name) + '</span></h2><div class="in"><div class="art" data-id="item" data-model="' + i.row + '">' + picture(i) + "</div>" + h + "</div>";
  }

  return {
    P: P, svg: svg, art: art, KINDS: KINDS, SORTS: SORTS, HEAD: HEAD, OUTFIT: OUTFIT,
    PIECES: PIECES, byName: byName, esc: esc, time: time, num: num, wearable: wearable, picture: picture,
    covers: covers, kv: kv, rows: rows, part: part, numbers: numbers, row: row, card: card
  };
})();

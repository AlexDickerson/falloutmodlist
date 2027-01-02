// The encyclopedia: a page for each enemy, gun, armor and round, once the player has found it. codexdata.js has what the
// plugins' records don't give away at runtime, codextext.js what people wrote, and the DLL the rest.
(function () {
  "use strict";
  var DATA = window.CODEX || { enemies: [], guns: [], armor: [], ammo: [], kills: {} }, TEXTS = window.CODEX_TEXT || {};
  var SECTIONS = { bestiary: "enemies", weapons: "guns", armor: "armor", ammo: "ammo" };
  var TITLES = { bestiary: "Bestiary", weapons: "Weapons", armor: "Armor", ammo: "Ammo" };
  var ABOUT = {
    bestiary: "The number is how many you have killed.", weapons: "A gun gets its page when you first pick it up.",
    armor: "Versions of the same armor share a page.", ammo: "The number is how many you carry."
  };
  // The body and head that armor is shown on.
  var BODY = ["fallout4.esm|000D64", "fallout4.esm|013746"];
  // Each pellet meets the armor on its own. How many there are is in the guns' records.
  var PELLETS = { "12 Gauge": 8, "20 Gauge": 6, ".410 Gauge": 4 };
  var LEVELS = [["No armor", 0], ["Light, 10", 10], ["Medium, 30", 30], ["Heavy, 50", 50], ["Power armor, 100", 100]];
  var IMMUNE = 500;

  window.codexPage = function (panel) {
    var esc = panel.esc, killed = {}, carried = {}, found = {}, all = false;
    var facts = {}, looks = {};    // the DLL's answers, by record and by what is worn; "asked" until they are here
    var last = {}, variants = {};  // the entry each section was left on, and the variant of each entry
    var query = null, shown = [], section = "", reveal = false;

    var pageOf = {};               // which enemy page an NPC belongs to
    Object.keys(DATA.kills).forEach(function (plugin) {
      Object.keys(DATA.kills[plugin]).forEach(function (n) {
        DATA.kills[plugin][n].split(" ").forEach(function (id) { pageOf[plugin + "|" + id] = DATA.enemies[n].id; });
      });
    });

    function formsOf(e) {
      return e.forms || (e.tabs || []).reduce(function (sum, t) { return sum.concat(t.forms || []); }, []).concat(e.loose || []);
    }
    function amount(e) { return formsOf(e).reduce(function (sum, f) { return sum + (carried[f] || 0); }, 0); }
    function has(name, e) { return all || (name === "bestiary" ? killed[e.id] > 0 : formsOf(e).some(function (f) { return found[f]; })); }
    function entries(name) { return DATA[SECTIONS[name]]; }
    function tabAt(e) { return Math.min(variants[e.id] || 0, Math.max(0, (e.tabs || []).length - 1)); }

    // Asks for what isn't known yet. The page is drawn again once it is here.
    function want(keys) {
      var ask = keys.filter(function (k) { return !facts[k]; });
      ask.forEach(function (k) { facts[k] = "asked"; });
      if (ask.length) panel.call("gameCodexFacts", ask.join(";"));
    }
    function fact(key) { return facts[key] && facts[key] !== "asked" && !facts[key].missing ? facts[key] : null; }
    // Of several records for the same thing, one that the player has seen.
    function best(forms) {
      var here = forms.filter(fact);
      return here.filter(function (f) { return found[f]; })[0] || here[0];
    }

    function short(name) { return name.replace(/ (Round|Shell)$/, ""); }
    function roundName(e, t) { return short(e.name) + (t.name === "Standard" ? "" : " " + t.name.replace(/^.*, /, "")); }
    function pellets(e, t) { return t.name === "Slug" ? 1 : PELLETS[short(e.name)] || 1; }
    // The rounds the player has found, those they carry first. With an entry, only its own.
    function rounds(only) {
      var out = [];
      DATA.ammo.forEach(function (e) {
        if (only && e !== only) return;
        e.tabs.forEach(function (t) {
          var seen = t.forms.filter(function (f) { return found[f] || all; }), f = best(seen);
          if (!f || !(fact(f).damage > 0)) return;
          out.push({ name: roundName(e, t), damage: fact(f).damage, blast: fact(f).blast || 0, pierce: fact(f).pierce, pellets: pellets(e, t), carried: t.forms.reduce(function (sum, k) { return sum + (carried[k] || 0); }, 0) });
        });
      });
      return out.sort(function (a, b) { return b.carried - a.carried; });
    }
    // What is left of a round's damage behind armor, by the rule of the Damage Threshold plugin.
    function through(damage, pierce, armor) { return Math.max(damage - Math.max(0, armor - pierce), damage * 0.05); }

    function box(title, body, grow) { return '<div class="pan" style="flex:' + (grow ? "1" : "none") + '"><h2><span>' + title + '</span></h2><div class="in">' + body + "</div></div>"; }
    function cells(widths, list, cls) {
      return '<div class="line ' + cls + '" style="grid-template-columns:' + widths + '">' + list.map(function (c) { return "<span>" + esc(c) + "</span>"; }).join("") + "</div>";
    }
    function table(widths, head, rows) { return cells(widths, head, "head") + rows.map(function (r) { return cells(widths, r, ""); }).join(""); }
    function chances(e, title, head, most) {
      var by = (e.by || []).slice(0, most || 5);
      return box(title, by.length ? table("1fr 5rem", [head, "Chance"], by.map(function (b) { return [b[0], b[1] + "%"]; })) : note("No enemy is known to."));
    }
    function note(text) { return '<div class="note">' + esc(text) + "</div>"; }
    function round(n) { return String(Math.round(n)); }

    var sides = {
      bestiary: function (e, t) {
        want(ammoForms());
        var armor = t.armor || [], resist = t.resist || {}, base = resist.Damage || 0, kinds = [], rows;
        // Kinds of damage with the same threshold share a line.
        ["Damage", "Energy", "Electric", "Fire", "Cold", "Poison", "Radiation"].forEach(function (k) {
          var value = resist[k];
          if (!value || k === "Damage" && armor.length) return;
          var same = kinds.filter(function (r) { return r[1] === value && r[0] !== "Damage"; })[0];
          if (k !== "Damage" && value >= IMMUNE) { same = kinds.filter(function (r) { return r[1] === "Immune"; })[0]; value = "Immune"; }
          if (same) same[0] += ", " + k.toLowerCase(); else kinds.push([k, value]);
        });
        var body = '<div class="line health"><span>Health</span><span>' + round(t.health) + "</span></div>";
        if (armor.length) {
          body += table("1fr 5rem 5rem", ["Damage threshold", "Usual", "Best"], armor.map(function (a) { return [a[0], a[1] + base, a[2] + base]; }));
          if (kinds.length) body += note("Also " + kinds.map(function (k) { return k[0].toLowerCase().replace(/, (\w+)$/, " and $1") + " " + String(k[1]).toLowerCase(); }).join(", ") + ".");
        } else if (kinds.length) body += table("1fr 6rem", ["Threshold", "All over"], kinds);

        var parts = (t.parts || []).slice().sort(function (a, b) { return b[1] - a[1]; }), weak = parts[0], hard = parts[parts.length - 1];
        var columns = [["Body", 1]];
        if (weak && weak[1] > 1) columns.unshift(weak);
        if (hard && hard[1] < 1) columns.push(hard);
        var named = function (n) { return armor.filter(function (a) { return a[0] === n; })[0]; };
        var on = function (part) {
          var row = named(part) || named("Body") || named("Suit");  // power armor has one number for all of it
          return base + (row ? row[1] : 0);
        };
        // An explosion hits the whole body: it meets the average of torso, head and the four limbs, and no weak spot
        // counts for it. That it ignores no armor is an assumption.
        var whole = base;
        var usual = function (n) { var a = named(n); return a ? a[1] : null; };
        if (armor.length) {
          var suit = usual("Suit"), body = usual("Body") || 0, head = usual("Head"), limbs = usual("Arms and legs");
          if (limbs === null) limbs = ((usual("Arms") || 0) + (usual("Legs") || 0)) / 2;
          whole += suit !== null ? suit : (body + (head === null ? body : head) + 4 * limbs) / 6;
        }
        rows = rounds().slice(0, 5).map(function (r) {
          var direct = r.damage - r.blast, burst = r.blast > 0 ? through(r.blast, 0, whole) : 0;
          return [r.name].concat(columns.map(function (c) {
            var hit = (direct > 0 ? through(direct, r.pierce, on(c[0])) * c[1] : 0) + burst;
            return Math.ceil(t.health / (hit * r.pellets));
          }));
        });
        var text = TEXTS[e.id] || {}, used = armor.length ? armor.length + 4 : kinds.length + 2;
        // As many lines as the column has room for.
        var gear = (t.gear || []).slice(0, Math.max(2, Math.min(7, 12 - used - (text.notes ? 4 : 0))));
        var heads = columns.map(function (c) { return c[0] + (c[1] === 1 ? "" : " x" + Number(c[1].toFixed(2))); });
        var widths = "1fr" + heads.map(function (h) { return " " + Math.max(columns.length > 2 ? 4.4 : 5.4, h.length * 0.56 + 0.2).toFixed(1) + "rem"; }).join("");
        return box("Protection", body) +
          (text.notes ? box("Attacks and habits", '<div class="ab">' + esc(text.notes) + "</div>") : "") +
          (gear.length ? box("Carries", table("1fr 5rem", ["Common gear", "Chance"], gear.map(function (g) { return [g[0], g[1] + "%"]; }))) : "") +
          box("Hits to kill", rows.length ? table(widths, ["Your round"].concat(heads), rows) +
            (armor.length ? note("With the usual armor.") : "") : note("Shows the rounds you have found."), true);
      },

      weapons: function (e) {
        var ammo = DATA.ammo.filter(function (a) { return a.name === e.round; })[0];
        want(e.forms.concat(ammo ? formsOf(ammo) : []));
        var f = fact(best(e.forms)), plain = ammo && fact(best(ammo.tabs[0].forms)), rows = "";
        var kv = function (label, value) { if (value) rows += panel.kv(esc(label), value); };
        if (f) {
          var hit = f.damage + (plain ? plain.damage : 0), extra = f.extra || [];
          kv("Damage", hit > 0 ? (f.pellets > 1 ? f.pellets + " x " : "") + round(hit) : "");
          (f.typed || []).forEach(function (r) { kv(r[0], r[1]); });
          kv("Fire rate", e.rate ? Math.round(e.rate * f.speed * 60) + " / min" : "");
          kv("Magazine", f.magazine > 0 ? f.magazine : "");
          kv("Weight", f.weight.toFixed(1));
          extra.forEach(function (r) { kv(r[0], r[1]); });
        }
        var mine = ammo ? rounds(ammo).slice(0, 5) : [];
        return box("As issued", rows || note(f || !e.forms.some(function (k) { return facts[k] === "asked"; }) ? "Nothing known." : "Loading")) + chances(e, "Who carries it", "Enemy", 4) +
          box("Rounds you have found", (mine.length ? table("1fr 6rem 5rem", ["Round", "Damage", "Pierces"], mine.map(function (r) { return [r.name, (r.pellets > 1 ? r.pellets + " x " : "") + round(r.damage), round(r.pierce)]; })) :
            note(e.round ? "None for it yet. It takes " + short(e.round) + "." : "It takes no rounds.")) + (f && f.author ? '<div class="note maker">Model by ' + esc(f.author) + "</div>" : ""), true);
      },

      armor: function (e, t) {
        want(e.tabs.reduce(function (sum, v) { return sum.concat(v.forms); }, []).concat(ammoForms()));
        var at = tabAt(e), from = Math.max(0, Math.min(at - 3, e.tabs.length - 7));
        var numbers = function (v) {
          var f = fact(best(v.forms)), energy = f && (f.typed || []).filter(function (r) { return /^Energy/.test(r[0]); })[0];
          return f ? [v.name, f.armor, energy ? energy[1] : 0, f.weight.toFixed(1)] : [v.name, "", "", ""];
        };
        var widths = "1fr 4.4rem 4.4rem 4.4rem", f = fact(best(t.forms));
        var versions = cells(widths, ["", "Damage", "Energy", "Weight"], "head") + e.tabs.map(function (v, n) { return n < from || n >= from + 7 ? "" : cells(widths, numbers(v), n === at ? "on" : ""); }).join("");
        var stops = f ? rounds().slice(0, 5).map(function (r) { return [r.name, round(through(r.damage, r.pierce, f.armor)) + " of " + round(r.damage) + (r.pellets > 1 ? ", x" + r.pellets : "")]; }) : [];
        return box("Versions", versions) + box("What it stops", stops.length ? table("1fr 9rem", ["Body hit", "Gets through"], stops) : note("Shows the rounds you have found.")) + chances(e, "Who wears it", "Enemy").replace("flex:none", "flex:1");
      },

      ammo: function (e, t) {
        var guns = DATA.guns.filter(function (g) { return g.round === e.name && has("weapons", g); }).slice(0, 6);
        want(formsOf(e).concat(guns.reduce(function (sum, g) { return sum.concat(g.forms); }, [])));
        var f = fact(best(t.forms)), bars = "";
        if (f && f.damage > 0) {
          bars = '<div class="line health"><span>' + (pellets(e, t) > 1 ? "Damage, each of " + pellets(e, t) + " pellets" : "Damage") + "</span><span>" + round(f.damage) + "</span></div>" +
            '<div class="line"><span>Armor it ignores</span><span>' + round(f.pierce) + "</span></div>" +
            LEVELS.map(function (l) {
              var left = through(f.damage, f.pierce, l[1]);
              return '<div class="left"><span>' + l[0] + '</span><div class="bar"><i style="width:' + Math.round(100 * left / f.damage) + '%"></i></div><b>' + round(left) + "</b></div>";
            }).join("");
        }
        return box("What gets through, body hit", bars || note(f ? "The gun alone sets the damage." : "Loading")) +
          box("Fired by", guns.length ? table("1fr 6rem", ["Guns you have found", "Magazine"], guns.map(function (g) { var n = fact(best(g.forms)); return [g.name, n && n.magazine > 0 ? n.magazine : ""]; })) : note("None of the guns you have found.")) +
          chances(e, "Who carries it", "Enemy").replace("flex:none", "flex:1");
      }
    };
    function ammoForms() { return DATA.ammo.reduce(function (sum, e) { return sum.concat(formsOf(e)); }, []); }

    function kindOf(name, e) {
      return name === "bestiary" ? e.kind : name === "weapons" ? e.group.replace(/s$/, "") + (e.round ? ", " + short(e.round) : "") : e.group;
    }
    function count(name, e) { var n = name === "bestiary" ? killed[e.id] || 0 : amount(e); return !n ? "" : name === "bestiary" || name === "ammo" ? String(n) : "Carried"; }

    function matches(e) {
      if (!query) return true;
      return (e.name + " " + short(e.round || "")).toLowerCase().indexOf(query.toLowerCase()) >= 0;
    }

    // The variants fit one line, so of many only those around the chosen one are there.
    function chips(e) {
      var tabs = e.tabs || [], at = tabAt(e), from = at, to = at, room = 46 - (tabs[at] ? tabs[at].name.length + 3 : 0);
      if (tabs.length < 2) return "";
      for (var more = true; more;) {
        more = false;
        if (to + 1 < tabs.length && tabs[to + 1].name.length + 3 <= room) { room -= tabs[++to].name.length + 3; more = true; }
        if (from > 0 && tabs[from - 1].name.length + 3 <= room) { room -= tabs[--from].name.length + 3; more = true; }
      }
      return '<div class="chips">' + (from ? '<button data-variant="' + (from - 1) + '">&lt;</button>' : "") + tabs.slice(from, to + 1).map(function (t, n) {
        return '<button data-variant="' + (from + n) + '"' + (from + n === at ? ' class="on"' : "") + ">" + esc(t.name) + "</button>";
      }).join("") + (to + 1 < tabs.length ? '<button data-variant="' + (to + 1) + '">&gt;</button>' : "") + "</div>";
    }

    function draw(name) {
      var entered = section !== name;
      section = name;
      panel.start();
      var known = entries(name).filter(function (e) { return has(name, e); });
      shown = known.filter(matches);
      var groups = [], lines = "";
      entries(name).forEach(function (e) { if (groups.indexOf(e.group) < 0) groups.push(e.group); });
      // In the order they are shown, which is the order of the keys.
      shown = groups.reduce(function (sum, g) { return sum.concat(shown.filter(function (e) { return e.group === g; })); }, []);
      if (entered) {
        panel.choose(Math.max(0, shown.map(function (e) { return e.id; }).indexOf(last[name])));
        reveal = true;
      }
      if (panel.picked() >= shown.length) panel.choose(0);
      groups.forEach(function (g) {
        var rows = shown.filter(function (e) { return e.group === g; }), hidden = entries(name).filter(function (e) { return e.group === g && !has(name, e); }).length;
        if (!rows.length && (query || !hidden)) return;
        lines += '<div class="sub">' + g + "</div>" + rows.map(function (e) { return panel.pick(e.name.replace(/ (Round|Shell)$/, ""), count(name, e)); }).join("") +
          (hidden && !query ? '<div class="unfound">' + hidden + " not found yet</div>" : "");
      });
      var e = shown[panel.picked()], left = '<div class="pan index"><h2><span>' + TITLES[name] + '</span></h2><div class="in">' +
        (query === null ? "" : '<div class="find">' + esc(query) + "<i></i></div>") + '<div class="scroll picks">' + (lines || note("Nothing by that name.")) + "</div>" +
        '<div class="about">' + known.length + " of " + entries(name).length + " found. " + ABOUT[name] + "</div></div></div>";
      if (!e) return left + '<div class="entry"></div><div class="side"></div>';
      last[name] = e.id;
      var t = (e.tabs || [])[tabAt(e)] || {}, text = (TEXTS[e.id] || {}).text;
      return left + '<div class="entry"><div class="title">' + esc(e.name) + "<i>" + esc(kindOf(name, e)) + '</i></div><div class="figure" data-model="codex" data-id="codex"></div>' + chips(e) +
        (text ? '<div class="lore">' + text.split(/\n+/).map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("") + "</div>" : "") + '</div><div class="side">' + sides[name](e, t) + "</div>";
    }

    function current() { return shown[panel.picked()]; }
    // What to show in the middle. Null until it is known.
    function model() {
      var e = current(), t = e && (e.tabs || [])[tabAt(e)], f, wear;
      if (!e) return null;
      if (section === "weapons" || section === "ammo") {
        f = fact(best(section === "weapons" ? e.forms : t.forms));
        return f && f.models && f.models.length ? { models: f.models, swaps: f.swaps, kind: section === "weapons" ? "Weapons" : "Ammo", pistol: e.group === "Pistols" } : null;
      }
      wear = section === "bestiary" ? t.wear : best(t.forms) ? [best(t.forms)].concat(BODY) : null;
      if (!wear || !wear.length) return null;
      wear = wear.join(";");
      if (!looks[wear]) { looks[wear] = "asked"; panel.call("gameCodexLook", wear); }
      return looks[wear] === "asked" || !looks[wear].models.length ? null : { models: looks[wear].models, swaps: looks[wear].swaps, kind: "Armor", standing: true, built: looks[wear].built };
    }

    function turn(by) {
      var e = current(), many = e ? (e.tabs || []).length : 0;
      if (many < 2) return;
      variants[e.id] = (tabAt(e) + by + many) % many;
      panel.draw();
    }

    // The search takes all letters while it is open. True if the key was for it.
    function key(code, repeat) {
      if (query === null) {
        if (code === 70) { if (!repeat) find(); return true; }
        if (code === 65 || code === 68) { turn(code === 65 ? -1 : 1); return true; }
        return false;
      }
      var letter = code >= 65 && code <= 90 || code >= 48 && code <= 57 || code === 32 ? String.fromCharCode(code).toLowerCase() : { 190: ".", 110: ".", 189: "-", 109: "-" }[code] || (code >= 96 && code <= 105 ? String(code - 96) : "");
      if (letter && query.length < 20) search(query + letter);
      else if (code === 8) search(query.slice(0, -1));
      else if ((code === 27 || code === 13) && !repeat) find();
      return !(code >= 37 && code <= 40) && code !== 9 && code !== 122;
    }
    function search(text) { query = text; panel.choose(0); panel.draw(); }
    // Opens the search, or closes it and stays on what it found.
    function find() {
      var e = current();
      query = query === null ? "" : null;
      panel.draw();
      panel.choose(e ? Math.max(0, shown.indexOf(e)) : 0);
      reveal = true;
      panel.draw();
    }

    window.showCodexFacts = function (json) {
      var got = JSON.parse(json);
      Object.keys(got).forEach(function (k) { facts[k] = got[k]; });
      if (section) panel.draw();
    };
    window.showCodexLook = function (json) {
      var got = JSON.parse(json);
      looks[got.wear] = got;
      if (section) panel.draw();
    };

    return {
      has: function (name) { return !!SECTIONS[name]; },
      show: function (got) {
        all = got.all; killed = {}; carried = got.carried; found = {};
        got.found.forEach(function (k) { found[k] = true; });
        // Who was placed says it best. A list that can be several creatures isn't in the data, and then the body tells.
        got.kills.forEach(function (k) { var id = pageOf[k[0]] || pageOf[k[1]]; if (id) killed[id] = (killed[id] || 0) + k[2]; });
      },
      // True once after the chosen line may have moved out of sight.
      reveal: function () { var now = reveal; reveal = false; return now; },
      draw: draw, model: model, key: key, find: find, turn: turn,
      variant: function (n) { var e = current(); if (e) { variants[e.id] = n; panel.draw(); } },
      variants: function () { var e = current(); return e ? (e.tabs || []).length : 0; },
      leave: function () { section = ""; query = null; },
      // The panel closed. The balance or the settings may be different next time.
      reset: function () { facts = {}; section = ""; query = null; }
    };
  };
})();

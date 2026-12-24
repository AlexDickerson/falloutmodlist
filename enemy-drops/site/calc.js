// Drop chances worked out from leveled list records. Runs in the page and in Node.
// Every result is a chance on paper: nothing here was measured in the game.
(function (root) {
  const LISTS = { LVLI: 1, LVLN: 1 };

  // opts.gates: false = every entry open whatever its level (Unleveled World), true = use opts.level
  function Calc(records, opts) {
    const R = records, gates = !!opts.gates, level = opts.level || 1;
    const memo = new Map();

    const chanceNone = r => Math.min(100, Math.max(0, r.g && R[r.g] ? R[r.g].v || 0 : r.cn || 0)) / 100;

    // Entries that can be picked. Blank entries are skipped: a live test showed they never win.
    function open(r) {
      let x = (r.x || []).filter(e => e[1] && R[e[1]] && e[2] > 0);
      if (!gates) return x;
      x = x.filter(e => e[0] <= level);
      if (r.f & 5) return x;                        // "all levels" or "use all"
      const top = Math.max(...x.map(e => e[0]));    // otherwise only the highest tier reached
      return x.filter(e => e[0] === top);
    }

    // Share of open entries kept by "max count" on a use-all list, and by a pick-one list.
    function share(r, x) {
      if (!x.length) return 0;
      if (r.f & 4) return r.max && r.max < x.length ? r.max / x.length : 1;
      return 1 / x.length;
    }

    // Map of item -> [chance of at least one, average number] for one roll of a form.
    function roll(id, armed) {
      const key = (armed ? "a" : "") + id;
      if (memo.has(key)) return memo.get(key);
      const r = R[id], out = new Map();
      memo.set(key, out);                           // also stops a list that contains itself
      if (!r) return out;
      if (r.t !== "LVLI") {
        out.set(id, [1, 1]);
        if (armed && r.t === "WEAP" && r.ammo) for (const [k, v] of roll(r.ammo, false)) out.set(k, v);
        return out;
      }
      const x = open(r), some = 1 - chanceNone(r), part = share(r, x), all = r.f & 4;
      for (const e of x) {
        const keep = part * (1 - (e[3] || 0) / 100);
        for (const [k, [p, n]] of times(e[1], e[2], armed)) {
          const was = out.get(k) || [0, 0];
          out.set(k, [all ? 1 - (1 - was[0]) * (1 - keep * p) : was[0] + keep * p, was[1] + keep * n]);
        }
      }
      for (const v of out.values()) { v[0] *= some; v[1] *= some; }
      return out;
    }

    // The form handed out `count` times. "Calculate for each" rolls every copy on its own.
    function times(id, count, armed) {
      const one = roll(id, armed);
      if (count === 1) return one;
      const each = R[id] && R[id].f & 2, out = new Map();
      for (const [k, [p, n]] of one) out.set(k, [each ? 1 - Math.pow(1 - p, count) : p, n * count]);
      return out;
    }

    // Which actor records fill one template slot, with their odds.
    function actors(id, slot, depth) {
      const r = R[id];
      if (!r || depth > 12) return [];
      if (r.t === "LVLN") {
        const x = open(r), part = (r.f & 4 ? 1 / x.length : share(r, x)), out = [];
        for (const e of x) for (const a of actors(e[1], slot, depth + 1)) out.push([a[0], a[1] * part]);
        return out;
      }
      const from = r.tf >> slot & 1 && ((r.ta && r.ta[slot]) || r.tpl);
      return from ? actors(from, slot, depth + 1) : [[id, 1]];
    }

    function merged(list) {
      const m = new Map();
      for (const [k, w] of list) m.set(k, (m.get(k) || 0) + w);
      return [...m];
    }

    // Everything handed to an enemy: [kind, form, count, odds of this variant].
    function sources(id) {
      if (R[id].t === "LVLI") return { gear: [[1, [["list", id, 1]]]], death: [] };
      const gear = merged(actors(id, 8, 0)).map(([k, w]) => {
        const r = R[k], out = (r.inv || []).filter(i => i[0] && i[1] > 0).map(i => ["inventory", i[0], i[1]]);
        const o = r.out && R[r.out];
        for (const i of (o && o.x) || []) if (i) out.push(["outfit " + o.e, i, 1]);
        return [w, out, k];
      });
      const death = merged(actors(id, 0, 0)).map(([k, w]) => [w, R[k].die ? [["death item", R[k].die, 1]] : [], k]);
      return { gear, death };
    }

    function drops(id) {
      const s = sources(id), out = new Map();
      for (const half of [s.gear, s.death]) {
        const sum = new Map();
        for (const [w, handed] of half) {
          const miss = new Map();
          for (const [kind, form, count] of handed)
            for (const [k, [p, n]] of times(form, count, kind[0] === "i" || kind[0] === "o")) {
              const v = miss.get(k) || [1, 0];
              miss.set(k, [v[0] * (1 - p), v[1] + n]);
            }
          for (const [k, [m, n]] of miss) {
            const v = sum.get(k) || [0, 0];
            sum.set(k, [v[0] + w * (1 - m), v[1] + w * n]);
          }
        }
        for (const [k, [p, n]] of sum) {
          const v = out.get(k) || [0, 0];
          out.set(k, [1 - (1 - v[0]) * (1 - p), v[1] + n]);
        }
      }
      return out;
    }

    // Every chain of lists that ends in `item`, with the chance of each, best first.
    function trace(id, item) {
      const s = sources(id), found = new Map();
      function down(form, count, chain, p, armed) {
        const r = R[form];
        if (!r || chain.length > 24) return;
        if (form === item) return add(chain, p);
        if (r.t === "WEAP" && armed && r.ammo && roll(r.ammo, false).has(item))
          return down(r.ammo, 1, chain.concat([{ id: form, note: "its ammo" }]), p, false);
        if (r.t !== "LVLI" || !roll(form, armed).has(item) || chain.some(c => c.id === form)) return;
        const x = open(r), part = share(r, x), some = 1 - chanceNone(r), same = new Map();
        for (const e of x) if (e[1] === item || roll(e[1], armed).has(item)) {
          const k = e.slice(1).join();
          const v = same.get(k) || [0, e];
          v[0]++;
          same.set(k, v);
        }
        for (const [n, e] of same.values()) {
          const once = some * part * n * (1 - (e[3] || 0) / 100);
          const q = r.f & 2 && count > 1 ? 1 - Math.pow(1 - Math.min(1, once), count) : Math.min(1, once);
          down(e[1], e[2], chain.concat([{ id: form, hit: n, of: x.length, none: chanceNone(r), all: !!(r.f & 4),
            max: r.max || 0, count, entry: e, by: e[4] }]), p * q, armed);
        }
      }
      function add(chain, p) {
        const k = chain.map(c => c.id || c.from).join(">");
        const v = found.get(k) || { p: 0, chain };
        v.p += p;
        found.set(k, v);
      }
      for (const [half, armed] of [[s.gear, true], [s.death, false]])
        for (const [w, handed] of half) for (const [kind, form, count] of handed)
          down(form, count, [{ from: kind }], w, armed);
      return [...found.values()].sort((a, b) => b.p - a.p);
    }

    return { roll, times, drops, trace, sources, open, chanceNone, actors };
  }

  // Lists changed while the game starts, by RobCo Patcher files and by scripts.
  function applyRuntime(D) {
    const done = [], R = D.records;
    const put = (list, entry, by) => {
      if (!R[list] || !R[entry[1]]) return;
      (R[list].x = R[list].x || []).push([...entry, by]);
      done.push({ list, item: entry[1], by });
    };
    for (const l of D.robco || []) if (l.ok) for (const t of l.lists) for (const a of l.adds)
      put(t, [a[0], a[1], a[2], a[3]], "RobCo Patcher file in " + l.mod);
    for (const q of Object.values(R)) if (q.t === "QUST" && q.qf & 1 && Array.isArray(q.vm)) for (const s of q.vm)
      for (const d of s.props.LeveledListData || []) if (d && d.ListToUpdate && d.FormToAdd)
        put(d.ListToUpdate, [d.Level || 1, d.FormToAdd, d.count || 1, 0], "script on quest " + q.e);
    return done;
  }

  root.Calc = Calc;
  root.applyRuntime = applyRuntime;
  if (typeof module !== "undefined") module.exports = { Calc, applyRuntime };
})(typeof window === "undefined" ? globalThis : window);

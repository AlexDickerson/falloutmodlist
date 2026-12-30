r"""Compares the two halves of each draw that Enemy Awareness makes per fight.
The folders are those of fast hole-up runs, each with trace.tsv and EnemyAwareness.log: results\...\copy-1
python draws.py <copy folder> [<copy folder> ...]
python draws.py --lines <copy folder>                    only whether every fight has its line; shows no results
python draws.py --test <copy folder> [...]               checks the statistics by putting made-up draws on recorded fights"""
import re
# ---- THE LINE, once per fight. Only this has to change. One named group per draw; YES says what counts as "on". ----
LINE = r"trial: keeps off the player (?P<keep>\w+), waits off the wall (?P<wall>\w+), walks straight in (?P<straight>\w+)"
YES = r"(?i)^(true|yes|on|1)$"
# --------------------------------------------------------------------------------------------------------------------
NAMES = {"keep": "3 m rule", "wall": "line-up spots off the wall", "straight": "walking straight in"}
PLAN = """PLAN, fixed before the first fight of 0.9.3 was played:
  main: in together, 1 against 0, for each draw over all fights
  secondary: cover then push; first set-off after the go; "stands still for 1.0 s on the way"; "finds no way"
  one table: walking straight x 3 m rule for "finds no way"
  also: in together with all three on and for the best combination; spots under 3 m with the rule on
  everything else is a lead"""
import contextlib, io, itertools, math, random, statistics as st, sys
from datetime import datetime
from math import comb
from pathlib import Path

import report
import scenarios as sc


def load(folder):
    """The hole-up runs of a copy's folder, with the plugin's log lines on each run's clock as r.ev."""
    folder = Path(folder)
    _, runs = report.read_trace(str(folder / "trace.tsv"))
    with open(folder / "EnemyAwareness.log", encoding="utf-8", errors="replace") as f:
        log = [(datetime.strptime(m[1][:15], "%H:%M:%S.%f").time(), m[2]) for line in f if (m := report.LOG_LINE.match(line.rstrip("\r\n")))]
    out = []
    for r in runs:
        if r.name != "hole-up":
            continue
        times = [(r.time_of(datetime.combine(r.wall.date(), clock)), text) for clock, text in log]
        r.ev = [(t, text) for t, text in times if -0.1 <= t <= r.length]
        r.src, r.k = folder.parent.name, len(out) + 1
        out.append(r)
    return out


def wilson(k, n, z=1.96):
    if not n: return 0., 1.
    p = k / n; d = 1 + z * z / n; c = p + z * z / 2 / n; h = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n); return (c - h) / d, (c + h) / d
def diff(a, n, b, m):
    """on minus off with its 95% range (Newcombe)"""
    p, q = a / n, b / m; (l1, u1), (l2, u2) = wilson(a, n), wilson(b, m)
    return p - q, p - q - math.hypot(p - l1, u2 - q), p - q + math.hypot(u1 - p, q - l2)
def fisher(a, n, b, m):
    T = a + b; p = lambda x: comb(n, x) * comb(m, T - x) / comb(n + m, T); q = p(a)
    return min(1, sum(p(x) for x in range(max(0, T - m), min(n, T) + 1) if p(x) <= q * (1 + 1e-9)))
def mwu(a, b):
    v = sorted([(x, 0) for x in a] + [(x, 1) for x in b]); n, m = len(a), len(b); rk = tie = i = 0
    while i < len(v):
        j = i
        while j < len(v) and v[j][0] == v[i][0]: j += 1
        rk += sum((i + j + 1) / 2 for q in v[i:j] if q[1] == 0); tie += (j - i) ** 3 - (j - i); i = j
    N = n + m; s = n * m / 12 * (N + 1 - tie / N / (N - 1))
    return math.erfc(abs(rk - n * (n + 1) / 2 - n * m / 2) / math.sqrt(s) / math.sqrt(2)) if s else 1.
def shift(a, b):
    """median difference on minus off, and its 95% range by resampling"""
    r = random.Random(1); B = sorted(st.median(r.choices(a, k=len(a))) - st.median(r.choices(b, k=len(b))) for _ in range(2000)); return st.median(a) - st.median(b), B[50], B[1949]
def permute(on, off):
    """share of orders, compared with fights as the unit because the orders of one fight belong together"""
    f = lambda g: sum(k for k, n in g) / max(1, sum(n for k, n in g)); d = abs(f(on) - f(off)); r = random.Random(2); al = on + off; c = 0
    for _ in range(4000): r.shuffle(al); c += abs(f(al[:len(on)]) - f(al[len(on):])) >= d - 1e-12
    return (c + 1) / 4001
def still(r, e, t0, t1):
    w = [q for q in r.rows[e] if t0 - .05 <= q[0] <= t1 + .05]; s = 0
    for a, b in zip(w, w[1:]):
        c = max((q for q in w if q[0] <= b[0] - .45), key=lambda q: q[0], default=w[0]); s += (b[0] - a[0]) if math.dist(c[1:3], b[1:3]) / 70 < .15 else 0
    return s
def player_at(r, t): return min(r.player, key=lambda q: abs(q[0] - t))[1:3]

def judge(runs):
    """What happened in each fight: the first through each doorway, the orders to go in, and when the pairs set off."""
    U = 70.0; DR = {"south": 1, "north": 2}; rows = []
    for r in runs:
        E={f"{(r.first+e)&0xFFF:X}":e for e in r.enemies}; at=lambda e,t:min(r.rows[e],key=lambda q:abs(q[0]-t))
        en=sc.came_in(r); f={DR[n]:next(((t,e) for t,nn,e in en if nn==n),None) for n in sc.DOORWAYS}
        ok=sc.in_together(r)[0]; gos=[t for t,s in r.ev if s.startswith('the squad goes in')]
        o=dict(ok=ok,push=sc.wait_then_push(r)[0],f=f,gos=gos,flags=set(),slow=None,gap=None); rows.append(o)
        # orders and failures
        enter=[];nw=[]
        for t,s in r.ev:
            m=re.match(r"[0-9A-F]{5}([0-9A-F]{3}) ordered to enter doorway (\d) at \((-?\d+), (-?\d+)",s)
            if m: enter.append(dict(t=t,e=E[m[1]],D=int(m[2]),p=(int(m[3]),int(m[4])),nw=[]))
            m=re.match(r"[0-9A-F]{5}([0-9A-F]{3}) (finds no way.*)",s)
            if m:
                e=E[m[1]]; a=[x for x in enter if x['e']==e]; 
                if a: a[-1]['nw'].append(t)
        o['enter']=enter
        if None in f.values(): continue
        slow=max(f,key=lambda d:f[d][0]); q=3-slow; ts,es=f[slow]; tq,eq=f[q]; o['gap']=ts-tq; o['slow']=slow
        g=max((x for x in gos if x<=ts),default=None); gq=max((x for x in gos if x<=tq+.05),default=None); o['g']=g; o['gq']=gq
        o['early']= gq is None 
        base=gq if gq is not None else min([x for x in gos],default=None)
        if o['early']: o['flags'].add('early')
        if base is not None:
            P=[x for x in enter if x['D']==slow and base-.5<=x['t']<=ts]
            if any(z<=ts for x in P for z in x['nw']): o['flags'].add('noway')
            def off(e):
                z=at(e,base); return next((w[0]-base for w in r.rows[e] if w[0]>=base and math.dist(w[1:3],z[1:3])>.5*U),None)
            o['offs']=(off(es),off(eq))
    return rows
def fights(runs, draw):
    out = []
    for r, o in zip(runs, judge(runs)):
        d, note = draw(r); f = dict(draw=d, note=note, src=r.src, k=r.k, gap=o["gap"], ok=o["ok"], push=o["push"], early="early" in o["flags"], offs=None, still=None)
        f["d"] = {D: (sum(bool(x["nw"]) for x in o["enter"] if x["D"] == D), sum(x["D"] == D for x in o["enter"])) for D in (1, 2)}
        f["nw"] = tuple(map(sum, zip(*f["d"].values()))); f["anynw"] = f["nw"][0] > 0
        if o.get("offs") and not o["early"] and None not in o["offs"] and o["g"] == o["gq"]:
            f["offs"] = o["offs"]; f["still"] = (still(r, o["f"][o["slow"]][1], o["gq"], o["f"][o["slow"]][0]), still(r, o["f"][3 - o["slow"]][1], o["gq"], o["f"][3 - o["slow"]][0]))
        g = o["gos"][0] if o["gos"] else None
        near = [math.dist(player_at(r, x["t"]), x["p"]) / 70 for x in o["enter"] if g is not None and abs(x["t"] - g) < 1]; f["closest"] = min(near) if near else None
        go1 = {x["e"] for x in o["enter"] if g is not None and abs(x["t"] - g) < 1}; E = {f"{(r.first + e) & 0xFFF:X}": e for e in r.enemies}
        came = {}
        for t, name, e in sc.came_in(r): came.setdefault(e, t) if g is not None and t >= g else None
        W = {E.get(s[5:8]) for t, s in r.ev if g is not None and "stands still for" in s and E.get(s[5:8]) in go1 and g <= t <= came.get(E.get(s[5:8]), g + 20)}; f["stands"] = (len(W), len(go1))
        f["spots"] = near; f["cover"] = sum("by cover" in s and not re.search(LINE, s) for t, s in r.ev); out.append(f)
    return out
def from_log(r):
    hits = [m for t, s in r.ev if (m := re.search(LINE, s))]
    if not hits: return None, "no line"
    v = [{k: bool(re.search(YES, m[k])) for k in NAMES} for m in hits]
    return v[0], "" if all(x == v[0] for x in v) else "lines differ within the fight"

pc = lambda x: f"{100 * x:.0f}%"
SHARES = [("MAIN in together", "ok"), ("cover, then push", "push"), ("fight with a 'finds no way'", "anynw"), ("(lead) early entry", "early")]
TIMES = [("slower pair's first sets off, s", lambda f: f["offs"] and f["offs"][0]), ("quicker pair's first sets off, s", lambda f: f["offs"] and f["offs"][1]),
         ("(lead) slower one stands, s", lambda f: f["still"] and f["still"][0]), ("(lead) gap between the pairs, s", lambda f: f["gap"])]
def compare(F):
    res = {}; print(PLAN + "\n"); print(f"{len(F)} fights with a draw. All together: in together {sum(f['ok'] for f in F)}, push {sum(f['push'] for f in F)}")
    for k, name in NAMES.items():
        A, B = [f for f in F if f["draw"][k]], [f for f in F if not f["draw"][k]]; print(f"\n=== {name}: on {len(A)}, off {len(B)} fights")
        if not A or not B: print("  only one half was drawn"); continue
        print("  really different? closest first entry spot, median m: on/off", *(round(st.median([f["closest"] for f in g if f["closest"] is not None] or [0]), 2) for g in (A, B)),
              "| fights with a spot under 3 m:", *(f"{sum((f['closest'] or 9) < 2.95 for f in g)}/{len(g)}" for g in (A, B)), "| 'by cover' lines per fight:", *(round(sum(f["cover"] for f in g) / len(g), 1) for g in (A, B)))
        for lab, key in SHARES:
            a, b = sum(f[key] for f in A), sum(f[key] for f in B); d, lo, hi = diff(a, len(A), b, len(B)); p = fisher(a, len(A), b, len(B)); res[k, key] = (d, lo, hi, p)
            print(f"  {lab}: on {a}/{len(A)} = {pc(a / len(A))}, off {b}/{len(B)} = {pc(b / len(B))}; difference {100 * d:+.0f} points ({100 * lo:+.0f} to {100 * hi:+.0f}), p = {p:.3f}")
        on, off = ([f["stands"] for f in g] for g in (A, B)); s = [f"{sum(x for x, n in g)}/{sum(n for x, n in g)} = {pc(sum(x for x, n in g) / max(1, sum(n for x, n in g)))}" for g in (on, off)]
        print(f"  enemies sent in at the first go who stand still for 1.0 s or more on the way: on {s[0]}, off {s[1]}, p = {permute(on, off):.3f}")
        for D, w in ((1, "south"), (2, "north"), (0, "both")):
            on, off = ([f["d"][D] if D else f["nw"] for f in g] for g in (A, B)); s = [f"{sum(x for x, n in g)}/{sum(n for x, n in g)} = {pc(sum(x for x, n in g) / max(1, sum(n for x, n in g)))}" for g in (on, off)]
            print(f"  'finds no way' per order, {w}: on {s[0]}, off {s[1]}, p = {permute(on, off):.3f}")
        for lab, get in TIMES:
            a, b = ([v for f in g if (v := get(f)) is not None] for g in (A, B))
            if min(len(a), len(b)) < 5: continue
            q = lambda v: "{1:.1f} ({0:.1f}-{2:.1f})".format(*st.quantiles(v, n=4)); m, lo, hi = shift(a, b); print(f"  {lab}: on {q(a)}, off {q(b)}; median difference {m:+.1f} ({lo:+.1f} to {hi:+.1f}), p = {mwu(a, b):.3f}")
    print("\n=== walking straight x 3 m rule, 'finds no way'")
    for i, j in itertools.product((True, False), repeat=2):
        g = [f for f in F if f["draw"]["straight"] == i and f["draw"]["keep"] == j]
        if g: a = sum(f["anynw"] for f in g); k, n = (sum(f["nw"][z] for f in g) for z in (0, 1)); lo, hi = wilson(a, len(g)); print(f"  straight {'on' if i else 'off'}, 3 m {'on' if j else 'off'}: fights {a}/{len(g)} = {pc(a / len(g))} ({pc(lo)} to {pc(hi)}), orders {k}/{n} = {pc(k / max(1, n))}")
    if min(sum(f["draw"]["straight"] == i and f["draw"]["keep"] == j for f in F) for i in (0, 1) for j in (0, 1)) > 4:
        c = {(i, j): [f["anynw"] for f in F if f["draw"]["straight"] == i and f["draw"]["keep"] == j] for i in (1, 0) for j in (1, 0)}; P = {i: (sum(v) + 1) / (len(v) + 2) for i, v in c.items()}
        I = sum(z * sum(c[i]) / len(c[i]) for i, z in (((1, 1), 1), ((0, 1), -1), ((1, 0), -1), ((0, 0), 1))); se = math.sqrt(sum(P[i] * (1 - P[i]) / len(c[i]) for i in c)); print(f"  effect on each other: {100 * I:+.0f} points ({100 * (I - 1.96 * se):+.0f} to {100 * (I + 1.96 * se):+.0f})")
    K = [f for f in F if f["draw"]["keep"]]; print("\n=== spots under 3 m at the first go with the 3 m rule on:", sum(x < 2.95 for f in K for x in f["spots"]), "of", sum(len(f["spots"]) for f in K), "spots, in", sum(any(x < 2.95 for x in f["spots"]) for f in K), "of", len(K), "fights (under 2.95 m; the log rounds the place)")
    print("\n=== (lead, except the 3 m x straight table above) do two draws affect each other? (how much one draw's effect changes when the other is on)")
    for x, y in itertools.combinations(NAMES, 2):
        for lab, key in SHARES[:2]:
            c = {(i, j): [f[key] for f in F if f["draw"][x] == i and f["draw"][y] == j] for i in (True, False) for j in (True, False)}
            if min(map(len, c.values())) < 5: print(f"  {NAMES[x]} x {NAMES[y]}: too few fights"); continue
            P = {i: sum(v) / len(v) for i, v in c.items()}; I = P[1, 1] - P[0, 1] - P[1, 0] + P[0, 0]
            se = math.sqrt(sum((sum(v) + 1) / (len(v) + 2) * (1 - (sum(v) + 1) / (len(v) + 2)) / len(v) for v in c.values())); res[x, y, key] = (I, I - 1.96 * se, I + 1.96 * se, math.erfc(abs(I) / se / math.sqrt(2)))
            print(f"  {NAMES[x]} x {NAMES[y]}, {lab}: " + ", ".join(f"{'on' if i else 'off'}/{'on' if j else 'off'} {sum(v)}/{len(v)}" for (i, j), v in c.items()) + f"; {100 * I:+.0f} points ({100 * (I - 1.96 * se):+.0f} to {100 * (I + 1.96 * se):+.0f}), p = {res[x, y, key][3]:.3f}")
    print("\n=== every combination, in together / push / fights (the best of eight looks better than it is)"); 
    for c in itertools.product((True, False), repeat=3):
        g = [f for f in F if tuple(f["draw"][k] for k in NAMES) == c]; print("  " + ", ".join(f"{NAMES[k]} {'on' if v else 'off'}" for k, v in zip(NAMES, c)) + f": {sum(f['ok'] for f in g)} / {sum(f['push'] for f in g)} / {len(g)}" + (" in together {0} ({1} to {2})".format(pc(sum(f["ok"] for f in g) / len(g)), *map(pc, wilson(sum(f["ok"] for f in g), len(g)))) if g else ""))
    n = len(F) / 2; p = sum(f["ok"] for f in F) / len(F); print(f"\nSmallest difference in 'in together' that this many fights would find 8 times in 10: about {100 * 2.8 * math.sqrt(2 * p * (1 - p) / n):.0f} points. With so many comparisons, about 1 in 20 is under p = 0.05 by chance alone.")
    return res
def lines(folder):
    """Usable or not, without a word about how the fights went."""
    runs = load(folder); got = [from_log(r) for r in runs]; inside = sum(any(re.search(LINE, s) for t, s in r.ev) for r in runs)
    total = len(re.findall(LINE, Path(folder, "EnemyAwareness.log").read_text(encoding="utf-8", errors="replace")))
    first = [next((t for t, s in r.ev if re.search(LINE, s)), None) for r in runs]; per = sum(sum(bool(re.search(LINE, s)) for t, s in r.ev) for r in runs)
    order = sum(1 for r in runs if (a := next((t for t, s in r.ev if re.search(LINE, s)), None)) is not None and a <= next((t for t, s in r.ev if s.startswith("the squad covers a room of")), -1) + .05)
    print(f"{len(runs)} hole-ups, {inside} with the line, {order} of them before the first 'covers a room'; lines in the log {total}, inside hole-ups {per}; differing within a fight {sum(bool(n) and n != 'no line' for d, n in got)}; on: " + ", ".join(f"{NAMES[k]} {sum(d[k] for d, n in got if d)}" for k in NAMES))
    sys.exit(0 if inside and inside == order and not any(n and n != "no line" for d, n in got) else 1)
def main(folders):
    runs = [r for f in folders for r in load(f)]; F = fights(runs, from_log); bad = [f for f in F if f["draw"] is None]
    print(len(F), "hole-ups;", len(bad), "without the line (they never got a plan), in neither half:", [(f["src"], f["k"]) for f in bad][:10]); w = [(f["src"], f["k"]) for f in F if f["draw"] and f["note"]]
    if w: print("the line differs within a fight, first one counted:", w)
    F = [f for f in F if f["draw"]]
    if not F: sys.exit("no fight has the line: is LINE right?")
    compare(F)
def test(folders):
    runs = [r for f in folders for r in load(f)]
    rnd = random.Random(5); txt = {}
    for r in runs:      # made-up lines through the real reader
        v = {k: rnd.random() < .5 for k in NAMES}; s = re.sub(r"\(\?P<(\w+)>\\w\+\)", lambda m: str(v[m[1]]).lower(), LINE); r.ev = [q for q in r.ev if not re.search(LINE, q[1])] + [(5., s)]; txt[id(r)] = v
    F = fights(runs, from_log); assert all(f["draw"] == txt[id(r)] for r, f in zip(runs, F)), "reader"
    print(f"reader right; in together {sum(f['ok'] for f in F)}, push {sum(f['push'] for f in F)} of {len(F)}"); low = 0
    for n in range(200):      # draws without any effect: p < 0.05 in at most about 1 of 20
        for f in F: f["draw"] = {k: rnd.random() < .5 for k in NAMES}
        with contextlib.redirect_stdout(io.StringIO()):
            G = [dict(f) for f in F]; a = [f for f in G if f["draw"]["keep"]]; b = [f for f in G if not f["draw"]["keep"]]
            low += fisher(sum(f["ok"] for f in a), len(a), sum(f["ok"] for f in b), len(b)) < .05
    print("no effect built in: found one in", low, "of 200 (expected at most about 10)"); G = [dict(f, ok=(rnd.random() < (.55 if f["draw"]["keep"] else .85) if not f["draw"]["straight"] else rnd.random() < .7)) for f in F * 3]
    for f in G: f["draw"] = {k: rnd.random() < .5 for k in NAMES}; f["ok"] = rnd.random() < ((.5 if f["draw"]["keep"] else .9) if not f["draw"]["straight"] else .7)
    print("\nBUILT IN: 3 m rule costs 40 points, but nothing when walking straight in; the wall does nothing (made-up results, each fight three times)"); r = compare(G)
    assert r["keep", "ok"][3] < .05 and r["keep", "straight", "ok"][3] < .05 and r["wall", "ok"][1] < 0 < r["wall", "ok"][2]; print("\nTEST PASSED")
if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    test(sys.argv[2:]) if sys.argv[1] == "--test" else lines(sys.argv[2]) if sys.argv[1] == "--lines" else main([str(Path(a)) for a in sys.argv[1:]])

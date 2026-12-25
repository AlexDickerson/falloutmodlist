# Squad simulator

Plays the squad's decisions on the killhouse floor plan, thousands of fights in seconds, so a plan that can't work is dropped before it becomes a plugin build. It is not a copy of the game's AI. The game has the last word: every result here has to be checked with `tools/ai-tests`.

- `Squad.h` in `f4se/plugins/enemy-awareness/src`: the decisions. Knows nothing about the simulator or the game, and the plugin uses the same file. Today it holds one plan: cover every doorway of the room the player holds, wait, throw a grenade, go in through all doorways at once.
- `Building.h`: walls, paths, lines of sight and doorways from the floor plan.
- `Sim.cpp`: enemies that follow orders imperfectly, and a player who sits still or shoots back.
- `axioms.tsv`: the numbers the simulator believes, each marked measured (from recorded game runs), decided or guess.
- `world.py`: writes the floor plan from `tools/killhouse`.

```
python3 world.py > /tmp/killhouse.txt
g++ -std=c++23 -O2 -Wall -Wextra Sim.cpp -o /tmp/sim
/tmp/sim /tmp/killhouse.txt axioms.tsv runs=1000 start=1            # the player sits still
/tmp/sim /tmp/killhouse.txt axioms.tsv runs=1000 start=1 player=1   # the player shoots back
/tmp/sim /tmp/killhouse.txt axioms.tsv runs=2 start=1 trace=out/trace.tsv
python3 ../ai-tests/overlay.py --out page.html --sim hole-up=out
```

Any axiom or squad setting can be given as `name=value`. The options are listed at the top of `Sim.cpp`.

## What to trust

- Movement, reaction and noticing times come from recorded runs of Enemy Awareness 0.3.1.
- `obey`, how often an enemy follows an order at once, is a guess and decides the most. Measure it with the first plugin build that gives orders.
- Hit rates and grenade damage are guesses. Don't balance damage with this.
- The stand-in for today's enemies (`brain=0`) walks less than the recorded ones do, about 78 m against 104 m in 100 s.

Tests: `python3 -m pytest test_sim.py` (needs g++ with C++23).

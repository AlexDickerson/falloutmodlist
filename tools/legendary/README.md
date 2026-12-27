# Legendaries

Alex, 2026-12-26: remove the legendary mechanic entirely (star, effects, forced inspect view), bring effects back later by choice.

| File | What it does |
| --- | --- |
| `survey.py`, `people.py` | read-only dumps: legendary parts and what uses them; legendary enemies |
| `build.py` | makes `IronManNoLegendaries.esp`, a light plugin of overrides, from a snapshot of the active plugins |
| `check.py` | rereads it, compares every field with the record it copies, lists what is left in the whole list |
| `places.py` | lists every record that names given guns: lists, containers, people, quests, placed copies |
| `aligned-parts.txt` | parts that made named guns better than their normal version, and what they lose; read by `build.py` |
| `uniques.txt` | named and one-off guns outside the ordinary list, input for `places.py` |
| `plugins.py` | shared: load order, texts from string tables, copying records into another plugin's numbering |

    python -B build.py --snapshot "<Stream Work>\_live-plugins" --data "<game>\Data" --out ready
    python -B check.py --snapshot ... --data ... --plugin ready\IronManNoLegendaries.esp

`--with "path"` uses a newer build of a plugin; `--with "path=Plugin.esp"` adds one that isn't in the list yet, right after Plugin.esp.

**Rebuild** after any change to a gun mod, armor mod, attachment names, armor tiers or enemy stats: the plugin copies the records that win and
loads after all of them, so an old build would undo newer values. `built-from.txt` lists the plugins it copied from.

- Effects (ENCH, MGEF, PERK) are untouched, and parts keep their editor IDs, so scripts and quests that hand out a legendary give a plain item.
- `WHOLE`, `HIDDEN`, `WORKING` and `ROUNDS` in `build.py` hold the exceptions, with reasons.
- Unique guns (Alex, 2026-12-26): near their normal version, or quarantined. Numbers on the gun itself change in WeaponBalance.esp; `aligned-parts.txt`
  does the parts, `CARRIED` in `build.py` takes a quarantined gun from the person who has it.
- Guns held by WeaponBalance.esp and the two gun build plugins lose the inspect keyword there, not here.
- In the game: `tools/game-checks/extra/legendaries.py`.

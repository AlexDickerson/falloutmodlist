# Areas

Prototype: splits the Commonwealth into areas, with a travel map between them, as in the first Fallouts. Areas so far: Sanctuary with Vault 111, Concord, Lexington, Cambridge, Beacon Hill, Salem, Boston Airport, Quincy, and the blocks in front of the gate of Diamond City. Test only.

- **Edges.** There is no wall. Walking over the outline puts the player back inside, facing in, and opens the travel map. That works during a fight too. Someone who starts or teleports outside every area is left alone.
- **Exits.** An area with `exit` lines opens the travel map only there. Elsewhere the outline turns the player back. So far only Beacon Hill, the example for Boston's neighborhoods: three exits, and walls of junk with wrecks in the other gaps.
- **Towers.** `scenery` names an enable parent in a plugin file, and what hangs on it is there only while the player is in the area. Beacon Hill has 24 towers at 385 to 960 meters that way, so the city seems to go on. They are the game's own distant models of its buildings, up to 2.7 times as large. `bLogFrames=1` logs frame times, to see what they cost.
- **Retreat.** Someone who flees starts that fight over. Whoever lives is back at full health where they started, and the dead of that section get up again. A section where everyone is dead stays clear. An interior behind a loading door is one section. Outside, enemies who start within 50 meters of each other are one, and `section` lines in Areas.txt draw larger or smaller ones by hand. An enemy whom the player searched has nothing to give after coming back, and can't be searched again. The state is in the save. `iHoursToRespawnCell` and `iHoursToRespawnCellCleared` are set so high that the game never refills a place by itself, loot included. `bResetFights=0` switches all of it off. Not covered: dead enemies in cells that are no longer loaded when the player leaves, about 150 meters and more away, stay dead.
- **Haze.** Where `Areas.txt` says `haze`, so far only Sanctuary, a low rust-colored band along the outline fades in from 25 meters and is at full strength from 8. `src/Edge.cpp` hangs copies of our own model into the scene, so it needs no ESP and leaves nothing in the save. `tools/areas/edge_haze.py` makes the model and its texture. `bEdgeHaze=0` turns it off.
- **Travel.** Uses the game's own fast travel to a map marker. The plugin then adds the hours the journey takes on foot, with a land `iMapScale` times as large as the map.
- **On the way.** The map stays up while the game loads, and the player's mark moves along the route, as in the first Fallouts. It sets out for 1.5 seconds before the loading starts, then slows down more and more, because nobody knows how long the loading takes, and covers the rest when the player is there. If the player never arrives, the map goes by itself. `bMapWhileLoading=0` shows the game's own loading screen instead.
- **Map picture.** `map.jpg` is the Boston sheet of the Army Map Service's 1:250,000 series, 1948 (NK 19-4), scanned by the USGS: [MA_Boston_353228_1948](https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/HistoricalTopo/PDF/MA/250000/MA_Boston_353228_1948_250000_geo.pdf). It is a work of the US government and in the public domain; the USGS asks to be named as the source. Cut to 71.5 to 70.76 degrees west and 42.15 to 42.5755 north, toned down, labels as printed. The game squeezes the real land, so `areas.js` holds a few places with their real position, and everything else is bent to fit between them. Add a line there if a new area lands in the wrong spot.
- **Look.** The page is the device of Field Inventory. `frame.png`, `scan.png` and `fonts.css` are copies from there, and the styles follow its `panel.css`; change both together.
- **Places.** One interior each, shown on the travel map and reached only from there, for scenes that don't fit into an area. Every door that leads out of it opens the travel map. The plugin moves the player there the way the console's `coc` does. The first is a stand-in, Custom House Tower, which has one door and nobody in it.
- **Gates.** A closed door named in `Areas.txt` opens when the player comes near, such as the big gate of Diamond City. The save keeps it open, so it happens once unless something else closes it.
- **Distance.** Buildings beyond the loaded cells come from ready-made blocks of 4 x 4 cells or more. Blocks outside the area are hidden, so other places don't show how close they are. The land stays. Distant trees are in the same blocks, in shapes with transparency. `bKeepTrees` keeps those shapes, and with them masts and fences. This part needs no plugin file (ESP) and changes nothing in the world.

Areas are in `F4SE/Plugins/Areas.txt`, settings in `Areas.ini` next to it. The edges work only in the Commonwealth itself; the city inside its wall is a world of its own.

Where the land leaves a side open, cover closes it. That is a collapsed highway with wrecked vehicles along the north of Lexington, and the walls and towers of Beacon Hill, in a plugin file of its own, `AreasCover.esp`, so it can be swapped. `tools/areas/cover.py` lays out the highway. `beacon-hill-cover.txt` comes from a script in the private repo, because it reads the game's navmesh. `cover.pas` builds the plugin in xEdit and `check_cover.py` compares it with both layouts. It changes no navmesh or precombined mesh, so people may walk against the walls in Beacon Hill.

`tools/game-checks/extra/areas.py` tests it in the game. `tools/areas/sightlines.py` works out what the land hides from inside an outline.

## Not there yet

- Companions may not follow into a place.
- Doors: an interior with a second exit outside the area lets the player out.
- Enemies and companions ignore the edges, and shots cross them.
- Encounters on the way, and small places on the map.
- The Pip-Boy's own fast travel still works.

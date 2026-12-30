// Run with node tests/rig.test.js from the Rig plugin folder.
const assert = require("node:assert/strict");
const nodes = {}, events = {};
global.window = {};
global.document = {
  documentElement: { style: { setProperty() {} } },
  querySelector(s) { return nodes[s] ??= { style: {}, scrollIntoView() {} }; },
  addEventListener(name, fn) { events[name] = fn; }
};
require("../data/Rig/PrismaUI_F4/views/Rig/rig.js");

window.showRig(JSON.stringify({
  color: [1, 2, 3], rig: { name: "Rig", extra: 0 }, added: 0,
  guns: [], aid: [], pouches: [], stimpaks: { most: 1, carried: 1 },
  grenades: { most: 2, carried: 2, pouches: 1, limit: true }
}));
function click(cell) {
  events.click({ target: { closest: () => ({ dataset: { cell } }) } });
}
const grenade = nodes["#rig"].innerHTML.match(/class="cell grenade" data-cell="([^"]+)"/);
assert.match(nodes["#rig"].innerHTML, /class="cell grenade[^>]+><div class="flap">1 added</);
click(grenade[1]);
assert.match(nodes["#pick"].innerHTML, /<h2>Grenade pouches<\/h2>/);
for (const invalid of ["NaN", "1.5", "-1", "3"]) click(invalid);
assert.match(nodes["#rig"].innerHTML, /class="cell grenade sel" data-cell="2"/);
click("1");
assert.match(nodes["#pick"].innerHTML, /<h2>Stimpak pouch<\/h2>/);

// A choice of ammo for each magazine pouch.
const sent = [];
window.gamePouch = (text) => sent.push(text);
const state = {
  color: [1, 2, 3], rig: { name: "Rig", extra: 0, magazines: 2, aid: 0 }, added: 0, ammoHere: true, limit: true, slots: true,
  guns: [{ slot: 0, name: "G36", capacity: 30, ammo: "5.56", rounds: 90, spares: 2, types: [{ id: 0, name: "5.56", count: 90 }, { id: 77, name: "5.56 AP", count: 60 }] },
    { slot: 2, name: "Hi-Power", capacity: 13, ammo: "9mm", rounds: 50, spares: 1, types: [] }],
  aid: [], pouches: [1, 1], loads: [77, 5], packing: [0, 2], stimpaks: { most: 1, carried: 1 }, grenades: { most: 2, carried: 2, pouches: 0, limit: true }
};
window.showRig(JSON.stringify(state));
click("3");
assert.match(nodes["#rig"].innerHTML, /<b>Primary 1<\/b>5\.56 AP</);
assert.match(nodes["#rig"].innerHTML, /<b>Primary 1<\/b>being filled</);
const rows = nodes["#pick"].innerHTML.match(/class="opt[^"]*"/g);
assert.equal(rows.length, 5);  // two kinds of ammo, the empty primary, the sidearm and nothing
assert.match(rows[1], /cur/);
events.click({ target: { closest: () => ({ dataset: { opt: "0" } }) } });
events.click({ target: { closest: () => ({ dataset: { opt: "3" } }) } });
assert.deepEqual(sent, ["0 1 0", "0 3 0"]);
state.ammoHere = false;
window.showRig(JSON.stringify(state));
assert.match(nodes["#pick"].innerHTML, /class="opt off"[^>]*><span>Primary 1: 5\.56</);
assert.match(nodes["#pick"].innerHTML, /only be changed at a settlement/);

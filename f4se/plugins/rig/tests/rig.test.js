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

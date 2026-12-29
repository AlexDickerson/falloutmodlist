// What each enemy type can carry: node chances.js <enemy-drops folder> <records.json> <types.json> <out.json>
const fs = require("fs"), path = require("path");
const [home, records, types, out] = process.argv.slice(2);
const { Calc, applyRuntime } = require(path.resolve(home, "site/calc.js"));
const D = JSON.parse(fs.readFileSync(records, "utf8"));
applyRuntime(D);
const calc = Calc(D.records, { gates: false }), got = {};
for (const id of JSON.parse(fs.readFileSync(types, "utf8")))
  got[id] = [...calc.drops(id)].filter(d => d[1][0] >= 0.0005).map(d => [d[0], Math.round(d[1][0] * 1e4) / 1e4]);
fs.writeFileSync(out, JSON.stringify(got));

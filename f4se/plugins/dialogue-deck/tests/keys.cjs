// Run with node tests/keys.cjs from dialogue-deck. No game or packages.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const page = fs.readFileSync(__dirname + '/../data/DialogueDeck/PrismaUI_F4/views/DialogueDeck/index.html', 'utf8');
const actions = [];
const elements = {};
const document = {
    getElementById(id) { return elements[id] ||= {}; },
    querySelector() { return {}; },
    addEventListener(type, fn) { this['on' + type] = fn; }
};
const context = vm.createContext({document, deckAction: text => actions.push(text)});
vm.runInContext(page.split('<script>')[1].split('</script>')[0] + '\nnode={session:1};', context);
function key(type, keyCode, repeat = false, key = '') {
    let stopped = false;
    document[type]({keyCode, key, repeat, preventDefault() { stopped = true; }});
    return stopped;
}
assert(key('onkeydown', 32));
assert(key('onkeydown', 32, true));
assert(key('onkeyup', 32));
assert(key('onkeydown', 27));
assert(key('onkeydown', 27, true));
assert(!key('onkeydown', 35, false, 'End'));
assert.deepEqual(actions, ['1:skip', '1:escape']);

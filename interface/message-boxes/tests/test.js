// Runs both screens in a browser, with a stand-in for the game, and takes pictures.
// node tests/test.js <folder with the harness files> <folder of the npm package @ruffle-rs/ruffle>
const { chromium } = require('playwright'), http = require('http'), fs = require('fs'), path = require('path'), assert = require('assert');
const [made, ruffle] = process.argv.slice(2);
const TYPES = { '.js': 'text/javascript', '.wasm': 'application/wasm', '.swf': 'application/x-shockwave-flash' };
const page = name => `<!DOCTYPE html><body style="margin:0;background:linear-gradient(#7ab,#a87)"><script>window.got = []; window.answered = i => got.push(i); window.ready = () => window.isReady = 1;
window.RufflePlayer = { config: { autoplay: 'on', unmuteOverlay: 'hidden', splashScreen: false, allowScriptAccess: true, publicPath: '/', wmode: 'transparent' } }</script><script src="/ruffle.js"></script>
<script>addEventListener('load', () => { const p = RufflePlayer.newest().createPlayer(); p.style.width = '1280px'; p.style.height = '720px'; document.body.append(p); p.load({ url: '/${name}.swf', allowScriptAccess: true, wmode: 'transparent' }); window.p = p })</script>`;
const server = http.createServer((q, r) => {
	const n = q.url.split('?')[0].slice(1);
	if (/^\w+$/.test(n)) { r.setHeader('content-type', 'text/html'); return r.end(page(n)); }
	const f = [made, ruffle].map(d => path.join(d, n)).find(f => fs.existsSync(f));
	if (!f) { r.statusCode = 404; return r.end(); }
	r.setHeader('content-type', TYPES[path.extname(f)] || ''); r.end(fs.readFileSync(f));
}).listen(0);

async function open(browser, name) {
	const p = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
	const errors = [];
	p.on('console', m => { if (/error|panic/i.test(m.text())) errors.push(m.text().slice(0, 300)); });
	await p.goto(`http://localhost:${server.address().port}/${name}`);
	await p.waitForFunction('window.isReady', null, { timeout: 20000 });
	await p.mouse.click(5, 5);
	const call = async (f, ...a) => { const r = await p.evaluate(([f, a]) => (window.p.ruffle ? window.p.ruffle() : window.p).callExternalInterface ? (window.p.ruffle ? window.p.ruffle() : window.p).callExternalInterface(f, ...a) : window.p[f](...a), [f, a]); await p.waitForTimeout(200); return r; };
	const tap = async (k, n = 1) => { for (let i = 0; i < n; i++) { await p.keyboard.press(k, { delay: 40 }); await p.waitForTimeout(50); } };
	return { p, call, tap, errors, got: () => p.evaluate('got.splice(0)'), shot: n => p.screenshot({ path: path.join(made, n + '.png') }) };
}

async function boxes(browser) {
	const { p, call, tap, got, shot, errors } = await open(browser, 'BoxHarness');
	const later = () => p.waitForTimeout(700);		// a key pressed right after opening doesn't count
	const ask = async (...a) => { await call('queue', a); await later(); }, many = ['Do Nothing', 'Unidentified Sample 11317', '', 'Hydrochloric Acid', 'Unidentified Sample 3111', 'Lithium Hydride', 'Unidentified Sample 413', 'Gallium', 'Unidentified Sample 611', 'Gold', 'Tungsten', 'Unidentified Sample 49', 'Cobalt'];
	await ask({ body: "The vendor doesn't have enough caps. Accept the trade anyway?", buttons: ['Yes', 'No'] });
	await shot('two'); assert.equal(await call('cut'), false, 'inside what the game shows'); await tap('ArrowDown'); await tap('Enter'); assert.deepEqual(await got(), [1], 'second answer by key');
	await ask({ body: 'Chemical reagent required for fabrication. What would you like to place?', buttons: many });
	await tap('ArrowDown', 4); await shot('many'); await tap('ArrowDown', 9); await shot('many-last'); await tap('e'); assert.deepEqual(await got(), [12], 'last answer, past an empty one');
	await ask({ body: '1', buttons: ['a', 'b'] }, { body: '2', buttons: ['c', 'd'] }, { body: '3', buttons: [] });
	await tap('ArrowDown'); await tap('Enter'); await later(); await tap('Enter'); await later(); await shot('ok'); await tap('Enter'); assert.deepEqual(await got(), [1, 0, 0], 'three queued boxes');
	await p.keyboard.down('e'); await call('queue', [{ body: 'held', buttons: ['a', 'b'] }]); await p.keyboard.down('e'); await later(); await p.keyboard.down('e'); await p.keyboard.up('e'); await p.waitForTimeout(100); assert.deepEqual(await got(), [], 'a held key'); await tap('e'); assert.deepEqual(await got(), [0]);
	await ask({ body: 'keys', buttons: ['$OK', '$CANCEL', '$Yes', '$NO'] }); await shot('keys'); await tap('Enter'); await got(); await later();
	await ask({ body: 'mouse', buttons: ['a', 'b', 'c'] }); await p.waitForTimeout(300); await p.mouse.move(600, 360); await p.mouse.move(600, 369); await p.waitForTimeout(100); await shot('mouse'); await p.mouse.click(600, 369); await p.waitForTimeout(150); assert.deepEqual(await got(), [1], 'a click');
	await ask({ body: 'the pointer lies on an answer', buttons: ['a', 'b', 'c'] }); await p.waitForTimeout(300); await tap('Enter'); assert.deepEqual(await got(), [0], 'a pointer at rest selects nothing');
	await ask({ body: 'moved', buttons: ['a', 'b', 'c'] }); await p.waitForTimeout(300); await p.mouse.move(600, 366); await p.mouse.move(601, 367); await p.waitForTimeout(100); await tap('Enter'); assert.deepEqual(await got(), [1], 'a moved one does');
	const long = Array(5).fill('Cages let you capture a variety of creatures and enemies. They have a chance to catch something while you sleep or when you are away from your settlement.\r\n').join('\r\n');
	await ask({ body: long, buttons: ['OK'] }); await shot('long'); await tap('Enter'); assert.deepEqual(await got(), [0]);
	await ask({ body: long + long + long, buttons: ['Yes', 'No', 'Later'] }); await tap('ArrowDown', 6); await shot('longer'); assert.equal(await call('cut'), false); await tap('Enter'); assert.deepEqual(await got(), [2], 'scrolling a text keeps the last answer');
	await ask({ body: 'A <b>bold</b> &amp; é “text”', buttons: ['An answer that is far too long for one line of the box and so has to be set in smaller letters to fit into it at all'] }); await shot('shrink'); await tap('Enter'); await got();
	await ask({ body: 'Broken', buttons: ['a', 'b'], broken: true }); await shot('plain'); await tap('ArrowDown'); await tap('Enter'); assert.deepEqual(await got(), [1], 'the plain box after an error');
	assert.deepEqual(errors.filter(e => !/test/.test(e)), []);
	console.log('message boxes: passed');
}

async function rest(browser) {
	const { p, call, tap, got, shot, errors } = await open(browser, 'RestHarness'), hours = () => call('hours');
	const later = () => p.waitForTimeout(700);
	await call('open', true, '10.23.287    9:05PM', 8); await shot('sleep-8'); await tap('ArrowRight'); assert.equal(await hours(), 9); await shot('sleep'); assert.equal(await call('cut'), false, 'inside what the game shows');
	await tap('ArrowDown'); assert.equal(await hours(), 15, 'noon'); await tap('ArrowUp', 5); assert.equal(await hours(), 3, 'midnight'); await tap('ArrowLeft', 5); assert.equal(await hours(), 1);
	await call('trigger', 'RTrigger'); assert.equal(await hours(), 6); await tap('ArrowRight', 30); assert.equal(await hours(), 24); await shot('sleep-24');
	await call('open', false, '10.23.287    12:21AM', 4); await shot('wait-midnight'); await tap('ArrowUp', 9); assert.equal(await hours(), 4, 'nothing in the list is earlier');
	await call('open', false, '10.23.287    2:21PM', 5); await call('wait', '10.23.287    2:21PM'); await shot('waiting'); assert.equal(await call('cut'), false); await tap('ArrowRight'); assert.equal(await hours(), 4, 'keys do nothing while waiting');
	await call('open', false, 'no time', 8); await shot('no-time'); await tap('ArrowUp'); assert.equal(await hours(), 9); await later();
	await tap('e'); await tap('Enter'); assert.deepEqual(await got(), ['accept 9', 'accept 9'], 'E and Enter');
	await p.keyboard.down('e'); await call('open', true, '10.23.287    9:05PM', 8); await p.keyboard.down('e'); await later(); await p.keyboard.down('e'); await p.keyboard.up('e'); await p.waitForTimeout(100); assert.deepEqual(await got(), [], 'a held key');
	await call('open', false, 'no time', 8); await later();
	await tap('Tab'); await tap('Escape'); assert.deepEqual(await got(), ['cancel', 'cancel'], 'Tab and Escape');
	assert.deepEqual(errors, []);
	console.log('sleep and wait: passed');
}

(async () => {
	const browser = await chromium.launch(), results = await Promise.allSettled([boxes(browser), rest(browser)]);
	await browser.close(); server.close();
	for (const r of results) if (r.reason) { console.log('FAILED', r.reason.message); process.exitCode = 1; }
})();

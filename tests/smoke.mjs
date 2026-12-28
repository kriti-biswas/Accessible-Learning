// Smoke test: drives app.js in jsdom against the loopback server, with an in-memory Cache Storage.
import { JSDOM } from 'jsdom';
import fs from 'node:fs';
import assert from 'node:assert/strict';

const APP = process.argv[2];
const ORIGIN = 'http://127.0.0.1:8765/';
const PACK = 'class1-english-my-bicycle-hi'; // a published chapter; expected text and answers come from its pack.json
const PJ = JSON.parse(fs.readFileSync(`${APP}/packs/${PACK}/pack.json`, 'utf8'));
const N = PJ.quiz.length, SECS = PJ.sections.length;
const RIGHT = PJ.quiz.map((q) => q.answer);
const WRONG = RIGHT.map((a) => (a + 1) % 4);
const pct = (k) => String(Math.round((100 * k) / N));
const html = fs.readFileSync(`${APP}/index.html`, 'utf8').replace(/<script[^>]*><\/script>/, '');
const appJs = fs.readFileSync(`${APP}/app.js`, 'utf8');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const stores = new Map(); // shared Cache Storage across "page loads"
const key = (r) => { const u = new URL(typeof r === 'string' ? r : r.url ?? String(r)); return u.href; };
const cachesMock = {
  async open(n) {
    if (!stores.has(n)) stores.set(n, new Map());
    const m = stores.get(n);
    return { async put(r, res) { m.set(key(r), { body: Buffer.from(await res.arrayBuffer()), type: res.headers.get('content-type') }); } };
  },
  async delete(n) { return stores.delete(n); },
  async match(r) {
    for (const m of stores.values()) { const e = m.get(key(r)); if (e) return new Response(e.body, { headers: { 'content-type': e.type || '' } }); }
    return undefined;
  },
};

let storage = {};
function page(url, { online = true } = {}) {
  const dom = new JSDOM(html, { url, runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, v);
  w.caches = cachesMock;
  w.fetch = async (u) => { if (!online) throw new TypeError('offline'); return fetch(String(u)); };
  Object.defineProperty(w.navigator, 'onLine', { get: () => online });
  w.confirm = () => true; w.alert = () => {}; w.scrollTo = () => {};
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.Response = Response;
  w.eval(appJs);
  const persist = () => { storage = {}; for (let i = 0; i < w.localStorage.length; i++) { const k = w.localStorage.key(i); storage[k] = w.localStorage.getItem(k); } };
  return { w, d: w.document, persist };
}
const until = async (fn, msg) => { for (let i = 0; i < 100; i++) { if (fn()) return; await sleep(30); } throw new Error(`timeout: ${msg}`); };

// 1. QR link → download → chapter view
let { w, d, persist } = page(`${ORIGIN}?pack=${PACK}`);
await until(() => d.querySelectorAll('article.section').length === SECS, 'chapter rendered');
assert.equal(w.location.search, '', 'query dropped');
assert.equal(w.location.hash, `#/pack/${PACK}`);
assert.equal(d.querySelector('h1').textContent, PJ.titles?.[PJ.defaultLevel] ?? PJ.title);
assert.equal(d.querySelector('article.section').getAttribute('lang'), 'hi-IN');
assert.ok(d.querySelector('article.section').textContent.includes(PJ.sections[0].text.simple.split('\n')[0]), 'default level = simple');
assert.ok(stores.get(`pack-${PACK}`).size >= 1, 'pack cached');
console.log('ok 1  QR link downloads pack and shows simple Hindi');

// 2. switch to English level
const en = d.querySelector('input[name=level][value=english]');
en.checked = true; en.dispatchEvent(new w.Event('change'));
assert.equal(d.querySelector('article.section').getAttribute('lang'), 'en-IN');
assert.ok(d.querySelector('article.section h2').textContent.includes(PJ.sections[0].heading.english), 'English heading');
console.log('ok 2  level switch → English with lang=en-IN');

// 3. pre-test (with English level) — 2 correct
w.location.hash = `#/quiz/${PACK}`;
await until(() => d.querySelector('form.quiz'), 'quiz rendered');
assert.equal(d.querySelector('input[name=mode]:checked').value, 'pre');
d.getElementById('learner').value = 's07';
const answerQuiz = (picks) => picks.forEach((p, i) => { d.querySelector(`input[name="q${i}"][value="${p}"]`).checked = true; });
// submit with nothing answered → error
d.querySelector('form.quiz').dispatchEvent(new w.Event('submit', { cancelable: true }));
assert.ok(d.querySelector('.error'), 'unanswered → error');
answerQuiz([...RIGHT.slice(0, 2), ...WRONG.slice(2)]); // q1,q2 right; others wrong
d.querySelector('form.quiz').dispatchEvent(new w.Event('submit', { cancelable: true }));
assert.ok(d.querySelector('.result').textContent.includes(`${N} में से 2`));
assert.equal(d.querySelectorAll('fieldset.q.bad').length, N - 2);
let attempts = JSON.parse(w.localStorage.getItem('saral.attempts.v1'));
assert.equal(attempts.length, 1);
assert.deepEqual([attempts[0].mode, attempts[0].learner, attempts[0].level, attempts[0].score], ['pre', 'S07', 'english', 2]);
console.log(`ok 3  pre-test scored 2/${N}, stored with learner S07 + level english`);
persist();

// 4. go offline, new page load: pack still opens from cache; post-test all right
({ w, d, persist } = page(`${ORIGIN}#/pack/${PACK}`, { online: false }));
await until(() => d.querySelectorAll('article.section').length === SECS, 'offline chapter rendered');
assert.equal(d.getElementById('net').textContent, 'ऑफ़लाइन');
const simple = d.querySelector('input[name=level][value=simple]');
simple.checked = true; simple.dispatchEvent(new w.Event('change'));
w.location.hash = `#/quiz/${PACK}`;
await until(() => d.querySelector('form.quiz'), 'offline quiz');
assert.equal(d.querySelector('input[name=mode]:checked').value, 'post', 'defaults to post after a pre');
assert.equal(d.getElementById('learner').value, 'S07', 'learner code remembered');
answerQuiz(RIGHT);
d.querySelector('form.quiz').dispatchEvent(new w.Event('submit', { cancelable: true }));
assert.ok(d.querySelector('.result').textContent.includes(`${N} में से ${N}`));
console.log(`ok 4  offline reload: chapter + quiz work, post-test ${N}/${N}`);

// 5. results: pre 2/N, post 100, gain = 1.00
w.location.hash = '#/results';
await until(() => d.querySelector('table'), 'results table');
const cells = [...d.querySelectorAll('tbody td')].map((td) => td.textContent);
assert.deepEqual(cells.slice(1), ['S07', pct(2), '100', '1.00', '—']);
{ // a learner with only practice tests still gets a row (practice is shown, not counted in the gain)
  const all = JSON.parse(w.localStorage.getItem('saral.attempts.v1'));
  w.localStorage.setItem('saral.attempts.v1', JSON.stringify([...all, { ...all[0], learner: 'P01', mode: 'practice', score: 3, total: N, at: new Date().toISOString() }]));
  w.location.hash = '#/'; await sleep(50); w.location.hash = '#/results';
  await until(() => [...d.querySelectorAll('tbody td')].some((td) => td.textContent === 'P01'), 'practice-only learner listed');
  const row = [...d.querySelectorAll('tbody tr')].find((tr) => tr.textContent.includes('P01'));
  assert.deepEqual([...row.children].slice(1).map((td) => td.textContent), ['P01', '—', '—', '—', pct(3)]);
}
console.log(`ok 5  results table: pre ${pct(2)} → post 100, normalized gain 1.00`);

// 6. unknown pack while offline → friendly error, no crash
w.location.hash = '#/pack/not-there';
await until(() => d.querySelector('.error'), 'offline missing pack error');
assert.match(d.querySelector('.error').textContent, /फ़ोन में नहीं है/);
// path-traversal-ish ids never route to a pack
w.location.hash = '#/pack/..%2F..%2Fetc';
await until(() => d.querySelector('h1')?.textContent === 'मेरे अध्याय', 'bad id → library');
console.log('ok 6  missing pack offline → message; bad id → library');

// 7. English UI
const ui = d.getElementById('set-ui'); ui.value = 'en'; ui.dispatchEvent(new w.Event('change'));
await until(() => d.querySelector('h1')?.textContent === 'My chapters', 'english ui');
assert.equal(d.documentElement.lang, 'en');
console.log('ok 7  UI language switch to English');
// 8. one QR code for several chapters: ?packs=a,b → both downloaded, then the chapter list with a message;
//    a chapter already up to date is not downloaded again; bad ids are ignored
{
  storage = {};
  const A = 'class1-english-my-bicycle-hi', B = 'class7-science-nutrition-in-plants-hi';
  const got = [];
  ({ w, d, persist } = page(`${ORIGIN}?packs=${A},${B},../etc,${A}`));
  const realFetch = w.fetch; w.fetch = async (u) => { got.push(String(u)); return realFetch(u); };
  await until(() => d.querySelector('[role=status].card'), 'all chapters saved');
  assert.equal(w.location.search, '', 'query dropped');
  const lib = JSON.parse(w.localStorage.getItem('saral.library.v1'));
  assert.ok(lib[A] && lib[B] && Object.keys(lib).length === 2, 'both chapters saved, bad id ignored');
  assert.match(d.querySelector('[role=status].card').textContent, /2 अध्याय/);
  assert.equal(d.querySelector('.cards').querySelectorAll('li').length, 2, 'both listed'); // (first list = saved chapters)
  persist();
  ({ w, d, persist } = page(`${ORIGIN}?packs=${A},${B}`));
  const got2 = []; const rf2 = w.fetch; w.fetch = async (u) => { got2.push(String(u)); return rf2(u); };
  await until(() => d.querySelector('[role=status].card'), 'second scan');
  assert.ok(!got2.some((u) => u.includes('/pack.json')), 'up-to-date chapters not downloaded again');
}
console.log('ok 8  one QR code downloads several chapters; up-to-date ones skipped');
console.log('ALL PASSED');

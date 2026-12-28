// Voice-answer test: drives app.js in jsdom with a scripted fake microphone (SpeechRecognition)
// and a fake voice (speechSynthesis). Run with the loopback server up, like smoke.mjs:
//   python3 -m http.server 8765 --bind 127.0.0.1 &   (project root)
//   cd tests && node voice.mjs ..
import { JSDOM } from 'jsdom';
import fs from 'node:fs';
import assert from 'node:assert/strict';

const APP = process.argv[2];
const ORIGIN = 'http://127.0.0.1:8765/';
const html = fs.readFileSync(`${APP}/index.html`, 'utf8').replace(/<script[^>]*><\/script>/, '');
const appJs = fs.readFileSync(`${APP}/app.js`, 'utf8');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (fn, msg, n = 300) => { for (let i = 0; i < n; i++) { if (fn()) return; await sleep(30); } throw new Error(`timeout: ${msg}`); };

const stores = new Map();
const FAKE = new Map();
// A small test pack made from a published chapter: its first 4 sections and 5 questions, options rotated so the
// answers are [0, 1, 2, 2, 0]; no figures and a Hindi-only test (tests 16-18 and 24 cover those with a real chapter).
// Served through FAKE below.
const PACK = 'test-voice-hi';
const SAMPLE = (() => {
  const src = JSON.parse(fs.readFileSync(`${APP}/packs/class1-english-my-bicycle-hi/pack.json`, 'utf8'));
  const plain = ({ image, imageAlt, tr, ...rest }) => rest;
  const rotate = (opts, d) => opts.map((_, j) => opts[(j - d + opts.length) % opts.length]);
  const quiz = src.quiz.slice(0, 5).map((q, i) => {
    const d = [0, 1, 2, 2, 0][i] - q.answer;
    return { ...plain(q), options: rotate(q.options, d), answer: [0, 1, 2, 2, 0][i] };
  });
  return { ...src, id: PACK, version: 1, sections: src.sections.slice(0, 4).map(plain), quiz,
    glossary: src.glossary.map(plain), files: [] };
})();
FAKE.set(`${ORIGIN}packs/${PACK}/pack.json`, SAMPLE);
const key = (r) => new URL(typeof r === 'string' ? r : r.url ?? String(r)).href;
const cachesMock = {
  async open(n) { if (!stores.has(n)) stores.set(n, new Map()); const m = stores.get(n);
    return { async put(r, res) { m.set(key(r), { body: Buffer.from(await res.arrayBuffer()), type: res.headers.get('content-type') }); } }; },
  async delete(n) { return stores.delete(n); },
  async match(r) { for (const m of stores.values()) { const e = m.get(key(r)); if (e) return new Response(e.body, { headers: { 'content-type': e.type || '' } }); } return undefined; },
};

function page(url, { availability = 'available', storage = {}, sr = true, online = true, vosk: withVosk = false, android = false, worklet = false } = {}) {
  const spoken = [];
  const langs = [];
  const heard = []; // script of what the "student" says; strings, or {error}
  const recs = [];
  const dropped = [];
  globalThis.__lastDropped = dropped;
  const dom = new JSDOM(html, { url, runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, v);
  w.caches = cachesMock;
  if (android) Object.defineProperty(w.navigator, 'userAgent', { configurable: true, get: () => 'Mozilla/5.0 (Linux; Android 14; Pixel 7) Chrome/131.0 Mobile' });
  w.fetch = async (u) => { // FAKE[url] = JSON body served instead of the file (packs made up by a test)
    const fu = new URL(String(u), url); fu.search = '';
    const f = FAKE.get(fu.href);
    return f ? new Response(JSON.stringify(f), { headers: { 'content-type': 'application/json' } }) : fetch(String(u));
  };
  w.online = online; // a test can flip this to bring the phone back online
  Object.defineProperty(w.navigator, 'onLine', { configurable: true, get: () => w.online });
  w.confirm = () => true; w.alert = () => {}; w.scrollTo = () => {};
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.Response = Response;
  w.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  w.speechSynthesis = {
    getVoices: () => [{ lang: 'hi-IN', localService: true, name: 'hi' }, { lang: 'en-IN', localService: true, name: 'en' }],
    speak(u) { // w.dropNext = n: the n-th utterance from now silently never starts (macOS stall)
      if (w.dropNext > 0 && --w.dropNext === 0) { dropped.push(u.text); w.droppedAt = Date.now(); return; }
      spoken.push(u.text); langs.push(u.lang); w.spokeAt = [...(w.spokeAt || []), Date.now()]; w.vols = [...(w.vols || []), u.volume ?? 1]; setTimeout(() => { u.onstart?.(); u.onend?.(); }, 0);
    },
    cancel() {}, addEventListener() {},
  };
  if (sr) {
    w.SpeechRecognition = class {
      static async available() { return availability; }
      static async install() { return false; }
      start() {
        recs.push({ lang: this.lang, processLocally: this.processLocally });
        const next = heard.shift();
        setTimeout(() => {
          if (next === undefined || next.error) this.onerror?.({ error: next?.error || 'no-speech' });
          else this.onresult?.({ results: [[{ transcript: next }]] });
          this.onend?.();
        }, 0);
      }
      abort() {}
    };
  }
  const vosk = { models: [], grammars: [], listens: 0 };
  if (withVosk) { // offline voice pack: fake Vosk library, microphone and audio graph
    w.WebAssembly = {}; w.Worker = class {}; w.indexedDB = { deleteDatabase() { vosk.deleted = true; } };
    w.navigator.mediaDevices = { getUserMedia: async (c) => (vosk.constraints = c, { getTracks: () => [{ stop() { vosk.micOff = [...(vosk.micOff || []), Date.now()]; } }] }) };
    w.hum = []; // every looping buffer source (the wake hum): {startedAt, closedAt}
    w.AudioContext = class {
      constructor() { this.sampleRate = 48000; this.destination = {}; this.state = 'running';
        if (worklet) this.audioWorklet = { addModule: async (u) => { vosk.workletUrl = u; } }; }
      resume() {} close() { this.state = 'closed'; if (this.humRec) this.humRec.closedAt = Date.now(); }
      createBuffer(ch, n) { const d = new Float32Array(n); return { getChannelData: () => d, peak: () => Math.max(...d.map(Math.abs)) }; }
      createBufferSource() { const ctx = this; return { connect() {}, start() { if (this.loop) { ctx.humRec = { startedAt: Date.now(), peak: this.buffer.peak() }; w.hum.push(ctx.humRec); } } }; }
      createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
      createScriptProcessor() { const n = { connect() { setTimeout(() => n.onaudioprocess?.({ inputBuffer: {} }), 0); }, disconnect() {} }; return n; }
    };
    if (worklet) w.AudioWorkletNode = class {
      constructor(ac, name) { vosk.tapName = name; this.port = { onmessage: null, postMessage(m) { vosk.tapMsgs = [...(vosk.tapMsgs || []), m]; } }; }
      connect() { setTimeout(() => this.port.onmessage?.({ data: new Float32Array(4096) }), 0); } disconnect() {}
    };
    w.Vosk = { async createModel(u) {
      vosk.models.push(u);
      return { terminate() { vosk.terminated = true; }, KaldiRecognizer: class {
        constructor(rate, grammar) { this.ev = {}; vosk.grammars.push(grammar); vosk.rate = rate; }
        on(e, f) { this.ev[e] = f; }
        acceptWaveformFloat(data, rate) { vosk.via = `float ${data.length} @ ${rate}`; this.acceptWaveform(); }
        acceptWaveform() {
          if (this.fed) return; this.fed = true; vosk.listens++;
          const next = heard.shift();
          if (next === undefined || next.error) return; // silence
          setTimeout(() => { this.ev.partialresult?.({ result: { partial: next } }); this.ev.result?.({ result: { text: next } }); }, 0);
        }
        retrieveFinalResult() {} remove() {}
      } };
    } };
  }
  w.eval(appJs);
  return { w, d: w.document, spoken, heard, recs, langs, vosk };
}
const saidAny = (spoken, re) => spoken.some((s) => re.test(s));
let p;

// 1. whole test by voice: numbers, option words, "again", a wrong choice corrected, silence, skip, then submit
p = page(`${ORIGIN}?pack=${PACK}`);
await until(() => p.d.querySelectorAll('article.section').length === 4, 'chapter');
p.w.location.hash = `#/quiz/${PACK}`;
await until(() => p.d.querySelector('.voice-box button'), 'voice button');
p.heard.push(
  'पहला', 'हाँ',                                  // q1 → option 1 (index 0), confirmed
  'दोबारा', 'विकल्प दो', 'हां जी',                  // q2 → re-read, then option 2
  'तीन', 'नहीं', 'तीन', 'yes',                      // q3 → "no" then again → option 3
  { error: 'no-speech' }, 'चौथा', 'हाँ',             // q4 → silence once, then option 4 (wrong)
  'अगला',                                          // q5 → skipped
);
p.d.querySelector('.voice-box button').click();
await until(() => saidAny(p.spoken, /इन प्रश्नों के उत्तर बाकी हैं: 5/), 'missing q5 announced', 900);
const checked = (i) => p.d.querySelector(`input[name="q${i}"]:checked`)?.value;
assert.deepEqual([0, 1, 2, 3, 4].map(checked), ['0', '1', '2', '3', undefined]);
assert.ok(saidAny(p.spoken, /प्रश्न 1\./) && saidAny(p.spoken, /आपने पहला विकल्प चुना/), 'reads question + confirms');
assert.equal(p.spoken.filter((s) => /प्रश्न 2\./.test(s)).length, 2, '"दोबारा" re-reads the question');
assert.ok(saidAny(p.spoken, /फिर से बोलिए/), 'no → asks again; silence → asks again');
assert.ok(saidAny(p.spoken, /यह प्रश्न छोड़ दिया/), 'skip');
assert.ok(p.recs.every((r) => r.lang === 'hi-IN' && r.processLocally === true), 'on-device recognition in the quiz language');
assert.equal(p.d.querySelector('.result'), null, 'not submitted while a question is open');
console.log('ok 1  voice test: numbers, again, correction, silence, skip');

// 2. answer the skipped question with its own mic button, by saying the option's words
await until(() => p.d.getElementById('player').hidden, 'voice run finished');
const q5 = p.d.querySelectorAll('fieldset.q')[4];
const q5opt = q5.querySelectorAll('label.opt span')[0].textContent;
p.heard.push(q5opt, 'हाँ');
q5.querySelector('button.voice').click();
await until(() => checked(4) === '0', 'q5 answered by option words');
assert.equal(p.spoken.filter((s) => /प्रश्न 5\./.test(s)).length, 1, 'per-question 🎤 does not re-read the question');
console.log('ok 2  single-question mic button, option said in words');

// 3. submit by voice, hear score; attempt stored as input=voice
await until(() => p.d.getElementById('player').hidden, 'q5 run finished');
p.heard.push('हाँ');
p.d.querySelector('.voice-box button').click();
await until(() => p.d.querySelector('.result'), 'submitted by voice');
assert.match(p.d.querySelector('.result').textContent, /5 में से 4/);
await until(() => saidAny(p.spoken, /प्रश्न 4 गलत/), 'reads out wrong answer');
assert.ok(saidAny(p.spoken, /5 में से 4 उत्तर सही/), 'speaks score');
const att = JSON.parse(p.w.localStorage.getItem('saral.attempts.v1'));
assert.equal(att.at(-1).input, 'voice');
assert.equal(att.at(-1).answers, '01230');
console.log('ok 3  voice submit → score + wrong answer read out; CSV input=voice');
const storage = { 'saral.attempts.v1': p.w.localStorage.getItem('saral.attempts.v1') };

// 4. "stop" ends voice mode; touch-changed answer is no longer counted as voice
p = page(`${ORIGIN}#/quiz/${PACK}`, { storage });
await until(() => p.d.querySelector('.voice-box button'), 'quiz 2');
p.heard.push('दो', 'हाँ', 'रुको');
p.d.querySelector('.voice-box button').click();
await until(() => saidAny(p.spoken, /बोलकर जवाब देना बंद किया/), 'stop');
assert.equal(checked(0), '1');
assert.equal(checked(1), undefined);
console.log('ok 4  "रुको" stops voice answering');

// 5. no on-device recognition and online not allowed → spoken explanation, microphone never opened
p = page(`${ORIGIN}#/quiz/${PACK}`, { availability: 'unavailable', storage });
await until(() => p.d.querySelector('.voice-box button'), 'quiz 3');
p.d.querySelector('.voice-box button').click();
await until(() => saidAny(p.spoken, /बिना इंटरनेट आवाज़ पहचान उपलब्ध नहीं/), 'blocked message');
assert.equal(p.recs.length, 0, 'no recognition without consent');
console.log('ok 5  offline recognition missing + online not allowed → explains, no mic');

// 6. teacher allows online recognition → it is used (processLocally not set)
p = page(`${ORIGIN}#/quiz/${PACK}`, { availability: 'unavailable',
  storage: { ...storage, 'saral.settings.v1': JSON.stringify({ voiceOnline: true }) } });
await until(() => p.d.querySelector('.voice-box button'), 'quiz 4');
p.heard.push('रुको');
p.d.querySelector('.voice-box button').click();
await until(() => p.recs.length === 1, 'online recognition used');
assert.notEqual(p.recs[0].processLocally, true);
console.log('ok 6  online recognition only after the teacher setting');

// 7. browser without speech recognition → no voice buttons
p = page(`${ORIGIN}#/quiz/${PACK}`, { sr: false, storage });
await until(() => p.d.querySelector('form.quiz'), 'quiz 5');
assert.equal(p.d.querySelector('.voice-box, button.voice'), null);
console.log('ok 7  no SpeechRecognition → no voice buttons');
// 8. 🔊 reads the question and every option in order, then listens ~5 s; silence → spoken reminder (not shown)
p = page(`${ORIGIN}#/quiz/${PACK}`, { storage });
await until(() => p.d.querySelector('form.quiz'), 'quiz 6');
const box = p.d.querySelectorAll('fieldset.q')[0];
const opts = [...box.querySelectorAll('label.opt span')].map((x) => x.textContent);
box.querySelector('button.small').click();
await until(() => saidAny(p.spoken, /कोई उत्तर नहीं सुनाई दिया/), 'reminder after silence');
const joined = p.spoken.join(' ');
let at = -1;
for (const [j, o] of opts.entries()) {
  const k = joined.indexOf(`${['पहला', 'दूसरा', 'तीसरा', 'चौथा'][j]} विकल्प,`, at + 1);
  assert.ok(k > at, `option ${j + 1} label read in order`);
  assert.ok(joined.indexOf(o, k) > k, `option ${j + 1} text read`);
  at = k;
}
assert.ok(p.spoken.every((s) => s.length <= 90), 'utterances kept short');
assert.ok(!p.spoken.some((s) => s.includes(':')), 'no colons read aloud');
assert.ok(joined.indexOf('कहकर विकल्प बोलिए') > at, 'asks for the answer after the options');
assert.ok(joined.includes('"दोबारा" बोलें तो प्रश्न फिर सुनेंगे') && !joined.includes('प्रश्न फिर सुनना हो तो'),
  'right after the rules, the "say again" hint is not repeated');
assert.equal(p.recs.length, 1, 'listened once, by itself');
const onPage = p.d.body.textContent.replace(p.d.getElementById('live').textContent, ''); // #live: screen readers only
assert.ok(!/कहकर विकल्प बोलिए|कोई उत्तर नहीं सुनाई/.test(onPage), 'prompts are spoken, not shown');
assert.equal(box.querySelector('input:checked'), null);
console.log('ok 8  🔊 reads all options, listens by itself, reminds on silence');

// 9. 🔊 then the student answers within the wait → confirmed and saved
p.heard.push('तीसरा', 'हाँ');
p.d.querySelectorAll('fieldset.q')[1].querySelector('button.small').click();
await until(() => p.d.querySelector('input[name="q1"]:checked')?.value === '2', 'answered after 🔊');
console.log('ok 9  🔊 then spoken answer → saved');

// 10. English UI, Hindi quiz: read-out and prompts stay in one voice (hi-IN)
p = page(`${ORIGIN}#/quiz/${PACK}`, { storage: { ...storage, 'saral.settings.v1': JSON.stringify({ ui: 'en' }) } });
await until(() => p.d.querySelector('form.quiz'), 'quiz 7');
p.d.querySelectorAll('fieldset.q')[0].querySelector('button.small').click();
await until(() => saidAny(p.spoken, /कोई उत्तर नहीं सुनाई दिया/), 'reminder (en ui)');
assert.ok(p.langs.length > 4 && p.langs.every((l) => l === 'hi-IN'), `one voice: ${[...new Set(p.langs)]}`);
console.log('ok 10 English UI + Hindi quiz → one voice');

// 11. no speech recognition: 🔊 just asks to choose, no microphone
p = page(`${ORIGIN}#/quiz/${PACK}`, { sr: false, storage });
await until(() => p.d.querySelector('form.quiz'), 'quiz 8');
p.d.querySelectorAll('fieldset.q')[0].querySelector('button.small').click();
await until(() => saidAny(p.spoken, /अब अपना उत्तर चुनिए/), 'choose prompt');
console.log('ok 11 no recognition → 🔊 asks to choose');

// 12. "चार" → "नहीं" (e.g. an echo) → "हाँ" → asked to confirm again → "हाँ" → saved; tip shown at the very top
p = page(`${ORIGIN}#/quiz/${PACK}`, { storage });
await until(() => p.d.querySelector('form.quiz'), 'quiz 9');
assert.ok(p.d.querySelector('form.quiz').firstElementChild.classList.contains('voice-tip'), 'number-only tip is first');
p.heard.push('चार', 'नहीं', 'हाँ', 'हाँ', 'रुको');
p.d.querySelectorAll('fieldset.q')[1].querySelector('button.voice').click();
await until(() => checked(1) === '3', 'q2 saved after re-confirm');
assert.equal(p.spoken.filter((s) => /आपने चौथा विकल्प चुना/.test(s)).length, 2, 'asked to confirm twice');
await until(() => saidAny(p.spoken, /बोलकर जवाब देना बंद किया/), 'stopped on the next question', 600);
assert.ok(saidAny(p.spoken, /प्रश्न 3\./), 'after saving, the next question is read automatically');
console.log('ok 12 "नहीं" then "हाँ" → re-confirms the last choice; next question follows');
await until(() => p.d.getElementById('player').hidden, 'q2 run finished');
p.heard.push('तीन', 'तीन', 'रुको');
p.d.querySelectorAll('fieldset.q')[2].querySelector('button.voice').click();
await until(() => checked(2) === '2', 'q3 confirmed by repeating the number');
assert.ok(saidAny(p.spoken, /फिर से "नंबर तीन" बोलिए/), 'confirmation asks to repeat the number');
console.log('ok 13 confirm by saying the number again');

// 14. an utterance that never starts is re-queued once, so the question text is not lost
await until(() => p.d.getElementById('player').hidden, 'q3 run finished');
p.spoken.length = 0;
p.w.dropNext = 1;
p.d.querySelectorAll('fieldset.q')[3].querySelector('button.small').click();
await until(() => p.spoken.length >= 5, 'question + options read after retry', 400);
assert.equal(p.spoken[0], globalThis.__lastDropped[0], 'dropped part spoken again');
{ const gap = p.w.spokeAt[p.w.spokeAt.length - p.spoken.length] - p.w.droppedAt;
  assert.ok(gap >= 650 && gap < 1000, `on-device voice: retried in under a second (${gap} ms)`); }
console.log('ok 14 stalled utterance is retried, not skipped');

// 15. a misheard "दोबरा" still repeats the question
await until(() => p.d.getElementById('player').hidden, 'q4 read finished', 600);
p.spoken.length = 0;
p.heard.push('दोबरा', 'रुको');
p.d.querySelectorAll('fieldset.q')[4].querySelector('button.voice').click();
await until(() => saidAny(p.spoken, /बोलकर जवाब देना बंद किया/), 'stopped after repeat');
assert.ok(saidAny(p.spoken, /प्रश्न 5\./), 'question re-read after "दोबरा"');
assert.ok(!saidAny(p.spoken, /समझ नहीं आया/), 'not treated as not understood');
console.log('ok 15 misheard "दोबरा" repeats the question');

// 20. numbers as phone recognisers often write them: "do" (romanised), "ऑप्शन तीन", "no 2"; heard text shown for testers
await until(() => p.d.getElementById('player').hidden, 'q5 run finished', 600);
p = page(`${ORIGIN}#/quiz/${PACK}`, { storage });
await until(() => p.d.querySelector('form.quiz'), 'quiz 20');
p.heard.push('do', 'ऑप्शन दो', 'रुको');
p.d.querySelectorAll('fieldset.q')[3].querySelector('button.voice').click();
await until(() => checked(3) === '1', '"do" understood as option 2, confirmed by "ऑप्शन दो"');
assert.ok(saidAny(p.spoken, /आपने दूसरा विकल्प चुना/), 'confirms option 2');
assert.equal(p.d.getElementById('player-heard').getAttribute('aria-hidden'), 'true', 'heard text hidden from screen readers');
await until(() => p.d.getElementById('player').hidden, 'q4 run finished', 600);
p.heard.push('no 3', 'तीन', 'रुको');
p.d.querySelectorAll('fieldset.q')[4].querySelector('button.voice').click();
await until(() => checked(4) === '2', '"no 3" is option 3, not "no"');
console.log('ok 20 loosely written numbers: "do", "ऑप्शन दो", "no 3"');

// 21. no internet, no browser on-device API: the phone's own recogniser is tried (audio can't leave the phone);
//     back online without the teacher setting → stops with the consent message, mic not opened again
p = page(`${ORIGIN}#/quiz/${PACK}`, { availability: 'unavailable', storage, online: false });
await until(() => p.d.querySelector('form.quiz'), 'quiz 21');
p.heard.push('नंबर दो', 'नंबर दो');
p.d.querySelectorAll('fieldset.q')[1].querySelector('button.voice').click();
await until(() => checked(1) === '1', 'answered offline with the default recogniser');
assert.ok(p.recs.length >= 2 && p.recs.every((r) => r.processLocally !== true), 'default recogniser used offline');
p.w.online = true; // internet back, no teacher consent: the next listen must not happen
const before = p.recs.length;
await until(() => saidAny(p.spoken, /बिना इंटरनेट आवाज़ पहचान उपलब्ध नहीं/), 'consent message once back online', 600);
assert.equal(p.recs.length, before, 'mic not opened online without consent');
console.log('ok 21 offline: phone recogniser tried; back online → consent rule again');

// 22. offline voice pack installed: used even with no browser speech recognition and no internet; nothing else listens
p = page(`${ORIGIN}#/quiz/${PACK}`, { sr: false, vosk: true, online: false,
  storage: { ...storage, 'saral.vosk.v1': JSON.stringify({ hi: 'voice/vosk-model-small-hi-0.22.tar.gz' }) } });
await until(() => p.d.querySelector('form.quiz button.voice'), 'voice buttons shown with only the offline pack');
p.heard.push('[unk]', 'नंबर दो', 'नंबर दो');
p.d.querySelectorAll('fieldset.q')[1].querySelector('button.voice').click();
await until(() => checked(1) === '1', 'answered with the offline pack', 600);
assert.ok(p.vosk.models.length === 1 && p.vosk.models[0].endsWith('/voice/vosk-model-small-hi-0.22.tar.gz'), 'model loaded once from the site');
assert.ok(JSON.parse(p.vosk.grammars[0]).includes('नंबर दो') && JSON.parse(p.vosk.grammars[0]).includes('[unk]'), 'listens only for answer words');
assert.equal(p.vosk.rate, 48000, 'recogniser told the real sample rate');
assert.equal(p.recs.length, 0, 'browser recognition not used');
{ // no fixed wait after the mic (it didn't help on the phone; Android gets a warm-up instead, test 22b)
  const off = p.vosk.micOff[0], next = p.w.spokeAt.find((x) => x >= off);
  assert.ok(next - off < 800, `reply comes soon after the mic closes (${next - off} ms)`);
}
console.log('ok 22 offline voice pack: answers with no internet and no browser recognition');

// 22b. Android: the phone's speaker output sleeps when idle and eats the first word, so an inaudible hum wakes it
// before the reply, and it is off while the mic is open
p = page(`${ORIGIN}#/quiz/${PACK}`, { sr: false, vosk: true, online: false, android: true, worklet: true,
  storage: { ...storage, 'saral.vosk.v1': JSON.stringify({ hi: 'voice/vosk-model-small-hi-0.22.tar.gz' }) } });
await until(() => p.d.querySelector('form.quiz button.voice'), 'voice buttons (Android)');
p.heard.push('नंबर दो', 'हाँ');
p.d.querySelectorAll('fieldset.q')[1].querySelector('button.voice').click();
await until(() => checked(1) === '1' && saidAny(p.spoken, /आपने दूसरा विकल्प चुना/), 'answered on Android', 800);
{
  const hum = p.w.hum, off = p.vosk.micOff[0];
  const reply = p.w.spokeAt.find((x) => x >= off);
  const h = hum.find((x) => x.startedAt >= off);
  assert.ok(h, 'hum started again after the mic closed');
  assert.ok(h.peak > 0 && h.peak < 0.001, `hum is inaudible but not zero (${h.peak})`);
  assert.ok(reply - h.startedAt >= 450, `reply waits for the output to wake (${reply - h.startedAt} ms)`);
  assert.ok(hum.filter((x) => x.startedAt < off).every((x) => x.closedAt && x.closedAt <= off), 'hum off while the mic is open');
  assert.equal(p.vosk.constraints.audio.echoCancellation, false, 'no echo cancellation (it puts Android in call audio mode)');
  const k = p.w.spokeAt.findIndex((x) => x >= off);
  assert.ok(p.w.vols[k] <= 0.05 && p.w.vols[k + 1] === 1, `near-silent warm-up, then the reply at full volume (${p.w.vols.slice(k, k + 2)})`);
  assert.ok(p.w.vols.filter((v) => v < 1).length <= p.vosk.micOff.length, 'at most one warm-up per mic use');
  assert.ok(p.vosk.workletUrl.endsWith('/voice/mic-worklet.js') && p.vosk.tapName === 'mic-tap', 'mic audio through the AudioWorklet');
  assert.equal(p.vosk.via, 'float 4096 @ 48000', 'worklet blocks go to the recogniser as float samples');
  assert.ok(p.vosk.tapMsgs?.includes('stop'), 'worklet told to stop when the mic closes');
}
console.log('ok 22b Android: audio output woken before the reply, hum off while listening, mic via AudioWorklet');

// 23. Settings: download the offline pack (vosk.js cached for offline, model loaded), then remove it
p = page(`${ORIGIN}#/`, { vosk: true });
const vbtn = () => p.d.querySelector('.offline-voice button');
await until(() => vbtn(), 'offline voice setting shown');
assert.match(vbtn().textContent, /42 MB/);
vbtn().click();
await until(() => /तैयार/.test(p.d.querySelector('.offline-voice').textContent), 'installed', 600);
assert.ok(JSON.parse(p.w.localStorage.getItem('saral.vosk.v1')).hi, 'remembered as installed');
assert.ok(['vosk.js', 'vosk-worker.js'].every((f) => stores.get('voice-v1')?.has(`${ORIGIN}voice/${f}`)), 'library and worker cached for offline use');
vbtn().click();
await until(() => !p.w.localStorage.getItem('saral.vosk.v1')?.includes('hi'), 'removed');
assert.ok(p.vosk.terminated && p.vosk.deleted && !stores.has('voice-v1'), 'model freed, stored copy and cache deleted');
console.log('ok 23 offline voice pack: download in Settings, then remove');

// 16. a question with a textbook figure: image shown with alt text, and 🔊 reads the description after the question
{
  const FIG = 'class7-science-life-processes-in-plants-hi';
  const packJson = JSON.parse(fs.readFileSync(`${APP}/packs/${FIG}/pack.json`, 'utf8'));
  const qi = packJson.quiz.findIndex((q) => q.image);
  const fq = packJson.quiz[qi];
  p = page(`${ORIGIN}?pack=${FIG}`);
  await until(() => p.d.querySelectorAll('article.section').length > 0, 'figure pack downloaded', 600);
  assert.ok(stores.get(`pack-${FIG}`)?.has(`${ORIGIN}packs/${FIG}/${fq.image}`), 'figure cached for offline use');
  p.w.location.hash = `#/quiz/${FIG}`;
  await until(() => p.d.querySelector('form.quiz'), 'figure quiz');
  const box = p.d.querySelectorAll('fieldset.q')[qi];
  const img = box.querySelector('img.q-img');
  assert.ok(img && img.getAttribute('alt') === fq.imageAlt, 'figure shown with its alt text');
  p.spoken.length = 0;
  box.querySelector('button.small').click();
  await until(() => p.spoken.length >= 3, 'figure question read');
  const qAt = p.spoken.findIndex((s) => fq.question.startsWith(s.slice(0, 20)));
  const altAt = p.spoken.findIndex((s) => fq.imageAlt.startsWith(s.slice(0, 20)));
  assert.ok(qAt >= 0 && altAt > qAt, 'description read after the question');
  console.log('ok 16 figure shown, cached and described aloud');

  // 17. switching the app language to English switches everything: the test (no separate switch, answers kept),
  //     the voice language, the chapter's reading level and the chapter list on the first page
  await until(() => p.d.getElementById('player').hidden, 'figure read-out finished', 600);
  p.d.querySelectorAll('fieldset.q')[0].querySelector('input[value="2"]').click();
  assert.ok(!p.d.querySelector('input[name="qversion"]'), 'no separate question-language switch');
  const setUi = (v) => { const ui = p.d.getElementById('set-ui'); ui.value = v; ui.dispatchEvent(new p.w.Event('change')); };
  setUi('en');
  await until(() => p.d.querySelector('fieldset.q legend').textContent.includes(packJson.quiz[0].tr.english.question.slice(0, 20)), 'English questions');
  assert.equal(p.d.querySelector('fieldset.q').getAttribute('lang'), 'en-IN');
  assert.equal(p.d.querySelector('input[name="q0"]:checked')?.value, '2', 'answer kept after switching');
  assert.match(p.d.querySelector('form.quiz').textContent, /English — AI translation/, 'English test marked as AI translation');
  assert.equal(p.d.querySelectorAll('fieldset.q')[qi].querySelector('img.q-img').getAttribute('alt'), fq.tr.english.imageAlt, 'English picture description');
  p.heard.push('stop');
  p.d.querySelectorAll('fieldset.q')[1].querySelector('button.voice').click();
  await until(() => p.recs.length > 0 && p.recs.at(-1).lang === 'en-IN', 'recognition in English');
  await until(() => p.d.getElementById('player').hidden, 'voice stopped', 600);
  { // a chapter saved by an older app build has no titles per language: they are read from the saved pack
    const lib = JSON.parse(p.w.localStorage.getItem('saral.library.v1'));
    for (const k of ['titles', 'subjects', 'levels']) delete lib[FIG][k];
    p.w.localStorage.setItem('saral.library.v1', JSON.stringify(lib));
  }
  p.w.location.hash = '#/';
  await until(() => [...p.d.querySelectorAll('.cards h3')].some((x) => x.textContent === packJson.titles.english), 'English chapter name in the list');
  assert.ok(p.d.querySelector('.cards p.meta').textContent.startsWith('Science'), 'English subject in the list');
  p.w.location.hash = `#/pack/${FIG}`;
  await until(() => p.d.querySelector('input[name="level"]:checked')?.value === 'english', 'chapter in English');
  await until(() => p.d.querySelector('dl.glossary dt')?.textContent === packJson.glossary[0].tr.english.term, 'glossary in English');
  assert.equal(p.d.querySelector('dl.glossary').getAttribute('lang'), 'en-IN');
  assert.equal(p.d.querySelector('details.card summary').textContent, 'Difficult words', 'glossary heading in English');
  setUi('hi');
  await until(() => p.d.querySelector('input[name="level"]:checked')?.value !== 'english', 'chapter back in Hindi');
  p.w.location.hash = '#/';
  await until(() => [...p.d.querySelectorAll('.cards h3')].some((x) => x.textContent === packJson.titles.original), 'Hindi chapter name again');
  p.w.location.hash = `#/quiz/${FIG}`;
  await until(() => p.d.querySelector('fieldset.q')?.getAttribute('lang') === 'hi-IN', 'Hindi test again');
  console.log('ok 17 app language switches test, voice, chapter level, glossary and chapter list');


  // 18. chapter sections show their figure, and 🔊 reads its description after the heading
  p.heard.length = 0;
  p.w.location.hash = `#/pack/${FIG}`;
  await until(() => p.d.querySelectorAll('article.section').length > 0, 'chapter page');
  const si = packJson.sections.findIndex((s) => s.image);
  const art = p.d.querySelectorAll('article.section')[si];
  const simg = art.querySelector('img.q-img');
  const lvl = p.d.querySelector('input[name="level"]:checked').value;
  assert.ok(simg && simg.getAttribute('alt') === packJson.sections[si].imageAlt[lvl], 'section figure shown with the description for the reading level');
  assert.ok(stores.get(`pack-${FIG}`)?.has(`${ORIGIN}packs/${FIG}/${packJson.sections[si].image}`), 'section figure cached for offline use');
  assert.ok(p.d.querySelector('.page-top a[href^="#/quiz/"]'), 'Take the test button at the top of the chapter');
  const lvlSrc = packJson.levels.find((l) => l.id === lvl).source;
  assert.ok(lvlSrc && p.d.querySelector('.level-note').textContent.length > 10, 'level says where its text comes from');
  assert.ok([...p.d.querySelectorAll('input[name="level"]')].every((r) => /textbook|पाठ्यपुस्तक|AI/.test(r.nextElementSibling.textContent)),
    'every level label says textbook, translation or simplified');
  p.spoken.length = 0;
  art.querySelector('button.small').click();
  const altStart = packJson.sections[si].imageAlt[lvl].slice(0, 15);
  await until(() => p.spoken.join(' ').includes(altStart), 'section picture described', 600);
  assert.ok(p.spoken.join(' ').indexOf(altStart) > 0, 'description read after the heading');
  p.d.querySelector('input[name="level"][value="english"]').click();
  await until(() => p.d.querySelector('h1').textContent === packJson.titles.english, 'English title');
  assert.equal(p.d.querySelector('p.meta').textContent, 'Science · Class 7', 'subject and class in English');
  p.d.querySelector('input[name="level"][value="original"]').click();
  await until(() => p.d.querySelector('h1').textContent === packJson.titles.original, 'Hindi title again');
  assert.equal(p.d.querySelector('p.meta').textContent, 'विज्ञान · कक्षा 7');
  console.log('ok 18 chapter figure shown, cached and described; buttons at the top; header follows the level');
}

// 19. formulas: shown as MathML (rebuilt from an allowlist, so a <script> or onclick in a pack is dropped),
//     labelled and read aloud with their words, and spoken answers matched against those words
{
  const F = 'test-formula-hi';
  const base = SAMPLE;
  const ohm = '<math><mi>V</mi><mo>=</mo><mi>I</mi><mi>R</mi><script>globalThis.pwned=1</script></math>';
  const evil = '<math><mi onclick="globalThis.pwned=1" href="javascript:1">P</mi><mo>=</mo><mi>V</mi><mi>I</mi></math>';
  const fp = { ...base, id: F, title: 'सूत्र', formulas: {
    ohm: { mathml: '<math><mi>V</mi><mo>=</mo><mi>I</mi><mo>&#x2062;</mo><mi>R</mi></math>',
      speech: { english: 'V equals I times R', original: 'वी बराबर आई गुणा आर', simple: 'वोल्टेज बराबर करंट गुणा प्रतिरोध' } },
    bad: { mathml: ohm, speech: { original: 'बुरा सूत्र' } },
    power: { mathml: evil, speech: { original: 'पी बराबर वी आई' } },
  } };
  fp.sections = base.sections.map((x, i) => (i ? x : { ...x, text: { ...x.text, simple: 'ओम का नियम {{f:ohm}} है। {{f:bad}} {{f:power}}' } }));
  fp.quiz = base.quiz.map((q, i) => (i ? q : { ...q, question: 'धारा (current) और प्रतिरोध (R) का कौन सा सूत्र ओम का नियम है?',
    options: ['{{f:ohm}}', '{{f:power}}', 'कोई नहीं', 'दोनों'], answer: 0 }));
  FAKE.set(`${ORIGIN}packs/${F}/pack.json`, fp);
  p = page(`${ORIGIN}?pack=${F}`);
  await until(() => p.d.querySelectorAll('article.section').length === 4, 'formula pack');
  p.d.querySelector('input[name="level"][value="simple"]').click();
  await until(() => p.d.querySelector('article.section math'), 'formula drawn');
  const art = p.d.querySelector('article.section');
  const maths = art.querySelectorAll('math');
  assert.equal(maths[0].namespaceURI, 'http://www.w3.org/1998/Math/MathML', 'real MathML element');
  assert.equal(maths[0].getAttribute('aria-label'), 'वोल्टेज बराबर करंट गुणा प्रतिरोध', 'labelled with the words for the level');
  assert.ok(!art.querySelector('script') && maths.length === 2 && art.textContent.includes('बुरा सूत्र'),
    'MathML with a <script> is not drawn; its words are shown instead');
  const pm = maths[1].querySelector('mi');
  assert.ok(pm && !pm.hasAttribute('onclick') && !pm.hasAttribute('href'), 'event and link attributes dropped');
  assert.ok(!art.textContent.includes('{{f:'), 'no placeholder left on screen');
  p.spoken.length = 0;
  art.querySelector('button.small').click();
  await until(() => p.spoken.join(' ').includes('वोल्टेज बराबर करंट'), 'formula read aloud');
  assert.ok(!p.spoken.join(' ').includes('{{'), 'placeholders never spoken');
  await until(() => p.d.getElementById('player').hidden, 'read-out finished', 600);

  p.w.location.hash = `#/quiz/${F}`;
  await until(() => p.d.querySelector('form.quiz'), 'formula quiz');
  const q0 = p.d.querySelector('fieldset.q');
  assert.ok(q0.querySelector('label.opt math'), 'option drawn as MathML');
  assert.equal(q0.querySelector('label.opt math').getAttribute('aria-label'), 'वी बराबर आई गुणा आर', 'quiz uses the textbook-Hindi words');
  p.spoken.length = 0;
  p.heard.push('पी बराबर वी आई', 'दो', 'stop'); // says the second option's words, then confirms by number
  q0.querySelector('button.voice').click();
  await until(() => p.d.querySelector('input[name="q0"]:checked'), 'answer by the formula words', 600);
  assert.equal(p.d.querySelector('input[name="q0"]:checked').value, '1', 'formula option matched by its words');
  assert.ok(saidAny(p.spoken, /पी बराबर वी आई/) && !saidAny(p.spoken, /\{\{/), 'formula option read as words');
  await until(() => p.d.getElementById('player').hidden, 'voice finished', 600);
  p.spoken.length = 0;
  q0.querySelector('button.small').click(); // 🔊 reads the question
  await until(() => p.spoken.join(' ').includes('चौथा विकल्प'), 'question read', 600);
  const qSaid = p.spoken.join(' ');
  assert.ok(qSaid.includes('धारा, अंग्रेज़ी में current,') && qSaid.includes('प्रतिरोध, चिह्न R,') && !qSaid.includes('(current)'),
    'bracketed English name said as "अंग्रेज़ी में", symbol as "चिह्न"');
  assert.ok(q0.querySelector('legend').textContent.includes('धारा (current)'), 'brackets kept on screen');
  assert.equal(p.w.pwned, undefined, 'nothing from the pack ran');
  console.log('ok 19 formulas drawn as safe MathML, labelled, read and answered by their words');

  // 24. English test with the Indian English offline pack: used with no browser recognition; English answer words
  const FIG = 'class7-science-life-processes-in-plants-hi';
  p = page(`${ORIGIN}?pack=${FIG}`, { sr: false, vosk: true, storage: {
    'saral.settings.v1': JSON.stringify({ ui: 'en' }), 'saral.vosk.v1': JSON.stringify({ en: 'voice/vosk-model-small-en-in-0.4.tar.gz' }) } });
  await until(() => p.d.querySelectorAll('article.section').length > 0, 'figure pack (English UI)', 600);
  p.w.location.hash = `#/quiz/${FIG}`;
  await until(() => p.d.querySelector('form.quiz button.voice'), 'English voice buttons with only the English pack');
  p.heard.push('number two', 'yes');
  p.d.querySelectorAll('fieldset.q')[1].querySelector('button.voice').click();
  await until(() => p.d.querySelector('input[name="q1"]:checked')?.value === '1', 'English answer with the offline pack', 600);
  assert.ok(p.vosk.models[0].endsWith('/voice/vosk-model-small-en-in-0.4.tar.gz'), 'English model used');
  assert.ok(JSON.parse(p.vosk.grammars[0]).includes('number two'), 'English answer words');
  assert.ok(saidAny(p.spoken, /You chose option two/), 'English confirmation');
  const boxes = [...p.d.querySelectorAll('.offline-voice')].map((b) => b.dataset.lang);
  assert.deepEqual(boxes, ['hi', 'en'], 'Settings offers both packs');
  assert.match(p.d.querySelector('.offline-voice[data-lang="en"]').textContent, /Ready/);
  assert.match(p.d.querySelector('.offline-voice[data-lang="hi"] button').textContent, /42 MB/);
  console.log('ok 24 English offline pack: English test answered, both packs in Settings');
}

console.log('ALL PASSED');
process.exit(0);

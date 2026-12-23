// Unit symbols after numbers are spoken as unit names (forListening in app.js). Run: node units.mjs ..
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const src = fs.readFileSync(path.join(process.argv[2] || '..', 'app.js'), 'utf8');
const start = src.indexOf('  const UNITS = {'), end = src.indexOf('  async function speakText');
assert.ok(start > 0 && end > start, 'forListening found in app.js');
const forListening = new Function(`${src.slice(start, end)}; return forListening;`)();

const cases = [
  ['धारा 2 A है और वोल्टेज 36 V, प्रतिरोध 3 Ω।', 'hi-IN', 'धारा 2 ऐम्पियर है और वोल्टेज 36 वोल्ट, प्रतिरोध 3 ओम।'],
  ['745.7 W = 0.7457 kW, 10 mA, 5 kΩ', 'hi-IN', '745.7 वाट = 0.7457 किलोवाट, 10 मिलीऐम्पियर, 5 किलोओम'],
  ['V के लिए “V” और इंजीनियर A', 'hi-IN', 'V के लिए “V” और इंजीनियर A'], // quantity symbols stay letters
  ['ऐम्पियर (A) में', 'hi-IN', 'ऐम्पियर, चिह्न A, में'],
  ['प्रतिरोध (Ω)', 'hi-IN', 'प्रतिरोध, चिह्न ओम,'],
  ['Case 2. A force of 1 A and 10 V, 50 Hz, 2 kWh', 'en-IN', 'Case 2. A force of 1 ampere and 10 volts, 50 hertz, 2 kilowatt hours'],
  ['2 A', 'fr-FR', '2 A'], // other languages untouched
];
for (const [text, lang, want] of cases) assert.equal(forListening(text, lang), want, `${lang}: ${text}`);
console.log(`ok units: ${cases.length} cases`);

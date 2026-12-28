// Screenshots at phone size in headless Chromium (needs: npm i --no-save playwright && npx playwright install chromium).
//   node phone_shots.mjs 360 740     (the app served at http://127.0.0.1:8765/; shots go to /tmp/shots)
// Reports any page that scrolls sideways and the elements sticking out past the screen edge.
import { chromium } from 'playwright';
import fs from 'node:fs';

const BASE = 'http://127.0.0.1:8765/';
const IDS = ['class1-english-my-bicycle-hi', 'class7-science-life-processes-in-plants-hi', 'class7-science-nutrition-in-plants-hi',
  'diploma-electrical-ohms-law-hi'];
const FORMULAS = 'diploma-electrical-ohms-law-hi'; // chapter with formulas and a section figure
const QFIG = 'class7-science-life-processes-in-plants-hi'; // test with question figures
const W = Number(process.argv[2] || 360), H = Number(process.argv[3] || 740);
fs.mkdirSync('/tmp/shots', { recursive: true });
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
const page = await ctx.newPage();
const errs = [];
page.on('pageerror', (e) => errs.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });

async function overflow(name) {
  const r = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const wide = [...document.querySelectorAll('main *')]
      .filter((e) => { const b = e.getBoundingClientRect(); return b.width > 0 && b.right > vw + 1 && !e.closest('.table-wrap, .formula'); })
      .slice(0, 5).map((e) => `${e.tagName.toLowerCase()}.${e.className} ${Math.round(e.getBoundingClientRect().right)}px`);
    const formulas = [...document.querySelectorAll('.formula')].filter((f) => f.scrollWidth > f.clientWidth + 1).length;
    return { scroll: document.documentElement.scrollWidth, vw, wide, formulas };
  });
  console.log(`${name}: page ${r.scroll}px / screen ${r.vw}px${r.scroll > r.vw ? '  <- SIDEWAYS SCROLL' : ''}`
    + `${r.wide.length ? '  too wide: ' + r.wide.join(', ') : ''}${r.formulas ? `  formulas scrolling inside their box: ${r.formulas}` : ''}`);
}
async function shot(name, full = false) {
  await overflow(name);
  await page.screenshot({ path: `/tmp/shots/${W}-${name}.png`, fullPage: full });
}

await page.goto(`${BASE}?packs=${IDS.join(',')}`);
await page.waitForSelector('main [role=status]', { timeout: 60000 });
await shot('1-library', true);

await page.goto(`${BASE}#/pack/${FORMULAS}`);
await page.waitForSelector('article.section math');
await page.click('input[name=level][value=simple]');
await page.waitForTimeout(300);
await shot('2-chapter-top');
const secs = await page.$$('article.section');
await secs[1].scrollIntoViewIfNeeded();
await shot('3-chapter-formulas');
const img = await page.$('article.section img');
await img.scrollIntoViewIfNeeded();
await page.waitForTimeout(300);
await shot('4-chapter-figure');
await shot('4b-chapter-full', true);

await page.goto(`${BASE}#/quiz/${QFIG}`);
await page.waitForSelector('form.quiz');
await shot('5-quiz-top');
const qimg = await page.$('form.quiz img');
await qimg.scrollIntoViewIfNeeded();
await page.waitForTimeout(300);
await shot('6-quiz-figure');

await page.goto(`${BASE}#/quiz/class7-science-life-processes-in-plants-hi`);
await page.waitForSelector('form.quiz');
for (const f of await page.$$('fieldset.q')) await (await f.$('input[value="0"]')).click();
await page.click('.quiz-top button');
await page.waitForTimeout(300);
await shot('7-quiz-result');

await page.goto(`${BASE}#/results`);
await page.waitForSelector('table');
await shot('8-results');
console.log('errors:', errs);
await browser.close();

# सरल सीख — Saral Seekh

Scan a QR code printed in a textbook → a tiny app opens → that chapter is saved on the phone →
the learner reads it in their language and reading level, listens to it, and takes a quiz, all **offline**.

Plain HTML/CSS/JS, no build step, no framework. App shell ≈ 50 KB; a text-only chapter ≈ 10 KB.

## Quick start (laptop)

```bash
python3 tools/make_icons.py          # once; icons are already committed
python3 tools/build_pack.py          # validate packs, fill file lists/sizes, write packs/index.json
python3 -m http.server 8080 --bind 127.0.0.1
# open http://127.0.0.1:8080/?pack=class1-english-my-bicycle-hi
```

### On a real Android phone, without publishing anything

Connect the phone over USB with USB debugging on, then:

```bash
adb reverse tcp:8080 tcp:8080        # phone's localhost:8080 → laptop's 127.0.0.1:8080
```

On the phone, open `http://localhost:8080/?pack=class1-english-my-bicycle-hi` in Chrome.
`localhost` counts as a secure origin, so install and offline mode work. To test offline, turn on airplane mode and reopen the app.

## How it works

| Piece | File | Job |
|---|---|---|
| App shell | `index.html`, `app.js`, `styles.css` | Library, chapter reader, quiz, results. All UI strings in Hindi and English. |
| Offline | `sw.js` | Precaches the shell. Serves cached chapters. Every page load gets the cached shell. |
| Install | `manifest.webmanifest`, `icons/` | "Add to Home Screen" / install prompt. |
| Chapters | `packs/<id>/pack.json` (+ audio/images) | One folder per chapter. Downloaded into Cache Storage `pack-<id>`. |
| QR codes | `tools/make_qr.py` | `qr/<id>.svg` + printable `qr/sheet.html`. |

Flow: a QR code points at `https://<site>/?pack=<id>`. The app downloads `pack.json` and every file it lists,
writing `pack.json` **last**, so a half-finished download never looks complete. It then asks the browser for persistent storage.

**Audio:** if a section has a pre-recorded file for the current level, it plays that. Otherwise it uses the
phone's own text-to-speech (prefers offline voices). Speech is split into sentences (`।` `.` `?` `!`), and the speed is adjustable.
Many phones need a Hindi voice downloaded once (Settings → Text-to-speech). The app tells the learner when one is missing.

**Accessibility:** semantic HTML and `lang` on every text block (screen readers switch voice), large tap targets (48 px),
text size up to 175%, high-contrast mode, a skip link, focus outlines, and quiz feedback in words, not only colour.

## Voice answers (for blind and low-vision learners)

On the quiz screen, **🎤 बोलकर टेस्ट दें** (take the test by voice) reads each question and its options aloud, beeps, and
listens. The learner says the option number (एक / दो / तीन / चार, पहला, "two", …) or the option's words. The app repeats
the choice and waits for "हाँ" (yes) or "नहीं" (no). "दोबारा" (again) re-reads the question, "अगला" (next) skips it, and "रुको" (stop) ends voice mode.
When every question is answered, it asks "जमा करें?" (submit?), submits on "हाँ", and reads out the score and the right answer
for each mistake. Each question also has its own **🎤 बोलकर जवाब दें** (answer by voice) button. The CSV gets an `input` column
(`touch` / `voice` / `mixed`).

**Privacy:** the app uses the phone's **on-device** speech recognition when the browser offers it (Chrome's
`processLocally`; the Hindi model may download once). Otherwise voice answers stay off, and the app explains why out loud,
unless a teacher turns on **Settings → online speech recognition**, which sends the learner's voice to Google's
speech service. It's off by default, so student data stays on the phone.
With **no internet**, the app also tries the phone's own recogniser (for example Android's downloaded offline
Hindi), since the audio then cannot leave the phone; if the internet comes back mid-test, the consent rule applies again.

**Offline voice packs (Settings → Voice answers without internet: Hindi 42 MB, Indian English 36 MB, each once):** Chrome on Android sends web speech
recognition to Google, so it doesn't work offline even with the phone's offline Hindi downloaded. The pack runs
[Vosk](https://alphacephei.com/vosk/) (small Hindi and small Indian English models, Apache 2.0) inside the page: the library unpacks the model into
IndexedDB, and `voice/vosk.js` + `voice/vosk-worker.js` are cached, so it works with no internet and no audio ever leaves
the phone. It only listens for the answer words (numbers, "नंबर …" / "number …", commands, yes/no). When installed, a
pack is used for tests in its language ahead of the browser's recogniser. Third-party files and licenses: `voice/NOTICE.md`.

## Content pack format (`packs/<id>/pack.json`)

```jsonc
{
  "schema": 1,
  "id": "class7-science-photosynthesis-hi",   // = folder name; a-z 0-9 -
  "version": 1,                               // bump on every change → app offers "Update"
  "title": "…", "subject": "…", "grade": 7,
  "lang": "hi-IN",                            // main language of the pack
  "levels": [                                 // reading levels the learner can switch between
    // source: "textbook" (copied from the book), "translation" (AI-translated from the other book) or
    // "simplified" (rewritten in easy words by AI); the app shows it under the level picker
    { "id": "english",  "label": "English — textbook",     "lang": "en-IN", "source": "textbook" },
    { "id": "original", "label": "हिंदी — AI अनुवाद",        "lang": "hi-IN", "source": "translation" },
    { "id": "simple",   "label": "आसान हिंदी — AI सरल रूप",  "lang": "hi-IN", "source": "simplified" }
  ],
  "defaultLevel": "simple",
  "sections": [{
    "id": "s1",
    "heading": { "english": "…", "original": "…", "simple": "…" },  // or a plain string
    "text":    { "english": "…", "original": "…", "simple": "…" },  // \n = new paragraph
    "example": { … },                         // optional: worked example / formula box
    "audio":   { "simple": "audio/s1-simple.opus" },               // optional, per level
    "image": "img/leaf.webp", "imageAlt": { … }                    // optional; alt text required
  }],
  "glossary": [{ "term": "…", "meaning": "…" }],
  "formulas": {                               // optional; text anywhere uses {{f:ohm}} in its place
    "ohm": { "mathml": "<math><mi>V</mi><mo>=</mo><mi>I</mi><mo>&#x2062;</mo><mi>R</mi></math>",
             "speech": { "english": "V equals I times R", "original": "…", "simple": "…" } }  // read aloud
  },
  "audience": "diploma",                      // optional: "Diploma, semester N" instead of "Class N"
  "quiz": [{ "id": "q1", "question": "…", "options": ["…","…"], "answer": 0, "explanation": "…",
             "image": "img/q1.jpg", "imageAlt": "चित्र में …",      // optional figure; alt required (read aloud)
             "tr": { "english": { "question": "…", "options": ["…","…"], "explanation": "…", "imageAlt": "…" } } }],
  "files": [], "bytes": 0                     // filled in by tools/build_pack.py
}
```

`tools/build_pack.py` rejects missing level text, unknown levels, missing files, paths that escape the pack,
bad answer indexes and duplicate ids. Formula MathML may only use plain layout elements (`mi`, `mo`, `mfrac`,
`msub`, `mtable`, …) with no scripts, links or event attributes, every `{{f:id}}` must be defined, and every
formula needs read-aloud words for every level. It warns if a chapter is over 8 MB.

## Generating a pack with GenAI (teacher side)

The app itself needs no AI and no internet. Packs are made once, online, by `tools/generate_pack.py`:

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
ant auth login        # or ANTHROPIC_API_KEY; or AWS creds + --provider bedrock --region us-west-2 (global inference profiles)
.venv/bin/python tools/generate_pack.py --id class7-science-nutrition-in-plants-hi \
    --en ch1_en.pdf --hi ch1_hi.pdf --pages 1-14 --grade 7 --subject विज्ञान \
    --source-title "NCERT Class 7 Science, Ch. 1 Nutrition in Plants"
```

1. **Extract** text with PyMuPDF (`--ocr` = Tesseract `hin+eng`, for scans or Hindi PDFs whose font extracts as garbage; the tool stops and says so).
2. **Generate** with Claude Opus 5.5, constrained to the pack JSON schema: three levels, worked examples, glossary, quiz.
   Levels you give a source for (`--en`, `--hi`) are copied from it; the rest are written by the model.
3. **Local checks:** copied levels really match the source, easy-Hindi sentence length, quiz answer spread.
4. **Fact check** with Claude Haiku 5.5: every generated sentence, quiz answer and glossary entry is checked against the source.
5. **Back-translation** (optional, `--backtranslate`): AI4Bharat IndicTrans2 hi→en, chrF against the English source.
6. **Write** `packs/<id>/pack.json` with `review.status: "pending"` and a report in `review/<id>/report.md` (not published).

Then a teacher reads the chapter in the app at every level, works through the report, fixes `pack.json`, and runs
`tools/approve_pack.py <id> --reviewer "<role or initials>"`. `make_qr.py` skips packs that are still pending.
After editing, re-run just the checks (no regeneration): add `--recheck` to the same command.
Optional audio: `tools/make_audio.py <id>` (Indic Parler-TTS → Opus files). `--ocr`, `--backtranslate` and audio need `requirements-genai.txt` (PyTorch, large).

**Formulas and technical notation.** Every equation, chemical equation or unit expression in the book becomes a
`{{f:id}}` placeholder with MathML and read-aloud words per level (in the level's language, e.g. "V बराबर I गुणा R").
The app draws the MathML (rebuilt element by element from the same allowlist, so nothing in a pack can run as
code), gives it the words as its screen-reader label, and speaks the words in 🔊 and the voice test. A spoken
answer can be the formula's words. Extracted PDF formulas often come out one symbol per line, so when the text
looks like that (`--page-images auto`, the default) the PDF pages are also sent as images, to generation and
the fact check, and formulas are read as printed. `--page-images on|off` forces it. The fact check also checks
each formula's symbols, signs, powers and units.

**Diploma / engineering books:** `--audience diploma` (with `--grade` = semester) tells the model the readers are
polytechnic students: keep technical terms, the English term next to the Hindi one, SI units and worked numericals.

The chapter text is sent to the model provider, so use only public textbook content, never student data.

### Figures in the quiz

```bash
.venv/bin/python tools/add_figures.py <id> --pdf ch_hi.pdf --pages 1-14 --provider bedrock --region us-west-2
```

1. Crops the figures out of the PDF. Repeated watermarks and page decorations, heading strips and captions are left out, and no line of text is cut in half.
2. Claude Opus 5.5 looks at the crops and the quiz together. For each question it picks a figure that helps, or none, and writes a short description in the quiz language. The app shows the figure, 🔊 and the voice test read the description after the question, and screen readers read it as alt text.
3. It never attaches a figure whose labels give the answer away, because the quiz is used for pre/post scores. The tool also rejects descriptions that contain the answer.
4. Bumps the version and sets the pack back to pending review. Writes `review/<id>/figures.html`: every crop, which question uses it, and the description, for the teacher to check.

Diagrams drawn as vector graphics (circuits and graphs in technical books) are found too, when the pages have no picture figures at all; boxes full of text (tables) are left out. Use the PDF in the quiz language (its labels match the questions). `--crops-only` just crops, with no model call. `--reuse` re-applies the saved choices. `--remove` takes the figures out again. Run it again after regenerating a pack.

**Chapter figures:** add `--sections` to the same command. Each section gets at most one figure (each figure used once), with a description for every reading level that is read after the section heading. Labelled diagrams are welcome here, since there is no answer to give away. Review: `review/<id>/figures-sections.html`.

### The test in English

```bash
.venv/bin/python tools/translate_quiz.py <id> --provider bedrock --region us-west-2   # --level english by default
```

Claude Opus 5.5 translates every question, option, explanation and picture description into the reading level's language, using the English textbook's words (`review/<id>/extract-english.txt`). Options keep their order, so answers and pre/post scores stay comparable (`quiz[i].tr.english`). The test then follows the app language (Settings → App language), like the rest of the app: English gives the English test, and switching in the middle of a test keeps the answers already given. The test page says when the questions are an AI translation. The CSV gets a `quizLang` column. Run it after `add_figures.py`, which removes an older translation.

Add `--glossary` to translate the chapter's "difficult words" the same way (`glossary[i].tr.english` = term and meaning); the glossary then follows the reading level.

**One language setting for everything:** switching the app language also switches the chapter to the reading level in that language (English → the English level; back to Hindi → the Hindi level read last), and the chapter list on the first page shows each chapter's title and subject in that language (`titles`/`subjects`, also listed in `packs/index.json`).

> `packs/class7-science-photosynthesis-hi` is **placeholder content** written for the scaffold.
> Replace it with the real NCERT chapter text before testing with learners.

## QR codes

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python tools/make_qr.py --base-url https://<your-site>/
# → qr/<id>.svg per chapter + qr/sheet.html (print it)
```

Use the real hosted URL; phones need `https://` to install the app and run it offline.

**One QR code for every chapter:** `--one` writes `qr/all-chapters.svg` for `<base-url>?packs=<id>,<id>,…`.
One scan downloads each listed chapter that is missing or out of date, then shows the chapter list ("5 अध्याय … सहेजे गए").
Packs marked `"private": true` (test packs made from material that may not be shared) are left out unless
`--include-private`, and `approve_pack.py` refuses them. For your own phone over USB:
`make_qr.py --base-url http://localhost:8080/ --one --allow-draft --include-private`.

## Measuring before → after

Every quiz attempt is stored **only on the phone**: time, chapter, anonymous learner code, test type
(pre / post / practice), the reading level in use, score, time spent on the quiz, and time since the chapter was opened.
**Results** shows the latest pre and post score per learner and the normalized gain `(post − pre) / (100 − pre)`.
**Download CSV** exports everything for analysis.

Suggested protocol:
1. The learner reads the chapter at level **English — textbook** → takes the **pre-test**.
2. The learner switches to **आसान हिंदी** and listens to the chapter → takes the **post-test**.
3. Export the CSV from each phone, then merge and report the average normalized gain, time, and data used (`bytes`).

(For a stricter study, use two matched chapters or two groups, so the post-test isn't helped by having already seen the questions.)

Learner codes are anonymous (`S07`). Don't collect names. If you later add server sync for results, that endpoint
holds student data: put it behind real authentication and keep it separate from the public static site.

## Publishing

The site is static, public educational content: no accounts, no student data on the server. Any HTTPS static host
works (GitHub Pages, Netlify, Cloudflare Pages). `tools/build_site.py` writes `site/`: the app, the approved packs, and
the source for reviewers (`tools/`, `tests/`, this README, the all-chapters QR code). It never copies `review/`, the
textbook PDFs, the localhost QR codes, private packs or packs left out with `--exclude`. `--no-source` gives the app only.
After changing any shell file, bump `SHELL_VERSION` in `sw.js` so phones pick up the new version.

## Tests

The public repo leaves out the sample pack the tests use (`class7-science-photosynthesis-hi`, placeholder text) and the
unlicensed engineering chapter, so `smoke.mjs`, `voice.mjs`, `test_generate_pack.py` and `phone_shots.mjs` need those
packs added locally. `units.mjs` and `test_add_figures.py` run as they are.

```bash
python3 -m http.server 8765 --bind 127.0.0.1 &      # from the project root
cd tests && npm install && node smoke.mjs ..
node voice.mjs ..                                     # voice answers with a fake microphone and voice
node units.mjs ..                                     # unit symbols spoken as names ("2 A" → "2 ऐम्पियर")
cd .. && .venv/bin/python tests/test_generate_pack.py   # GenAI pipeline with a fake model: no API calls
.venv/bin/python tests/test_add_figures.py               # figure cropping and matching, fake model
```

`smoke.mjs` drives `app.js` in jsdom: QR link → download → reading-level switch → pre-test →
offline reload → post-test → results/gain → bad ids → UI language switch.
It mocks Cache Storage and has no text-to-speech or service worker, so also check on a real phone.

# सरल सीख — Saral Seekh

**Textbook chapters that Hindi-medium learners can read, hear and answer by voice, at their own reading level, on a
basic phone and without internet.**

Many learners can't use their textbooks as printed. A Class 7 student may read Hindi slowly and English hardly at all.
A blind learner has no audio copy. A polytechnic student may meet English technical terms with no explanation in their
own language. Saral Seekh turns a real chapter into a small offline pack:

- The book's own English and Hindi text, plus a simplified Hindi version written by AI, so the learner can switch levels.
- Read-aloud for every level, and a quiz that can be answered by voice, which works for blind and low-vision learners.
- A glossary, worked examples, and figures with spoken descriptions.

A teacher or student scans one QR code, the chapters are saved on the phone, and everything after that works offline.

**GenAI does the heavy work once, on the teacher's side.** Claude Opus 5.5 writes the reading levels, quiz, glossary
and figure descriptions from the textbook PDF. Claude Haiku 5.5 fact-checks every generated sentence against the
source, and a teacher reviews and approves the pack before it's published. The learner's app uses no AI and no
internet at all.

**Tested on real material:** NCERT Class 1 English and Class 7 Science chapters, and an open-licence engineering
chapter (Ohm's Law). A pre-test and post-test on the same chapter give a measurable before-and-after score for each learner.

The app is plain HTML/CSS/JS with no build step and no framework. The app itself is about 50 KB, and a text-only
chapter about 10 KB.

## Requirements

**To use the app (learners):** nothing to install. Any phone or laptop with a modern browser and the link address or QR code.

| | Laptop | Phone |
|---|---|---|
| Browser | Chrome, Edge, Firefox and Safari: Chrome on Android |
| Install and offline use | HTTPS address (or `localhost`); service worker and Cache Storage | Same; "Add to Home screen" installs it |
| Read aloud (🔊) | A text-to-speech voice for the language, installed on the device (macOS: Settings → Accessibility → Spoken Content; Windows: Settings → Time & language → Speech) | Google Speech Services with Hindi / English (India) voice data (Settings → Text-to-speech) |
| Voice answers | Microphone. Chrome's speech recognition: on-device where Chrome offers it, online only if the teacher allows it in Settings | Same. Offline voice pack (Settings): needs WebAssembly, Web Workers, AudioWorklet and IndexedDB. All four are already built into every modern browser, so nobody has to install them. Also needs a one-time download in phone prompted in the app UI (Hindi 42 MB, Indian English 36 MB) |

The speech voice is the device's own, so it sounds different on each device. Nothing is sent to a server while
learning, except Chrome's online speech recognition when a teacher turns it on.

**To make chapter packs (teacher side):**

| | Needed for | Details |
|---|---|---|
| Python 3.12 (tested) | all tools | `.venv/bin/pip install -r requirements.txt`: anthropic SDK with Bedrock support, PyMuPDF, qrcode, openpyxl and Pillow (the last two for the teacher's workbook, `teacher_sheet.py`) |
| Excel, LibreOffice Calc or Google Sheets | the teacher's review (step 5 below) | Anything that opens and saves `.xlsx`; nothing else to install on the teacher's computer |
| Claude models | `generate_pack.py`, `add_figures.py`, `translate_quiz.py` | Claude Opus 5.5 writes the pack, picks figures and translates; Claude Haiku 5.5 fact-checks. `--model` / `--check-model` change them |
| Claude API access, **or** | default `--provider anthropic` | `ant auth login`, or `ANTHROPIC_API_KEY` |
| AWS credentials + Amazon Bedrock access | `--provider bedrock --region us-west-2` | The standard AWS credential chain (`AWS_PROFILE` or environment variables). In that account and region, Bedrock model access for Claude Opus 5.5 and Claude Haiku 5.5, used through the global inference profiles `global.anthropic.claude-opus-5-5` and `global.anthropic.claude-haiku-5-5`. IAM permissions: `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream`. Nothing else in AWS is created or changed |
| Tesseract with Hindi data | `--ocr` (scanned PDFs, or Hindi fonts that extract as garbage) | `pip install -r requirements-genai.txt`, plus the `tesseract` binary and `hin` language data (e.g. `tesseract-langpack-hin` / `tesseract-ocr-hin`) |
| PyTorch + AI4Bharat IndicTrans2 | `--backtranslate` (optional) | `requirements-genai.txt`; large download, a GPU is much faster |
| Indic Parler-TTS + ffmpeg | `make_audio.py` (optional pre-recorded audio) | `requirements-genai.txt`, plus `ffmpeg` with Opus to encode the files |
| Node.js (tested on 24) | `tests/*.mjs` | `cd tests && npm install` (jsdom). `phone_shots.mjs` also needs `npm i --no-save playwright && npx playwright install chromium` |

The chapter text is sent to the model provider (Anthropic or AWS), so use only textbook content you may share with students.

## How to Use

**Try the app:** 
- Turn on the internet for few seconds in laptop/phone. 
- In laptop, open https://kriti-biswas.github.io/Accessible-Learning/ or in phone, scan QR code stored in `qr-public/all-chapters.svg`.
- Once chapters are downloaded, you may turn off the internet.
- In case offline speech recognition is absent in your laptop/phone, you may opt to donwload it from the app UI under 'Settings' at the top of the app page.

**Make a new chapter pack, start to finish.** The textbook goes in as a file path: `--en` takes the English edition
and `--hi` the Hindi edition (PDF, `.txt` or `.md`, anywhere on disk; this project keeps them in `Test_PDFs/`).
`--pages` picks the chapter's pages from a whole-book PDF. Run every command from the project folder.

> **Note:** the `Test_PDFs/` folder isn't in this public repo, because we don't have the rights to share the
> original textbook PDFs. Download the chapter yourself (NCERT textbooks: https://ncert.nic.in/textbook.php) and pass
> its path to `--en` / `--hi`.

**0. Once: install the Python packages and set up model access**

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
#   installs: anthropic[bedrock] (Claude), pymupdf (PDF text and figures), qrcode (QR codes),
#             openpyxl + pillow (the teacher's Excel workbook, with the figures in it)
#   Already have a .venv from an older version? Run the same pip line again to add openpyxl and pillow.
.venv/bin/python -c "import anthropic, pymupdf, qrcode, openpyxl, PIL; print('all packages ok')"
```

Model access, one of the two:

```bash
ant auth login                       # Claude API (the default, --provider anthropic)
export AWS_PROFILE=<your-profile>    # or Amazon Bedrock: then add  --provider bedrock --region us-west-2
                                     # to the generate_pack.py, add_figures.py and translate_quiz.py commands below
```

Optional extras: `.venv/bin/pip install -r requirements-genai.txt` for `--ocr`, `--backtranslate` and
`make_audio.py` (large; see Requirements), and Node.js for the browser tests (see [Tests](#tests)).

**1. Generate the draft pack from the chapter PDF(s)** (10–20 minutes for a full chapter)

```bash
.venv/bin/python tools/generate_pack.py --id class7-science-nutrition-in-plants-hi \
    --en Test_PDFs/NCERT_Class7_Science_Ch1_Nutrition_in_Plants_EN.pdf \
    --hi Test_PDFs/<hindi-edition>.pdf --pages 1-14 \
    --grade 7 --subject विज्ञान \
    --source-title "NCERT Class 7 Science, Ch. 1 Nutrition in Plants" --save-extract
#   → packs/<id>/pack.json (pending review) and review/<id>/report.md (the automatic checks)
```

**2. Figures for the quiz and the chapter sections** (use the PDF in the quiz's language)

```bash
.venv/bin/python tools/add_figures.py <id> --pdf <hindi.pdf> --pages 1-14
.venv/bin/python tools/add_figures.py <id> --pdf <hindi.pdf> --pages 1-14 --sections
#   → packs/<id>/img/ and review/<id>/figures.html, figures-sections.html
```

**3. English version of the quiz and glossary**

```bash
.venv/bin/python tools/translate_quiz.py <id>
.venv/bin/python tools/translate_quiz.py <id> --glossary
```

**4. Look at it in the app**

```bash
.venv/bin/python tools/build_pack.py              # checks every pack, writes packs/index.json
python3 -m http.server 8080 --bind 127.0.0.1      # leave it running; stop with Ctrl+C
#   open http://127.0.0.1:8080/?pack=<id>  (a pending pack opens locally but is never published)
```

**5. Teacher review, in an Excel workbook (no JSON editing)**

```bash
.venv/bin/python tools/teacher_sheet.py export <id>
#   → review/<id>/<id>-teacher.xlsx: send it to the teacher (email, Google Drive, …)
```

The teacher opens it in Excel, LibreOffice or Google Sheets, reads the chapter in the app alongside, edits only the
white cells (yellow cells are the automatic checks to look at), saves it as `.xlsx` (Google Sheets: File →
Download → Microsoft Excel) and sends it back. Save the returned file in `review/<id>/` (never published), then:

```bash
.venv/bin/python tools/teacher_sheet.py import <id> review/<id>/<returned-file>.xlsx
```

- "no changes in the workbook": nothing to do, go to step 6.
- "Not imported …": it names the sheet and row (an empty cell, a changed `{{f:…}}` formula mark, a correct option
  out of range). Fix it in the workbook, or send it back to the teacher, and import again. Nothing was written.
- Changes imported: `pack.json` has a new version (pending review), the old one is kept, and every change and note
  is listed in `review/<id>/sheet-changes-v<N>.md`. Re-run the automatic checks on the edited text (no new
  generation; same source file(s) and pages as step 1) and read the new `review/<id>/report.md`:

```bash
.venv/bin/python tools/generate_pack.py --id <id> --en <english.pdf> --hi <hindi.pdf> --pages 1-14 --recheck
```

**6. Approve it** (the reviewer is shown publicly: a role or initials is fine)

```bash
.venv/bin/python tools/approve_pack.py <id> --reviewer "<role or initials>"
.venv/bin/python tools/build_pack.py
```

**7. Publish to GitHub Pages**

```bash
# a. Only for a NEW chapter: one QR code for every chapter on the site (list all their ids), in qr-public/.
#    Existing codes are never overwritten: a new one is saved as all-chapters-2.svg, -3, … next to the old ones.
#    An updated chapter keeps its id, so the QR codes don't change: skip this step.
.venv/bin/python tools/make_qr.py --base-url https://<your-site>/ --one --out qr-public <id> <id> ...
# b. Copy the app, the approved public chapters, the newest QR code and the source into site/
.venv/bin/python tools/build_site.py --exclude <pack-id-to-leave-out> ...   # or --only <every id to publish>
#    A chapter's own QR code (qr-public/<id>.svg, from make_qr.py --out qr-public <id>) is published only when asked:
#    add  --chapter-qr <id>
# c. Upload
cd site && git add -A && git commit -m "Add <id>" && git push
```

The site updates within a minute or two. Phones that already have the chapter are offered "Update".

## Tips:
- **Only one edition?** Give just `--en` or just `--hi`. The level you supply is copied word for word from the book,
  and the AI writes the other levels.
- **Scanned PDF, or Hindi text that comes out garbled:** add `--ocr` (needs `requirements-genai.txt`).
- **Engineering or diploma books:** add `--audience diploma` and give the semester as `--grade`.
- **Copyright:** the chapter text is sent to the AI provider, and the pack gets published. Use only textbooks you're
  allowed to share. A pack with `"private": true` is never published by `build_site.py`.
- **Optional:** pre-recorded audio with `tools/make_audio.py <id>`.

Each tool is described in more detail under [Generating a pack with GenAI](#generating-a-pack-with-genai-teacher-side).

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
  "id": "class7-science-nutrition-in-plants-hi", // = folder name; a-z 0-9 -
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
3. **Local checks:** copied levels really match the source (each sentence is looked up word for word in the book, so invented sentences show up), easy-Hindi sentence length, quiz answer spread.
4. **Fact check** with Claude Haiku 5.5: every generated sentence, quiz answer and glossary entry is checked against the source.
5. **Back-translation** (optional, `--backtranslate`): AI4Bharat IndicTrans2 hi→en, chrF against the English source.
6. **Write** `packs/<id>/pack.json` with `review.status: "pending"` and a report in `review/<id>/report.md` (not published).

Then a teacher reads the chapter in the app at every level and works through the report. To make the edits without
touching JSON, `tools/teacher_sheet.py export <id>` writes `review/<id>/<id>-teacher.xlsx` (Excel, LibreOffice or
Google Sheets). It has one sheet each for the chapter (one column per reading level), the test (correct option as
1–4), the difficult words and the formulas' read-aloud words, each figure next to its description, the report's checks in
yellow next to each row, and a notes column. Only the text cells can be changed. `tools/teacher_sheet.py import <id> <file.xlsx>` checks the edits
first: nothing required left empty, `{{f:…}}` formula marks kept, and the correct option within range. It then writes
`pack.json` (new version, pending review), keeps the old one, and lists every change and note in
`review/<id>/sheet-changes-v<N>.md`. Then the teacher runs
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

## QR codes

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python tools/make_qr.py --base-url https://<your-site>/
# → qr/<id>.svg per chapter + qr/sheet.html (print it); --out <folder> to write elsewhere
```

Use the real hosted URL; phones need `https://` to install the app and run it offline.

**One QR code for every chapter:** `--one` writes `qr/all-chapters.svg` for `<base-url>?packs=<id>,<id>,…`.
One scan downloads each listed chapter that is missing or out of date, then shows the chapter list ("5 अध्याय … सहेजे गए").
Packs marked `"private": true` (test packs made from material that may not be shared) are left out unless
`--include-private`, and `approve_pack.py` refuses them. For your own phone over USB:
`make_qr.py --base-url http://localhost:8080/ --one --allow-draft --include-private`.

**Codes are never overwritten**, because printed codes must keep matching their files. If a file name is taken by a
different code, the new one gets the next free number (`all-chapters-2.svg` with `sheet-all-chapters-2.html`).
If the same code is already there, nothing is written. `--out qr-public` writes the codes for the public site;
`build_site.py` publishes the newest all-chapters code from there.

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
the source for reviewers (`tools/`, `tests/`, this README, the all-chapters QR code), and each published chapter's
teacher workbooks (`review/<id>/<id>-teacher.xlsx` and the returned copies in `reviewed/`). It never copies the rest of
`review/` (textbook extracts, reports), the textbook PDFs, the localhost QR codes, private packs or packs left out with `--exclude`. `--no-source` gives the app only.
After changing any shell file, bump `SHELL_VERSION` in `sw.js` so phones pick up the new version.

## Tests

The tests use the chapters in `packs/`, so they run on a fresh clone. `voice.mjs` makes a small 5-question test pack
from *My Bicycle* in memory.

```bash
python3 -m http.server 8765 --bind 127.0.0.1 &      # from the project root
cd tests && npm install && node smoke.mjs ..
node voice.mjs ..                                     # voice answers with a fake microphone and voice
node units.mjs ..                                     # unit symbols spoken as names ("2 A" → "2 ऐम्पियर")
cd .. && .venv/bin/python tests/test_generate_pack.py   # GenAI pipeline with a fake model: no API calls
.venv/bin/python tests/test_add_figures.py               # figure cropping and matching, fake model
.venv/bin/python tests/test_teacher_sheet.py             # teacher workbook: export, edits, import, mistakes refused
```

`smoke.mjs` drives `app.js` in jsdom: QR link → download → reading-level switch → pre-test →
offline reload → post-test → results/gain → bad ids → UI language switch.
It mocks Cache Storage and has no text-to-speech or service worker, so also check on a real phone.

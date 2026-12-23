'use strict';
/*
 * Saral Seekh — offline-first study app.
 * Learner scans a QR (…/?pack=<id>) → chapter pack is saved to Cache Storage → works offline.
 * Quiz attempts stay on the device (localStorage) and leave only via CSV export.
 */
(() => {
  const BASE = new URL('./', location.href);
  const ID_RE = /^[a-z0-9][a-z0-9-]{0,80}$/;
  const KEYS = { library: 'saral.library.v1', attempts: 'saral.attempts.v1', settings: 'saral.settings.v1', vosk: 'saral.vosk.v1' };

  // ---------- UI strings ----------
  const STR = {
    hi: {
      app: 'सरल सीख', skip: 'मुख्य सामग्री पर जाएँ', online: 'ऑनलाइन', offline: 'ऑफ़लाइन',
      install: 'ऐप इंस्टॉल करें', settings: 'सेटिंग्स', uiLang: 'ऐप की भाषा', textSize: 'अक्षर का आकार',
      contrast: 'गहरा रंग (हाई कॉन्ट्रास्ट)', rate: 'बोलने की गति', slow: 'धीमी', normal: 'सामान्य', fast: 'तेज़',
      myChapters: 'मेरे अध्याय', noChapters: 'अभी कोई अध्याय नहीं है। किताब पर छपा QR कोड स्कैन करें।',
      available: 'डाउनलोड के लिए अध्याय', download: 'डाउनलोड करें', update: 'अपडेट करें',
      open: 'खोलें', remove: 'हटाएँ', removeConfirm: 'यह अध्याय फ़ोन से हटाएँ?',
      downloading: 'अध्याय डाउनलोड हो रहा है…', downloadingN: (i, n) => `अध्याय ${i} / ${n} डाउनलोड हो रहा है…`, savedN: (n) => `${n} अध्याय बिना इंटरनेट के पढ़ने के लिए सहेजे गए।`, failedN: (n) => `${n} अध्याय डाउनलोड नहीं हो सके। इंटरनेट जाँचकर QR फिर से स्कैन करें।`,
      downloaded: 'अध्याय डाउनलोड हो गया। अब यह बिना इंटरनेट के चलेगा।',
      downloadFailed: 'डाउनलोड नहीं हो सका। इंटरनेट जाँचें और फिर कोशिश करें।',
      notOffline: 'यह अध्याय फ़ोन में नहीं है। इंटरनेट से जुड़ें और QR कोड फिर से स्कैन करें।',
      storage: 'फ़ोन में इस्तेमाल हुई जगह', level: 'पढ़ने का स्तर',
      listen: 'सुनें', listenAll: 'पूरा अध्याय सुनें', stop: 'रोकें',
      noVoice: 'इस फ़ोन में इस भाषा की आवाज़ नहीं मिली। फ़ोन की सेटिंग्स → Text-to-speech में जाकर आवाज़ डाउनलोड करें।',
      glossary: 'कठिन शब्द', quiz: 'टेस्ट दें', results: 'परिणाम', back: 'वापस', quizLanguage: 'प्रश्नों की भाषा', grade: (n) => `कक्षा ${n}`, semester: (n) => `डिप्लोमा, सेमेस्टर ${n}`, aiTranslation: 'AI अनुवाद', quizByAi: 'ये प्रश्न AI ने पाठ के आधार पर बनाए हैं।',
      src_textbook: 'यह पाठ्यपुस्तक का पाठ है, जैसा किताब में लिखा है।',
      src_translation: 'यह पाठ्यपुस्तक के पाठ का AI से किया गया अनुवाद है।',
      src_simplified: 'यह पाठ्यपुस्तक का पाठ है, जिसे AI ने आसान शब्दों में फिर से लिखा है।',
      testType: 'टेस्ट का प्रकार', pre: 'पहला टेस्ट (पहले)', post: 'दूसरा टेस्ट (बाद में)', practice: 'अभ्यास',
      learnerCode: 'छात्र कोड (नाम न लिखें, जैसे S07)', submit: 'जमा करें',
      answerAll: 'कृपया सभी प्रश्नों के उत्तर दें।',
      score: (s, n) => `${n} में से ${s} उत्तर सही हैं।`,
      correct: 'सही ✓', wrong: 'गलत ✗', rightAnswer: 'सही उत्तर', tryAgain: 'फिर से करें',
      noResults: 'अभी कोई टेस्ट नहीं दिया गया।', exportCsv: 'CSV डाउनलोड करें',
      clearResults: 'सभी परिणाम मिटाएँ', clearConfirm: 'सभी परिणाम मिटाएँ? यह वापस नहीं होगा।',
      chapter: 'अध्याय', learner: 'छात्र', preScore: 'पहले %', postScore: 'बाद में %', practiceScore: 'अभ्यास %', practiceNote: 'अभ्यास टेस्ट पहले/बाद के लाभ में नहीं गिने जाते।',
      gain: 'सामान्यीकृत लाभ', attempts: 'कुल टेस्ट', question: 'प्रश्न',
      gainNote: 'सामान्यीकृत लाभ = (बाद − पहले) / (100 − पहले)',
      voiceQuiz: 'बोलकर टेस्ट दें', voiceAnswer: 'बोलकर जवाब दें',
      voiceHint: 'हर प्रश्न और उसके विकल्प सुनाए जाएँगे। बीप के बाद उत्तर बोलें।',
      voiceOnline: 'ऑनलाइन आवाज़ पहचान चालू करें (जब फ़ोन में बिना इंटरनेट वाली न हो)। इससे छात्र की आवाज़ Google को भेजी जाती है।',
      vQuestion: 'प्रश्न', vOption: (n) => `${['पहला', 'दूसरा', 'तीसरा', 'चौथा', 'पाँचवाँ', 'छठा'][n - 1] || `${n}वाँ`} विकल्प,`, vSay: 'प्रश्न फिर सुनना हो तो "दोबारा" कहिए, नहीं तो "नंबर" कहकर विकल्प बोलिए।', vSayShort: 'अब "नंबर" कहकर विकल्प बोलिए।',
      voiceNumbersOnly: 'उत्तर देने के लिए "नंबर" कहकर विकल्प बोलें, "नंबर एक", "नंबर दो", "नंबर तीन" या "नंबर चार"। पूरा उत्तर न बोलें।',
      vCommands: '"दोबारा" बोलें तो प्रश्न फिर सुनेंगे, "अगला" बोलें तो प्रश्न छूट जाएगा, "रुको" बोलें तो बंद हो जाएगा।',
      vRespond: 'अब अपना उत्तर चुनिए।', vRemind: 'कोई उत्तर नहीं सुनाई दिया। आप विकल्प चुन सकते हैं, या "बोलकर जवाब दें" बटन दबाकर उत्तर बोल सकते हैं।',
      vConfirm: (n) => `आपने ${['पहला', 'दूसरा', 'तीसरा', 'चौथा', 'पाँचवाँ', 'छठा'][n - 1] || `${n}वाँ`} विकल्प चुना,`, vConfirmAsk: (n) => `सही है तो फिर से "नंबर ${['एक', 'दो', 'तीन', 'चार', 'पाँच', 'छह'][n - 1] || n}" बोलिए, या "हाँ"। बदलना हो तो दूसरा नंबर बोलिए।`,
      vSaved: 'उत्तर लिख लिया।', vRetry: 'ठीक है, यह उत्तर नहीं लिखा। "नंबर" कहकर विकल्प फिर से बोलिए।',
      vNotUnderstood: 'समझ नहीं आया। प्रश्न फिर सुनना हो तो "दोबारा" कहिए, नहीं तो "नंबर" कहकर विकल्प बोलिए।', vNotHeard: 'आवाज़ नहीं सुनाई दी। फिर से बोलिए।',
      vSkipped: 'यह प्रश्न छोड़ दिया। बाद में छूकर या बोलकर जवाब दे सकते हैं।', vStopped: 'बोलकर जवाब देना बंद किया।',
      vSubmitAsk: 'सभी प्रश्नों के उत्तर हो गए। टेस्ट जमा करें? "हाँ" या "नहीं" बोलिए।',
      vMissing: (l) => `इन प्रश्नों के उत्तर बाकी हैं: ${l}।`,
      vNotSubmitted: 'टेस्ट अभी जमा नहीं हुआ। जमा करें बटन दबाएँ, या फिर से बोलकर टेस्ट दें।',
      vWrong: (n) => `प्रश्न ${n} गलत था। सही उत्तर है,`, vAllRight: 'सभी उत्तर सही हैं। शाबाश!',
      vNoMic: 'माइक की अनुमति नहीं मिली। फ़ोन की सेटिंग्स में ब्राउज़र को माइक की अनुमति दें।',
      vNone: 'इस ब्राउज़र में बोलकर जवाब देने की सुविधा नहीं है। कृपया Chrome इस्तेमाल करें।',
      vBlocked: 'इस फ़ोन में बिना इंटरनेट आवाज़ पहचान उपलब्ध नहीं है। शिक्षक सेटिंग्स में "ऑनलाइन आवाज़ पहचान" चालू कर सकते हैं।',
      vNeedsNet: 'आवाज़ पहचान के लिए अभी इंटरनेट चाहिए। छूकर जवाब दें।',
      offlineVoice: (k) => `बिना इंटरनेट आवाज़ से जवाब (${k === 'en' ? 'अंग्रेज़ी' : 'हिंदी'} टेस्ट)`, offlineVoiceGet: (mb) => `डाउनलोड करें (${mb} MB, एक बार)`,
      offlineVoiceBusy: 'डाउनलोड हो रहा है… कुछ मिनट लग सकते हैं। यह पेज खुला रखें।',
      offlineVoiceReady: (k) => `तैयार। ${k === 'en' ? 'अंग्रेज़ी' : 'हिंदी'} टेस्ट में आवाज़ से जवाब अब बिना इंटरनेट भी चलेंगे। आवाज़ फ़ोन से बाहर नहीं जाती।`,
      offlineVoiceRemove: 'हटाएँ', offlineVoiceFailed: 'डाउनलोड नहीं हो पाया। इंटरनेट जाँचकर फिर कोशिश करें।',
      offlineVoiceNeedsNet: 'डाउनलोड के लिए इंटरनेट चाहिए।',
      vVoskBroken: 'बिना इंटरनेट आवाज़ पहचान शुरू नहीं हो पाई। सेटिंग्स में उसे हटाकर फिर से डाउनलोड करें, या छूकर जवाब दें।',
      vNoOffline: 'इस फ़ोन पर बिना इंटरनेट आवाज़ पहचान नहीं चल पाई। फ़ोन की सेटिंग में हिंदी की ऑफ़लाइन आवाज़ पहचान डाउनलोड करें, या छूकर जवाब दें।',
      vDownloading: 'बिना इंटरनेट आवाज़ पहचान के लिए हिंदी फ़ाइल डाउनलोड हो रही है। एक-दो मिनट बाद फिर कोशिश करें।',
    },
    en: {
      app: 'Saral Seekh', skip: 'Skip to main content', online: 'Online', offline: 'Offline',
      install: 'Install app', settings: 'Settings', uiLang: 'App language', textSize: 'Text size',
      contrast: 'High contrast', rate: 'Speech speed', slow: 'Slow', normal: 'Normal', fast: 'Fast',
      myChapters: 'My chapters', noChapters: 'No chapters yet. Scan the QR code printed in your book.',
      available: 'Chapters to download', download: 'Download', update: 'Update',
      open: 'Open', remove: 'Remove', removeConfirm: 'Remove this chapter from the phone?',
      downloading: 'Downloading chapter…', downloadingN: (i, n) => `Downloading chapter ${i} of ${n}…`, savedN: (n) => `${n} chapters saved for offline use.`, failedN: (n) => `${n} chapters could not be downloaded. Check the internet and scan the QR code again.`,
      downloaded: 'Chapter downloaded. It now works without internet.',
      downloadFailed: 'Download failed. Check the internet connection and try again.',
      notOffline: 'This chapter is not on this phone. Connect to the internet and scan the QR code again.',
      storage: 'Storage used', level: 'Reading level',
      listen: 'Listen', listenAll: 'Listen to whole chapter', stop: 'Stop',
      noVoice: 'No voice for this language on this phone. Download one in phone Settings → Text-to-speech.',
      glossary: 'Difficult words', quiz: 'Take the test', results: 'Results', back: 'Back', quizLanguage: 'Question language', grade: (n) => `Class ${n}`, semester: (n) => `Diploma, semester ${n}`, aiTranslation: 'AI translation', quizByAi: 'These questions were written by AI from the chapter.',
      src_textbook: 'This is the textbook text, as written in the book.',
      src_translation: 'This is an AI translation of the textbook text.',
      src_simplified: 'This is the textbook text, rewritten in easy words by AI.',
      testType: 'Test type', pre: 'Pre-test (before)', post: 'Post-test (after)', practice: 'Practice',
      learnerCode: 'Learner code (no names, e.g. S07)', submit: 'Submit',
      answerAll: 'Please answer every question.',
      score: (s, n) => `${s} of ${n} correct.`,
      correct: 'Correct ✓', wrong: 'Wrong ✗', rightAnswer: 'Right answer', tryAgain: 'Try again',
      noResults: 'No tests taken yet.', exportCsv: 'Download CSV',
      clearResults: 'Clear all results', clearConfirm: 'Clear all results? This cannot be undone.',
      chapter: 'Chapter', learner: 'Learner', preScore: 'Pre %', postScore: 'Post %', practiceScore: 'Practice %', practiceNote: 'Practice tests are not counted in the before/after gain.',
      gain: 'Normalized gain', attempts: 'Total tests', question: 'Question',
      gainNote: 'Normalized gain = (post − pre) / (100 − pre)',
      voiceQuiz: 'Take the test by voice', voiceAnswer: 'Answer by voice',
      voiceHint: 'Each question and its options are read out. Answer after the beep.',
      voiceOnline: 'Allow online speech recognition (when the phone has no offline one). This sends the student\'s voice to Google.',
      vQuestion: 'Question', vOption: (n) => `Option ${['one', 'two', 'three', 'four', 'five', 'six'][n - 1] || n},`, vSay: 'To hear the question again, say "again". Otherwise, say "number" followed by the option.', vSayShort: 'Now say "number" followed by the option.',
      voiceNumbersOnly: 'To answer, say "number" and the option, "number one", "number two", "number three" or "number four". Do not say the whole answer.',
      vCommands: 'Say "again" to hear the question again, "next" to skip it, "stop" to finish.',
      vRespond: 'Now choose your answer.', vRemind: 'I did not hear an answer. You can choose an option, or press "Answer by voice" and say it.',
      vConfirm: (n) => `You chose option ${['one', 'two', 'three', 'four', 'five', 'six'][n - 1] || n},`, vConfirmAsk: (n) => `If that is right, say "number ${['one', 'two', 'three', 'four', 'five', 'six'][n - 1] || n}" again, or "yes". To change it, say another number.`,
      vSaved: 'Answer saved.', vRetry: 'OK, that answer was not saved. Say "number" and the option again.',
      vNotUnderstood: 'Sorry, I did not understand. To hear the question again, say "again". Otherwise, say "number" followed by the option.', vNotHeard: 'I did not hear anything. Please say it again.',
      vSkipped: 'Question skipped. You can answer it later by touch or voice.', vStopped: 'Voice answering stopped.',
      vSubmitAsk: 'All questions are answered. Submit the test? Say "yes" or "no".',
      vMissing: (l) => `These questions are not answered yet: ${l}.`,
      vNotSubmitted: 'The test is not submitted yet. Press Submit, or take the test by voice again.',
      vWrong: (n) => `Question ${n} was wrong. The right answer is`, vAllRight: 'All answers are right. Well done!',
      vNoMic: 'Microphone permission was not given. Allow the browser to use the microphone in phone settings.',
      vNone: 'This browser cannot take voice answers. Please use Chrome.',
      vBlocked: 'Offline speech recognition is not available on this phone. A teacher can turn on "online speech recognition" in Settings.',
      vNeedsNet: 'Speech recognition needs the internet right now. Please answer by touch.',
      offlineVoice: (k) => `Voice answers without internet (${k === 'en' ? 'English' : 'Hindi'} tests)`, offlineVoiceGet: (mb) => `Download (${mb} MB, once)`,
      offlineVoiceBusy: 'Downloading… this can take a few minutes. Keep this page open.',
      offlineVoiceReady: (k) => `Ready. Voice answers in ${k === 'en' ? 'English' : 'Hindi'} tests now work without the internet. The voice never leaves the phone.`,
      offlineVoiceRemove: 'Remove', offlineVoiceFailed: 'The download did not finish. Check the internet and try again.',
      offlineVoiceNeedsNet: 'The download needs the internet.',
      vVoskBroken: 'Offline speech recognition could not start. Remove it in Settings and download it again, or answer by touch.',
      vNoOffline: 'Speech recognition did not work without the internet on this phone. Download the offline speech language in the phone settings, or answer by touch.',
      vDownloading: 'The offline speech recognition file is downloading. Please try again in a minute or two.',
    },
  };

  // ---------- storage helpers ----------
  const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
  const save = (k, v) => localStorage.setItem(k, JSON.stringify(v));

  const settings = Object.assign({ ui: 'hi', scale: 1, contrast: false, rate: 0.9, level: null, learner: '', voiceOnline: false },
    load(KEYS.settings, {}));
  const t = (k, ...a) => {
    const v = (STR[settings.ui] || STR.en)[k] ?? STR.en[k] ?? k;
    return typeof v === 'function' ? v(...a) : v;
  };
  // Spoken quiz prompts use the quiz's language, so a question is read with one voice
  // (switching voices back and forth makes Chrome on macOS stall).
  const tIn = (lang, k, ...a) => {
    const v = (STR[String(lang).split('-')[0]] || {})[k];
    return v == null ? t(k, ...a) : typeof v === 'function' ? v(...a) : v;
  };

  // ---------- DOM helpers ----------
  const $ = (id) => document.getElementById(id);
  const main = $('main');
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'class') el.className = v;
      else if (typeof v === 'boolean') el[k] = v;
      else el.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
    return el;
  }
  function show(...nodes) {
    main.replaceChildren(...nodes);
    fitFormulas(main);
    main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
  function announce(msg) {
    const live = $('live');
    live.textContent = '';
    setTimeout(() => { live.textContent = msg; }, 50);
  }
  const fmtBytes = (n) => (!n ? '—' : n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1048576).toFixed(1)} MB`);
  const backLink = (href = '#/') => h('a', { class: 'btn', href }, `← ${t('back')}`);
  const showError = (msg) => show(h('p', { class: 'error', role: 'alert' }, msg), h('div', { class: 'row' }, backLink()));

  // ---------- pack helpers ----------
  const packDir = (id) => new URL(`packs/${id}/`, BASE);
  const packUrl = (id) => new URL('pack.json', packDir(id));
  const fresh = (u) => { const x = new URL(u); x.searchParams.set('fresh', Date.now()); return x; };
  const getLibrary = () => load(KEYS.library, {});

  function assetUrl(id, rel) {
    if (typeof rel !== 'string' || !rel || rel.startsWith('/') || rel.includes('..') || rel.includes('\\') || /^[a-z]+:/i.test(rel)) {
      throw new Error(`bad asset path: ${rel}`);
    }
    const dir = packDir(id);
    const u = new URL(rel, dir);
    if (!u.href.startsWith(dir.href)) throw new Error(`asset outside pack: ${rel}`);
    return u;
  }

  function validatePack(p, id) {
    if (!p || p.schema !== 1 || p.id !== id || !Array.isArray(p.levels) || !p.levels.length || !Array.isArray(p.sections)) {
      throw new Error('invalid pack');
    }
  }

  /** Text fields are either a string or {levelId: text}. Returns the text and the level it came from. */
  function pick(field, level, pack) {
    if (field == null) return { value: '', level };
    if (typeof field === 'string') return { value: field, level: null }; // plain string = written in pack.lang
    if (field[level]) return { value: field[level], level };
    const fb = pack.levels.find((l) => field[l.id]);
    return fb ? { value: field[fb.id], level: fb.id } : { value: '', level };
  }
  const levelLang = (pack, level) => (pack.levels.find((l) => l.id === level) || {}).lang || pack.lang;
  // title, subject and "Class 7" in the language of a reading level (falls back to the pack's main language)
  function packHeader(pack, level) {
    const lang = levelLang(pack, level);
    const title = pack.titles?.[level] || pack.title;
    const subject = pack.subjects?.[level] || pack.subject;
    const grade = pack.grade && tIn(lang, pack.audience === 'diploma' ? 'semester' : 'grade', pack.grade);
    return { lang, title, meta: [subject, grade].filter(Boolean).join(' · ') };
  }
  // a library entry's (or pack's) title and subject in the app language: the reading level in that language
  // (the one being read, if it is in that language), else the pack's own title
  function uiHeader(p) {
    const lv = (p.levels || []).filter((l) => l.lang?.split('-')[0] === settings.ui);
    const id = (lv.find((l) => l.id === settings.level) || lv.find((l) => l.source !== 'simplified') || lv[0])?.id;
    return { title: (id && p.titles?.[id]) || p.title, subject: (id && p.subjects?.[id]) || p.subject || '',
      lang: id ? lv.find((l) => l.id === id).lang : p.lang };
  }
  const listInfo = (pack) => ({ titles: pack.titles || null, subjects: pack.subjects || null,
    levels: (pack.levels || []).map(({ id, lang, source }) => ({ id, lang, source })) });
  const currentLevel = (pack) =>
    pack.levels.some((l) => l.id === settings.level) ? settings.level : pack.defaultLevel || pack.levels[0].id;

  // Formulas: text holds {{f:ID}}; pack.formulas[ID] = {mathml, speech: {levelId: text}}. On screen the MathML is
  // rebuilt element by element from an allowlist (nothing else from the pack becomes markup); aloud, the speech text.
  const FREF = /\{\{f:([A-Za-z0-9_-]+)\}\}/g;
  const MML_NS = 'http://www.w3.org/1998/Math/MathML';
  const MML_EL = new Set(['math', 'mrow', 'mi', 'mn', 'mo', 'mtext', 'mspace', 'mfrac', 'msqrt', 'mroot', 'msub', 'msup',
    'msubsup', 'munder', 'mover', 'munderover', 'mtable', 'mtr', 'mtd', 'mstyle', 'mpadded', 'mphantom']);
  const MML_AT = new Set(['display', 'mathvariant', 'stretchy', 'fence', 'separator', 'lspace', 'rspace', 'linethickness',
    'columnalign', 'displaystyle', 'scriptlevel']);
  function formulaSpeech(pack, id, level) {
    const sp = pack.formulas?.[id]?.speech;
    if (!sp) return '';
    if (typeof sp === 'string') return sp;
    const lang = levelLang(pack, level);
    return sp[level] || sp[pack.levels.find((l) => l.lang === lang && sp[l.id])?.id] || Object.values(sp)[0] || '';
  }
  /** text with every formula replaced by its words, for speech and for matching spoken answers */
  const spoken = (text, pack, level) => (text ? String(text).replace(FREF, (_, id) => formulaSpeech(pack, id, level)) : text);
  const mathCache = new Map();
  function mathNode(pack, id) { // a fresh copy of the formula's <math>, or null if it is missing or not allowed
    const key = `${pack.id}/${id}`;
    if (!mathCache.has(key)) {
      let out = null;
      const src = pack.formulas?.[id]?.mathml;
      if (typeof src === 'string') {
        const doc = new DOMParser().parseFromString(src, 'application/xml');
        const copy = (n) => {
          if (n.nodeType === 3) return document.createTextNode(n.nodeValue);
          if (n.nodeType !== 1 || !MML_EL.has(n.localName)) throw new Error(`not allowed: ${n.nodeName}`);
          const el = document.createElementNS(MML_NS, n.localName);
          for (const a of n.attributes) if (MML_AT.has(a.localName)) el.setAttribute(a.localName, a.value);
          // a one-letter <mi> is drawn with special maths-italic characters, which many phone fonts lack (the
          // letter then vanishes): draw the plain letter and slant it with CSS instead
          if (n.localName === 'mi' && !el.hasAttribute('mathvariant') && [...n.textContent.trim()].length === 1) {
            el.setAttribute('mathvariant', 'normal');
            el.setAttribute('class', 'var');
          }
          for (const c of n.childNodes) if (c.nodeType !== 8) el.append(copy(c)); // comments dropped
          return el;
        };
        try {
          if (!doc.getElementsByTagName('parsererror').length && doc.documentElement.localName === 'math') out = copy(doc.documentElement);
        } catch { out = null; }
      }
      mathCache.set(key, out);
    }
    const m = mathCache.get(key);
    return m && m.cloneNode(true);
  }
  // A formula wider than the screen is drawn smaller (down to 70%); if it still doesn't fit, it is broken into
  // lines before each further "=" (and between two formulas side by side), as on a blackboard:
  //   i = 1/L ∫ v dt
  //     = i(0) + 1/L ∫ v dt
  function breakLines(m) {
    const top = m.children.length === 1 && m.firstElementChild.localName === 'mrow' ? m.firstElementChild : m;
    const kids = [...top.children];
    const isEq = (k) => k.localName === 'mo' && ['=', '≈', '⇒', '→'].includes(k.textContent.trim());
    const isGap = (k) => (k.localName === 'mtext' && !k.textContent.trim()) || k.localName === 'mspace';
    const rows = [[]];
    let seenEq = false;
    for (const k of kids) {
      if (isGap(k)) { if (rows.at(-1).length) { rows.push([]); seenEq = false; } continue; }
      if (isEq(k)) { if (seenEq && rows.at(-1).length) rows.push([]); seenEq = true; }
      rows.at(-1).push(k);
    }
    if (rows.length < 2) return false;
    const ns = (tag, ...c) => { const e = document.createElementNS(MML_NS, tag); e.append(...c); return e; };
    const table = ns('mtable', ...rows.filter((r) => r.length).map((r) => ns('mtr', ns('mtd', ns('mrow', ...r)))));
    table.setAttribute('columnalign', 'left');
    top.replaceChildren(table);
    return true;
  }
  function fitFormulas(root) {
    requestAnimationFrame(() => {
      for (const f of root.querySelectorAll('.formula')) {
        const m = f.querySelector('math');
        if (!m) continue;
        m.style.fontSize = '';
        const over = () => f.scrollWidth > f.clientWidth + 1; // (block formulas are as wide as the box: measure the content)
        if (!f.clientWidth || !over()) continue;
        m.style.fontSize = `${Math.max(0.7, (f.clientWidth - 2) / f.scrollWidth)}em`;
        if (over() && breakLines(m)) {
          m.style.fontSize = '';
          if (over()) m.style.fontSize = `${Math.max(0.7, (f.clientWidth - 2) / f.scrollWidth)}em`;
        }
      }
    });
  }
  window.addEventListener('resize', () => fitFormulas(main));

  /** text as nodes for display: strings, with each {{f:ID}} as MathML labelled with its words */
  function rich(text, pack, level) {
    if (!text) return [];
    const out = [];
    let last = 0;
    for (const m of String(text).matchAll(FREF)) {
      if (m.index > last) out.push(text.slice(last, m.index));
      const words = formulaSpeech(pack, m[1], level);
      const math = mathNode(pack, m[1]);
      if (math) {
        math.setAttribute('aria-label', words); // screen readers get the same words the app speaks
        out.push(h('span', { class: 'formula' }, math));
      } else out.push(h('span', { class: 'formula' }, words || m[0]));
      last = m.index + m[0].length;
    }
    if (last < text.length) out.push(text.slice(last));
    return out;
  }

  async function getCachedPack(id) {
    const r = await caches.match(packUrl(id));
    return r ? r.json() : null;
  }

  async function downloadPack(id, onProgress) {
    if (!ID_RE.test(id)) throw new Error('bad pack id');
    const metaRes = await fetch(fresh(packUrl(id)), { cache: 'no-store' });
    if (!metaRes.ok) throw new Error(`pack.json ${metaRes.status}`);
    const pack = await metaRes.clone().json();
    validatePack(pack, id);

    const files = (pack.files || []).map((f) => assetUrl(id, f));
    const cacheName = `pack-${id}`;
    await caches.delete(cacheName);
    const cache = await caches.open(cacheName);
    let done = 0;
    for (const u of files) {
      const r = await fetch(fresh(u), { cache: 'no-store' });
      if (!r.ok) throw new Error(`${u.pathname} ${r.status}`);
      await cache.put(u, r);
      onProgress?.(++done / (files.length + 1));
    }
    await cache.put(packUrl(id), metaRes); // written last: its presence means the pack is complete
    onProgress?.(1);

    const lib = getLibrary();
    lib[id] = { id, title: pack.title, lang: pack.lang, subject: pack.subject || '', grade: pack.grade || '', audience: pack.audience || '',
      ...listInfo(pack),
      version: pack.version, bytes: pack.bytes || 0, savedAt: Date.now() };
    save(KEYS.library, lib);
    navigator.storage?.persist?.().catch(() => {});
    return pack;
  }

  // One QR code for many chapters: …/?packs=<id>,<id>,… downloads each one that is missing or out of date.
  async function downloadMany(ids) {
    const lib = getLibrary();
    let index = [];
    try {
      const r = await fetch(fresh(new URL('packs/index.json', BASE)), { cache: 'no-store' });
      if (r.ok) index = (await r.json()).packs || [];
    } catch { /* offline: whatever is already saved stays */ }
    const latest = new Map(index.map((p) => [p.id, p.version]));
    const todo = ids.filter((id) => !lib[id] || !latest.has(id) || lib[id].version < latest.get(id));
    const title = h('h1', {}), bar = h('progress', { max: '1', value: '0', 'aria-label': t('downloading') });
    let failed = 0;
    for (const [i, id] of todo.entries()) {
      title.textContent = t('downloadingN', i + 1, todo.length);
      if (i === 0) show(title, bar);
      announce(title.textContent);
      try {
        await downloadPack(id, (f) => { bar.value = (i + f) / todo.length; });
      } catch (err) {
        console.error(id, err);
        failed++;
      }
    }
    location.hash = '#/';
    await route();
    const saved = ids.filter((id) => getLibrary()[id]).length;
    const msg = failed ? t('failedN', failed) : t('savedN', saved);
    announce(msg);
    main.prepend(h('p', { class: failed ? 'error' : 'card', role: 'status' }, msg));
  }

  async function downloadWithUI(id) {
    const bar = h('progress', { max: '1', value: '0', 'aria-label': t('downloading') });
    show(h('h1', {}, t('downloading')), bar);
    try {
      const pack = await downloadPack(id, (f) => { bar.value = f; });
      announce(t('downloaded'));
      return pack;
    } catch (err) {
      console.error(err);
      showError(t('downloadFailed'));
      return null;
    }
  }

  async function loadPack(id) {
    const cached = await getCachedPack(id);
    if (cached) return cached;
    if (!navigator.onLine) { showError(t('notOffline')); return null; }
    return downloadWithUI(id);
  }

  async function removePack(id) {
    if (!confirm(t('removeConfirm'))) return;
    await caches.delete(`pack-${id}`);
    const lib = getLibrary();
    delete lib[id];
    save(KEYS.library, lib);
    renderLibrary();
  }

  // ---------- audio: pre-recorded file if the pack has one, else on-device TTS ----------
  let playToken = 0;
  let currentAudio = null;
  let activeRec = null; // speech recognition in progress (voice answers)

  function setPlaying(on) {
    $('player').hidden = !on;
    $('player-stop').textContent = t('stop');
  }
  function stopSpeech() {
    playToken++;
    if (activeRec) { try { activeRec.abort(); } catch { /* already stopped */ } activeRec = null; }
    if ('speechSynthesis' in window) speechSynthesis.cancel();
    if (currentAudio) { currentAudio.pause(); currentAudio.dispatchEvent(new Event('ended')); }
    setPlaying(false);
  }
  function voicesReady() {
    const v = speechSynthesis.getVoices();
    if (v.length) return Promise.resolve(v);
    return new Promise((res) => {
      const done = () => res(speechSynthesis.getVoices());
      speechSynthesis.addEventListener('voiceschanged', done, { once: true });
      setTimeout(done, 1500);
    });
  }
  function findVoice(voices, lang) {
    const norm = (s) => s.toLowerCase().replace('_', '-');
    const want = norm(lang);
    const base = want.split('-')[0];
    const exact = voices.filter((v) => norm(v.lang) === want);
    const near = voices.filter((v) => norm(v.lang) !== want && norm(v.lang).split('-')[0] === base);
    const byLocal = (a, b) => Number(b.localService) - Number(a.localService); // prefer offline voices
    return [...exact.sort(byLocal), ...near.sort(byLocal)][0] || null;
  }
  const sentences = (text) => text.split(/(?<=[।.!?])\s+/).map((s) => s.trim()).filter(Boolean);
  // Chrome's online voices stop mid-utterance after ~15 s: keep each utterance short by also splitting long
  // sentences at commas / dashes, then at spaces.
  function speechChunks(text, max = 90) {
    const out = [];
    for (const sent of sentences(text)) {
      if (sent.length <= max) { out.push(sent); continue; }
      let cur = '';
      for (const part of sent.split(/(?<=[,;:—–])\s+|\s+(?=[—–-]\s)/)) {
        for (const word of part.length > max ? part.split(/\s+/) : [part]) {
          if (cur && cur.length + word.length + 1 > max) { out.push(cur); cur = word; } else cur = cur ? `${cur} ${word}` : word;
        }
      }
      if (cur) out.push(cur);
    }
    return out;
  }
  const endSentence = (s) => (/[।.?!]\s*$/.test(s) ? s : `${s}।`);
  let startSeen = false; // has this browser ever fired onstart? (if not, "never started" can't be detected)
  const liveUtterances = new Set(); // keep references: Chrome can garbage-collect a queued utterance and drop it
  const sleepMs = (ms) => new Promise((r) => setTimeout(r, ms));

  // Speech engines skip brackets, so "धारा (current)" is heard as "धारा current", two words with no link between
  // them. Read aloud, an English name in brackets after a Hindi word is said as "धारा, अंग्रेज़ी में current," and
  // a short symbol or abbreviation as "कूलॉम, चिह्न C,", another Hindi name as "यानी …". (On screen the brackets stay.)
  // A unit symbol after a number is said as the unit's name: "2 A" → "2 ऐम्पियर" / "2 amperes" (a voice would say
  // the letter "ए"). Only after a number, so quantity symbols ("V के लिए", "Engineer A") are still read as letters.
  const UNITS = {
    A: ['ऐम्पियर', 'ampere'], mA: ['मिलीऐम्पियर', 'milliampere'], kA: ['किलोऐम्पियर', 'kiloampere'], µA: ['माइक्रोऐम्पियर', 'microampere'],
    V: ['वोल्ट', 'volt'], mV: ['मिलीवोल्ट', 'millivolt'], kV: ['किलोवोल्ट', 'kilovolt'], µV: ['माइक्रोवोल्ट', 'microvolt'],
    W: ['वाट', 'watt'], mW: ['मिलीवाट', 'milliwatt'], kW: ['किलोवाट', 'kilowatt'], MW: ['मेगावाट', 'megawatt'],
    kWh: ['किलोवाट घंटा', 'kilowatt hour'], Wh: ['वाट घंटा', 'watt hour'],
    Ω: ['ओम', 'ohm'], kΩ: ['किलोओम', 'kilohm'], MΩ: ['मेगाओम', 'megohm'],
    J: ['जूल', 'joule'], kJ: ['किलोजूल', 'kilojoule'], C: ['कूलॉम', 'coulomb'], Hz: ['हर्ट्ज़', 'hertz'], kHz: ['किलोहर्ट्ज़', 'kilohertz'],
    F: ['फ़ैरड', 'farad'], µF: ['माइक्रोफ़ैरड', 'microfarad'], H: ['हेनरी', 'henry'], mH: ['मिलीहेनरी', 'millihenry'],
  };
  const UNIT_RE = new RegExp(`(\\d+(?:[.,]\\d+)*)[ \u00a0]?(${Object.keys(UNITS).sort((a, b) => b.length - a.length).join('|').replace(/µ/g, '[µμ]')})(?![\\p{L}\\p{N}])`, 'gu');
  const sayUnits = (text, hi) => text.replace(UNIT_RE, (_, n, u) => {
    const [h, e] = UNITS[u.replace('μ', 'µ')];
    const plural = /hertz$/.test(e) ? e : e.replace(/y$/, 'ie') + 's'; // volts, kilowatt hours, henries, hertz
    return `${n} ${hi ? h : n === '1' ? e : plural}`;
  }).replace(/Ω/g, hi ? 'ओम' : 'ohm'); // Ω on its own is always the unit

  function forListening(text, lang) {
    if (!lang?.startsWith('hi')) return lang?.startsWith('en') ? sayUnits(text, false) : text;
    return sayUnits(text.replace(/([\u0900-\u097F][\u0900-\u097F\u200c\u200d]*)\s*\(([^()\u0900-\u097F]*[A-Za-zΩ][^()\u0900-\u097F]*)\)/g,
      (_, hi, en) => {
        const parts = en.split(/\s*,\s*/).filter(Boolean);
        const said = parts.map((x) => (/^[A-Za-z0-9Ωµ°/.+−-]{1,4}$/.test(x) && !/^[a-z]{4}$/.test(x) ? `चिह्न ${x}` : `अंग्रेज़ी में ${x}`));
        return `${hi}, ${said.join(', ')},`;
      })
      // another Hindi name for the same thing: "नवोद्भिद (सैपलिंग)" → "नवोद्भिद, यानी सैपलिंग,"
      .replace(/([\u0900-\u097F][\u0900-\u097F\u200c\u200d]*)\s*\(([\u0900-\u097F\u200c\u200d\s]+)\)/g, '$1, यानी $2,')
      .replace(/,(\s*[।.?!,;:])/g, '$1'), true); // no comma right before a full stop; then units, after the bracket rule
  }

  // After the offline pack (getUserMedia) closes the mic, the next speech starts with a silent warm-up (see speakNow).
  // (A fixed wait after the mic, up to 1.2 s, didn't help on the phone and was removed.)
  let warmAfterMic = false;

  // Android powers the speaker output down when nothing plays, and the first ~0.3 s of sound after a silence is lost
  // while it wakes: the first word of the reply after the mic (or of any speech after a pause) is never heard.
  // Waiting longer doesn't help (the output only sleeps deeper). So while the app speaks, an inaudible hum (noise at
  // about -80 dB, not digital zero, so nothing treats it as silence) plays through Web Audio to keep the output awake,
  // and speech starts only once it has had time to wake. The hum stops a few seconds after speech, and before the mic opens.
  const IS_ANDROID = /Android/i.test(navigator.userAgent);
  const WAKE_MS = 500;
  let hum = null; // {ctx, idle: timer}
  async function wakeOutput() {
    if (!IS_ANDROID) return;
    if (hum) { clearTimeout(hum.idle); hum.idle = null; if (hum.ctx.state !== 'suspended') return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    try {
      if (!hum) {
        const ctx = new AC();
        const buf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
        const d = buf.getChannelData(0);
        for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 1e-4;
        const src = ctx.createBufferSource();
        src.buffer = buf; src.loop = true;
        src.connect(ctx.destination); src.start();
        hum = { ctx, idle: null };
      }
      await Promise.race([hum.ctx.resume?.(), sleepMs(300)]);
      console.info('[speech] waking the audio output');
      await sleepMs(WAKE_MS);
    } catch (e) { console.info('[speech] could not keep the audio output awake:', e?.message || e); hum = null; }
  }
  function stopHum() {
    if (!hum) return;
    clearTimeout(hum.idle);
    try { hum.ctx.close?.(); } catch { /* already closed */ }
    hum = null;
  }
  function idleOutput() { if (hum && !hum.idle) hum.idle = setTimeout(stopHum, 4000); }

  async function speakText(text, lang, token) {
    if (!('speechSynthesis' in window)) return false;
    await wakeOutput();
    try { return await speakNow(text, lang, token); } finally { idleOutput(); }
  }
  async function speakNow(text, lang, token) {
    text = forListening(text, lang);
    const voices = await voicesReady();
    const voice = findVoice(voices, lang);
    if (!voice && voices.length) return false;
    const chunks = speechChunks(text);
    const isAndroid = IS_ANDROID;
    console.info('[speech]', lang, '→', voice ? `${voice.name} (${voice.localService ? 'on-device' : 'online'})` : 'default voice', '|', chunks.length, 'parts');
    // One try of one chunk. Resolves 'ok', or 'nostart' if the engine never began it (seen in Chrome on macOS
    // right after the microphone was used: the utterance just sits in the queue). A chunk that never started is
    // re-queued once, so no words are lost.
    // An on-device voice on a computer starts within a few hundred ms, so a part that hasn't started after 0.7 s is
    // stuck (Chrome on macOS) and is said again. Online voices and Android can be slow to start: they get 2 s.
    const noStartMs = !isAndroid && voice?.localService ? 700 : 2000;
    const sayChunk = (chunk, n, retry, volume = 1) => new Promise((res) => {
      const u = new SpeechSynthesisUtterance(chunk);
      let done = false, began = false;
      const finish = (v = 'ok') => { if (done) return; done = true; liveUtterances.delete(u); clearInterval(poll); res(v); };
      u.lang = lang;
      if (voice) u.voice = voice;
      u.rate = settings.rate;
      u.volume = volume;
      u.onstart = () => { began = true; startSeen = true; };
      u.onend = () => finish();
      u.onerror = (e) => { if (!done) console.info('[speech] part', n + 1, 'error:', e.error); finish(); };
      liveUtterances.add(u);
      speechSynthesis.speak(u);
      // Some Android builds never fire onend: after the expected time, finish only once the engine is
      // really quiet, so the next sentence (or the microphone) never cuts this one off.
      const started = Date.now(), expected = 1500 + (chunk.length * 120) / settings.rate;
      let lastKick = started;
      const poll = setInterval(() => {
        const now = Date.now(), waited = now - started;
        if (token !== playToken) return finish();
        // never started (only judged once this browser has shown it fires onstart): clear and re-queue it
        if (!began && !retry && startSeen && waited > noStartMs) {
          console.info('[speech] part', n + 1, 'did not start; retrying');
          done = true; liveUtterances.delete(u); clearInterval(poll); speechSynthesis.cancel();
          return setTimeout(() => res('nostart'), 80);
        }
        // stuck: started but onend never came (Chrome on macOS), or never started on the retry. `expected` is
        // already generous (120 ms a character), so a started part is surely finished 1 s after it.
        if (waited > (began ? expected + 1000 : Math.max(5000, 2 * expected))) {
          console.info('[speech] part', n + 1, began ? 'no end event; moving on after' : 'stuck; skipped after', Math.round(waited / 1000), 's');
          speechSynthesis.cancel();
          return setTimeout(finish, 80);
        }
        if (waited > expected && !speechSynthesis.speaking && !speechSynthesis.pending) { console.info('[speech] part', n + 1, 'ended without onend'); return finish(); }
        // Chrome desktop's online voices go silent after ~15 s; pause/resume keeps them going (not on Android, where it breaks speech)
        if (!isAndroid && voice && !voice.localService && now - lastKick > 10000 && speechSynthesis.speaking) {
          lastKick = now; speechSynthesis.pause(); speechSynthesis.resume();
        }
      }, 250);
    });
    // After the offline pack's mic, Android fades the speech engine's sound in: the first fraction of a second is
    // barely heard, however long we wait. So a short phrase is spoken first at almost no volume to use up the fade-in;
    // the reply follows straight after, at full volume.
    if (warmAfterMic && IS_ANDROID && token === playToken) {
      warmAfterMic = false;
      console.info('[speech] warm-up after the offline mic');
      await sayChunk(lang?.startsWith('hi') ? 'ठीक है।' : 'Okay.', -1, true, 0.01);
    }
    for (const [n, chunk] of chunks.entries()) {
      if (token !== playToken) return true;
      if ((await sayChunk(chunk, n, false)) === 'nostart' && token === playToken) await sayChunk(chunk, n, true);
    }
    return true;
  }

  async function playAudio(url, token) {
    await wakeOutput();
    try { await playFile(url, token); } finally { idleOutput(); }
  }
  async function playFile(url, token) {
    const r = (await caches.match(url)) || (await fetch(url));
    const src = URL.createObjectURL(await r.blob()); // blob URL avoids range-request issues with cached media
    const a = new Audio(src);
    a.playbackRate = settings.rate / 0.9;
    currentAudio = a;
    await new Promise((res) => { a.onended = a.onerror = res; if (token === playToken) a.play().catch(res); else res(); });
    URL.revokeObjectURL(src);
    if (currentAudio === a) currentAudio = null;
  }

  /** items: [{text, lang, audio?: URL, el?: Element}] */
  async function playSequence(items) {
    stopSpeech();
    const token = ++playToken;
    setPlaying(true);
    await sleepMs(60); // Chrome can drop an utterance spoken immediately after cancel()
    for (const it of items) {
      if (token !== playToken) break;
      it.el?.classList.add('reading');
      it.el?.scrollIntoView({ block: 'nearest' });
      try {
        if (it.audio) await playAudio(it.audio, token);
        else if (!(await speakText(it.text, it.lang, token))) { announce(t('noVoice')); alert(t('noVoice')); break; }
      } finally {
        it.el?.classList.remove('reading');
      }
    }
    if (token !== playToken) return false; // stopped or replaced
    setPlaying(false);
    return true;
  }

  // ---------- voice answers (speech recognition) ----------
  // On-device recognition is used when the browser offers it (Chrome's processLocally). Otherwise the browser's
  // online service (audio goes to Google) is used only if a teacher turned on settings.voiceOnline.
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const NUMBERS = [
    ['1', '१', 'एक', 'पहला', 'पहली', 'पहले', 'one', 'first', 'वन', 'a', 'ए'],
    ['2', '२', 'दो', 'दूसरा', 'दूसरी', 'दूसरे', 'two', 'second', 'टू', 'b', 'बी'],
    ['3', '३', 'तीन', 'तीसरा', 'तीसरी', 'तीसरे', 'three', 'third', 'थ्री', 'c', 'सी'],
    ['4', '४', 'चार', 'चौथा', 'चौथी', 'चौथे', 'four', 'fourth', 'फोर', 'फ़ोर', 'd', 'डी'],
    ['5', '५', 'पाँच', 'पांच', 'पांचवा', 'पाँचवाँ', 'five', 'fifth', 'फाइव', 'e', 'ई'],
  ];
  // How phone recognisers often write a number said on its own: romanised Hindi, near-misses, English homophones.
  // Accepted only when it is the whole answer (after fillers), since several are ordinary words ("तो", "to", "for").
  const NUMBERS_ALONE = [
    ['ek', 'aek', 'इक', 'ऐक', 'एग', 'won', 'van', 'wan', 'वान', '1st'],
    ['do', 'doo', 'dho', 'तो', 'दों', 'दौ', 'डू', 'दु', 'दू', 'to', 'too', 'tu', 'टु', 'तू', '2nd'],
    ['teen', 'tin', 'tīn', 'टीन', 'तिन', 'तीं', 'तीन्', 'थीन', 'tree', 'free', 'ट्री', '3rd'],
    ['char', 'chaar', 'chār', 'चर', 'चाऱ', 'छार', 'चारो', 'for', 'fore', 'फॉर', 'फ़ॉर', 'फोर्', '4th'],
    ['panch', 'paanch', 'पंच', 'पान्च', 'fiv', '5th'],
  ];
  const WORDS = {
    yes: ['हाँ', 'हां', 'हा', 'हाँजी', 'जी', 'सही', 'ठीक', 'yes', 'yeah', 'haan', 'han', 'ok', 'okay', 'right', 'correct', 'ओके', 'यस', 'येस', 'एस'],
    no: ['नहीं', 'नही', 'नहि', 'ना', 'no', 'nahi', 'nahin', 'wrong', 'गलत', 'बदलो', 'नो'],
    repeat: ['दोबारा', 'दुबारा', 'दोबरा', 'दुबरा', 'दोहराओ', 'दोहराइए', 'फिर', 'again', 'repeat', 'रिपीट', 'अगेन'],
    skip: ['अगला', 'छोड़ो', 'छोड़ें', 'छोड़ दो', 'next', 'skip', 'आगे', 'नेक्स्ट', 'स्किप'],
    stop: ['रुको', 'रुकिए', 'रोको', 'बंद', 'बस', 'stop', 'स्टॉप'],
  };
  const vnorm = (s) => String(s).normalize('NFC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim();
  const NUMBER_FILLER = new Set(['विकल्प', 'नंबर', 'नम्बर', 'नमबर', 'ऑप्शन', 'ऑप्सन', 'ओप्शन', 'आप्शन', 'option', 'number', 'no',
    'उत्तर', 'जवाब', 'answer', 'है', 'हैं', 'का', 'वाला', 'वाली', 'मेरा', 'my', 'is', 'the']);

  function similarity(a, b) { // Dice coefficient on character bigrams
    const grams = (s) => { const m = new Map(); for (let i = 0; i < s.length - 1; i++) { const g = s.slice(i, i + 2); m.set(g, (m.get(g) || 0) + 1); } return m; };
    const A = grams(a.replace(/\s/g, '')), B = grams(b.replace(/\s/g, ''));
    let hit = 0, n = 0;
    for (const [g, c] of A) { hit += Math.min(c, B.get(g) || 0); n += c; }
    for (const c of B.values()) n += c;
    return n ? (2 * hit) / n : 0;
  }

  /** Turn what the student said into {kind: 'choice', index} | {kind: 'yes'|'no'|'repeat'|'skip'|'stop'} | null. */
  function parseUtterance(alts, options = []) {
    const opts = options.map(vnorm);
    for (const raw of alts) {
      const text = vnorm(raw);
      if (!text) continue;
      const toks = text.split(' ');
      // 1. the option's own words, said (almost) exactly
      const exact = opts.findIndex((o) => o && (o === text || similarity(o, text) >= 0.85));
      if (exact >= 0) return { kind: 'choice', index: exact };
      // 2. commands ("no 2" / "नंबर दो" is an option number, not "no")
      const numberish = (w) => NUMBERS.some((n) => n.includes(w)) || NUMBERS_ALONE.some((n) => n.includes(w));
      for (const kind of ['stop', 'repeat', 'skip', 'no', 'yes']) {
        if (kind === 'no' && toks.length === 2 && ['no', 'नो'].includes(toks[0]) && numberish(toks[1])) continue;
        if (WORDS[kind].some((w) => (w.includes(' ') ? text.includes(w) : toks.includes(w)))) {
          if (kind === 'yes' && toks.length > 3) continue; // "हाँ" inside a longer answer is not a confirmation
          return { kind };
        }
      }
      // 3. an option number ("दो", "विकल्प तीन", "second"); letters only when said on their own
      const content = toks.filter((w) => !NUMBER_FILLER.has(w));
      const found = new Set();
      content.forEach((w) => NUMBERS.forEach((names, j) => {
        if (j >= options.length) return;
        if (names.includes(w) && (w.length > 1 || content.length === 1)) found.add(j);
      }));
      if (found.size === 1 && content.length <= 3) return { kind: 'choice', index: [...found][0] };
      if (content.length === 1) { // a number said on its own, written loosely by the recogniser
        const j = NUMBERS_ALONE.findIndex((names) => names.includes(content[0]));
        if (j >= 0 && j < options.length) return { kind: 'choice', index: j };
      }
      // 4. close enough to one option's words
      const scores = opts.map((o) => similarity(o, text)).map((v, j) => [v, j]).sort((x, y) => y[0] - x[0]);
      if (scores.length && scores[0][0] >= 0.6 && scores[0][0] - (scores[1]?.[0] ?? 0) >= 0.15) return { kind: 'choice', index: scores[0][1] };
      // 5. a slightly misheard command said on its own ("दोबरा", "रुकों"): one letter or vowel sign off
      if (toks.length <= 2) {
        for (const kind of ['stop', 'repeat', 'skip']) {
          if (WORDS[kind].some((w) => w.length >= 4 && !w.includes(' ') && toks.some((x) => editDistance(x, w) <= 1))) return { kind };
        }
      }
    }
    return null;
  }
  function editDistance(a, b) {
    a = [...a]; b = [...b];
    if (Math.abs(a.length - b.length) > 1) return 2;
    let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i];
      for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      prev = cur;
    }
    return prev[b.length];
  }

  /** 'local' | 'online' | 'offline-try' | 'blocked' | 'downloading' | 'none'
   *  offline-try: no internet, so the phone's own recogniser is tried (e.g. Android's downloaded offline language);
   *  with no network the audio cannot leave the phone. If the internet comes back, the consent rule applies again. */
  const vlog = (...a) => console.info('[voice]', ...a); // diagnostics for testers (DevTools → Console)
  const withTimeout = (promise, ms, fallback) => Promise.race([promise, sleepMs(ms).then(() => fallback)]);
  let installing = null;

  async function voiceSupport(lang) {
    if (voskInstalled(lang)) { vlog('offline voice pack for', lang); return 'vosk'; } // on the phone, no audio leaves it
    if (!SR) { vlog('no SpeechRecognition in this browser'); return 'none'; }
    let st = 'no-api';
    if (typeof SR.available === 'function') {
      try { st = await withTimeout(SR.available({ langs: [lang], processLocally: true }), 3000, 'timeout'); } catch (e) { st = `error: ${e?.message || e}`; }
    }
    vlog('on-device recognition for', lang, '→', st, '| online allowed:', !!settings.voiceOnline, '| online:', navigator.onLine);
    if (st === 'available') return 'local';
    if ((st === 'downloadable' || st === 'downloading') && typeof SR.install === 'function' && navigator.onLine && !installing) {
      // start the one-time model download in the background; never wait on it here
      installing = Promise.resolve().then(() => SR.install({ langs: [lang], processLocally: true }))
        .then((ok) => vlog('on-device model install →', ok), (e) => vlog('on-device model install failed:', e?.message || e))
        .finally(() => { installing = null; });
    }
    if (!navigator.onLine) return 'offline-try';
    if (settings.voiceOnline) return 'online';
    return st === 'downloadable' || st === 'downloading' ? 'downloading' : 'blocked';
  }

  // What the recogniser wrote, shown in the player bar for testers (hidden from screen readers; the app speaks its reply)
  const showHeard = (alts) => { const el = $('player-heard'); if (el) el.textContent = alts.length ? `“${alts[0]}”` : ''; };
  function listenOnce(lang, local, ms = 12000) {
    return new Promise((resolve) => {
      let done = false;
      const rec = new SR();
      const label = $('player-label');
      let timer = null, settle = null;
      // Always close the mic when done: Chrome's on-device recogniser can keep listening (and then hears our own
      // spoken reply through the speakers) even with continuous = false.
      const finish = (v) => {
        if (done) return; done = true; clearTimeout(timer); clearTimeout(settle);
        try { rec.abort(); } catch { /* ignore */ }
        label.textContent = '🔊'; if (activeRec === rec) activeRec = null; resolve(v);
      };
      const waitFor = (t) => { clearTimeout(timer); timer = setTimeout(() => { try { rec.abort(); } catch { /* ignore */ } finish({ error: 'no-speech' }); }, t); };
      label.textContent = '🎤'; // visible "listening" cue in the player bar
      rec.lang = lang;
      rec.interimResults = false;
      rec.continuous = false;
      rec.maxAlternatives = 5;
      if (local) rec.processLocally = true;
      rec.onresult = (e) => {
        const r = e.results[e.results.length - 1] || [];
        const alts = Array.from(r, (a) => a.transcript);
        showHeard(alts);
        if (r.isFinal !== false) { vlog('heard', alts); finish({ alts }); return; }
        // partial result (on-device Chrome sends these anyway): use it once the student pauses for 1.2 s
        clearTimeout(settle);
        settle = setTimeout(() => { vlog('heard (pause)', alts); finish({ alts }); }, 1200);
      };
      rec.onerror = (e) => { if (done) return; vlog('recognition error', e.error, e.message || ''); finish({ error: e.error || 'error' }); };
      rec.onend = () => finish({ error: 'no-speech' });
      // `ms` counts from when the microphone is actually on (start-up can take a second); once the student starts
      // speaking, wait up to 12 s more for the result instead of cutting them off.
      waitFor(ms + 3000);
      rec.onaudiostart = () => waitFor(ms);
      rec.onspeechstart = () => { vlog('speech detected'); waitFor(12000); };
      activeRec = rec;
      vlog('listening', { lang, processLocally: !!local });
      try { rec.start(); } catch (e) { vlog('start failed', e?.message || e); finish({ error: 'start' }); }
    });
  }

  // ---------- offline voice pack: Vosk (Apache 2.0) running in the page ----------
  // Hindi and Indian English packs. A teacher downloads each once in Settings. The library unpacks the model into IndexedDB, so it then works with no
  // internet, and no audio ever leaves the phone. It only listens for the answer words (numbers and commands).
  const VOSK = { hi: { model: 'voice/vosk-model-small-hi-0.22.tar.gz', mb: 42 }, en: { model: 'voice/vosk-model-small-en-in-0.4.tar.gz', mb: 36 } };
  const MIC_WORKLET = 'voice/mic-worklet.js'; // part of the app shell (sw.js), so it works offline for every pack
  const VOSK_JS = 'voice/vosk.js', VOSK_FILES = [VOSK_JS, 'voice/vosk-worker.js'], VOSK_CACHE = 'voice-v1';
  const VOSK_OK = !!(navigator.mediaDevices?.getUserMedia && window.WebAssembly && window.Worker
    && (window.AudioContext || window.webkitAudioContext) && 'indexedDB' in window);
  const vkey = (lang) => String(lang || '').split('-')[0];
  const voskInstalled = (lang) => VOSK_OK && !!VOSK[vkey(lang)] && !!load(KEYS.vosk, {})[vkey(lang)];
  const canVoice = (lang) => !!SR || voskInstalled(lang);
  const VOSK_GRAMMAR = {
    hi: JSON.stringify([
      ...['एक', 'दो', 'तीन', 'चार', 'पांच'].flatMap((n) => [n, `नंबर ${n}`, `विकल्प ${n}`, `ऑप्शन ${n}`]),
      'पहला', 'दूसरा', 'तीसरा', 'चौथा', 'दोबारा', 'दुबारा', 'फिर से', 'अगला', 'आगे', 'छोड़ो', 'रुको', 'रोको', 'बंद', 'बस',
      'हाँ', 'हां', 'जी', 'सही', 'सही है', 'ठीक है', 'नहीं', 'गलत', '[unk]',
    ]),
    en: JSON.stringify([ // Indian English model
      ...['one', 'two', 'three', 'four', 'five'].flatMap((n) => [n, `number ${n}`, `option ${n}`]),
      'first', 'second', 'third', 'fourth', 'again', 'repeat', 'next', 'skip', 'stop',
      'yes', 'yeah', 'okay', 'ok', 'right', 'correct', 'no', 'wrong', '[unk]',
    ]),
  };
  let voskScript = null;
  const voskModels = {};
  function voskLib() {
    if (window.Vosk) return Promise.resolve(window.Vosk);
    voskScript = voskScript || new Promise((res, rej) => {
      const el = document.createElement('script');
      el.src = new URL(VOSK_JS, BASE).href; // served from the voice cache when offline
      el.onload = () => (window.Vosk ? res(window.Vosk) : rej(new Error('Vosk not defined')));
      el.onerror = () => { voskScript = null; el.remove(); rej(new Error('vosk.js did not load')); };
      document.head.append(el);
    });
    return voskScript;
  }
  function voskModel(lang) {
    const k = vkey(lang);
    voskModels[k] = voskModels[k] || voskLib().then((V) => V.createModel(new URL(VOSK[k].model, BASE).href, -1)) // -1: warnings and errors only
      .catch((e) => { delete voskModels[k]; throw e; });
    return voskModels[k];
  }
  async function installVosk(lang) {
    const k = vkey(lang);
    try { await navigator.storage?.persist?.(); } catch { /* best effort: ask the browser not to evict it */ }
    const cache = await caches.open(VOSK_CACHE);
    for (const f of VOSK_FILES) { // cached for offline use; the service worker serves them from any cache
      const r = await fetch(fresh(new URL(f, BASE)), { cache: 'no-store' });
      if (!r.ok) throw new Error(`${f}: HTTP ${r.status}`);
      await cache.put(new URL(f, BASE).href, r);
    }
    await voskModel(lang); // the library downloads the model and unpacks it into IndexedDB
    save(KEYS.vosk, { ...load(KEYS.vosk, {}), [k]: VOSK[k].model });
    vlog('offline voice pack installed for', k);
  }
  async function removeVosk(lang) {
    const k = vkey(lang);
    const m = voskModels[k];
    delete voskModels[k];
    try { (await m)?.terminate(); } catch { /* not loaded */ }
    const rest = { ...load(KEYS.vosk, {}) };
    delete rest[k];
    save(KEYS.vosk, rest);
    if (!Object.keys(rest).length) { await caches.delete(VOSK_CACHE); try { indexedDB.deleteDatabase('/vosk'); } catch { /* ignore */ } }
  }

  /** Listen once with the offline pack. Same results as listenOnce: {alts} or {error}. */
  async function listenVosk(lang, ms = 12000) {
    let model, stream;
    try { model = await voskModel(lang); } catch (e) { vlog('offline voice pack did not load:', e?.message || e); return { error: 'vosk-load' }; }
    try {
      // No echo cancellation: on Android it puts the phone in call audio mode, and when the mic closes the sound comes
      // back slowly, so the first part of the reply is barely heard. Nothing plays while the mic is open, so there is
      // no echo to cancel.
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      try { const st = stream.getAudioTracks?.()[0]?.getSettings?.(); if (st) vlog('mic settings', { echoCancellation: st.echoCancellation, noiseSuppression: st.noiseSuppression }); } catch { /* ignore */ }
    } catch (e) { vlog('microphone:', e?.name || e); return { error: e?.name === 'NotAllowedError' ? 'not-allowed' : 'audio-capture' }; }
    const label = $('player-label');
    const ac = new (window.AudioContext || window.webkitAudioContext)();
    ac.resume?.();
    // Mic audio reaches the recogniser through an AudioWorklet (on the audio thread); ScriptProcessor only where
    // the browser has no AudioWorklet.
    let tap = null;
    if (ac.audioWorklet && window.AudioWorkletNode) {
      try {
        await ac.audioWorklet.addModule(new URL(MIC_WORKLET, BASE).href);
        tap = new window.AudioWorkletNode(ac, 'mic-tap', { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
      } catch (e) { vlog('audio worklet failed, using ScriptProcessor:', e?.message || e); }
    }
    return new Promise((resolve) => {
      const rec = new model.KaldiRecognizer(ac.sampleRate, VOSK_GRAMMAR[vkey(lang)]);
      const src = ac.createMediaStreamSource(stream);
      const node = tap || ac.createScriptProcessor(4096, 1, 1);
      let done = false, timer = null, heardSome = false, onlyUnk = false;
      const finish = (v) => {
        if (done) return; done = true; clearTimeout(timer);
        try { src.disconnect(); node.disconnect(); } catch { /* ignore */ }
        if (tap) { tap.port.onmessage = null; try { tap.port.postMessage('stop'); } catch { /* ignore */ } }
        stream.getTracks().forEach((tr) => tr.stop()); // mic off between questions
        warmAfterMic = true;
        try { rec.remove(); } catch { /* ignore */ }
        try { ac.close?.(); } catch { /* ignore */ }
        label.textContent = '🔊'; if (activeRec === ctl) activeRec = null; resolve(v);
      };
      const ctl = { abort: () => finish({ error: 'aborted' }) };
      const waitFor = (t) => {
        clearTimeout(timer);
        timer = setTimeout(() => {
          if (!heardSome) return finish({ error: 'no-speech' });
          try { rec.retrieveFinalResult(); } catch { /* ignore */ }
          timer = setTimeout(() => finish(onlyUnk ? { alts: ['[unk]'] } : { error: 'no-speech' }), 1500);
        }, t);
      };
      rec.on('result', (m) => {
        const text = String(m.result?.text || '').trim();
        if (!text) return;
        showHeard([text]);
        if (text.split(/\s+/).every((w) => w === '[unk]')) { onlyUnk = true; return; } // not an answer word: keep listening
        vlog('heard (offline pack)', text);
        finish({ alts: [text] });
      });
      rec.on('partialresult', (m) => {
        const p = String(m.result?.partial || '').trim();
        if (!p) return;
        if (!heardSome) { heardSome = true; vlog('speech detected'); waitFor(12000); }
        showHeard([p]);
      });
      rec.on('error', (m) => { vlog('offline voice pack error:', m?.error); finish({ error: 'vosk' }); });
      const feed = (fn) => { if (!done) { try { fn(); } catch (e) { vlog('acceptWaveform failed:', e?.message || e); } } };
      if (tap) tap.port.onmessage = (ev) => feed(() => rec.acceptWaveformFloat(ev.data, ac.sampleRate));
      else node.onaudioprocess = (ev) => feed(() => rec.acceptWaveform(ev.inputBuffer));
      src.connect(node);
      node.connect(ac.destination); // keeps the node running; it outputs silence
      activeRec = ctl;
      label.textContent = '🎤';
      vlog('listening (offline pack)', { lang, sampleRate: ac.sampleRate, via: tap ? 'AudioWorklet' : 'ScriptProcessor' });
      waitFor(ms);
    });
  }

  let audioCtx = null;
  function beep() {
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      const o = audioCtx.createOscillator(), g = audioCtx.createGain();
      o.frequency.value = 880; g.gain.value = 0.15;
      o.connect(g).connect(audioCtx.destination);
      o.start(); o.stop(audioCtx.currentTime + 0.15);
    } catch { /* no Web Audio: skip the beep */ }
    return new Promise((r) => setTimeout(r, 250));
  }

  /**
   * Voice answering for a quiz. only = a question index (one question) or null (the whole test, then submit).
   * ctx: {quiz, qBoxes, quizLang, select(i, j), isAnswered(i), submit() → {score, wrong: [i]} | null}
   */
  async function runVoice(ctx, only = null, { auto = false } = {}) {
    // auto: started by 🔊 after reading the question; listen ~5 s once, remind about the buttons if silent
    const uiLang = STR[ctx.quizLang.split('-')[0]] ? ctx.quizLang : (settings.ui === 'hi' ? 'hi-IN' : 'en-IN');
    const t = (k, ...a) => tIn(uiLang, k, ...a); // shadow: every prompt in this run is spoken in uiLang
    setPlaying(true);
    const support = await voiceSupport(ctx.quizLang);
    vlog('mode', support);
    if (!['vosk', 'local', 'online', 'offline-try'].includes(support)) {
      if (auto) { await playSequence([{ text: t('vRespond'), lang: uiLang }]); return; } // no mic: just ask to choose
      const msg = t({ none: 'vNone', blocked: 'vBlocked', offline: 'vNeedsNet', downloading: 'vDownloading' }[support]);
      announce(msg);
      await playSequence([{ text: msg, lang: uiLang }]);
      return;
    }
    stopSpeech();
    const token = ++playToken;
    const alive = () => token === playToken;
    await sleepMs(60);
    setPlaying(true);
    let noVoice = false;
    const say = async (...parts) => { // parts: strings in the UI language, or [text, lang]
      for (const p of parts) {
        if (!alive() || noVoice) return;
        const [text, lang] = Array.isArray(p) ? p : [p, uiLang];
        if (!(await speakText(text, lang, token))) noVoice = true;
      }
    };
    const hear = async (ms) => {
      for (let i = 0; i < 40 && alive() && speechSynthesis.speaking; i++) await sleepMs(100); // never open the mic over speech
      await sleepMs(350); // the speakers can still be playing the last word after speaking turns false
      stopHum(); // nothing of ours playing while the mic is open
      await beep();
      if (!alive()) return { error: 'aborted' };
      if (support === 'offline-try' && navigator.onLine && !settings.voiceOnline) return { error: 'back-online' }; // consent rule again
      if (support === 'vosk') return listenVosk(ctx.quizLang, ms);
      let r = await listenOnce(ctx.quizLang, support === 'local', ms);
      // Chrome sometimes aborts a new recogniser while the previous one is still shutting down: start once more
      if (r.error === 'aborted' && alive()) { vlog('mic was closed by the browser; listening again'); await sleepMs(300); r = await listenOnce(ctx.quizLang, support === 'local', ms); }
      return r;
    };
    let autoWait = auto; // the first listen after 🔊 is a short, single wait
    const fatal = { 'vosk-load': 'vVoskBroken', vosk: 'vVoskBroken', 'audio-capture': 'vNoMic', 'back-online': 'vBlocked', 'not-allowed': 'vNoMic', 'service-not-allowed': support === 'local' ? 'vBlocked' : 'vNoMic', network: support === 'offline-try' ? 'vNoOffline' : 'vNeedsNet', 'language-not-supported': 'vBlocked' };
    const end = async (key) => { if (key) { announce(t(key)); await say(t(key)); } if (alive()) setPlaying(false); };

    const order = only != null ? [only] : ctx.quiz.map((_, i) => i).filter((i) => !ctx.isAnswered(i));
    let chained = false; // started on one question, then carried on to the next ones
    for (let k = 0; k < order.length; k++) {
      const i = order[k];
      if (k > 0 && ctx.isAnswered(i)) continue;
      if (k > 0) await sleepMs(600); // a short breath between questions
      const q = ctx.quiz[i], box = ctx.qBoxes[i];
      box.classList.add('listening');
      box.scrollIntoView({ block: 'nearest' });
      let justToldRules = false; // the rules already say how to repeat: don't say it again straight after
      if (i === order[0] && (only == null || !ctx.toldRules)) { // the rules: at the start of the whole test, and once per page otherwise
        ctx.toldRules = true;
        justToldRules = true;
        await say(t('voiceNumbersOnly'), t('vCommands'));
      }
      let tries = 0, reread = only == null || k > 0, outcome = null, lastChoice = null; // the 🎤 on one question: it was just heard, so only prompt
      if (!reread) await say(t(justToldRules ? 'vSayShort' : 'vSay'));
      while (alive() && !outcome) {
        if (reread) {
          await say(`${t('vQuestion')} ${i + 1}.`, [q.question, ctx.quizLang],
            ...(q.imageAlt ? [[endSentence(q.imageAlt), ctx.quizLang]] : []),
            ...q.options.flatMap((o, j) => (uiLang === ctx.quizLang
              ? [[`${t('vOption', j + 1)} ${endSentence(o)}`, ctx.quizLang]] // one utterance per option
              : [t('vOption', j + 1), [o, ctx.quizLang]])),
            t(justToldRules ? 'vSayShort' : 'vSay'));
          reread = false;
          justToldRules = false;
        }
        if (noVoice) break;
        const r = await hear(autoWait ? 5000 : undefined);
        if (!alive()) break;
        if (autoWait) {
          autoWait = false;
          if (r.error === 'no-speech' || r.error === 'aborted') { box.classList.remove('listening'); return end2(t('vRemind')); }
        }
        if (r.error) {
          if (fatal[r.error]) { box.classList.remove('listening'); return end(fatal[r.error]); }
          if (++tries >= 3) { outcome = 'skip'; break; }
          await say(t('vNotHeard'));
          continue;
        }
        let c = parseUtterance(r.alts, q.options);
        if (c?.kind === 'yes' && lastChoice != null) c = { kind: 'choice', index: lastChoice }; // "हाँ" after "फिर से बोलिए"
        if (c?.kind === 'no') { if (++tries >= 3) { outcome = 'skip'; break; } await say(t('vSay')); continue; }
        if (c?.kind === 'stop') { box.classList.remove('listening'); return end('vStopped'); }
        if (c?.kind === 'repeat') { reread = true; continue; }
        if (c?.kind === 'skip') { outcome = 'skip'; break; }
        while (c?.kind === 'choice' && alive()) { // confirm the choice
          const j = c.index;
          lastChoice = j;
          await say(t('vConfirm', j + 1), [q.options[j], ctx.quizLang], t('vConfirmAsk', j + 1));
          const r2 = await hear();
          if (!alive()) break;
          const c2 = r2.error ? null : parseUtterance(r2.alts, q.options);
          if (c2?.kind === 'yes' || (c2?.kind === 'choice' && c2.index === j)) {
            ctx.select(i, j);
            await say(t('vSaved'));
            outcome = 'answered';
          } else if (c2?.kind === 'choice') {
            c = c2; continue; // a different option: confirm that one
          } else if (c2?.kind === 'stop') {
            box.classList.remove('listening'); return end('vStopped');
          } else if (++tries >= 3) {
            outcome = 'skip';
          } else {
            await say(t('vRetry'));
          }
          break;
        }
        if (outcome || c?.kind === 'choice') continue;
        if (++tries >= 3) { outcome = 'skip'; break; }
        await say(t('vNotUnderstood'));
      }
      box.classList.remove('listening');
      if (noVoice) { announce(t('noVoice')); setPlaying(false); return; }
      if (!alive()) return;
      if (outcome === 'skip') await say(t('vSkipped'));
      if (only != null && k === 0 && outcome) { // answered (or skipped) the one question: read the next unanswered ones
        const n = ctx.quiz.length;
        for (let d = 1; d < n; d++) { const x = (i + d) % n; if (!ctx.isAnswered(x)) order.push(x); }
        chained = order.length > 1;
      }
    }
    if (!alive() || (only != null && !chained)) return end();

    const missing = ctx.quiz.map((_, i) => i).filter((i) => !ctx.isAnswered(i));
    if (missing.length) return end2(t('vMissing', missing.map((i) => i + 1).join(', ')));
    await say(t('vSubmitAsk'));
    const r = await hear();
    if (!alive()) return;
    const c = r.error ? null : parseUtterance(r.alts);
    if (c?.kind !== 'yes') return end('vNotSubmitted');
    const res = ctx.submit();
    if (!res) return end();
    await say(t('score', res.score, ctx.quiz.length));
    if (!res.wrong.length) await say(t('vAllRight'));
    for (const i of res.wrong) await say(t('vWrong', i + 1), [ctx.quiz[i].options[ctx.quiz[i].answer], ctx.quizLang]);
    return end();

    async function end2(msg) { announce(msg); await say(msg); if (alive()) setPlaying(false); }
  }

  // ---------- views ----------
  async function renderLibrary() {
    const lib = getLibrary();
    const items = Object.values(lib).sort((a, b) => b.savedAt - a.savedAt);
    backfillLibrary(lib, items);
    const list = items.length
      ? h('ul', { class: 'cards' }, items.map((p) => { const hd = uiHeader(p); return h('li', { class: 'card' },
          h('h3', { lang: hd.lang }, hd.title),
          h('p', { class: 'meta', lang: hd.lang }, [hd.subject, p.grade && t(p.audience === 'diploma' ? 'semester' : 'grade', p.grade), fmtBytes(p.bytes)].filter(Boolean).join(' · ')),
          h('div', { class: 'row' },
            h('a', { class: 'btn primary', href: `#/pack/${p.id}` }, t('open')),
            h('a', { class: 'btn', href: `#/quiz/${p.id}` }, t('quiz')),
            h('button', { class: 'btn', type: 'button', onclick: () => removePack(p.id) }, t('remove')))); }))
      : h('p', { class: 'empty' }, t('noChapters'));

    const avail = h('section', { 'aria-labelledby': 'avail-h', hidden: true });
    const storage = h('p', { class: 'meta' });
    show(h('h1', {}, t('myChapters')), list,
      h('div', { class: 'row' }, h('a', { class: 'btn', href: '#/results' }, t('results'))),
      avail, storage);

    navigator.storage?.estimate?.().then((e) => { storage.textContent = `${t('storage')}: ${fmtBytes(e.usage)}`; }).catch(() => {});
    if (navigator.onLine) loadAvailable(avail, lib);
  }

  // chapters saved before titles per language were kept in the library: read them from the saved pack, once
  let backfilling = false;
  async function backfillLibrary(lib, items) {
    const old = items.filter((p) => !p.levels);
    if (!old.length || backfilling) return;
    backfilling = true;
    try {
      for (const p of old) {
        const r = await caches.match(packUrl(p.id));
        if (r) Object.assign(lib[p.id], listInfo(await r.json()));
        else lib[p.id].levels = [];
      }
      save(KEYS.library, lib);
      if (!location.hash || location.hash === '#/') renderLibrary();
    } catch { /* keep the old titles */ } finally { backfilling = false; }
  }

  async function loadAvailable(container, lib) {
    try {
      const r = await fetch(fresh(new URL('packs/index.json', BASE)), { cache: 'no-store' });
      if (!r.ok) return;
      const all = (await r.json()).packs || [];
      const todo = all.filter((p) => ID_RE.test(p.id) && (!lib[p.id] || lib[p.id].version < p.version));
      if (!todo.length) return;
      container.replaceChildren(
        h('h2', { id: 'avail-h' }, t('available')),
        h('ul', { class: 'cards' }, todo.map((p) => h('li', { class: 'card' },
          h('h3', { lang: uiHeader(p).lang }, uiHeader(p).title),
          h('p', { class: 'meta' }, fmtBytes(p.bytes)),
          h('button', { class: 'btn primary', type: 'button', onclick: async () => {
            if (await downloadWithUI(p.id)) location.hash = `#/pack/${p.id}`;
          } }, lib[p.id] ? t('update') : t('download'))))));
      container.hidden = false;
    } catch { /* offline or no index: nothing to offer */ }
  }

  function renderPack(pack) {
    sessionStorage.setItem(`opened.${pack.id}`, String(Date.now())); // for time-on-chapter
    let level = currentLevel(pack);
    const sectionsBox = h('div', {});

    const levelNote = h('p', { class: 'hint level-note', role: 'status' });
    const levelBox = h('fieldset', {},
      h('legend', {}, t('level')),
      h('div', { class: 'levels' }, pack.levels.map((l) => h('label', { class: 'opt' },
        h('input', { type: 'radio', name: 'level', value: l.id, checked: l.id === level, onchange: () => {
          stopSpeech();
          level = settings.level = l.id;
          save(KEYS.settings, settings);
          drawLevelNote();
          drawHeader();
          drawSections();
          drawGlossary();
        } }),
        h('span', { lang: l.lang }, l.label)))),
      levelNote);
    function drawLevelNote() { // says plainly where the chosen level's text comes from
      const src = pack.levels.find((l) => l.id === level)?.source;
      levelNote.textContent = src ? t(`src_${src}`) : '';
      levelNote.hidden = !src;
    }

    const sectionItems = () => pack.sections.map((s) => {
      const txt = pick(s.text, level, pack);
      const lang = txt.level ? levelLang(pack, txt.level) : pack.lang;
      const audioRel = s.audio && s.audio[txt.level || level];
      const lv = txt.level || level;
      return { s, lv, shown: txt.value, text: spoken(txt.value, pack, lv), lang, audio: audioRel ? assetUrl(pack.id, audioRel) : null };
    });

    function drawSections() {
      const items = sectionItems();
      sectionsBox.replaceChildren(...items.map((it) => {
        const head = pick(it.s.heading, level, pack);
        const ex = it.s.example && pick(it.s.example, level, pack);
        const alt = it.s.imageAlt ? spoken(pick(it.s.imageAlt, level, pack).value, pack, it.lv) : '';
        const el = h('article', { class: 'section', id: `sec-${it.s.id}`, lang: it.lang },
          h('h2', {}, rich(head.value, pack, it.lv)),
          it.s.image && h('img', { class: 'q-img', src: assetUrl(pack.id, it.s.image).href, alt, loading: 'lazy' }),
          it.shown.split(/\n+/).map((para) => h('p', {}, rich(para, pack, it.lv))),
          ex && ex.value && h('p', { class: 'example' }, ex.value.split(/\n+/).flatMap((ln, k) => [k ? h('br', {}) : null, ...rich(ln, pack, it.lv)])),
          h('button', { class: 'btn small', type: 'button', lang: settings.ui,
            onclick: () => playSequence([{ ...it, text: spoken(`${head.value}। ${alt ? endSentence(alt) : ''} ${it.shown} ${ex ? ex.value : ''}`, pack, it.lv), el }]) },
            `🔊 ${t('listen')}`));
        it.el = el;
        return el;
      }));
      fitFormulas(sectionsBox);
      listenAll.onclick = () => playSequence(items.map((it) => {
        const alt = it.s.imageAlt ? pick(it.s.imageAlt, level, pack).value : ''; // the picture, described after the heading
        return { ...it, text: spoken(`${pick(it.s.heading, level, pack).value}। ${alt ? endSentence(alt) : ''} ${it.shown}`, pack, it.lv) };
      }));
    }

    const listenAll = h('button', { class: 'btn', type: 'button' }, `🔊 ${t('listenAll')}`);
    const glossary = (pack.glossary || []).length ? h('details', { class: 'card' }, h('summary', {}, t('glossary')), h('dl', { class: 'glossary' })) : null;
    function drawGlossary() { // in the reading level's language when the pack has it (glossary[i].tr[level])
      if (!glossary) return;
      const inLevel = pack.glossary.every((g) => g.tr?.[level]);
      const dl = glossary.querySelector('dl');
      dl.lang = inLevel ? levelLang(pack, level) : pack.lang;
      const fl = inLevel ? level : pack.levels.find((l) => l.lang === pack.lang && l.source !== 'simplified')?.id || level;
      dl.replaceChildren(...pack.glossary.flatMap((g) => {
        const e = inLevel ? g.tr[level] : g;
        return [h('dt', {}, rich(e.term, pack, fl)), h('dd', {}, rich(e.meaning, pack, fl))];
      }));
      fitFormulas(dl);
    }

    const titleEl = h('h1', {}), metaEl = h('p', { class: 'meta' });
    function drawHeader() { // follows the reading level
      const hd = packHeader(pack, level);
      titleEl.textContent = hd.title; titleEl.lang = hd.lang;
      metaEl.textContent = hd.meta; metaEl.lang = hd.lang;
    }
    show(
      titleEl,
      metaEl,
      h('div', { class: 'row page-top' }, backLink(), h('a', { class: 'btn primary', href: `#/quiz/${pack.id}` }, t('quiz'))), // Back always leftmost; same as at the bottom // same as at the bottom
      levelBox,
      h('div', { class: 'row' }, listenAll),
      sectionsBox,
      glossary,
      h('div', { class: 'row' }, backLink(), h('a', { class: 'btn primary', href: `#/quiz/${pack.id}` }, t('quiz'))),
    );
    drawLevelNote();
    drawHeader();
    drawSections();
    drawGlossary();
  }

  // Quiz languages: the pack's own quiz language, plus any reading level whose translation every question has
  // (quiz[i].tr[levelId] = {question, options, explanation, imageAlt}); same options in the same order.
  function quizVersions(pack) {
    const base = pack.quizLang || pack.lang;
    const out = [{ id: '', lang: base }];
    for (const l of pack.levels) {
      if (l.lang !== base && (pack.quiz || []).length && pack.quiz.every((q) => q.tr?.[l.id])) out.push({ id: l.id, lang: l.lang });
    }
    return out;
  }
  const LANG_NAME = { hi: 'हिंदी', en: 'English' };

  let quizState = null; // () => answers etc. of the test on screen, kept when the app language is switched
  function renderQuiz(pack, keep = null) {
    if (!keep && quizState?.packId === pack.id) keep = quizState.take();
    quizState = null;
    const versions = quizVersions(pack);
    const level = currentLevel(pack);
    // the questions follow the app language (like everything else); without a version in it, the reading level
    const chosen = versions.find((v) => v.lang.split('-')[0] === settings.ui)
      || versions.find((v) => v.id === level) || versions[0];
    const quiz = (pack.quiz || []).map((q) => (chosen.id ? { ...q, ...q.tr[chosen.id] } : q));
    // the level whose formula words fit the question language
    const fLevel = chosen.id || pack.levels.find((l) => l.lang === chosen.lang && l.source !== 'simplified')?.id
      || pack.levels.find((l) => l.lang === chosen.lang)?.id || level;
    const toWords = (x) => spoken(x, pack, fLevel), show_ = (x) => rich(x, pack, fLevel);
    const heard = quiz.map((q) => ({ ...q, question: toWords(q.question), options: q.options.map((o) => toWords(o)), // what is read aloud
      imageAlt: toWords(q.imageAlt), explanation: toWords(q.explanation) }));
    const startedAt = keep?.startedAt ?? Date.now();
    const quizLang = chosen.lang;
    const attempts = load(KEYS.attempts, []);
    const defaultMode = keep?.mode || (attempts.some((a) => a.packId === pack.id && a.mode === 'pre') ? 'post' : 'pre');

    const modeBox = h('fieldset', {}, h('legend', {}, t('testType')),
      ['pre', 'post', 'practice'].map((m) => h('label', { class: 'opt' },
        h('input', { type: 'radio', name: 'mode', value: m, checked: m === defaultMode }), h('span', {}, t(m)))));
    const learner = h('input', { type: 'text', id: 'learner', name: 'learner', maxlength: '12', autocomplete: 'off',
      inputmode: 'text', value: keep?.learner ?? (settings.learner || '') });
    // says plainly when the questions are an AI translation
    const langNote = chosen.id && h('p', { class: 'hint', lang: settings.ui },
      `${t('quizLanguage')}: ${LANG_NAME[chosen.lang.split('-')[0]] || chosen.lang} — ${t('aiTranslation')}`);

    const viaVoice = new Set(); // questions answered by voice (for the CSV "input" column)
    let voiceCtx = null;
    const qBoxes = heard.map((q, i) => {
      const shown = quiz[i];
      const fs = h('fieldset', { class: 'q', id: `q-${q.id}`, lang: quizLang, onchange: () => viaVoice.delete(i) },
        h('legend', {}, `${i + 1}. `, show_(shown.question)),
        q.image && h('img', { class: 'q-img', src: assetUrl(pack.id, q.image).href, alt: q.imageAlt || '', loading: 'lazy' }),
        h('button', { class: 'btn small', type: 'button', lang: settings.ui,
          onclick: async () => {
            const done = await playSequence([{ text: q.question, lang: quizLang, el: fs },
              ...(q.imageAlt ? [{ text: endSentence(q.imageAlt), lang: quizLang, el: fs }] : []), // the figure, described
              ...q.options.map((o, j) => ({ text: `${tIn(quizLang, 'vOption', j + 1)} ${endSentence(o)}`, lang: quizLang, el: fs }))]);
            if (!done) return;
            // then wait ~5 s for a spoken answer (or, without voice support, just ask to choose); prompts are spoken only
            if (canVoice(quizLang)) runVoice(voiceCtx, i, { auto: true });
            else playSequence([{ text: tIn(quizLang, 'vRespond'), lang: quizLang }]);
          } },
          `🔊 ${t('listen')}`),
        canVoice(quizLang) && h('button', { class: 'btn small voice', type: 'button', lang: settings.ui,
          onclick: () => runVoice(voiceCtx, i) }, `🎤 ${t('voiceAnswer')}`),
        q.options.map((o, j) => h('label', { class: 'opt' },
          h('input', { type: 'radio', name: `q${i}`, value: String(j) }), h('span', {}, show_(shown.options[j])))),
        h('p', { class: 'feedback', hidden: true }));
      return fs;
    });

    const resultBox = h('div', { role: 'status' });
    let lastResult = null;
    let voiceSubmitting = false;
    const form = h('form', { class: 'quiz', novalidate: true, onsubmit: (e) => {
      e.preventDefault();
      if (!voiceSubmitting) stopSpeech(); // a voice-driven submit keeps talking to read out the result
      const picks = quiz.map((_, i) => form.querySelector(`input[name="q${i}"]:checked`));
      const missing = picks.findIndex((p) => !p);
      if (missing >= 0) {
        announce(t('answerAll'));
        resultBox.replaceChildren(h('p', { class: 'error' }, t('answerAll')));
        qBoxes[missing].querySelector('input').focus();
        return;
      }
      let score = 0;
      quiz.forEach((q, i) => {
        const chosen = Number(picks[i].value);
        const ok = chosen === q.answer;
        if (ok) score++;
        qBoxes[i].classList.add(ok ? 'ok' : 'bad');
        const fb = qBoxes[i].querySelector('.feedback');
        fb.replaceChildren(
          h('span', { class: `verdict ${ok ? 'ok' : 'bad'}`, lang: settings.ui }, ok ? t('correct') : t('wrong')), ' ',
          !ok && [`${t('rightAnswer')}: `, ...show_(q.options[q.answer]), '. '],
          show_(q.explanation || ''));
        fb.hidden = false;
      });
      form.querySelectorAll('input, button[type=submit]').forEach((el) => { el.disabled = true; });

      const code = learner.value.trim().toUpperCase().replace(/[^A-Z0-9-]/g, '').slice(0, 12) || 'ANON';
      settings.learner = code === 'ANON' ? '' : code;
      save(KEYS.settings, settings);
      const opened = Number(sessionStorage.getItem(`opened.${pack.id}`)) || 0;
      const all = load(KEYS.attempts, []);
      all.push({
        at: new Date().toISOString(), packId: pack.id, packVersion: pack.version,
        learner: code, mode: form.querySelector('input[name=mode]:checked').value, level: currentLevel(pack),
        score, total: quiz.length, quizSec: Math.round((Date.now() - startedAt) / 1000),
        readSec: opened ? Math.round((startedAt - opened) / 1000) : '',
        answers: picks.map((p) => p.value).join(''),
        input: viaVoice.size === 0 ? 'touch' : viaVoice.size === quiz.length ? 'voice' : 'mixed',
        quizLang,
      });
      save(KEYS.attempts, all);

      const msg = t('score', score, quiz.length);
      announce(msg);
      resultBox.replaceChildren(h('p', { class: 'result' }, msg),
        h('div', { class: 'row' },
          h('button', { class: 'btn primary', type: 'button', onclick: () => { quizState = null; renderQuiz(pack); } }, t('tryAgain')),
          h('a', { class: 'btn', href: '#/results' }, t('results'))));
      resultBox.scrollIntoView({ block: 'center' });
      lastResult = { score, wrong: quiz.map((q, i) => (Number(picks[i].value) === q.answer ? -1 : i)).filter((i) => i >= 0) };
    } },
      canVoice(quizLang) && h('p', { class: 'card voice-tip', role: 'note', lang: settings.ui }, `🎤 ${t('voiceNumbersOnly')} ${t('vCommands')}`),
      langNote,
      modeBox,
      h('label', { class: 'field', for: 'learner' }, h('span', {}, t('learnerCode')), learner),
      canVoice(quizLang) && h('div', { class: 'card voice-box', lang: settings.ui },
        h('button', { class: 'btn primary', type: 'button', onclick: () => runVoice(voiceCtx) }, `🎤 ${t('voiceQuiz')}`),
        h('p', { class: 'hint' }, t('voiceHint'))),
      qBoxes,
      h('div', { class: 'row' }, // Back and Submit side by side, as at the top
        h('a', { class: 'btn', href: `#/pack/${pack.id}` }, `← ${t('back')}`),
        h('button', { class: 'btn primary', type: 'submit' }, t('submit'))),
      resultBox);

    (keep?.picks || []).forEach((v, i) => { // answers given before the question language was switched
      const el = v != null && form.querySelector(`input[name="q${i}"][value="${v}"]`);
      if (el) el.checked = true;
    });
    quizState = { packId: pack.id, take: () => ({ startedAt, learner: learner.value,
      mode: form.querySelector('input[name=mode]:checked')?.value,
      picks: quiz.map((_, i) => form.querySelector(`input[name="q${i}"]:checked`)?.value ?? null) }) };
    voiceCtx = {
      quiz: heard, qBoxes, quizLang,
      isAnswered: (i) => !!form.querySelector(`input[name="q${i}"]:checked`),
      select: (i, j) => { const el = form.querySelector(`input[name="q${i}"][value="${j}"]`); el.checked = true; viaVoice.add(i); },
      submit: () => {
        lastResult = null;
        voiceSubmitting = true;
        try { form.requestSubmit(); } finally { voiceSubmitting = false; }
        return lastResult;
      },
    };
    const topBar = h('div', { class: 'row quiz-top' }, // the same Back and Submit, also at the top
      h('a', { class: 'btn', href: `#/pack/${pack.id}` }, `← ${t('back')}`),
      h('button', { class: 'btn primary', type: 'button', onclick: () => form.requestSubmit() }, t('submit')));
    if (voskInstalled(quizLang)) voskModel(quizLang).catch(() => {}); // load it now, so the first answer isn't slow
    const qhd = packHeader(pack, chosen.id || pack.levels.find((l) => l.lang === quizLang)?.id);
    show(h('h1', {}, `${t('quiz')}: `, h('span', { lang: qhd.lang }, qhd.title)),
      pack.source?.generatedBy && h('p', { class: 'hint' }, t('quizByAi')), // the questions are not from the book
      topBar, form);
  }

  function renderResults() {
    const attempts = load(KEYS.attempts, []);
    if (!attempts.length) { show(h('h1', {}, t('results')), h('p', { class: 'empty' }, t('noResults')), backLink()); return; }

    const lib = getLibrary();
    const pct = (a) => Math.round((100 * a.score) / a.total);
    const groups = new Map();
    for (const a of attempts) { // practice shown too (latest), but not used for the gain
      const k = `${a.packId}|${a.learner}`;
      const g = groups.get(k) || { packId: a.packId, learner: a.learner };
      if (!g[a.mode] || g[a.mode].at < a.at) g[a.mode] = a; // latest attempt of each type
      groups.set(k, g);
    }
    const rows = [...groups.values()].map((g) => {
      const pre = g.pre ? pct(g.pre) : null;
      const post = g.post ? pct(g.post) : null;
      const gain = pre != null && post != null && pre < 100 ? ((post - pre) / (100 - pre)).toFixed(2) : '—';
      const practice = g.practice ? pct(g.practice) : null;
      return h('tr', {},
        h('td', { lang: lib[g.packId] ? uiHeader(lib[g.packId]).lang : null }, lib[g.packId] ? uiHeader(lib[g.packId]).title : g.packId),
        h('td', {}, g.learner), h('td', {}, pre ?? '—'), h('td', {}, post ?? '—'), h('td', {}, gain), h('td', {}, practice ?? '—'));
    });

    show(
      h('h1', {}, t('results')),
      h('div', { class: 'table-wrap' }, h('table', {},
        h('thead', {}, h('tr', {}, [t('chapter'), t('learner'), t('preScore'), t('postScore'), t('gain'), t('practiceScore')].map((c) => h('th', { scope: 'col' }, c)))),
        h('tbody', {}, rows))),
      h('p', { class: 'meta' }, `${t('gainNote')} · ${t('practiceNote')} · ${t('attempts')}: ${attempts.length}`),
      h('div', { class: 'row' },
        backLink(), // Back is always the leftmost button
        h('button', { class: 'btn primary', type: 'button', onclick: () => exportCsv(attempts) }, t('exportCsv')),
        h('button', { class: 'btn', type: 'button', onclick: () => {
          if (confirm(t('clearConfirm'))) { save(KEYS.attempts, []); renderResults(); }
        } }, t('clearResults'))));
  }

  function exportCsv(attempts) {
    const cols = ['at', 'packId', 'packVersion', 'learner', 'mode', 'level', 'score', 'total', 'percent', 'quizSec', 'readSec', 'answers', 'input', 'quizLang'];
    const cell = (v) => {
      let s = String(v ?? '');
      if (/^[=+\-@]/.test(s)) s = `'${s}`; // no spreadsheet formulas
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const lines = [cols.join(',')].concat(attempts.map((a) =>
      cols.map((c) => cell(c === 'percent' ? Math.round((100 * a.score) / a.total) : a[c])).join(',')));
    const blob = new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = h('a', { href: url, download: `saral-results-${new Date().toISOString().slice(0, 10)}.csv` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ---------- chrome: settings, network badge, install ----------
  function applySettings() {
    const root = document.documentElement;
    root.style.setProperty('--scale', String(settings.scale));
    root.classList.toggle('contrast', !!settings.contrast);
    root.lang = settings.ui;
    document.title = t('app');
    $('brand').textContent = t('app');
    $('skip').textContent = t('skip');
    $('settings-label').textContent = t('settings');
    $('install').textContent = t('install');
    $('player-stop').textContent = t('stop');
    updateNet();
  }

  function renderSettings() {
    const sel = (label, id, options, value, onchange) => h('label', { class: 'field', for: id }, h('span', {}, label),
      h('select', { id, onchange: (e) => onchange(e.target.value) },
        options.map(([v, l]) => h('option', { value: v, selected: String(v) === String(value) }, l))));
    $('settings-body').replaceChildren(
      sel(t('uiLang'), 'set-ui', [['hi', 'हिंदी'], ['en', 'English']], settings.ui, (v) => update({ ui: v })),
      sel(t('textSize'), 'set-scale', [['1', 'A'], ['1.25', 'A+'], ['1.5', 'A++'], ['1.75', 'A+++']], settings.scale, (v) => update({ scale: Number(v) })),
      sel(t('rate'), 'set-rate', [['0.7', t('slow')], ['0.9', t('normal')], ['1.15', t('fast')]], settings.rate, (v) => update({ rate: Number(v) })),
      h('label', { class: 'field check' },
        h('input', { type: 'checkbox', checked: !!settings.contrast, onchange: (e) => update({ contrast: e.target.checked }) }),
        h('span', {}, t('contrast'))),
      SR && h('label', { class: 'field check' },
        h('input', { type: 'checkbox', checked: !!settings.voiceOnline, onchange: (e) => update({ voiceOnline: e.target.checked }) }),
        h('span', {}, t('voiceOnline'))),
      VOSK_OK && offlineVoiceBox('hi-IN'),
      VOSK_OK && offlineVoiceBox('en-IN'),
      h('p', { class: 'build-id' }, `Build ${APP_BUILD}`)); // so testers can see which version the phone is running
  }

  let voskBusy = null, voskFailed = null; // the language downloading / last failed
  function offlineVoiceBox(lang) {
    const k = vkey(lang), ready = voskInstalled(lang);
    const status = h('p', { class: 'meta', role: 'status' },
      voskBusy === k ? t('offlineVoiceBusy') : voskFailed === k ? t('offlineVoiceFailed') : ready ? t('offlineVoiceReady', k) : '');
    const btn = ready
      ? h('button', { class: 'btn', type: 'button', disabled: !!voskBusy, onclick: async () => { await removeVosk(lang); renderSettings(); } }, t('offlineVoiceRemove'))
      : h('button', { class: 'btn primary', type: 'button', disabled: !!voskBusy, onclick: async () => {
        if (!navigator.onLine) { status.textContent = t('offlineVoiceNeedsNet'); return; }
        voskBusy = k; voskFailed = null; renderSettings(); // one download at a time; both boxes redrawn
        try { await installVosk(lang); } catch (e) { vlog('offline voice pack download failed:', e?.message || e); voskFailed = k; }
        voskBusy = null; renderSettings();
        if (!voskFailed && $('main').querySelector('form.quiz')) route(); // show the voice buttons on an open test
      } }, t('offlineVoiceGet', VOSK[k].mb));
    return h('div', { class: 'field offline-voice', 'data-lang': k }, h('span', {}, t('offlineVoice', k)), btn, status);
  }

  function update(patch) {
    if ('ui' in patch && patch.ui !== settings.ui) {
      // the chapter follows: English → the English level; back to Hindi → the Hindi level read last (or the default)
      const lv = settings.lastLevel || {};
      if (settings.level && settings.level !== 'english') lv.hi = settings.level;
      patch.level = patch.ui === 'en' ? 'english' : lv.hi;
      patch.lastLevel = lv;
    }
    Object.assign(settings, patch);
    save(KEYS.settings, settings);
    applySettings();
    renderSettings();
    if ('ui' in patch) route();
  }

  function updateNet() {
    const on = navigator.onLine;
    $('net').textContent = on ? t('online') : t('offline');
  }

  let installEvent = null;
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installEvent = e; $('install').hidden = false; });
  window.addEventListener('appinstalled', () => { $('install').hidden = true; installEvent = null; });
  $('install').addEventListener('click', async () => {
    if (!installEvent) return;
    installEvent.prompt();
    await installEvent.userChoice.catch(() => {});
    installEvent = null;
    $('install').hidden = true;
  });
  $('player-stop').addEventListener('click', stopSpeech);
  window.addEventListener('online', () => { updateNet(); if (!location.hash || location.hash === '#/') renderLibrary(); });
  window.addEventListener('offline', updateNet);

  // ---------- routing ----------
  async function route() {
    stopSpeech();
    const [view, id] = location.hash.replace(/^#\/?/, '').split('/');
    try {
      if ((view === 'pack' || view === 'quiz') && ID_RE.test(id || '')) {
        const pack = await loadPack(id);
        if (pack) (view === 'pack' ? renderPack : renderQuiz)(pack);
      } else if (view === 'results') {
        renderResults();
      } else {
        await renderLibrary();
      }
    } catch (err) {
      console.error(err);
      showError(t('downloadFailed'));
    }
  }

  const APP_BUILD = '2026-12-23.39'; // shown in the console so testers can confirm which version is running
  function start() {
    console.info('[saral] app build', APP_BUILD, '| speech recognition:', SR ? 'yes' : 'no');
    applySettings();
    renderSettings();
    if ('serviceWorker' in navigator) {
      // A new version installs in the background while the old one is on screen. When it takes over, reload into it
      // straight away if nothing is playing or listening; otherwise it is used the next time the app opens.
      const hadController = !!navigator.serviceWorker.controller; // false on the very first visit: nothing to reload
      navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (!hadController) return;
        if ($('player').hidden && !activeRec) { console.info('[saral] new version installed; reloading'); location.reload(); }
        else console.info('[saral] new version installed; used next time the app opens');
      });
      navigator.serviceWorker.register('sw.js').catch((e) => console.error('SW', e));
    }
    // QR codes point at …/?pack=<id>; turn that into an in-app route and drop the query.
    const qs = new URLSearchParams(location.search);
    const qp = qs.get('pack');
    const many = (qs.get('packs') || '').split(',').filter((x) => ID_RE.test(x)).slice(0, 40);
    if (qp !== null || qs.has('packs')) history.replaceState(null, '', `${location.pathname}${qp !== null && ID_RE.test(qp) ? `#/pack/${qp}` : '#/'}`);
    window.addEventListener('hashchange', route);
    if (many.length) downloadMany([...new Set(many)]);
    else route();
  }

  start();
})();

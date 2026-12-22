# Offline voice pack: third-party files

Used only when a teacher chooses **Settings → Voice answers without internet**. Everything runs on the phone.

| File | What | Source | License |
|---|---|---|---|
| `vosk.js`, `vosk-worker.js` | vosk-browser 0.0.8 (WebAssembly build of Vosk speech recognition), `dist/vosk.js`. **Modified:** the Web Worker that `vosk.js` embedded as base64 and started from a `blob:` URL is saved unchanged as `vosk-worker.js`, and `vosk.js` starts it from that file (one line changed, marked "Saral Seekh change"), so the page's Content Security Policy can stay strict | https://github.com/ccoreilly/vosk-browser (npm `vosk-browser`) | Apache License 2.0 |
| `vosk-model-small-hi-0.22.tar.gz` | Vosk small Hindi model, unmodified files, repacked from `.zip` to `.tar.gz` (the format vosk-browser loads) | https://alphacephei.com/vosk/models (`vosk-model-small-hi-0.22.zip`) | Apache License 2.0 |
| `vosk-model-small-en-in-0.4.tar.gz` | Vosk small Indian English model, unmodified files, repacked from `.zip` to `.tar.gz` | https://alphacephei.com/vosk/models (`vosk-model-small-en-in-0.4.zip`) | Apache License 2.0 |

Copyright for these files remains with their authors (Alpha Cephei Inc. and the Vosk contributors; Ciaran O'Reilly
for vosk-browser). The full license text is in `LICENSE-Apache-2.0.txt`.

SHA-256 (as shipped):
- `vosk.js` bc315b5ac545a1c6867eb8ef9fdc226ad1d2e2b0a5646546a88ac7539e6225ec
- `vosk-worker.js` 7ba6b482f49ff3d49290b85f4ca13d5c6a5787b237cac1c6d15129668d36f529
- `vosk-model-small-hi-0.22.tar.gz` f18fab0fcabd2a5658e284b3cd69ea8eb0165d1401a350710d77aa3537512f38
- `vosk-model-small-en-in-0.4.tar.gz` 4dd1085e1ee9e8154283c2e02e46735529599da9443a3d94e8789000a2166597

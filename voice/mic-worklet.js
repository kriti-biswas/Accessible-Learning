// Offline voice pack: passes microphone audio to the page in blocks of 4096 samples (about 85 ms at 48 kHz).
// Runs on the browser's audio thread, so the page's own work can't make the recogniser miss audio.
// (Replaces ScriptProcessorNode, which Chrome marks as deprecated.)
class MicTap extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buf = new Float32Array(4096);
    this.n = 0;
    this.port.onmessage = (e) => { if (e.data === 'stop') this.stopped = true; };
  }
  process(inputs) {
    if (this.stopped) return false;
    const ch = inputs[0]?.[0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        this.buf[this.n++] = ch[i];
        if (this.n === this.buf.length) {
          this.port.postMessage(this.buf, [this.buf.buffer]);
          this.buf = new Float32Array(4096);
          this.n = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor('mic-tap', MicTap);

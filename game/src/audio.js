// Fully synthesized audio engine: Web Audio SFX + procedural darksynth soundtrack.
export class AudioEngine {
  constructor() {
    this.ctx = null;
    this.master = null;
    this.sfxBus = null;
    this.musicBus = null;
    this.noiseBuf = null;
    this.volume = 0.8;
    this.musicMode = null;
    this._seq = null;
  }

  ensure() {
    if (this.ctx) { if (this.ctx.state === 'suspended') this.ctx.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    const ctx = this.ctx = new AC();
    this.master = ctx.createDynamicsCompressor();
    this.master.threshold.value = -14;
    this.master.ratio.value = 5;
    const out = ctx.createGain();
    out.gain.value = this.volume * 0.9;
    this.master.connect(out); out.connect(ctx.destination);

    this.sfxBus = ctx.createGain(); this.sfxBus.gain.value = 1;
    this.sfxBus.connect(this.master);
    this.musicBus = ctx.createGain(); this.musicBus.gain.value = 0.42;
    this.musicBus.connect(this.master);

    // white noise buffer
    const len = ctx.sampleRate * 2;
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    this.noiseBuf = buf;
  }

  setVolume(v) {
    this.volume = v;
    if (this.master) this.master.gain.value = v * 0.9;
  }

  // ---------- helpers ----------
  _osc(type, f0, f1, dur, gain, t0 = 0, bus = null) {
    const ctx = this.ctx, t = ctx.currentTime + t0;
    const o = ctx.createOscillator(); o.type = type;
    o.frequency.setValueAtTime(Math.max(1, f0), t);
    if (f1 && f1 !== f0) o.frequency.exponentialRampToValueAtTime(Math.max(1, f1), t + dur);
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g); g.connect(bus || this.sfxBus);
    o.start(t); o.stop(t + dur + 0.05);
  }

  _noise(dur, gain, { f0 = 1000, f1 = null, type = 'lowpass', q = 1, t0 = 0, bus = null } = {}) {
    const ctx = this.ctx, t = ctx.currentTime + t0;
    const s = ctx.createBufferSource(); s.buffer = this.noiseBuf; s.loop = true;
    const flt = ctx.createBiquadFilter(); flt.type = type; flt.Q.value = q;
    flt.frequency.setValueAtTime(f0, t);
    if (f1) flt.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + dur);
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    s.connect(flt); flt.connect(g); g.connect(bus || this.sfxBus);
    s.start(t); s.stop(t + dur + 0.05);
  }

  // ---------- SFX ----------
  play(name) {
    if (!this.ctx) return;
    switch (name) {
      case 'shot':
        this._osc('sawtooth', 950, 160, 0.09, 0.16);
        this._noise(0.05, 0.14, { f0: 3500, f1: 900, type: 'highpass' });
        break;
      case 'shotAlt':
        this._osc('square', 620, 210, 0.12, 0.1);
        this._noise(0.07, 0.1, { f0: 2200, f1: 600 });
        break;
      case 'rocket':
        this._noise(0.5, 0.3, { f0: 2600, f1: 240 });
        this._osc('sine', 150, 55, 0.45, 0.24);
        break;
      case 'explosion':
        this._noise(0.7, 0.75, { f0: 900, f1: 70 });
        this._osc('sine', 95, 26, 0.55, 0.55);
        this._noise(0.2, 0.3, { f0: 5000, f1: 800, type: 'highpass' });
        break;
      case 'bigExplosion':
        this._noise(1.1, 0.9, { f0: 1200, f1: 50 });
        this._osc('sine', 70, 22, 0.9, 0.7);
        this._noise(0.35, 0.4, { f0: 6000, f1: 500, type: 'highpass' });
        break;
      case 'enemyShot':
        this._osc('square', 700, 320, 0.11, 0.07);
        break;
      case 'enemyDie':
        this._noise(0.32, 0.4, { f0: 1400, f1: 180 });
        this._osc('square', 340, 70, 0.25, 0.1);
        break;
      case 'hit':
        this._osc('square', 1350, 1100, 0.035, 0.09);
        break;
      case 'armorHit':
        this._osc('triangle', 780, 560, 0.05, 0.09);
        break;
      case 'kill':
        this._osc('square', 880, 880, 0.06, 0.1);
        this._osc('square', 1320, 1320, 0.09, 0.1, 0.06);
        break;
      case 'hurt':
        this._osc('sine', 110, 48, 0.3, 0.4);
        this._noise(0.18, 0.2, { f0: 500, f1: 140 });
        break;
      case 'shieldBreak':
        this._osc('sawtooth', 420, 90, 0.4, 0.24);
        this._noise(0.3, 0.2, { f0: 2600, f1: 300 });
        break;
      case 'pickup':
        this._osc('sine', 700, 700, 0.07, 0.14);
        this._osc('sine', 1050, 1050, 0.07, 0.14, 0.07);
        this._osc('sine', 1400, 1400, 0.12, 0.14, 0.14);
        break;
      case 'health':
        this._osc('sine', 520, 900, 0.25, 0.16);
        this._osc('sine', 780, 1350, 0.3, 0.12, 0.08);
        break;
      case 'ui':
        this._osc('square', 660, 660, 0.05, 0.06);
        break;
      case 'uiHover':
        this._osc('sine', 1200, 1200, 0.03, 0.035);
        break;
      case 'wave':
        this._osc('sawtooth', 110, 110, 0.9, 0.22);
        this._osc('sawtooth', 165, 165, 0.9, 0.18);
        this._osc('sawtooth', 220, 220, 0.9, 0.16);
        break;
      case 'boss':
        this._osc('sawtooth', 55, 42, 1.3, 0.4);
        this._osc('sawtooth', 58, 44, 1.3, 0.35);
        this._noise(1.2, 0.3, { f0: 300, f1: 60 });
        break;
      case 'bossDie':
        this._noise(1.6, 0.9, { f0: 1500, f1: 40 });
        this._osc('sine', 80, 20, 1.4, 0.7);
        this._noise(0.5, 0.5, { f0: 7000, f1: 400, type: 'highpass' });
        break;
      case 'reload':
        this._noise(0.04, 0.18, { f0: 2500, type: 'highpass' });
        this._noise(0.04, 0.2, { f0: 1800, type: 'highpass', t0: 0.45 });
        this._noise(0.05, 0.24, { f0: 3200, type: 'highpass', t0: 1.05 });
        break;
      case 'dryfire':
        this._noise(0.03, 0.16, { f0: 3000, type: 'highpass' });
        break;
      case 'switch':
        this._noise(0.05, 0.14, { f0: 2000, type: 'bandpass', q: 2 });
        break;
      case 'jump':
        this._noise(0.16, 0.09, { f0: 500, f1: 1600, type: 'bandpass', q: 1.5 });
        break;
      case 'land':
        this._osc('sine', 85, 45, 0.16, 0.3);
        this._noise(0.1, 0.14, { f0: 700, f1: 200 });
        break;
      case 'dive':
        this._noise(0.3, 0.16, { f0: 3000, f1: 400, type: 'bandpass', q: 2 });
        break;
      case 'charge':
        this._osc('sawtooth', 90, 480, 0.75, 0.2);
        break;
      case 'lowhp':
        this._osc('sine', 58, 44, 0.14, 0.3);
        break;
    }
  }

  // ---------- MUSIC (procedural sequencer) ----------
  startMusic(mode) {
    if (!this.ctx) { this.musicMode = mode; return; }
    if (this.musicMode === mode && this._seq) return;
    this.stopMusic();
    this.musicMode = mode;
    const cfg = {
      menu:    { bpm: 96,  root: 55.0,  mood: 'calm' },
      combat:  { bpm: 132, root: 55.0,  mood: 'drive' },
      boss:    { bpm: 146, root: 46.25, mood: 'heavy' },
    }[mode] || { bpm: 120, root: 55, mood: 'drive' };

    const ctx = this.ctx;
    const seq = { mode, cfg, step: 0, nextTime: ctx.currentTime + 0.08, timer: null };
    this._seq = seq;

    // patterns: 16 steps
    const bassDrive = [0, 0, 12, 0, 7, 0, 3, 0, 0, 0, 12, 10, 7, 0, 3, 5];
    const bassCalm  = [0, 0, 0, 0, 7, 0, 0, 0, 5, 0, 0, 0, 3, 0, 0, 0];
    const kickD     = [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0];
    const kickC     = [1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0];
    const hatD      = [0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 1, 1];

    seq.pattern = {
      bass: cfg.mood === 'calm' ? bassCalm : bassDrive,
      kick: cfg.mood === 'calm' ? kickC : kickD,
      hat: hatD,
    };

    const stepDur = 60 / cfg.bpm / 4;
    const tick = () => {
      if (this._seq !== seq) return;
      while (seq.nextTime < ctx.currentTime + 0.12) {
        this._scheduleStep(seq, seq.nextTime, stepDur);
        seq.step = (seq.step + 1) % 16;
        seq.nextTime += stepDur;
      }
    };
    seq.timer = setInterval(tick, 30);
    tick();
  }

  _scheduleStep(seq, t, stepDur) {
    const ctx = this.ctx, s = seq.step, mood = seq.cfg.mood, root = seq.cfg.root;
    const P = seq.pattern;
    const at = t - ctx.currentTime;

    if (P.kick[s]) {
      const o = ctx.createOscillator(); o.type = 'sine';
      o.frequency.setValueAtTime(130, t);
      o.frequency.exponentialRampToValueAtTime(38, t + 0.11);
      const g = ctx.createGain();
      g.gain.setValueAtTime(mood === 'heavy' ? 0.85 : 0.6, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.16);
      o.connect(g); g.connect(this.musicBus); o.start(t); o.stop(t + 0.2);
    }
    if (mood !== 'calm' && P.hat[s]) {
      const src = ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = ctx.createBiquadFilter(); f.type = 'highpass'; f.frequency.value = 8000;
      const g = ctx.createGain();
      g.gain.setValueAtTime(s % 4 === 3 ? 0.1 : 0.055, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + (s % 4 === 3 ? 0.12 : 0.04));
      src.connect(f); f.connect(g); g.connect(this.musicBus);
      src.start(t); src.stop(t + 0.15);
    }
    // bass
    if (P.bass[s] !== undefined) {
      const semi = P.bass[s];
      const freq = root * Math.pow(2, semi / 12);
      const o = ctx.createOscillator(); o.type = mood === 'calm' ? 'triangle' : 'sawtooth';
      o.frequency.value = freq;
      const o2 = ctx.createOscillator(); o2.type = 'sawtooth'; o2.frequency.value = freq * 1.005;
      const f = ctx.createBiquadFilter(); f.type = 'lowpass';
      f.frequency.setValueAtTime(mood === 'heavy' ? 900 : 550, t);
      f.frequency.exponentialRampToValueAtTime(160, t + stepDur * 1.8);
      f.Q.value = 6;
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(mood === 'calm' ? 0.16 : 0.24, t + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, t + stepDur * 1.7);
      o.connect(f); o2.connect(f); f.connect(g); g.connect(this.musicBus);
      o.start(t); o.stop(t + stepDur * 2); o2.start(t); o2.stop(t + stepDur * 2);
    }
    // pad chord every 2 bars (root+minor3rd+5th an octave up), calm/drive only
    if (mood !== 'heavy' && s === 0 && (Math.floor(seq.step / 16) % 2 === 0) && seq.step % 16 === 0) {
      // handled below by bar counter
    }
    if (mood !== 'heavy' && s === 0 && Math.random() < 1) {
      // subtle pad every 4 bars
      if ((seq._bar = (seq._bar || 0) + 1) % 4 === 0) {
        [1, 1.1892, 1.4983].forEach((m, i) => {
          const o = ctx.createOscillator(); o.type = 'triangle';
          o.frequency.value = root * 2 * m;
          const g = ctx.createGain();
          g.gain.setValueAtTime(0.0001, t);
          g.gain.linearRampToValueAtTime(0.035, t + 0.8);
          g.gain.linearRampToValueAtTime(0.0001, t + 4);
          o.connect(g); g.connect(this.musicBus);
          o.start(t); o.stop(t + 4.2);
        });
      }
    }
    // boss lead stabs
    if (mood === 'heavy' && (s === 6 || s === 14)) {
      const o = ctx.createOscillator(); o.type = 'square';
      const f0 = root * 4;
      o.frequency.setValueAtTime(f0, t);
      o.frequency.setValueAtTime(f0 * 1.122, t + stepDur * 0.5);
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.07, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + stepDur * 1.4);
      const fl = ctx.createBiquadFilter(); fl.type = 'lowpass'; fl.frequency.value = 2400;
      o.connect(fl); fl.connect(g); g.connect(this.musicBus);
      o.start(t); o.stop(t + stepDur * 1.5);
    }
  }

  stopMusic() {
    if (this._seq && this._seq.timer) clearInterval(this._seq.timer);
    this._seq = null;
    this.musicMode = null;
  }
}

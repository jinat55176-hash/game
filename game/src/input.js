// Keyboard / mouse / pointer-lock input with per-frame edge detection.
export class Input {
  constructor() {
    this.keys = new Set();
    this.pressed = new Set();
    this.dx = 0; this.dy = 0;
    this.wheel = 0;
    this.buttons = 0;
    this.locked = false;
    this.allowUnlocked = false;   // fallback when pointer lock is blocked (iframes)
    this.onLockChange = null;

    window.addEventListener('keydown', (e) => {
      if (e.code === 'Tab' || e.code === 'Space') e.preventDefault();
      if (!e.repeat) this.pressed.add(e.code);
      this.keys.add(e.code);
    });
    window.addEventListener('keyup', (e) => this.keys.delete(e.code));
    window.addEventListener('blur', () => { this.keys.clear(); this.buttons = 0; });

    window.addEventListener('mousedown', (e) => {
      if (this.locked || this.allowUnlocked) this.buttons |= (1 << e.button);
    });
    window.addEventListener('mouseup', (e) => { this.buttons &= ~(1 << e.button); });
    window.addEventListener('contextmenu', (e) => e.preventDefault());

    window.addEventListener('mousemove', (e) => {
      if (this.locked || this.allowUnlocked) { this.dx += e.movementX || 0; this.dy += e.movementY || 0; }
    });
    window.addEventListener('wheel', (e) => {
      if (this.locked || this.allowUnlocked) this.wheel += Math.sign(e.deltaY);
    }, { passive: true });

    document.addEventListener('pointerlockchange', () => {
      this.locked = document.pointerLockElement != null;
      if (!this.locked) { this.buttons = 0; this.keys.clear(); }
      if (this.onLockChange) this.onLockChange(this.locked);
    });
  }

  lock(el) {
    this.allowUnlocked = false;
    try {
      const p = el.requestPointerLock();
      if (p && p.catch) p.catch(() => {});
    } catch (e) { /* blocked (e.g. sandboxed iframe) — fallback handles it */ }
  }
  unlock() { if (document.pointerLockElement) document.exitPointerLock(); }

  down(code) { return this.keys.has(code); }
  hit(code) { return this.pressed.has(code); }

  endFrame() {
    this.pressed.clear();
    this.dx = 0; this.dy = 0;
    this.wheel = 0;
  }
}

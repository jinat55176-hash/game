import fs from 'fs';
import { JSDOM } from 'jsdom';

const html = fs.readFileSync('index.html', 'utf8');
const dom = new JSDOM(html, { pretendToBeVisual: true, url: 'http://localhost:8080/' });
const { window } = dom;
globalThis.window = window;
globalThis.document = window.document;
try { Object.defineProperty(globalThis, 'navigator', { value: window.navigator, configurable: true }); } catch (e) {}
globalThis.localStorage = window.localStorage;
globalThis.HTMLCanvasElement = window.HTMLCanvasElement;
globalThis.Image = window.Image;
globalThis.requestAnimationFrame = (cb) => setTimeout(() => cb(Date.now()), 16);
globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
window.devicePixelRatio = 1;
window.addEventListener = window.addEventListener.bind(window);

// --- fake 2D canvas context (procedural textures in arena.js) ---
const fake2d = () => new Proxy({}, {
  get(t, p) {
    if (p === 'canvas') return { width: 128, height: 128 };
    if (p === 'createLinearGradient' || p === 'createRadialGradient') {
      return () => ({ addColorStop() {} });
    }
    if (p === 'measureText') return () => ({ width: 10 });
    if (p === 'getImageData') return () => ({ data: new Uint8ClampedArray(4) });
    if (p === 'createPattern') return () => ({});
    if (typeof p === 'string' && /^(fillStyle|strokeStyle|lineWidth|font|globalAlpha|shadowBlur|shadowColor|textAlign|textBaseline|lineCap|lineJoin|globalCompositeOperation|filter)$/.test(p)) return '';
    return () => {};
  },
  set() { return true; },
});
window.HTMLCanvasElement.prototype.getContext = function (type) {
  if (type === '2d') return fake2d();
  return null;
};

const { Game } = await import('../src/game.js');
let game;
try {
  game = new Game();
  console.log('OK constructor, state =', game.state);
} catch (e) {
  console.log('CONSTRUCTOR THREW:\n' + e.stack);
  process.exit(0);
}
// stop the RAF loop from spinning forever
setTimeout(() => {
  try {
    game.startGame();
    console.log('OK startGame, state =', game.state, 'wave =', game.waves.wave);
    // simulate a few frames
    for (let i = 0; i < 120; i++) game._loop();
    console.log('OK 120 frames, enemies =', game.enemies.aliveCount, 'wave =', game.waves.wave);
    // exercise HUD paths that run during combat
    game._onEnemyKill({ score: 100, def: { name: 'WASP' }, type: 'wasp' });
    game._onEnemyKill({ score: 5000, def: { name: 'OVERSEER' }, type: 'boss' });
    game.ui.damageFlash(); game.ui.healFlash();
    game.ui.setHealth(0.2, 20); game.ui.setHealth(1, 100);
    game.ui.setScore(1234, 1.5); game.ui.setWave(7);
    game.ui.bossBar(true, 0.5, 'OVERSEER'); game.ui.bossBar(false);
    game.ui.killFeed('<span>x</span>', 50, 'kill'); game.ui.clearFeed();
    game.ui.banner('T', 'S', true, 10); game.ui.hint('hi', 10);
    game.waves.start();
    for (let i = 0; i < 400; i++) game._loop();
    console.log('OK combat HUD + waves, wave =', game.waves.wave, 'state =', game.state);
    game._pause(); game.resume(); game._gameOver('test');
    console.log('OK pause/resume/gameover, state =', game.state);
    game.quitToMenu();
    console.log('OK quitToMenu, state =', game.state);
  } catch (e) {
    console.log('RUNTIME THREW:\n' + e.stack);
  }
  process.exit(0);
}, 50);

// Bootstrap: loading sequence, menu wiring, settings UI.
import { Game } from './game.js';

const game = new Game();

// Audio contexts need a user gesture; also start menu music on first interaction.
let audioReady = false;
function unlockAudio() {
  if (audioReady) return;
  audioReady = true;
  game.audio.ensure();
  if (game.state === 'menu') game.audio.startMusic('menu');
  window.removeEventListener('pointerdown', unlockAudio);
  window.removeEventListener('keydown', unlockAudio);
}
window.addEventListener('pointerdown', unlockAudio);
window.addEventListener('keydown', unlockAudio);

// ---------- loading sequence ----------
const loadSteps = [
  'INITIALIZING COMBAT SYSTEMS…',
  'COMPILING SHADER PIPELINE…',
  'CALIBRATING WEAPON LINK…',
  'MAPPING ARENA GEOMETRY…',
  'SYNCING SWARM TELEMETRY…',
  'READY.',
];
let step = 0;
const loadTimer = setInterval(() => {
  step++;
  const pct = Math.min(1, step / loadSteps.length);
  game.ui.setLoader(pct, loadSteps[Math.min(step, loadSteps.length - 1)]);
  if (step >= loadSteps.length) {
    clearInterval(loadTimer);
    setTimeout(() => game.toMenu(), 350);
  }
}, 260);

// ---------- helpers ----------
const $ = (id) => document.getElementById(id);
function click(id, fn) {
  const el = $(id);
  el.addEventListener('click', () => { game.audio.ensure(); game.audio.play('ui'); fn(); });
  el.addEventListener('mouseenter', () => game.audio.play('uiHover'));
}
function wireBackButtons() {
  document.querySelectorAll('[data-back]').forEach((b) => {
    b.addEventListener('click', () => {
      game.audio.ensure(); game.audio.play('ui');
      game.ui.showScreen(game._returnTo || 'menu');
    });
  });
}

// ---------- menu ----------
click('btn-deploy', () => game.startGame());
click('btn-controls', () => { game._returnTo = 'menu'; game.ui.showScreen('controls'); });
click('btn-settings', () => { game._returnTo = 'menu'; game.ui.showScreen('settings'); });

// ---------- pause ----------
click('btn-resume', () => game.resume());
click('btn-pause-settings', () => { game._returnTo = 'pause'; game.ui.showScreen('settings'); });
click('btn-quit', () => game.quitToMenu());

// ---------- game over ----------
click('btn-redeploy', () => game.startGame());
click('btn-menu', () => game.toMenu());

wireBackButtons();

// ---------- settings ----------
const sens = $('set-sens'), vol = $('set-vol'), qSeg = $('set-quality');

function syncSettingsUI() {
  const s = game.settings;
  sens.value = s.sensitivity;
  vol.value = Math.round(s.volume * 100);
  $('val-sens').textContent = Number(s.sensitivity).toFixed(2);
  $('val-vol').textContent = Math.round(s.volume * 100) + '%';
  qSeg.querySelectorAll('button').forEach((b) => {
    b.classList.toggle('on', b.dataset.q === s.quality);
  });
}
sens.addEventListener('input', () => {
  $('val-sens').textContent = Number(sens.value).toFixed(2);
  game.applySettings({ sensitivity: Number(sens.value) });
});
vol.addEventListener('input', () => {
  $('val-vol').textContent = vol.value + '%';
  game.audio.ensure();
  game.applySettings({ volume: Number(vol.value) / 100 });
});
qSeg.querySelectorAll('button').forEach((b) => {
  b.addEventListener('click', () => {
    game.audio.ensure(); game.audio.play('ui');
    game.applySettings({ quality: b.dataset.q });
    syncSettingsUI();
  });
});
syncSettingsUI();

// ---------- escape / pause fallback ----------
window.addEventListener('keydown', (e) => {
  if (e.code === 'KeyP') {
    if (game.state === 'playing') game.input.unlock();   // triggers pause via lock change
    else if (game.state === 'paused') game.resume();
  }
});

// expose for debugging
window.__game = game;

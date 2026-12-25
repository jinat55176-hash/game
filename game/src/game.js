// Game orchestrator: renderer, post-processing, state machine, main loop.
import * as THREE from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';

import { Input } from './input.js';
import { AudioEngine } from './audio.js';
import { buildArena } from './arena.js';
import { FX } from './fx.js';
import { Player } from './player.js';
import { WeaponSystem } from './weapons.js';
import { EnemyManager } from './enemies.js';
import { Pickups } from './pickups.js';
import { WaveDirector } from './waves.js';
import { UI } from './ui.js';

const QUALITY = {
  low:    { pixelRatio: 1,   shadows: false, shadowSize: 1024, bloom: false, particleBudget: 110 },
  medium: { pixelRatio: 1.5, shadows: true,  shadowSize: 1024, bloom: true,  particleBudget: 200 },
  high:   { pixelRatio: 2,   shadows: true,  shadowSize: 2048, bloom: true,  particleBudget: 300 },
};

const SETTINGS_KEY = 'nova_strike_settings_v1';
const RECORD_KEY = 'nova_strike_records_v1';

export class Game {
  constructor() {
    this.ui = new UI();
    this.input = new Input();
    this.audio = new AudioEngine();

    this.settings = this._loadSettings();
    this.records = this._loadRecords();

    this.state = 'loading';        // loading | menu | playing | paused | gameover
    this.time = 0;
    this.playTime = 0;
    this.menuAngle = 0;
    this.camShakeZ = 0;

    this.score = 0;
    this.kills = 0;
    this.streak = 0;
    this.bestStreak = 0;
    this.lastKillT = -99;
    this.combo = 1;
    this._hpCue = 0;

    this._initRenderer();
    this._initScene();
    this._initSystems();
    this._bindEvents();
    this._applySettings();

    this.clock = new THREE.Clock();
    this._loop = this._loop.bind(this);
    requestAnimationFrame(this._loop);
  }

  // ================= boot =================
  _initRenderer() {
    this.canvas = document.getElementById('c');
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas, antialias: true, powerPreference: 'high-performance',
    });
    const q = QUALITY[this.settings.quality];
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, q.pixelRatio));
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.shadowMap.enabled = q.shadows;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
  }

  _initScene() {
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(75, window.innerWidth / window.innerHeight, 0.08, 500);
    this.camera.position.set(0, 6, 40);
    this.scene.add(this.camera);

    this.world = buildArena(this.scene, QUALITY[this.settings.quality]);

    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloom = new UnrealBloomPass(
      new THREE.Vector2(window.innerWidth, window.innerHeight), 0.7, 0.6, 0.78
    );
    this.bloom.enabled = QUALITY[this.settings.quality].bloom;
    this.composer.addPass(this.bloom);
    this.composer.addPass(new OutputPass());
  }

  _initSystems() {
    const q = QUALITY[this.settings.quality];

    this.fx = new FX(this.scene);
    this.fx.setQuality(q.particleBudget);

    this.player = new Player(this.camera, this.input, this.world, this.audio, this.fx);
    this.player.sensitivity = this.settings.sensitivity;

    this.enemies = new EnemyManager({
      scene: this.scene, world: this.world, fx: this.fx,
      audio: this.audio, player: this.player, ui: this.ui,
    });

    this.weapons = new WeaponSystem({
      scene: this.scene, camera: this.camera, input: this.input,
      player: this.player, fx: this.fx, audio: this.audio,
      ui: this.ui, enemies: this.enemies, world: this.world,
    });

    this.pickups = new Pickups(this.scene, this.audio, this.fx);

    this.waves = new WaveDirector({
      enemies: this.enemies, player: this.player, audio: this.audio,
      ui: this.ui, world: this.world,
      music: (mode) => this.audio.startMusic(mode),
    });

    // ---------- wiring ----------
    this.enemies.onKill = (e) => this._onEnemyKill(e);
    this.enemies.onDrop = (pos, type) => this.pickups.spawn(pos, type);

    this.enemies.onBossSpawn = (b) => {
      this.ui.bossBar(true, 1, b.def.name);
      this.ui.killFeed('<span style="color:#ff2e88">\u26A0 OVERSEER HAS ENTERED THE ARENA</span>', 0, 'kill');
    };
    this.enemies.onBossPhase = (b, phase) => {
      this.ui.banner('PHASE ' + phase, 'OVERSEER ADAPTING', true, 2000);
      this.ui.killFeed('<span style="color:#ff2e88">OVERSEER \u2192 PHASE ' + phase + '</span>', 0, 'kill');
    };

    this.player.onDamage = (n) => {
      if (n > 0) {
        this.ui.damageFlash();
        this.audio.play('hurt');
        this.fx.shake(0.4);
      }
    };
    this.player.onShieldBreak = () => {
      this.audio.play('shieldBreak');
      this.ui.killFeed('<span style="color:#ffb02e">SHIELD COLLAPSED</span>', 0);
    };
    this.player.onDeath = () => this._gameOver('OPERATIVE TERMINATED');

    this.waves.onCleared = (wave) => {
      this.ui.healFlash();
      this.ui.setReloading(false);
    };
  }

  // Ask for pointer lock; if the browser/iframe refuses it, fall back to
  // "free mouse" look so the game stays fully playable inside embedded previews.
  _attemptLock() {
    this.input.allowUnlocked = false;
    this.input.lock(this.canvas);
    clearTimeout(this._lockTimer);
    this._lockTimer = setTimeout(() => {
      if (this.state !== 'playing') return;
      if (document.pointerLockElement) return;
      this.input.allowUnlocked = true;
      this.ui.hint('FREE-LOOK MODE \u00B7 MOVE MOUSE TO AIM \u00B7 ESC TO PAUSE', 5000);
    }, 350);
  }

  _setPlayingCursor(on) {
    document.body.classList.toggle('playing', !!on);
  }

  _bindEvents() {
    window.addEventListener('resize', () => this._resize());

    this.input.onLockChange = (locked) => {
      if (!locked && this.state === 'playing' && !this.input.allowUnlocked) this._pause();
    };

    window.addEventListener('keydown', (e) => {
      if (e.code === 'Escape' && this.state === 'playing' && this.input.allowUnlocked) {
        this._pause();
      }
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden && this.state === 'playing') {
        this.input.unlock();
        this._pause();
      }
    });
  }

  _resize() {
    const w = window.innerWidth, h = window.innerHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
    this.composer.setSize(w, h);
    if (this.bloom) this.bloom.setSize(w, h);
  }

  // ================= settings / records =================
  _loadSettings() {
    const def = { sensitivity: 1, volume: 0.8, quality: 'medium' };
    try {
      const raw = localStorage.getItem(SETTINGS_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      const out = Object.assign({}, def, parsed || {});
      if (!QUALITY[out.quality]) out.quality = 'medium';
      return out;
    } catch (e) { return def; }
  }

  _saveSettings() {
    try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(this.settings)); } catch (e) { /* ignore */ }
  }

  _loadRecords() {
    try {
      const r = JSON.parse(localStorage.getItem(RECORD_KEY));
      return r && typeof r.score === 'number' ? r : { score: 0, wave: 0 };
    } catch (e) { return { score: 0, wave: 0 }; }
  }

  _saveRecords() {
    try { localStorage.setItem(RECORD_KEY, JSON.stringify(this.records)); } catch (e) { /* ignore */ }
  }

  applySettings(partial) {
    Object.assign(this.settings, partial);
    this._saveSettings();
    this._applySettings();
  }

  _applySettings() {
    const q = QUALITY[this.settings.quality];
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, q.pixelRatio));
    this.renderer.shadowMap.enabled = q.shadows;
    if (this.world.moon) {
      this.world.moon.castShadow = q.shadows;
      if (this.world.moon.shadow) {
        this.world.moon.shadow.mapSize.set(q.shadowSize, q.shadowSize);
        if (this.world.moon.shadow.map) {
          this.world.moon.shadow.map.dispose();
          this.world.moon.shadow.map = null;
        }
      }
    }
    this.bloom.enabled = q.bloom;
    this.fx.setQuality(q.particleBudget);
    this.audio.setVolume(this.settings.volume);
    if (this.player) this.player.sensitivity = this.settings.sensitivity;
    this._resize();
  }

  // ================= state =================
  toMenu() {
    this.state = 'menu';
    this.ui.showScreen('menu');
    this.ui.bossBar(false);
    this.ui.setMenuRecords(this.records.score, this.records.wave);
    this.ui.hint('');
    if (this.audio.ctx) this.audio.startMusic('menu');
    this.input.allowUnlocked = false;
    this._setPlayingCursor(false);
    this.input.unlock();
    this.menuAngle = 0;
    this.camera.fov = 70;
    this.camera.updateProjectionMatrix();
  }

  startGame() {
    this.audio.ensure();
    this.score = 0; this.kills = 0; this.streak = 0; this.bestStreak = 0;
    this.playTime = 0; this.lastKillT = -99; this.combo = 1; this._hpCue = 0;

    this.player.reset();
    this.weapons.reset();
    this.enemies.reset();
    this.pickups.reset();
    this.player.pickupRockets = 0;

    this.ui.setScore(0, 1);
    this.ui.setHealth(1, this.player.maxHealth);
    this.ui.setShield(1);
    this.ui.setWave(0);
    this.ui.bossBar(false);
    this.ui.setReloading(false);
    this.ui.killfeed.innerHTML = '';
    this.ui.banner('DEPLOYING', 'INSERTION VECTOR LOCKED', false, 1500);

    this.state = 'playing';
    this.ui.showScreen('none');
    this.audio.startMusic('combat');
    this.waves.start();
    this._attemptLock();
    this._setPlayingCursor(true);
    this.ui.hint('WASD MOVE \u00B7 MOUSE AIM \u00B7 LMB FIRE \u00B7 SHIFT SPRINT \u00B7 R RELOAD', 6000);
  }

  _pause() {
    if (this.state !== 'playing') return;
    this.state = 'paused';
    this.ui.showScreen('pause');
    this.ui.hint('');
    this._setPlayingCursor(false);
  }

  resume() {
    if (this.state !== 'paused') return;
    this.audio.ensure();
    this.state = 'playing';
    this.ui.showScreen('none');
    this._setPlayingCursor(true);
    this._attemptLock();
  }

  quitToMenu() {
    this.input.allowUnlocked = false;
    this._setPlayingCursor(false);
    this.weapons.reset();
    this.enemies.reset();
    this.pickups.reset();
    this.waves.state = 'idle';
    this.toMenu();
  }

  _gameOver(reason) {
    if (this.state !== 'playing') return;
    this.state = 'gameover';
    this.input.allowUnlocked = false;
    this._setPlayingCursor(false);
    this.input.unlock();
    this.audio.play('bossDie');
    this.audio.startMusic('menu');
    this.fx.shake(1.1);
    this.ui.hint('');

    const acc = this.weapons.shotsFired > 0
      ? Math.round((this.weapons.shotsHit / this.weapons.shotsFired) * 100)
      : 0;
    const mins = Math.floor(this.playTime / 60);
    const secs = Math.floor(this.playTime % 60);
    const stats = {
      score: this.score,
      wave: Math.max(1, this.waves.wave),
      kills: this.kills,
      accuracy: Math.max(0, Math.min(100, acc)),
      streak: this.bestStreak,
      time: mins + ':' + String(secs).padStart(2, '0'),
    };

    const isRecord = this.score > this.records.score;
    if (isRecord) { this.records.score = this.score; this._saveRecords(); }
    if (stats.wave > this.records.wave) { this.records.wave = stats.wave; this._saveRecords(); }

    const reasonEl = document.getElementById('dead-reason');
    if (reasonEl) reasonEl.textContent = reason;
    this.ui.bossBar(false);
    this.ui.showGameOver(stats, isRecord);
  }

  // ================= scoring =================
  _onEnemyKill(e) {
    this.kills++;
    if (this.time - this.lastKillT < 3.2) this.streak++;
    else this.streak = 1;
    this.lastKillT = this.time;
    if (this.streak > this.bestStreak) this.bestStreak = this.streak;

    this.combo = Math.min(3, 1 + Math.floor(this.streak / 3) * 0.25);
    const pts = Math.round((e.score || 100) * this.combo);
    this.score += pts;

    this.ui.setScore(this.score, this.combo);
    this.ui.killFeed(
      `<span>${e.def ? e.def.name : 'HOSTILE'} ELIMINATED</span>`,
      pts, e.type === 'boss' ? 'kill' : ''
    );
    this.audio.play('kill');
    this.fx.shake(e.type === 'boss' ? 0.9 : 0.06);

    if (e.type === 'boss') {
      this.ui.bossBar(false);
      this.ui.banner('OVERSEER DESTROYED', 'SECTOR CLEARED \u2014 FOR NOW', false, 3200);
      this.score += 2500;
      this.ui.setScore(this.score, this.combo);
    }
  }

  // ================= main loop =================
  _loop() {
    requestAnimationFrame(this._loop);
    let dt = this.clock.getDelta();
    if (dt > 0.05) dt = 0.05;
    this.time += dt;

    if (this.state === 'playing') {
      this.playTime += dt;

      // rocket resupply collected during the wave
      const rockets = this.player.pickupRockets || 0;
      if (rockets > 0) {
        const rk = this.weapons.state[1];
        const before = rk.reserve === Infinity ? 0 : rk.reserve;
        rk.reserve = Math.min(rk.reserveMax, before + rockets);
        this.player.pickupRockets = 0;
        if (rk.reserve !== before) this.audio.play('pickup');
      }

      this.player.update(dt);
      this.weapons.update(dt);
      this.enemies.update(dt);
      this.pickups.update(dt, this.player);
      this.waves.update(dt);
      this.fx.update(dt);

      // camera shake offset (player.update already placed the camera)
      this.camera.position.add(this.fx.shakeOff);
      this.camShakeZ += (Math.sin(this.time * 42) * this.fx.shakeAmt * 0.012 - this.camShakeZ) * Math.min(1, 12 * dt);
      this.camera.rotation.z = this.camShakeZ;

      // HUD vitals
      this.ui.setHealth(this.player.health / this.player.maxHealth, this.player.health);
      this.ui.setShield(this.player.shield / this.player.maxShield);

      const boss = this.enemies.boss;
      if (boss && boss.alive) this.ui.bossBar(true, boss.hp / boss.maxHp, boss.def.name);

      // combo decay
      if (this.time - this.lastKillT > 3.2 && this.combo !== 1) {
        this.combo = 1;
        this.streak = 0;
        this.ui.setScore(this.score, 1);
      }

      // low-health heartbeat cue
      if (this.player.alive && this.player.health <= 25) {
        this._hpCue -= dt;
        if (this._hpCue <= 0) { this._hpCue = 2.4; this.audio.play('lowhp'); }
      }

      this._animateWorld(dt);
    } else if (this.state === 'menu') {
      this.menuAngle += dt * 0.1;
      const r = 32;
      this.camera.position.set(
        Math.sin(this.menuAngle) * r,
        10 + Math.sin(this.menuAngle * 0.8) * 3.5,
        Math.cos(this.menuAngle) * r
      );
      this.camera.lookAt(0, 3.2, 0);
      this.fx.update(dt);
      this._animateWorld(dt);
    } else if (this.state === 'gameover') {
      this.enemies.update(dt);
      this.fx.update(dt);
      this._animateWorld(dt);
    } else if (this.state === 'loading') {
      this.fx.update(dt);
      this._animateWorld(dt);
    }
    // paused: render the frozen frame

    if (this.bloom.enabled) this.composer.render();
    else this.renderer.render(this.scene, this.camera);

    this.input.endFrame();
  }

  _animateWorld(dt) {
    const anim = this.world.animated;
    if (!anim) return;
    for (let i = 0; i < anim.length; i++) anim[i].fn(this.time, dt);
  }
}

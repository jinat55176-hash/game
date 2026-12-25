import * as THREE from 'three';
import { Player } from '../src/player.js';
import { WeaponSystem } from '../src/weapons.js';
import { EnemyManager } from '../src/enemies.js';
import { FX } from '../src/fx.js';

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(75, 16/9, 0.08, 500);
scene.add(camera);
const world = { HALF: 44, obstacles: [], spawnPoints: [], raycastables: [] };
const audio = { play(n){ this.last = n; } };
const ui = { hitmarker(){}, setReloading(){}, setAmmoHud(){}, setSpread(){}, damageFlash(){},
             healFlash(){}, killFeed(){}, banner(){}, setScore(){}, setWave(){}, setHealth(){}, setShield(){},
             bossBar(){}, hint(){}, showScreen(){} };
const input = { dx:0, dy:0, wheel:0, buttons:0, pressed:new Set(),
  down(){return false;}, hit(c){ return this.pressed.has(c); }, endFrame(){ this.pressed.clear(); } };

const fx = new FX(scene);
const player = new Player(camera, input, world, audio, fx);
player.reset();
const enemies = new EnemyManager({ scene, world, fx, audio, player, ui });
const weapons = new WeaponSystem({ scene, camera, input, player, fx, audio, ui, enemies, world });

let kills = 0, drops = 0;
enemies.onKill = () => kills++;
enemies.onDrop = () => drops++;

const dt = 1/60;
// player at origin, yaw = PI faces +Z
player.pos.set(0, 0, 0); player.yaw = Math.PI; player.pitch = 0;

const results = {};
for (const [label, offsetZ, offsetX] of [['dead-ahead', 8, 0], ['off-axis', 8, 2.2], ['far', 30, 0]]) {
  player.pos.set(0, 0, 0);
  const e = enemies.spawn('sentry', new THREE.Vector3(offsetX, 0, offsetZ), 1);
  e.speed = 0;                       // freeze so the test is deterministic
  e.fireT = 999;
  kills = 0;
  let frames = 0, hitsBefore = 0;
  input.buttons = 1;                 // hold fire
  player.update(dt);
  while (frames < 240 && e.alive) {
    enemies.update(dt);
    scene.updateMatrixWorld(true);
    weapons.update(dt);
    input.endFrame();
    frames++;
  }
  input.buttons = 0;
  results[label] = { killed: !e.alive, frames, seconds: +(frames*dt).toFixed(2), shotsFired: weapons.shotsFired, hits: weapons.shotsHit };
  if (e.alive) { enemies._remove(e); enemies.list.length = 0; }
  weapons.shotsFired = 0; weapons.shotsHit = 0;
  weapons.state[0].mag = 30;
  enemies.reset();
}

// rocket splash test
enemies.reset();
const a = enemies.spawn('wasp', new THREE.Vector3(0,0,6), 1);
const b = enemies.spawn('wasp', new THREE.Vector3(1.5,0,6), 1);
const killed = enemies.damageArea(new THREE.Vector3(0,1,6), 7.5, 150);
results.rocket = { killed, aAlive: a.alive, bAlive: b.alive };

// reload test
weapons.state[0].mag = 0; weapons.state[0].reserve = Infinity;
input.pressed.add('KeyR');
weapons.update(dt); input.endFrame();
for (let i=0;i<120;i++){ weapons.update(dt); input.endFrame(); }
results.reload = { mag: weapons.state[0].mag, reloading: weapons.reloadT > 0 };

// weapon switch test
input.pressed.add('Digit2'); weapons.update(dt); input.endFrame();
results.switch = { index: weapons.index, name: weapons.cur.def.name, reserve: weapons.state[1].reserve };

console.log(JSON.stringify(results, null, 2));

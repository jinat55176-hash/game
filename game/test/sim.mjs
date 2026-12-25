// Headless logic simulation: no WebGL, but real three.js math + real AI code.
import * as THREE from 'three';
import { EnemyManager } from '../src/enemies.js';
import { WaveDirector } from '../src/waves.js';
import { Pickups } from '../src/pickups.js';

const scene = new THREE.Scene();
const world = {
  HALF: 44,
  obstacles: [
    { min: new THREE.Vector3(-3, 0, -3), max: new THREE.Vector3(3, 2, 3) },
    { min: new THREE.Vector3(10, 0, -12), max: new THREE.Vector3(13, 3.5, -9) },
  ],
  spawnPoints: Array.from({ length: 16 }, (_, i) => {
    const a = (i / 16) * Math.PI * 2, r = 39;
    return new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r);
  }),
  raycastables: [],
  animated: [],
};
const fx = { burst(){}, explosion(){}, ring(){}, impact(){}, shake(){}, sparkTrail(){}, setQuality(){} };
const audio = { play(){} };
const ui = { hitmarker(){}, setWave(){}, banner(){}, killFeed(){}, setHealth(){}, setShield(){} };
const player = {
  pos: new THREE.Vector3(0, 0, 30),
  alive: true,
  hp: 100,
  get eye() { return new THREE.Vector3(this.pos.x, this.pos.y + 1.62, this.pos.z); },
  takeDamage(n) { this.hp -= n; if (this.hp <= 0) this.alive = false; },
  heal(n) { this.hp = Math.min(100, this.hp + n); },
  addShield() {},
  pickupRockets: 0,
};

const enemies = new EnemyManager({ scene, world, fx, audio, player, ui });
let kills = 0, drops = 0;
enemies.onKill = () => kills++;
enemies.onDrop = () => drops++;
const waves = new WaveDirector({ enemies, player, audio, ui, world, music(){} });
const pickups = new Pickups(scene, audio, fx);

waves.start();
let t = 0;
const dt = 1 / 60;
const ray = new THREE.Raycaster();
let rayHits = 0, areaCalls = 0, proxCalls = 0, maxAlive = 0, bossSeen = false;

for (let frame = 0; frame < 60 * 260; frame++) {   // ~4.3 min of game time
  t += dt;
  // player wanders a bit
  player.pos.x = Math.sin(t * 0.3) * 20;
  player.pos.z = Math.cos(t * 0.21) * 20;
  if (!player.alive) { player.alive = true; player.hp = 100; }  // keep sim running

  enemies.update(dt);
  waves.update(dt);
  pickups.update(dt, player);
  maxAlive = Math.max(maxAlive, enemies.aliveCount);
  if (enemies.boss) bossSeen = true;

  // weapon-ish queries a few times per second
  if (frame % 6 === 0 && enemies.aliveCount) {
    const target = enemies.list[0];
    const c = target.center;
    ray.set(player.eye, c.clone().sub(player.eye).normalize());
    const hit = enemies.raycast(ray);
    if (hit) {
      rayHits++;
      enemies.damage(hit.enemy, 30, hit.point, new THREE.Vector3(0, 0, 1), true);
    }
    if (frame % 60 === 0) {
      areaCalls++;
      enemies.damageArea(target.center, 7.5, 150);
      proxCalls++;
      enemies.proximityHit(target.center, 1.3);
    }
  }
  // sanity on positions
  for (const e of enemies.list) {
    if (!Number.isFinite(e.pos.x) || !Number.isFinite(e.pos.y) || !Number.isFinite(e.pos.z)) {
      throw new Error('NaN position in ' + e.type);
    }
  }
}

console.log(JSON.stringify({
  wave: waves.wave, state: waves.state, kills, drops,
  aliveNow: enemies.aliveCount, maxAlive, bossSeen,
  rayHits, areaCalls, proxCalls,
  sceneChildren: scene.children.length,
  nanFree: true,
}, null, 2));

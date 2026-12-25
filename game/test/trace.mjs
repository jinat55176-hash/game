import * as THREE from 'three';
import { EnemyManager } from '../src/enemies.js';
import { WaveDirector } from '../src/waves.js';

const scene = new THREE.Scene();
const world = { HALF: 44, obstacles: [], spawnPoints: Array.from({length:16},(_,i)=>{
  const a=(i/16)*Math.PI*2, r=39; return new THREE.Vector3(Math.cos(a)*r,0,Math.sin(a)*r);
}), raycastables: [], animated: [] };
const fx={burst(){},explosion(){},ring(){},impact(){},shake(){},sparkTrail(){}};
const audio={play(){}};
const ui={hitmarker(){},setWave(n){console.log('  [ui] setWave',n);},banner(t){console.log('  [ui] banner:',t);},killFeed(){}};
const player={pos:new THREE.Vector3(0,0,30),alive:true,hp:100,
  get eye(){return new THREE.Vector3(this.pos.x,1.62,this.pos.z);},
  takeDamage(n){this.hp-=n;},heal(){},addShield(){},pickupRockets:0};

const enemies=new EnemyManager({scene,world,fx,audio,player,ui});
const origSpawn = enemies.spawn.bind(enemies);
enemies.spawn = (type,pos,wave)=>{ const e=origSpawn(type,pos,wave); console.log(`  spawn ${type} wave=${wave} total=${enemies.list.length}`); return e; };
enemies.onKill=(e)=>console.log('  kill', e.type);
enemies.onDrop=()=>{};

const waves=new WaveDirector({enemies,player,audio,ui,world,music(){}});
waves.start();
const dt=1/60;
for(let f=0; f<60*40; f++){
  if (f % 60 === 0) console.log(`t=${(f/60).toFixed(0)}s state=${waves.state} wave=${waves.wave} queue=${waves.queue.length} alive=${enemies.aliveCount} timer=${waves.timer.toFixed(2)} spawnT=${waves.spawnT.toFixed(2)}`);
  enemies.update(dt); waves.update(dt);
  if (f > 60*20) break;
}

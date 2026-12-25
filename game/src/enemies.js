// Enemies: drone AI (wasp / sentry / bulwark), boss Overseer, projectile system.
import * as THREE from 'three';

const TYPES = {
  wasp: {
    hp: 46, speed: 8.2, score: 100, color: 0xff5533, glow: 0xff6644,
    radius: 0.7, hover: 1.9, name: 'WASP',
  },
  sentry: {
    hp: 75, speed: 4.6, score: 150, color: 0xff2e88, glow: 0xff4d9e,
    radius: 0.8, hover: 2.3, name: 'SENTRY',
  },
  bulwark: {
    hp: 280, speed: 3.1, score: 300, color: 0xffaa33, glow: 0xffbb55,
    radius: 1.25, hover: 0, name: 'BULWARK',
  },
  boss: {
    hp: 2400, speed: 3.4, score: 5000, color: 0xff2e88, glow: 0xff2e88,
    radius: 3.4, hover: 4.2, name: 'OVERSEER',
  },
};

const _v = new THREE.Vector3();
const _v2 = new THREE.Vector3();

let nextId = 1;

class Enemy {
  constructor(mgr, type, pos, wave) {
    const def = TYPES[type];
    this.id = nextId++;
    this.type = type;
    this.def = def;
    this.mgr = mgr;
    this.alive = true;
    this.wave = wave;

    const hpScale = type === 'boss'
      ? 1 + 0.1 * Math.max(0, wave - 5)
      : 1 + 0.13 * (wave - 1);
    this.maxHp = Math.round(def.hp * hpScale);
    this.hp = this.maxHp;
    this.speed = def.speed * Math.min(1.7, 1 + 0.035 * (wave - 1));
    this.score = def.score;
    this.radius = def.radius;

    this.pos = pos.clone();
    this.vel = new THREE.Vector3();
    this.knock = new THREE.Vector3();
    this.state = 'seek';
    this.stateT = Math.random() * 2;
    this.fireT = 0.8 + Math.random() * 1.4;
    this.strafeDir = Math.random() < 0.5 ? -1 : 1;
    this.contactCd = 0;
    this.flashT = 0;
    this.phase = 1;
    this.summoned = { p2: false, p3: false };
    this.chargeTarget = null;
    this.stunT = 0;

    this.group = new THREE.Group();
    this._build();
    this.group.position.copy(pos);
    mgr.scene.add(this.group);
  }

  _build() {
    const def = this.def;
    const body = new THREE.MeshStandardMaterial({
      color: 0x1b212c, roughness: 0.5, metalness: 0.75,
      emissive: def.color, emissiveIntensity: 0.25,
    });
    const glow = new THREE.MeshStandardMaterial({
      color: 0x0a0d12, emissive: def.glow, emissiveIntensity: 2.6, roughness: 0.4,
    });
    this.mats = [body, glow];

    const g = this.group;
    if (this.type === 'wasp') {
      const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.5, 0), body);
      core.castShadow = true; g.add(core);
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.2, 10, 10), glow);
      eye.position.z = -0.32; g.add(eye);
      this.wings = [];
      for (const s of [-1, 1]) {
        const w = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.03, 0.28), glow);
        w.position.set(s * 0.5, 0.15, 0.1);
        g.add(w); this.wings.push(w);
      }
      const tail = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.5, 6), body);
      tail.rotation.x = Math.PI / 2; tail.position.z = 0.45; g.add(tail);
      this.hitMeshes = [core, eye];
    } else if (this.type === 'sentry') {
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.14, 8, 20), body);
      ring.castShadow = true; g.add(ring);
      this.ring = ring;
      const core = new THREE.Mesh(new THREE.SphereGeometry(0.34, 12, 12), glow);
      g.add(core);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.2, 0.5, 8), body);
      cone.rotation.x = Math.PI; cone.position.y = -0.55; g.add(cone);
      this.hitMeshes = [ring, core, cone];
    } else if (this.type === 'bulwark') {
      const torso = new THREE.Mesh(new THREE.BoxGeometry(1.7, 1.9, 1.3), body);
      torso.position.y = 1.15; torso.castShadow = true; g.add(torso);
      const head = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.55, 0.8), body);
      head.position.y = 2.35; g.add(head);
      const eye = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.12, 0.1), glow);
      eye.position.set(0, 2.35, -0.42); g.add(eye);
      // front armor shield
      const shield = new THREE.Mesh(new THREE.BoxGeometry(2.1, 2.3, 0.22), body);
      shield.position.set(0, 1.3, -0.95); shield.rotation.x = -0.1; g.add(shield);
      const shieldGlow = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.1, 0.05), glow);
      shieldGlow.position.set(0, 2.1, -1.08); g.add(shieldGlow);
      // legs
      this.legs = [];
      for (const s of [-1, 1]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(0.4, 1, 0.5), body);
        leg.position.set(s * 0.6, 0.5, 0.15); g.add(leg); this.legs.push(leg);
      }
      const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 1.1, 8), glow);
      arm.rotation.z = Math.PI / 2; arm.position.set(1.05, 1.5, -0.2); g.add(arm);
      this.hitMeshes = [torso, head, shield, eye];
    } else {
      // BOSS — Overseer
      const core = new THREE.Mesh(new THREE.SphereGeometry(1.7, 20, 16), body);
      core.castShadow = true; g.add(core);
      this.core = core;
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.75, 14, 14), glow);
      eye.position.z = -1.5; g.add(eye);
      this.eye = eye;
      this.rings = [];
      for (let i = 0; i < 2; i++) {
        const r = new THREE.Mesh(new THREE.TorusGeometry(2.6 + i * 0.7, 0.16, 8, 36), i ? glow : body);
        r.rotation.x = Math.PI / 2 + (i ? 0.5 : -0.3);
        g.add(r); this.rings.push(r);
      }
      this.plates = [];
      for (let i = 0; i < 6; i++) {
        const a = (i / 6) * Math.PI * 2;
        const p = new THREE.Mesh(new THREE.BoxGeometry(1.1, 1.9, 0.3), body);
        p.position.set(Math.cos(a) * 2.3, 0, Math.sin(a) * 2.3);
        p.lookAt(0, 0, 0);
        p.castShadow = true;
        g.add(p); this.plates.push(p);
      }
      this.hitMeshes = [core, eye, ...this.plates];
    }
    this.hitMeshes.forEach((m) => { m.userData.enemy = this; });
    this.mats.forEach((m) => { m.userData.enemy = this; });
  }

  get center() {
    _v.copy(this.group.position);
    if (this.type === 'bulwark') _v.y += 1.2;
    return _v.clone();
  }

  takeDamage(dmg, point, dir) {
    if (!this.alive) return;
    // bulwark front armor
    if (this.type === 'bulwark') {
      const fwd = _v2.set(0, 0, -1).applyQuaternion(this.group.quaternion);
      if (dir && fwd.dot(dir) > 0.55) dmg *= 0.4;
    }
    if (this.stunT > 0) dmg *= 1.35;
    dmg = Math.round(dmg);
    this.hp -= dmg;
    this.flashT = 0.09;
    this.mats[0].emissiveIntensity = 2.4;
    if (dir) this.knock.addScaledVector(dir, Math.min(6, dmg * 0.045));
    if (this.hp <= 0) this.die();
  }

  die() {
    if (!this.alive) return;
    this.alive = false;
    this.mgr._onKill(this);
    const c = this.center;
    if (this.type === 'boss') {
      this.mgr.fx.explosion(c, 9, 0xff2e88);
      this.mgr.fx.explosion(c.clone().add(new THREE.Vector3(2, 1, 1)), 7, 0xffaa33);
      this.mgr.fx.explosion(c.clone().add(new THREE.Vector3(-2, 0.5, -1.5)), 7, 0x6ceaff);
      this.mgr.audio.play('bossDie');
      this.mgr.fx.shake(1.2);
    } else {
      this.mgr.fx.explosion(c, this.type === 'bulwark' ? 3.4 : 1.8, this.def.color);
      this.mgr.audio.play('enemyDie');
      this.mgr.fx.shake(this.type === 'bulwark' ? 0.3 : 0.1);
    }
    this.mgr._remove(this);
  }

  update(dt) {
    if (!this.alive) return;
    const mgr = this.mgr;
    const player = mgr.player;
    const pPos = player.pos;
    const toPlayer = _v.copy(pPos).sub(this.pos);
    toPlayer.y = 0;
    const dist = toPlayer.length();
    const dirP = dist > 0.001 ? toPlayer.clone().normalize() : new THREE.Vector3(0, 0, 1);

    // flash decay
    if (this.flashT > 0) {
      this.flashT -= dt;
      if (this.flashT <= 0) this.mats[0].emissiveIntensity = 0.25;
    }
    // knockback decay
    if (this.knock.lengthSq() > 0.01) {
      this.pos.addScaledVector(this.knock, dt);
      this.knock.multiplyScalar(Math.max(0, 1 - 6 * dt));
    }
    this.stateT -= dt;
    this.contactCd -= dt;

    const desired = new THREE.Vector3();
    const hoverY = this.def.hover;

    switch (this.type) {
      case 'wasp': {
        if (this.state === 'dive') {
          desired.copy(this._diveDir || dirP).multiplyScalar(this.speed * 2.6);
          if (dist < 2.0 || this.stateT <= 0) {
            // detonate near player
            if (dist < 3.0) {
              mgr.audio.play('explosion');
              mgr.fx.explosion(this.center, 2.6, 0xff5533);
              player.takeDamage(16);
              mgr.fx.shake(0.4);
            } else {
              mgr.fx.burst(this.center, { count: 14, color: 0xff5533, speed: 6 });
            }
            this.die();
            return;
          }
        } else {
          const orbit = new THREE.Vector3(-dirP.z, 0, dirP.x).multiplyScalar(Math.sin(mgr.time * 2 + this.id) * 2.4);
          desired.copy(dirP).multiplyScalar(this.speed).add(orbit);
          if (dist < 9 && this.stateT <= 0 && player.alive) {
            this.state = 'dive'; this.stateT = 1.4;
            this._diveDir = dirP.clone();
            mgr.audio.play('dive');
          }
          if (this.stateT <= -3) this.stateT = 0.6;
        }
        break;
      }
      case 'sentry': {
        // keep mid range, strafe
        const ideal = 15;
        const radial = dist > ideal + 3 ? 1 : dist < ideal - 3 ? -1 : 0;
        const strafe = new THREE.Vector3(-dirP.z, 0, dirP.x).multiplyScalar(this.strafeDir);
        desired.copy(dirP).multiplyScalar(radial * this.speed)
          .addScaledVector(strafe, this.speed * 0.75);
        if (this.stateT <= 0) { this.strafeDir *= -1; this.stateT = 2 + Math.random() * 2; }
        this.fireT -= dt;
        if (this.fireT <= 0 && dist < 30 && player.alive) {
          this.fireT = Math.max(0.8, 1.9 - this.wave * 0.04) + Math.random() * 0.5;
          const from = this.center;
          const aim = player.eye.clone();
          aim.x += (Math.random() - 0.5) * 1.6;
          aim.y += (Math.random() - 0.5) * 1.0;
          const d = aim.sub(from).normalize();
          mgr.spawnBullet(from, d, 26, 11, this.def.glow);
          mgr.audio.play('enemyShot');
        }
        break;
      }
      case 'bulwark': {
        const ideal = 9;
        const radial = dist > ideal ? 1 : dist < ideal - 2.5 ? -1 : 0;
        desired.copy(dirP).multiplyScalar(radial * this.speed);
        this.fireT -= dt;
        if (this.fireT <= 0 && dist < 22 && player.alive && radial <= 0) {
          this.fireT = Math.max(1.4, 2.7 - this.wave * 0.05);
          const from = this.center.clone().add(new THREE.Vector3(0, 0.4, 0));
          for (let i = -1; i <= 1; i++) {
            const aim = player.eye.clone();
            const d = aim.sub(from).normalize();
            d.applyAxisAngle(new THREE.Vector3(0, 1, 0), i * 0.12);
            mgr.spawnBullet(from, d, 23, 9, 0xffcc66);
          }
          mgr.audio.play('enemyShot');
        }
        break;
      }
      case 'boss': {
        this._bossAI(dt, dist, dirP, desired);
        break;
      }
    }

    // integrate (2D + hover)
    this.vel.lerp(desired, Math.min(1, 5 * dt));
    this.pos.addScaledVector(this.vel, dt);
    this.pos.y += (hoverY - this.pos.y) * Math.min(1, 4 * dt) * (hoverY > 0 ? 1 : 0);
    if (hoverY === 0) this.pos.y = 0;

    // obstacle push-out (XZ)
    const R = this.radius * 0.75;
    for (const o of mgr.world.obstacles) {
      const overTop = this.pos.y >= o.max.y - 0.15 && hoverY > 0;
      if (overTop) continue;
      const nx = Math.max(o.min.x - R, Math.min(o.max.x + R, this.pos.x));
      const nz = Math.max(o.min.z - R, Math.min(o.max.z + R, this.pos.z));
      if (this.pos.x > o.min.x - R && this.pos.x < o.max.x + R &&
          this.pos.z > o.min.z - R && this.pos.z < o.max.z + R) {
        // inside expanded box → push out smallest axis
        const dxl = this.pos.x - (o.min.x - R), dxr = (o.max.x + R) - this.pos.x;
        const dzl = this.pos.z - (o.min.z - R), dzr = (o.max.z + R) - this.pos.z;
        const m = Math.min(dxl, dxr, dzl, dzr);
        if (m === dxl) this.pos.x = o.min.x - R;
        else if (m === dxr) this.pos.x = o.max.x + R;
        else if (m === dzl) this.pos.z = o.min.z - R;
        else this.pos.z = o.max.z + R;
      }
    }
    // arena bounds
    const B = mgr.world.HALF - this.radius * 0.6;
    this.pos.x = Math.max(-B, Math.min(B, this.pos.x));
    this.pos.z = Math.max(-B, Math.min(B, this.pos.z));

    // separation
    for (const other of mgr.list) {
      if (other === this || !other.alive) continue;
      const dx = other.pos.x - this.pos.x, dz = other.pos.z - this.pos.z;
      const rr = (this.radius + other.radius) * 0.72;
      const d2 = dx * dx + dz * dz;
      if (d2 < rr * rr && d2 > 0.0001) {
        const d = Math.sqrt(d2);
        const push = (rr - d) * 0.5;
        this.pos.x -= (dx / d) * push;
        this.pos.z -= (dz / d) * push;
      }
    }

    // face movement / player
    if (this.type !== 'bulwark' || dist > 0.1) {
      const face = this.type === 'sentry' || this.type === 'boss'
        ? new THREE.Vector3(pPos.x - this.pos.x, 0, pPos.z - this.pos.z)
        : (this.vel.lengthSq() > 0.4 ? this.vel.clone().setY(0) : dirP);
      if (face.lengthSq() > 0.001) {
        const targetYaw = Math.atan2(face.x, face.z) + Math.PI;
        let dy = targetYaw - this.group.rotation.y;
        while (dy > Math.PI) dy -= Math.PI * 2;
        while (dy < -Math.PI) dy += Math.PI * 2;
        this.group.rotation.y += dy * Math.min(1, 8 * dt);
      }
    }

    // cosmetic
    if (this.type === 'wasp' && this.wings) {
      this.wings.forEach((w, i) => { w.rotation.z = Math.sin(mgr.time * 40 + i) * 0.5; });
      this.group.position.y = this.pos.y + Math.sin(mgr.time * 6 + this.id) * 0.18;
    } else if (this.type === 'sentry') {
      this.ring.rotation.z += dt * 2.4;
      this.group.position.y = this.pos.y + Math.sin(mgr.time * 3 + this.id) * 0.22;
    } else if (this.type === 'bulwark') {
      const walk = mgr.time * 6;
      this.legs.forEach((l, i) => { l.position.y = 0.5 + Math.abs(Math.sin(walk + i * Math.PI)) * 0.12; });
      this.group.position.y = 0;
    } else if (this.type === 'boss') {
      this.rings[0].rotation.z += dt * 0.7;
      this.rings[1].rotation.z -= dt * 0.5;
      this.group.position.y = this.pos.y + Math.sin(mgr.time * 1.6) * 0.35;
      if (this.stunT > 0) this.group.rotation.z = Math.sin(mgr.time * 30) * 0.08;
      else this.group.rotation.z *= 0.9;
    }
    this.group.position.x = this.pos.x;
    this.group.position.z = this.pos.z;

    // wasp contact handled in dive; general body-block damage to player
    if (this.type !== 'wasp' && this.contactCd <= 0 && player.alive) {
      const d3 = this.pos.distanceTo(pPos);
      if (d3 < this.radius + 0.7) {
        if (this.type === 'boss' && this.state === 'dash') {
          player.takeDamage(32); this.contactCd = 1;
          mgr.fx.shake(0.8);
        } else if (this.type === 'bulwark') {
          player.takeDamage(12); this.contactCd = 1.2;
        }
      }
    }
  }

  _bossAI(dt, dist, dirP, desired) {
    const mgr = this.mgr;
    const player = mgr.player;

    // phase transitions
    const frac = this.hp / this.maxHp;
    if (this.phase === 1 && frac < 0.66) { this.phase = 2; mgr._bossPhase(this, 2); }
    if (this.phase === 2 && frac < 0.33) { this.phase = 3; mgr._bossPhase(this, 3); }

    this.fireT -= dt;

    if (this.state === 'stun') {
      desired.set(0, 0, 0);
      this.stunT -= dt;
      if (this.stunT <= 0) { this.state = 'seek'; this.fireT = 0.6; }
      return;
    }
    if (this.state === 'telegraph') {
      desired.set(0, 0, 0);
      if (this.stateT <= 0) {
        this.state = 'dash';
        this.stateT = 1.0;
        this._chargeDir = _v2.copy(player.pos).sub(this.pos).setY(0).normalize().clone();
        this._chargeDir.y = 0;
        mgr.audio.play('dive');
      }
      return;
    }
    if (this.state === 'dash') {
      desired.copy(this._chargeDir).multiplyScalar(this.speed * 8.5);
      if (this.stateT <= 0) {
        this.state = 'seek';
        this.fireT = 1.0;
        if (dist < 6) { mgr.fx.shake(0.6); }
      }
      return;
    }

    // seek: hold range ~17, drift
    const ideal = 17;
    const radial = dist > ideal + 2 ? 1 : dist < ideal - 2 ? -0.7 : 0;
    const strafe = new THREE.Vector3(-dirP.z, 0, dirP.x).multiplyScalar(Math.sin(mgr.time * 0.7) * 0.8);
    desired.copy(dirP).multiplyScalar(radial * this.speed).addScaledVector(strafe, this.speed);

    // attacks
    if (this.fireT <= 0 && player.alive) {
      const roll = Math.random();
      if (this.phase >= 2 && roll < 0.28 && dist > 8) {
        // charge telegraph
        this.state = 'telegraph';
        this.stateT = 0.85;
        mgr.audio.play('charge');
        mgr.fx.ring(this.center, { color: 0xff2e88, scale0: 2, scale1: 8, life: 0.85 });
        this.fireT = 4.5;
        return;
      }
      if (roll < 0.55) {
        // radial ring
        const n = this.phase === 1 ? 12 : this.phase === 2 ? 16 : 20;
        const off = mgr.time * 1.7;
        const from = this.center;
        for (let i = 0; i < n; i++) {
          const a = off + (i / n) * Math.PI * 2;
          const d = new THREE.Vector3(Math.cos(a), 0, Math.sin(a));
          mgr.spawnBullet(from, d, 15, 12, 0xff2e88, 0.28);
        }
        mgr.audio.play('enemyShot');
        this.fireT = this.phase === 1 ? 2.4 : this.phase === 2 ? 2.0 : 1.6;
      } else {
        // aimed 3-burst
        const from = this.center;
        for (let i = -1; i <= 1; i++) {
          const aim = player.eye.clone();
          const d = aim.sub(from).normalize();
          d.applyAxisAngle(new THREE.Vector3(0, 1, 0), i * 0.1);
          mgr.spawnBullet(from, d, 28, 13, 0xffaa33, 0.24);
        }
        mgr.audio.play('enemyShot');
        this.fireT = 1.5;
      }
      // summons
      if (this.phase >= 2 && !this.summoned.p2) {
        this.summoned.p2 = true;
        mgr._bossSummon(this, 3, 'wasp');
      }
      if (this.phase >= 3 && !this.summoned.p3) {
        this.summoned.p3 = true;
        mgr._bossSummon(this, 4, 'wasp');
      }
    }
  }
}

export class EnemyManager {
  constructor({ scene, world, fx, audio, player, ui }) {
    Object.assign(this, { scene, world, fx, audio, player, ui });
    this.list = [];
    this.bullets = [];
    this.boss = null;
    this.time = 0;
    this.onKill = null;   // (enemy) => void — score / feed
    this.onDrop = null;   // (pos, type) => void
    this.onBossPhase = null;
    this.onBossSpawn = null;

    // bullet pool
    this.bulletPool = [];
    for (let i = 0; i < 90; i++) {
      const m = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 8, 8),
        new THREE.MeshBasicMaterial({ color: 0xff2e88 })
      );
      m.visible = false;
      scene.add(m);
      this.bulletPool.push({ mesh: m, active: false, vel: new THREE.Vector3(), dmg: 0, life: 0, radius: 0.16 });
    }
    this._ray = new THREE.Raycaster();
  }

  get aliveCount() {
    let n = 0;
    for (const e of this.list) if (e.alive) n++;
    return n;
  }

  spawn(type, pos, wave) {
    const e = new Enemy(this, type, pos, wave);
    this.list.push(e);
    if (type === 'boss') {
      this.boss = e;
      if (this.onBossSpawn) this.onBossSpawn(e);
    }
    // spawn FX
    this.fx.ring(pos.clone().setY(0.1), { color: TYPES[type].glow, scale0: 0.5, scale1: 5, life: 0.5 });
    this.fx.burst(pos.clone().setY(1), { count: 18, color: TYPES[type].glow, speed: 6, life: 0.5 });
    return e;
  }

  _remove(e) {
    this.scene.remove(e.group);
    e.group.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      if (o.material && !Array.isArray(o.material)) o.material.dispose?.();
    });
    if (this.boss === e) this.boss = null;
  }

  reset() {
    for (const e of this.list) this._remove(e);
    this.list.length = 0;
    for (const b of this.bulletPool) { b.active = false; b.mesh.visible = false; }
    this.boss = null;
    this.time = 0;
  }

  _onKill(e) {
    if (this.onKill) this.onKill(e);
    // drops
    if (this.onDrop) {
      const r = Math.random();
      if (e.type !== 'boss') {
        if (r < 0.14) this.onDrop(e.center, 'health');
        else if (r < 0.26) this.onDrop(e.center, 'rocket');
      } else {
        this.onDrop(e.center, 'health');
        this.onDrop(e.center.clone().add(new THREE.Vector3(2, 0, 0)), 'rocket');
        this.onDrop(e.center.clone().add(new THREE.Vector3(-2, 0, 0)), 'rocket');
      }
    }
  }

  _bossPhase(boss, phase) {
    if (this.onBossPhase) this.onBossPhase(boss, phase);
    this.fx.ring(boss.center, { color: 0xff2e88, scale0: 3, scale1: 16, life: 0.7 });
    this.audio.play('boss');
    this.fx.shake(0.5);
  }

  _bossSummon(boss, n, type) {
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + Math.random();
      const p = boss.center.clone().add(new THREE.Vector3(Math.cos(a) * 6, 0, Math.sin(a) * 6));
      p.y = 0;
      const B = this.world.HALF - 2;
      p.x = Math.max(-B, Math.min(B, p.x));
      p.z = Math.max(-B, Math.min(B, p.z));
      this.spawn(type, p, boss.wave);
    }
  }

  // ---------- bullets ----------
  spawnBullet(pos, dir, speed, dmg, color, radius = 0.16) {
    const b = this.bulletPool.find((x) => !x.active);
    if (!b) return;
    b.active = true;
    b.mesh.visible = true;
    b.mesh.material.color.setHex(color);
    b.mesh.scale.setScalar(radius / 0.16);
    b.mesh.position.copy(pos);
    b.vel.copy(dir).multiplyScalar(speed);
    b.dmg = dmg;
    b.life = 4;
    b.radius = radius;
    b.color = color;
  }

  _updateBullets(dt) {
    const p = this.player;
    for (const b of this.bulletPool) {
      if (!b.active) continue;
      b.life -= dt;
      b.mesh.position.addScaledVector(b.vel, dt);
      const bp = b.mesh.position;
      let dead = b.life <= 0;
      if (!dead && p.alive) {
        const target = _v.set(p.pos.x, p.pos.y + 1.0, p.pos.z);
        if (bp.distanceTo(target) < 0.85 + b.radius) {
          p.takeDamage(b.dmg);
          this.fx.impact(bp.clone(), b.vel.clone().normalize().negate(), b.color || 0xff2e88);
          dead = true;
        }
      }
      if (!dead) {
        if (bp.y < 0.06) dead = true;
        const B = this.world.HALF;
        if (Math.abs(bp.x) > B || Math.abs(bp.z) > B) dead = true;
        if (!dead) for (const o of this.world.obstacles) {
          if (bp.x > o.min.x && bp.x < o.max.x && bp.y > o.min.y && bp.y < o.max.y && bp.z > o.min.z && bp.z < o.max.z) {
            dead = true; break;
          }
        }
      }
      if (dead) {
        if (b.life > 0) this.fx.burst(bp, { count: 5, color: b.color || 0xff2e88, speed: 3, life: 0.3, gravity: 4 });
        b.active = false;
        b.mesh.visible = false;
      }
    }
  }

  // ---------- queries for weapons ----------
  raycast(raycaster) {
    const meshes = [];
    for (const e of this.list) {
      if (!e.alive) continue;
      for (const m of e.hitMeshes) meshes.push(m);
    }
    if (!meshes.length) return null;
    const hits = raycaster.intersectObjects(meshes, false);
    if (!hits.length) return null;
    const h = hits[0];
    const enemy = h.object.userData.enemy;
    if (!enemy || !enemy.alive) return null;
    return { enemy, point: h.point, distance: h.distance, normal: h.face ? h.face.normal.clone().transformDirection(h.object.matrixWorld) : null };
  }

  proximityHit(pos, r) {
    for (const e of this.list) {
      if (!e.alive) continue;
      const c = e.center;
      if (pos.distanceTo(c) < r + e.radius) return e;
    }
    return null;
  }

  damage(enemy, amount, point, dir, fromPlayer) {
    if (!enemy.alive) return;
    enemy.takeDamage(amount, point, dir);
    this.audio.play(enemy.mats[0].emissiveIntensity > 1 ? 'armorHit' : 'hit');
    if (fromPlayer && enemy.hp > 0) this.ui.hitmarker(false);
  }

  damageArea(pos, radius, amount) {
    let killed = 0;
    for (const e of this.list) {
      if (!e.alive) continue;
      const c = e.center;
      const d = c.distanceTo(pos);
      if (d > radius + e.radius) continue;
      const falloff = 1 - Math.min(0.75, (d / radius) * 0.75);
      const wasAlive = e.alive;
      const dir = c.clone().sub(pos).normalize();
      e.takeDamage(amount * falloff, c, dir);
      if (wasAlive && !e.alive) killed++;
    }
    return killed;
  }

  update(dt) {
    this.time += dt;
    for (const e of this.list) e.update(dt);
    // prune dead
    for (let i = this.list.length - 1; i >= 0; i--) {
      if (!this.list[i].alive) this.list.splice(i, 1);
    }
    this._updateBullets(dt);
  }
}

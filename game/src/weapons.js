// Weapons: hitscan pulse rifle, projectile rocket launcher, FPS viewmodel.
import * as THREE from 'three';

const DEFS = [
  {
    key: 'rifle', name: 'VX-9 PULSE RIFLE',
    mag: 30, dmg: 24, rof: 0.098, reload: 1.25, auto: true,
    spread: 0.011, zoomFov: 56, color: 0x6ceaff,
  },
  {
    key: 'rocket', name: 'RL-7 ROCKET LAUNCHER',
    mag: 1, dmg: 150, splash: 7.5, rof: 1.1, reload: 1.85, auto: false,
    spread: 0.004, zoomFov: 60, color: 0xffb02e, projectile: true,
  },
];

export class WeaponSystem {
  constructor({ scene, camera, input, player, fx, audio, ui, enemies, world }) {
    Object.assign(this, { scene, camera, input, player, fx, audio, ui, enemies, world });

    this.state = DEFS.map((d, i) => ({
      def: d,
      mag: d.mag,
      reserve: i === 0 ? Infinity : 4,
      reserveMax: i === 0 ? Infinity : 8,
    }));
    this.index = 0;
    this.cooldown = 0;
    this.reloadT = 0;
    this.reloadTotal = 0;
    this.kick = 0;          // recoil 0..1
    this.ads = 0;           // aim-down-sights blend
    this.spreadPx = 8;
    this.shotsFired = 0;
    this.shotsHit = 0;
    this.rockets = [];
    this.ray = new THREE.Raycaster();
    this.ray.far = 160;

    this._buildViewmodel();
  }

  get cur() { return this.state[this.index]; }

  reset() {
    this.state[0].mag = DEFS[0].mag;
    this.state[1].mag = DEFS[1].mag;
    this.state[1].reserve = 4;
    this.index = 0;
    this.cooldown = 0; this.reloadT = 0; this.kick = 0; this.ads = 0;
    this.shotsFired = 0; this.shotsHit = 0;
    for (const r of this.rockets) this.scene.remove(r.mesh);
    this.rockets.length = 0;
    this._updateUI();
  }

  // ---------- viewmodel ----------
  _buildViewmodel() {
    const g = new THREE.Group();
    const dark = new THREE.MeshStandardMaterial({ color: 0x141a24, roughness: 0.5, metalness: 0.75 });
    const glow = new THREE.MeshStandardMaterial({ color: 0x0a1420, emissive: 0x3ce0ff, emissiveIntensity: 2.2, roughness: 0.4 });
    const hot = new THREE.MeshStandardMaterial({ color: 0x1a1208, emissive: 0xffb02e, emissiveIntensity: 2.0, roughness: 0.4 });

    const box = (w, h, d, mat, x, y, z) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
      m.position.set(x, y, z); g.add(m); return m;
    };

    // rifle body
    box(0.075, 0.11, 0.52, dark, 0, 0, -0.1);          // receiver
    box(0.05, 0.05, 0.4, dark, 0, 0.02, -0.42);        // barrel shroud
    box(0.03, 0.03, 0.16, glow, 0, 0.055, -0.3);       // top glow strip
    box(0.06, 0.14, 0.1, dark, 0, -0.1, 0.02);         // grip
    box(0.07, 0.09, 0.2, dark, 0, -0.04, 0.16);        // stock
    box(0.09, 0.05, 0.14, glow, 0, -0.005, -0.2);      // side cell
    this.muzzleObj = new THREE.Object3D();
    this.muzzleObj.position.set(0, 0.02, -0.64);
    g.add(this.muzzleObj);

    // rocket barrel (hidden unless selected)
    this.rocketTube = new THREE.Group();
    const tube = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.62, 12), dark);
    tube.rotation.x = Math.PI / 2;
    this.rocketTube.add(tube);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.075, 0.014, 6, 16), hot);
    ring.position.z = -0.31; this.rocketTube.add(ring);
    const ring2 = ring.clone(); ring2.position.z = 0.3; this.rocketTube.add(ring2);
    this.rocketTube.position.set(0, 0.03, -0.18);
    this.rocketTube.visible = false;
    g.add(this.rocketTube);

    g.position.set(0.24, -0.22, -0.45);
    g.rotation.y = 0.06;
    this.vmBase = g.position.clone();
    this.vm = g;
    this.camera.add(g);
    this.scene.add(this.camera);
  }

  switchTo(i) {
    if (i === this.index || i < 0 || i > 1) return;
    this.index = i;
    this.reloadT = 0;
    this.kick = Math.max(this.kick, 0.5);
    this.audio.play('switch');
    this.vm.visible = true;
    this.vm.rotation.z = 0.4;
    this._updateUI();
  }

  startReload() {
    const s = this.cur;
    if (this.reloadT > 0) return;
    if (s.mag >= s.def.mag) return;
    if (s.reserve <= 0) return;
    this.reloadT = s.def.reload;
    this.reloadTotal = s.def.reload;
    this.audio.play('reload');
    this.ui.setReloading(true);
  }

  // ---------- main update ----------
  update(dt) {
    if (this.cooldown > 0) this.cooldown -= dt;

    // switching
    if (this.input.hit('Digit1')) this.switchTo(0);
    if (this.input.hit('Digit2')) this.switchTo(1);
    if (this.input.hit('KeyQ')) this.switchTo(1 - this.index);
    if (this.input.wheel !== 0) this.switchTo(1 - this.index);

    const s = this.cur;

    // reload progress
    if (this.reloadT > 0) {
      this.reloadT -= dt;
      if (this.reloadT <= 0) {
        const need = s.def.mag - s.mag;
        const take = Math.min(need, s.reserve);
        s.mag += take;
        if (s.reserve !== Infinity) s.reserve -= take;
        this.ui.setReloading(false);
        this._updateUI();
      }
    }

    // ADS (RMB)
    const wantAds = (this.input.buttons & 2) ? 1 : 0;
    this.ads += (wantAds - this.ads) * Math.min(1, 10 * dt);
    const wantFov = 75 - (75 - s.def.zoomFov) * this.ads;
    if (Math.abs(this.camera.fov - wantFov) > 0.05 && !this.player.sprinting) {
      this.camera.fov += (wantFov - this.camera.fov) * Math.min(1, 9 * dt);
      this.camera.updateProjectionMatrix();
    }

    // fire
    const wantFire = (this.input.buttons & 1) !== 0;
    if (wantFire && this.cooldown <= 0 && this.reloadT <= 0) {
      if (s.mag <= 0) {
        if (s.reserve > 0) this.startReload();
        else { this.audio.play('dryfire'); this.cooldown = 0.45; }
      } else {
        this._fire(s);
        this.cooldown = s.def.rof;
        if (!s.def.auto) this.cooldown = Math.max(this.cooldown, s.def.rof);
      }
    }
    if (this.input.hit('KeyR')) this.startReload();

    // recoil / kick decay
    this.kick = Math.max(0, this.kick - dt * 6.5);

    // viewmodel motion
    const bob = this.player.bobAmp;
    const bt = this.player.bobT;
    const swayX = THREE.MathUtils.clamp(-this.input.dx * 0.0006, -0.03, 0.03);
    const swayY = THREE.MathUtils.clamp(this.input.dy * 0.0006, -0.03, 0.03);
    const reloading = this.reloadT > 0;
    const reloadDip = reloading ? Math.sin((1 - this.reloadT / this.reloadTotal) * Math.PI) * 0.16 : 0;
    this.vm.position.set(
      this.vmBase.x + Math.cos(bt) * 0.012 * bob + swayX,
      this.vmBase.y + Math.sin(bt * 2) * 0.01 * bob + swayY - reloadDip - this.ads * 0.02,
      this.vmBase.z + this.kick * 0.07 + this.ads * 0.06
    );
    this.vm.rotation.set(
      -this.kick * 0.14 + (reloading ? 0.5 : 0),
      0.06 - this.ads * 0.06,
      THREE.MathUtils.lerp(this.vm.rotation.z, 0, Math.min(1, 10 * dt)) + (reloading ? 0.2 : 0)
    );
    this.vm.scale.setScalar(1 - this.ads * 0.06);
    this.rocketTube.visible = this.index === 1;
    this.vm.children[0].visible = this.index === 0; // rifle body stays, rocket overlays — hide glow when rocket? keep simple:
    if (this.index === 1) this.vm.rotation.y = -0.02;

    // spread → crosshair
    const hSpeed = Math.hypot(this.player.vel.x, this.player.vel.z);
    let gap = 6 + hSpeed * 1.15 + this.kick * 26 + (this.player.grounded ? 0 : 10);
    gap *= 1 - this.ads * 0.55;
    if (reloading) gap += 6;
    this.spreadPx = gap;
    this.ui.setSpread(gap);

    // update rockets
    this._updateRockets(dt);

    this.ui.setAmmoHud(s.mag, s.reserve, s.def.name, this.index, s.mag <= Math.ceil(s.def.mag * 0.3));
  }

  _fire(s) {
    const def = s.def;
    this.shotsFired++;
    s.mag--;
    this.kick = Math.min(1, this.kick + (def.projectile ? 0.9 : 0.42));
    this.fx.shake(def.projectile ? 0.34 : 0.09);
    this.audio.play(def.projectile ? 'rocket' : 'shot');

    const eye = this.player.eye.clone();
    const dir = this.player.forwardDir();

    // spread
    let spread = def.spread * (1 + Math.hypot(this.player.vel.x, this.player.vel.z) * 0.06);
    spread *= 1 - this.ads * 0.45;
    if (spread > 0) {
      const up = new THREE.Vector3(0, 1, 0);
      const right = new THREE.Vector3().crossVectors(dir, up).normalize();
      const realUp = new THREE.Vector3().crossVectors(right, dir).normalize();
      const a = Math.random() * Math.PI * 2;
      const r = Math.sqrt(Math.random()) * spread;
      dir.addScaledVector(right, Math.cos(a) * r).addScaledVector(realUp, Math.sin(a) * r).normalize();
    }

    const muzzle = this.muzzleObj.getWorldPosition(new THREE.Vector3());

    if (def.projectile) {
      this._spawnRocket(muzzle, dir);
      this.fx.muzzle(muzzle, 0xffb02e);
      return;
    }

    // hitscan
    this.ray.set(eye, dir);
    const eHit = this.enemies.raycast(this.ray);
    const wHits = this.ray.intersectObjects(this.world.raycastables, false);
    const wHit = wHits.length ? wHits[0] : null;

    let end;
    if (eHit && (!wHit || eHit.distance < wHit.distance)) {
      end = eHit.point.clone();
      this.shotsHit++;
      this.enemies.damage(eHit.enemy, def.dmg, eHit.point, dir, true);
      this.fx.impact(eHit.point, eHit.normal || dir.clone().negate(), 0xffdd88);
      this.ui.hitmarker(eHit.enemy.hp <= 0);
    } else if (wHit) {
      end = wHit.point.clone();
      const n = wHit.face ? wHit.face.normal.clone().transformDirection(wHit.object.matrixWorld) : dir.clone().negate();
      this.fx.impact(wHit.point, n, 0x6ceaff);
    } else {
      end = eye.clone().addScaledVector(dir, 120);
    }
    this.fx.tracer(muzzle, end, 0x6ceaff, 0.03);
    this.fx.muzzle(muzzle, 0x9df1ff);
  }

  _spawnRocket(pos, dir) {
    const g = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.CylinderGeometry(0.09, 0.09, 0.42, 10),
      new THREE.MeshStandardMaterial({ color: 0x222833, roughness: 0.5, metalness: 0.7 })
    );
    body.rotation.x = Math.PI / 2; g.add(body);
    const nose = new THREE.Mesh(
      new THREE.ConeGeometry(0.09, 0.2, 10),
      new THREE.MeshStandardMaterial({ color: 0x331111, emissive: 0xff4433, emissiveIntensity: 1.6 })
    );
    nose.rotation.x = -Math.PI / 2; nose.position.z = -0.3; g.add(nose);
    const glow = new THREE.Mesh(
      new THREE.SphereGeometry(0.1, 8, 8),
      new THREE.MeshBasicMaterial({ color: 0xffcc66 })
    );
    glow.position.z = 0.24; g.add(glow);
    g.position.copy(pos);
    g.lookAt(pos.clone().add(dir));
    this.scene.add(g);
    this.rockets.push({
      mesh: g,
      vel: dir.clone().multiplyScalar(42).add(new THREE.Vector3(0, 1.5, 0)),
      pos: pos.clone(),
      life: 5,
      trailT: 0,
    });
  }

  _updateRockets(dt) {
    for (let i = this.rockets.length - 1; i >= 0; i--) {
      const r = this.rockets[i];
      r.life -= dt;
      r.vel.y -= 4.5 * dt;
      const step = r.vel.clone().multiplyScalar(dt);
      r.pos.add(step);
      r.mesh.position.copy(r.pos);
      r.mesh.lookAt(r.pos.clone().add(r.vel));

      r.trailT -= dt;
      if (r.trailT <= 0) { r.trailT = 0.02; this.fx.sparkTrail(r.pos, 0xff9944); }

      let boom = false;
      // enemies
      const ec = this.enemies.proximityHit(r.pos, 1.3);
      if (ec) boom = true;
      // world
      if (!boom && r.pos.y <= 0.12) boom = true;
      if (!boom) {
        const B = this.world.HALF - 0.3;
        if (Math.abs(r.pos.x) > B || Math.abs(r.pos.z) > B) boom = true;
        for (const o of this.world.obstacles) {
          if (r.pos.x > o.min.x - 0.25 && r.pos.x < o.max.x + 0.25 &&
              r.pos.z > o.min.z - 0.25 && r.pos.z < o.max.z + 0.25 &&
              r.pos.y > o.min.y - 0.25 && r.pos.y < o.max.y + 0.25) { boom = true; break; }
        }
      }
      if (r.life <= 0) boom = true;

      if (boom) {
        this._explodeRocket(r.pos.clone());
        this.scene.remove(r.mesh);
        this.rockets.splice(i, 1);
      }
    }
  }

  _explodeRocket(pos) {
    if (pos.y < 0.3) pos.y = 0.35;
    this.fx.explosion(pos, 7.5, 0xff8833);
    this.audio.play('explosion');
    const killed = this.enemies.damageArea(pos, 7.5, 150);
    this.shotsHit += killed > 0 ? 1 : 0;
    const pd = pos.distanceTo(this.player.pos);
    this.fx.shake(THREE.MathUtils.clamp(0.75 - pd * 0.03, 0.12, 0.75));
    if (pd < 6 && this.player.alive) {
      // light splash vibration only — no self damage, but push camera
      this.fx.shake(0.3 * (1 - pd / 6));
    }
  }

  _updateUI() {
    const s = this.cur;
    this.ui.setAmmoHud(s.mag, s.reserve, s.def.name, this.index, false);
    this.ui.setReloading(false);
  }
}

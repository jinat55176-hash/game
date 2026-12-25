// VFX: pooled particle field, tracers, shockwaves, explosion lights, camera shake.
import * as THREE from 'three';

const MAX_P = 2400;

export class FX {
  constructor(scene) {
    this.scene = scene;
    this.shakeAmt = 0;
    this.shakeOff = new THREE.Vector3();

    // ---- particle field ----
    const geo = new THREE.BufferGeometry();
    this.pPos = new Float32Array(MAX_P * 3);
    this.pCol = new Float32Array(MAX_P * 3);
    for (let i = 0; i < MAX_P; i++) this.pPos[i * 3 + 1] = -9999;
    geo.setAttribute('position', new THREE.BufferAttribute(this.pPos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(this.pCol, 3));
    this.pGeo = geo;
    const mat = new THREE.PointsMaterial({
      size: 0.22, sizeAttenuation: true, vertexColors: true,
      transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.points = new THREE.Points(geo, mat);
    this.points.frustumCulled = false;
    scene.add(this.points);

    this.p = []; // {x,y,z,vx,vy,vz,life,max,r,g,b,drag,grav}
    this.pCursor = 0;

    // ---- tracers ----
    this.tracers = [];
    const tGeo = new THREE.BoxGeometry(1, 1, 1);
    for (let i = 0; i < 40; i++) {
      const m = new THREE.Mesh(tGeo, new THREE.MeshBasicMaterial({
        color: 0x3ce0ff, transparent: true, opacity: 0.9,
        blending: THREE.AdditiveBlending, depthWrite: false,
      }));
      m.visible = false;
      scene.add(m);
      this.tracers.push({ mesh: m, life: 0 });
    }

    // ---- shock rings ----
    this.rings = [];
    const rGeo = new THREE.RingGeometry(0.85, 1, 48);
    for (let i = 0; i < 14; i++) {
      const m = new THREE.Mesh(rGeo, new THREE.MeshBasicMaterial({
        color: 0xffffff, transparent: true, opacity: 0.9, side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending, depthWrite: false,
      }));
      m.visible = false;
      scene.add(m);
      this.rings.push({ mesh: m, life: 0, max: 1, scale0: 1, scale1: 4 });
    }

    // ---- explosion flash lights ----
    this.lights = [];
    for (let i = 0; i < 4; i++) {
      const l = new THREE.PointLight(0xffaa44, 0, 26, 2);
      l.visible = false;
      scene.add(l);
      this.lights.push({ light: l, life: 0, max: 1, peak: 60 });
    }

    // ---- fireball blobs ----
    this.blobs = [];
    const bGeo = new THREE.IcosahedronGeometry(1, 1);
    for (let i = 0; i < 12; i++) {
      const m = new THREE.Mesh(bGeo, new THREE.MeshBasicMaterial({
        color: 0xffffff, transparent: true, opacity: 0.9,
        blending: THREE.AdditiveBlending, depthWrite: false,
      }));
      m.visible = false;
      scene.add(m);
      this.blobs.push({ mesh: m, life: 0, max: 0.5, s0: 0.5, s1: 3 });
    }
  }

  setQuality(budget) { this.budget = budget; }

  _emit(x, y, z, vx, vy, vz, life, r, g, b, grav = 0, drag = 0.98) {
    if (this.p.length >= MAX_P) {
      // recycle oldest
      const idx = this.pCursor % MAX_P; this.pCursor++;
      const old = this.p[idx];
      if (old) { old.life = 0; }
    }
    const idx = this.pCursor++ % MAX_P;
    this.p[idx] = { x, y, z, vx, vy, vz, life, max: life, r, g, b, grav, drag, i: idx };
  }

  burst(pos, { count = 20, color = 0xffffff, speed = 6, life = 0.6, up = 0.5, spread = 1, gravity = 9 } = {}) {
    const c = new THREE.Color(color);
    const n = Math.min(count, this.budget || count);
    for (let i = 0; i < n; i++) {
      const th = Math.random() * Math.PI * 2;
      const ph = Math.acos(1 - Math.random() * 2);
      const sp = speed * (0.35 + Math.random() * 0.65) * spread;
      this._emit(
        pos.x, pos.y, pos.z,
        Math.sin(ph) * Math.cos(th) * sp,
        Math.abs(Math.cos(ph)) * sp * up + Math.random() * sp * 0.4,
        Math.sin(ph) * Math.sin(th) * sp,
        life * (0.5 + Math.random() * 0.7),
        c.r, c.g, c.b,
        gravity, 0.965
      );
    }
  }

  sparkTrail(pos, color = 0x3ce0ff) {
    const c = new THREE.Color(color);
    for (let i = 0; i < 2; i++) {
      this._emit(
        pos.x + (Math.random() - 0.5) * 0.2, pos.y + (Math.random() - 0.5) * 0.2, pos.z + (Math.random() - 0.5) * 0.2,
        (Math.random() - 0.5) * 1.2, Math.random() * 1.4, (Math.random() - 0.5) * 1.2,
        0.35, c.r, c.g, c.b, 3, 0.94
      );
    }
  }

  tracer(from, to, color = 0x3ce0ff, width = 0.035) {
    const t = this.tracers.find((x) => x.life <= 0) || this.tracers[0];
    const m = t.mesh;
    const dir = new THREE.Vector3().subVectors(to, from);
    const len = dir.length();
    if (len < 0.01) return;
    m.position.copy(from).addScaledVector(dir, 0.5);
    m.scale.set(width, width, len);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir.normalize());
    m.material.color.setHex(color);
    m.material.opacity = 0.95;
    m.visible = true;
    t.life = 0.07;
  }

  ring(pos, { color = 0xffffff, scale0 = 0.5, scale1 = 5, life = 0.45, horizontal = true } = {}) {
    const r = this.rings.find((x) => x.life <= 0) || this.rings[0];
    r.mesh.position.copy(pos);
    r.mesh.rotation.set(horizontal ? -Math.PI / 2 : 0, 0, Math.random() * 3);
    if (!horizontal) r.mesh.lookAt(0, pos.y, 0);
    r.mesh.material.color.setHex(color);
    r.mesh.material.opacity = 0.9;
    r.mesh.scale.setScalar(scale0);
    r.mesh.visible = true;
    r.life = life; r.max = life; r.scale0 = scale0; r.scale1 = scale1;
  }

  flash(pos, color = 0xffaa44, peak = 70, range = 26) {
    const l = this.lights.find((x) => x.life <= 0) || this.lights[0];
    l.light.position.copy(pos);
    l.light.color.setHex(color);
    l.light.visible = true;
    l.life = 0.35; l.max = 0.35; l.peak = peak;
    l.light.intensity = peak;
    l.light.distance = range;
  }

  _blob(pos, color, s0, s1, life) {
    const b = this.blobs.find((x) => x.life <= 0);
    if (!b) return;
    b.mesh.position.copy(pos);
    b.mesh.material.color.setHex(color);
    b.mesh.material.opacity = 0.95;
    b.mesh.scale.setScalar(s0);
    b.mesh.visible = true;
    b.life = life; b.max = life; b.s0 = s0; b.s1 = s1;
    b.mesh.rotation.set(Math.random() * 3, Math.random() * 3, Math.random() * 3);
  }

  impact(pos, normal, color = 0x3ce0ff) {
    this.burst(pos, { count: 10, color, speed: 5.5, life: 0.4, up: 0.8, gravity: 12 });
    if (normal) {
      const p = pos.clone().addScaledVector(normal, 0.05);
      this.ring(p, { color, scale0: 0.1, scale1: 1.1, life: 0.22, horizontal: false });
    }
  }

  muzzle(pos, color = 0x9df1ff) {
    this.burst(pos, { count: 6, color, speed: 7, life: 0.14, up: 0.6, gravity: 2 });
    this.flash(pos, color, 26, 12);
  }

  explosion(pos, radius = 6, color = 0xff8833) {
    const s1 = radius * 0.85;
    this._blob(pos, color, 0.4, s1 * 0.75, 0.4);
    this._blob(pos, 0xffdd66, 0.3, s1 * 0.45, 0.3);
    this.burst(pos, { count: Math.round(46 * (radius / 6)), color, speed: radius * 1.9, life: 0.75, up: 0.7, gravity: 8 });
    this.burst(pos, { count: 16, color: 0x3a3f4a, speed: radius, life: 1.1, up: 1.2, gravity: -2 });
    this.ring(pos, { color, scale0: 0.6, scale1: radius * 1.6, life: 0.45 });
    this.flash(pos, color, 110, radius * 5);
  }

  shake(amount) { this.shakeAmt = Math.min(1.6, this.shakeAmt + amount); }

  update(dt) {
    // particles
    const P = this.p, pos = this.pPos, col = this.pCol;
    let alive = 0;
    for (let k = 0; k < P.length; k++) {
      const p = P[k];
      if (!p || p.life <= 0) continue;
      p.life -= dt;
      if (p.life <= 0) { pos[p.i * 3 + 1] = -9999; P[k] = null; continue; }
      p.vx *= p.drag; p.vz *= p.drag;
      p.vy -= p.grav * dt;
      p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt;
      if (p.y < 0.03 && p.grav > 0) { p.y = 0.03; p.vy *= -0.35; p.vx *= 0.7; p.vz *= 0.7; }
      const f = Math.min(1, p.life / (p.max * 0.6));
      pos[p.i * 3] = p.x; pos[p.i * 3 + 1] = p.y; pos[p.i * 3 + 2] = p.z;
      col[p.i * 3] = p.r * f; col[p.i * 3 + 1] = p.g * f; col[p.i * 3 + 2] = p.b * f;
      alive++;
    }
    this.pGeo.attributes.position.needsUpdate = true;
    this.pGeo.attributes.color.needsUpdate = true;

    // tracers
    for (const t of this.tracers) {
      if (t.life > 0) {
        t.life -= dt;
        t.mesh.material.opacity = Math.max(0, t.life / 0.07) * 0.95;
        if (t.life <= 0) t.mesh.visible = false;
      }
    }
    // rings
    for (const r of this.rings) {
      if (r.life > 0) {
        r.life -= dt;
        const f = 1 - r.life / r.max;
        r.mesh.scale.setScalar(r.scale0 + (r.scale1 - r.scale0) * f);
        r.mesh.material.opacity = 0.9 * (1 - f);
        if (r.life <= 0) r.mesh.visible = false;
      }
    }
    // lights
    for (const l of this.lights) {
      if (l.life > 0) {
        l.life -= dt;
        const f = l.life / l.max;
        l.light.intensity = l.peak * f * f;
        if (l.life <= 0) { l.light.visible = false; l.light.intensity = 0; }
      }
    }
    // blobs
    for (const b of this.blobs) {
      if (b.life > 0) {
        b.life -= dt;
        const f = 1 - b.life / b.max;
        b.mesh.scale.setScalar(b.s0 + (b.s1 - b.s0) * f);
        b.mesh.material.opacity = 0.95 * (1 - f) * (1 - f);
        b.mesh.rotation.x += dt * 2; b.mesh.rotation.y += dt * 3;
        if (b.life <= 0) b.mesh.visible = false;
      }
    }
    // shake decay + offset
    this.shakeAmt = Math.max(0, this.shakeAmt - dt * 2.6);
    const s = this.shakeAmt * this.shakeAmt * 0.42;
    this.shakeOff.set(
      (Math.random() - 0.5) * s,
      (Math.random() - 0.5) * s,
      (Math.random() - 0.5) * s * 0.4
    );
  }
}

// Player: FPS movement, collision, health/shield, camera feel.
import * as THREE from 'three';

const RADIUS = 0.45;
const EYE = 1.62;
const GRAVITY = 24;
const STEP_H = 0.62;

export class Player {
  constructor(camera, input, world, audio, fx) {
    this.camera = camera;
    this.input = input;
    this.world = world;
    this.audio = audio;
    this.fx = fx;

    this.pos = new THREE.Vector3(0, 0, 30);   // feet
    this.vel = new THREE.Vector3();
    this.yaw = Math.PI;
    this.pitch = 0;
    this.grounded = true;
    this.coyote = 0;
    this.bobT = 0;
    this.bobAmp = 0;
    this.landImpact = 0;
    this.sprinting = false;
    this.moving = false;

    this.maxHealth = 100;
    this.health = 100;
    this.maxShield = 60;
    this.shield = 60;
    this.shieldDelay = 0;
    this.alive = true;

    this.sensitivity = 1;
    this.onDamage = null;
    this.onDeath = null;
    this.onShieldBreak = null;

    this._groundCheck = new THREE.Vector3();
  }

  reset() {
    this.pos.set(0, 0, 30);
    this.vel.set(0, 0, 0);
    this.yaw = Math.PI;
    this.pitch = 0;
    this.health = this.maxHealth;
    this.shield = this.maxShield;
    this.shieldDelay = 0;
    this.alive = true;
    this.grounded = true;
    this.bobT = 0;
  }

  get eye() {
    return new THREE.Vector3(this.pos.x, this.pos.y + EYE, this.pos.z);
  }

  forwardDir() {
    return new THREE.Vector3(
      -Math.sin(this.yaw) * Math.cos(this.pitch),
      Math.sin(this.pitch),
      -Math.cos(this.yaw) * Math.cos(this.pitch)
    );
  }

  takeDamage(n) {
    if (!this.alive) return;
    this.shieldDelay = 4;
    if (this.shield > 0) {
      const absorbed = Math.min(this.shield, n);
      this.shield -= absorbed;
      n -= absorbed;
      if (this.shield <= 0 && this.onShieldBreak) this.onShieldBreak();
    }
    if (n > 0) this.health -= n;
    if (this.onDamage) this.onDamage(n, this.health <= 30);
    if (this.health <= 0) {
      this.health = 0;
      this.alive = false;
      if (this.onDeath) this.onDeath();
    }
  }

  heal(n) {
    this.health = Math.min(this.maxHealth, this.health + n);
  }
  addShield(n) {
    this.shield = Math.min(this.maxShield, this.shield + n);
  }

  update(dt) {
    if (!this.alive) return;
    const input = this.input;

    // ---- look ----
    const sens = 0.0022 * this.sensitivity;
    this.yaw -= input.dx * sens;
    this.pitch -= input.dy * sens;
    this.pitch = Math.max(-1.5, Math.min(1.5, this.pitch));

    // ---- wish direction ----
    const f = new THREE.Vector3(-Math.sin(this.yaw), 0, -Math.cos(this.yaw));
    const r = new THREE.Vector3(-f.z, 0, f.x);
    const wish = new THREE.Vector3();
    if (input.down('KeyW')) wish.add(f);
    if (input.down('KeyS')) wish.sub(f);
    if (input.down('KeyD')) wish.add(r);
    if (input.down('KeyA')) wish.sub(r);
    const hasInput = wish.lengthSq() > 0;
    if (hasInput) wish.normalize();

    this.sprinting = hasInput && input.down('ShiftLeft') && input.down('KeyW') && this.grounded;
    const speed = this.sprinting ? 11.5 : 7.4;

    // ---- accel / friction ----
    const accel = this.grounded ? 55 : 16;
    const target = wish.multiplyScalar(speed);
    this.vel.x += (target.x - this.vel.x) * Math.min(1, accel * dt / Math.max(1, speed * 0.25));
    this.vel.z += (target.z - this.vel.z) * Math.min(1, accel * dt / Math.max(1, speed * 0.25));
    if (this.grounded && !hasInput) {
      const fr = Math.max(0, 1 - 11 * dt);
      this.vel.x *= fr; this.vel.z *= fr;
    }

    // ---- jump ----
    if (this.grounded) this.coyote = 0.12; else this.coyote -= dt;
    if (input.hit('Space') && this.coyote > 0) {
      this.vel.y = 9.2;
      this.grounded = false;
      this.coyote = 0;
      this.audio.play('jump');
    }
    this.vel.y -= GRAVITY * dt;
    if (this.vel.y < -40) this.vel.y = -40;

    // ---- integrate + collide ----
    const wasGrounded = this.grounded;
    const prevVy = this.vel.y;

    // X
    this.pos.x += this.vel.x * dt;
    this._resolveAxis('x');
    // Z
    this.pos.z += this.vel.z * dt;
    this._resolveAxis('z');
    // Y
    this.pos.y += this.vel.y * dt;
    this._resolveY();

    // landing
    if (this.grounded && !wasGrounded) {
      this.landImpact = Math.min(1, Math.abs(prevVy) / 18);
      if (this.landImpact > 0.18) {
        this.audio.play('land');
        this.fx.shake(this.landImpact * 0.35);
      }
    }

    // bounds
    const B = this.world.HALF - RADIUS;
    this.pos.x = Math.max(-B, Math.min(B, this.pos.x));
    this.pos.z = Math.max(-B, Math.min(B, this.pos.z));

    // ---- shield regen ----
    if (this.shieldDelay > 0) this.shieldDelay -= dt;
    else if (this.shield < this.maxShield) this.shield = Math.min(this.maxShield, this.shield + 14 * dt);

    // ---- view bob ----
    const hSpeed = Math.hypot(this.vel.x, this.vel.z);
    this.moving = hSpeed > 0.6;
    const targetAmp = this.grounded ? Math.min(1, hSpeed / 8) : 0;
    this.bobAmp += (targetAmp - this.bobAmp) * Math.min(1, 8 * dt);
    if (this.moving && this.grounded) this.bobT += dt * (this.sprinting ? 13.5 : 10);

    // ---- camera compose ----
    const bobY = Math.sin(this.bobT * 2) * 0.035 * this.bobAmp;
    const bobX = Math.cos(this.bobT) * 0.028 * this.bobAmp;
    this.camera.position.set(
      this.pos.x + Math.cos(this.yaw) * bobX,
      this.pos.y + EYE + bobY,
      this.pos.z - Math.sin(this.yaw) * bobX
    );
    this.camera.rotation.order = 'YXZ';
    this.camera.rotation.y = this.yaw;
    this.camera.rotation.x = this.pitch;

    // fov sprint kick
    const wantFov = this.sprinting ? 80 : 75;
    this.camera.fov += (wantFov - this.camera.fov) * Math.min(1, 7 * dt);
    this.camera.updateProjectionMatrix();
  }

  _overlaps(x, z) {
    const B = this.world.HALF - RADIUS;
    return x < -B || x > B || z < -B || z > B;
  }

  _resolveAxis(axis) {
    const p = this.pos;
    for (const o of this.world.obstacles) {
      // skip if above obstacle top (can stand on it) — handled in Y
      if (p.y >= o.max.y - 0.02) continue;
      // step-up: obstacle short enough
      const topClear = o.max.y - p.y;
      const stepOk = topClear > 0 && topClear <= STEP_H;
      const nearX = p.x > o.min.x - RADIUS && p.x < o.max.x + RADIUS;
      const nearZ = p.z > o.min.z - RADIUS && p.z < o.max.z + RADIUS;
      if (!(nearX && nearZ)) continue;

      if (stepOk) {
        // climb: snap feet up on Y resolve; no horizontal block if we can step
        continue;
      }
      if (axis === 'x') {
        if (this.vel.x > 0 && p.x < o.max.x + RADIUS && p.x > o.min.x) {
          p.x = o.min.x - RADIUS; this.vel.x = Math.min(0, this.vel.x);
        } else if (this.vel.x < 0 && p.x > o.min.x - RADIUS && p.x < o.max.x) {
          p.x = o.max.x + RADIUS; this.vel.x = Math.max(0, this.vel.x);
        }
      } else {
        if (this.vel.z > 0 && p.z < o.max.z + RADIUS && p.z > o.min.z) {
          p.z = o.min.z - RADIUS; this.vel.z = Math.min(0, this.vel.z);
        } else if (this.vel.z < 0 && p.z > o.min.z - RADIUS && p.z < o.max.z) {
          p.z = o.max.z + RADIUS; this.vel.z = Math.max(0, this.vel.z);
        }
      }
    }
  }

  _resolveY() {
    const p = this.pos;
    let ground = 0;

    for (const o of this.world.obstacles) {
      const nearX = p.x > o.min.x - RADIUS * 0.6 && p.x < o.max.x + RADIUS * 0.6;
      const nearZ = p.z > o.min.z - RADIUS * 0.6 && p.z < o.max.z + RADIUS * 0.6;
      if (!(nearX && nearZ)) continue;
      const top = o.max.y;
      // stepping up onto short obstacle
      if (top - p.y <= STEP_H && top > ground && this.vel.y <= 0.01 && p.y >= top - STEP_H - 0.35) {
        ground = Math.max(ground, top);
      } else if (p.y >= top - 0.05 && p.y <= top + 0.6 && this.vel.y <= 0) {
        ground = Math.max(ground, top);
      }
      // head bump when rising inside obstacle height range
      if (this.vel.y > 0 && p.y < o.min.y - 0.1 && p.y + 1.8 > o.min.y) {
        if (nearX && nearZ && p.y + 1.8 > o.min.y && p.y < o.min.y) {
          this.vel.y = Math.min(this.vel.y, 0);
        }
      }
    }

    if (p.y <= ground + 0.001 && this.vel.y <= 0) {
      p.y = ground;
      this.vel.y = 0;
      this.grounded = true;
    } else if (p.y > ground + 0.02) {
      this.grounded = false;
    } else {
      this.grounded = true;
      p.y = ground;
      this.vel.y = 0;
    }
  }
}

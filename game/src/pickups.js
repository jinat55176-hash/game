// Pickup items: health cells and rocket shells.
import * as THREE from 'three';

export class Pickups {
  constructor(scene, audio, fx) {
    this.scene = scene;
    this.audio = audio;
    this.fx = fx;
    this.items = [];
    this.t = 0;
  }

  reset() {
    for (const it of this.items) this.scene.remove(it.group);
    this.items.length = 0;
  }

  spawn(pos, type) {
    const g = new THREE.Group();
    if (type === 'health') {
      const mat = new THREE.MeshStandardMaterial({ color: 0x0a2418, emissive: 0x4dff9e, emissiveIntensity: 2.4, roughness: 0.4 });
      const a = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.3, 0.3), mat);
      const b = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.9, 0.3), mat);
      g.add(a, b);
    } else {
      const mat = new THREE.MeshStandardMaterial({ color: 0x241a08, emissive: 0xffb02e, emissiveIntensity: 2.4, roughness: 0.4 });
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.8, 8), mat);
      body.rotation.z = Math.PI / 2;
      const nose = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.35, 8), mat);
      nose.rotation.z = -Math.PI / 2; nose.position.x = 0.55;
      g.add(body, nose);
    }
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.62, 0.04, 6, 24),
      new THREE.MeshBasicMaterial({ color: type === 'health' ? 0x4dff9e : 0xffb02e, transparent: true, opacity: 0.7 })
    );
    ring.rotation.x = Math.PI / 2;
    g.add(ring);
    g.position.copy(pos);
    g.position.y = Math.max(0.8, pos.y + 0.8);
    this.scene.add(g);
    this.items.push({ group: g, type, baseY: g.position.y, t: Math.random() * 6, life: 30 });
  }

  update(dt, player) {
    this.t += dt;
    for (let i = this.items.length - 1; i >= 0; i--) {
      const it = this.items[i];
      it.t += dt;
      it.life -= dt;
      const g = it.group;
      g.rotation.y += dt * 2.2;
      g.position.y = it.baseY + Math.sin(it.t * 2.4) * 0.18;
      if (g.children[2]) g.children[2].rotation.z += dt * 3;

      if (it.life <= 0) {
        this.scene.remove(g);
        this.items.splice(i, 1);
        continue;
      }
      if (!player.alive) continue;
      const dx = g.position.x - player.pos.x;
      const dz = g.position.z - player.pos.z;
      const dy = g.position.y - (player.pos.y + 1);
      if (dx * dx + dz * dz + dy * dy < 2.6 * 2.6) {
        if (it.type === 'health') {
          player.heal(30);
          player.addShield(15);
          this.audio.play('health');
          this.fx.burst(g.position, { count: 16, color: 0x4dff9e, speed: 4, life: 0.5, gravity: -2 });
        } else {
          // signal weapon system via player flag
          player.pickupRockets = (player.pickupRockets || 0) + 2;
          this.audio.play('pickup');
          this.fx.burst(g.position, { count: 14, color: 0xffb02e, speed: 4, life: 0.45, gravity: 2 });
        }
        this.scene.remove(g);
        this.items.splice(i, 1);
      }
    }
  }
}

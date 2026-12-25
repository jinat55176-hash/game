// Wave director: intermission → spawn → clear → next. Boss every 5th wave.
export class WaveDirector {
  constructor({ enemies, player, audio, ui, world, music }) {
    Object.assign(this, { enemies, player, audio, ui, world, music });
    this.wave = 0;
    this.state = 'idle';   // idle | intermission | spawning | active
    this.timer = 0;
    this.queue = [];
    this.spawnT = 0;
    this.onWaveStart = null;
    this.onCleared = null;
  }

  start() {
    this.wave = 0;
    this.state = 'intermission';
    this.timer = 2.2;
    this.queue.length = 0;
    this.ui.setWave(0);
    this.ui.banner('STAND BY', 'HOSTILES DETECTED INBOUND', false, 2000);
  }

  _compose(wave) {
    const q = [];
    if (wave % 5 === 0) {
      q.push('boss');
      const adds = 3 + Math.floor(wave / 5);
      for (let i = 0; i < Math.min(7, adds); i++) q.push('wasp');
      if (wave >= 10) for (let i = 0; i < 3; i++) q.push('sentry');
      return q;
    }
    let budget = Math.round(5 + wave * 2.6);
    budget = Math.min(budget, 26);
    while (budget > 0) {
      const r = Math.random();
      let type, cost;
      if (wave >= 4 && r < 0.24) { type = 'bulwark'; cost = 4; }
      else if (wave >= 2 && r < 0.55) { type = 'sentry'; cost = 2; }
      else { type = 'wasp'; cost = 1; }
      q.push(type);
      budget -= cost;
    }
    // cap concurrent queue
    if (q.length > 16) q.length = 16;
    return q;
  }

  _beginWave() {
    this.wave++;
    this.ui.setWave(this.wave);
    this.queue = this._compose(this.wave);
    this.state = 'spawning';
    this.spawnT = 0.4;

    const isBoss = this.wave % 5 === 0;
    if (isBoss) {
      this.ui.banner('WAVE ' + this.wave, '⚠ OVERSEER SIGNAL LOCKED ⚠', true, 3200);
      this.audio.play('boss');
      this.music('boss');
    } else if (this.wave === 1) {
      this.ui.banner('WAVE 1', 'HOSTILES INBOUND', false, 2600);
      this.audio.play('wave');
      this.music('combat');
    } else {
      this.ui.banner('WAVE ' + this.wave, 'HOSTILES INBOUND', false, 2400);
      this.audio.play('wave');
      this.music('combat');
    }
    if (this.onWaveStart) this.onWaveStart(this.wave);
  }

  update(dt) {
    if (this.state === 'idle') return;

    if (this.state === 'intermission') {
      this.timer -= dt;
      if (this.timer <= 0) this._beginWave();
      return;
    }

    // spawn from queue
    if (this.state === 'spawning' && this.queue.length) {
      this.spawnT -= dt;
      if (this.spawnT <= 0) {
        this.spawnT = 0.45;
        const type = this.queue.shift();
        const p = this._pickSpawn();
        this.enemies.spawn(type, p, this.wave);
        if (this.queue.length === 0) this.state = 'active';
      }
    }

    if ((this.state === 'spawning' || this.state === 'active')) {
      if (this.enemies.aliveCount === 0 && this.queue.length === 0) {
        // wave cleared
        this.state = 'intermission';
        this.timer = 4;
        const isBoss = (this.wave % 5) === 0;
        this.ui.banner('WAVE CLEARED', isBoss ? 'OVERSEER DOWN — RESUPPLY' : 'REARMING — NEXT WAVE INBOUND', false, 2600);
        this.audio.play('wave');
        // resupply
        this.player.heal(25);
        this.player.addShield(30);
        this.player.pickupRockets = (this.player.pickupRockets || 0) + (isBoss ? 4 : 2);
        if (this.onCleared) this.onCleared(this.wave);
      } else if (this.enemies.aliveCount > 0) {
        this.state = 'active';
      }
    }
  }

  _pickSpawn() {
    const pts = this.world.spawnPoints;
    const p = this.player.pos;
    let best = null, bestD = -1;
    // try a few random candidates, prefer far from player
    for (let i = 0; i < 6; i++) {
      const c = pts[(Math.random() * pts.length) | 0];
      const d = c.distanceToSquared(p);
      if (d > bestD) { bestD = d; best = c; }
    }
    return best.clone().setY(0);
  }
}

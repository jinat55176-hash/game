// HUD + screen DOM controller. Matches the ids in index.html.
const $ = (id) => document.getElementById(id);

export class UI {
  constructor() {
    this.el = {
      hud: $('hud'),
      crosshair: $('crosshair'),
      hitmarker: $('hitmarker'),
      waveNum: $('wave-num'),
      bossBar: $('boss-bar'),
      bossFill: $('boss-fill'),
      bossName: $('boss-name'),
      score: $('score'),
      combo: $('combo'),
      shieldFill: $('shield-fill'),
      healthFill: $('health-fill'),
      hpNum: $('hp-num'),
      hpStatus: $('hp-status'),
      weaponName: $('weapon-name'),
      ammo: $('ammo'),
      ammoMag: $('ammo-mag'),
      ammoReserve: $('ammo-reserve'),
      reloadTip: $('reload-tip'),
      slot0: $('slot-0'),
      slot1: $('slot-1'),
      killfeed: $('killfeed'),
      banner: $('banner'),
      bannerTitle: $('banner-title'),
      bannerSub: $('banner-sub'),
      hint: $('hint'),
      damageFlash: $('damage-flash'),
      healFlash: $('heal-flash'),
      lowhp: $('lowhp-pulse'),
      loaderFill: $('loader-fill'),
      loaderText: $('loader-text'),
      menuHighscore: $('menu-highscore'),
      menuHighwave: $('menu-highwave'),
    };
    this._bannerTimer = null;
    this._hintTimer = null;
    this._hmTimer = null;
    this._reloading = false;
    this.screen = 'loading';
  }

  showScreen(name) {
    this.screen = name;
    const map = {
      loading: 'screen-loading',
      menu: 'screen-menu',
      controls: 'screen-controls',
      settings: 'screen-settings',
      pause: 'screen-pause',
      gameover: 'screen-gameover',
    };
    for (const [key, id] of Object.entries(map)) {
      const el = document.getElementById(id);
      if (el) el.classList.toggle('hidden', key !== name);
    }
    this.el.hud.classList.toggle('hidden', name !== 'none');
  }

  setLoader(pct, text) {
    this.el.loaderFill.style.width = Math.round(pct * 100) + '%';
    if (text) this.el.loaderText.textContent = text;
  }

  // ---------- combat HUD ----------
  setSpread(px) {
    this.el.crosshair.style.setProperty('--gap', px.toFixed(1) + 'px');
  }

  hitmarker(kill) {
    const hm = this.el.hitmarker;
    hm.classList.add('on');
    hm.style.filter = kill ? 'drop-shadow(0 0 5px #ff2e88)' : 'none';
    clearTimeout(this._hmTimer);
    this._hmTimer = setTimeout(() => hm.classList.remove('on'), kill ? 150 : 70);
  }

  setWave(n) { this.el.waveNum.textContent = n; }

  setScore(score, combo) {
    this.el.score.textContent = score.toLocaleString();
    if (combo > 1.05) {
      this.el.combo.classList.remove('hidden');
      this.el.combo.textContent = 'x' + combo.toFixed(1);
      this.el.combo.classList.remove('bump');
      void this.el.combo.offsetWidth;
      this.el.combo.classList.add('bump');
    } else {
      this.el.combo.classList.add('hidden');
    }
  }

  setHealth(frac, value) {
    const f = Math.max(0, Math.min(1, frac));
    this.el.healthFill.style.width = (f * 100) + '%';
    this.el.hpNum.textContent = Math.ceil(value);
    const bar = this.el.healthFill.parentElement;
    bar.classList.toggle('warn', f <= 0.5 && f > 0.25);
    bar.classList.toggle('crit', f <= 0.25);
    let status = 'NOMINAL', color = '#4dff9e';
    if (f <= 0.25) { status = 'CRITICAL'; color = '#ff4455'; }
    else if (f <= 0.5) { status = 'DAMAGED'; color = '#ffb02e'; }
    this.el.hpStatus.textContent = status;
    this.el.hpStatus.style.color = color;
    this.el.lowhp.classList.toggle('on', f <= 0.25);
  }

  setShield(frac) {
    this.el.shieldFill.style.width = (Math.max(0, Math.min(1, frac)) * 100) + '%';
  }

  setAmmoHud(mag, reserve, name, slot, low) {
    this.el.ammoMag.textContent = mag;
    this.el.ammoReserve.textContent = reserve === Infinity ? '\u221E' : '/ ' + reserve;
    this.el.weaponName.textContent = name;
    this.el.ammo.classList.toggle('low', !!low && mag > 0);
    this.el.ammo.classList.toggle('crit', mag <= 0);
    this.el.slot0.classList.toggle('active', slot === 0);
    this.el.slot1.classList.toggle('active', slot === 1);
  }

  setReloading(on) {
    if (on === this._reloading) return;
    this._reloading = on;
    this.el.reloadTip.classList.toggle('hidden', !on);
  }

  clearFeed() {
    if (this.el.killfeed) this.el.killfeed.textContent = '';
  }

  killFeed(text, points, cls = '') {
    if (!this.el.killfeed) return;
    const div = document.createElement('div');
    div.className = ('kf ' + cls).trim();
    div.innerHTML = text + (points ? `<b>+${points}</b>` : '');
    this.el.killfeed.prepend(div);
    while (this.el.killfeed.children.length > 5) this.el.killfeed.lastChild.remove();
    setTimeout(() => div.classList.add('fade'), 2400);
    setTimeout(() => div.remove(), 3100);
  }

  banner(title, sub, danger = false, duration = 2400) {
    const b = this.el.banner;
    this.el.bannerTitle.textContent = title;
    this.el.bannerSub.textContent = sub;
    b.classList.toggle('danger', !!danger);
    b.classList.remove('hidden');
    b.style.animation = 'none';
    void b.offsetWidth;
    b.style.animation = '';
    clearTimeout(this._bannerTimer);
    this._bannerTimer = setTimeout(() => b.classList.add('hidden'), duration);
  }

  hint(text, duration = 3200) {
    const h = this.el.hint;
    if (!text) { h.classList.add('hidden'); return; }
    h.textContent = text;
    h.classList.remove('hidden');
    clearTimeout(this._hintTimer);
    if (duration > 0) this._hintTimer = setTimeout(() => h.classList.add('hidden'), duration);
  }

  damageFlash() {
    const d = this.el.damageFlash;
    d.classList.remove('on'); void d.offsetWidth; d.classList.add('on');
    setTimeout(() => d.classList.remove('on'), 90);
  }

  healFlash() {
    const d = this.el.healFlash;
    d.classList.remove('on'); void d.offsetWidth; d.classList.add('on');
    setTimeout(() => d.classList.remove('on'), 110);
  }

  bossBar(visible, frac, name) {
    this.el.bossBar.classList.toggle('hidden', !visible);
    if (visible) {
      this.el.bossFill.style.width = (Math.max(0, Math.min(1, frac)) * 100) + '%';
      if (name) this.el.bossName.textContent = name;
    }
  }

  // ---------- run summary ----------
  showGameOver(stats, record) {
    $('go-score').textContent = stats.score.toLocaleString();
    $('go-wave').textContent = stats.wave;
    $('go-kills').textContent = stats.kills;
    $('go-acc').textContent = stats.accuracy + '%';
    $('go-streak').textContent = stats.streak;
    $('go-time').textContent = stats.time;
    $('new-record').classList.toggle('hidden', !record);
    this.showScreen('gameover');
  }

  setMenuRecords(score, wave) {
    this.el.menuHighscore.textContent = score.toLocaleString();
    this.el.menuHighwave.textContent = wave;
  }
}

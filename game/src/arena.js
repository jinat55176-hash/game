// Arena construction: procedural textures, geometry, lighting, sky, collision data.
import * as THREE from 'three';

const HALF = 44;           // playfield half-size
const WALL_H = 7;

function canvasTex(w, h, draw, repeat = 1) {
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  draw(cv.getContext('2d'), w, h);
  const tex = new THREE.CanvasTexture(cv);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeat, repeat);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeFloorTex() {
  const tex = canvasTex(1024, 1024, (g, w, h) => {
    g.fillStyle = '#0c1119'; g.fillRect(0, 0, w, h);
    // panels
    const cells = 8, s = w / cells;
    for (let y = 0; y < cells; y++) for (let x = 0; x < cells; x++) {
      const v = 10 + ((x * 7 + y * 13) % 5) * 3;
      g.fillStyle = `rgb(${v},${v + 4},${v + 9})`;
      g.fillRect(x * s + 2, y * s + 2, s - 4, s - 4);
      // rivets
      g.fillStyle = 'rgba(140,170,190,0.28)';
      [[6, 6], [s - 8, 6], [6, s - 8], [s - 8, s - 8]].forEach(([rx, ry]) => {
        g.beginPath(); g.arc(x * s + rx, y * s + ry, 2.4, 0, 7); g.fill();
      });
    }
    // grime
    for (let i = 0; i < 900; i++) {
      g.fillStyle = `rgba(0,0,0,${Math.random() * 0.22})`;
      g.fillRect(Math.random() * w, Math.random() * h, Math.random() * 26, Math.random() * 4);
    }
    // grid lines
    g.strokeStyle = 'rgba(30,44,60,0.9)'; g.lineWidth = 3;
    for (let i = 0; i <= cells; i++) {
      g.beginPath(); g.moveTo(i * s, 0); g.lineTo(i * s, h); g.stroke();
      g.beginPath(); g.moveTo(0, i * s); g.lineTo(w, i * s); g.stroke();
    }
  }, 6);
  return tex;
}

function makeFloorEmissive() {
  const tex = canvasTex(1024, 1024, (g, w, h) => {
    g.fillStyle = '#000'; g.fillRect(0, 0, w, h);
    const cells = 8, s = w / cells;
    g.strokeStyle = 'rgba(30,190,230,0.75)'; g.lineWidth = 2;
    for (let i = 0; i <= cells; i++) {
      g.beginPath(); g.moveTo(i * s, 0); g.lineTo(i * s, h); g.stroke();
      g.beginPath(); g.moveTo(0, i * s); g.lineTo(w, i * s); g.stroke();
    }
    // accent strips
    g.fillStyle = 'rgba(255,46,136,0.65)';
    g.fillRect(0, s * 3 - 3, w, 6); g.fillRect(0, s * 5 - 3, w, 6);
    g.fillStyle = 'rgba(60,224,255,0.5)';
    g.fillRect(s * 3 - 3, 0, 6, h); g.fillRect(s * 5 - 3, 0, 6, h);
    // center marker glow
    g.strokeStyle = 'rgba(60,224,255,0.9)'; g.lineWidth = 5;
    g.beginPath(); g.arc(w / 2, h / 2, 110, 0, 7); g.stroke();
    g.strokeStyle = 'rgba(255,46,136,0.7)'; g.lineWidth = 3;
    g.beginPath(); g.arc(w / 2, h / 2, 150, 0, 7); g.stroke();
  }, 6);
  return tex;
}

function makeWallTex() {
  const tex = canvasTex(1024, 512, (g, w, h) => {
    g.fillStyle = '#0a0e15'; g.fillRect(0, 0, w, h);
    const cols = 8, s = w / cols;
    for (let x = 0; x < cols; x++) {
      const v = 9 + ((x * 5) % 4) * 3;
      g.fillStyle = `rgb(${v},${v + 3},${v + 8})`;
      g.fillRect(x * s + 3, 6, s - 6, h - 12);
      g.fillStyle = 'rgba(0,0,0,0.5)'; g.fillRect(x * s, 0, 3, h);
      // vents
      g.fillStyle = 'rgba(0,0,0,0.65)';
      for (let i = 0; i < 4; i++) g.fillRect(x * s + 14, 40 + i * 16, s - 28, 7);
      // hazard stripe on some panels
      if (x % 4 === 2) {
        g.save(); g.beginPath(); g.rect(x * s + 4, h - 90, s - 8, 60); g.clip();
        for (let i = -8; i < 20; i++) {
          g.fillStyle = i % 2 ? 'rgba(255,176,46,0.85)' : 'rgba(20,20,20,0.9)';
          g.beginPath();
          g.moveTo(x * s + 4 + i * 22, h - 30); g.lineTo(x * s + 4 + i * 22 + 11, h - 30);
          g.lineTo(x * s + 4 + i * 22 + 34, h - 90); g.lineTo(x * s + 4 + i * 22 + 23, h - 90);
          g.fill();
        }
        g.restore();
      }
    }
    // top neon line
    g.fillStyle = 'rgba(60,224,255,0.9)'; g.fillRect(0, 0, w, 5);
    g.fillStyle = 'rgba(60,224,255,0.25)'; g.fillRect(0, 5, w, 14);
  }, 4);
  return tex;
}

function makeBannerTex(title, sub, color) {
  const cv = document.createElement('canvas');
  cv.width = 1024; cv.height = 320;
  const g = cv.getContext('2d');
  g.clearRect(0, 0, 1024, 320);
  g.fillStyle = 'rgba(4,10,18,0.55)';
  g.fillRect(0, 0, 1024, 320);
  g.strokeStyle = color; g.lineWidth = 6;
  g.strokeRect(8, 8, 1008, 304);
  g.font = '900 128px Orbitron, sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  g.shadowColor = color; g.shadowBlur = 36;
  g.fillStyle = '#eaf7ff';
  g.fillText(title, 512, 138);
  g.shadowBlur = 18;
  g.font = '700 44px Orbitron, sans-serif';
  g.fillStyle = color;
  g.fillText(sub, 512, 246);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function buildArena(scene, quality) {
  const obstacles = [];       // {min:Vector3, max:Vector3}
  const raycastables = [];    // meshes for bullet raycasts
  const spawnPoints = [];
  const animated = [];        // {obj, fn(t,dt)}
  const world = { HALF, obstacles, raycastables, spawnPoints, animated };

  // ---------- sky ----------
  scene.background = new THREE.Color(0x03050b);
  scene.fog = new THREE.FogExp2(0x05070e, 0.012);

  const starGeo = new THREE.BufferGeometry();
  const N = 1600, pos = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) {
    const r = 260 + Math.random() * 120;
    const th = Math.random() * Math.PI * 2;
    const ph = Math.acos(Math.random() * 0.85);
    pos[i * 3] = r * Math.sin(ph) * Math.cos(th);
    pos[i * 3 + 1] = Math.abs(r * Math.cos(ph)) + 8;
    pos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
  }
  starGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({
    color: 0xbfe8ff, size: 0.9, sizeAttenuation: true, transparent: true, opacity: 0.85,
    fog: false, depthWrite: false,
  }));
  scene.add(stars);
  animated.push({ obj: stars, fn: (t) => { stars.rotation.y = t * 0.004; } });

  // ---------- lights ----------
  scene.add(new THREE.HemisphereLight(0x3a5a7a, 0x0a0c12, 0.55));

  const moon = new THREE.DirectionalLight(0x9ec4ff, 0.85);
  moon.position.set(35, 60, -25);
  moon.castShadow = quality.shadows;
  moon.shadow.mapSize.set(quality.shadowSize, quality.shadowSize);
  moon.shadow.camera.left = -60; moon.shadow.camera.right = 60;
  moon.shadow.camera.top = 60; moon.shadow.camera.bottom = -60;
  moon.shadow.camera.far = 160;
  moon.shadow.bias = -0.0015;
  scene.add(moon);
  world.moon = moon;

  const cornerDefs = [
    [-HALF + 4, WALL_H - 1, -HALF + 4, 0x3ce0ff],
    [HALF - 4, WALL_H - 1, -HALF + 4, 0xff2e88],
    [-HALF + 4, WALL_H - 1, HALF - 4, 0xff2e88],
    [HALF - 4, WALL_H - 1, HALF - 4, 0x3ce0ff],
    [0, WALL_H - 1.5, 0, 0xffb02e],
  ];
  cornerDefs.forEach(([x, y, z, c], i) => {
    const l = new THREE.PointLight(c, i === 4 ? 40 : 55, i === 4 ? 40 : 46, 1.8);
    l.position.set(x, y, z);
    scene.add(l);
    animated.push({ obj: l, fn: (t) => { l.intensity = (i === 4 ? 36 : 50) + Math.sin(t * 2.1 + i * 1.7) * (i === 4 ? 14 : 9); } });
  });

  // ---------- floor ----------
  const floorMat = new THREE.MeshStandardMaterial({
    map: makeFloorTex(), emissiveMap: makeFloorEmissive(),
    emissive: 0xffffff, emissiveIntensity: 0.55,
    roughness: 0.82, metalness: 0.5,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(HALF * 2, HALF * 2), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor); raycastables.push(floor);

  // outer dark ground
  const outGround = new THREE.Mesh(
    new THREE.PlaneGeometry(600, 600),
    new THREE.MeshStandardMaterial({ color: 0x05070c, roughness: 1 })
  );
  outGround.rotation.x = -Math.PI / 2;
  outGround.position.y = -0.05;
  scene.add(outGround);

  // ---------- walls ----------
  const wallMat = new THREE.MeshStandardMaterial({
    map: makeWallTex(), roughness: 0.75, metalness: 0.55,
    emissive: 0x1a4a5c, emissiveIntensity: 0.22,
  });
  const mkWall = (w, h, d, x, y, z) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), wallMat);
    m.position.set(x, y, z);
    m.castShadow = true; m.receiveShadow = true;
    scene.add(m); raycastables.push(m);
    obstacles.push({
      min: new THREE.Vector3(x - w / 2, y - h / 2, z - d / 2),
      max: new THREE.Vector3(x + w / 2, y + h / 2, z + d / 2),
    });
    return m;
  };
  const T = 1.5;
  mkWall(HALF * 2 + T * 2, WALL_H, T, 0, WALL_H / 2, -HALF - T / 2);
  mkWall(HALF * 2 + T * 2, WALL_H, T, 0, WALL_H / 2, HALF + T / 2);
  mkWall(T, WALL_H, HALF * 2, -HALF - T / 2, WALL_H / 2, 0);
  mkWall(T, WALL_H, HALF * 2, HALF + T / 2, WALL_H / 2, 0);

  // neon top rails
  const railMat = new THREE.MeshStandardMaterial({
    color: 0x061018, emissive: 0x3ce0ff, emissiveIntensity: 2.4, roughness: 0.4,
  });
  const railMatM = railMat.clone(); railMatM.emissive = new THREE.Color(0xff2e88);
  const mkRail = (w, d, x, z, mat) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, 0.22, d), mat);
    m.position.set(x, WALL_H + 0.1, z);
    scene.add(m);
  };
  mkRail(HALF * 2 + T * 2, 0.3, 0, -HALF - T / 2, railMat);
  mkRail(HALF * 2 + T * 2, 0.3, 0, HALF + T / 2, railMatM);
  mkRail(0.3, HALF * 2, -HALF - T / 2, 0, railMatM);
  mkRail(0.3, HALF * 2, HALF + T / 2, 0, railMat);

  // ---------- cover crates ----------
  const crateMat = new THREE.MeshStandardMaterial({
    color: 0x1a2431, roughness: 0.65, metalness: 0.6,
    emissive: 0x0a2a38, emissiveIntensity: 0.4,
  });
  const crateTrim = new THREE.MeshStandardMaterial({
    color: 0x081018, emissive: 0x3ce0ff, emissiveIntensity: 1.8, roughness: 0.5,
  });
  const crateTrimM = crateTrim.clone(); crateTrimM.emissive = new THREE.Color(0xff2e88);

  const addCrate = (x, z, w, h, d, trim) => {
    const g = new THREE.Group();
    const box = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), crateMat);
    box.castShadow = true; box.receiveShadow = true;
    g.add(box);
    // trim edges
    const tm = trim ? crateTrimM : crateTrim;
    const e = 0.09;
    const mk = (sw, sd, px, pz) => {
      const t = new THREE.Mesh(new THREE.BoxGeometry(sw, e, sd), tm);
      t.position.set(px, h / 2 - e, pz); g.add(t);
      const b = new THREE.Mesh(new THREE.BoxGeometry(sw, e, sd), tm);
      b.position.set(px, -h / 2 + e, pz); g.add(b);
    };
    mk(w + 0.02, e, 0, d / 2); mk(w + 0.02, e, 0, -d / 2);
    mk(e, d + 0.02, w / 2, 0); mk(e, d + 0.02, -w / 2, 0);
    g.position.set(x, h / 2, z);
    scene.add(g);
    g.traverse((o) => { if (o.isMesh) raycastables.push(o); });
    obstacles.push({
      min: new THREE.Vector3(x - w / 2, 0, z - d / 2),
      max: new THREE.Vector3(x + w / 2, h, z + d / 2),
    });
    return g;
  };

  const crateDefs = [
    [-16, -14, 3, 2.4, 3, 0], [-13.2, -14.5, 2.4, 1.6, 2.4, 1],
    [17, -12, 3.4, 2.6, 3.4, 1], [19.8, -14.2, 2, 1.4, 2, 0],
    [-18, 13, 3, 2.2, 3, 1], [-20.5, 15.5, 2.2, 3.2, 2.2, 0],
    [15, 17, 3.2, 2.4, 3.2, 0], [18, 15, 2, 1.5, 2, 1],
    [0, -20, 4.5, 1.8, 2.2, 1], [0, 21, 4.5, 1.8, 2.2, 0],
    [-26, -2, 2.6, 2.6, 4.5, 0], [26, 3, 2.6, 2.6, 4.5, 1],
    [-8, 8, 2.2, 1.5, 2.2, 1], [9, -7, 2.2, 1.5, 2.2, 0],
    [-30, 24, 3, 2, 3, 0], [30, -24, 3, 2, 3, 1],
    [-32, -20, 2.4, 3, 2.4, 1], [31, 21, 2.4, 3, 2.4, 0],
  ];
  crateDefs.forEach(([x, z, w, h, d, tr]) => addCrate(x, z, w, h, d, tr));

  // ---------- pillars ----------
  const pillarMat = new THREE.MeshStandardMaterial({
    color: 0x141c28, roughness: 0.6, metalness: 0.7,
  });
  const ringMat = new THREE.MeshStandardMaterial({
    color: 0x050a10, emissive: 0xff2e88, emissiveIntensity: 2.6, roughness: 0.4,
  });
  const ringMatC = ringMat.clone(); ringMatC.emissive = new THREE.Color(0x3ce0ff);
  const addPillar = (x, z, mat) => {
    const r = 1.3, h = 6.5;
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.8, r, h, 10), pillarMat);
    body.castShadow = true; body.receiveShadow = true;
    g.add(body);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(r + 0.12, 0.09, 8, 24), mat);
    ring.rotation.x = Math.PI / 2; ring.position.y = h * 0.32;
    g.add(ring);
    const ring2 = ring.clone(); ring2.position.y = -h * 0.28; g.add(ring2);
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.55, r * 0.55, 0.5, 10), mat);
    cap.position.y = h / 2 + 0.25; g.add(cap);
    g.position.set(x, h / 2, z);
    scene.add(g);
    g.traverse((o) => { if (o.isMesh) raycastables.push(o); });
    obstacles.push({
      min: new THREE.Vector3(x - r, 0, z - r),
      max: new THREE.Vector3(x + r, h, z + r),
    });
    animated.push({ obj: ring, fn: (t) => { ring.rotation.z = t * 0.8; ring2.rotation.z = -t * 0.8; } });
  };
  [[-30, -30], [30, -30], [-30, 30], [30, 30], [-14, 26], [14, -26], [26, -8], [-26, 9]]
    .forEach(([x, z], i) => addPillar(x, z, i % 2 ? ringMat : ringMatC));

  // ---------- central dais (steppable) ----------
  const daisH = 0.5;
  const dais = new THREE.Mesh(
    new THREE.CylinderGeometry(7, 7.6, daisH, 36),
    new THREE.MeshStandardMaterial({
      color: 0x101825, roughness: 0.5, metalness: 0.7,
      emissive: 0x2a1030, emissiveIntensity: 0.5,
    })
  );
  dais.position.y = daisH / 2;
  dais.receiveShadow = true; dais.castShadow = true;
  scene.add(dais); raycastables.push(dais);
  obstacles.push({
    min: new THREE.Vector3(-7.6, 0, -7.6),
    max: new THREE.Vector3(7.6, daisH, 7.6),
  });
  const daisRing = new THREE.Mesh(
    new THREE.TorusGeometry(7.1, 0.1, 8, 60),
    new THREE.MeshStandardMaterial({ color: 0x050a10, emissive: 0xffb02e, emissiveIntensity: 2.2 })
  );
  daisRing.rotation.x = Math.PI / 2; daisRing.position.y = daisH + 0.03;
  scene.add(daisRing);
  animated.push({ obj: daisRing, fn: (t) => { daisRing.rotation.z = t * 0.35; } });

  // ---------- holo banners ----------
  const mkBanner = (tex, x, y, z, ry) => {
    const m = new THREE.Mesh(
      new THREE.PlaneGeometry(14, 4.4),
      new THREE.MeshBasicMaterial({
        map: tex, transparent: true, opacity: 0.92, side: THREE.DoubleSide,
        depthWrite: false,
      })
    );
    m.position.set(x, y, z); m.rotation.y = ry;
    scene.add(m);
    const y0 = y;
    animated.push({ obj: m, fn: (t) => { m.position.y = y0 + Math.sin(t * 1.1 + x) * 0.25; m.material.opacity = 0.82 + Math.sin(t * 7 + z) * 0.06 + Math.random() * 0.04; } });
  };
  const b1 = new THREE.CanvasTexture(document.createElement('canvas'));
  mkBanner(makeBannerTex('NOVA STRIKE', 'ARENA 07 // SECTOR LOCKED', '#3ce0ff'), 0, WALL_H - 1.6, -HALF + 0.9, 0);
  mkBanner(makeBannerTex('OBEY', 'SWARM INTELLIGENCE DETECTED', '#ff2e88'), 0, WALL_H - 1.6, HALF - 0.9, Math.PI);
  mkBanner(makeBannerTex('FIGHT', 'GLORY TO THE LAST STAND', '#ffb02e'), -HALF + 0.9, WALL_H - 1.6, 0, Math.PI / 2);
  mkBanner(makeBannerTex('SURVIVE', 'WAVE PROTOCOL ACTIVE', '#3ce0ff'), HALF - 0.9, WALL_H - 1.6, 0, -Math.PI / 2);

  // ---------- spawn points (ring near walls) ----------
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * Math.PI * 2;
    const r = HALF - 5;
    spawnPoints.push(new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r));
  }

  return world;
}

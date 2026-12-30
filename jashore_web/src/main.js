import * as THREE from 'three';
import '@fontsource/noto-sans-bengali/400.css';
import '@fontsource/noto-sans-bengali/700.css';
import { getMissions, loadWorldData, WORLD_BOUNDS } from './data.js';
import { createWorld } from './world.js';
import { createCityMap } from './mapView.js';
import { polygonBounds, worldVector } from './geo.js';
import {
  createVehicleState,
  stepVehicle,
  vehicleGear,
  vehicleSpeedKmh,
} from './vehiclePhysics.js';
import './style.css';

const $ = (selector) => document.querySelector(selector);
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const STORAGE_KEY = 'jashore-browser-prototype-v1';
const PHOTO_RADIUS = 65;
const QUALITY_SETTINGS = {
  balanced: { label: 'Balanced', pixelRatio: 1.5, shadows: true, details: true },
  cinematic: { label: 'High / cinematic', pixelRatio: 2, shadows: true, details: true },
  performance: { label: 'Performance', pixelRatio: 1, shadows: false, details: false },
};

const ui = {
  loading: $('#loading'),
  loadingTitle: $('#loading h1'),
  loadingText: $('#loading p'),
  start: $('#start-screen'),
  startButton: $('#start-button'),
  canvas: $('#game-canvas'),
  hud: $('#hud'),
  mapButton: $('#map-button'),
  photoButton: $('#photo-button'),
  albumButton: $('#album-button'),
  albumCount: $('#album-count'),
  helpButton: $('#help-button'),
  missionTitle: $('#mission-title'),
  missionDescription: $('#mission-description'),
  missionDistance: $('#mission-distance'),
  missionScore: $('#mission-score'),
  missionProgress: $('#mission-progress'),
  missionCount: $('#mission-count'),
  photoStatus: $('#photo-status'),
  missionList: $('#mission-list'),
  minimap: $('#minimap'),
  mapModal: $('#map-modal'),
  fullMap: $('#full-map'),
  mapUnlockLabel: $('#map-unlock-label'),
  albumModal: $('#album-modal'),
  albumGrid: $('#album-grid'),
  helpModal: $('#help-modal'),
  qualityButton: $('#quality-button'),
  driveButton: $('#drive-button'),
  driveLabel: $('#drive-label'),
  vehiclePanel: $('#vehicle-panel'),
  vehicleSpeed: $('#vehicle-speed'),
  vehicleGear: $('#vehicle-gear'),
  vehicleStatus: $('#vehicle-status'),
  orbitButton: $('#orbit-button'),
  satelliteButton: $('#satellite-button'),
  contextButton: $('#context-button'),
  graphicsButton: $('#graphics-button'),
  contextStatus: $('#context-status'),
  cameraModeLabel: $('#camera-mode-label'),
  locationCard: $('#location-card'),
  locationName: $('#location-name'),
  locationMeta: $('#location-meta'),
  locationSource: $('#location-source'),
  locationClose: $('#location-close'),
  focusButton: $('#focus-button'),
  mapSearch: $('#map-search'),
  mapResults: $('#map-results'),
  mapStatus: $('#map-status'),
  layerInputs: {
    roads: $('#layer-roads'),
    water: $('#layer-water'),
    areas: $('#layer-areas'),
    buildings: $('#layer-buildings'),
    labels: $('#layer-labels'),
    context: $('#layer-context'),
  },
  resetButton: $('#reset-button'),
  photoOverlay: $('#photo-overlay'),
  photoModeDistance: $('#photo-mode-distance'),
  captureButton: $('#capture-button'),
  exitPhotoButton: $('#exit-photo-button'),
  photoFlash: $('#photo-flash'),
  toast: $('#toast'),
};

const state = {
  started: false,
  running: false,
  modalOpen: false,
  photoMode: false,
  driving: false,
  driveCameraYaw: 0,
  driveCameraPitch: 0.2,
  driveCameraDistance: 8.5,
  activeMissionIndex: 0,
  completed: new Set(),
  photos: [],
  score: 0,
  keys: new Set(),
  yaw: 0,
  pitch: 0.08,
  elapsed: 0,
  lastTime: 0,
  toastTimer: null,
  quality: 'balanced',
  cameraMode: 'walk',
  orbitYaw: 0,
  orbitPitch: 0.62,
  orbitDistance: 90,
  orbitTarget: new THREE.Vector3(),
  selectedLocation: null,
  contextVisible: false,
  dragging: false,
  lastPointerX: 0,
  lastPointerY: 0,
  pointerStartX: 0,
  pointerStartY: 0,
  dragDistance: 0,
};

let renderer;
let scene;
let camera;
let world;
let sun;
let vehicleState = createVehicleState();
let lastVehicleUiUpdate = 0;
let lastCollisionToast = 0;
let missions = [];
let gameData;
let minimapContext;
let cityMap;
let raycaster;
let mapReady = false;
let lastMinimapDraw = 0;
const geometryBoundsCache = new WeakMap();

function cachedBounds(points) {
  if (!points?.length) return null;
  if (!geometryBoundsCache.has(points)) geometryBoundsCache.set(points, polygonBounds(points));
  return geometryBoundsCache.get(points);
}

function showToast(message) {
  clearTimeout(state.toastTimer);
  ui.toast.textContent = message;
  ui.toast.classList.add('show');
  state.toastTimer = setTimeout(() => ui.toast.classList.remove('show'), 3600);
}

function setModal(modal, open) {
  if (open) {
    document.querySelectorAll('.modal').forEach((element) => element.classList.add('hidden'));
  }
  modal.classList.toggle('hidden', !open);
  state.modalOpen = [...document.querySelectorAll('.modal')].some((element) => !element.classList.contains('hidden'));
  if (state.modalOpen) state.keys.clear();
}

function closeModals() {
  document.querySelectorAll('.modal').forEach((element) => element.classList.add('hidden'));
  state.modalOpen = false;
}

function activeMission() {
  return missions[state.activeMissionIndex] || missions[0];
}

function allMissionsComplete() {
  return missions.length > 0 && state.completed.size === missions.length;
}

function placePlayerAtStart() {
  const mission = missions[0];
  if (!mission || !world) return;
  const marker = world.missionMarkers.find((item) => item.id === mission.id);
  const spawn = world.findSafeSpawn(mission, marker?.position);
  world.player.position.copy(spawn.position);
  world.city.updateBuildingLod(world.player.position, true);
  world.player.rotation.y = spawn.yaw + Math.PI;
  world.player.visible = true;
  state.driving = false;
  state.cameraMode = 'walk';
  const vehicleYaw = spawn.yaw + Math.PI;
  world.placePlayerVehicleNear(spawn.position, vehicleYaw);
  vehicleState = createVehicleState({
    x: world.playerVehicle.position.x,
    z: world.playerVehicle.position.z,
    yaw: vehicleYaw,
  });
  state.yaw = spawn.yaw;
  state.pitch = 0.04;
  state.orbitTarget.set(mission.x, 2, -mission.y);
  camera.position.set(
    world.player.position.x + Math.sin(state.yaw) * 5.8,
    3.2,
    world.player.position.z + Math.cos(state.yaw) * 5.8,
  );
  camera.lookAt(
    world.player.position.x - Math.sin(state.yaw) * 12,
    1.55,
    world.player.position.z - Math.cos(state.yaw) * 12,
  );
  updateCameraModeUI();
}

function updateVehicleUI(force = false) {
  if (!ui.vehiclePanel) return;
  const now = performance.now();
  if (!force && now - lastVehicleUiUpdate < 100) return;
  lastVehicleUiUpdate = now;
  ui.vehiclePanel.classList.toggle('hidden', !state.driving);
  if (ui.driveLabel) ui.driveLabel.textContent = state.driving ? 'Exit' : 'Drive';
  ui.driveButton?.classList.toggle('active', state.driving);
  if (!state.driving) return;
  ui.vehicleSpeed.textContent = String(Math.round(vehicleSpeedKmh(vehicleState)));
  ui.vehicleGear.textContent = vehicleGear(vehicleState);
  ui.vehicleStatus.textContent = vehicleState.collision
    ? 'Collision · ease off throttle'
    : 'Arcade drive · C to exit';
}

function enterVehicle() {
  if (!world || state.modalOpen || state.photoMode) return;
  if (state.driving) {
    exitVehicle();
    return;
  }
  const vehicle = world.playerVehicle;
  const distance = world.player.position.distanceTo(vehicle.position);
  if (distance > 14) {
    showToast(`কার কাছে আসুন — vehicle is ${Math.round(distance)} m away. Press C nearby.`);
    return;
  }
  state.driving = true;
  state.cameraMode = 'walk';
  state.keys.clear();
  state.driveCameraYaw = 0;
  state.driveCameraPitch = 0.2;
  state.driveCameraDistance = 8.5;
  world.player.visible = false;
  vehicle.visible = true;
  vehicleState = createVehicleState({
    x: vehicle.position.x,
    z: vehicle.position.z,
    yaw: vehicle.rotation.y,
  });
  // Keep the existing player position as the gameplay anchor while driving so
  // missions, minimap and LOD continue to follow the vehicle.
  world.player.position.set(vehicle.position.x, 0, vehicle.position.z);
  updateCameraModeUI();
  updateVehicleUI(true);
  showToast('Driving: W/S accelerate/brake, A/D steer, Space handbrake, C exit.');
}

function exitVehicle() {
  if (!state.driving || !world) return;
  const vehicle = world.playerVehicle;
  const yaw = vehicle.rotation.y;
  const forward = new THREE.Vector3(Math.sin(yaw), 0, Math.cos(yaw));
  const right = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
  const candidates = [
    right.clone().multiplyScalar(2.5),
    right.clone().multiplyScalar(-2.5),
    forward.clone().multiplyScalar(-3.4),
    forward.clone().multiplyScalar(3.4),
    right.clone().multiplyScalar(3.5).add(forward.clone().multiplyScalar(2)),
    right.clone().multiplyScalar(-3.5).add(forward.clone().multiplyScalar(2)),
  ];
  let exitPosition = null;
  for (const offset of candidates) {
    const candidate = vehicle.position.clone().add(offset);
    candidate.y = 0;
    const insideBounds = candidate.x > WORLD_BOUNDS.minX + 20 && candidate.x < WORLD_BOUNDS.maxX - 20
      && -candidate.z > WORLD_BOUNDS.minY + 20 && -candidate.z < WORLD_BOUNDS.maxY - 20;
    if (insideBounds && !world.isPositionBlocked(candidate.x, candidate.z, 0.55)) {
      exitPosition = candidate;
      break;
    }
  }
  if (!exitPosition) {
    exitPosition = vehicle.position.clone().add(right.clone().multiplyScalar(2.5));
    exitPosition.y = 0;
  }
  state.driving = false;
  state.cameraMode = 'walk';
  state.yaw = yaw + Math.PI;
  state.pitch = 0.04;
  world.player.visible = true;
  world.player.position.copy(exitPosition);
  world.player.rotation.y = yaw + Math.PI;
  vehicleState.speed = 0;
  vehicleState.lateralSpeed = 0;
  vehicleState.velocityX = 0;
  vehicleState.velocityZ = 0;
  vehicleState.collision = false;
  for (const light of vehicle.userData.brakeLights || []) light.material.emissiveIntensity = 0.8;
  updateCameraModeUI();
  updateVehicleUI(true);
  showToast('On foot. Walk back to the car and press C to drive.');
}

function toggleVehicle() {
  if (state.driving) exitVehicle();
  else enterVehicle();
}

function updateVehicle(dt) {
  if (!state.driving || !state.running || state.modalOpen || state.photoMode) return;
  const keys = state.keys;
  const controls = {
    forward: keys.has('KeyW') || keys.has('ArrowUp'),
    backward: keys.has('KeyS') || keys.has('ArrowDown'),
    left: keys.has('KeyA') || keys.has('ArrowLeft'),
    right: keys.has('KeyD') || keys.has('ArrowRight'),
    handbrake: keys.has('Space') || keys.has('ShiftLeft') || keys.has('ShiftRight'),
  };
  vehicleState = stepVehicle(vehicleState, controls, dt, {
    move: (position, delta) => world.moveVehicle(position, delta),
    radius: 1.15,
    bounds: {
      minX: WORLD_BOUNDS.minX + 25,
      maxX: WORLD_BOUNDS.maxX - 25,
      minY: WORLD_BOUNDS.minY + 25,
      maxY: WORLD_BOUNDS.maxY - 25,
    },
  });
  const vehicle = world.playerVehicle;
  vehicle.position.set(vehicleState.x, 0.25, vehicleState.z);
  vehicle.rotation.y = vehicleState.yaw;
  world.player.position.set(vehicleState.x, 0, vehicleState.z);
  const wheelRadius = vehicle.userData.wheelRadius || 0.37;
  for (const wheel of vehicle.userData.wheels || []) wheel.rotation.x += vehicleState.speed * dt / wheelRadius;
  for (const wheel of vehicle.userData.frontWheels || []) wheel.rotation.y = vehicleState.steering * 0.32;
  const braking = controls.backward || controls.handbrake;
  for (const light of vehicle.userData.brakeLights || []) {
    light.material.emissiveIntensity = braking ? 2.5 : 0.8;
  }
  if (vehicleState.collision && performance.now() - lastCollisionToast > 1400) {
    lastCollisionToast = performance.now();
    showToast('Collision — vehicle slowed. Steer away from the obstacle.');
  }
  updateVehicleUI();
}

function playerMapPosition() {
  return world?.player.position || new THREE.Vector3(0, 0, 0);
}

function drawFullMap() {
  if (!cityMap) return;
  cityMap.draw();
  ui.mapUnlockLabel.textContent = allMissionsComplete()
    ? 'FULL LOADED MAP · PHOTO TOUR COMPLETE'
    : 'ALL LOADED LAYERS VISIBLE';
}

function drawMinimap() {
  if (!minimapContext || !world || !gameData || state.modalOpen || state.photoMode) return;
  const now = performance.now();
  if (now - lastMinimapDraw < 300) return;
  lastMinimapDraw = now;
  const context = minimapContext;
  const size = ui.minimap.width;
  const player = playerMapPosition();
  const playerWorldY = -player.z;
  const radius = 850;
  const scale = size / (radius * 2);

  context.save();
  context.clearRect(0, 0, size, size);
  // .minimap-wrap already clips this canvas with border-radius/overflow.
  // A second canvas clip makes thousands of tiny building rectangles costly.
  context.fillStyle = '#29473c';
  context.fillRect(0, 0, size, size);

  const toMinimap = (x, y) => ({
    x: size / 2 + (x - player.x) * scale,
    y: size / 2 + (y - playerWorldY) * scale,
  });
  const inView = (points, padding = 120) => {
    const bounds = cachedBounds(points);
    if (!bounds) return false;
    return bounds.maxX >= player.x - radius - padding && bounds.minX <= player.x + radius + padding
      && bounds.maxY >= playerWorldY - radius - padding && bounds.minY <= playerWorldY + radius + padding;
  };
  const appendLocalOverview = (points, close = true, knownBounds = null, detailPixels = 3) => {
    if (!points?.length) return;
    const bounds = knownBounds || cachedBounds(points);
    if (!bounds) return;
    const first = toMinimap(bounds.minX, bounds.minY);
    const second = toMinimap(bounds.maxX, bounds.maxY);
    const minX = Math.min(first.x, second.x);
    const maxX = Math.max(first.x, second.x);
    const minY = Math.min(first.y, second.y);
    const maxY = Math.max(first.y, second.y);
    if (Math.max(maxX - minX, maxY - minY) < detailPixels) {
      context.rect(minX, minY, Math.max(0.5, maxX - minX), Math.max(0.5, maxY - minY));
    } else {
      appendLocal(points, close);
    }
  };
  const appendLocal = (points, close = false) => {
    if (!points?.length) return;
    points.forEach(([x, y], index) => {
      const point = toMinimap(x, y);
      if (index === 0) context.moveTo(point.x, point.y);
      else context.lineTo(point.x, point.y);
    });
    if (close) context.closePath();
  };
  context.beginPath();
  for (const body of gameData.water?.waterbodies || []) {
    if (inView(body.points)) appendLocalOverview(body.points);
  }
  context.fillStyle = '#3f8fa5';
  context.fill();
  const areaGroups = new Map();
  for (const area of gameData.areas?.features || []) {
    if (!inView(area.points)) continue;
    const color = area.category === 'park' || area.category === 'sports' ? '#668e55' : area.category === 'civic' ? '#a79f83' : '#82916d';
    if (!areaGroups.has(color)) areaGroups.set(color, []);
    areaGroups.get(color).push(area.points);
  }
  for (const [color, polygons] of areaGroups) {
    context.beginPath();
    for (const points of polygons) appendLocalOverview(points);
    context.fillStyle = color;
    context.fill();
  }

  const river = gameData.water?.river;
  if (river?.points && inView(river.points, 250)) {
    context.strokeStyle = '#4b9bb0';
    context.lineWidth = Math.max(4, (river.width_m || 92) * scale);
    context.lineCap = 'round';
    context.beginPath();
    river.points.forEach(([x, y], index) => {
      const point = toMinimap(x, y);
      if (index === 0) context.moveTo(point.x, point.y);
      else context.lineTo(point.x, point.y);
    });
    context.stroke();
  }

  const roads = gameData.roads?.roads || [];
  context.strokeStyle = '#9ca99e';
  context.lineWidth = Math.max(1, 8 * scale);
  context.beginPath();
  for (const road of roads) {
    if ((road.rank ?? 3) > 2 || !inView(road.points, 150)) continue;
    let started = false;
    for (const [x, y] of road.points) {
      const point = toMinimap(x, y);
      if (!started) {
        context.moveTo(point.x, point.y);
        started = true;
      } else context.lineTo(point.x, point.y);
    }
  }
  context.stroke();

  const nearbyBuildings = world.city?.entryIndex?.query(player.x, playerWorldY, radius + 100)
    || (gameData.buildings?.buildings || []);
  context.beginPath();
  for (const item of nearbyBuildings) {
    const building = item.entry || item;
    const points = building.footprint || building.points;
    if (!points?.length) continue;
    // The minimap is a navigation overview, not a survey drawing. Rectangles
    // keep it responsive; the full map and 3D inspector use exact footprints.
    appendLocalOverview(points, true, item.bounds || null, Infinity);
  }
  context.fillStyle = '#d7c5a4';
  context.fill();

  if (!state.photoMode) {
    for (const mission of missions) {
      if (state.completed.has(mission.id)) continue;
      const point = toMinimap(mission.x, mission.y);
      context.fillStyle = mission.id === activeMission()?.id ? '#f4c76c' : '#77e1e6';
      context.beginPath();
      context.arc(point.x, point.y, mission.id === activeMission()?.id ? 5 : 3, 0, Math.PI * 2);
      context.fill();
    }
  }

  context.translate(size / 2, size / 2);
  context.rotate(-state.yaw);
  context.fillStyle = '#ffffff';
  context.beginPath();
  context.moveTo(0, -9);
  context.lineTo(6, 7);
  context.lineTo(0, 4);
  context.lineTo(-6, 7);
  context.closePath();
  context.fill();
  context.restore();

  context.strokeStyle = 'rgba(255,255,255,.25)';
  context.lineWidth = 1;
  context.beginPath();
  context.arc(size / 2, size / 2, size / 2 - 1, 0, Math.PI * 2);
  context.stroke();
}

function buildMissionList() {
  ui.missionList.innerHTML = '';
  missions.forEach((mission, index) => {
    const button = document.createElement('button');
    button.className = `mission-item${index === state.activeMissionIndex ? ' active' : ''}${state.completed.has(mission.id) ? ' complete' : ''}`;
    const number = document.createElement('span');
    number.className = 'mission-number';
    number.textContent = state.completed.has(mission.id) ? '✓' : index + 1;
    const title = document.createElement('span');
    title.className = 'mission-item-title';
    title.textContent = mission.title;
    button.append(number, title);
    button.addEventListener('click', () => {
      if (state.completed.has(mission.id)) {
        showToast('এই মিশনটি সম্পূর্ণ হয়েছে। অন্য একটি লোকেশনে যাওয়া যাক।');
        return;
      }
      state.activeMissionIndex = index;
      updateMissionUI();
      world.setMissionStates(mission.id, state.completed);
      showToast(`লক্ষ্য নির্ধারণ: ${mission.title}`);
    });
    ui.missionList.appendChild(button);
  });
}

function updateMissionUI() {
  if (!missions.length) return;
  const mission = activeMission();
  const complete = allMissionsComplete();
  const distance = mission ? Math.round(world.player.position.distanceTo(new THREE.Vector3(mission.x, 0, -mission.y))) : 0;
  ui.missionTitle.textContent = complete ? 'Jashore photo tour complete' : mission.title;
  ui.missionDescription.textContent = complete
    ? 'All four landmarks are photographed. The comprehensive map is available—keep exploring freely.'
    : mission.description;
  ui.missionDistance.textContent = complete ? 'FREE ROAM' : `${distance} m`;
  ui.missionScore.textContent = `Score ${state.score}`;
  ui.missionProgress.style.width = `${state.completed.size / missions.length * 100}%`;
  ui.missionCount.textContent = `${state.completed.size} / ${missions.length} complete`;
  ui.photoStatus.textContent = state.photos.length ? `${state.photos.length} photo${state.photos.length === 1 ? '' : 's'} saved` : 'Find the beacon';
  ui.albumCount.textContent = state.photos.length;
  [...ui.missionList.children].forEach((button, index) => {
    button.classList.toggle('active', index === state.activeMissionIndex && !complete);
    button.classList.toggle('complete', state.completed.has(missions[index].id));
    button.querySelector('.mission-number').textContent = state.completed.has(missions[index].id) ? '✓' : index + 1;
  });
}

function enterPhotoMode() {
  if (!state.running || state.modalOpen) return;
  if (state.driving) {
    showToast('Exit the vehicle with C before entering photography mode.');
    return;
  }
  state.photoMode = true;
  state.keys.clear();
  if (world) world.player.visible = false;
  document.body.classList.add('photo-mode');
  ui.photoOverlay.classList.remove('hidden');
  ui.photoButton.classList.add('active');
  showToast('Photography mode: drag to aim, then press E or Capture.');
  updateMissionUI();
}

function exitPhotoMode() {
  state.photoMode = false;
  if (world) world.player.visible = true;
  document.body.classList.remove('photo-mode');
  ui.photoOverlay.classList.add('hidden');
  ui.photoButton.classList.remove('active');
  updateMissionUI();
}

function togglePhotoMode() {
  if (state.photoMode) exitPhotoMode();
  else enterPhotoMode();
}

function takePhoto() {
  if (!state.running || state.modalOpen) return;
  if (!state.photoMode) {
    enterPhotoMode();
    showToast('Photography mode opened. Press E again to capture.');
    return;
  }

  const mission = activeMission();
  camera.updateMatrixWorld();
  const target = new THREE.Vector3(mission.x, 4, -mission.y);
  const direction = new THREE.Vector3();
  camera.getWorldDirection(direction);
  const toTarget = target.clone().sub(camera.position);
  const distance = toTarget.length();
  const playerDistance = Math.hypot(
    world.player.position.x - mission.x,
    world.player.position.z + mission.y,
  );
  const closeEnough = Math.round(playerDistance) <= PHOTO_RADIUS;
  const inFrame = closeEnough && distance < 180 && direction.dot(toTarget.normalize()) > 0.9;

  ui.photoFlash.classList.remove('flash');
  void ui.photoFlash.offsetWidth;
  ui.photoFlash.classList.add('flash');
  renderer.render(scene, camera);
  const photo = {
    id: Date.now(),
    dataUrl: renderer.domElement.toDataURL('image/jpeg', 0.78),
    mission: mission.title,
    timestamp: new Date().toLocaleTimeString('en-GB'),
  };
  state.photos.push(photo);
  if (state.photos.length > 12) state.photos.shift();

  if (inFrame && !state.completed.has(mission.id)) {
    state.completed.add(mission.id);
    state.score += mission.reward;
    const nextIndex = missions.findIndex((item) => !state.completed.has(item.id));
    if (nextIndex >= 0) state.activeMissionIndex = nextIndex;
    world.setMissionStates(activeMission()?.id, state.completed);
    if (state.photoMode) exitPhotoMode();
    saveProgress();
    showToast(`মিশন সম্পূর্ণ! ${mission.title} — +${mission.reward} points. ${allMissionsComplete() ? 'Photo tour complete!' : 'Mission complete.'}`);
    drawFullMap();
  } else if (inFrame) {
    showToast('এই লোকেশনের ছবি আগেই তোলা হয়েছে। নতুন ছবি সংরক্ষণ হয়েছে।');
  } else if (!closeEnough) {
    showToast(`ছবি সংরক্ষণ হয়েছে। মিশনের জন্য ${PHOTO_RADIUS} m-এর মধ্যে আসুন। (${Math.round(playerDistance)} m)`);
  } else {
    showToast('ছবি সংরক্ষণ হয়েছে। গlowing landmark-কে ভিউফাইন্ডারের কেন্দ্রে আনুন।');
  }
  updateMissionUI();
}

function openAlbum() {
  ui.albumGrid.innerHTML = '';
  if (!state.photos.length) {
    const empty = document.createElement('p');
    empty.className = 'album-empty';
    empty.textContent = 'এখনও কোনো ছবি তোলা হয়নি। P চাপুন এবং লোকেশনের ছবি নিন।';
    ui.albumGrid.appendChild(empty);
  } else {
    [...state.photos].reverse().forEach((photo) => {
      const item = document.createElement('article');
      item.className = 'album-item';
      const image = document.createElement('img');
      image.src = photo.dataUrl;
      image.alt = photo.mission;
      const caption = document.createElement('p');
      caption.textContent = `${photo.mission} · ${photo.timestamp}`;
      item.append(image, caption);
      ui.albumGrid.appendChild(item);
    });
  }
  setModal(ui.albumModal, true);
}

function saveProgress() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      completed: [...state.completed],
      activeMissionIndex: state.activeMissionIndex,
      score: state.score,
      quality: state.quality,
    }));
  } catch (error) {
    console.warn('Progress could not be saved locally.', error);
  }
}

function loadProgress() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (!saved) return;
    const validIds = new Set(missions.map((mission) => mission.id));
    state.completed = new Set((saved.completed || []).filter((id) => validIds.has(id)));
    state.score = missions.filter((mission) => state.completed.has(mission.id)).reduce((sum, mission) => sum + mission.reward, 0);
    const firstIncomplete = missions.findIndex((mission) => !state.completed.has(mission.id));
    state.activeMissionIndex = firstIncomplete >= 0 ? firstIncomplete : Math.min(saved.activeMissionIndex || 0, missions.length - 1);
    if (QUALITY_SETTINGS[saved.quality]) state.quality = saved.quality;
  } catch (error) {
    console.warn('Saved progress could not be read.', error);
  }
}

function resetProgress() {
  state.completed.clear();
  state.photos = [];
  state.score = 0;
  state.activeMissionIndex = 0;
  try { localStorage.removeItem(STORAGE_KEY); } catch { /* Storage can be unavailable in private contexts. */ }
  if (state.photoMode) exitPhotoMode();
  placePlayerAtStart();
  if (world && missions[0]) world.setMissionStates(missions[0].id, state.completed);
  updateMissionUI();
  drawFullMap();
  showToast('Progress reset. Welcome back to Town Hall.');
}

function applyQuality() {
  const settings = QUALITY_SETTINGS[state.quality];
  if (!renderer) return;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, settings.pixelRatio));
  renderer.shadowMap.enabled = settings.shadows;
  if (sun) sun.castShadow = settings.shadows;
  world?.setDetailVisible(settings.details !== false);
  ui.qualityButton.textContent = `Graphics: ${settings.label}`;
  if (ui.graphicsButton) ui.graphicsButton.textContent = settings.label;
  saveProgress();
}

function cycleQuality() {
  const names = Object.keys(QUALITY_SETTINGS);
  state.quality = names[(names.indexOf(state.quality) + 1) % names.length];
  applyQuality();
  showToast(`Graphics: ${QUALITY_SETTINGS[state.quality].label}`);
}

function updateCameraModeUI() {
  const labels = {
    walk: state.driving
      ? 'DRIVE · W/S throttle/brake · A/D steer · C exit'
      : 'WALK · C drive · drag to look',
    orbit: 'ORBIT · drag to rotate · wheel to zoom',
    satellite: 'SATELLITE · drag to rotate · wheel for altitude',
  };
  if (ui.cameraModeLabel) ui.cameraModeLabel.textContent = labels[state.cameraMode] || labels.walk;
  ui.orbitButton?.classList.toggle('active', state.cameraMode === 'orbit');
  ui.satelliteButton?.classList.toggle('active', state.cameraMode === 'satellite');
  if (ui.driveLabel) ui.driveLabel.textContent = state.driving ? 'Exit' : 'Drive';
  ui.driveButton?.classList.toggle('active', state.driving);
}

function setCameraMode(mode) {
  if (!['walk', 'orbit', 'satellite'].includes(mode)) return;
  if (state.photoMode) exitPhotoMode();
  state.cameraMode = mode;
  state.keys.clear();
  if (mode !== 'walk') {
    const selected = state.selectedLocation;
    const mission = activeMission();
    const missionPosition = mission ? worldVector(mission.x, mission.y, 2) : null;
    const useMission = missionPosition && world.player.position.distanceTo(missionPosition) < 220;
    const target = state.driving
      ? world.player.position.clone().add(new THREE.Vector3(0, 1.2, 0))
      : selected
        ? worldVector(selected.x, selected.y, Math.min(12, Math.max(2, (selected.height || 8) * 0.45)))
        : useMission
          ? missionPosition
          : world.player.position.clone().add(new THREE.Vector3(0, 2, 0));
    state.orbitTarget.copy(target);
    state.orbitYaw = state.yaw;
    state.orbitPitch = mode === 'satellite' ? 1.18 : 0.62;
    state.orbitDistance = mode === 'satellite' ? 700 : 90;
  } else {
    state.yaw = state.orbitYaw;
    state.pitch = 0.04;
  }
  updateCameraModeUI();
  showToast(mode === 'walk' ? 'Walk mode' : mode === 'orbit' ? 'Orbit mode: drag to rotate, wheel to zoom.' : 'Satellite view: drag to rotate, wheel for altitude.');
}

function selectLocation(location) {
  if (!location) return;
  state.selectedLocation = location;
  document.body.classList.add('inspector-open');
  ui.locationCard.classList.remove('hidden');
  ui.locationName.textContent = location.name || location.hero_title || 'Selected place';
  const kind = location.category || location.kind || 'place';
  const osm = location.osmId || location.osm_id;
  const height = Number(location.height);
  ui.locationMeta.textContent = `${kind}${osm ? ` · OSM ${osm}` : ''}${height ? ` · height ${Math.round(height)} m` : ''}`;
  const status = location.dataStatus || location.heightSource || location.source || 'Loaded map feature';
  const estimatedNote = location.heightEstimated && !status.toLowerCase().includes('estimated') ? ' · height estimated' : '';
  ui.locationSource.textContent = `${status}${estimatedNote}`;
}

function clearLocation() {
  state.selectedLocation = null;
  document.body.classList.remove('inspector-open');
  ui.locationCard.classList.add('hidden');
}

function focusLocation(location) {
  if (!location || !world) return;
  selectLocation(location);
  if (state.photoMode) exitPhotoMode();
  closeModals();
  let span = 35;
  if (location.footprint?.length) {
    const xs = location.footprint.map((point) => point[0]);
    const ys = location.footprint.map((point) => point[1]);
    span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) || span;
  }
  state.cameraMode = 'orbit';
  state.orbitTarget.copy(worldVector(location.x, location.y, Math.min(12, Math.max(2, (location.height || 8) * 0.45))));
  state.orbitYaw = 0.65;
  state.orbitPitch = 0.62;
  state.orbitDistance = clamp(span * 1.8 + 35, 45, 180);
  world.city?.updateBuildingLod({ x: location.x, y: location.y }, true);
  updateCameraModeUI();
  showToast(`Focused: ${location.name || 'map position'}`);
}

function toggleContext(force) {
  state.contextVisible = typeof force === 'boolean' ? force : !state.contextVisible;
  world?.setContextVisible(state.contextVisible);
  if (ui.contextStatus) ui.contextStatus.textContent = state.contextVisible ? 'ON · illustrative' : 'off';
  ui.contextButton?.classList.toggle('active', state.contextVisible);
  if (ui.layerInputs.context) ui.layerInputs.context.checked = state.contextVisible;
  if (cityMap) {
    cityMap.layers.context = state.contextVisible;
    cityMap.draw();
  }
  showToast(state.contextVisible
    ? 'Illustrative context ON — procedural massing, not OSM or survey data.'
    : 'Illustrative context off — mapped data only.');
}

function pickBuilding(event) {
  if (!world || !camera || !raycaster || state.photoMode) return;
  const rect = ui.canvas.getBoundingClientRect();
  const pointer = new THREE.Vector2(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1,
  );
  raycaster.setFromCamera(pointer, camera);
  raycaster.near = 0;
  raycaster.far = Infinity;
  const hits = raycaster.intersectObjects(world.getPickableBuildings(), false);
  if (hits.length) {
    // Detailed LOD and the all-building mesh occupy the same surface. Prefer
    // the detailed hit when both are effectively coincident, so inspection does
    // not randomly fall back to the compact mesh's generic metadata.
    const detailedHit = hits.find((hit) => (
      !hit.object.userData.isBuildingLod && hit.distance <= hits[0].distance + 1.5
    ));
    const hit = detailedHit || hits[0];
    selectLocation(world.getBuildingInfo(hit.object, hit.faceIndex));
  }
}

function updatePlayer(dt) {
  if (!state.running || state.modalOpen || state.photoMode || state.driving || state.cameraMode !== 'walk') return;
  const forward = new THREE.Vector3(-Math.sin(state.yaw), 0, -Math.cos(state.yaw));
  const right = new THREE.Vector3(Math.cos(state.yaw), 0, -Math.sin(state.yaw));
  const movement = new THREE.Vector3();
  if (state.keys.has('KeyW') || state.keys.has('ArrowUp')) movement.add(forward);
  if (state.keys.has('KeyS') || state.keys.has('ArrowDown')) movement.sub(forward);
  if (state.keys.has('KeyD') || state.keys.has('ArrowRight')) movement.add(right);
  if (state.keys.has('KeyA') || state.keys.has('ArrowLeft')) movement.sub(right);
  const sprinting = state.keys.has('ShiftLeft') || state.keys.has('ShiftRight');
  const speed = sprinting ? 16 : 8;
  if (movement.lengthSq() > 0) {
    movement.normalize().multiplyScalar(speed * dt);
    world.movePlayer(world.player.position, movement);
    world.player.position.x = clamp(world.player.position.x, WORLD_BOUNDS.minX + 60, WORLD_BOUNDS.maxX - 60);
    world.player.position.z = clamp(world.player.position.z, -WORLD_BOUNDS.maxY + 60, -WORLD_BOUNDS.minY - 60);
    const targetRotation = Math.atan2(movement.x, movement.z);
    let difference = targetRotation - world.player.rotation.y;
    difference = Math.atan2(Math.sin(difference), Math.cos(difference));
    world.player.rotation.y += difference * Math.min(1, dt * 12);
    const limbs = world.player.userData.limbs;
    if (limbs) {
      const swing = Math.sin(state.elapsed * (sprinting ? 14 : 9)) * (sprinting ? 0.65 : 0.42);
      limbs.leftLeg.rotation.x = swing;
      limbs.rightLeg.rotation.x = -swing;
      limbs.leftArm.rotation.x = -swing * 0.65;
      limbs.rightArm.rotation.x = swing * 0.65;
    }
    world.player.position.y = Math.abs(Math.sin(state.elapsed * (sprinting ? 14 : 9))) * 0.045;
  } else {
    const limbs = world.player.userData.limbs;
    if (limbs) Object.values(limbs).forEach((limb) => { limb.rotation.x *= Math.max(0, 1 - dt * 10); });
    world.player.position.y *= Math.max(0, 1 - dt * 10);
  }
}

function updateCamera(dt) {
  if (!world) return;
  const player = world.player.position;

  if (state.photoMode) {
    const eye = new THREE.Vector3(player.x, player.y + 1.7, player.z);
    camera.position.lerp(eye, 1 - Math.exp(-dt * 18));
    const cosPitch = Math.cos(state.pitch);
    const forward = new THREE.Vector3(
      -Math.sin(state.yaw) * cosPitch,
      Math.sin(state.pitch),
      -Math.cos(state.yaw) * cosPitch,
    );
    camera.lookAt(camera.position.clone().add(forward.multiplyScalar(20)));
  } else if (state.driving && state.cameraMode === 'walk') {
    const vehicle = world.playerVehicle;
    const cameraYaw = vehicle.rotation.y + state.driveCameraYaw;
    const pitch = clamp(state.driveCameraPitch, 0.04, 0.72);
    const horizontal = Math.cos(pitch) * state.driveCameraDistance;
    const desired = new THREE.Vector3(
      vehicle.position.x - Math.sin(cameraYaw) * horizontal,
      vehicle.position.y + 2.1 + Math.sin(pitch) * state.driveCameraDistance,
      vehicle.position.z - Math.cos(cameraYaw) * horizontal,
    );
    camera.position.lerp(desired, 1 - Math.exp(-dt * 9));
    const lookAhead = 4.5;
    camera.lookAt(
      vehicle.position.x + Math.sin(vehicle.rotation.y) * lookAhead,
      vehicle.position.y + 1.05,
      vehicle.position.z + Math.cos(vehicle.rotation.y) * lookAhead,
    );
  } else if (state.cameraMode === 'orbit' || state.cameraMode === 'satellite') {
    if (state.driving) state.orbitTarget.set(world.player.position.x, 1.2, world.player.position.z);
    const pitch = clamp(state.orbitPitch, 0.08, 1.45);
    const horizontal = Math.cos(pitch) * state.orbitDistance;
    const desired = new THREE.Vector3(
      state.orbitTarget.x + Math.sin(state.orbitYaw) * horizontal,
      state.orbitTarget.y + Math.sin(pitch) * state.orbitDistance,
      state.orbitTarget.z + Math.cos(state.orbitYaw) * horizontal,
    );
    camera.position.lerp(desired, 1 - Math.exp(-dt * 10));
    camera.lookAt(state.orbitTarget);
    world.city?.updateBuildingLod(state.orbitTarget);
  } else {
    const offset = new THREE.Vector3(
      Math.sin(state.yaw) * 5.8,
      3.2,
      Math.cos(state.yaw) * 5.8,
    );
    const eye = new THREE.Vector3(player.x, player.y + 1.7, player.z);
    const desired = new THREE.Vector3(player.x + offset.x, player.y + offset.y, player.z + offset.z);
    // Keep the third-person camera out of building walls. Beacons and area
    // polygons are deliberately not in this obstacle list.
    const direction = desired.clone().sub(eye);
    const length = direction.length();
    if (length > 0.1) {
      direction.normalize();
      scene.updateMatrixWorld();
      raycaster.set(eye, direction);
      raycaster.near = 0;
      raycaster.far = length;
      const hits = raycaster.intersectObjects(world.getCameraObstacles(), false);
      if (hits.length && hits[0].distance < length) {
        desired.copy(eye).addScaledVector(direction, Math.max(0.8, hits[0].distance - 0.35));
      }
    }
    camera.position.lerp(desired, 1 - Math.exp(-dt * 12));
    const lookAt = new THREE.Vector3(
      player.x - Math.sin(state.yaw) * 12,
      player.y + 1.55 + state.pitch * 12,
      player.z - Math.cos(state.yaw) * 12,
    );
    camera.lookAt(lookAt);
  }

  if (activeMission()) {
    const mission = activeMission();
    const distance = Math.hypot(player.x - mission.x, player.z + mission.y);
    ui.photoModeDistance.textContent = `${Math.round(distance)} m to target · photo radius ${PHOTO_RADIUS} m`;
  }
}

function animate(time) {
  requestAnimationFrame(animate);
  if (!renderer || !world) return;
  // Do not render the full scene behind the start screen. This keeps the start
  // button responsive and avoids paying for frames the player cannot see yet.
  if (!state.started) {
    state.lastTime = time;
    return;
  }
  const dt = Math.min(0.05, (time - state.lastTime) / 1000 || 0.016);
  state.lastTime = time;
  state.elapsed += dt;
  updatePlayer(dt);
  updateVehicle(dt);
  world.update(dt, state.elapsed);
  if (sun) {
    sun.target.position.set(world.player.position.x, 0, world.player.position.z);
    sun.position.set(world.player.position.x - 600, 900, world.player.position.z + 400);
    sun.target.updateMatrixWorld();
  }
  updateCamera(dt);
  renderer.render(scene, camera);
  if (mapReady) drawMinimap();
  if (state.running && Math.floor(state.elapsed * 4) !== Math.floor((state.elapsed - dt) * 4)) updateMissionUI();
}

function setupInput() {
  window.addEventListener('keydown', (event) => {
    if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space'].includes(event.code)) event.preventDefault();
    if (event.code === 'Escape') {
      closeModals();
      if (state.photoMode) exitPhotoMode();
      return;
    }
    if (!state.started) return;
    if (event.code === 'KeyM') {
      const open = ui.mapModal.classList.contains('hidden');
      if (open) drawFullMap();
      setModal(ui.mapModal, open);
      return;
    }
    if (event.code === 'KeyB') {
      const open = ui.albumModal.classList.contains('hidden');
      if (open) openAlbum(); else setModal(ui.albumModal, false);
      return;
    }
    if (event.code === 'KeyH' || event.code === 'F1') {
      setModal(ui.helpModal, ui.helpModal.classList.contains('hidden'));
      return;
    }
    if (state.modalOpen) return;
    if (event.code === 'KeyC') {
      if (!event.repeat) toggleVehicle();
      return;
    }
    if (state.driving && event.code === 'Space') {
      if (!event.repeat) state.keys.add(event.code);
      return;
    }
    if (state.driving && event.code === 'KeyE') {
      showToast('Photography is available on foot. Press C to exit the vehicle.');
      return;
    }
    if (event.code === 'KeyO') {
      setCameraMode(state.cameraMode === 'orbit' ? 'walk' : 'orbit');
      return;
    }
    if (event.code === 'KeyV') {
      setCameraMode(state.cameraMode === 'satellite' ? 'walk' : 'satellite');
      return;
    }
    if (event.code === 'KeyF') {
      focusLocation(state.selectedLocation || activeMission());
      return;
    }
    if (event.code === 'KeyR') {
      setCameraMode('walk');
      return;
    }
    if (event.code === 'KeyN' && state.cameraMode !== 'walk') {
      state.orbitYaw = 0;
      showToast('Camera north reset.');
      return;
    }
    if (event.code === 'KeyP') {
      togglePhotoMode();
      return;
    }
    if (event.code === 'KeyE' || event.code === 'Space') {
      takePhoto();
      return;
    }
    if (!event.repeat) state.keys.add(event.code);
  });
  window.addEventListener('keyup', (event) => state.keys.delete(event.code));
  window.addEventListener('blur', () => {
    state.keys.clear();
    state.dragging = false;
  });

  ui.canvas.addEventListener('pointerdown', (event) => {
    if (!state.started || state.modalOpen) return;
    state.dragging = true;
    state.lastPointerX = event.clientX;
    state.lastPointerY = event.clientY;
    state.pointerStartX = event.clientX;
    state.pointerStartY = event.clientY;
    state.dragDistance = 0;
    ui.canvas.setPointerCapture?.(event.pointerId);
  });
  ui.canvas.addEventListener('pointermove', (event) => {
    if (!state.dragging || state.modalOpen) return;
    const dx = event.clientX - state.lastPointerX;
    const dy = event.clientY - state.lastPointerY;
    state.lastPointerX = event.clientX;
    state.lastPointerY = event.clientY;
    state.dragDistance += Math.abs(dx) + Math.abs(dy);
    if (state.driving && state.cameraMode === 'walk') {
      state.driveCameraYaw -= dx * 0.005;
      state.driveCameraPitch = clamp(state.driveCameraPitch + dy * 0.003, 0.04, 0.72);
    } else if (state.cameraMode === 'orbit' || state.cameraMode === 'satellite') {
      state.orbitYaw -= dx * 0.005;
      state.orbitPitch = clamp(state.orbitPitch + dy * 0.003, 0.08, 1.45);
    } else {
      state.yaw -= dx * 0.005;
      state.pitch = clamp(state.pitch - dy * 0.003, -0.5, 1.2);
    }
  });
  const stopDragging = (event) => {
    const shouldPick = event.type === 'pointerup' && state.dragging && state.dragDistance < 6;
    state.dragging = false;
    if (shouldPick && !state.modalOpen) pickBuilding(event);
  };
  ui.canvas.addEventListener('pointerup', stopDragging);
  ui.canvas.addEventListener('pointercancel', stopDragging);
  ui.canvas.addEventListener('wheel', (event) => {
    if (state.modalOpen) return;
    if (state.driving && state.cameraMode === 'walk') {
      event.preventDefault();
      state.driveCameraDistance = clamp(
        state.driveCameraDistance * Math.exp(event.deltaY * 0.001),
        4.5,
        16,
      );
      return;
    }
    if (state.cameraMode === 'walk') return;
    event.preventDefault();
    state.orbitDistance = clamp(state.orbitDistance * Math.exp(event.deltaY * 0.001), 20, 1800);
  }, { passive: false });
  ui.canvas.addEventListener('dblclick', (event) => {
    pickBuilding(event);
    if (state.selectedLocation) focusLocation(state.selectedLocation);
  });

  ui.startButton.addEventListener('click', () => {
    state.started = true;
    state.running = true;
    ui.start.classList.add('hidden');
    ui.hud.classList.remove('hidden');
    if (document.pointerLockElement) document.exitPointerLock();
    showToast('WASD walk · কার near press C to drive · O orbit · V satellite.');
  });
  ui.mapButton.addEventListener('click', () => {
    const open = ui.mapModal.classList.contains('hidden');
    if (open) drawFullMap();
    setModal(ui.mapModal, open);
  });
  ui.photoButton.addEventListener('click', togglePhotoMode);
  ui.driveButton?.addEventListener('click', toggleVehicle);
  ui.orbitButton.addEventListener('click', () => setCameraMode(state.cameraMode === 'orbit' ? 'walk' : 'orbit'));
  ui.satelliteButton.addEventListener('click', () => setCameraMode(state.cameraMode === 'satellite' ? 'walk' : 'satellite'));
  ui.contextButton.addEventListener('click', () => toggleContext());
  ui.locationClose.addEventListener('click', clearLocation);
  ui.focusButton.addEventListener('click', () => focusLocation(state.selectedLocation));
  ui.albumButton.addEventListener('click', openAlbum);
  ui.helpButton.addEventListener('click', () => setModal(ui.helpModal, true));
  ui.captureButton.addEventListener('click', takePhoto);
  ui.exitPhotoButton.addEventListener('click', exitPhotoMode);
  ui.qualityButton.addEventListener('click', cycleQuality);
  ui.graphicsButton.addEventListener('click', cycleQuality);
  ui.resetButton.addEventListener('click', resetProgress);
  document.querySelectorAll('[data-close]').forEach((button) => {
    button.addEventListener('click', () => setModal(document.getElementById(button.dataset.close), false));
  });
  document.querySelectorAll('.modal').forEach((modal) => {
    modal.addEventListener('click', (event) => {
      if (event.target === modal) setModal(modal, false);
    });
  });
}

async function initialize() {
  try {
    renderer = new THREE.WebGLRenderer({ canvas: ui.canvas, antialias: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.35));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;

    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x9bbbc3);
    scene.fog = new THREE.Fog(0x9bbbc3, 420, 2400);
    camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 6000);
    raycaster = new THREE.Raycaster();

    scene.add(new THREE.HemisphereLight(0xc9e5ee, 0x526044, 2.1));
    sun = new THREE.DirectionalLight(0xffe1ad, 2.8);
    sun.position.set(-600, 900, 400);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.camera.left = -500;
    sun.shadow.camera.right = 500;
    sun.shadow.camera.top = 500;
    sun.shadow.camera.bottom = -500;
    sun.shadow.camera.near = 1;
    sun.shadow.camera.far = 2200;
    sun.shadow.bias = -0.0005;
    scene.add(sun, sun.target);

    ui.loadingText.textContent = 'Map data loading…';
    gameData = await loadWorldData();
    missions = getMissions(gameData.landmarks);
    loadProgress();
    ui.loadingText.textContent = 'Building roads, river and landmarks…';
    world = createWorld(scene, gameData, missions);
    if (new URLSearchParams(window.location.search).has('debug')) {
      window.__jashoreDebug = {
        scene, camera, world, state, missions, renderer, gameData,
        setCameraMode, focusLocation, toggleContext,
        enterVehicle, exitVehicle, toggleVehicle, updateVehicle, updateCamera, updateVehicleUI,
        get vehicleState() { return vehicleState; },
        get cityMap() { return cityMap; },
      };
    }

    placePlayerAtStart();
    world.setMissionStates(activeMission()?.id, state.completed);

    mapReady = true;
    ui.minimap.width = 360;
    ui.minimap.height = 360;
    minimapContext = ui.minimap.getContext('2d');
    ui.fullMap.width = 1400;
    ui.fullMap.height = 1000;
    cityMap = createCityMap({
      canvas: ui.fullMap,
      searchInput: ui.mapSearch,
      resultsElement: ui.mapResults,
      statusElement: ui.mapStatus,
      layerInputs: ui.layerInputs,
      onFocus: focusLocation,
      onContextChange: toggleContext,
      getPlayer: playerMapPosition,
      getMissions: () => missions,
      getCompleted: () => state.completed,
      getActiveMission: activeMission,
      getContextFeatures: () => world?.city?.contextGroup.children
        .map((group) => group.userData.building)
        .filter(Boolean) || [],
    });
    cityMap.setData(gameData);

    buildMissionList();
    updateMissionUI();
    applyQuality();
    drawMinimap();
    setupInput();
    updateCameraModeUI();
    updateVehicleUI(true);

    window.addEventListener('resize', () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    });

    ui.loading.classList.add('hidden');
    ui.start.classList.remove('hidden');
    requestAnimationFrame(animate);
  } catch (error) {
    console.error(error);
    ui.loadingTitle.textContent = 'World could not be loaded';
    ui.loadingText.textContent = error.message;
    ui.loading.querySelector('.loading-bar')?.classList.add('hidden');
  }
}

initialize();

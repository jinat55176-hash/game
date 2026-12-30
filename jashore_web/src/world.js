import * as THREE from 'three';
import { WORLD_BOUNDS, WORLD_CENTER } from './data.js';
import { createCityLayers, createCityVegetation } from './city.js';
import {
  createSpatialIndex,
  distanceToPolygon,
  footprintContains,
  polygonBounds,
  worldVector as geoWorldVector,
} from './geo.js';
import {
  createBoat,
  createCar,
  createHumanoid,
  makeTextSprite,
  material,
} from './models.js';
import { createPlayerVehicle } from './playerVehicle.js';

const worldVector = (x, y, height = 0) => new THREE.Vector3(x, height, -y);
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

function createCollisionSystem(colliders) {
  const index = createSpatialIndex(colliders, (collider) => collider.bounds, 200);
  const nearby = (x, y, radius = 0) => index.query(x, y, radius)
    .filter((collider) => collider.active !== false);
  const blocked = (x, z, radius = 0.45) => {
    const y = -z;
    return nearby(x, y, radius).some((collider) => footprintContains(x, y, collider.points, radius));
  };
  const collisionCount = (x, z, radius = 0.45) => {
    const y = -z;
    return nearby(x, y, radius).reduce((count, collider) => (
      count + (footprintContains(x, y, collider.points, radius) ? 1 : 0)
    ), 0);
  };
  const clearance = (x, z) => {
    const y = -z;
    return nearby(x, y, 300).reduce((minimum, collider) => (
      Math.min(minimum, distanceToPolygon(x, y, collider.points))
    ), Infinity);
  };
  const lineBlocked = (from, to, radius = 0.2, ignoreEnd = 0.18) => {
    const distance = Math.hypot(to.x - from.x, to.y - from.y);
    const steps = Math.max(1, Math.ceil(distance / 2));
    for (let step = 1; step < steps; step += 1) {
      const t = step / steps;
      if (t > 1 - ignoreEnd) continue;
      const x = from.x + (to.x - from.x) * t;
      const y = from.y + (to.y - from.y) * t;
      if (nearby(x, y, radius).some((collider) => footprintContains(x, y, collider.points, radius))) return true;
    }
    return false;
  };
  const move = (position, delta, radius = 0.45) => {
    const length = Math.hypot(delta.x, delta.z);
    const steps = Math.max(1, Math.ceil(length / 0.45));
    let x = position.x;
    let z = position.z;
    const initiallyBlocked = blocked(x, z, radius);
    for (let step = 0; step < steps; step += 1) {
      const dx = delta.x / steps;
      const dz = delta.z / steps;
      const candidates = [
        { x: x + dx, z: z + dz },
        { x: x + dx, z },
        { x, z: z + dz },
      ];
      let next = candidates.find((candidate) => !blocked(candidate.x, candidate.z, radius));
      if (!next && initiallyBlocked) {
        // If a debug teleport or an optional layer put us inside geometry,
        // permit movement that reduces penetration instead of locking the player.
        next = candidates.sort((a, b) => (
          collisionCount(a.x, a.z, radius) - collisionCount(b.x, b.z, radius)
        ))[0];
        if (collisionCount(next.x, next.z, radius) >= collisionCount(x, z, radius)) next = null;
      }
      if (next) {
        x = next.x;
        z = next.z;
      }
    }
    position.x = x;
    position.z = z;
    return position;
  };
  const findSafeSpawn = (mission, targetPosition = null) => {
    const target = targetPosition?.clone ? targetPosition.clone() : geoWorldVector(mission.x, mission.y);
    const candidates = [];
    for (const distance of [42, 60, 85, 115, 155, 210, 280]) {
      for (let index = 0; index < 20; index += 1) {
        const angle = (index / 20) * Math.PI * 2 + 0.13;
        const x = target.x + Math.cos(angle) * distance;
        const z = target.z + Math.sin(angle) * distance;
        if (blocked(x, z, 1.0)) continue;
        const yaw = Math.atan2(-(target.x - x), -(target.z - z));
        const cameraX = x + Math.sin(yaw) * 6;
        const cameraZ = z + Math.cos(yaw) * 6;
        if (blocked(cameraX, cameraZ, 0.5)) continue;
        const targetDistance = Math.hypot(target.x - x, target.z - z);
        const ignoreEnd = clamp(24 / Math.max(1, targetDistance), 0.18, 0.65);
        const penalty = lineBlocked({ x, y: -z }, { x: target.x, y: -target.z }, 0.25, ignoreEnd) ? 1 : 0;
        const score = penalty * 100000 + distance - Math.min(30, clearance(x, z)) * 0.08;
        candidates.push({ position: new THREE.Vector3(x, 0, z), yaw, score });
      }
    }
    candidates.sort((a, b) => a.score - b.score);
    if (candidates.length) return candidates[0];
    // Last-resort search farther from the landmark; the UI still reports if a
    // particular source extract has no safe candidate.
    for (const distance of [350, 450, 600]) {
      for (let index = 0; index < 32; index += 1) {
        const angle = (index / 32) * Math.PI * 2;
        const x = target.x + Math.cos(angle) * distance;
        const z = target.z + Math.sin(angle) * distance;
        if (!blocked(x, z, 1)) {
          const yaw = Math.atan2(-(target.x - x), -(target.z - z));
          return { position: new THREE.Vector3(x, 0, z), yaw };
        }
      }
    }
    return { position: new THREE.Vector3(target.x, 0, target.z + 300), yaw: 0 };
  };
  return { blocked, move, findSafeSpawn, lineBlocked, clearance };
}

function seededRandom(seed) {
  let value = seed >>> 0;
  return () => {
    value = (value * 1664525 + 1013904223) >>> 0;
    return value / 4294967296;
  };
}

function ribbonGeometry(points, width, height = 0.06) {
  const positions = [];
  const indices = [];
  if (!points || points.length < 2) return new THREE.BufferGeometry();

  const halfWidth = Math.max(0.5, width / 2);
  for (let index = 0; index < points.length; index += 1) {
    const previous = points[Math.max(0, index - 1)];
    const next = points[Math.min(points.length - 1, index + 1)];
    const dx = next[0] - previous[0];
    const dy = next[1] - previous[1];
    const length = Math.hypot(dx, dy) || 1;
    const perpendicularX = -dy / length;
    const perpendicularY = dx / length;
    const [x, y] = points[index];
    positions.push(
      x + perpendicularX * halfWidth, height, -(y + perpendicularY * halfWidth),
      x - perpendicularX * halfWidth, height, -(y - perpendicularY * halfWidth),
    );
    if (index < points.length - 1) {
      const base = index * 2;
      indices.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
    }
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

function mergeGeometries(geometries) {
  const positions = [];
  const indices = [];
  let offset = 0;
  for (const geometry of geometries) {
    const attribute = geometry.getAttribute('position');
    if (!attribute) continue;
    for (let index = 0; index < attribute.count; index += 1) {
      positions.push(attribute.getX(index), attribute.getY(index), attribute.getZ(index));
    }
    if (geometry.index) {
      for (let index = 0; index < geometry.index.count; index += 1) {
        indices.push(geometry.index.getX(index) + offset);
      }
    } else {
      for (let index = 0; index < attribute.count; index += 1) indices.push(index + offset);
    }
    offset += attribute.count;
  }
  const merged = new THREE.BufferGeometry();
  merged.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  merged.setIndex(indices);
  merged.computeVertexNormals();
  return merged;
}

function linePositions(points, height) {
  const positions = [];
  for (let index = 0; index < points.length - 1; index += 1) {
    const [x1, y1] = points[index];
    const [x2, y2] = points[index + 1];
    positions.push(x1, height, -y1, x2, height, -y2);
  }
  return positions;
}

function createGroundTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const context = canvas.getContext('2d');
  const random = seededRandom(0x67726f75);
  context.fillStyle = '#deded2';
  context.fillRect(0, 0, 256, 256);
  for (let index = 0; index < 2400; index += 1) {
    const shade = 175 + Math.floor(random() * 65);
    context.fillStyle = `rgba(${shade},${shade},${Math.max(150, shade - 8)},.22)`;
    const size = 1 + random() * 4;
    context.fillRect(random() * 256, random() * 256, size, size);
  }
  for (let index = 0; index < 70; index += 1) {
    context.strokeStyle = 'rgba(120,135,105,.08)';
    context.lineWidth = 1 + random() * 2;
    context.beginPath();
    const x = random() * 256;
    const y = random() * 256;
    context.moveTo(x, y);
    context.lineTo(x + (random() - 0.5) * 35, y + (random() - 0.5) * 35);
    context.stroke();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(160, 120);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

function createGround(scene) {
  const width = WORLD_BOUNDS.maxX - WORLD_BOUNDS.minX;
  const depth = WORLD_BOUNDS.maxY - WORLD_BOUNDS.minY;
  const geometry = new THREE.PlaneGeometry(width, depth, 48, 36);
  geometry.rotateX(-Math.PI / 2);
  const positions = geometry.getAttribute('position');
  const colors = [];
  const low = new THREE.Color(0x63864d);
  const high = new THREE.Color(0x91a85e);
  for (let index = 0; index < positions.count; index += 1) {
    const x = positions.getX(index);
    const z = positions.getZ(index);
    positions.setY(index, -0.25 + Math.sin(x * 0.002 + z * 0.001) * 0.12);
    const mix = (Math.sin(x * 0.013 + z * 0.017) + 1) / 2;
    const color = low.clone().lerp(high, mix * 0.65);
    colors.push(color.r, color.g, color.b);
  }
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.computeVertexNormals();
  const texture = createGroundTexture();
  texture.repeat.set(width / 66, depth / 64);
  const ground = new THREE.Mesh(
    geometry,
    new THREE.MeshStandardMaterial({ vertexColors: true, map: texture, roughness: 1, metalness: 0 }),
  );
  ground.position.set(WORLD_CENTER.x, 0, -WORLD_CENTER.y);
  ground.receiveShadow = true;
  scene.add(ground);
  return ground;
}

function createRoads(scene, roadData) {
  const roads = roadData.roads || [];
  const major = [];
  const minorPositions = [];
  const centerPositions = [];
  const dashPositions = [];

  for (const road of roads) {
    if (!road.points || road.points.length < 2) continue;
    const isMajor = road.rank <= 2 || road.length_m > 1200;
    if (isMajor && major.length < 260) major.push(road);
    else minorPositions.push(...linePositions(road.points, 0.07));
    if (road.rank <= 1) centerPositions.push(...linePositions(road.points, 0.14));
    if (road.rank <= 2) {
      for (let segment = 0; segment < road.points.length - 1; segment += 1) {
        const [x1, y1] = road.points[segment];
        const [x2, y2] = road.points[segment + 1];
        const length = Math.hypot(x2 - x1, y2 - y1);
        if (length < 1) continue;
        const dx = (x2 - x1) / length * 3;
        const dy = (y2 - y1) / length * 3;
        for (let distance = 9; distance < length; distance += 18) {
          const t = distance / length;
          const x = x1 + (x2 - x1) * t;
          const y = y1 + (y2 - y1) * t;
          dashPositions.push(x - dx, 0.16, -(y - dy), x + dx, 0.16, -(y + dy));
        }
      }
    }
  }

  const geometries = major.map((road) => ribbonGeometry(road.points, Math.max(3, road.width_m || 8), 0.08));
  if (geometries.length) {
    const roadMesh = new THREE.Mesh(
      mergeGeometries(geometries),
      material(0x3e4850, { roughness: 0.96, side: THREE.DoubleSide }),
    );
    roadMesh.receiveShadow = true;
    scene.add(roadMesh);
  }

  if (minorPositions.length) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(minorPositions, 3));
    scene.add(new THREE.LineSegments(
      geometry,
      new THREE.LineBasicMaterial({ color: 0x59636a, transparent: true, opacity: 0.58 }),
    ));
  }
  if (centerPositions.length) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(centerPositions, 3));
    scene.add(new THREE.LineSegments(
      geometry,
      new THREE.LineBasicMaterial({ color: 0xd8c58c, transparent: true, opacity: 0.62 }),
    ));
  }
  if (dashPositions.length) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(dashPositions, 3));
    scene.add(new THREE.LineSegments(
      geometry,
      new THREE.LineBasicMaterial({ color: 0xf0dfb0, transparent: true, opacity: 0.72 }),
    ));
  }
  return major;
}

function createWater(scene, waterData) {
  const group = new THREE.Group();
  const waterMaterial = new THREE.MeshStandardMaterial({
    color: 0x3d9db4,
    roughness: 0.24,
    metalness: 0.12,
    transparent: true,
    opacity: 0.84,
    side: THREE.DoubleSide,
  });

  if (waterData.river?.points) {
    const river = new THREE.Mesh(
      ribbonGeometry(waterData.river.points, waterData.river.width_m || 92, 0.04),
      waterMaterial,
    );
    group.add(river);
  }
  for (const canal of waterData.canals || []) {
    if (!canal.points) continue;
    group.add(new THREE.Mesh(
      ribbonGeometry(canal.points, canal.width_m || 8, 0.045),
      waterMaterial,
    ));
  }

  const bodies = [...(waterData.waterbodies || [])]
    .sort((a, b) => (b.area_m2 || 0) - (a.area_m2 || 0));
  const bodyGeometries = [];
  for (const body of bodies) {
    if (!body.points || body.points.length < 3) continue;
    const shape = new THREE.Shape();
    body.points.forEach(([x, y], index) => {
      if (index === 0) shape.moveTo(x, y);
      else shape.lineTo(x, y);
    });
    shape.closePath();
    for (const hole of body.holes || []) {
      if (!hole?.length) continue;
      const path = new THREE.Path();
      hole.forEach(([x, y], index) => {
        if (index === 0) path.moveTo(x, y);
        else path.lineTo(x, y);
      });
      path.closePath();
      shape.holes.push(path);
    }
    const geometry = new THREE.ShapeGeometry(shape);
    geometry.rotateX(-Math.PI / 2);
    bodyGeometries.push(geometry);
  }
  if (bodyGeometries.length) {
    const mesh = new THREE.Mesh(mergeGeometries(bodyGeometries), waterMaterial);
    mesh.position.y = 0.035;
    group.add(mesh);
  }
  scene.add(group);
  return group;
}

function makeRoute(points) {
  const vectors = points.map(([x, y]) => worldVector(x, y, 0.25));
  const cumulative = [0];
  let total = 0;
  for (let index = 1; index < vectors.length; index += 1) {
    total += vectors[index].distanceTo(vectors[index - 1]);
    cumulative.push(total);
  }
  return { points: vectors, cumulative, total };
}

function sampleRoute(route, distance) {
  if (!route?.points.length || route.total <= 0) return null;
  const wrapped = ((distance % route.total) + route.total) % route.total;
  let index = 0;
  while (index < route.cumulative.length - 2 && route.cumulative[index + 1] < wrapped) index += 1;
  const start = route.points[index];
  const end = route.points[index + 1] || start;
  const segmentLength = route.cumulative[index + 1] - route.cumulative[index] || 1;
  const t = clamp((wrapped - route.cumulative[index]) / segmentLength, 0, 1);
  const position = start.clone().lerp(end, t);
  const direction = end.clone().sub(start).normalize();
  return { position, direction };
}

function beaconPosition(mission, landmarks, buildingData) {
  const entry = (landmarks.heroes || []).find((hero) => (
    hero.hero_title === mission.heroTitle || hero.hero_style === mission.id
  ));
  if (!entry || entry.category === 'park') return worldVector(mission.x, mission.y, 0.2);
  const isMappedBuilding = (buildingData?.buildings || []).some((building) => (
    String(building.osmId) === String(entry.osm_id)
  ));
  // Campus and open-ground ways are not solid buildings. Their objective can
  // sit at the mapped place center without being trapped inside a wall.
  if (!isMappedBuilding && entry.footprint?.length) return worldVector(entry.x, entry.y, 0.2);
  if (!entry.footprint?.length) return worldVector(entry.x, entry.y, 0.2);

  const points = entry.footprint || [];
  const bounds = polygonBounds(points);
  if (bounds) {
    // Negative projected y is the south/front side in this world. Starting at
    // the centre minus half a depth used to place the marker inside the ring.
    return worldVector((bounds.minX + bounds.maxX) / 2, bounds.minY - 8, 0.2);
  }
  const category = entry.category || 'civic';
  const depth = category === 'airport' ? 38 : category === 'hospital' ? 24 : 18;
  return worldVector(entry.x, entry.y - depth / 2 - 10, 0.2);
}

function createBeacon(mission, index, position) {
  const group = new THREE.Group();
  group.position.copy(position);
  const color = index === 0 ? 0xf4c76c : 0x77e1e6;
  const beaconMaterial = new THREE.MeshStandardMaterial({
    color,
    emissive: color,
    emissiveIntensity: 1.4,
    transparent: true,
    opacity: 0.24,
    depthWrite: false,
    depthTest: false,
    roughness: 0.2,
    side: THREE.DoubleSide,
  });
  const beacon = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 18, 12, 1, true), beaconMaterial);
  beacon.position.y = 9;
  beacon.renderOrder = 10;
  beacon.raycast = () => {};
  group.add(beacon);

  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(4, 0.22, 8, 32),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.82, depthTest: false }),
  );
  ring.rotation.x = Math.PI / 2;
  ring.position.y = 0.25;
  ring.renderOrder = 9;
  group.add(ring);

  const light = new THREE.PointLight(color, 1.5, 90);
  light.position.y = 5;
  group.add(light);
  const label = makeTextSprite(mission.title);
  label.position.y = 16;
  label.scale.set(17, 4.25, 1);
  label.material.depthTest = false;
  label.renderOrder = 11;
  group.add(label);
  return { group, beacon, ring, light, label };
}

export function createWorld(scene, data, missions) {
  createGround(scene);
  const city = createCityLayers(scene, data, { focus: missions[0] });
  const majorRoads = createRoads(scene, data.roads);
  createWater(scene, data.water);
  createCityVegetation(scene, data, city);
  const collision = createCollisionSystem(city.colliders);

  const player = createHumanoid({ shirt: 0xd29a52, pants: 0x263b4a, backpack: true, scale: 1.05 });
  player.position.set(0, 0, 0);
  player.rotation.y = Math.PI;
  scene.add(player);

  const playerVehicle = createPlayerVehicle();
  playerVehicle.position.set(0, 0.25, 0);
  scene.add(playerVehicle);

  const missionMarkers = missions.map((mission, index) => {
    const position = beaconPosition(mission, data.landmarks, data.buildings);
    const marker = createBeacon(mission, index, position);
    scene.add(marker.group);
    return { ...mission, position, targetPosition: worldVector(mission.x, mission.y), marker };
  });

  const routes = (data.roads.roads || [])
    .filter((road) => road.rank <= 2 && road.points?.length > 3)
    .slice(0, 12)
    .map((road) => makeRoute(road.points));
  const fallbackRoute = makeRoute([
    [-500, 0], [-250, 150], [0, 200], [250, 150], [500, 0], [250, -150], [0, -200], [-250, -150], [-500, 0],
  ]);
  const carColors = [0xb64f45, 0x4f7f9b, 0xd0a24c, 0x6b8f68, 0x8c6f9e, 0xc47b4a];
  const cars = Array.from({ length: 8 }, (_, index) => {
    const route = routes[index % Math.max(1, routes.length)] || fallbackRoute;
    const group = createCar(carColors[index % carColors.length]);
    scene.add(group);
    return { group, route, distance: index * 43, speed: 8 + (index % 3) * 2 };
  });

  const npcs = Array.from({ length: 14 }, (_, index) => {
    const mission = missionMarkers[index % missionMarkers.length];
    const center = mission.position.clone().add(new THREE.Vector3((index % 3 - 1) * 18, 0, (index % 2 ? 1 : -1) * 18));
    const group = createHumanoid({
      shirt: [0x6d8fa3, 0xa36f62, 0x7c9b68, 0x9b7fa5][index % 4],
      pants: index % 2 ? 0x303b46 : 0x4a4038,
      backpack: index % 3 === 0,
      scale: 0.82 + (index % 3) * 0.06,
    });
    scene.add(group);
    return {
      group,
      center,
      radius: 8 + (index % 4) * 4,
      phase: index * 0.7,
      speed: 0.18 + (index % 4) * 0.035,
    };
  });

  const riverRoute = data.water.river?.points?.length > 5
    ? makeRoute(data.water.river.points.filter((_, index) => index % 5 === 0))
    : fallbackRoute;
  const boats = Array.from({ length: 3 }, (_, index) => {
    const group = createBoat(index % 2 ? 0x52716a : 0x80563c);
    scene.add(group);
    return { group, route: riverRoute, distance: index * 170, speed: 2.2 + index * 0.4 };
  });

  const placePlayerVehicleNear = (position, yaw = 0) => {
    const forward = new THREE.Vector3(Math.sin(yaw), 0, Math.cos(yaw));
    const right = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
    const offsets = [
      right.clone().multiplyScalar(3.4),
      right.clone().multiplyScalar(-3.4),
      forward.clone().multiplyScalar(5.5),
      forward.clone().multiplyScalar(-5.5),
      right.clone().multiplyScalar(4.5).add(forward.clone().multiplyScalar(3)),
      right.clone().multiplyScalar(-4.5).add(forward.clone().multiplyScalar(3)),
      right.clone().multiplyScalar(6),
      right.clone().multiplyScalar(-6),
    ];
    let fallback = position.clone();
    fallback.y = 0.25;
    for (const offset of offsets) {
      const candidate = position.clone().add(offset);
      candidate.y = 0.25;
      const insideBounds = candidate.x > WORLD_BOUNDS.minX + 20 && candidate.x < WORLD_BOUNDS.maxX - 20
        && -candidate.z > WORLD_BOUNDS.minY + 20 && -candidate.z < WORLD_BOUNDS.maxY - 20;
      if (insideBounds && !collision.blocked(candidate.x, candidate.z, 1.15)) {
        fallback = candidate;
        break;
      }
    }
    playerVehicle.position.copy(fallback);
    playerVehicle.rotation.y = yaw;
    return playerVehicle.position;
  };

  const world = {
    player,
    playerVehicle,
    missionMarkers,
    cars,
    npcs,
    boats,
    majorRoads,
    city,
    colliders: city.colliders,
    buildingMeshes: city.buildingMeshes,
    cameraObstacles: city.cameraObstacles,
    lowBuildingMesh: city.lowBuildingMesh,
    buildingEntries: city.buildingEntries,
    contextGroup: city.contextGroup,
    isPositionBlocked: collision.blocked,
    isVehiclePositionBlocked(x, z) {
      return collision.blocked(x, z, 1.15);
    },
    movePlayer: collision.move,
    moveVehicle(position, delta) {
      return collision.move(position, delta, 1.15);
    },
    placePlayerVehicleNear,
    findSafeSpawn: collision.findSafeSpawn,
    setContextVisible(visible) {
      city.contextGroup.visible = Boolean(visible);
      for (const collider of city.colliders) {
        if (collider.context) collider.active = Boolean(visible);
      }
    },
    getCameraObstacles() {
      return city.cameraObstacles.filter((mesh) => mesh.visible && (!mesh.userData.context || city.contextGroup?.visible));
    },
    getPickableBuildings() {
      const meshes = city.buildingMeshes.filter((mesh) => mesh.visible && (!mesh.userData.context || city.contextGroup?.visible));
      if (city.lowBuildingMesh?.visible) {
        meshes.push(...(city.lowBuildingMesh.userData.meshes || []).filter((mesh) => mesh.visible));
      }
      return meshes;
    },
    setDetailVisible(visible) {
      for (const mesh of city.buildingMeshes) {
        if (mesh.userData.detail) mesh.visible = Boolean(visible);
      }
    },
    getBuildingInfo(object, faceIndex) {
      if (object?.userData?.isBuildingLod && Number.isInteger(faceIndex)) {
        const id = object.userData.buildingIds?.[faceIndex];
        return city.buildingEntries[id] || null;
      }
      return object?.userData?.building || object?.parent?.userData?.building || null;
    },
    setMissionStates(activeId, completed) {
      for (const item of missionMarkers) {
        const isComplete = completed.has(item.id);
        const isActive = item.id === activeId;
        item.marker.group.visible = !isComplete;
        const color = isActive ? 0xf4c76c : 0x77e1e6;
        item.marker.beacon.material.color.set(color);
        item.marker.beacon.material.emissive.set(color);
        item.marker.ring.material.color.set(color);
        item.marker.light.color.set(color);
        item.marker.light.intensity = isActive ? 2.2 : 0.6;
      }
    },
    update(dt, elapsed) {
      city.updateBuildingLod(player.position);
      for (const npc of npcs) {
        const angle = npc.phase + elapsed * npc.speed;
        const x = npc.center.x + Math.cos(angle) * npc.radius;
        const z = npc.center.z + Math.sin(angle) * npc.radius;
        npc.group.position.set(x, 0, z);
        npc.group.rotation.y = Math.atan2(-Math.sin(angle), Math.cos(angle));
        const limbs = npc.group.userData.limbs;
        if (limbs) {
          const swing = Math.sin(elapsed * 7 + npc.phase) * 0.35;
          limbs.leftLeg.rotation.x = swing;
          limbs.rightLeg.rotation.x = -swing;
          limbs.leftArm.rotation.x = -swing * 0.7;
          limbs.rightArm.rotation.x = swing * 0.7;
        }
      }

      for (const car of cars) {
        car.distance = (car.distance + car.speed * dt) % car.route.total;
        const sample = sampleRoute(car.route, car.distance);
        if (!sample) continue;
        car.group.position.copy(sample.position);
        car.group.position.y = 0.25;
        car.group.rotation.y = Math.atan2(sample.direction.x, sample.direction.z);
        for (const wheel of car.group.userData.wheels || []) wheel.rotation.x += dt * car.speed;
      }

      for (const boat of boats) {
        boat.distance = (boat.distance + boat.speed * dt) % boat.route.total;
        const sample = sampleRoute(boat.route, boat.distance);
        if (!sample) continue;
        boat.group.position.copy(sample.position);
        boat.group.position.y = 0.2;
        boat.group.rotation.y = Math.atan2(sample.direction.x, sample.direction.z);
      }

      for (const item of missionMarkers) {
        if (!item.marker.group.visible) continue;
        item.marker.beacon.scale.y = 1 + Math.sin(elapsed * 3 + item.x) * 0.08;
        item.marker.ring.rotation.z += dt * 0.45;
      }
    },
  };

  world.setMissionStates(missions[0]?.id, new Set());
  return world;
}

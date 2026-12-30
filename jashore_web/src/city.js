import * as THREE from 'three';
import { createOsmBuilding } from './osmBuildings.js';
import { createLowPolyBuildings } from './buildingMesh.js';
import { box, createTree, makeTextSprite, material } from './models.js';
import {
  boundsOverlap,
  cleanPolygon,
  clamp,
  createSpatialIndex,
  footprintContains,
  polygonBounds,
  polygonCentroid,
  pointInPolygon,
  rectanglePoints,
  worldVector,
} from './geo.js';

const AREA_COLORS = {
  park: 0x6f9b58,
  garden: 0x7da665,
  education: 0x9aa77b,
  worship: 0xb5a37b,
  airport: 0x77877b,
  sports: 0x7fa36a,
  hospital: 0xa79d88,
  market: 0xa89a7d,
  transport: 0x8d9691,
  civic: 0xa79f83,
  attraction: 0x9b8f78,
  landuse: 0x89966f,
  area: 0x89966f,
};

const idOf = (entry) => String(entry.osmId ?? entry.osm_id ?? entry.id ?? '');
const colliderKey = (entry) => String(entry.id || idOf(entry));
const pointsOf = (entry) => cleanPolygon(entry.footprint || entry.points);
const centerOf = (entry) => {
  const points = pointsOf(entry);
  if (points) return polygonCentroid(points);
  return { x: Number(entry.x) || 0, y: Number(entry.y) || 0 };
};

function areaMesh(points, category, holes = [], y = 0.025) {
  const shape = new THREE.Shape();
  points.forEach(([x, yCoord], index) => {
    if (index === 0) shape.moveTo(x, yCoord);
    else shape.lineTo(x, yCoord);
  });
  shape.closePath();
  for (const hole of holes || []) {
    if (!hole?.length) continue;
    const path = new THREE.Path();
    hole.forEach(([x, yCoord], index) => {
      if (index === 0) path.moveTo(x, yCoord);
      else path.lineTo(x, yCoord);
    });
    path.closePath();
    shape.holes.push(path);
  }
  const geometry = new THREE.ShapeGeometry(shape);
  geometry.rotateX(-Math.PI / 2);
  const mesh = new THREE.Mesh(
    geometry,
    material(AREA_COLORS[category] || AREA_COLORS.area, {
      transparent: true,
      opacity: 0.52,
      roughness: 1,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -1,
    }),
  );
  mesh.position.y = y;
  mesh.receiveShadow = true;
  return mesh;
}

function areaOutline(points, category) {
  const geometry = new THREE.BufferGeometry().setFromPoints(
    points.map(([x, y]) => new THREE.Vector3(x, 0.09, -y)),
  );
  return new THREE.LineLoop(
    geometry,
    new THREE.LineBasicMaterial({
      color: category === 'park' ? 0x9bc47b : 0xc0b58e,
      transparent: true,
      opacity: 0.48,
    }),
  );
}

function addArea(group, entry, features, ids, { label = false } = {}) {
  const points = pointsOf(entry);
  const id = idOf(entry);
  if (!points || (id && ids.has(id))) return null;
  if (id) ids.add(id);
  const category = entry.category || entry.tags?.leisure || entry.tags?.amenity || 'area';
  const mesh = areaMesh(points, category, entry.holes || []);
  mesh.userData.area = {
    id: entry.id || id,
    osmId: entry.osmId ?? entry.osm_id,
    name: entry.name || 'Mapped area',
    category,
    source: entry.source || 'OpenStreetMap contributors, ODbL 1.0',
    geometryStatus: entry.geometryStatus || 'mapped OSM way',
  };
  group.add(mesh, areaOutline(points, category));
  const feature = { ...entry, points, category, mesh };
  features.push(feature);
  if (label) {
    const center = polygonCentroid(points);
    const sprite = makeTextSprite(entry.hero_title || entry.name || 'Mapped area');
    sprite.position.set(center.x, 5.5, -center.y);
    sprite.scale.set(25, 6.25, 1);
    group.add(sprite);
  }
  return feature;
}

function registerBuilding(group, entry, city, { illustrative = false, active = true, context = false, registerCollider = true } = {}) {
  const building = group.userData.building;
  if (!building) return;
  const points = cleanPolygon(building.footprint);
  const key = colliderKey(building);
  if (registerCollider && points && !city.colliderIds.has(key)) {
    city.colliders.push({
      id: key,
      points,
      bounds: polygonBounds(points),
      height: building.height,
      active,
      context,
      source: building.source,
    });
    city.colliderIds.add(key);
  }
  let cameraSurfaceRegistered = false;
  group.traverse((object) => {
    if (!object.isMesh) return;
    object.userData.building = building;
    object.userData.context = context;
    if (!city.buildingMeshes.includes(object)) city.buildingMeshes.push(object);
    // Windows, parapets and other small details are pickable, but raycasting
    // all of them for the third-person camera every frame is needlessly costly.
    // The first mesh is the primary extrusion/base for each registered group.
    if (!cameraSurfaceRegistered) {
      if (!city.cameraObstacles.includes(object)) city.cameraObstacles.push(object);
      cameraSurfaceRegistered = true;
    }
  });
}

function createPark(entry, index) {
  const group = new THREE.Group();
  const center = centerOf(entry);
  group.position.copy(worldVector(center.x, center.y));
  for (let treeIndex = 0; treeIndex < 4; treeIndex += 1) {
    const tree = createTree({ scale: 0.72 + treeIndex * 0.08 });
    tree.position.set((treeIndex - 1.5) * 7, 0, (treeIndex % 2 ? 1 : -1) * 6);
    group.add(tree);
  }
  const label = makeTextSprite(entry.hero_title || entry.name || 'Park');
  label.position.y = 10;
  label.scale.set(25, 6.25, 1);
  group.add(label);
  group.userData.park = { id: entry.id, name: entry.name, index };
  return group;
}

function createPoiMarker(entry, index) {
  const group = new THREE.Group();
  const center = centerOf(entry);
  group.position.copy(worldVector(center.x, center.y));
  const post = new THREE.Mesh(
    new THREE.CylinderGeometry(0.12, 0.18, 3.2, 6),
    material(0x53666a, { metalness: 0.35 }),
  );
  post.position.y = 1.6;
  group.add(post);
  if (entry.name || entry.hero_title) {
    const label = makeTextSprite(entry.hero_title || entry.name);
    label.position.y = 4.2;
    label.scale.set(17, 4.25, 1);
    group.add(label);
  }
  group.userData.poi = {
    id: entry.id, name: entry.name, index,
    osmId: entry.osmId ?? entry.osm_id,
    source: entry.source,
    dataStatus: entry.dataStatus || (entry.footprint ? 'OSM mapped area' : 'OSM point; no mapped building footprint'),
  };
  return group;
}

function isWaterPoint(data, x, y) {
  return (data.water?.waterbodies || []).some((body) => (
    body.points?.length >= 3 && pointInPolygon(x, y, body.points)
  ));
}

function makeWaterTest(data) {
  const bodies = data.water?.waterbodies || [];
  const index = createSpatialIndex(bodies, (body) => polygonBounds(body.points), 300);
  return (x, y) => index.query(x, y).some((body) => (
    body.points?.length >= 3 && pointInPolygon(x, y, body.points)
  ));
}

function createContextBuildings(scene, data, city) {
  const group = new THREE.Group();
  group.name = 'Illustrative_Context_Not_Survey';
  group.visible = false;
  scene.add(group);
  let seed = 0x4a615368;
  const random = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const roads = (data.roads?.roads || []).filter((road) => road.points?.length > 2 && (road.rank ?? 4) <= 3);
  const palette = [0x9c8c7a, 0xb98568, 0x8da5a4, 0xc5b49a];
  let created = 0;
  const waterTest = city.waterTest || ((x, y) => isWaterPoint(data, x, y));
  for (let attempt = 0; attempt < 500 && created < 70 && roads.length; attempt += 1) {
    const road = roads[Math.floor(random() * roads.length)];
    const pointIndex = Math.floor(random() * (road.points.length - 1));
    const a = road.points[pointIndex];
    const b = road.points[pointIndex + 1];
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const length = Math.hypot(dx, dy) || 1;
    const side = random() > 0.5 ? 1 : -1;
    const offset = 16 + random() * 24;
    const x = a[0] + dx * random() + (-dy / length) * offset * side;
    const y = a[1] + dy * random() + (dx / length) * offset * side;
    const width = 8 + random() * 10;
    const depth = 8 + random() * 12;
    const footprint = rectanglePoints(x, y, width, depth);
    const bounds = polygonBounds(footprint);
    const candidates = city.colliderIndex?.queryBounds(bounds) || [];
    const blocked = candidates.some((collider) => collider.active !== false && boundsOverlap(bounds, collider.bounds, 0.05))
      || city.colliders.some((collider) => collider.context && boundsOverlap(bounds, collider.bounds, 0.05));
    if (blocked || waterTest(x, y)) continue;
    const height = 5 + random() * 15;
    const buildingGroup = new THREE.Group();
    buildingGroup.position.copy(worldVector(x, y));
    const base = box(width, height, depth, palette[created % palette.length]);
    base.position.y = height / 2;
    buildingGroup.add(base);
    const roof = box(width + 0.8, 0.7, depth + 0.8, 0x59666a);
    roof.position.y = height + 0.35;
    buildingGroup.add(roof);
    const building = {
      id: `illustrative_context_${created}`,
      name: 'Illustrative context massing',
      category: 'context',
      x,
      y,
      footprint,
      height,
      heightEstimated: true,
      dataStatus: 'Illustrative context · not OSM or survey geometry',
      source: 'Deterministic procedural massing; optional layer',
      illustrativeDetails: true,
      context: true,
    };
    buildingGroup.userData.building = building;
    buildingGroup.traverse((object) => { if (object.isMesh) object.userData.building = building; });
    group.add(buildingGroup);
    registerBuilding(buildingGroup, building, city, { illustrative: true, active: false, context: true });
    created += 1;
  }
  return group;
}

export function createCityLayers(scene, data, { focus = null } = {}) {
  const realBuildings = data.buildings?.buildings || [];
  const city = {
    areaGroup: new THREE.Group(),
    buildingGroup: new THREE.Group(),
    contextGroup: null,
    colliders: [],
    colliderIds: new Set(),
    colliderIndex: null,
    buildingMeshes: [],
    cameraObstacles: [],
    areaFeatures: [],
    buildingEntries: realBuildings,
    buildingMeta: [],
    entryIndex: null,
    detailed: new Map(),
    lowBuildingMesh: null,
    waterTest: null,
    realBuildingCount: realBuildings.length,
    renderedBuildingCount: 0,
  };
  city.areaGroup.name = 'OSM_Mapped_Areas';
  city.buildingGroup.name = 'OSM_Buildings_and_Landmarks';
  scene.add(city.areaGroup, city.buildingGroup);

  const buildingMeta = realBuildings.map((entry, index) => {
    const points = pointsOf(entry);
    const bounds = points ? polygonBounds(points) : null;
    const center = bounds ? polygonCentroid(points) : {
      x: Number(entry.x) || 0,
      y: Number(entry.y) || 0,
    };
    return { entry, index, points, bounds, center };
  });
  city.buildingMeta = buildingMeta;
  city.entryIndex = createSpatialIndex(buildingMeta, (item) => item.bounds, 300);
  const metaById = new Map(buildingMeta.map((item) => [idOf(item.entry), item]));

  // Collision data is independent of the detailed render LOD. Every valid
  // footprint gets one collider, while only a small nearby set gets meshes.
  for (const item of buildingMeta) {
    if (!item.points || !item.bounds) continue;
    const key = colliderKey(item.entry);
    if (city.colliderIds.has(key)) continue;
    city.colliders.push({
      id: key,
      points: item.points,
      bounds: item.bounds,
      height: Number(item.entry.height) || 7,
      active: true,
      context: false,
      source: item.entry.source,
    });
    city.colliderIds.add(key);
  }
  city.colliderIndex = createSpatialIndex(city.colliders, (collider) => collider.bounds, 200);
  city.waterTest = makeWaterTest(data);

  const areaIds = new Set();
  for (const feature of data.areas?.features || []) addArea(city.areaGroup, feature, city.areaFeatures, areaIds);
  const heroes = data.landmarks?.heroes || [];
  const secondary = data.landmarks?.secondary || [];
  const realIds = new Set(realBuildings.map((entry) => idOf(entry)));
  const byOsm = new Map(realBuildings.map((entry) => [idOf(entry), entry]));
  // Some landmark ways are campus/open-ground polygons. Preserve them as areas,
  // not as solid building extrusions.
  for (const entry of [...heroes, ...secondary]) {
    const id = idOf(entry);
    if (!entry.footprint?.length || areaIds.has(id) || realIds.has(id)) continue;
    addArea(city.areaGroup, entry, city.areaFeatures, areaIds, { label: heroes.includes(entry) });
  }

  const removeFrom = (array, object) => {
    const index = array.indexOf(object);
    if (index >= 0) array.splice(index, 1);
  };
  const renderDetailed = (item, label = '', showLabel = false, persistent = false) => {
    if (!item?.points) return null;
    const id = idOf(item.entry);
    const existing = city.detailed.get(id);
    if (existing) {
      existing.persistent ||= persistent;
      return existing.group;
    }
    const group = createOsmBuilding(item.entry, item.index, { label, showLabel });
    if (!group.children.length) return null;
    city.buildingGroup.add(group);
    registerBuilding(group, item.entry, city, { registerCollider: false });
    city.detailed.set(id, { group, item, persistent });
    city.renderedBuildingCount = city.detailed.size;
    return group;
  };
  const removeDetailed = (id) => {
    const record = city.detailed.get(id);
    if (!record || record.persistent) return;
    city.buildingGroup.remove(record.group);
    record.group.traverse((object) => {
      if (!object.isMesh) return;
      removeFrom(city.buildingMeshes, object);
      removeFrom(city.cameraObstacles, object);
    });
    city.detailed.delete(id);
    city.renderedBuildingCount = city.detailed.size;
  };
  const updateDetailed = (focusPoint, radius = 650) => {
    const x = Number(focusPoint?.x) || 0;
    const y = Number(focusPoint?.y) || 0;
    const candidates = city.entryIndex.query(x, y, radius)
      .filter((item) => item.points)
      .sort((a, b) => (
        Math.hypot(a.center.x - x, a.center.y - y)
        - Math.hypot(b.center.x - x, b.center.y - y)
      ));
    const desired = new Set();
    for (const [id, record] of city.detailed) {
      if (record.persistent) desired.add(id);
    }
    let nearbyCount = 0;
    for (const item of candidates) {
      const id = idOf(item.entry);
      if (desired.has(id)) continue;
      if (nearbyCount >= 48) break;
      desired.add(id);
      nearbyCount += 1;
    }
    for (const id of [...city.detailed.keys()]) {
      const record = city.detailed.get(id);
      if (!record.persistent && !desired.has(id)) removeDetailed(id);
    }
    for (const id of desired) {
      if (!city.detailed.has(id)) renderDetailed(metaById.get(id));
    }
    city.renderedBuildingCount = city.detailed.size;
  };
  let lastLodUpdate = 0;
  city.updateBuildingLod = (position, force = false) => {
    const now = Date.now();
    if (!force && now - lastLodUpdate < 700) return;
    lastLodUpdate = now;
    const y = position.z === undefined ? Number(position.y) || 0 : -position.z;
    updateDetailed({ x: position.x, y }, 650);
  };

  heroes.forEach((entry, index) => {
    const id = idOf(entry);
    const real = byOsm.get(id);
    const item = real ? metaById.get(id) : null;
    if (entry.hero_style === 'town_hall' && entry.category === 'civic') {
      // Town Hall Maydan is mapped open ground, not a solid city block.
      addArea(city.areaGroup, entry, city.areaFeatures, areaIds, { label: true });
    } else if (real && entry.category !== 'park' && item) {
      renderDetailed(item, entry.hero_title || entry.name, true, true);
    } else if (entry.hero_style === 'town_hall') {
      addArea(city.areaGroup, entry, city.areaFeatures, areaIds, { label: true });
    } else if (entry.footprint?.length && entry.category === 'park') {
      city.buildingGroup.add(createPark(entry, index));
    } else {
      // No footprint means no building mass. Keep the curated place as a marker
      // (or the already-added mapped area) instead of inventing a structure.
      city.buildingGroup.add(createPoiMarker(entry, index));
    }
  });

  secondary.forEach((entry, index) => {
    const real = byOsm.get(idOf(entry));
    if (!real && !entry.footprint?.length && entry.name && entry.showMarker !== false) {
      city.buildingGroup.add(createPoiMarker(entry, index));
    }
  });

  const initialFocus = focus || heroes.find((entry) => entry.hero_style === 'town_hall') || heroes[0] || { x: 0, y: 0 };
  updateDetailed(initialFocus, 700);

  if (data.buildingsMesh) {
    try {
      const lowMesh = createLowPolyBuildings(data.buildingsMesh, realBuildings);
      if (lowMesh) {
        city.lowBuildingMesh = lowMesh;
        scene.add(lowMesh);
      }
    } catch (error) {
      console.warn('Could not create the all-building LOD mesh; using detailed LOD fallback.', error);
    }
  }

  city.contextGroup = createContextBuildings(scene, data, city);
  city.colliderIndex = createSpatialIndex(city.colliders, (collider) => collider.bounds, 200);
  return city;
}

export function createCityVegetation(scene, data, city) {
  const group = new THREE.Group();
  group.name = 'Mapped_Area_Vegetation_and_Street_Details';
  scene.add(group);
  let seed = 0x7a656368;
  const random = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const waterTest = city.waterTest || ((x, y) => isWaterPoint(data, x, y));
  const blocked = (x, y, radius = 2) => {
    const candidates = city.colliderIndex?.query(x, y, radius) || city.colliders;
    return candidates.some((collider) => (
      collider.active !== false && footprintContains(x, y, collider.points, radius)
    )) || waterTest(x, y);
  };
  let trees = 0;
  for (const area of city.areaFeatures) {
    if (!['park', 'garden', 'sports'].includes(area.category) || trees >= 90) continue;
    const bounds = polygonBounds(area.points);
    const count = clamp(Math.floor((area.areaM2 || 1000) / 500), 2, 7);
    let areaTrees = 0;
    for (let attempt = 0; attempt < count * 8 && areaTrees < count && trees < 90; attempt += 1) {
      const x = bounds.minX + random() * bounds.width;
      const y = bounds.minY + random() * bounds.depth;
      if (!pointInPolygon(x, y, area.points) || blocked(x, y, 3)) continue;
      const tree = createTree({ scale: 0.65 + random() * 0.65 });
      tree.position.copy(worldVector(x, y));
      group.add(tree);
      trees += 1;
      areaTrees += 1;
    }
  }
  // Street furniture follows actual major-road geometry rather than random
  // placement in the middle of blocks.
  const roads = (data.roads?.roads || []).filter((road) => road.rank <= 2 && road.points?.length > 3);
  for (let index = 0; index < roads.length && index < 36; index += 1) {
    const road = roads[index];
    const point = road.points[Math.floor(road.points.length / 2)];
    const next = road.points[Math.min(road.points.length - 1, Math.floor(road.points.length / 2) + 1)];
    const dx = next[0] - point[0];
    const dy = next[1] - point[1];
    const length = Math.hypot(dx, dy) || 1;
    const x = point[0] + (-dy / length) * 10;
    const y = point[1] + (dx / length) * 10;
    if (blocked(x, y, 1.5)) continue;
    const lamp = new THREE.Group();
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.12, 4.2, 6), material(0x34454a, { metalness: 0.5 }));
    pole.position.y = 2.1;
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.2, 8, 6), material(0xffd58a, { emissive: 0xffbd62, emissiveIntensity: 2 }));
    bulb.position.y = 4.25;
    lamp.add(pole, bulb);
    lamp.position.copy(worldVector(x, y));
    group.add(lamp);
  }
  return group;
}

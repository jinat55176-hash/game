import * as THREE from 'three';
import { createOsmBuilding } from './osmBuildings.js';
import { box, createTree, makeTextSprite, material } from './models.js';
import {
  boundsOverlap,
  cleanPolygon,
  clamp,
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
const pointsOf = (entry) => cleanPolygon(entry.footprint || entry.points);
const centerOf = (entry) => {
  const points = pointsOf(entry);
  if (points) return polygonCentroid(points);
  return { x: Number(entry.x) || 0, y: Number(entry.y) || 0 };
};

function areaMesh(points, category, y = 0.025) {
  const shape = new THREE.Shape();
  points.forEach(([x, yCoord], index) => {
    if (index === 0) shape.moveTo(x, yCoord);
    else shape.lineTo(x, yCoord);
  });
  shape.closePath();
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
  const mesh = areaMesh(points, category);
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

function registerBuilding(group, entry, city, { illustrative = false, active = true, context = false } = {}) {
  const building = group.userData.building;
  if (!building) return;
  const points = cleanPolygon(building.footprint);
  if (points) {
    city.colliders.push({
      id: building.id,
      points,
      bounds: polygonBounds(points),
      height: building.height,
      active,
      context,
      source: building.source,
    });
  }
  group.traverse((object) => {
    if (!object.isMesh) return;
    object.userData.building = building;
    object.userData.context = context;
    city.buildingMeshes.push(object);
    city.cameraObstacles.push(object);
  });
}

function createSchematicLandmark(entry, index) {
  const group = new THREE.Group();
  const center = centerOf(entry);
  group.position.copy(worldVector(center.x, center.y));
  const category = entry.category || 'civic';
  const width = category === 'airport' ? 62 : category === 'hospital' ? 32 : category === 'market' ? 26 : 22;
  const depth = category === 'airport' ? 38 : category === 'hospital' ? 24 : category === 'market' ? 18 : 18;
  const height = category === 'airport' ? 4 : category === 'hospital' ? 15 : category === 'market' ? 6 : 8 + (index % 3) * 2;
  const palette = [0xb98568, 0x8da5a4, 0xc5b49a, 0x9c8c7a];
  const base = box(width, height, depth, palette[index % palette.length]);
  base.position.y = height / 2;
  group.add(base);
  const roof = box(width + 1, 0.8, depth + 1, 0x5c6261);
  roof.position.y = height + 0.4;
  group.add(roof);
  const windowMaterial = material(0x9ed5dc, { emissive: 0x4c8792, emissiveIntensity: 0.25, roughness: 0.3 });
  for (const x of [-width * 0.25, width * 0.25]) {
    const windowMesh = new THREE.Mesh(new THREE.BoxGeometry(2, 1.5, 0.15), windowMaterial);
    windowMesh.position.set(x, height * 0.58, depth / 2 + 0.09);
    windowMesh.userData.detail = true;
    group.add(windowMesh);
  }
  const title = entry.hero_title || entry.name || 'Landmark';
  const label = makeTextSprite(`${title} · schematic`);
  label.position.set(0, height + 7, 0);
  label.scale.set(30, 7.5, 1);
  group.add(label);
  const footprint = rectanglePoints(center.x, center.y, width, depth);
  const building = {
    id: entry.id || `schematic_${index}`,
    osmId: entry.osm_id,
    name: title,
    nameBn: entry.name_bn || '',
    category,
    x: center.x,
    y: center.y,
    footprint,
    height,
    heightEstimated: true,
    dataStatus: 'Illustrative schematic · no mapped building footprint',
    source: 'Procedural placeholder; not survey data',
    illustrativeDetails: true,
  };
  group.userData.building = building;
  group.traverse((object) => { if (object.isMesh) object.userData.building = building; });
  return group;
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
  group.userData.poi = { id: entry.id, name: entry.name, index };
  return group;
}

function isWaterPoint(data, x, y) {
  return (data.water?.waterbodies || []).some((body) => (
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
    const blocked = city.colliders.some((collider) => collider.active !== false && boundsOverlap(bounds, collider.bounds, 0.05));
    if (blocked || isWaterPoint(data, x, y)) continue;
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

export function createCityLayers(scene, data) {
  const city = {
    areaGroup: new THREE.Group(),
    buildingGroup: new THREE.Group(),
    contextGroup: null,
    colliders: [],
    buildingMeshes: [],
    cameraObstacles: [],
    areaFeatures: [],
    realBuildingCount: data.buildings?.buildings?.length || 0,
    renderedBuildingCount: 0,
  };
  city.areaGroup.name = 'OSM_Mapped_Areas';
  city.buildingGroup.name = 'OSM_Buildings_and_Landmarks';
  scene.add(city.areaGroup, city.buildingGroup);
  const areaIds = new Set();

  for (const feature of data.areas?.features || []) addArea(city.areaGroup, feature, city.areaFeatures, areaIds);
  const heroes = data.landmarks?.heroes || [];
  const secondary = data.landmarks?.secondary || [];
  // Some landmark ways are campus/open-ground polygons. Preserve them as areas,
  // not as solid building extrusions.
  for (const entry of [...heroes, ...secondary]) {
    const id = idOf(entry);
    if (!entry.footprint?.length || areaIds.has(id)) continue;
    const realBuilding = (data.buildings?.buildings || []).some((building) => idOf(building) === id);
    if (!realBuilding) addArea(city.areaGroup, entry, city.areaFeatures, areaIds, { label: heroes.includes(entry) });
  }

  const realBuildings = data.buildings?.buildings || [];
  const byOsm = new Map(realBuildings.map((entry) => [idOf(entry), entry]));
  const rendered = new Set();
  const renderedFootprints = [];
  const renderReal = (entry, index, label = '', showLabel = false) => {
    if (!entry || rendered.has(idOf(entry))) return false;
    const points = pointsOf(entry);
    if (!points) return false;
    const bounds = polygonBounds(points);
    if (renderedFootprints.some((other) => boundsOverlap(bounds, other, 0.82))) return false;
    const group = createOsmBuilding(entry, index, { label, showLabel });
    if (!group.children.length) return false;
    city.buildingGroup.add(group);
    registerBuilding(group, entry, city);
    rendered.add(idOf(entry));
    renderedFootprints.push(bounds);
    city.renderedBuildingCount += 1;
    return true;
  };

  heroes.forEach((entry, index) => {
    const real = byOsm.get(idOf(entry));
    if (real && entry.category !== 'park') {
      renderReal(real, index, entry.hero_title || entry.name, true);
    } else if (entry.hero_style === 'town_hall') {
      // Town Hall Maydan is mapped open ground in this extract. Do not fill its
      // polygon with a solid city block.
      addArea(city.areaGroup, entry, city.areaFeatures, areaIds, { label: true });
    } else if (entry.footprint?.length) {
      // The area was already added above; a sign identifies the named place
      // without pretending the campus boundary is a building.
      if (entry.category === 'park') city.buildingGroup.add(createPark(entry, index));
      else city.buildingGroup.add(createPoiMarker(entry, index));
    } else if (entry.category === 'park') {
      city.buildingGroup.add(createPark(entry, index));
    } else {
      const schematic = createSchematicLandmark(entry, index);
      city.buildingGroup.add(schematic);
      registerBuilding(schematic, entry, city, { illustrative: true });
    }
  });

  secondary.forEach((entry, index) => {
    const real = byOsm.get(idOf(entry));
    if (real) renderReal(real, index + heroes.length, entry.name, false);
    else if (!entry.footprint?.length && entry.name) city.buildingGroup.add(createPoiMarker(entry, index));
  });

  // Include every non-duplicate building-tagged record in the supplied extract.
  realBuildings.forEach((entry, index) => renderReal(entry, index + heroes.length + secondary.length));
  city.contextGroup = createContextBuildings(scene, data, city);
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
  const blocked = (x, y, radius = 2) => city.colliders.some((collider) => (
    collider.active !== false && footprintContains(x, y, collider.points, radius)
  )) || isWaterPoint(data, x, y);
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

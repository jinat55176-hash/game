import * as THREE from 'three';
import { cleanPolygon, polygonCentroid, polygonBounds, pointInPolygon } from './geo.js';
import { makeTextSprite, material } from './models.js';

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const WALL_COLORS = [0xc5b49a, 0xb98568, 0x8da5a4, 0xd0c2a5, 0x9c8c7a, 0x7f9b9b];
const ROOF_COLORS = [0x6e5142, 0x596b70, 0x7b6654, 0x4f5e63];
const UNIT_BOX = new THREE.BoxGeometry(1, 1, 1);

function footprintShape(points, holes = []) {
  const shape = new THREE.Shape();
  points.forEach(([x, y], index) => {
    if (index === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  });
  shape.closePath();
  for (const hole of holes) {
    if (!hole?.length) continue;
    const path = new THREE.Path();
    hole.forEach(([x, y], index) => {
      if (index === 0) path.moveTo(x, y);
      else path.lineTo(x, y);
    });
    path.closePath();
    shape.holes.push(path);
  }
  return shape;
}

function edgeFrames(points) {
  // Work in the same x/z plane as the rendered mesh. The sign is computed once
  // for the complete ring, rather than while individual edges are visited.
  let signedArea = 0;
  for (let index = 0; index < points.length; index += 1) {
    const [x1, y1] = points[index];
    const [x2, y2] = points[(index + 1) % points.length];
    signedArea += x1 * -y2 - x2 * -y1;
  }
  const frames = [];
  for (let index = 0; index < points.length; index += 1) {
    const [x1, y1] = points[index];
    const [x2, y2] = points[(index + 1) % points.length];
    const z1 = -y1;
    const z2 = -y2;
    const dx = x2 - x1;
    const dz = z2 - z1;
    const length = Math.hypot(dx, dz);
    if (length < 0.1) continue;
    const tangentX = dx / length;
    const tangentZ = dz / length;
    frames.push({
      x: (x1 + x2) / 2,
      z: (z1 + z2) / 2,
      dx: tangentX,
      dz: tangentZ,
      length,
      outwardX: signedArea >= 0 ? tangentZ : -tangentZ,
      outwardZ: signedArea >= 0 ? -tangentX : tangentX,
    });
  }
  return frames;
}

function detailBox(parent, materialRef, position, scale, rotationY = 0) {
  const mesh = new THREE.Mesh(UNIT_BOX, materialRef);
  mesh.position.copy(position);
  mesh.scale.set(scale.x, scale.y, scale.z);
  mesh.rotation.y = rotationY;
  mesh.userData.detail = true;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  parent.add(mesh);
  return mesh;
}

function addFacadeDetails(group, entry, points, height, index) {
  const edges = edgeFrames(points).filter((edge) => edge.length > 7);
  const longest = [...edges].sort((a, b) => b.length - a.length).slice(0, 4);
  const windowMaterial = material(index % 3 === 0 ? 0x8fc5d2 : 0xa9d8dc, {
    emissive: 0x4c8792,
    emissiveIntensity: 0.24,
    roughness: 0.24,
    metalness: 0.12,
  });
  const frameMaterial = material(0x4c5150, { roughness: 0.72 });
  const doorMaterial = material(0x3e332d, { roughness: 0.82 });
  const floors = clamp(Math.floor((height - 1.5) / 3), 1, 7);

  longest.forEach((edge, edgeIndex) => {
    const count = clamp(Math.floor(edge.length / 7), 1, 9);
    const rotation = -Math.atan2(edge.dz, edge.dx);
    for (let floor = 0; floor < floors; floor += 1) {
      const y = 1.85 + floor * 3;
      if (y + 0.8 > height - 0.35) continue;
      for (let windowIndex = 0; windowIndex < count; windowIndex += 1) {
        const t = (windowIndex + 0.5) / count - 0.5;
        const alongX = edge.dx * edge.length * t;
        const alongZ = edge.dz * edge.length * t;
        const x = edge.x + alongX + edge.outwardX * 0.13;
        const z = edge.z + alongZ + edge.outwardZ * 0.13;
        const width = Math.min(2.15, (edge.length / count) * 0.48);
        // A dark frame and a smaller glass pane read as a window at street level.
        detailBox(group, frameMaterial, new THREE.Vector3(x, y, z), { x: width + 0.18, y: 1.52, z: 0.12 }, rotation);
        detailBox(group, windowMaterial, new THREE.Vector3(
          x + edge.outwardX * 0.07,
          y,
          z + edge.outwardZ * 0.07,
        ), { x: width, y: 1.28, z: 0.15 }, rotation);
      }
    }

    if (edgeIndex === 0 && edge.length > 12) {
      const doorX = edge.x + edge.outwardX * 0.16;
      const doorZ = edge.z + edge.outwardZ * 0.16;
      detailBox(group, doorMaterial, new THREE.Vector3(doorX, 1.45, doorZ), { x: 2.1, y: 2.9, z: 0.2 }, rotation);
      detailBox(group, frameMaterial, new THREE.Vector3(
        doorX + edge.outwardX * 0.12,
        3.05,
        doorZ + edge.outwardZ * 0.12,
      ), { x: 2.8, y: 0.18, z: 0.65 }, rotation);
    }
  });

  // These are visual details, not surveyed rooftop equipment. Keep them subtle
  // and identify them as illustrative in the object metadata.
  const centroid = polygonCentroid(points);
  const bounds = polygonBounds(points);
  const hasCenter = pointInPolygon(centroid.x, centroid.y, points);
  const roofX = hasCenter ? centroid.x : (bounds.minX + bounds.maxX) / 2;
  const roofY = hasCenter ? centroid.y : (bounds.minY + bounds.maxY) / 2;
  const detailSeed = Number(entry.osmId ?? entry.osm_id) || index;
  if (height >= 8 && detailSeed % 3 === 0) {
    const tank = new THREE.Mesh(
      new THREE.CylinderGeometry(0.65, 0.65, 1.25, 12),
      material(index % 2 ? 0xd7d4c8 : 0x87969a, { roughness: 0.65 }),
    );
    tank.position.set(roofX, height + 0.65, -roofY);
    tank.userData.detail = true;
    tank.castShadow = true;
    group.add(tank);
  } else if (height >= 8) {
    detailBox(group, frameMaterial, new THREE.Vector3(roofX, height + 0.45, -roofY), { x: 2.2, y: 0.9, z: 1.5 });
  }
}

export function createOsmBuilding(entry, index, { label = '', showLabel = false } = {}) {
  const points = cleanPolygon(entry.footprint || entry.points);
  if (!points) return new THREE.Group();
  const holes = (entry.holes || []).map((hole) => cleanPolygon(hole)).filter(Boolean);
  const height = clamp(Number(entry.height) || 7, 3, 200);
  const group = new THREE.Group();
  const osmId = entry.osmId ?? entry.osm_id ?? entry.id ?? index;
  group.name = `OSM_Building_${osmId}`;

  const geometry = new THREE.ExtrudeGeometry(footprintShape(points, holes), {
    depth: height,
    steps: 1,
    bevelEnabled: false,
    curveSegments: 1,
  });
  geometry.rotateX(-Math.PI / 2);
  geometry.computeVertexNormals();
  const wall = material(WALL_COLORS[index % WALL_COLORS.length], {
    roughness: 0.88, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
  });
  const roof = material(ROOF_COLORS[index % ROOF_COLORS.length], {
    roughness: 0.92, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
  });
  // ExtrudeGeometry uses material 0 for the cap and material 1 for the walls.
  const mesh = new THREE.Mesh(geometry, [roof, wall]);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.renderOrder = 1;
  group.add(mesh);

  const outlinePoints = points.map(([x, y]) => new THREE.Vector3(x, height + 0.08, -y));
  const outline = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(outlinePoints),
    new THREE.LineBasicMaterial({ color: 0xe0c58e, transparent: true, opacity: 0.65 }),
  );
  group.add(outline);

  const parapetMaterial = material(ROOF_COLORS[(index + 1) % ROOF_COLORS.length], { roughness: 0.9 });
  edgeFrames(points).forEach((edge) => {
    if (edge.length < 3) return;
    detailBox(
      group,
      parapetMaterial,
      new THREE.Vector3(edge.x, height + 0.22, edge.z),
      { x: edge.length, y: 0.44, z: 0.28 },
      -Math.atan2(edge.dz, edge.dx),
    );
  });

  addFacadeDetails(group, entry, points, height, index);

  const centroid = polygonCentroid(points);
  if (showLabel) {
    const sprite = makeTextSprite(label || entry.name || 'Building');
    sprite.position.set(centroid.x, height + 7, -centroid.y);
    sprite.scale.set(28, 7, 1);
    group.add(sprite);
  }

  const building = {
    id: entry.id || `osm_way_${osmId}`,
    osmId,
    name: entry.name || 'Unnamed building',
    nameBn: entry.nameBn || entry.name_bn || '',
    category: entry.category || entry.buildingType || 'building',
    x: centroid.x,
    y: centroid.y,
    footprint: points,
    holes,
    height,
    heightEstimated: Boolean(entry.heightEstimated),
    heightSource: entry.heightSource || '',
    dataStatus: entry.heightSource || (entry.heightEstimated ? 'OSM footprint · estimated height' : 'OSM footprint'),
    source: entry.source || 'OpenStreetMap contributors, ODbL 1.0',
    illustrativeDetails: true,
  };
  group.userData.building = building;
  mesh.userData.building = building;
  group.traverse((object) => {
    if (object.isMesh) object.userData.building = building;
  });
  return group;
}

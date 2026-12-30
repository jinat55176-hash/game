import * as THREE from 'three';

const HEADER_SIZE = 20; // magic, version, vertex count, index count, building count
const CHUNK_SIZE_METRES = 750;

/**
 * Read the compact JBM1 mesh produced by prepare_geopackage.py.
 * The binary layout is little-endian:
 *   header, float32 positions, uint8 RGB colors, uint32 indices, uint32 face IDs.
 *
 * The returned group contains spatial chunks. All chunks share the original
 * position/color/normal attributes; only their index arrays and conservative
 * bounds differ. This keeps memory bounded while allowing frustum culling.
 */
export function createLowPolyBuildings(buffer, entries) {
  if (!buffer) return null;
  const view = new DataView(buffer);
  if (buffer.byteLength < HEADER_SIZE) throw new Error('Building mesh header is truncated.');
  const magic = String.fromCharCode(view.getUint8(0), view.getUint8(1), view.getUint8(2), view.getUint8(3));
  if (magic !== 'JBM1') throw new Error('Unsupported building mesh format.');
  const version = view.getUint32(4, true);
  const vertexCount = view.getUint32(8, true);
  const indexCount = view.getUint32(12, true);
  const buildingCount = view.getUint32(16, true);
  if (version !== 1 || indexCount % 3 !== 0) throw new Error('Invalid building mesh header.');
  const positionBytes = vertexCount * 3 * 4;
  const colorBytes = vertexCount * 3;
  const indexBytes = indexCount * 4;
  const faceCount = indexCount / 3;
  const idBytes = faceCount * 4;
  const expectedBytes = HEADER_SIZE + positionBytes + colorBytes + indexBytes + idBytes;
  if (expectedBytes !== buffer.byteLength) {
    throw new Error(`Building mesh size mismatch: expected ${expectedBytes}, received ${buffer.byteLength}.`);
  }

  // Positions start at an aligned offset. Indices and IDs are read through a
  // DataView because the RGB byte array can make their offsets unaligned.
  const positions = new Float32Array(buffer, HEADER_SIZE, vertexCount * 3);
  const colors = new Uint8Array(buffer, HEADER_SIZE + positionBytes, colorBytes);
  const indices = new Uint32Array(indexCount);
  const indexOffset = HEADER_SIZE + positionBytes + colorBytes;
  for (let index = 0; index < indexCount; index += 1) {
    indices[index] = view.getUint32(indexOffset + index * 4, true);
  }
  const buildingIds = new Uint32Array(faceCount);
  const idOffset = indexOffset + indexBytes;
  for (let face = 0; face < faceCount; face += 1) {
    const id = view.getUint32(idOffset + face * 4, true);
    if (id >= entries.length) throw new Error(`Building mesh references missing entry ${id}.`);
    buildingIds[face] = id;
  }

  // Compute normals once for the complete source mesh. Chunk geometries share
  // this attribute, avoiding one normal buffer per chunk.
  const sourceGeometry = new THREE.BufferGeometry();
  const positionAttribute = new THREE.BufferAttribute(positions, 3);
  const colorAttribute = new THREE.BufferAttribute(colors, 3, true);
  sourceGeometry.setAttribute('position', positionAttribute);
  sourceGeometry.setAttribute('color', colorAttribute);
  sourceGeometry.setIndex(new THREE.Uint32BufferAttribute(indices, 1));
  sourceGeometry.computeVertexNormals();
  const normalAttribute = sourceGeometry.getAttribute('normal');

  const chunkMap = new Map();
  const chunks = [];
  const faceChunks = new Uint32Array(faceCount);
  const chunkKeyForFace = (face) => {
    const entry = entries[buildingIds[face]];
    let x = Number(entry?.x);
    let y = Number(entry?.y);
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      const vertex = indices[face * 3];
      x = positions[vertex * 3];
      y = -positions[vertex * 3 + 2];
    }
    return `${Math.floor(x / CHUNK_SIZE_METRES)},${Math.floor(y / CHUNK_SIZE_METRES)}`;
  };
  for (let face = 0; face < faceCount; face += 1) {
    const key = chunkKeyForFace(face);
    let chunkIndex = chunkMap.get(key);
    if (chunkIndex === undefined) {
      chunkIndex = chunks.length;
      chunkMap.set(key, chunkIndex);
      chunks.push({ key, indices: [], buildingIds: [], min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] });
    }
    faceChunks[face] = chunkIndex;
  }

  // Keep original vertex indices in each chunk. The shared attributes remain
  // valid, and custom bounds are computed only from vertices used by the chunk.
  for (let face = 0; face < faceCount; face += 1) {
    const chunk = chunks[faceChunks[face]];
    const id = buildingIds[face];
    chunk.buildingIds.push(id);
    for (let corner = 0; corner < 3; corner += 1) {
      const vertex = indices[face * 3 + corner];
      chunk.indices.push(vertex);
      const x = positions[vertex * 3];
      const y = positions[vertex * 3 + 1];
      const z = positions[vertex * 3 + 2];
      chunk.min[0] = Math.min(chunk.min[0], x);
      chunk.min[1] = Math.min(chunk.min[1], y);
      chunk.min[2] = Math.min(chunk.min[2], z);
      chunk.max[0] = Math.max(chunk.max[0], x);
      chunk.max[1] = Math.max(chunk.max[1], y);
      chunk.max[2] = Math.max(chunk.max[2], z);
    }
  }

  const material = new THREE.MeshLambertMaterial({
    vertexColors: true,
    side: THREE.DoubleSide,
    polygonOffset: true,
    polygonOffsetFactor: 1,
    polygonOffsetUnits: 1,
  });
  const meshes = chunks.map((chunk) => {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', positionAttribute);
    geometry.setAttribute('color', colorAttribute);
    geometry.setAttribute('normal', normalAttribute);
    geometry.setIndex(new THREE.Uint32BufferAttribute(chunk.indices, 1));
    const center = new THREE.Vector3(
      (chunk.min[0] + chunk.max[0]) / 2,
      (chunk.min[1] + chunk.max[1]) / 2,
      (chunk.min[2] + chunk.max[2]) / 2,
    );
    const radius = Math.hypot(
      chunk.max[0] - chunk.min[0],
      chunk.max[1] - chunk.min[1],
      chunk.max[2] - chunk.min[2],
    ) / 2;
    geometry.boundingSphere = new THREE.Sphere(center, Math.max(radius, 0.01));
    geometry.boundingBox = new THREE.Box3(
      new THREE.Vector3(...chunk.min), new THREE.Vector3(...chunk.max),
    );
    const mesh = new THREE.Mesh(geometry, material);
    mesh.name = `OSM_Buildings_LOD_${chunk.key}`;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
    mesh.frustumCulled = true;
    mesh.userData.isBuildingLod = true;
    mesh.userData.buildingIds = new Uint32Array(chunk.buildingIds);
    mesh.userData.buildingCount = chunk.buildingIds.length;
    mesh.userData.chunkKey = chunk.key;
    return mesh;
  });
  sourceGeometry.dispose();

  const group = new THREE.Group();
  group.name = 'OSM_All_Buildings_LOD';
  group.userData.isBuildingLod = true;
  group.userData.buildingCount = buildingCount;
  group.userData.meshes = meshes;
  meshes.forEach((mesh) => group.add(mesh));
  return group;
}

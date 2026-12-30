export let WORLD_BOUNDS = Object.freeze({
  minX: -6200,
  maxX: 4400,
  minY: -3400,
  maxY: 4300,
});

export let WORLD_CENTER = Object.freeze({
  x: (WORLD_BOUNDS.minX + WORLD_BOUNDS.maxX) / 2,
  y: (WORLD_BOUNDS.minY + WORLD_BOUNDS.maxY) / 2,
});

async function fetchJson(path, optional = false) {
  try {
    const response = await fetch(path);
    if (!response.ok) {
      if (optional) return null;
      throw new Error(`Could not load ${path} (${response.status})`);
    }
    // Vite's SPA fallback returns HTML with HTTP 200 for missing files. Treat
    // that as a missing optional dataset rather than trying to parse it as JSON.
    if (!/json/i.test(response.headers.get('content-type') || '')) {
      if (optional) return null;
      throw new Error(`Could not load ${path} (expected JSON)`);
    }
    return await response.json();
  } catch (error) {
    if (optional) return null;
    throw error;
  }
}

async function fetchBinary(path, optional = false) {
  try {
    const response = await fetch(path);
    if (!response.ok || (optional && /text\/html/i.test(response.headers.get('content-type') || ''))) {
      if (optional) return null;
      throw new Error(`Could not load ${path} (${response.status})`);
    }
    return await response.arrayBuffer();
  } catch (error) {
    if (optional) return null;
    throw error;
  }
}

async function loadDataset(root, optional = false) {
  const [landmarks, roads, water, geography, buildings, areas, buildingsMesh] = await Promise.all([
    fetchJson(`${root}/landmarks.json`, optional),
    fetchJson(`${root}/roads.json`, optional),
    fetchJson(`${root}/water.json`, optional),
    fetchJson(`${root}/geography.json`, optional),
    fetchJson(`${root}/buildings.json`, optional),
    fetchJson(`${root}/areas.json`, true),
    fetchBinary(`${root}/buildings_mesh.bin`, true),
  ]);
  if (optional && (!landmarks || !roads || !water || !geography || !buildings)) return null;
  return { landmarks, roads, water, geography, buildings, areas, buildingsMesh };
}

function finalizeWorldData(data) {
  const { geography, buildings } = data;
  if (geography?.bounds) {
    const bounds = geography.bounds;
    if ([bounds.xmin, bounds.xmax, bounds.ymin, bounds.ymax].every(Number.isFinite)) {
      WORLD_BOUNDS = Object.freeze({
        minX: Number(bounds.xmin), maxX: Number(bounds.xmax),
        minY: Number(bounds.ymin), maxY: Number(bounds.ymax),
      });
      WORLD_CENTER = Object.freeze({
        x: (WORLD_BOUNDS.minX + WORLD_BOUNDS.maxX) / 2,
        y: (WORLD_BOUNDS.minY + WORLD_BOUNDS.maxY) / 2,
      });
    }
  }
  // Source metadata is shared at payload level to keep the full extract compact.
  for (const building of buildings?.buildings || []) {
    if (!building.source) building.source = buildings.source;
  }
  return data;
}

export async function loadWorldData() {
  // Large generated extracts live in an ignored directory so the repository
  // remains lightweight. The portable ZIP contains this same directory.
  const fullManifest = await fetchJson('/full-data/manifest.json', true);
  if (fullManifest) {
    const fullData = await loadDataset('/full-data', true);
    if (fullData) return finalizeWorldData(fullData);
  }
  return finalizeWorldData(await loadDataset('/data', false));
}

// Keep the original loader name available to tools that use the scaffold.
export const loadGameData = loadWorldData;

export const MISSION_SOURCES = [
  {
    id: 'town_hall',
    heroTitle: 'Town Hall',
    title: 'Town Hall Orientation',
    bnTitle: 'টাউন হল ময়দান',
    description: 'Travel to Town Hall Maydan and photograph the landmark.',
    reward: 100,
  },
  {
    id: 'sadar_hospital',
    heroTitle: 'Sadar Hospital',
    title: 'Sadar Hospital Visit',
    bnTitle: 'সদর হাসপাতাল',
    description: 'Capture the hospital façade from a safe distance.',
    reward: 150,
  },
  {
    id: 'mm_college',
    heroTitle: 'MM College',
    title: 'College Visit',
    bnTitle: 'এম এম কলেজ',
    description: 'Photograph Govt. Michael Madhusudan College.',
    reward: 200,
  },
  {
    id: 'municipal_park',
    heroTitle: 'Municipal Park',
    title: 'Park Visit',
    bnTitle: 'পৌর পার্ক',
    description: 'Finish the Jashore photo tour at Municipal Park.',
    reward: 250,
  },
];

export function getMissions(landmarks) {
  if (!landmarks?.heroes) throw new Error('Landmark data does not contain heroes.');
  return MISSION_SOURCES.map((source) => {
    const landmark = landmarks.heroes.find((hero) => (
      hero.hero_title === source.heroTitle || hero.hero_style === source.id
    ));
    if (!landmark) throw new Error(`Missing landmark for mission: ${source.heroTitle}`);
    return {
      ...source,
      x: landmark.x,
      y: landmark.y,
      name: landmark.name,
      category: landmark.category,
    };
  });
}

export function distance2D(a, b) {
  const ay = a.y ?? a.z ?? 0;
  const by = b.y ?? b.z ?? 0;
  return Math.hypot(a.x - b.x, ay - by);
}

export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

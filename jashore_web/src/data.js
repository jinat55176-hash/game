export const WORLD_BOUNDS = Object.freeze({
  minX: -6200,
  maxX: 4400,
  minY: -3400,
  maxY: 4300,
});

export const WORLD_CENTER = Object.freeze({
  x: (WORLD_BOUNDS.minX + WORLD_BOUNDS.maxX) / 2,
  y: (WORLD_BOUNDS.minY + WORLD_BOUNDS.maxY) / 2,
});

async function fetchJson(path, optional = false) {
  const response = await fetch(path);
  if (!response.ok) {
    if (optional) return null;
    throw new Error(`Could not load ${path} (${response.status})`);
  }
  return response.json();
}

export async function loadWorldData() {
  const [landmarks, roads, water, geography, buildings, areas] = await Promise.all([
    fetchJson('/data/landmarks.json'),
    fetchJson('/data/roads.json'),
    fetchJson('/data/water.json'),
    fetchJson('/data/geography.json'),
    fetchJson('/data/buildings.json'),
    fetchJson('/data/areas.json', true),
  ]);
  return { landmarks, roads, water, geography, buildings, areas };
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

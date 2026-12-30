import { WORLD_BOUNDS } from './data.js';
import { createMapProjection, polygonBounds } from './geo.js';

const AREA_COLORS = {
  park: '#668e55', garden: '#74a063', education: '#899873', worship: '#a89572',
  airport: '#72827a', sports: '#78965f', hospital: '#9c927e', market: '#a3957a',
  transport: '#84908b', civic: '#a79f83', attraction: '#958870', landuse: '#7f8e68', area: '#7f8e68',
};

function appendTrace(context, points, projection, close = false) {
  if (!points?.length) return;
  points.forEach(([x, y], index) => {
    const point = projection.toMap(x, y);
    if (index === 0) context.moveTo(point.x, point.y);
    else context.lineTo(point.x, point.y);
  });
  if (close) context.closePath();
}

function trace(context, points, projection, close = false) {
  if (!points?.length) return;
  context.beginPath();
  appendTrace(context, points, projection, close);
}

function label(context, text, x, y, color = '#e9e5d8', size = 12, maxWidth = 170) {
  context.fillStyle = color;
  context.font = `600 ${size}px "Noto Sans Bengali", Arial, sans-serif`;
  context.fillText(text, x, y, maxWidth);
}

function uniqueSearchItems(data) {
  const items = [];
  const seen = new Set();
  const add = (entry, kind, source) => {
    const name = entry.hero_title || entry.name || entry.name_en || entry.name_bn;
    if (!name || !Number.isFinite(Number(entry.x)) || !Number.isFinite(Number(entry.y))) return;
    const key = `${name}|${Number(entry.x).toFixed(1)}|${Number(entry.y).toFixed(1)}`;
    if (seen.has(key)) return;
    seen.add(key);
    items.push({
      ...entry,
      name,
      kind,
      source,
      x: Number(entry.x),
      y: Number(entry.y),
      height: Number(entry.height) || 0,
    });
  };
  const buildingByOsm = new Map((data.buildings?.buildings || []).map((building) => [String(building.osmId), building]));
  for (const entry of data.landmarks?.heroes || []) {
    const real = buildingByOsm.get(String(entry.osm_id));
    const bounds = real ? polygonBounds(real.footprint || []) : null;
    add({
      ...entry,
      ...real,
      hero_title: entry.hero_title || entry.name,
      x: bounds ? (bounds.minX + bounds.maxX) / 2 : entry.x,
      y: bounds ? (bounds.minY + bounds.maxY) / 2 : entry.y,
    }, 'Landmark', real
      ? (real.heightEstimated ? 'OSM footprint · estimated height' : 'OSM building footprint')
      : 'OSM place / area');
  }
  for (const entry of data.landmarks?.secondary || []) add(entry, 'Place', 'OSM place');
  for (const entry of data.buildings?.buildings || []) {
    // Unnamed footprints remain visible and pickable in 3D, but including all
    // 93k unnamed records in the search index would waste memory and clutter it.
    if (!entry.name) continue;
    const center = polygonBounds(entry.footprint || []);
    if (!center) continue;
    add({
      ...entry,
      x: (center.minX + center.maxX) / 2,
      y: (center.minY + center.maxY) / 2,
    }, 'Building', entry.heightSource || (entry.heightEstimated ? 'OSM footprint · estimated height' : 'OSM building'));
  }
  for (const entry of data.geography?.districts || []) add(entry, 'District', 'Geography layer');
  return items;
}

export function createCityMap(options) {
  const canvas = options.canvas;
  const context = canvas.getContext('2d');
  const layers = { roads: true, water: true, areas: true, buildings: true, labels: true, context: false };
  let data = null;
  let projection = null;
  let searchItems = [];
  let areaIds = new Set();
  let realIds = new Set();

  function drawWater() {
    if (!layers.water) return;
    const river = data.water?.river;
    if (river?.points) {
      context.strokeStyle = '#4b9fb5';
      context.lineCap = 'round';
      context.lineJoin = 'round';
      context.lineWidth = Math.max(2, (river.width_m || 92) * projection.scale);
      trace(context, river.points, projection);
      context.stroke();
    }
    context.strokeStyle = '#4b9fb5';
    context.lineWidth = 1;
    for (const canal of data.water?.canals || []) {
      trace(context, canal.points, projection);
      context.stroke();
    }
    context.beginPath();
    for (const body of data.water?.waterbodies || []) {
      appendTrace(context, body.points, projection, true);
    }
    context.fillStyle = '#3f8fa5';
    context.fill();
  }

  function drawAreas() {
    if (!layers.areas) return;
    for (const feature of data.areas?.features || []) {
      if (!feature.points?.length) continue;
      context.globalAlpha = 0.72;
      context.fillStyle = AREA_COLORS[feature.category] || AREA_COLORS.area;
      trace(context, feature.points, projection, true);
      context.fill();
      context.globalAlpha = 1;
      context.strokeStyle = 'rgba(220,220,180,.32)';
      context.lineWidth = 0.7;
      context.stroke();
    }
    // Landmark area ways not present in the compact area file are still shown.
    for (const entry of [...(data.landmarks?.heroes || []), ...(data.landmarks?.secondary || [])]) {
      const id = String(entry.osm_id ?? entry.osmId ?? '');
      if (!entry.footprint?.length || areaIds.has(id) || realIds.has(id)) continue;
      context.globalAlpha = 0.45;
      context.fillStyle = AREA_COLORS[entry.category] || AREA_COLORS.area;
      trace(context, entry.footprint, projection, true);
      context.fill();
      context.globalAlpha = 1;
    }
  }

  function drawRoads() {
    if (!layers.roads) return;
    const groups = [[], [], []];
    for (const road of data.roads?.roads || []) {
      if (!road.points?.length) continue;
      const rank = road.rank ?? 5;
      groups[rank <= 1 ? 0 : rank <= 3 ? 1 : 2].push(road);
    }
    context.lineCap = 'round';
    context.lineJoin = 'round';
    // Three batched paths are dramatically cheaper than thousands of individual
    // canvas strokes, especially with the complete OSM road extract.
    const styles = [
      { color: '#d1c7a5', width: 1.1 },
      { color: '#a9b1a4', width: 0.75 },
      { color: '#75877d', width: 0.45 },
    ];
    groups.forEach((roads, index) => {
      if (!roads.length) return;
      context.beginPath();
      for (const road of roads) appendTrace(context, road.points, projection);
      context.strokeStyle = styles[index].color;
      context.lineWidth = styles[index].width;
      context.stroke();
    });
  }

  function drawBuildings() {
    if (!layers.buildings) return;
    // At the full-city scale most footprints are only a few pixels wide. Exact
    // polygons for larger features and rectangles for tiny ones keep the canvas
    // responsive; the 3D view and inspector always use the original geometry.
    context.beginPath();
    for (const building of data.buildings?.buildings || []) {
      const points = building.footprint;
      if (!points?.length) continue;
      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;
      for (const [x, y] of points) {
        const point = projection.toMap(x, y);
        minX = Math.min(minX, point.x);
        maxX = Math.max(maxX, point.x);
        minY = Math.min(minY, point.y);
        maxY = Math.max(maxY, point.y);
      }
      if (Math.max(maxX - minX, maxY - minY) < 3) {
        context.rect(minX, minY, Math.max(0.5, maxX - minX), Math.max(0.5, maxY - minY));
      } else {
        appendTrace(context, points, projection, true);
      }
    }
    context.fillStyle = '#d7c5a4';
    context.fill();
    if (layers.context) {
      for (const building of options.getContextFeatures?.() || []) {
        if (!building.footprint?.length) continue;
        trace(context, building.footprint, projection, true);
        context.fillStyle = 'rgba(190,170,145,.55)';
        context.fill();
        context.strokeStyle = 'rgba(244,199,108,.65)';
        context.setLineDash([3, 3]);
        context.stroke();
        context.setLineDash([]);
      }
    }
  }

  function drawPlaces() {
    const places = [...(data.landmarks?.heroes || []), ...(data.landmarks?.secondary || [])];
    for (const place of places) {
      const point = projection.toMap(place.x, place.y);
      context.fillStyle = place.category === 'park' ? '#9bd18b' : '#e5e1cf';
      context.beginPath();
      context.arc(point.x, point.y, place.hero ? 3.5 : 2, 0, Math.PI * 2);
      context.fill();
      if (layers.labels && place.hero) label(context, place.hero_title || place.name, point.x + 6, point.y - 6, '#f4e7c4', 12, 150);
    }
    if (layers.labels) {
      for (const district of data.geography?.districts || []) {
        const point = projection.toMap(district.x, district.y);
        label(context, district.name_bn || district.name, point.x, point.y, 'rgba(230,235,210,.65)', 13, 130);
      }
    }
  }

  function drawMissionsAndPlayer() {
    const missions = options.getMissions?.() || [];
    const completed = options.getCompleted?.() || new Set();
    const active = options.getActiveMission?.();
    for (const mission of missions) {
      const point = projection.toMap(mission.x, mission.y);
      context.fillStyle = completed.has(mission.id) ? '#9bd18b' : mission.id === active?.id ? '#f4c76c' : '#77e1e6';
      context.beginPath();
      context.arc(point.x, point.y, mission.id === active?.id ? 7 : 5, 0, Math.PI * 2);
      context.fill();
      context.strokeStyle = '#14262e';
      context.lineWidth = 1.5;
      context.stroke();
      if (layers.labels) label(context, mission.title, point.x + 9, point.y - 9, '#fff1c9', 12, 170);
    }
    const player = options.getPlayer?.();
    if (player) {
      const point = projection.toMap(player.x, -player.z);
      context.fillStyle = '#ffffff';
      context.beginPath();
      context.arc(point.x, point.y, 6, 0, Math.PI * 2);
      context.fill();
      context.strokeStyle = '#17252a';
      context.lineWidth = 2;
      context.stroke();
    }
  }

  function drawScale() {
    const length = 500;
    const pixels = length * projection.scale;
    const x = 28;
    const y = canvas.height - 28;
    context.strokeStyle = 'rgba(255,255,255,.75)';
    context.lineWidth = 2;
    context.beginPath();
    context.moveTo(x, y);
    context.lineTo(x + pixels, y);
    context.moveTo(x, y - 5);
    context.lineTo(x, y + 5);
    context.moveTo(x + pixels, y - 5);
    context.lineTo(x + pixels, y + 5);
    context.stroke();
    label(context, '500 m', x + pixels + 8, y + 4, '#ffffff', 12, 60);
    label(context, 'N ↑', canvas.width - 55, 35, '#ffffff', 15, 50);
  }

  function draw() {
    if (!data || !projection) return;
    context.clearRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = '#203a32';
    context.fillRect(0, 0, canvas.width, canvas.height);
    drawWater();
    drawAreas();
    drawRoads();
    drawBuildings();
    drawPlaces();
    drawMissionsAndPlayer();
    drawScale();
    const realCount = data.buildings?.buildings?.length || 0;
    const areaCount = data.areas?.features?.length || 0;
    const contextCount = layers.context ? (options.getContextFeatures?.() || []).length : 0;
    if (options.statusElement) {
      options.statusElement.textContent = `OSM extract: ${realCount} building footprint parts · ${areaCount} mapped area polygons · tiny footprints simplified only in this overview · height tags/estimates labeled${contextCount ? ` · ${contextCount} illustrative context masses` : ''}`;
    }
  }

  function renderResults(query = '') {
    const results = options.resultsElement;
    if (!results) return;
    results.replaceChildren();
    const normalized = query.trim().toLocaleLowerCase();
    const matches = searchItems.filter((item) => !normalized || `${item.name} ${item.nameBn || ''} ${item.kind}`.toLocaleLowerCase().includes(normalized)).slice(0, 10);
    if (!matches.length) {
      const empty = document.createElement('p');
      empty.className = 'map-results-empty';
      empty.textContent = 'No loaded place matches this search.';
      results.appendChild(empty);
      return;
    }
    for (const item of matches) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'map-result';
      const title = document.createElement('span');
      title.textContent = item.name;
      const meta = document.createElement('small');
      meta.textContent = `${item.kind} · ${item.source}`;
      button.append(title, meta);
      button.addEventListener('click', () => options.onFocus?.(item));
      results.appendChild(button);
    }
  }

  function bind() {
    options.searchInput?.addEventListener('input', (event) => renderResults(event.target.value));
    options.searchInput?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        options.resultsElement?.querySelector('.map-result')?.click();
      }
    });
    for (const [key, element] of Object.entries(options.layerInputs || {})) {
      if (!element) continue;
      element.checked = layers[key];
      element.addEventListener('change', () => {
        layers[key] = element.checked;
        if (key === 'context') options.onContextChange?.(element.checked);
        draw();
      });
    }
    canvas.addEventListener('click', (event) => {
      if (!projection) return;
      const rect = canvas.getBoundingClientRect();
      const x = (event.clientX - rect.left) * canvas.width / rect.width;
      const y = (event.clientY - rect.top) * canvas.height / rect.height;
      let nearest = null;
      let nearestDistance = 24;
      for (const item of searchItems) {
        const point = projection.toMap(item.x, item.y);
        const distance = Math.hypot(point.x - x, point.y - y);
        if (distance < nearestDistance) {
          nearest = item;
          nearestDistance = distance;
        }
      }
      if (nearest) options.onFocus?.(nearest);
      else {
        const point = projection.toWorld(x, y);
        options.onFocus?.({ x: point.x, y: point.y, name: 'Map position', kind: 'Coordinate', source: 'Map coordinate' });
      }
    });
  }

  bind();
  return {
    layers,
    setData(nextData) {
      data = nextData;
      projection = createMapProjection(WORLD_BOUNDS, canvas.width, canvas.height, 24);
      areaIds = new Set((data.areas?.features || []).map((feature) => String(feature.osmId)));
      realIds = new Set((data.buildings?.buildings || []).map((feature) => String(feature.osmId)));
      searchItems = uniqueSearchItems(data);
      renderResults();
      // The full map is hidden at startup. Draw it on the first map open rather
      // than blocking the 3D world's first frame with a large canvas path.
      if (!canvas.closest('.modal')?.classList.contains('hidden')) draw();
    },
    draw,
    renderResults,
    getProjection: () => projection,
  };
}

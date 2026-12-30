import * as THREE from 'three';

export const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

/** Convert the projected OSM plane (x, y) to Three.js world coordinates. */
export function worldVector(x, y, height = 0) {
  return new THREE.Vector3(x, height, -y);
}

export function cleanPolygon(points) {
  const cleaned = [];
  for (const point of points || []) {
    if (!Array.isArray(point) || point.length < 2) continue;
    const x = Number(point[0]);
    const y = Number(point[1]);
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    const previous = cleaned[cleaned.length - 1];
    if (!previous || Math.hypot(x - previous[0], y - previous[1]) > 0.05) cleaned.push([x, y]);
  }
  if (cleaned.length > 1) {
    const first = cleaned[0];
    const last = cleaned[cleaned.length - 1];
    if (Math.hypot(first[0] - last[0], first[1] - last[1]) <= 0.05) cleaned.pop();
  }
  return cleaned.length >= 3 ? cleaned : null;
}

export function polygonBounds(points) {
  if (!points?.length) return null;
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const [x, y] of points) {
    minX = Math.min(minX, x);
    maxX = Math.max(maxX, x);
    minY = Math.min(minY, y);
    maxY = Math.max(maxY, y);
  }
  return { minX, maxX, minY, maxY, width: maxX - minX, depth: maxY - minY };
}

export function polygonArea(points) {
  if (!points || points.length < 3) return 0;
  let area = 0;
  for (let index = 0; index < points.length; index += 1) {
    const [x1, y1] = points[index];
    const [x2, y2] = points[(index + 1) % points.length];
    area += x1 * y2 - x2 * y1;
  }
  return Math.abs(area) * 0.5;
}

export function polygonCentroid(points) {
  if (!points?.length) return { x: 0, y: 0 };
  let area = 0;
  let x = 0;
  let y = 0;
  for (let index = 0; index < points.length; index += 1) {
    const [x1, y1] = points[index];
    const [x2, y2] = points[(index + 1) % points.length];
    const cross = x1 * y2 - x2 * y1;
    area += cross;
    x += (x1 + x2) * cross;
    y += (y1 + y2) * cross;
  }
  if (Math.abs(area) < 0.0001) {
    const sum = points.reduce((acc, point) => [acc[0] + point[0], acc[1] + point[1]], [0, 0]);
    return { x: sum[0] / points.length, y: sum[1] / points.length };
  }
  return { x: x / (3 * area), y: y / (3 * area) };
}

export function pointInPolygon(x, y, points) {
  if (!points || points.length < 3) return false;
  let inside = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i, i += 1) {
    const [xi, yi] = points[i];
    const [xj, yj] = points[j];
    const crosses = (yi > y) !== (yj > y)
      && x < ((xj - xi) * (y - yi)) / ((yj - yi) || 0.000000001) + xi;
    if (crosses) inside = !inside;
  }
  return inside;
}

export function distanceToSegment(x, y, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lengthSquared = dx * dx + dy * dy;
  if (lengthSquared < 0.000001) return Math.hypot(x - a[0], y - a[1]);
  const t = clamp(((x - a[0]) * dx + (y - a[1]) * dy) / lengthSquared, 0, 1);
  return Math.hypot(x - (a[0] + t * dx), y - (a[1] + t * dy));
}

export function distanceToPolygon(x, y, points) {
  if (!points?.length) return Infinity;
  let distance = Infinity;
  for (let index = 0; index < points.length; index += 1) {
    distance = Math.min(distance, distanceToSegment(x, y, points[index], points[(index + 1) % points.length]));
  }
  return distance;
}

/** A small radius around a footprint, including concave edges. */
export function footprintContains(x, y, points, radius = 0) {
  if (!points?.length) return false;
  if (pointInPolygon(x, y, points)) return true;
  return radius > 0 && distanceToPolygon(x, y, points) <= radius;
}

export function boundsOverlap(a, b, ratio = 0.75) {
  if (!a || !b) return false;
  const width = Math.max(0, Math.min(a.maxX, b.maxX) - Math.max(a.minX, b.minX));
  const depth = Math.max(0, Math.min(a.maxY, b.maxY) - Math.max(a.minY, b.minY));
  const intersection = width * depth;
  const areaA = Math.max(1, a.width * a.depth);
  const areaB = Math.max(1, b.width * b.depth);
  return intersection / Math.max(1, Math.min(areaA, areaB)) > ratio;
}

export function segmentIntersectsPolygon(a, b, points) {
  if (!points?.length) return false;
  if (pointInPolygon(a[0], a[1], points) || pointInPolygon(b[0], b[1], points)) return true;
  for (let index = 0; index < points.length; index += 1) {
    const c = points[index];
    const d = points[(index + 1) % points.length];
    const denominator = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0]);
    if (Math.abs(denominator) < 0.000001) continue;
    const t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / denominator;
    const u = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / denominator;
    if (t >= 0 && t <= 1 && u >= 0 && u <= 1) return true;
  }
  return false;
}

/** Fit the projected city into a canvas without changing its aspect ratio. */
export function createMapProjection(bounds, width, height, padding = 0) {
  const spanX = bounds.maxX - bounds.minX;
  const spanY = bounds.maxY - bounds.minY;
  const usableWidth = Math.max(1, width - padding * 2);
  const usableHeight = Math.max(1, height - padding * 2);
  const scale = Math.min(usableWidth / spanX, usableHeight / spanY);
  const centerX = (bounds.minX + bounds.maxX) / 2;
  const centerY = (bounds.minY + bounds.maxY) / 2;
  const toMap = (x, y) => ({
    x: padding + usableWidth / 2 + (x - centerX) * scale,
    y: padding + usableHeight / 2 + (y - centerY) * scale,
  });
  const toWorld = (canvasX, canvasY) => ({
    x: centerX + (canvasX - padding - usableWidth / 2) / scale,
    y: centerY + (canvasY - padding - usableHeight / 2) / scale,
  });
  return { scale, toMap, toWorld, centerX, centerY };
}

export function rectanglePoints(x, y, width, depth) {
  return [
    [x - width / 2, y - depth / 2],
    [x + width / 2, y - depth / 2],
    [x + width / 2, y + depth / 2],
    [x - width / 2, y + depth / 2],
  ];
}

/**
 * A small uniform-grid index for collision, vegetation and nearby LOD queries.
 * Items are inserted into every cell their bounds touch, so large polygons are
 * not missed when a query point lies near an edge.
 */
export function createSpatialIndex(items, getBounds, cellSize = 250) {
  const cells = new Map();
  const size = Math.max(1, cellSize);
  const key = (x, y) => `${x},${y}`;
  const eachCell = (bounds, callback) => {
    if (!bounds) return;
    const minX = Math.floor(bounds.minX / size);
    const maxX = Math.floor(bounds.maxX / size);
    const minY = Math.floor(bounds.minY / size);
    const maxY = Math.floor(bounds.maxY / size);
    for (let x = minX; x <= maxX; x += 1) {
      for (let y = minY; y <= maxY; y += 1) callback(key(x, y));
    }
  };
  items.forEach((item, index) => {
    const bounds = getBounds(item, index);
    eachCell(bounds, (cell) => {
      if (!cells.has(cell)) cells.set(cell, []);
      cells.get(cell).push(item);
    });
  });
  const queryCells = (minX, maxX, minY, maxY) => {
    const found = new Set();
    for (let x = minX; x <= maxX; x += 1) {
      for (let y = minY; y <= maxY; y += 1) {
        const cell = cells.get(key(x, y));
        if (cell) for (const item of cell) found.add(item);
      }
    }
    return [...found];
  };
  return {
    cells,
    cellSize: size,
    query(x, y, radius = 0) {
      const r = Math.max(0, radius);
      return queryCells(
        Math.floor((x - r) / size), Math.floor((x + r) / size),
        Math.floor((y - r) / size), Math.floor((y + r) / size),
      );
    },
    queryBounds(bounds) {
      if (!bounds) return [];
      return queryCells(
        Math.floor(bounds.minX / size), Math.floor(bounds.maxX / size),
        Math.floor(bounds.minY / size), Math.floor(bounds.maxY / size),
      );
    },
  };
}

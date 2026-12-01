const SkirmishMap = (() => {
  const width = 1120;
  const height = 720;
  const hq = { x: 142, y: 541, radius: 108 };
  const objective = { x: 654, y: 337, radius: 83 };
  const start = { x: 222, y: 508 };
  const rally = [
    { x: 183, y: 587 }, { x: 115, y: 469 }, { x: 91, y: 572 },
    { x: 200, y: 435 }, { x: 63, y: 502 }, { x: 253, y: 563 },
  ];
  const guard = { x: 772, y: 315 };
  const reserves = [{ x: 1014, y: 295 }, { x: 1003, y: 474 }];

  // The art, navigation and sight tests share these original shapes.
  const obstacles = [
    ["woods", [[33, 103], [91, 69], [160, 72], [221, 98], [253, 156], [231, 224],
      [157, 241], [87, 212], [57, 182], [13, 171]]],
    ["woods", [[401, 64], [480, 64], [538, 116], [547, 179], [507, 225], [448, 223],
      [428, 197], [366, 185], [348, 144], [363, 94]]],
    ["orchard", [[333, 379], [412, 371], [461, 410], [468, 471], [434, 520], [373, 549],
      [319, 524], [294, 471], [307, 414]]],
    ["woods", [[564, 568], [634, 554], [700, 576], [757, 627], [753, 720], [540, 720],
      [517, 663], [528, 609]]],
    ["woods", [[1001, 95], [1079, 75], [1120, 95], [1120, 201], [1069, 207],
      [1015, 179], [982, 149]]],
    ["hedge", [[805, 453], [844, 421], [856, 429], [853, 460], [824, 481], [791, 543],
      [774, 553], [769, 537]]],
    ["hedge", [[932, 580], [961, 548], [1009, 558], [1036, 601], [1030, 627],
      [1011, 622], [987, 586], [963, 579], [946, 597]]],
    ["house", [[564, 253], [594, 246], [602, 274], [572, 281]]],
    ["house", [[619, 221], [655, 226], [653, 250], [617, 244]]],
    ["house", [[718, 233], [737, 238], [730, 266], [711, 262]]],
    ["house", [[581, 409], [610, 416], [605, 440], [575, 432]]],
    ["house", [[653, 435], [686, 433], [688, 460], [655, 461]]],
    ["house", [[703, 412], [723, 403], [731, 422], [711, 432]]],
  ].map(([kind, vertices]) => ({
    kind,
    points: vertices.map(([x, y]) => ({ x, y })),
    minX: Math.min(...vertices.map(([x]) => x)),
    minY: Math.min(...vertices.map(([, y]) => y)),
    maxX: Math.max(...vertices.map(([x]) => x)),
    maxY: Math.max(...vertices.map(([, y]) => y)),
  }));

  const cellSize = 20;
  const columns = width / cellSize;
  const rows = height / cellSize;
  const clearance = 24;
  const directions = [
    [1, 0], [-1, 0], [0, 1], [0, -1],
    [1, 1], [1, -1], [-1, 1], [-1, -1],
  ];
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

  function inside(point, polygon) {
    let odd = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const a = polygon[i];
      const b = polygon[j];
      if ((a.y > point.y) !== (b.y > point.y) &&
          point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x) {
        odd = !odd;
      }
    }
    return odd;
  }

  function nearEdge(point, a, b, margin) {
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const t = clamp(((point.x - a.x) * dx + (point.y - a.y) * dy) / (dx * dx + dy * dy), 0, 1);
    const x = a.x + t * dx - point.x;
    const y = a.y + t * dy - point.y;
    return x * x + y * y <= margin * margin;
  }

  function blocked(point, margin = clearance) {
    if (point.x < margin || point.x > width - margin ||
        point.y < margin || point.y > height - margin) return true;

    return obstacles.some((shape) => {
      if (point.x < shape.minX - margin || point.x > shape.maxX + margin ||
          point.y < shape.minY - margin || point.y > shape.maxY + margin) return false;
      return inside(point, shape.points) || shape.points.some(
        (a, i) => nearEdge(point, a, shape.points[(i + 1) % shape.points.length], margin),
      );
    });
  }

  function clearLine(a, b, margin = clearance) {
    const samples = Math.max(1, Math.ceil(distance(a, b) / 4));
    for (let i = 0; i <= samples; i++) {
      const t = i / samples;
      if (blocked({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t }, margin)) return false;
    }
    return true;
  }

  const cells = Array.from({ length: columns * rows }, (_, index) => ({
    x: (index % columns + 0.5) * cellSize,
    y: (Math.floor(index / columns) + 0.5) * cellSize,
  }));
  const free = cells.map((point) => !blocked(point));

  function closestCell(point, allowed) {
    let best = -1;
    let bestDistance = Infinity;
    for (let i = 0; i < cells.length; i++) {
      if (!free[i]) continue;
      const gap = distance(point, cells[i]);
      if (gap < bestDistance && allowed(cells[i])) {
        best = i;
        bestDistance = gap;
      }
    }
    return best;
  }

  function search(startIndex, endIndex) {
    const frontier = [startIndex];
    const open = new Set(frontier);
    const parent = new Int32Array(cells.length).fill(-1);
    const cost = new Float64Array(cells.length).fill(Infinity);
    const score = new Float64Array(cells.length);
    cost[startIndex] = 0;
    score[startIndex] = distance(cells[startIndex], cells[endIndex]);

    while (frontier.length) {
      let best = 0;
      for (let i = 1; i < frontier.length; i++) {
        if (score[frontier[i]] < score[frontier[best]]) best = i;
      }
      const [current] = frontier.splice(best, 1);
      open.delete(current);
      if (current === endIndex) {
        const path = [];
        for (let at = current; at !== -1; at = parent[at]) path.push(cells[at]);
        return path.reverse();
      }

      const col = current % columns;
      const row = Math.floor(current / columns);
      for (const [dx, dy] of directions) {
        if (col + dx < 0 || col + dx >= columns || row + dy < 0 || row + dy >= rows) continue;
        const next = current + dy * columns + dx;
        if (!free[next] || !free[current + dx] || !free[current + dy * columns]) continue;
        const nextCost = cost[current] + Math.hypot(dx, dy) * cellSize;
        if (nextCost >= cost[next] || !clearLine(cells[current], cells[next])) continue;
        parent[next] = current;
        cost[next] = nextCost;
        score[next] = nextCost + distance(cells[next], cells[endIndex]);
        if (!open.has(next)) {
          open.add(next);
          frontier.push(next);
        }
      }
    }
    return [];
  }

  function route(from, requested, others = []) {
    const separate = (point) => others.every((other) => distance(point, other) >= 44);
    let destination = { x: requested.x, y: requested.y };
    const corrected = blocked(destination) || !separate(destination);
    if (corrected) {
      const nearest = closestCell(destination, separate);
      if (nearest === -1) return null;
      destination = cells[nearest];
    }
    if (clearLine(from, destination)) return { steps: [destination], destination, corrected };

    const first = closestCell(from, (point) => clearLine(from, point));
    const last = closestCell(destination, (point) => clearLine(destination, point));
    if (first === -1 || last === -1) return null;
    const corridor = search(first, last);
    if (!corridor.length) return null;
    corridor.push(destination);

    const steps = [];
    let anchor = from;
    for (let next = 0; next < corridor.length;) {
      let furthest = corridor.length - 1;
      while (furthest > next && !clearLine(anchor, corridor[furthest])) furthest--;
      anchor = corridor[furthest];
      steps.push(anchor);
      next = furthest + 1;
    }
    return { steps, destination, corrected };
  }

  return { width, height, hq, objective, start, rally, guard, reserves, obstacles,
    blocked, clearLine, distance, route };
})();

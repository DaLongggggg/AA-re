const SkirmishBoard = (() => {
  const map = SkirmishMap;
  const palette = {
    usa: { fill: "#1f5662", token: "#85c7df", light: "#d7f0fb" },
    ger: { fill: "#7d352a", token: "#e28d72", light: "#ffe1d3" },
    ink: "#2d3428",
    ground: "#b1b38c",
    paper: "#f7eccf",
    selection: "#f8d084",
    neutral: "#675635",
  };
  const fields = [
    ["#bfc09a", [[0, 0], [347, 0], [297, 73], [231, 98], [93, 69], [0, 122]]],
    ["#a0a582", [[238, 93], [319, 60], [353, 94], [341, 172], [359, 222], [248, 279], [206, 253]]],
    ["#c5bf96", [[264, 284], [383, 225], [449, 251], [468, 323], [339, 360], [240, 352]]],
    ["#baba91", [[0, 236], [75, 219], [156, 255], [227, 271], [225, 347], [142, 396], [0, 400]]],
    ["#a8ad87", [[0, 401], [150, 401], [226, 367], [294, 374], [272, 474], [220, 469], [27, 480], [0, 458]]],
    ["#bdb48e", [[0, 603], [154, 608], [269, 573], [377, 568], [498, 636], [508, 720], [0, 720]]],
    ["#aba781", [[490, 452], [576, 468], [672, 500], [700, 554], [621, 537], [516, 573], [476, 533]]],
    ["#b4b48a", [[551, 0], [817, 0], [784, 82], [733, 166], [656, 203], [564, 191], [575, 100]]],
    ["#c1bb93", [[833, 0], [1044, 0], [1042, 69], [967, 133], [953, 205], [865, 231], [783, 196], [778, 131]]],
    ["#babb98", [[816, 288], [934, 253], [1068, 229], [1120, 239], [1120, 295], [1032, 357], [944, 391], [823, 378]]],
    ["#a6ad87", [[881, 421], [962, 407], [1062, 372], [1120, 381], [1120, 527], [1022, 537], [940, 524], [891, 552], [834, 543]]],
    ["#c2b68e", [[794, 587], [904, 569], [931, 614], [1028, 648], [1120, 663], [1120, 720], [778, 720]]],
  ];
  const roads = [
    [[0, 564], [118, 541], [225, 527], [262, 470], [278, 392], [307, 337],
      [414, 327], [528, 343], [653, 337], [786, 320], [896, 331], [1032, 293], [1120, 280]],
    [[24, 684], [125, 628], [289, 590], [404, 577], [474, 543], [502, 475],
      [528, 401], [528, 343]],
    [[653, 337], [642, 396], [618, 461], [716, 514], [822, 562], [900, 514], [1015, 475], [1120, 478]],
    [[414, 327], [412, 264], [347, 202], [316, 128], [327, 71], [357, 0]],
    [[786, 320], [781, 250], [818, 195], [858, 130], [882, 58], [888, 0]],
  ];

  function polygon(ctx, points) {
    ctx.beginPath();
    points.forEach(({ x, y }, i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.closePath();
  }

  function circle(ctx, x, y, radius) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
  }

  function strokeRoad(ctx, road) {
    ctx.beginPath();
    ctx.moveTo(...road[0]);
    for (let i = 1; i < road.length - 1; i++) {
      const [x, y] = road[i];
      const [nx, ny] = road[i + 1];
      ctx.quadraticCurveTo(x, y, (x + nx) / 2, (y + ny) / 2);
    }
    ctx.lineTo(...road.at(-1));
    ctx.stroke();
  }

  function contours(ctx) {
    const hills = [[188, 137, 272, 153], [486, 553, 311, 175], [955, 183, 266, 173]];
    ctx.strokeStyle = "#535740";
    ctx.lineWidth = 0.85;
    ctx.globalAlpha = 0.24;
    for (const [x, y, rx, ry] of hills) {
      for (let level = 1; level <= 7; level++) {
        ctx.beginPath();
        for (let i = 0; i <= 72; i++) {
          const angle = i / 72 * Math.PI * 2;
          const r = (0.29 + level * 0.123) *
            (1 + 0.075 * Math.cos(angle * 3 + x) + 0.052 * Math.sin(angle * 5 + y));
          const cx = x + Math.cos(angle) * rx * r + level * 1.7;
          const cy = y + Math.sin(angle) * ry * r - level * 1.2;
          if (i) ctx.lineTo(cx, cy);
          else ctx.moveTo(cx, cy);
        }
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
  }

  function greenery(ctx, shape, random) {
    const orchard = shape.kind === "orchard";
    ctx.save();
    ctx.translate(3, 5);
    polygon(ctx, shape.points);
    ctx.fillStyle = "#51543d";
    ctx.globalAlpha = 0.33;
    ctx.fill();
    ctx.restore();

    polygon(ctx, shape.points);
    ctx.strokeStyle = "#4b573a";
    ctx.lineWidth = 2.5;
    ctx.fillStyle = orchard ? "#77835a" : "#596a46";
    ctx.fill();
    ctx.stroke();
    ctx.save();
    ctx.clip();
    const spacing = orchard ? 22 : 13;
    for (let y = shape.minY; y < shape.maxY + spacing; y += spacing) {
      for (let x = shape.minX; x < shape.maxX + spacing; x += spacing) {
        const cx = x + (random() - 0.5) * (orchard ? 5 : 14);
        const cy = y + (random() - 0.5) * (orchard ? 5 : 13);
        const size = (orchard ? 7 : 5) + random() * 6;
        circle(ctx, cx + 2, cy + 3, size);
        ctx.fillStyle = "#46563b";
        ctx.fill();
        circle(ctx, cx, cy, size * 0.9);
        ctx.fillStyle = ["#778354", "#74815b", "#637552", "#849062"][Math.floor(random() * 4)];
        ctx.fill();
        circle(ctx, cx - size * 0.22, cy - size * 0.26, size * 0.38);
        ctx.fillStyle = orchard ? "#9aa471" : "#8a976c";
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function house(ctx, shape) {
    const [a, b, c, d] = shape.points;
    ctx.save();
    ctx.translate(5, 6);
    polygon(ctx, shape.points);
    ctx.fillStyle = "#64604b";
    ctx.fill();
    ctx.restore();

    const west = { x: (a.x + d.x) / 2, y: (a.y + d.y) / 2 };
    const east = { x: (b.x + c.x) / 2, y: (b.y + c.y) / 2 };
    polygon(ctx, shape.points);
    ctx.fillStyle = "#8c6551";
    ctx.fill();
    polygon(ctx, [a, b, east, west]);
    ctx.fillStyle = "#b38d6b";
    ctx.fill();
    polygon(ctx, shape.points);
    ctx.strokeStyle = "#574b3e";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(west.x, west.y);
    ctx.lineTo(east.x, east.y);
    ctx.stroke();
  }

  function paintRelief(ctx, relief) {
    const factor = Math.max(map.width / relief.naturalWidth, map.height / relief.naturalHeight);
    const width = relief.naturalWidth * factor;
    const height = relief.naturalHeight * factor;
    ctx.save();
    ctx.globalCompositeOperation = "multiply";
    ctx.globalAlpha = 0.65;
    ctx.drawImage(relief, (map.width - width) / 2, (map.height - height) / 2, width, height);
    ctx.restore();
  }

  function paintTerrain(ctx, relief) {
    let seed = 1837;
    const random = () => {
      seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    ctx.fillStyle = palette.ground;
    ctx.fillRect(0, 0, map.width, map.height);
    for (const [color, points] of fields) {
      polygon(ctx, points.map(([x, y]) => ({ x, y })));
      ctx.fillStyle = color;
      ctx.fill();
      ctx.save();
      ctx.clip();
      ctx.globalAlpha = 0.12;
      ctx.strokeStyle = "#626449";
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let y = -95; y < map.height + 120; y += 10) {
        ctx.moveTo(0, y);
        ctx.lineTo(map.width, y - 112);
      }
      ctx.stroke();
      ctx.restore();
    }
    if (relief) paintRelief(ctx, relief);
    else contours(ctx);
    ctx.globalAlpha = 0.18;
    ctx.fillStyle = "#5b5e49";
    for (let i = 0; i < 17500; i++) {
      const size = 0.5 + random() * 2;
      ctx.fillRect(random() * map.width, random() * map.height, size, size * 0.65);
    }
    ctx.globalAlpha = 1;

    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.lineWidth = 17;
    ctx.strokeStyle = "#8d896e";
    roads.forEach((road) => strokeRoad(ctx, road));
    ctx.lineWidth = 12;
    ctx.strokeStyle = "#d5c6a1";
    roads.forEach((road) => strokeRoad(ctx, road));
    ctx.lineWidth = 1.2;
    ctx.strokeStyle = "#ede0b9";
    roads.forEach((road) => strokeRoad(ctx, road));
    circle(ctx, 654, 337, 31);
    ctx.fillStyle = "#d2c3a1";
    ctx.fill();
    ctx.strokeStyle = "#969079";
    ctx.lineWidth = 1.5;
    ctx.stroke();

    for (const shape of map.obstacles) {
      if (shape.kind === "house") house(ctx, shape);
      else greenery(ctx, shape, random);
    }

    ctx.strokeStyle = "#484e3c";
    ctx.globalAlpha = 0.26;
    ctx.lineWidth = 0.9;
    ctx.setLineDash([3, 8]);
    ctx.beginPath();
    for (let x = 80; x < map.width; x += 80) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, map.height);
    }
    for (let y = 80; y < map.height; y += 80) {
      ctx.moveTo(0, y);
      ctx.lineTo(map.width, y);
    }
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
  }

  function mapText(ctx, text, x, y, size, color = palette.ink, border = palette.paper) {
    ctx.font = "700 " + size + 'px system-ui, "Microsoft YaHei", sans-serif';
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    ctx.lineWidth = 4;
    ctx.strokeStyle = border;
    ctx.strokeText(text, x, y);
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
  }

  function drawLocations(ctx, control, scale) {
    const point = map.objective;
    const base = map.hq;
    const stateColor = control.presence === "contested" ? "#865b29" :
      (control.owner ? palette[control.owner].fill : palette.neutral);

    circle(ctx, base.x, base.y, base.radius);
    ctx.fillStyle = "#39687723";
    ctx.fill();
    ctx.strokeStyle = palette.usa.fill;
    ctx.lineWidth = 2;
    ctx.setLineDash([6, 7]);
    ctx.stroke();
    circle(ctx, point.x, point.y, point.radius);
    ctx.fillStyle = control.presence === "contested" ? "#f8d08450" : stateColor + "28";
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = stateColor;
    ctx.setLineDash(control.owner ? [] : [9, 6]);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = palette.usa.fill;
    ctx.fillRect(base.x - 18, base.y - 16, 36, 32);
    ctx.fillStyle = palette.paper;
    ctx.fillRect(base.x - 10, base.y - 2, 20, 4);
    ctx.fillRect(base.x - 2, base.y - 10, 4, 20);
    ctx.strokeStyle = stateColor;
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.moveTo(point.x - 7, point.y + 15);
    ctx.lineTo(point.x - 7, point.y - 18);
    ctx.stroke();
    polygon(ctx, [{ x: point.x - 7, y: point.y - 17 }, { x: point.x + 16, y: point.y - 17 },
      { x: point.x + 9, y: point.y - 5 }, { x: point.x - 7, y: point.y - 5 }]);
    ctx.fillStyle = stateColor;
    ctx.fill();

    mapText(ctx, "镇心广场", point.x, point.y - point.radius - 19, 21 * scale);
    mapText(ctx, "美军师部", base.x, base.y + base.radius + 18, 19 * scale);
    if (scale < 1.16) {
      mapText(ctx, "西侧果园", 380, 470, 16, "#e7e7c4", "#566647");
      mapText(ctx, "南侧田道", 360, 625, 15);
      mapText(ctx, "东侧道路", 941, 284, 15);
    }
    polygon(ctx, [{ x: 1034, y: 51 }, { x: 1044, y: 79 }, { x: 1034, y: 73 }, { x: 1024, y: 79 }]);
    ctx.fillStyle = palette.ink;
    ctx.fill();
    mapText(ctx, "北", 1034, 38, 16 * scale);
  }

  function drawPath(ctx, squad) {
    if (!squad.path.length) return;
    ctx.beginPath();
    ctx.moveTo(squad.x, squad.y);
    for (const { x, y } of squad.path) ctx.lineTo(x, y);
    ctx.strokeStyle = "#fff4d4b0";
    ctx.lineWidth = 5;
    ctx.stroke();
    ctx.setLineDash([8, 7]);
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = "#255b6c";
    ctx.stroke();
    ctx.setLineDash([]);
    const { x, y } = squad.path.at(-1);
    circle(ctx, x, y, 7);
    ctx.fillStyle = palette.selection;
    ctx.fill();
    ctx.stroke();
  }

  function drawMember(ctx, member, point, team, scale) {
    const size = 4.5 * Math.min(scale, 1.28);
    const { x, y } = point;
    if (member.role === "officer") {
      polygon(ctx, [{ x, y: y - size - 1 }, { x: x + size + 1, y },
        { x, y: y + size + 1 }, { x: x - size - 1, y }]);
    } else if (member.role === "machine-gun") {
      ctx.beginPath();
      ctx.rect(x - size, y - size, size * 2, size * 2);
    } else {
      circle(ctx, x, y, size);
    }
    ctx.fillStyle = member.role === "officer" ? team.light : team.token;
    ctx.strokeStyle = team.fill;
    ctx.lineWidth = 2;
    ctx.fill();
    ctx.stroke();
  }

  function drawSquad(ctx, squad, selected, scale) {
    const team = palette[squad.side];
    const { x, y } = squad;
    circle(ctx, x, y, 27);
    ctx.fillStyle = selected ? "#f8d08455" : team.fill + "3c";
    ctx.fill();
    ctx.strokeStyle = selected ? palette.selection : team.fill;
    ctx.lineWidth = selected ? 3.5 : 1.4;
    ctx.stroke();
    const live = squad.members.filter((member) => member.health > 0).length;
    squad.members.forEach((member, index) => {
      if (member.health > 0) drawMember(ctx, member, SkirmishBattle.memberPoint(squad, index), team, scale);
    });

    const w = 23 * scale;
    const top = y - 41 - 8 * (scale - 1);
    const h = 19 * scale;
    const cut = squad.side === "ger" ? 5 * scale : 0;
    polygon(ctx, [{ x: x - w + cut, y: top }, { x: x + w - cut, y: top },
      { x: x + w, y: top + h / 2 }, { x: x + w - cut, y: top + h },
      { x: x - w + cut, y: top + h }, { x: x - w, y: top + h / 2 }]);
    ctx.fillStyle = team.fill;
    ctx.fill();
    ctx.strokeStyle = selected ? palette.selection : team.light;
    ctx.lineWidth = selected ? 2.5 : 1;
    ctx.stroke();
    ctx.font = "700 " + 13 * scale + "px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = team.light;
    ctx.fillText(squad.number + " / " + live, x, top + h / 2);
  }

  class Board {
    constructor(canvas, onReliefLoad) {
      this.canvas = canvas;
      this.context = canvas.getContext("2d", { alpha: false });
      this.layer = document.createElement("canvas");
      this.layer.width = map.width;
      this.layer.height = map.height;
      const terrain = this.layer.getContext("2d");
      paintTerrain(terrain);
      const source = canvas.dataset.reliefSrc?.trim();
      if (source) {
        const relief = new Image();
        relief.addEventListener("load", () => {
          paintTerrain(terrain, relief);
          onReliefLoad();
        }, { once: true });
        relief.src = source;
      }
    }

    draw(battle, selected, drag, reducedMotion) {
      const bounds = this.canvas.getBoundingClientRect();
      if (!bounds.width) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.round(bounds.width * dpr);
      const height = Math.round(bounds.height * dpr);
      if (this.canvas.width !== width || this.canvas.height !== height) {
        this.canvas.width = width;
        this.canvas.height = height;
      }
      const ctx = this.context;
      const scale = Math.max(1, 0.64 * map.width / bounds.width);
      ctx.setTransform(width / map.width, 0, 0, height / map.height, 0, 0);
      ctx.drawImage(this.layer, 0, 0);
      drawLocations(ctx, battle.control, scale);
      battle.squads.forEach((squad) => {
        if (selected.has(squad.id)) drawPath(ctx, squad);
      });
      if (!reducedMotion) {
        for (const shot of battle.shots) {
          ctx.globalAlpha = Math.max(0, 1 - (battle.time - shot.at) / 0.24);
          ctx.beginPath();
          ctx.moveTo(shot.from.x, shot.from.y);
          ctx.lineTo(shot.to.x, shot.to.y);
          ctx.lineWidth = 2.6;
          ctx.strokeStyle = palette[shot.side].light;
          ctx.stroke();
        }
        ctx.globalAlpha = 1;
      }
      battle.squads.forEach((squad) => drawSquad(ctx, squad, selected.has(squad.id), scale));
      if (drag) {
        const { start, end } = drag;
        ctx.fillStyle = "#dcf0ed38";
        ctx.strokeStyle = "#20566b";
        ctx.lineWidth = 2;
        ctx.fillRect(start.x, start.y, end.x - start.x, end.y - start.y);
        ctx.strokeRect(start.x, start.y, end.x - start.x, end.y - start.y);
      }
    }
  }

  return Board;
})();

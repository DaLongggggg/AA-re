const SkirmishBattle = (() => {
  const map = SkirmishMap;
  const rules = Object.freeze({
    initialFunds: 100,
    maxSquads: 5,
    income: 10,
    incomeInterval: 12,
    captureTime: 5,
    friendlyHold: 25,
    enemyHold: 65,
    timeLimit: 210,
    step: 1 / 30,
    speed: 36,
    volleyInterval: 0.85,
    healRate: 3,
    healDelay: 2.5,
  });
  const roles = {
    rifle: { health: 22, range: 118, power: 2.4 },
    "machine-gun": { health: 26, range: 139, power: 4.1 },
    officer: { health: 24, range: 108, power: 1.8 },
  };
  const formation = [[12, -14], [21, 0], [12, 14], [-3, 5], [-12, -12], [-15, 13]];
  const approach = [{ x: 713, y: 337 }, { x: 685, y: 323 }, { x: 695, y: 373 }];

  function memberPoint(squad, index) {
    const [forward, lateral] = formation[index];
    const sin = Math.sin(squad.heading);
    const cos = Math.cos(squad.heading);
    return {
      x: squad.x + forward * cos - lateral * sin,
      y: squad.y + forward * sin + lateral * cos,
    };
  }

  function groupPositions(point, count) {
    const positions = [];
    const columns = Math.ceil(Math.sqrt(count));
    const rows = Math.ceil(count / columns);
    for (let row = 0; row < rows; row++) {
      const width = Math.min(columns, count - row * columns);
      for (let col = 0; col < width; col++) {
        positions.push({
          x: point.x + (col - (width - 1) / 2) * 58,
          y: point.y + (row - (rows - 1) / 2) * 57,
        });
      }
    }
    return positions;
  }

  function march(squad, amount) {
    while (squad.path.length && amount > 0) {
      const next = squad.path[0];
      const distance = map.distance(squad, next);
      if (distance > 0) squad.heading = Math.atan2(next.y - squad.y, next.x - squad.x);
      if (distance <= amount) {
        squad.x = next.x;
        squad.y = next.y;
        squad.path.shift();
        amount -= distance;
      } else {
        squad.x += (next.x - squad.x) * amount / distance;
        squad.y += (next.y - squad.y) * amount / distance;
        break;
      }
    }
  }

  class Battle {
    constructor() {
      this.phase = "ready";
      this.time = 0;
      this.funds = rules.initialFunds;
      this.incomeAt = rules.incomeInterval;
      this.volleyAt = 1.15;
      this.squads = [];
      this.sequence = { usa: 0, ger: 0 };
      this.reservesSent = 0;
      this.firstFriendlyControl = Infinity;
      this.control = { owner: null, presence: "empty", claiming: null, capture: 0, hold: 0 };
      this.events = [];
      this.eventsEmitted = 0;
      this.shots = [];
      this.createSquad("usa", map.start);
      this.createSquad("ger", map.guard);
    }

    createSquad(side, point) {
      const number = ++this.sequence[side];
      const members = SkirmishRosters[side].slots.map((slot) => ({
        unit: slot.unit,
        role: slot.role,
        health: roles[slot.role].health,
        maxHealth: roles[slot.role].health,
      }));
      const squad = { id: side + number, number, side, x: point.x, y: point.y, members,
        heading: side === "usa" ? 0 : Math.PI, path: [], lastFight: -Infinity };
      this.squads.push(squad);
      return squad;
    }

    report(type, detail) {
      this.events.push({ id: ++this.eventsEmitted, time: this.time, type, detail });
      if (this.events.length > 8) this.events.shift();
    }

    start() {
      if (this.phase !== "ready") return;
      this.phase = "running";
      this.report("start");
      this.sendEnemy(this.squads[1], approach[0]);
    }

    sendEnemy(squad, point) {
      const route = map.route(squad, point);
      if (route) squad.path = route.steps;
    }

    get friendly() {
      return this.squads.filter((squad) => squad.side === "usa");
    }

    recruitStatus() {
      if (this.phase !== "running") return "inactive";
      if (this.funds < SkirmishRosters.usa.price.value) return "funds";
      if (this.friendly.length >= rules.maxSquads) return "capacity";
      const landing = map.rally.find((point) => !map.blocked(point) &&
        this.squads.every((squad) => map.distance(squad, point) > 42));
      return landing || "space";
    }

    recruit() {
      const point = this.recruitStatus();
      if (typeof point === "string") return null;
      this.funds -= SkirmishRosters.usa.price.value;
      const squad = this.createSquad("usa", point);
      this.report("recruited", squad.number);
      return squad;
    }

    order(ids, point) {
      if (this.phase !== "running") return [];
      const selected = this.friendly.filter((squad) => ids.has(squad.id));
      if (!selected.length) return [];
      const positions = groupPositions(point, selected.length);
      const routes = [];
      const used = [];
      selected.forEach((squad, index) => {
        const route = map.route(squad, positions[index], used);
        if (!route) return;
        squad.path = route.steps.slice();
        routes.push(route);
        used.push(route.destination);
      });
      return routes;
    }

    sendReserves() {
      const timing = [Math.min(34, this.firstFriendlyControl + 5), 76];
      const index = this.reservesSent;
      if (index >= timing.length || this.time < timing[index]) return;
      this.reservesSent++;
      const reserve = this.createSquad("ger", map.reserves[index]);
      this.sendEnemy(reserve, approach[index + 1]);
      this.report("reserve");
    }

    fight() {
      const damage = new Map();
      const participants = this.squads;
      for (const squad of participants) {
        const visible = participants
          .filter((enemy) => enemy.side !== squad.side)
          .map((enemy) => ({ enemy, range: map.distance(squad, enemy) }))
          .filter(({ enemy, range }) => range <= roles["machine-gun"].range &&
            map.clearLine(squad, enemy, 0))
          .sort((a, b) => a.range - b.range);
        const targets = new Map();
        squad.members.forEach((member, index) => {
          if (member.health <= 0) return;
          const weapon = roles[member.role];
          const contact = visible.find(({ range }) => range <= weapon.range);
          if (!contact) return;
          const enemy = contact.enemy;
          if (!targets.has(enemy)) {
            const living = enemy.members
              .map((target, slot) => ({ target, point: memberPoint(enemy, slot) }))
              .filter(({ target }) => target.health > 0);
            living.sort((a, b) => map.distance(squad, a.point) - map.distance(squad, b.point));
            targets.set(enemy, living[0]);
            this.shots.push({ from: memberPoint(squad, index), to: living[0].point,
              side: squad.side, at: this.time });
          }
          const { target } = targets.get(enemy);
          const power = weapon.power * (squad.path.length ? 0.72 : 1);
          damage.set(target, (damage.get(target) || 0) + power);
          squad.lastFight = this.time;
          enemy.lastFight = this.time;
        });
      }

      for (const [member, amount] of damage) member.health = Math.max(0, member.health - amount);
      this.squads = participants.filter((squad) => {
        if (squad.members.some((member) => member.health > 0)) return true;
        this.report(squad.side === "usa" ? "friendlyLost" : "enemyLost", squad.number);
        return false;
      });
    }

    updateControl(dt) {
      const state = this.control;
      const sides = new Set(this.squads.filter(
        (squad) => map.distance(squad, map.objective) <= map.objective.radius,
      ).map((squad) => squad.side));
      const presence = sides.size === 2 ? "contested" : [...sides][0] || "empty";
      if (presence === "contested" && state.presence !== presence) this.report("contested");
      state.presence = presence;

      if (presence === "empty" || presence === "contested") {
        state.claiming = null;
        state.capture = 0;
        state.hold = 0;
        return;
      }
      if (state.owner === presence) {
        state.claiming = null;
        state.capture = 0;
        state.hold += dt;
        return;
      }
      state.hold = 0;
      if (state.claiming !== presence) {
        state.claiming = presence;
        state.capture = 0;
      }
      state.capture += dt;
      if (state.capture >= rules.captureTime) {
        state.owner = presence;
        state.claiming = null;
        state.capture = 0;
        if (presence === "usa") this.firstFriendlyControl = Math.min(this.firstFriendlyControl, this.time);
        this.report("captured", presence);
      }
    }

    tick(dt) {
      if (this.phase !== "running") return;
      this.time += dt;
      if (this.time >= this.incomeAt) {
        this.funds += rules.income;
        this.incomeAt += rules.incomeInterval;
      }
      this.sendReserves();

      for (const squad of this.squads) {
        march(squad, rules.speed * dt);
        if (squad.side === "usa" && map.distance(squad, map.hq) <= map.hq.radius &&
            this.time - squad.lastFight >= rules.healDelay) {
          for (const member of squad.members) {
            if (member.health > 0) member.health = Math.min(member.maxHealth, member.health + rules.healRate * dt);
          }
        }
      }
      this.shots = this.shots.filter(({ at }) => this.time - at < 0.24);
      if (this.time >= this.volleyAt) {
        this.fight();
        this.volleyAt += rules.volleyInterval;
      }

      this.updateControl(dt);
      this.resolveOutcome();
    }

    resolveOutcome() {
      const { owner, hold } = this.control;
      if (owner === "usa" && hold >= rules.friendlyHold) {
        this.phase = "won";
        this.result = "held";
      } else if (owner === "ger" && hold >= rules.enemyHold) {
        this.phase = "lost";
        this.result = "enemyHeld";
      } else if (!this.friendly.length && this.funds < SkirmishRosters.usa.price.value) {
        this.phase = "lost";
        this.result = "depleted";
      } else if (this.time >= rules.timeLimit) {
        this.phase = "lost";
        this.result = "expired";
      }
    }
  }

  return { Battle, rules, memberPoint };
})();

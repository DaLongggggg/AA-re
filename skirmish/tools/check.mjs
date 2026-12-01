import assert from "node:assert/strict";
import { readFile, access } from "node:fs/promises";
import { resolve } from "node:path";
import { runInNewContext } from "node:vm";

const site = new URL("../", import.meta.url);
const unpack = process.argv[2] && resolve(process.argv[2]);
const load = (name) => readFile(new URL(name, site), "utf8");
const html = await load("index.html");
for (const [, path] of html.matchAll(/\s(?:src|href)="([^"]+)"/g)) {
  assert.match(path, /^(?:[a-z]+\/)*[a-z-]+\.(?:js|css)$/);
  await access(new URL(path, site));
}
const relief = html.match(/\bdata-relief-src="([^"]*)"/);
assert(relief, "Missing optional relief attribute");
const reliefPath = relief[1].trim();
if (reliefPath) {
  assert(!/^(?:[a-z][a-z\d+.-]*:|[/\\])/i.test(reliefPath), "Use a relative relief path");
  await access(new URL(reliefPath, site));
}

const source = await Promise.all(["data/rosters.js", "map.js", "battle.js"].map(load));
const context = runInNewContext(source.join("\n") +
  "\n({ rosters: SkirmishRosters, map: SkirmishMap, ...SkirmishBattle })");
const { rosters, map, Battle, rules, memberPoint } = context;

for (const [side, roster] of Object.entries(rosters)) {
  assert.equal(roster.regimentId, "regiment_" + side + "_infantry");
  assert.equal(roster.price.value, 50);
  assert.equal(roster.price.field, "money");
  assert.equal(roster.slotField, "element_IDS");
  assert.deepEqual(Array.from(roster.slots, ({ role }) => role),
    ["rifle", "rifle", "rifle", "rifle", "machine-gun", "officer"]);
  assert.deepEqual(Array.from(roster.slots, ({ unit }) => unit), [
    ...Array(4).fill(side + "_infantry"), side + "_infantry_mg", side + "_infantry_co",
  ]);
  if (unpack) {
    const [sourceFile, sourceLine] = roster.price.source.split(":");
    const lines = (await readFile(resolve(unpack, "raw", "Data", sourceFile), "utf8")).split(/\r?\n/);
    assert.equal(lines[Number(sourceLine) - 1].trim().toLowerCase(),
      "money = " + roster.price.value);
    for (const slot of roster.slots) {
      const [file, line] = slot.source.split(":");
      assert.equal(file, sourceFile);
      assert.equal(lines[Number(line) - 1].trim(), roster.slotField + " = " + slot.unit);
    }
    for (const [unit, reference] of Object.entries(roster.units)) {
      const [file, line] = reference.source.split(":");
      const lines = (await readFile(resolve(unpack, "raw", "Data", file), "utf8")).split(/\r?\n/);
      assert.match(lines[Number(line) - 1].trim(), /^IDS\s*=/i);
      assert.equal(lines[Number(line) - 1].split("=")[1].trim(), unit);
    }
  }
}

assert.equal(map.clearLine(map.start, map.objective), false);
const approach = map.route(map.start, map.objective);
assert(approach.steps.length > 1);
assert.equal(map.distance(approach.destination, map.objective), 0);
const blockedOrder = map.route(map.start, { x: 380, y: 470 });
assert(blockedOrder.corrected);
assert(!map.blocked(blockedOrder.destination));

function advance(battle, seconds, inspect = () => {}) {
  const frames = Math.round(seconds / rules.step);
  for (let frame = 0; frame < frames && battle.phase === "running"; frame++) {
    battle.tick(rules.step);
    inspect(battle);
  }
}

const battle = new Battle();
assert.equal(battle.friendly.length, 1);
assert.equal(battle.recruit(), null);
battle.start();
assert.equal(battle.recruit().members.length, 6);
assert.equal(battle.funds, 50);
assert.equal(battle.recruit().members.length, 6);
assert.equal(battle.funds, 0);
assert.equal(battle.recruit(), null);
const ordered = battle.order(new Set(battle.friendly.map(({ id }) => id)), map.objective);
assert.equal(ordered.length, 3);
assert(ordered.some(({ steps }) => steps.length > 1));
for (const route of ordered) assert(map.distance(route.destination, map.objective) <= map.objective.radius);

let contested = false;
let losses = false;
let interruptedHold = false;
let previousHold = 0;
advance(battle, 210, (state) => {
  for (const squad of state.squads) {
    assert(!map.blocked(squad));
    squad.members.forEach((_, index) => assert(!map.blocked(memberPoint(squad, index), 0)));
  }
  if (state.control.presence === "contested") {
    contested = true;
    if (state.control.owner === "usa" && previousHold > 0 && state.control.hold === 0) interruptedHold = true;
  }
  if (state.friendly.some((squad) => squad.members.some((member) => member.health === 0))) losses = true;
  previousHold = state.control.hold;
});
assert.equal(battle.phase, "won");
assert(battle.control.hold >= rules.friendlyHold);
assert(contested && interruptedHold && losses);
assert.equal(battle.reservesSent, 1);

const solo = new Battle();
solo.start();
solo.order(new Set([solo.friendly[0].id]), map.objective);
advance(solo, 210);
assert.equal(solo.phase, "lost");
assert.equal(solo.friendly.length, 0);
assert.equal(solo.result, "enemyHeld");

const idle = new Battle();
idle.start();
advance(idle, 210);
assert.equal(idle.phase, "lost");
assert.equal(idle.result, "enemyHeld");
assert.equal(idle.friendly.length, 1);

const retreat = new Battle();
retreat.start();
const [scout] = retreat.friendly;
retreat.order(new Set([scout.id]), map.objective);
advance(retreat, 17);
assert(scout.members.some(({ health }) => health === 0));
retreat.order(new Set([scout.id]), map.hq);
advance(retreat, 25);
assert(retreat.friendly.includes(scout));
assert(map.distance(scout, map.hq) < 1);
assert(scout.members.some(({ health }) => health === 0));
assert(scout.members.filter(({ health }) => health > 0).every(({ health, maxHealth }) => health === maxHealth));

console.log("Passed static links, both rosters" + (unpack ? " and TGI fields" : "") +
  ", formation clearance, recruitment, retreat and healing, contested hold, normal win and loss.");

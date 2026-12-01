(() => {
  const map = SkirmishMap;
  const { Battle, rules } = SkirmishBattle;
  const get = (id) => document.getElementById(id);
  const canvas = get("battle-map");
  const stage = get("map-stage");
  const dialog = get("guide");
  const selected = new Set();
  const squadRows = new Map();
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const coarsePointer = matchMedia("(pointer: coarse)");
  const fee = SkirmishRosters.usa.price.value;
  const roleNames = { rifle: "普通兵", "machine-gun": "机枪手", officer: "指挥官" };
  const sideNames = { usa: "美军", ger: "德军" };
  const phaseNames = { ready: "待命", running: "交战中", won: "获胜", lost: "失败" };
  const radioText = {
    start: () => "行动开始，步兵队已在师部外集结。",
    recruited: (number) => "第 " + number + " 队已就位。",
    reserve: () => "东侧道路出现德军增援。",
    contested: () => "双方进入广场，守点计时重新计算。",
    captured: (side) => sideNames[side] + "已夺取镇心广场。",
    friendlyLost: (number) => "我方第 " + number + " 队失去作战能力。",
    enemyLost: (number) => "德军第 " + number + " 队退出战斗。",
  };
  const resultText = {
    held: "美军控制镇心广场，并连续守住了 " + rules.friendlyHold + " 秒。",
    enemyHeld: "德军连续守住镇心广场 " + rules.enemyHold + " 秒。",
    depleted: "我方步兵队全部失去作战能力，师部资金不足以招募。",
    expired: "行动时间已用尽，我方未能持续控制广场。",
  };

  let battle = new Battle();
  let learned = { selected: false, recruited: false, ordered: false };
  let gesture = null;
  let feedbackUntil = 0;
  let previousTime;
  let accumulator = 0;
  let lastSync = -Infinity;
  let lastPhase;
  let dirty = true;
  const board = new SkirmishBoard(canvas, () => { dirty = true; });

  function setText(element, value) {
    if (element.textContent !== value) element.textContent = value;
  }

  function clockFormat(seconds) {
    const parts = [Math.floor(seconds / 60), seconds % 60];
    return parts.map((part) => String(part).padStart(2, "0")).join(":");
  }

  function buildSources() {
    for (const [side, roster] of Object.entries(SkirmishRosters)) {
      const section = document.createElement("div");
      const title = document.createElement("p");
      title.textContent = sideNames[side] + "标准步兵团";
      const source = document.createElement("code");
      source.textContent = roster.parsed;
      const price = document.createElement("code");
      price.textContent = roster.price.field + " = " + roster.price.value + "　" + roster.price.source;
      section.append(title, source, price);
      roster.slots.forEach((slot, index) => {
        const line = document.createElement("code");
        line.textContent = (index + 1) + "　" + roster.slotField + " = " + slot.unit + "　" + slot.source;
        section.append(line);
      });
      get("source-reference").append(section);
    }
  }

  function createRow(squad) {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button squad";
    const caption = document.createElement("span");
    caption.className = "squad-caption";
    caption.append("第 " + squad.number + " 队");
    const state = document.createElement("span");
    state.className = "squad-state";
    caption.append(state);
    const markers = document.createElement("span");
    markers.className = "squad-members";
    const slots = squad.members.map(({ role }) => {
      const marker = document.createElement("i");
      marker.className = "member " + role;
      marker.setAttribute("aria-hidden", "true");
      markers.append(marker);
      return marker;
    });
    const count = document.createElement("span");
    count.className = "squad-count";
    button.append(caption, markers, count);
    button.addEventListener("click", () => selectSquad(squad.id, true));
    row.append(button);
    get("squad-list").append(row);
    const view = { row, button, slots, count, state };
    squadRows.set(squad.id, view);
    return view;
  }

  function squadState(squad) {
    if (squad.path.length) return "行进";
    if (battle.time - squad.lastFight < 1) return "交战";
    if (map.distance(squad, map.hq) <= map.hq.radius &&
        squad.members.some(({ health, maxHealth }) => health > 0 && health < maxHealth)) return "补给";
    return "待命";
  }

  function syncRoster(friendly) {
    const ids = new Set(friendly.map((squad) => squad.id));
    for (const [id, view] of squadRows) {
      if (ids.has(id)) continue;
      view.row.remove();
      squadRows.delete(id);
      selected.delete(id);
    }

    for (const squad of friendly) {
      const { button, slots, count, state } = squadRows.get(squad.id) || createRow(squad);
      const healthLabels = squad.members.map((member, index) => {
        const health = member.health > 0 ? Math.ceil(member.health) : 0;
        const healthState = health === 0 ? "lost" : member.health < member.maxHealth ? "hurt" : "full";
        const label = roleNames[member.role] + " " + (index + 1) + "　" +
          (health ? "体力 " + health + "/" + member.maxHealth : "伤亡");
        slots[index].dataset.health = healthState;
        slots[index].title = label;
        return label;
      });
      const alive = squad.members.filter(({ health }) => health > 0).length;
      const stateLabel = squadState(squad);
      setText(count, alive + " / " + squad.members.length);
      setText(state, stateLabel);
      button.setAttribute("aria-pressed", String(selected.has(squad.id)));
      button.setAttribute("aria-label",
        "第 " + squad.number + " 队，" + stateLabel + "，" + alive + " 人，" + healthLabels.join("，"));
      button.disabled = battle.phase !== "running";
    }
    get("empty-roster").hidden = friendly.length > 0;
  }

  function syncControl() {
    const state = battle.control;
    let label = "中立";
    let side = "";
    if (state.presence === "contested") {
      label = "双方争夺中";
      side = "contested";
    } else if (state.claiming) {
      side = state.claiming;
      label = sideNames[side] + "夺取中 " + Math.floor(state.capture) + "/" + rules.captureTime;
    } else if (state.owner) {
      side = state.owner;
      label = sideNames[side] + (state.presence === "empty" ? "占领，未驻防" : "守点中");
    }
    const labelElement = get("control-state");
    labelElement.dataset.side = side;
    setText(labelElement, label);
    for (const [id, faction, goal] of [
      ["friendly", "usa", rules.friendlyHold], ["enemy", "ger", rules.enemyHold],
    ]) {
      const value = state.owner === faction ? Math.min(goal, state.hold) : 0;
      const progress = get(id + "-progress");
      progress.value = value;
      setText(get(id + "-hold-time"), Math.floor(value + 0.000001) + " / " + goal + " 秒");
    }
  }

  function nextInstruction() {
    if (battle.phase === "ready") return "行动开始前，可先查看战场说明。";
    if (battle.phase !== "running") return resultText[battle.result];
    if (!battle.friendly.length) return "到师部招募步兵队，恢复战力。";
    if (!learned.selected) return "先点选蓝色步兵，查看队伍成员。";
    if (!learned.recruited && !learned.ordered) return "从师部招募增援，一队难以单独夺点。";
    if (!learned.ordered) {
      return coarsePointer.matches ? "点选更多蓝色步兵，再点广场下令。" : "框选步兵队，右键点广场下令。";
    }
    if (battle.control.presence === "contested") return "双方正在争夺，等德军退出后再守点。";
    if (battle.control.owner === "usa") return "保持步兵在圈内，留意东侧反击。";
    return "队伍会绕开林地与建筑，接敌后自动交战。";
  }

  function syncBriefing() {
    const { phase } = battle;
    stage.dataset.phase = phase;
    get("phase-label").dataset.phase = phase;
    get("briefing").hidden = phase === "running";
    setText(get("phase-label"), phaseNames[phase]);
    get("reset-battle").disabled = phase === "ready";
    const action = get("brief-action");
    action.disabled = false;
    if (phase === "ready") {
      setText(get("brief-title"), "夺取镇心广场");
      setText(get("brief-description"), "从西南师部调动步兵，夺取广场并守住 " + rules.friendlyHold + " 秒。");
      setText(action, "开始指挥");
    } else if (phase === "won" || phase === "lost") {
      setText(get("brief-title"), phase === "won" ? "行动胜利" : "行动失败");
      setText(get("brief-description"), resultText[battle.result]);
      setText(action, "再打一局");
      action.focus();
    }
    lastPhase = phase;
  }

  function sync() {
    const seconds = Math.floor(battle.time + 0.000001);
    const clock = get("clock");
    clock.dateTime = "PT" + seconds + "S";
    setText(clock, clockFormat(seconds));
    setText(get("funds"), String(battle.funds));
    if (lastPhase !== battle.phase) syncBriefing();
    const friendly = battle.friendly;
    syncRoster(friendly);
    syncControl();
    const recruitStatus = battle.recruitStatus();
    get("recruit").disabled = typeof recruitStatus === "string";
    const recruitHint = {
      funds: "资金不足，每 " + rules.incomeInterval + " 秒获得 " + rules.income + " 资金。",
      capacity: "已达 " + rules.maxSquads + " 队上限。",
      space: "集结区已满，请先调走一队。",
    };
    setText(get("recruit-hint"), recruitHint[recruitStatus] ||
      "每 " + rules.incomeInterval + " 秒获得 " + rules.income + " 资金。");
    get("select-all").disabled = battle.phase !== "running" || friendly.length === 0;
    get("move-objective").disabled = get("move-hq").disabled = battle.phase !== "running" || !selected.size;
    setText(get("next-action"), nextInstruction());
    const report = battle.events.at(-1);
    setText(get("radio-log"), report ? radioText[report.type](report.detail) : "等待指挥。");
    get("order-feedback").hidden = battle.phase !== "running" || battle.time >= feedbackUntil;
  }

  function refresh() {
    dirty = true;
    sync();
  }

  function feedback(text) {
    setText(get("order-feedback"), text);
    feedbackUntil = battle.time + 4;
  }

  function selectSquad(id, toggle) {
    if (battle.phase !== "running") return;
    if (!toggle) selected.clear();
    if (toggle && selected.has(id)) selected.delete(id);
    else selected.add(id);
    if (selected.size) learned.selected = true;
    refresh();
  }

  function selectAll() {
    if (battle.phase !== "running") return;
    battle.friendly.forEach(({ id }) => selected.add(id));
    if (selected.size) learned.selected = true;
    refresh();
  }

  function recruit() {
    if (!battle.recruit()) return;
    learned.recruited = true;
    refresh();
  }

  function moveTo(point) {
    if (battle.phase !== "running" || !selected.size) return;
    const routes = battle.order(selected, point);
    if (!routes.length) {
      feedback("队伍无法到达该处。");
    } else {
      learned.ordered = true;
      const note = map.blocked(point) ? "已改至障碍边缘。" :
        routes.some(({ steps }) => steps.length > 1) ? "将绕开障碍。" : "正在移动。";
      feedback(routes.length + " 支步兵队" + note);
    }
    refresh();
  }

  function mapPoint(event) {
    const bounds = canvas.getBoundingClientRect();
    return {
      x: (event.clientX - bounds.left) * map.width / bounds.width,
      y: (event.clientY - bounds.top) * map.height / bounds.height,
    };
  }

  function pointerMoved(event) {
    return Math.hypot(event.clientX - gesture.x, event.clientY - gesture.y) >= 7;
  }

  function hitSquad(point, touch) {
    const maxDistance = Math.max(34, (touch ? 19 : 12) * map.width / canvas.clientWidth);
    let hit;
    let hitDistance = maxDistance;
    for (const squad of battle.friendly) {
      const badge = { x: squad.x, y: squad.y - 34 };
      const distance = Math.min(map.distance(point, squad), map.distance(point, badge));
      if (distance < hitDistance) {
        hit = squad;
        hitDistance = distance;
      }
    }
    return hit;
  }

  function selectArea(start, end, add) {
    if (!add) selected.clear();
    for (const squad of battle.friendly) {
      if (squad.x >= Math.min(start.x, end.x) && squad.x <= Math.max(start.x, end.x) &&
          squad.y >= Math.min(start.y, end.y) && squad.y <= Math.max(start.y, end.y)) selected.add(squad.id);
    }
    if (selected.size) learned.selected = true;
    refresh();
  }

  canvas.addEventListener("contextmenu", (event) => event.preventDefault());
  canvas.addEventListener("pointerdown", (event) => {
    if (battle.phase !== "running" || !event.isPrimary) return;
    const start = mapPoint(event);
    if (event.button === 2) {
      event.preventDefault();
      moveTo(start);
      return;
    }
    if (event.button !== 0) return;
    gesture = { id: event.pointerId, start, end: start, x: event.clientX, y: event.clientY,
      touch: event.pointerType !== "mouse", add: event.shiftKey, dragging: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!gesture || event.pointerId !== gesture.id) return;
    if (!gesture.dragging && !pointerMoved(event)) return;
    gesture.dragging = true;
    gesture.end = mapPoint(event);
    dirty = true;
  });
  canvas.addEventListener("pointerup", (event) => {
    if (!gesture || event.pointerId !== gesture.id) return;
    const { start, touch, add } = gesture;
    const dragging = gesture.dragging || pointerMoved(event);
    const end = mapPoint(event);
    gesture = null;
    dirty = true;
    if (dragging && !touch) selectArea(start, end, add);
    if (dragging) return;
    const squad = hitSquad(end, touch);
    if (squad) selectSquad(squad.id, touch || add);
    else if (touch) moveTo(end);
    else if (!add) {
      selected.clear();
      refresh();
    }
  });
  function cancelGesture(event) {
    if (gesture?.id !== event.pointerId) return;
    gesture = null;
    dirty = true;
  }
  canvas.addEventListener("pointercancel", cancelGesture);
  canvas.addEventListener("lostpointercapture", cancelGesture);

  function restart() {
    battle = new Battle();
    selected.clear();
    learned = { selected: false, recruited: false, ordered: false };
    gesture = null;
    feedbackUntil = 0;
    accumulator = 0;
    previousTime = undefined;
    lastPhase = undefined;
    refresh();
  }

  get("brief-action").addEventListener("click", (event) => {
    if (battle.phase === "won" || battle.phase === "lost") restart();
    battle.start();
    previousTime = undefined;
    refresh();
    if (event.detail === 0) get("recruit").focus();
  });
  get("reset-battle").addEventListener("click", () => {
    restart();
    get("brief-action").focus();
  });
  get("open-guide").addEventListener("click", () => {
    dialog.showModal();
    previousTime = undefined;
  });
  dialog.addEventListener("close", () => { previousTime = undefined; });
  get("recruit").addEventListener("click", recruit);
  get("select-all").addEventListener("click", selectAll);
  get("move-objective").addEventListener("click", () => moveTo(map.objective));
  get("move-hq").addEventListener("click", () => moveTo(map.hq));
  document.addEventListener("keydown", (event) => {
    if (dialog.open || event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key.toLowerCase() === "r") recruit();
  });
  document.addEventListener("visibilitychange", () => { previousTime = undefined; });

  function updateMapHint() {
    setText(get("map-hint"), coarsePointer.matches ?
      "点蓝色步兵选队，再点地面移动。也可用清单全选。" : "左键点选或拖框，右键移动。Shift 追加选择。");
    refresh();
  }
  coarsePointer.addEventListener("change", updateMapHint);
  reducedMotion.addEventListener("change", () => { dirty = true; });
  new ResizeObserver(() => { dirty = true; }).observe(canvas);
  setText(get("recruit-price"), String(fee));
  get("friendly-progress").max = rules.friendlyHold;
  get("enemy-progress").max = rules.enemyHold;
  buildSources();
  updateMapHint();

  function frame(now) {
    const elapsed = previousTime === undefined ? 0 : Math.min(0.15, (now - previousTime) / 1000);
    previousTime = now;
    if (battle.phase === "running" && !document.hidden && !dialog.open) {
      accumulator += elapsed;
      while (accumulator >= rules.step && battle.phase === "running") {
        battle.tick(rules.step);
        accumulator -= rules.step;
        dirty = true;
      }
    } else {
      accumulator = 0;
    }

    if (lastPhase !== battle.phase || (battle.phase === "running" && now - lastSync >= 95)) {
      sync();
      lastSync = now;
    }
    if (dirty) {
      const dragBox = gesture?.dragging && !gesture.touch ? gesture : null;
      board.draw(battle, selected, dragBox, reducedMotion.matches);
      dirty = false;
    }
    requestAnimationFrame(frame);
  }

  requestAnimationFrame(frame);
})();

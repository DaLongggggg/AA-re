import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { mkdtemp, mkdir, readFile, realpath, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, extname, isAbsolute, join, relative, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const browser = process.argv[2] || process.env.SKIRMISH_BROWSER ||
  "C:/Program Files/Google/Chrome/Application/chrome.exe";
const profile = await mkdtemp(join(tmpdir(), "saint-lo-browser-"));
const site = new URL("../", import.meta.url);
const fixture = new Map();
for (const name of ["index.html", "styles.css", "app.js", "battle.js", "board.js", "map.js", "data/rosters.js"]) {
  fixture.set(name, await readFile(new URL(name, site), "utf8"));
}
const relief = '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120">' +
  '<rect width="120" height="120" fill="#353535"/><path d="M0 43L120 68 120 92 0 67Z" fill="#eee"/></svg>';
const prefix = "/aa-re/skirmish/";
const artTypes = { ".png": "image/png", ".webp": "image/webp", ".avif": "image/avif",
  ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml",
  ".bmp": "image/bmp" };
const plainAttribute = /\bdata-relief-src="([^"]*)"/;
const normalIndex = fixture.get("index.html");
const setting = normalIndex.match(plainAttribute)[1].trim();
const baselineIndex = normalIndex.replace(plainAttribute, 'data-relief-src=""');
const configuredIndex = normalIndex.replace(plainAttribute, 'data-relief-src="qa-relief.svg"');
let normalRelief;
if (setting) {
  assert(!/^(?:[a-z][a-z\d+.-]*:|[/\\])/i.test(setting), "Use a relative relief path");
  const root = await realpath(fileURLToPath(new URL("../", site)));
  const resolved = await realpath(fileURLToPath(new URL(setting, site)));
  const pathFromRoot = relative(root, resolved);
  assert(pathFromRoot && pathFromRoot !== ".." && !pathFromRoot.startsWith(".." + sep) &&
    !isAbsolute(pathFromRoot), "Relief must be inside the checkout");
  const type = artTypes[extname(resolved).toLowerCase()];
  assert(type, "Unsupported test-server image format");
  normalRelief = {
    pathname: new URL(setting, "http://localhost" + prefix).pathname,
    type,
    bytes: await readFile(resolved),
  };
}
const configuredSite = join(profile, "configured");
for (const [name, content] of [...fixture, ["qa-relief.svg", relief]]) {
  const output = join(configuredSite, name);
  await mkdir(dirname(output), { recursive: true });
  await writeFile(output, name === "index.html" ? configuredIndex : content);
}

const server = createServer((request, response) => {
  const url = new URL(request.url, "http://localhost");
  const name = url.pathname.slice(prefix.length) || "index.html";
  if (url.pathname === normalRelief?.pathname) {
    return response.writeHead(200, { "Content-Type": normalRelief.type }).end(normalRelief.bytes);
  }
  if (url.pathname === "/favicon.ico") return response.writeHead(204).end();
  if (!url.pathname.startsWith(prefix) || (name !== "qa-relief.svg" && !fixture.has(name))) {
    return response.writeHead(404).end();
  }
  const types = { html: "text/html; charset=utf-8", js: "text/javascript; charset=utf-8",
    css: "text/css; charset=utf-8", svg: "image/svg+xml" };
  let content = fixture.get(name);
  if (name === "index.html" && url.searchParams.has("relief")) content = configuredIndex;
  if (name === "index.html" && url.searchParams.has("plain")) content = baselineIndex;
  if (name === "qa-relief.svg") content = relief;
  response.writeHead(200, { "Content-Type": types[name.split(".").at(-1)] });
  response.end(content);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const nested = "http://127.0.0.1:" + server.address().port + prefix;
const child = spawn(browser, [
  "--headless", "--disable-background-networking", "--disable-component-update",
  "--disable-extensions", "--disable-default-apps", "--disable-sync", "--no-first-run",
  "--no-default-browser-check", "--remote-debugging-port=0", "--user-data-dir=" + profile,
  "about:blank",
], { stdio: "ignore", windowsHide: true });
let launchError;
child.on("error", (error) => { launchError = error; });

async function until(probe, description) {
  const deadline = Date.now() + 12000;
  let previousError;
  while (Date.now() < deadline) {
    if (launchError) throw launchError;
    try {
      const value = await probe();
      if (value) return value;
    } catch (error) {
      previousError = error;
    }
    await delay(45);
  }
  throw new Error("Timed out waiting for " + description, { cause: previousError });
}

let socket;
try {
  const portFile = await until(() => readFile(join(profile, "DevToolsActivePort"), "utf8"), "browser startup");
  const debug = "http://127.0.0.1:" + Number(portFile.split("\n")[0]);
  const targets = await (await fetch(debug + "/json/list")).json();
  socket = new WebSocket(targets.find(({ type }) => type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });

  let sequence = 0;
  const pending = new Map();
  const errors = [];
  const requests = [];
  socket.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    if (message.id) {
      const task = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) task.reject(new Error(message.error.message));
      else task.resolve(message.result);
    } else if (message.method === "Runtime.exceptionThrown") {
      const { exceptionDetails } = message.params;
      errors.push(exceptionDetails.exception?.description || exceptionDetails.text);
    } else if (message.method === "Network.requestWillBeSent") {
      requests.push(message.params.request.url);
    }
  });
  socket.addEventListener("close", () => {
    for (const { reject } of pending.values()) reject(new Error("Browser connection closed"));
    pending.clear();
  });

  function send(method, params = {}) {
    const id = ++sequence;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      socket.send(JSON.stringify({ id, method, params }));
    });
  }
  async function evaluate(expression) {
    const result = await send("Runtime.evaluate", { expression, returnByValue: true });
    if (result.exceptionDetails) {
      throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    }
    return result.result.value;
  }
  async function open(url) {
    await send("Page.navigate", { url });
    await until(() => evaluate(
      "location.href === " + JSON.stringify(url) +
      ' && document.readyState === "complete" && document.querySelector("#map-stage").dataset.phase === "ready"',
    ), url);
  }
  async function viewport(width, height, mobile = false) {
    await send("Emulation.setDeviceMetricsOverride", {
      width, height, deviceScaleFactor: mobile ? 2 : 1, mobile,
    });
    await send("Emulation.setTouchEmulationEnabled", { enabled: mobile });
  }

  const state = () => evaluate(`({
    phase: document.querySelector("#map-stage").dataset.phase,
    clock: document.querySelector("#clock").textContent,
    title: document.querySelector("#brief-title").textContent,
    control: document.querySelector("#control-state").textContent,
    funds: Number(document.querySelector("#funds").textContent),
    hold: Number(document.querySelector("#friendly-progress").value),
    feedback: document.querySelector("#order-feedback").textContent,
    selected: document.querySelectorAll('.squad[aria-pressed="true"]').length,
    roster: [...document.querySelectorAll(".squad")].map((row) => ({
      health: [...row.querySelectorAll(".member")].map((member) => member.dataset.health),
      state: row.querySelector(".squad-state").textContent
    }))
  })`);
  const advance = (seconds) => evaluate("window.__advanceSkirmishFrames(" + seconds * 1000 + ")");
  const point = (x, y, scroll = false) => evaluate(`(() => {
    const canvas = document.querySelector("#battle-map");
    if (${scroll}) canvas.scrollIntoView({ block: "center" });
    const rect = canvas.getBoundingClientRect();
    return { x: rect.left + rect.width * ${x} / 1120, y: rect.top + rect.height * ${y} / 720 };
  })()`);
  const elementPoint = (selector) => evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    element.scrollIntoView({ block: "nearest" });
    const rect = element.getBoundingClientRect();
    return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
  })()`);
  async function click(location, button = "left") {
    const where = typeof location === "string" ? await elementPoint(location) : location;
    await send("Input.dispatchMouseEvent", { type: "mousePressed", ...where, button, clickCount: 1 });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", ...where, button, clickCount: 1 });
  }
  async function tap(location) {
    const where = typeof location === "string" ? await elementPoint(location) : location;
    await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ ...where, id: 1 }] });
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  }
  async function frameCapture() {
    return (await send("Page.captureScreenshot", { format: "png" })).data;
  }
  async function reliefPainted(expected) {
    await until(async () => {
      await advance(0.05);
      return evaluate("window.__paintedRelief === " + JSON.stringify(expected));
    }, "relief painted from " + expected);
  }
  const fieldPixel = () => evaluate(`(() => {
    const canvas = document.querySelector("#battle-map");
    return canvas.getContext("2d").getImageData(
      Math.round(canvas.width * 0.72), Math.round(canvas.height * 0.25), 1, 1).data[0];
  })()`);

  await Promise.all([send("Page.enable"), send("Runtime.enable"), send("Network.enable")]);
  await viewport(1440, 900);
  const entry = new URL("index.html", site).href;
  await open(entry);
  await click("#brief-action");
  await until(async () => (await state()).clock === "00:01", "real-time clock");

  await send("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
    let at = 0;
    let pending = [];
    let reliefLayer;
    const drawImage = CanvasRenderingContext2D.prototype.drawImage;
    CanvasRenderingContext2D.prototype.drawImage = function (source, ...args) {
      drawImage.call(this, source, ...args);
      if (source instanceof HTMLImageElement) reliefLayer = { canvas: this.canvas, url: source.currentSrc };
      if (source === reliefLayer?.canvas && this.canvas.id === "battle-map") window.__paintedRelief = reliefLayer.url;
    };
    window.requestAnimationFrame = (callback) => pending.push(callback);
    window.__advanceSkirmishFrames = (duration) => {
      for (let left = duration; left > 0;) {
        const slice = Math.min(100, left);
        const active = pending;
        pending = [];
        at += slice;
        left -= slice;
        for (const draw of active) draw(at);
      }
    };
  })()` });

  await open(entry);
  await advance(0.05);
  if (setting) await reliefPainted(new URL(setting, entry).href);
  if (process.env.SKIRMISH_QA_SCREENSHOTS) {
    await writeFile(join(profile, "desktop-ready.png"), Buffer.from(await frameCapture(), "base64"));
  }
  const fixtureEntry = pathToFileURL(join(configuredSite, "index.html")).href;
  await open(fixtureEntry);
  await reliefPainted(new URL("qa-relief.svg", fixtureEntry).href);

  await open(nested + "?plain");
  await advance(0.05);
  const plainPixel = await fieldPixel();
  if (setting) {
    await open(nested);
    await reliefPainted(new URL(setting, nested).href);
  }
  await open(nested + "?relief");
  await reliefPainted(new URL("qa-relief.svg", nested).href);
  assert((await fieldPixel()) < plainPixel - 35, "Test relief should visibly shade the field");

  await open(entry);
  await advance(0.05);
  await click("#brief-action");
  assert.equal((await state()).phase, "running");
  await click(await point(222, 508));
  assert.equal((await state()).selected, 1);
  await click("#recruit");
  await click("#recruit");
  let view = await state();
  assert.equal(view.funds, 0);
  assert.equal(view.roster.length, 3);
  assert(view.roster.every(({ health }) => health.length === 6 && health.every((value) => value === "full")));

  const from = await point(66, 443);
  const to = await point(259, 621);
  await evaluate(`(() => {
    window.__dragEvents = [];
    for (const type of ["pointerdown", "pointermove", "pointerup", "pointercancel",
      "gotpointercapture", "lostpointercapture"]) {
      document.addEventListener(type, (event) => {
        if (window.__dragEvents.length >= 20) return;
        window.__dragEvents.push([event.type, event.target.id, event.clientX,
          event.clientY, event.button, event.buttons, event.isPrimary]);
      }, { capture: true });
    }
  })()`);
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", ...from });
  await send("Input.dispatchMouseEvent", { type: "mousePressed", ...from, button: "left", clickCount: 1 });
  for (const part of [0.4, 0.7, 1]) {
    const x = from.x + (to.x - from.x) * part;
    const y = from.y + (to.y - from.y) * part;
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, buttons: 1 });
  }
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", ...to, button: "left", clickCount: 1 });
  try {
    await until(async () => (await state()).selected === 3, "three squads after drag selection");
  } catch (error) {
    console.error("Drag events:", JSON.stringify(await evaluate("window.__dragEvents")));
    throw error;
  }
  await evaluate('document.addEventListener("contextmenu", (e) => window.__menuSuppressed = e.defaultPrevented)');
  await click(await point(380, 470), "right");
  assert.match((await state()).feedback, /障碍边缘/);
  assert(await evaluate("window.__menuSuppressed === true"));
  await click(await point(654, 337), "right");
  assert.match((await state()).feedback, /绕开障碍/);
  await advance(1);
  assert((await state()).roster.every(({ state }) => state === "行进"));
  if (process.env.SKIRMISH_QA_SCREENSHOTS) {
    await writeFile(join(profile, "desktop-moving.png"), Buffer.from(await frameCapture(), "base64"));
  }

  await click("#open-guide");
  const paused = (await state()).clock;
  await advance(4);
  assert.equal((await state()).clock, paused);
  await click("#guide button");
  await advance(26);
  view = await state();
  assert.match(view.control, /美军守点/);
  assert(view.hold > 0);
  assert(view.roster.some(({ health }) => health.includes("lost")));
  await advance(10);
  assert.match((await state()).control, /双方争夺/);
  assert.equal((await state()).hold, 0);
  await advance(37);
  assert.equal((await state()).phase, "won");
  assert.equal((await state()).title, "行动胜利");
  const win = (await state()).clock;

  await click("#brief-action");
  view = await state();
  assert.equal(view.phase, "running");
  assert.equal(view.clock, "00:00");
  assert.equal(view.funds, 100);
  assert.equal(view.roster.length, 1);
  assert.equal(view.selected, 0);
  await click(await point(222, 508));
  await click(await point(654, 337), "right");
  await advance(32);
  assert.equal((await state()).roster.length, 0);
  await advance(70);
  assert.equal((await state()).phase, "lost");
  assert.equal((await state()).title, "行动失败");
  const loss = (await state()).clock;
  await click("#reset-battle");
  assert.equal((await state()).phase, "ready");
  assert.equal((await state()).clock, "00:00");

  await viewport(390, 844, true);
  await open(nested);
  assert(await evaluate('innerWidth === 390 && document.body.scrollWidth <= innerWidth && matchMedia("(pointer: coarse)").matches'));
  await tap("#brief-action");
  await tap("#recruit");
  await tap("#recruit");
  await tap(await point(222, 508, true));
  assert.equal((await state()).selected, 1);
  await tap(await point(183, 587));
  assert.equal((await state()).selected, 2);
  await tap(await point(115, 469));
  assert.equal((await state()).selected, 3);
  await tap(await point(654, 337));
  assert.match((await state()).feedback, /绕开障碍/);
  await advance(2);
  assert((await state()).roster.every(({ state }) => state === "行进"));
  if (process.env.SKIRMISH_QA_SCREENSHOTS) {
    await evaluate("window.scrollTo(0, 0)");
    await writeFile(join(profile, "phone-moving.png"), Buffer.from(await frameCapture(), "base64"));
    console.log("QA screenshots: " + profile);
  }
  await advance(76);
  assert.equal((await state()).phase, "won");
  await tap("#brief-action");
  assert.equal((await state()).clock, "00:00");
  assert.equal((await state()).funds, 100);

  assert.deepEqual(errors, []);
  const localOrigin = new URL(nested).origin;
  assert(requests.every((url) => url.startsWith("file:") || new URL(url).origin === localOrigin),
    "Unexpected external page request");
  console.log("Chrome file URL: real clock, point and box selection, right-click, detour, pause, win " +
    win + ", solo defeat " + loss + ", restart.");
  console.log("Chrome nested URL: touch selection, touch movement, win and restart. Relative relief repainted in both modes.");
  if (setting) console.log("Checkout's configured image painted on both the file URL and the nested URL.");
} finally {
  if (socket?.readyState === WebSocket.OPEN) socket.close();
  if (child.exitCode === null) child.kill();
  server.closeAllConnections();
  await new Promise((resolve) => server.close(resolve));
}

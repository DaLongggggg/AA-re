// Exercise the site's plain scripts with a minimal DOM when a browser is unavailable.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const sitePath = path.resolve(__dirname, "..");
const read = (file) => fs.readFileSync(path.join(sitePath, file), "utf8");

function node(tag = "") {
  const children = [];
  const events = new Map();
  const attributes = new Map();
  const element = {
    tag, children, hidden: false, value: "", textContent: "",
    addEventListener(name, listener) { events.set(name, listener); },
    fire(name, values = {}) {
      const event = {
        defaultPrevented: false,
        preventDefault() { this.defaultPrevented = true; },
        ...values,
      };
      events.get(name)(event);
      return event;
    },
    append(...items) { children.push(...items); },
    replaceChildren(...items) { children.splice(0, children.length, ...items); },
    setAttribute(name, value) { attributes.set(name, value); },
    toggleAttribute(name, present) { if (present) attributes.set(name, ""); else attributes.delete(name); },
    hasAttribute(name) { return attributes.has(name); },
    createTHead() { return child("thead"); },
    createTBody() { return child("tbody"); },
    insertRow() { return child("tr"); },
  };
  function child(name) {
    const next = node(name);
    element.append(next);
    return next;
  }
  return element;
}

function execute(all = {}, one = {}, search = "", catalog = false) {
  const document = {
    querySelector: (selector) => one[selector] || null,
    querySelectorAll: (selector) => all[selector] || [],
    createElement: node,
  };
  const sandbox = vm.createContext({ document, window: {}, URLSearchParams, location: { search } });
  if (catalog) vm.runInContext(read("data/catalog.js"), sandbox, { filename: "data/catalog.js" });
  vm.runInContext(read("site.js"), sandbox, { filename: "site.js" });
  return sandbox.window.museumCatalog;
}

function testSearch() {
  const rows = Array.from(read("index.html").matchAll(
    /data-item data-kind="([^"]+)" data-subtype="([^"]+)" data-search="([^"]+)"/g,
  ), ([, kind, subtype, search]) => ({ dataset: { kind, subtype, search }, hidden: false }));
  const groups = [...new Set(rows.map((row) => row.dataset.kind))].map((kind) => ({
    hidden: false,
    querySelector: () => rows.find((row) => row.dataset.kind === kind && !row.hidden),
  }));
  const timeline = node();
  const search = node();
  const status = node();
  const form = node();
  const notice = node();
  const selectors = ["kind", "subtype"].map((match) => ({ ...node(), dataset: { match } }));
  form.querySelector = (selector) => selector === "[data-search-input]" ? search : status;
  form.querySelectorAll = () => selectors;
  const panelChildren = { "[data-controls]": form, "[data-no-results]": notice, ".timelines": timeline };
  const panel = {
    querySelector: (selector) => panelChildren[selector],
    querySelectorAll: (selector) => selector === "[data-item]" ? rows : groups,
  };
  execute({ "[data-filter]": [panel] });
  assert.ok(rows.length && rows.every((row) => !row.hidden));
  assert.equal(form.hidden, false);
  search.value = "Ｅｌ Alamein";
  search.fire("input");
  assert.equal(rows.filter((item) => !item.hidden).length, 2);
  search.value = "阿拉曼";
  selectors[0].value = "axis";
  selectors[0].fire("change");
  assert.equal(rows.filter((item) => !item.hidden).length, 1);
  assert.equal(timeline.hasAttribute("data-single"), true);
  selectors[1].value = "film";
  selectors[1].fire("change");
  assert.equal(notice.hidden, false);
  search.value = "";
  search.fire("input");
  assert.equal(rows.filter((item) => !item.hidden).length, 4);
  assert.match(status.textContent, /^显示 4 \/ /);
  assert.ok(form.fire("submit").defaultPrevented);
}

function testCompare() {
  const form = node();
  const status = node();
  const output = node();
  const values = ["allies01-el-alamein", "2v2-berlin", "axis01-crete", "tutorial01"];
  const selectors = Array.from({ length: values.length }, () => ({
    ...node(), options: ["", ...values].map((value) => ({ value, disabled: false })),
  }));
  form.querySelectorAll = () => selectors;
  const catalog = execute({}, {
    "[data-compare-controls]": form, "[data-compare-status]": status, "#comparison": output,
  }, "?map=" + values[0], true);
  assert.equal(selectors[0].value, values[0]);
  assert.equal(selectors[1].options[1].disabled, true);
  assert.equal(output.hidden, true);
  for (let i = 1; i < values.length; i += 1) selectors[i].value = values[i];
  form.fire("change");
  assert.equal(output.hidden, false);
  const table = output.children[0].children[0];
  const headers = table.children[0].children[0].children;
  const body = table.children[1].children;
  assert.equal(headers.length, 5);
  const berlin = catalog.maps.find((record) => record.id === values[1]);
  assert.equal(headers[2].children[0].href, berlin.url);
  assert.equal(body[1].children[2].textContent, berlin.grid.join(" × "));
  assert.equal(body[3].children[2].textContent, berlin.players);
  assert.match(status.textContent, /4 张地图/);
  form.fire("reset");
  assert.ok(selectors.every((field) => !field.value && field.options.every((option) => !option.disabled)));
  assert.equal(output.hidden, true);
}

function testZoom() {
  const caption = node();
  const picture = node();
  const image = node("img");
  const dialog = node();
  dialog.querySelector = (selector) => selector === "#preview-title" ? caption : picture;
  dialog.showModal = () => { dialog.open = true; };
  const link = node("a");
  link.dataset = { zoom: "地形着色图" };
  link.querySelector = () => ({ cloneNode: () => image });
  execute({ "[data-zoom]": [link] }, { "#map-preview": dialog });
  assert.equal(link.fire("click", { ctrlKey: true }).defaultPrevented, false);
  assert.equal(dialog.open, undefined);
  assert.equal(link.fire("click").defaultPrevented, true);
  assert.equal(caption.textContent, link.dataset.zoom);
  assert.equal(picture.children[0], image);
  assert.equal(dialog.open, true);
}

testSearch();
testCompare();
testZoom();
console.log("Passed DOM logic checks: bilingual search, combined filters, 4-map comparison, map zoom.");

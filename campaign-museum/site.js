"use strict";

function normalize(value) {
  return value.normalize("NFKC").toLowerCase().trim();
}

for (const panel of document.querySelectorAll("[data-filter]")) {
  const form = panel.querySelector("[data-controls]");
  const search = form.querySelector("[data-search-input]");
  const selectors = Array.from(form.querySelectorAll("[data-match]"));
  const rows = Array.from(panel.querySelectorAll("[data-item]"));
  const groups = Array.from(panel.querySelectorAll("[data-item-group]"));
  const status = form.querySelector("[data-result-count]");
  const notice = panel.querySelector("[data-no-results]");
  const timeline = panel.querySelector(".timelines");

  function update() {
    const query = normalize(search.value);
    const terms = query ? query.split(/\s+/) : [];
    let count = 0;
    for (const row of rows) {
      const matches = terms.every((term) => normalize(row.dataset.search).includes(term))
        && selectors.every((select) => !select.value || row.dataset[select.dataset.match] === select.value);
      row.hidden = !matches;
      if (matches) count += 1;
    }
    for (const group of groups) {
      group.hidden = !group.querySelector("[data-item]:not([hidden])");
    }
    timeline?.toggleAttribute("data-single", groups.filter((group) => !group.hidden).length === 1);
    status.textContent = "显示 " + count + " / " + rows.length + " 条";
    notice.hidden = count !== 0;
  }

  form.addEventListener("submit", (event) => event.preventDefault());
  search.addEventListener("input", update);
  for (const select of selectors) select.addEventListener("change", update);
  update();
  form.hidden = false;
}

const preview = document.querySelector("#map-preview");
if (preview && typeof preview.showModal === "function") {
  for (const link of document.querySelectorAll("[data-zoom]")) {
    link.addEventListener("click", (event) => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const image = link.querySelector("img").cloneNode();
      preview.querySelector("#preview-title").textContent = link.dataset.zoom;
      preview.querySelector("[data-preview-image]").replaceChildren(image);
      preview.showModal();
    });
  }
}

function makeCell(tag, value, scope) {
  const element = document.createElement(tag);
  element.textContent = value;
  if (scope) element.scope = scope;
  return element;
}

function renderComparison(maps) {
  const frame = document.createElement("div");
  frame.className = "table-wrap";
  frame.tabIndex = 0;
  frame.setAttribute("role", "region");
  frame.setAttribute("aria-label", "地图数据对比表");
  const table = document.createElement("table");
  const head = table.createTHead().insertRow();
  head.append(makeCell("th", "地图", "col"));
  for (const map of maps) {
    const header = makeCell("th", "", "col");
    const link = document.createElement("a");
    link.href = map.url;
    link.textContent = map.title;
    header.append(link);
    if (map.english) {
      const english = document.createElement("span");
      english.className = "secondary";
      english.lang = "en";
      english.textContent = map.english;
      header.append(english);
    }
    const thumbnail = document.createElement("img");
    thumbnail.src = map.thumbnail;
    thumbnail.alt = map.title + "地形图";
    thumbnail.width = map.grid[0];
    thumbnail.height = map.grid[1];
    thumbnail.loading = "lazy";
    header.append(thumbnail);
    head.append(header);
  }
  const body = table.createTBody();
  for (const [label, key] of [
    ["栏目", "group"],
    ["高度网格", "grid"],
    ["世界边长", "worldSize"],
    ["玩家槽位", "players"],
    ["王国记录", "kingdoms"],
    ["源地图", "ref"],
  ]) {
    const row = body.insertRow();
    row.append(makeCell("th", label, "row"));
    for (const map of maps) {
      const value = key === "grid" ? map.grid.join(" × ") : map[key];
      row.append(makeCell("td", value ?? "—"));
    }
  }
  frame.append(table);
  return frame;
}

const compare = document.querySelector("[data-compare-controls]");
if (compare) {
  const status = document.querySelector("[data-compare-status]");
  const destination = document.querySelector("#comparison");
  const records = window.museumCatalog?.maps;
  status.hidden = false;
  if (!Array.isArray(records)) {
    status.textContent = "— 地图索引无法读取。";
  } else {
    const select = Array.from(compare.querySelectorAll("[data-map-choice]"));
    const catalog = new Map(records.map((map) => [map.id, map]));
    const initial = new URLSearchParams(location.search).get("map");
    select[0].value = catalog.has(initial) ? initial : "";

    function updateComparison() {
      const selected = new Set(select.map((field) => field.value).filter((key) => catalog.has(key)));
      for (const field of select) {
        for (const option of field.options) {
          option.disabled = option.value !== field.value && selected.has(option.value);
        }
      }
      status.textContent = selected.size < 2
        ? "已选择 " + selected.size + " 张地图。选择至少两张查看对比。"
        : "正在对比 " + selected.size + " 张地图。";
      destination.hidden = selected.size < 2;
      if (selected.size < 2) {
        destination.replaceChildren();
      } else {
        destination.replaceChildren(renderComparison(Array.from(selected, (key) => catalog.get(key))));
      }
    }

    compare.addEventListener("change", updateComparison);
    compare.addEventListener("submit", (event) => event.preventDefault());
    compare.addEventListener("reset", (event) => {
      event.preventDefault();
      for (const field of select) field.value = "";
      updateComparison();
    });
    updateComparison();
    compare.hidden = false;
  }
}

"use strict";

(() => {
  const data = window.AACodex;
  if (!data) return;

  const { records, metrics, categories } = data;
  const priceKinds = ["squad", "unit", "construction"];
  const params = new URLSearchParams(location.search);
  const root = document.body.dataset.root;
  const limit = 4;
  const pageSize = 24;
  const saved = history.state ?? {};
  const selectedFrom = Array.isArray(saved.picks) ? saved.picks : params.getAll("pick");
  let selected = [...new Set(selectedFrom)].filter(id => Object.hasOwn(records, id)).slice(0, limit);

  const carry = [...document.querySelectorAll("a[data-carry]")].map(link => [link, link.getAttribute("href")]);
  const compareLinks = document.querySelectorAll("[data-compare-link]");
  const tray = document.querySelector("[data-compare-tray]");
  const trayCount = document.querySelector("[data-tray-count]");
  const trayStatus = document.querySelector("[data-tray-status]");
  const compareContent = document.querySelector("[data-compare-content]");
  const compareStatus = document.querySelector("[data-compare-status]");
  const pickButtons = [...document.querySelectorAll("[data-pick]")];

  function remember(values) {
    history.replaceState({ ...history.state, ...values }, "");
  }

  function withPicks(href) {
    const [base, fragment] = href.split("#", 2);
    const [path, query] = base.split("?", 2);
    const search = new URLSearchParams(query);
    search.delete("pick");
    for (const id of selected) search.append("pick", id);
    return path + (search.size ? `?${search}` : "") + (fragment ? `#${fragment}` : "");
  }

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function recordName(record) {
    const name = record.displayName ?? record.name;
    return name.zh || name.en || name.literal || record.id;
  }

  function compareHeading(record) {
    const heading = element("th");
    heading.scope = "col";
    if (record.icon.path) {
      const picture = element("img");
      picture.src = root + record.icon.path;
      picture.width = record.icon.w;
      picture.height = record.icon.h;
      picture.loading = "lazy";
      picture.decoding = "async";
      picture.alt = "";
      heading.append(picture);
    }
    const link = element("a", recordName(record));
    link.href = withPicks(root + record.href);
    const name = record.displayName ?? record.name;
    if (name.en && name.zh && name.en !== name.zh) {
      const english = element("small", name.en, "original");
      english.lang = "en";
      link.append(english);
    } else if (name.en && !name.zh) {
      link.lang = "en";
    }
    const identifier = element("small");
    identifier.append(element("code", record.id));
    const remove = element("button", "移除", "quiet");
    remove.type = "button";
    remove.dataset.remove = record.id;
    remove.setAttribute("aria-label", `移除 ${recordName(record)}（${record.id}）`);
    heading.append(link, identifier, remove);
    return heading;
  }

  function compareRow(label, entries, value) {
    const row = element("tr");
    const heading = element("th", label, "table-row-heading");
    heading.scope = "row";
    row.append(heading);
    for (const record of entries) {
      const cell = element("td");
      value(cell, record);
      row.append(cell);
    }
    return row;
  }

  function renderComparison() {
    if (!compareContent) return;
    if (selected.length === 0) {
      compareContent.replaceChildren(element("p", "尚未选择档案。可在图鉴列表或条目页加入对比。", "empty-state"));
      return;
    }

    const entries = selected.map(id => records[id]);
    const region = element("div", undefined, "scroll-table compare-table");
    region.tabIndex = 0;
    region.setAttribute("role", "region");
    region.setAttribute("aria-label", "档案对比表，可横向滚动");
    const table = element("table");
    const header = table.createTHead().insertRow();
    const name = element("th", "档案", "table-row-heading");
    name.scope = "col";
    header.append(name, ...entries.map(compareHeading));
    const body = table.createTBody();
    body.append(compareRow("国家", entries, (cell, record) => { cell.textContent = record.countryName; }));
    body.append(compareRow("类别", entries, (cell, record) => { cell.textContent = categories[record.category]; }));
    if (entries.some(record => record.section === "regiment")) {
      body.append(compareRow("成员槽位（有效树）", entries, (cell, record) => { cell.textContent = record.memberCount ?? "—"; }));
    }
    for (const metric of metrics) {
      const forGenerals = metric.key === "experience";
      if (!entries.some(record => (record.section === "general") === forGenerals)) continue;
      const kinds = metric.key === "money" ? priceKinds.filter(kind => entries.some(record => record.priceKind === kind)) : [""];
      for (const kind of kinds) {
        const name = kind ? entries.find(record => record.priceKind === kind).priceLabel : metric.label;
        const label = metric.unit ? `${name}（${metric.unit}）` : name;
        const row = compareRow(label, entries, (cell, record) => {
          const applies = !kind || record.priceKind === kind;
          const stat = applies ? record.stats[metric.key] : undefined;
          cell.className = "numeric";
          cell.textContent = stat ? stat.raw : "—";
          if (stat) {
            const origin = element("small");
            origin.append(element("code", stat.from));
            cell.append(origin);
          } else if (kind && applies) {
            cell.append(element("small", record.priceReason));
          } else {
            cell.setAttribute("title", applies ? "源数据未提供数值" : "该档案不适用此价格口径");
          }
        });
        row.dataset.compareMetric = metric.key;
        if (kind) row.dataset.priceKind = kind;
        body.append(row);
      }
    }
    body.append(compareRow("实例出处", entries, (cell, record) => { cell.append(element("code", record.source)); }));
    region.append(table);
    const clear = element("button", "清空对比", "quiet");
    clear.type = "button";
    clear.dataset.clearCompare = "";
    compareContent.replaceChildren(region, clear);
  }

  function showPicks(message = "") {
    for (const [link, base] of carry) link.setAttribute("href", withPicks(base));
    for (const link of compareLinks) link.textContent = selected.length ? `对比 (${selected.length})` : "对比";
    for (const button of pickButtons) {
      const on = selected.includes(button.dataset.pick);
      const record = records[button.dataset.pick];
      button.hidden = !record;
      if (!record) continue;
      button.setAttribute("aria-pressed", String(on));
      button.setAttribute("aria-label", `${on ? "移除" : "加入对比"} ${recordName(record)}（${record.id}）`);
      button.textContent = on ? "已加入" : "加入对比";
    }

    if (tray && trayCount && trayStatus) {
      tray.hidden = Boolean(compareContent) || selected.length === 0;
      document.body.classList.toggle("has-tray", !tray.hidden);
      trayCount.textContent = `已选 ${selected.length} / ${limit} 项`;
      trayStatus.hidden = !message;
      trayStatus.textContent = message;
    }
    if (compareStatus) compareStatus.textContent = `已选 ${selected.length} / ${limit} 项`;
    renderComparison();
  }

  document.addEventListener("click", event => {
    const button = event.target.closest("button[data-pick], button[data-remove], button[data-clear-compare]");
    if (!button) return;
    const picked = button.dataset.pick;
    const removed = button.dataset.remove;
    const index = selected.indexOf(picked || removed);
    const previous = selected;
    if (button.hasAttribute("data-clear-compare")) {
      selected = [];
    } else if (index !== -1) {
      selected = selected.filter((_, i) => i !== index);
    } else if (picked && selected.length < limit) {
      selected = [...selected, picked];
    } else if (picked) {
      if (trayStatus) {
        trayStatus.hidden = false;
        trayStatus.textContent = "最多可对比 4 项，请先移除一项。";
      }
      return;
    }

    remember({ picks: selected });
    showPicks();
    if (compareContent && (removed || button.hasAttribute("data-clear-compare"))) {
      const remaining = compareContent.querySelectorAll("[data-remove]");
      (remaining[Math.min(index, remaining.length - 1)] || document.querySelector("#compare-heading")).focus();
    } else if (button.hasAttribute("data-clear-compare")) {
      const visible = pickButtons.find(item => previous.includes(item.dataset.pick) && !item.closest("[hidden]"));
      (visible || document.querySelector("#main")).focus();
    }
  });

  function startCatalog() {
    const form = document.querySelector("#filters");
    if (!form) return;
    const grid = document.querySelector("#catalog-grid");
    const noResults = document.querySelector("[data-no-results]");
    const resultCount = document.querySelector("[data-results]");
    const resultHeading = document.querySelector("#results-heading");
    const pagination = document.querySelector(".pagination");
    const prev = pagination.querySelector("[data-page=prev]");
    const next = pagination.querySelector("[data-page=next]");
    const pageLabel = pagination.querySelector("[data-page-label]");
    const search = form.elements.namedItem("q");
    const nation = form.elements.namedItem("nation");
    const category = form.elements.namedItem("category");
    const sort = form.elements.namedItem("sort");
    const view = form.elements.namedItem("view");
    const viewGroup = document.querySelector(".catalog-views");
    const viewButtons = [...viewGroup.querySelectorAll("[data-view]")];
    const controls = [search, nation, category, sort, view];
    const normalize = value => value.normalize("NFKC").toLocaleLowerCase("zh-CN");
    const collator = new Intl.Collator("zh-CN", { sensitivity: "base", numeric: true });
    const entries = [...grid.querySelectorAll("[data-card]")].map((node, originalIndex) => {
      const record = records[node.dataset.card];
      const names = record.searchIds.flatMap(id => Object.values(records[id].name));
      const searchText = normalize([...names, ...record.searchNames, ...record.searchIds, record.countryName, record.country].join(" "));
      return { record, node, searchText, originalIndex };
    });
    let currentPage = Number.isInteger(saved.page) ? saved.page : 1;
    for (const control of controls) {
      control.value = saved.filters?.[control.name] ?? params.get(control.name) ?? "";
      if (control.value === "" && control.tagName === "SELECT") control.selectedIndex = 0;
    }
    if (!viewButtons.some(button => button.dataset.view === view.value)) view.value = "";

    function order(a, b) {
      if (!sort.value) return a.originalIndex - b.originalIndex;
      if (sort.value === "name") {
        return collator.compare(recordName(a.record), recordName(b.record)) || a.originalIndex - b.originalIndex;
      }
      const [key, direction] = sort.value.split("-", 2);
      const left = a.record.stats[key]?.value;
      const right = b.record.stats[key]?.value;
      if (left === undefined || right === undefined) {
        return Number(left === undefined) - Number(right === undefined) || a.originalIndex - b.originalIndex;
      }
      if (key === "money" && a.record.priceKind !== b.record.priceKind) {
        return priceKinds.indexOf(a.record.priceKind) - priceKinds.indexOf(b.record.priceKind);
      }
      return (direction === "asc" ? left - right : right - left) || a.originalIndex - b.originalIndex;
    }

    function refresh() {
      const terms = normalize(search.value).trim().split(/\s+/u).filter(Boolean);
      const scope = view.value || (terms.length || category.value ? "all" : "regiment");
      for (const button of viewButtons) button.setAttribute("aria-pressed", String(button.dataset.view === scope));
      const matching = entries.filter(({ record, searchText }) => (
        (scope === "all" || scope === record.section)
        && (!nation.value || nation.value === record.country)
        && (!category.value || category.value === record.category)
        && terms.every(term => searchText.includes(term))
      )).sort(order);
      const maxPage = Math.max(1, Math.ceil(matching.length / pageSize));
      currentPage = Math.max(1, Math.min(currentPage, maxPage));
      const start = (currentPage - 1) * pageSize;
      const showing = matching.slice(start, start + pageSize);
      for (const { node } of entries) node.hidden = true;
      for (const { node } of showing) {
        node.hidden = false;
        grid.append(node);
      }
      noResults.hidden = matching.length !== 0;
      pagination.hidden = maxPage <= 1;
      prev.disabled = currentPage <= 1;
      next.disabled = currentPage >= maxPage;
      pageLabel.textContent = `${currentPage} / ${maxPage} 页`;
      resultCount.textContent = matching.length
        ? `${matching.length} 条档案，当前显示 ${start + 1}–${start + showing.length} 条`
        : "0 条档案";
      const filters = Object.fromEntries(controls.map(control => [control.name, control.value]));
      remember({ filters, page: currentPage });
    }

    function applyFilters(event) {
      if (event?.isComposing) return;
      currentPage = 1;
      refresh();
    }

    search.addEventListener("input", applyFilters);
    search.addEventListener("compositionend", applyFilters);
    for (const input of [nation, sort]) input.addEventListener("change", applyFilters);
    category.addEventListener("change", event => {
      if (view.value && view.value !== "all" && category.value &&
          !entries.some(({ record }) => record.section === view.value && record.category === category.value)) {
        view.value = "";
      }
      applyFilters(event);
    });
    for (const button of viewButtons) button.addEventListener("click", () => {
      view.value = button.dataset.view;
      if (view.value !== "all" && !entries.some(({ record }) => record.section === view.value && record.category === category.value)) {
        category.value = "";
      }
      applyFilters();
    });
    form.addEventListener("submit", event => { event.preventDefault(); applyFilters(); });
    form.addEventListener("reset", event => {
      event.preventDefault();
      for (const input of controls) input.value = "";
      applyFilters();
    });
    for (const [button, step] of [[prev, -1], [next, 1]]) {
      button.addEventListener("click", () => {
        currentPage += step;
        refresh();
        resultHeading.focus();
      });
    }
    refresh();
    viewGroup.hidden = false;
    form.hidden = false;
  }

  showPicks();
  startCatalog();
})();

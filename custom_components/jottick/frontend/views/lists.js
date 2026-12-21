import { h, flatten, isDone, dueState, formatDate, formatTime, recurringSummary, todayStr, ordinal, MONTHS } from "../lib.js";
import { reminderForm } from "./shared.js";

const KIND = {
  checklist: { collection: "checklists", idKey: "checklist_id", noun: "list", nouns: "lists", title: "Lists", create: "create_checklist", del: "delete_checklist", rename: "update_checklist", add: "add_checklist_item", delItem: "delete_checklist_item", update: "update_checklist_item", setDue: "set_checklist_item_due_date", clearDue: "clear_checklist_item_due_date", dup: "duplicate_checklist", path: "lists" },
  task: { collection: "tasks", idKey: "task_id", noun: "task list", nouns: "task lists", title: "Tasks", create: "create_task", del: "delete_task", rename: "update_task", add: "add_task_item", delItem: "delete_task_item", update: "update_task_item", setDue: "set_task_item_due_date", clearDue: "clear_task_item_due_date", dup: "duplicate_task", path: "tasks" },
};

export const pointsOn = (app, kind) => app.setting("points_enabled", true) && app.setting(kind === "task" ? "points_show_on_tasks" : "points_show_on_lists", true);
export const itemPoints = (item, app, kind) => Number(item.points) || Number(app.setting(kind === "task" ? "points_default_task_item" : "points_default_list_item", 0)) || 0;

const PRESETS = [
  ["", "Pick a preset"],
  ["05:00", "Once a day at 5 AM"],
  ["06:00", "Once a day at 6 AM"],
  ["07:00", "Once a day at 7 AM"],
  ["08:00", "Once a day at 8 AM"],
  ["09:00", "Once a day at 9 AM"],
  ["12:00", "Once a day at noon"],
  ["18:00", "Once a day at 6 PM"],
  ["21:00", "Once a day at 9 PM"],
  ["00:00", "Once a day at midnight"],
  ["06:00, 18:00", "Twice a day, 6 AM and 6 PM"],
  ["07:00, 19:00", "Twice a day, 7 AM and 7 PM"],
  ["08:00, 20:00", "Twice a day, 8 AM and 8 PM"],
  ["09:00, 21:00", "Twice a day, 9 AM and 9 PM"],
  ["00:00, 12:00", "Twice a day, midnight and noon"],
  ["06:00, 12:00, 18:00", "Three times a day, 6, 12 and 6"],
  ["07:00, 13:00, 19:00", "Three times a day, 7, 1 and 7"],
  ["08:00, 13:00, 20:00", "Three times a day, 8, 1 and 8"],
  ["08:00, 14:00, 20:00", "Three times a day, 8, 2 and 8"],
  ["09:00, 15:00, 21:00", "Three times a day, 9, 3 and 9"],
  ["00:00, 08:00, 16:00", "Every 8 hours"],
  ["00:00, 06:00, 12:00, 18:00", "Every 6 hours"],
  ["00:00, 04:00, 08:00, 12:00, 16:00, 20:00", "Every 4 hours"],
  ["00:00, 03:00, 06:00, 09:00, 12:00, 15:00, 18:00, 21:00", "Every 3 hours"],
];

const FILTERS = [
  { id: "all", label: "All" },
  { id: "open", label: "Open" },
  { id: "today", label: "Due today" },
  { id: "overdue", label: "Overdue" },
  { id: "mine", label: "Mine" },
];

export function renderLists(app, kind) {
  const k = KIND[kind];
  const parents = app.data[k.collection] || [];
  app.ui.selected = app.ui.selected || {};
  const routeId = app.subpath[0];
  if (routeId && parents.some((p) => p.id === routeId)) app.ui.selected[kind] = routeId;
  let selected = parents.find((p) => p.id === app.ui.selected[kind]) || parents[0];

  const createParent = async () => {
    const values = await app.form({ title: `New ${k.noun}`, fields: [{ name: "title", label: "Name", required: true, maxlength: 200 }], submitText: "Create" });
    if (!values) return;
    const created = await app.call(k.create, { title: values.title.trim() });
    if (created && created.id) {
      app.ui.selected[kind] = created.id;
      app.saveUi();
      app.go(`${k.path}/${created.id}`);
    }
  };

  if (!parents.length) {
    return h(
      "div",
      { class: "wrap" },
      h("div", { class: "empty" }, h("h2", null, `No ${k.nouns} yet`), h("p", null, kind === "task" ? "Task lists have statuses and a board view." : "Lists are for groceries, chores, packing and anything you check off."), h("button", { class: "btn primary", onClick: createParent }, `New ${k.noun}`))
    );
  }

  const side = h(
    "div",
    { class: app.narrow ? "scroller" : "side-list", role: "navigation", "aria-label": k.title },
    parents.map((p) => {
      const flat = flatten(p.items);
      const open = flat.filter((f) => !isDone(f.item, kind)).length;
      const overdue = flat.some((f) => dueState(f.item, kind) === "overdue");
      return app.narrow
        ? h("button", { class: `chip ${p.id === selected.id ? "active" : ""}`, onClick: () => { app.ui.selected[kind] = p.id; app.saveUi(); app.go(`${k.path}/${p.id}`); } }, p.title, overdue ? " !" : "", open ? ` ${open}` : "")
        : h(
            "button",
            { class: `side-item ${p.id === selected.id ? "active" : ""}`, "aria-current": p.id === selected.id ? "true" : null, onClick: () => { app.ui.selected[kind] = p.id; app.saveUi(); app.go(`${k.path}/${p.id}`); } },
            h("span", null, p.title),
            overdue ? h("span", { class: "badge overdue", title: "Has overdue items" }, "!") : null,
            h("span", { class: "count" }, open)
          );
    }),
    h("button", { class: app.narrow ? "chip" : "side-item", onClick: createParent }, `+ New ${k.noun}`)
  );

  const detail = renderParent(app, kind, selected);
  const late = parents.map((p) => ({ p, n: flatten(p.items).filter((f) => dueState(f.item, kind) === "overdue").length })).filter((x) => x.n);
  const lateTotal = late.reduce((a, x) => a + x.n, 0);
  const banner = lateTotal
    ? h(
        "div",
        { class: "banner row overdue-banner", role: "status" },
        h("span", { style: { flex: 1 } }, `⚠️ ${lateTotal} overdue ${lateTotal === 1 ? "item" : "items"}${late.length > 1 ? ` in ${late.length} ${k.nouns}` : ` in ${late[0].p.title}`}`),
        h("button", { class: "btn small", onClick: () => { const first = late.find((x) => x.p.id === selected.id) || late[0]; app.ui.selected[kind] = first.p.id; app.ui.filters = { ...(app.ui.filters || {}), [kind]: "overdue" }; if (kind === "task") app.ui.taskMode = "list"; app.saveUi(); app.go(`${k.path}/${first.p.id}`); app.requestRender(); } }, "Show")
      )
    : null;
  return h("div", { class: "wrap" }, banner, h("div", { class: "split" }, side, detail));
}

function itemsMatching(app, kind, items) {
  const filter = (app.ui.filters && app.ui.filters[kind]) || "all";
  const hideDone = kind === "checklist" ? app.ui.hideDone : app.ui.hideDoneTasks;
  const me = app.data.user.points_user;
  const keep = (item) => {
    if (hideDone && isDone(item, kind)) return false;
    if (filter === "open") return !isDone(item, kind);
    if (filter === "today") return dueState(item, kind) === "today";
    if (filter === "overdue") return dueState(item, kind) === "overdue";
    if (filter === "mine") return !!me && item.assigned_to === me;
    return true;
  };
  const walk = (list) =>
    list
      .map((item) => {
        const kids = walk(item.children || []);
        if (keep(item) || kids.length) return { item, kids, match: keep(item) };
        return null;
      })
      .filter(Boolean);
  return walk(items || []);
}

function findRecurring(app, parentId, item, path) {
  const store = app.data.recurring || {};
  if (store[`${parentId}:${item.id}`]) return { key: `${parentId}:${item.id}`, config: store[`${parentId}:${item.id}`] };
  for (const [key, config] of Object.entries(store)) {
    if (config.parent_id === parentId && (config.item_id === item.id || (!config.item_id && String(config.item_index) === path))) return { key, config };
  }
  return null;
}

function renderParent(app, kind, parent) {
  const k = KIND[kind];
  const flat = flatten(parent.items);
  const total = flat.length;
  const done = flat.filter((f) => isDone(f.item, kind)).length;
  const reminder = (app.data.reminders || {})[parent.id];
  const recurring = (app.data.recurring || {})[parent.id];
  const boardMode = kind === "task" && (app.ui.taskMode || (app.narrow ? "list" : "board")) === "board";
  const filter = (app.ui.filters && app.ui.filters[kind]) || "all";

  const titleInput = h("input", {
    class: "list-title",
    value: parent.title,
    "aria-label": `${k.noun} name`,
    "data-key": `title-${parent.id}`,
    maxlength: 200,
    onKeydown: (ev) => {
      if (ev.key === "Enter") ev.target.blur();
      if (ev.key === "Escape") {
        ev.target.value = parent.title;
        ev.target.blur();
      }
    },
    onChange: async (ev) => {
      const value = ev.target.value.trim();
      if (!value) {
        ev.target.value = parent.title;
        return;
      }
      if (value !== parent.title) await app.call(k.rename, { [k.idKey]: parent.id, title: value }, { success: "Renamed" });
    },
  });

  const parentMenu = (ev) =>
    app.menu(ev.currentTarget, [
      { label: reminder ? "Edit reminder" : "Reminder", run: () => reminderForm(app, parent, kind) },
      { label: recurring ? "Edit repeat" : "Repeat (reset on a schedule)", run: () => recurringForm(app, kind, parent, null) },
      kind === "checklist" ? { label: "Check all", run: () => app.call("check_all_items", { checklist_id: parent.id }, { success: "All checked" }) } : null,
      kind === "checklist" ? { label: "Uncheck all", run: () => app.call("uncheck_all_items", { checklist_id: parent.id }, { success: "All unchecked" }) } : null,
      kind === "task" ? { label: "Add a column", run: () => columnForm(app, parent, null) } : null,
      { label: "Duplicate", run: async () => {
        const copy = await app.call(k.dup, { [k.idKey]: parent.id }, { success: "Duplicated" });
        if (copy && copy.id) app.go(`${k.path}/${copy.id}`);
      } },
      "-",
      { label: `Delete ${k.noun}`, danger: true, run: async () => {
        if (await app.confirm({ title: `Delete ${parent.title}?`, message: `This removes the ${k.noun} and its ${total} items. It cannot be undone.` })) {
          await app.call(k.del, { [k.idKey]: parent.id }, { success: `Deleted ${parent.title}` });
          app.go(k.path);
        }
      } },
    ]);

  const head = h(
    "div",
    { class: "card stack" },
    h("div", { class: "list-head" }, titleInput, h("button", { class: "icon-btn", "aria-label": `${k.noun} options`, onClick: parentMenu }, "⋮")),
    h("div", { class: "row small muted" }, h("span", null, total ? `${done} of ${total} done` : "No items yet"), reminder ? h("span", { class: "badge" }, "🔔 Reminder") : null, recurring ? h("span", { class: "badge repeat" }, recurringSummary(recurring)) : null),
    total ? h("div", { class: "progress", role: "progressbar", "aria-valuenow": Math.round((done / total) * 100), "aria-valuemin": 0, "aria-valuemax": 100 }, h("span", { style: { width: `${(done / total) * 100}%` } })) : null,
    addRow(app, kind, parent, null),
    h(
      "div",
      { class: "row" },
      kind === "task"
        ? h("div", { class: "row", role: "group", "aria-label": "View" }, ["list", "board"].map((mode) => h("button", { class: `chip ${(boardMode ? "board" : "list") === mode ? "active" : ""}`, onClick: () => { app.ui.taskMode = mode; app.saveUi(); app.requestRender(); } }, mode === "list" ? "List" : "Board")))
        : null,
      !boardMode
        ? h("div", { class: "row", role: "group", "aria-label": "Filter" }, FILTERS.filter((f) => f.id !== "mine" || app.data.user.points_user).map((f) => h("button", { class: `chip ${filter === f.id ? "active" : ""}`, "aria-pressed": String(filter === f.id), onClick: () => { app.ui.filters = { ...(app.ui.filters || {}), [kind]: f.id }; app.saveUi(); app.requestRender(); } }, f.label)))
        : null,
      !boardMode
        ? h("label", { class: "field inline", style: { marginBottom: 0 } }, h("input", { type: "checkbox", checked: kind === "checklist" ? !!app.ui.hideDone : !!app.ui.hideDoneTasks, onChange: (ev) => { if (kind === "checklist") app.ui.hideDone = ev.target.checked; else app.ui.hideDoneTasks = ev.target.checked; app.saveUi(); app.requestRender(); } }), h("span", null, "Hide done"))
        : null,
      boardMode
        ? h("div", { class: "row", role: "group", "aria-label": "Board layout" }, [["horizontal", "Side by side"], ["vertical", "Stacked"]].map(([id, label]) => h("button", { class: `chip ${(app.ui.boardLayout || "horizontal") === id ? "active" : ""}`, "aria-pressed": String((app.ui.boardLayout || "horizontal") === id), onClick: () => { app.ui.boardLayout = id; app.saveUi(); app.requestRender(); } }, label)))
        : null
    )
  );

  let body;
  if (boardMode) body = renderBoard(app, parent);
  else {
    const tree = itemsMatching(app, kind, parent.items);
    body = tree.length
      ? h("div", { class: "card" }, h("ul", { class: "items", role: "list" }, renderTree(app, kind, parent, tree, "", 0)))
      : h("div", { class: "card empty" }, total ? "Nothing matches this filter." : `Add the first item above.`);
  }
  return h("section", { class: "stack", "aria-label": parent.title }, head, body);
}

function addRow(app, kind, parent, parentItem, onDone) {
  const k = KIND[kind];
  const key = `add-${parent.id}-${parentItem ? parentItem.id : "top"}`;
  const optsKey = `${key}-opts`;
  const showOpts = !!(app.ui.open && app.ui.open[optsKey]);
  const extras = app.ui.drafts[`${key}-x`] || {};
  const input = h("input", {
    type: "text",
    placeholder: parentItem ? "Add a sub item" : "Add an item",
    "aria-label": parentItem ? `Add a sub item to ${parentItem.text}` : "Add an item",
    "data-key": key,
    maxlength: 500,
    value: app.draft(key),
    onInput: (ev) => app.draft(key, ev.target.value),
    onKeydown: (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        submit();
      }
      if (ev.key === "Escape" && onDone) onDone();
    },
  });
  const submit = async () => {
    const text = input.value.trim();
    if (!text) return;
    const extras = app.ui.drafts[`${key}-x`] || {};
    const data = { [k.idKey]: parent.id, text };
    if (parentItem) data.parent_item_id = parentItem.id;
    if (extras.due_date) data.due_date = extras.due_date;
    if (extras.due_date && extras.due_time) data.due_time = extras.due_time;
    if (extras.assigned_to) data.assigned_to = extras.assigned_to;
    if (extras.points && app.data.user.is_points_admin) data.points = Number(extras.points);
    if (kind === "task" && extras.status) data.status = extras.status;
    input.value = "";
    app.draft(key, "");
    const result = await app.call(k.add, data);
    if (!result) {
      input.value = text;
      app.draft(key, text);
      return;
    }
    const keep = app.ui.drafts[`${key}-x`] || {};
    app.ui.drafts[`${key}-x`] = keep.status ? { status: keep.status } : {};
    app.saveUi();
    app.requestRender();
    if (onDone) onDone();
  };
  const setExtra = (name, value) => {
    const next = { ...(app.ui.drafts[`${key}-x`] || {}), [name]: value };
    if (!value) delete next[name];
    app.ui.drafts[`${key}-x`] = next;
    app.saveUi();
  };
  const users = Object.values(app.data.points_users || {});
  const statuses = (parent.statuses || []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
  const opts = showOpts
    ? h(
        "div",
        { class: "row", style: { marginBottom: "8px" } },
        kind === "task" && statuses.length
          ? h("label", { class: "small muted" }, "Status ", h("select", { "aria-label": "Starting status", style: { width: "auto" }, onChange: (ev) => setExtra("status", ev.target.value === "todo" ? "" : ev.target.value) }, statuses.map((st) => h("option", { value: st.id, selected: (extras.status || "todo") === st.id }, st.label))))
          : null,
        h("label", { class: "small muted" }, "Due ", h("input", { type: "date", value: extras.due_date || "", "aria-label": "Due date", onChange: (ev) => setExtra("due_date", ev.target.value), style: { width: "auto" } })),
        h("label", { class: "small muted" }, "at ", h("input", { type: "time", value: extras.due_time || "", "aria-label": "Due time", onChange: (ev) => setExtra("due_time", ev.target.value), style: { width: "auto" } })),
        users.length
          ? h("label", { class: "small muted" }, "For ", h("select", { "aria-label": "Assign to", style: { width: "auto" }, onChange: (ev) => setExtra("assigned_to", ev.target.value) }, h("option", { value: "" }, "Anyone"), users.map((u) => h("option", { value: u.id, selected: extras.assigned_to === u.id }, u.name))))
          : null,
        app.data.user.is_points_admin && pointsOn(app, kind)
          ? h("label", { class: "small muted" }, "Points ", h("input", { type: "number", min: 0, max: 100000, value: extras.points || "", "aria-label": "Points", style: { width: "90px" }, onChange: (ev) => setExtra("points", ev.target.value) }))
          : null
      )
    : null;
  return h(
    "div",
    null,
    h(
      "div",
      { class: "add-row" },
      input,
      h("button", { class: "icon-btn", "aria-label": showOpts ? "Hide item options" : "Item options", "aria-expanded": String(showOpts), onClick: () => { app.ui.open = { ...app.ui.open, [optsKey]: !showOpts }; app.saveUi(); app.requestRender(); } }, showOpts ? "▴" : "▾"),
      h("button", { class: "btn primary", onClick: submit }, "Add")
    ),
    opts
  );
}

function renderTree(app, kind, parent, nodes, prefix, depth) {
  const out = [];
  nodes.forEach((node) => {
    const path = prefix ? `${prefix}.${pathIndex(parent, node.item, prefix)}` : String(parent.items.indexOf(node.item));
    out.push(renderItem(app, kind, parent, node.item, path, depth, node.match));
    if (app.ui.open && app.ui.open[`sub-${node.item.id}`]) {
      out.push(h("li", { style: { paddingLeft: `${(depth + 1) * 28 + 44}px` } }, addRow(app, kind, parent, node.item, () => { app.ui.open = { ...app.ui.open, [`sub-${node.item.id}`]: false }; app.requestRender(); })));
    }
    if (node.kids.length) out.push(...renderTree(app, kind, parent, node.kids, path, depth + 1));
  });
  return out;
}

function pathIndex(parent, item, prefix) {
  let list = parent.items;
  for (const idx of prefix.split(".").map(Number)) list = (list[idx] && list[idx].children) || [];
  return list.indexOf(item);
}

function siblingsOf(parent, path) {
  const parts = path.split(".").map(Number);
  let list = parent.items;
  for (const idx of parts.slice(0, -1)) list = list[idx].children || [];
  return list;
}

function renderItem(app, kind, parent, item, path, depth, match) {
  const k = KIND[kind];
  const done = isDone(item, kind);
  const due = dueState(item, kind);
  const rec = findRecurring(app, parent.id, item, path);
  const editing = app.ui.editing === item.id;
  const statuses = (parent.statuses || []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));

  const toggle = async (ev) => {
    const checked = ev.target.checked;
    if (kind === "checklist") await app.call(checked ? "check_item" : "uncheck_item", { checklist_id: parent.id, item_id: item.id });
    else await app.call("update_task_item_status", { task_id: parent.id, item_id: item.id, status: checked ? "completed" : "todo" });
  };

  const control =
    kind === "checklist"
      ? h("div", { class: "check" }, h("input", { type: "checkbox", checked: done, "aria-label": `${done ? "Uncheck" : "Check"} ${item.text}`, onChange: toggle }))
      : h("div", { class: "check" }, h("input", { type: "checkbox", checked: done, "aria-label": `Mark ${item.text} ${done ? "not done" : "done"}`, onChange: toggle }));

  const textEl = editing
    ? h("input", {
        class: "text-edit",
        value: item.text,
        "data-key": `edit-${item.id}`,
        "aria-label": "Item text",
        maxlength: 500,
        onKeydown: async (ev) => {
          if (ev.key === "Escape") {
            app.ui.editing = null;
            app.requestRender();
          } else if (ev.key === "Enter") ev.target.blur();
        },
        onBlur: async (ev) => {
          const value = ev.target.value.trim();
          app.ui.editing = null;
          if (value && value !== item.text) await app.call(k.update, { [k.idKey]: parent.id, item_id: item.id, text: value });
          app.requestRender();
        },
      })
    : h("div", { class: "text", tabindex: "0", role: "button", "aria-label": `Edit ${item.text}`, onClick: () => { app.ui.editing = item.id; app.requestRender(); }, onKeydown: (ev) => { if (ev.key === "Enter") { app.ui.editing = item.id; app.requestRender(); } } }, item.text);

  if (editing) requestAnimationFrame(() => {
    const el = app.root.querySelector(`[data-key="edit-${item.id}"]`);
    if (el && app.shadowRoot.activeElement !== el) {
      el.focus();
      el.select();
    }
  });

  const kids = item.children || [];
  const meta = h(
    "div",
    { class: "meta" },
    kind === "task" && statuses.length
      ? h("select", { class: "status-select", "aria-label": "Status", onChange: (ev) => app.call("update_task_item_status", { task_id: parent.id, item_id: item.id, status: ev.target.value }) }, statuses.map((s) => h("option", { value: s.id, selected: s.id === (item.status || "todo") }, s.label)))
      : null,
    item.dueDate ? h("span", { class: `badge ${due}` }, due === "overdue" ? "Overdue " : "", formatDate(item.dueDate), item.dueTime ? ` ${formatTime(item.dueTime)}` : "") : null,
    rec ? h("span", { class: "badge repeat", title: recurringSummary(rec.config) }, "↻ Repeats") : null,
    pointsOn(app, kind) && itemPoints(item, app, kind) ? h("span", { class: "badge points", title: item.points ? null : "Default points" }, `★ ${itemPoints(item, app, kind)}${item.points_claimed ? ` earned${item.points_claimed_by ? ` by ${app.pointsUserName(item.points_claimed_by)}` : ""}` : ""}`) : null,
    item.assigned_to ? h("span", { class: "badge" }, `👤 ${app.pointsUserName(item.assigned_to) || "Unknown"}`) : null,
    kids.length ? h("span", { class: "badge" }, `${flatten(kids).filter((f) => isDone(f.item, kind)).length}/${flatten(kids).length}`) : null
  );

  const more = (ev) => itemMenu(app, kind, parent, item, path, rec, ev.currentTarget);
  const siblings = siblingsOf(parent, path);

  const li = h(
    "li",
    {
      class: `item ${done ? "done" : ""}`,
      style: { paddingLeft: `${depth * 28}px`, opacity: match ? null : 0.6 },
      draggable: !editing,
      dataset: { id: item.id },
      onDragstart: (ev) => {
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/jottick-item", JSON.stringify({ parent: parent.id, id: item.id, path }));
        li.classList.add("dragging");
        app._drag = { parent: parent.id, id: item.id, path };
      },
      onDragend: () => {
        li.classList.remove("dragging");
        app._drag = null;
      },
      onDragover: (ev) => {
        const drag = app._drag;
        if (!drag || drag.parent !== parent.id || drag.id === item.id) return;
        if (drag.path.split(".").slice(0, -1).join(".") !== path.split(".").slice(0, -1).join(".")) return;
        ev.preventDefault();
        const rect = li.getBoundingClientRect();
        const after = ev.clientY > rect.top + rect.height / 2;
        li.classList.toggle("drop-after", after);
        li.classList.toggle("drop-before", !after);
      },
      onDragleave: () => li.classList.remove("drop-after", "drop-before"),
      onDrop: async (ev) => {
        const drag = app._drag;
        const after = li.classList.contains("drop-after");
        li.classList.remove("drop-after", "drop-before");
        if (!drag) return;
        ev.preventDefault();
        const rest = siblings.filter((s) => s.id !== drag.id);
        const tIdx = rest.indexOf(item);
        const previous = after ? rest[tIdx] : rest[tIdx - 1];
        await app.call("move_item", { item_type: kind, parent_id: parent.id, item_id: drag.id, previous_item_id: previous ? previous.id : "" });
      },
    },
    h("span", { class: "handle", "aria-hidden": "true", title: "Drag to reorder" }, "⠿"),
    control,
    h("div", { class: "body" }, textEl, meta.childNodes.length ? meta : null),
    h("button", { class: "icon-btn", "aria-label": `More for ${item.text}`, onClick: more }, "⋮")
  );
  return li;
}

async function moveBy(app, kind, parent, item, path, delta) {
  const siblings = siblingsOf(parent, path);
  const idx = siblings.indexOf(item);
  const target = idx + delta;
  if (target < 0 || target >= siblings.length) return;
  const rest = siblings.filter((s) => s !== item);
  const previous = rest[target - 1];
  await app.call("move_item", { item_type: kind, parent_id: parent.id, item_id: item.id, previous_item_id: previous ? previous.id : "" });
}

function itemMenu(app, kind, parent, item, path, rec, anchor) {
  const k = KIND[kind];
  const siblings = siblingsOf(parent, path);
  const idx = siblings.indexOf(item);
  app.menu(anchor, [
    { label: "Add a sub item", run: () => { app.ui.open = { ...app.ui.open, [`sub-${item.id}`]: true }; app.requestRender(); requestAnimationFrame(() => { const el = app.root.querySelector(`[data-key="add-${parent.id}-${item.id}"]`); if (el) el.focus(); }); } },
    { label: "Rename", run: () => { app.ui.editing = item.id; app.requestRender(); } },
    { label: item.dueDate ? "Change due date" : "Set a due date", run: () => dueForm(app, kind, parent, item) },
    item.dueDate ? { label: "Clear due date", run: () => app.call(k.clearDue, { [k.idKey]: parent.id, item_id: item.id }, { success: "Due date cleared" }) } : null,
    { label: rec ? "Edit repeat" : "Repeat this item", run: () => recurringForm(app, kind, parent, item, rec) },
    Object.keys(app.data.points_users || {}).length ? { label: item.assigned_to ? "Change who it is for" : "Assign to someone", run: () => assignForm(app, kind, parent, item) } : null,
    app.data.user.is_points_admin && pointsOn(app, kind) ? { label: item.points ? "Change points" : "Give it points", run: () => pointsForm(app, kind, parent, item) } : null,
    canClaim(app, kind, item) ? { label: "Claim points for someone", run: () => claimForm(app, kind, parent, item) } : null,
    idx > 0 ? { label: "Move up", run: () => moveBy(app, kind, parent, item, path, -1) } : null,
    idx < siblings.length - 1 ? { label: "Move down", run: () => moveBy(app, kind, parent, item, path, 1) } : null,
    "-",
    { label: "Delete", danger: true, run: () => deleteItem(app, kind, parent, item, path) },
  ]);
}

async function deleteItem(app, kind, parent, item, path) {
  const k = KIND[kind];
  const kids = flatten(item.children || []).length;
  if (kids && !(await app.confirm({ title: `Delete ${item.text}?`, message: `It has ${kids} sub items, which will be deleted too.` }))) return;
  const siblings = siblingsOf(parent, path);
  const previous = siblings[siblings.indexOf(item) - 1];
  const parentPath = path.split(".").slice(0, -1).join(".");
  const parentItem = parentPath ? flatten(parent.items).find((f) => f.path === parentPath) : null;
  const undo = kids
    ? null
    : async () => {
        const data = { [k.idKey]: parent.id, text: item.text };
        if (parentItem) data.parent_item_id = parentItem.item.id;
        if (item.dueDate) data.due_date = item.dueDate;
        if (item.dueTime) data.due_time = item.dueTime;
        if (item.assigned_to && app.data.points_users[item.assigned_to]) data.assigned_to = item.assigned_to;
        if (item.points && app.data.user.is_points_admin) data.points = item.points;
        if (kind === "task" && item.status) data.status = item.status;
        const restored = await app.call(k.add, data);
        if (!restored || !restored.id) return;
        await app.call("move_item", { item_type: kind, parent_id: parent.id, item_id: restored.id, previous_item_id: previous ? previous.id : "" });
        if (kind === "checklist" && item.completed) await app.call("update_checklist_item", { checklist_id: parent.id, item_id: restored.id, completed: true });
      };
  await app.call(k.delItem, { [k.idKey]: parent.id, item_id: item.id }, { success: `Deleted ${item.text}`, undo });
}

async function dueForm(app, kind, parent, item) {
  const k = KIND[kind];
  const values = await app.form({
    title: "Due date",
    fields: [
      { name: "date", label: "Date", type: "date", value: item.dueDate || todayStr(), required: true },
      { name: "time", label: "Time (optional)", type: "time", value: item.dueTime || "" },
      { name: "notify", label: "Notify when overdue", type: "checkbox", value: !!item.notifyOverdue },
      { type: "note", text: "Overdue alerts go to the person the item is for, or to the devices set in the reminder." },
    ],
  });
  if (!values) return;
  const data = { [k.idKey]: parent.id, item_id: item.id, due_date: values.date, notify_overdue: values.notify };
  if (values.time) data.due_time = values.time;
  await app.call(k.setDue, data, { success: "Due date saved" });
}

async function assignForm(app, kind, parent, item) {
  const k = KIND[kind];
  const users = Object.values(app.data.points_users || {});
  const values = await app.form({
    title: "Who is it for?",
    fields: [{ name: "user", label: "Person", type: "select", value: item.assigned_to || "", options: [{ value: "", label: "Anyone" }, ...users.map((u) => ({ value: u.id, label: u.name }))] }],
  });
  if (!values) return;
  await app.call(k.update, { [k.idKey]: parent.id, item_id: item.id, assigned_to: values.user }, { success: values.user ? `Assigned to ${app.pointsUserName(values.user)}` : "Unassigned" });
}

function canClaim(app, kind, item) {
  if (!pointsOn(app, kind) || item.points_claimed || !itemPoints(item, app, kind)) return false;
  if (!Object.keys(app.data.points_users || {}).length) return false;
  return app.data.user.is_points_admin || app.setting("points_allow_self_claim", true);
}

async function claimForm(app, kind, parent, item) {
  const users = Object.values(app.data.points_users || {});
  const admin = app.data.user.is_points_admin;
  const choices = item.assigned_to && !admin ? users.filter((u) => u.id === item.assigned_to) : users;
  const values = await app.form({
    title: `Claim ${itemPoints(item, app, kind)} points`,
    intro: item.assigned_to && !admin ? `This item is for ${app.pointsUserName(item.assigned_to)}, so only they can claim it.` : null,
    fields: [{ name: "user", label: "Who gets the points", type: "select", value: item.assigned_to || app.data.user.points_user || (choices[0] || {}).id, options: choices.map((u) => ({ value: u.id, label: `${u.name} (${u.points || 0})` })) }],
    submitText: "Claim",
  });
  if (!values) return;
  const data = { user_id: values.user, item_type: kind, parent_id: parent.id, item_id: item.id };
  if (admin && item.assigned_to && item.assigned_to !== values.user) data.claimed_by_admin = app.data.user.name;
  await app.call("claim_item_points", data, { success: `${itemPoints(item, app, kind)} points for ${app.pointsUserName(values.user)}` });
}

async function pointsForm(app, kind, parent, item) {
  const values = await app.form({ title: "Points", fields: [{ name: "points", label: "Points for finishing this", type: "number", min: 0, max: 100000, value: item.points || 0 }] });
  if (!values) return;
  await app.call("set_item_points", { item_type: kind, parent_id: parent.id, item_id: item.id, points: Number(values.points) || 0 }, { success: "Points saved" });
}

export async function recurringForm(app, kind, parent, item, existing) {
  const rec = existing || (item ? null : (app.data.recurring || {})[parent.id] ? { key: parent.id, config: app.data.recurring[parent.id] } : null);
  const c = (rec && rec.config) || {};
  const days = c.days || "every_day";
  const specific = days.startsWith("specific:") ? days.slice(9).split(",") : [];
  const values = await app.form({
    title: item ? `Repeat ${item.text}` : `Repeat ${parent.title}`,
    intro: item ? "The item is unchecked again at these times." : `Every item is reset at these times.`,
    fields: [
      { name: "days", label: "Repeat", type: "select", value: specific.length ? "specific" : days, options: [
        { value: "every_day", label: "Every day" },
        { value: "weekdays", label: "Weekdays" },
        { value: "weekends", label: "Weekends" },
        { value: "specific", label: "On certain days" },
        { value: "monthly", label: "Monthly on a day" },
        { value: "monthly_last", label: "Monthly on the last day" },
        { value: "quarterly", label: "Every quarter on a day" },
        { value: "quarterly_last", label: "Last day of each quarter" },
        { value: "yearly", label: "Yearly" },
      ] },
      { name: "specific", label: "Days", showIf: (v) => v.days === "specific", type: "checks", value: specific, options: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => ({ value: d, label: d })) },
      { name: "monthly_day", label: "Day of the month", showIf: (v) => v.days === "monthly" || v.days === "quarterly", type: "select", value: c.monthly_day || 1, options: Array.from({ length: 31 }, (_, i) => ({ value: i + 1, label: ordinal(i + 1) })) },
      { name: "yearly_month", label: "Month", showIf: (v) => v.days === "yearly", type: "select", value: c.yearly_month || 1, options: MONTHS.map((m, i) => ({ value: i + 1, label: m })) },
      { name: "yearly_day", label: "Day", showIf: (v) => v.days === "yearly", type: "select", value: c.yearly_day || 1, options: Array.from({ length: 31 }, (_, i) => ({ value: i + 1, label: ordinal(i + 1) })) },
      { name: "preset", label: "Quick pick", type: "select", value: "", options: PRESETS.map(([value, label]) => ({ value, label })), onPick: (value, set) => { if (value) set("times", value); } },
      { name: "times", label: "Reset times", value: (c.reset_times || ["06:00"]).join(", "), required: true, help: "One or more times like 06:00, 18:00. Short months use their last day." },
    ],
    extraActions: rec ? [{ id: "remove", label: "Stop repeating", danger: true }] : [],
  });
  if (!values) return;
  if (values.__action === "remove") {
    await app.call("remove_recurring", { key: rec.key }, { success: "Repeat stopped" });
    return;
  }
  let dayValue = values.days;
  if (dayValue === "specific") {
    if (!values.specific.length) {
      app.toast("Pick at least one day", null, true);
      return;
    }
    dayValue = `specific:${values.specific.join(",")}`;
  }
  const data = {
    item_type: item ? `${kind}_item` : kind,
    parent_id: parent.id,
    reset_times: values.times.split(",").map((t) => t.trim()).filter(Boolean),
    days: dayValue,
    monthly_day: Number(values.monthly_day),
    yearly_month: Number(values.yearly_month),
    yearly_day: Number(values.yearly_day),
  };
  if (item) data.item_id = item.id;
  const result = await app.call("set_recurring", data);
  if (result) app.toast(recurringSummary(result));
}

function renderBoard(app, parent) {
  const statuses = (parent.statuses || []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
  const top = parent.items || [];
  const columns = statuses.map((status) => {
    const cards = top.filter((item) => (item.status || "todo") === status.id);
    const col = h(
      "section",
      {
        class: "column",
        "aria-label": status.label,
        onDragover: (ev) => {
          if (!app._drag || app._drag.parent !== parent.id) return;
          ev.preventDefault();
          col.classList.add("drop");
        },
        onDragleave: (ev) => {
          if (!col.contains(ev.relatedTarget)) col.classList.remove("drop");
        },
        onDrop: async (ev) => {
          col.classList.remove("drop");
          const drag = app._drag;
          if (!drag) return;
          ev.preventDefault();
          const item = top.find((i) => i.id === drag.id);
          const target = ev.target.closest ? ev.target.closest(".kcard") : null;
          if (item && (item.status || "todo") !== status.id) await app.call("update_task_item_status", { task_id: parent.id, item_id: drag.id, status: status.id });
          if (target && target.dataset.id !== drag.id) {
            const after = ev.clientY > target.getBoundingClientRect().top + target.offsetHeight / 2;
            const rest = top.filter((c) => c.id !== drag.id);
            const tIdx = rest.findIndex((c) => c.id === target.dataset.id);
            const prev = after ? rest[tIdx] : rest[tIdx - 1];
            await app.call("move_item", { item_type: "task", parent_id: parent.id, item_id: drag.id, previous_item_id: prev ? prev.id : "" });
          }
        },
      },
      h(
        "div",
        { class: "column-head" },
        h("span", { class: "column-dot", style: { background: status.color || "#888" } }),
        h("span", null, status.label),
        h("span", { class: "muted small" }, cards.length),
        h("span", { class: "spacer" }),
        h("button", { class: "icon-btn", "aria-label": `${status.label} column options`, onClick: (ev) => columnMenu(app, parent, status, ev.currentTarget) }, "⋮")
      ),
      cards.map((item) => boardCard(app, parent, item, statuses)),
      boardAdd(app, parent, status)
    );
    return col;
  });
  return h("div", { class: `board ${app.ui.boardLayout === "vertical" ? "vertical" : ""}` }, columns, h("div", null, h("button", { class: "btn", onClick: () => columnForm(app, parent, null) }, "+ Column")));
}

function boardCard(app, parent, item, statuses) {
  const due = dueState(item, "task");
  const kids = flatten(item.children || []);
  const card = h(
    "article",
    {
      class: "kcard",
      draggable: true,
      tabindex: "0",
      dataset: { id: item.id },
      "aria-label": item.text,
      onDragstart: (ev) => {
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", item.text);
        app._drag = { parent: parent.id, id: item.id, path: String(parent.items.indexOf(item)) };
        card.classList.add("dragging");
      },
      onDragend: () => {
        app._drag = null;
        card.classList.remove("dragging");
      },
      onClick: (ev) => {
        if (ev.target.closest("button, select, input")) return;
        cardMenu(app, parent, item, statuses, card);
      },
      onKeydown: (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          cardMenu(app, parent, item, statuses, card);
        }
      },
    },
    h("div", { class: "ktext" }, item.text),
    kids.length ? h("div", { class: "sub" }, `${kids.filter((f) => f.item.status === "completed").length} of ${kids.length} sub items done`) : null,
    kids.length
      ? h(
          "ul",
          { class: "ksubs" },
          kids.slice(0, 8).map((f) => {
            const st = statuses.find((x) => x.id === (f.item.status || "todo"));
            return h("li", { style: { paddingLeft: `${(f.depth) * 12}px`, textDecoration: f.item.status === "completed" ? "line-through" : null } }, h("span", { class: "dot", style: { background: (st && st.color) || "#888" }, title: st ? st.label : "" }), f.item.text);
          }),
          kids.length > 8 ? h("li", { class: "muted" }, `+${kids.length - 8} more`) : null
        )
      : null,
    h(
      "div",
      { class: "meta" },
      item.dueDate ? h("span", { class: `badge ${due}` }, formatDate(item.dueDate), item.dueTime ? ` ${formatTime(item.dueTime)}` : "") : null,
      item.assigned_to ? h("span", { class: "badge" }, `👤 ${app.pointsUserName(item.assigned_to)}`) : null,
      pointsOn(app, "task") && itemPoints(item, app, "task") ? h("span", { class: "badge points" }, `★ ${itemPoints(item, app, "task")}${item.points_claimed ? " earned" : ""}`) : null
    )
  );
  return card;
}

function cardMenu(app, parent, item, statuses, anchor) {
  const path = String(parent.items.indexOf(item));
  const rec = findRecurring(app, parent.id, item, path);
  app.menu(anchor, [
    ...statuses.filter((s) => s.id !== (item.status || "todo")).map((s) => ({ label: `Move to ${s.label}`, run: () => app.call("update_task_item_status", { task_id: parent.id, item_id: item.id, status: s.id }) })),
    "-",
    { label: "Rename", run: async () => {
      const values = await app.form({ title: "Rename", fields: [{ name: "text", label: "Text", value: item.text, required: true, maxlength: 500 }] });
      if (values) await app.call("update_task_item", { task_id: parent.id, item_id: item.id, text: values.text.trim() });
    } },
    { label: item.dueDate ? "Change due date" : "Set a due date", run: () => dueForm(app, "task", parent, item) },
    Object.keys(app.data.points_users || {}).length ? { label: "Assign", run: () => assignForm(app, "task", parent, item) } : null,
    app.data.user.is_points_admin && pointsOn(app, "task") ? { label: "Points", run: () => pointsForm(app, "task", parent, item) } : null,
    canClaim(app, "task", item) ? { label: "Claim points for someone", run: () => claimForm(app, "task", parent, item) } : null,
    { label: rec ? "Edit repeat" : "Repeat", run: () => recurringForm(app, "task", parent, item, rec) },
    { label: "Open in list view", run: () => { app.ui.taskMode = "list"; app.saveUi(); app.requestRender(); } },
    "-",
    { label: "Delete", danger: true, run: () => deleteItem(app, "task", parent, item, path) },
  ]);
}

function boardAdd(app, parent, status) {
  const key = `board-add-${parent.id}-${status.id}`;
  const input = h("input", {
    type: "text",
    placeholder: "Add a card",
    "aria-label": `Add a card to ${status.label}`,
    "data-key": key,
    maxlength: 500,
    value: app.draft(key),
    onInput: (ev) => app.draft(key, ev.target.value),
    onKeydown: async (ev) => {
      if (ev.key !== "Enter") return;
      const text = ev.target.value.trim();
      if (!text) return;
      ev.target.value = "";
      app.draft(key, "");
      const ok = await app.call("add_task_item", { task_id: parent.id, text, status: status.id });
      if (!ok) {
        ev.target.value = text;
        app.draft(key, text);
      }
    },
  });
  return input;
}

function columnMenu(app, parent, status, anchor) {
  const statuses = (parent.statuses || []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
  const idx = statuses.findIndex((s) => s.id === status.id);
  const swap = async (other) => {
    await app.call("update_task_status", { task_id: parent.id, status_id: status.id, order: other.order ?? 0 });
    await app.call("update_task_status", { task_id: parent.id, status_id: other.id, order: status.order ?? 0 });
  };
  const fixOrders = async () => {
    for (let i = 0; i < statuses.length; i++) if (statuses[i].order !== i) await app.call("update_task_status", { task_id: parent.id, status_id: statuses[i].id, order: i });
  };
  app.menu(anchor, [
    { label: "Rename or recolor", run: () => columnForm(app, parent, status) },
    idx > 0 ? { label: "Move left", run: async () => { await fixOrders(); statuses.forEach((s, i) => (s.order = i)); await swap(statuses[idx - 1]); } } : null,
    idx < statuses.length - 1 ? { label: "Move right", run: async () => { await fixOrders(); statuses.forEach((s, i) => (s.order = i)); await swap(statuses[idx + 1]); } } : null,
    ["todo", "completed"].includes(status.id)
      ? null
      : { label: "Delete column", danger: true, run: async () => {
          const others = statuses.filter((s) => s.id !== status.id);
          const values = await app.form({ title: `Delete ${status.label}?`, intro: "Cards in this column move to another column.", fields: [{ name: "move_to", label: "Move cards to", type: "select", value: "todo", options: others.map((s) => ({ value: s.id, label: s.label })) }], submitText: "Delete" });
          if (values) await app.call("delete_task_status", { task_id: parent.id, status_id: status.id, move_to: values.move_to }, { success: `Deleted ${status.label}` });
        } },
  ]);
}

async function columnForm(app, parent, status) {
  const values = await app.form({
    title: status ? `Edit ${status.label}` : "New column",
    fields: [
      { name: "label", label: "Name", value: status ? status.label : "", required: true, maxlength: 60 },
      { name: "color", label: "Color", type: "color", value: status ? status.color || "#6b7280" : "#8b5cf6" },
    ],
  });
  if (!values) return;
  if (status) await app.call("update_task_status", { task_id: parent.id, status_id: status.id, label: values.label.trim(), color: values.color }, { success: "Column saved" });
  else {
    const base = values.label.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "column";
    let id = base;
    let n = 2;
    while ((parent.statuses || []).some((s) => s.id === id)) id = `${base}_${n++}`;
    const sorted = (parent.statuses || []).slice().sort((x, y) => (x.order ?? 0) - (y.order ?? 0));
    const doneIdx = sorted.findIndex((st) => st.id === "completed");
    const at = doneIdx >= 0 ? doneIdx : sorted.length;
    for (let i = sorted.length - 1; i >= at; i--) {
      if ((sorted[i].order ?? i) !== i + 1) await app.call("update_task_status", { task_id: parent.id, status_id: sorted[i].id, order: i + 1 });
    }
    for (let i = 0; i < at; i++) {
      if ((sorted[i].order ?? i) !== i) await app.call("update_task_status", { task_id: parent.id, status_id: sorted[i].id, order: i });
    }
    await app.call("create_task_status", { task_id: parent.id, status_id: id, label: values.label.trim(), color: values.color, order: at }, { success: "Column added" });
  }
}

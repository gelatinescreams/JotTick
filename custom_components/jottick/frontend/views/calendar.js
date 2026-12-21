import { h, flatten, isDone, todayStr, addDays, formatDate, formatTime, pad, MONTHS } from "../lib.js";

export const EVENT_TYPES = [
  ["note_created", "Note created", "#9CCAEB", true],
  ["note_edited", "Note edited", "#6BA5D4", true],
  ["note_reminder", "Scheduled note sends", "#F7A700", true],
  ["list_created", "List created", "#99C66D", true],
  ["list_edited", "List edited", "#7AAD52", true],
  ["list_due", "List due dates", "#10B981", true],
  ["task_created", "Task list created", "#8B5CF6", true],
  ["task_edited", "Task list edited", "#7C3AED", true],
  ["task_due", "Task due dates", "#F9E900", true],
  ["overdue", "Overdue items", "#EF4444", true],
  ["completed", "Completed items", "#6B7280", false],
  ["imported", "Imported calendars", "#8B5CF6", true],
];

function eventStyle(app) {
  const show = {};
  const color = {};
  for (const [key, , defColor, defShow] of EVENT_TYPES) {
    show[key] = app.setting(`calendar_show_${key}`, defShow);
    color[key] = app.setting(`calendar_color_${key}`, defColor);
  }
  return { show, color };
}

function localDay(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso).slice(0, 10) : todayStr(d);
}

function collectEvents(app) {
  const { show, color } = eventStyle(app);
  const events = {};
  const add = (date, ev) => {
    if (!date) return;
    (events[date] = events[date] || []).push(ev);
  };
  const today = todayStr();
  const stamps = (thing, kind, label, path) => {
    const created = localDay(thing.createdAt);
    const edited = localDay(thing.updatedAt);
    if (show[`${kind}_created`] && created) add(created, { title: thing.title, sub: `${label} created`, time: "", color: color[`${kind}_created`], go: path, label });
    if (show[`${kind}_edited`] && edited && edited !== created) add(edited, { title: thing.title, sub: `${label} edited`, time: "", color: color[`${kind}_edited`], go: path, label });
  };
  for (const note of app.data.notes || []) stamps(note, "note", "Note", "notes");
  for (const [kind, collection, path, key, label] of [["checklist", "checklists", "lists", "list", "List"], ["task", "tasks", "tasks", "task", "Task list"]]) {
    for (const parent of app.data[collection] || []) {
      stamps(parent, key, label, `${path}/${parent.id}`);
      for (const { item } of flatten(parent.items)) {
        if (!item.dueDate) continue;
        const done = isDone(item, kind);
        const overdue = !done && item.dueDate < today;
        if (done && !show.completed) continue;
        if (overdue && !show.overdue) continue;
        if (!done && !overdue && !show[`${key}_due`]) continue;
        add(item.dueDate, {
          title: item.text,
          sub: parent.title,
          time: item.dueTime || "",
          color: done ? color.completed : overdue ? color.overdue : color[`${key}_due`],
          done,
          go: `${path}/${parent.id}`,
          label: kind === "task" ? "Task" : "List item",
        });
      }
    }
  }
  if (show.imported) {
    for (const ev of app.data.imported_events || []) {
      if (!ev.date) continue;
      const start = ev.date;
      let end = ev.end_date || start;
      if (ev.all_day !== false && ev.end_date && ev.end_date > start) end = addDays(ev.end_date, -1);
      let day = start;
      let guard = 0;
      while (day <= end && guard < 62) {
        add(day, { title: ev.title || "Event", sub: ev.source || "Calendar", time: day === start ? ev.time || "" : "", color: color.imported, label: "Calendar", description: ev.description || "", location: ev.location || "" });
        day = addDays(day, 1);
        guard += 1;
      }
    }
  }
  if (show.note_reminder) {
    for (const sched of Object.values(app.data.scheduled_notes || {})) {
      const when = new Date(sched.scheduled_time);
      if (Number.isNaN(when.getTime())) continue;
      add(todayStr(when), { title: `Send: ${sched.title}`, sub: "Scheduled note", time: `${pad(when.getHours())}:${pad(when.getMinutes())}`, color: color.note_reminder, go: "notes", label: "Note" });
    }
  }
  for (const list of Object.values(events)) list.sort((a, b) => (a.time || "99").localeCompare(b.time || "99"));
  return events;
}

export function renderCalendar(app) {
  const today = todayStr();
  const selected = app.ui.calDay || today;
  const [sy, sm] = (app.ui.calMonth || selected.slice(0, 7)).split("-").map(Number);
  const events = collectEvents(app);
  const first = new Date(sy, sm - 1, 1);
  const weekStart = app.setting("calendar_week_start", "sunday") === "monday" ? 1 : 0;
  const start = new Date(sy, sm - 1, 1 - ((first.getDay() - weekStart + 7) % 7));
  const setMonth = (y, m) => {
    const d = new Date(y, m - 1, 1);
    app.ui.calMonth = `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
    app.requestRender();
  };
  const pick = (date) => {
    app.ui.calDay = date;
    if (date.slice(0, 7) !== `${sy}-${pad(sm)}`) app.ui.calMonth = date.slice(0, 7);
    app.requestRender();
  };

  const cells = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    const date = todayStr(d);
    const evs = events[date] || [];
    const other = d.getMonth() !== sm - 1;
    cells.push(
      h(
        "button",
        {
          class: `cal-day ${other ? "other" : ""} ${date === today ? "today" : ""} ${date === selected ? "selected" : ""}`,
          "aria-label": `${formatDate(date, { full: true })}, ${evs.length} ${evs.length === 1 ? "item" : "items"}`,
          "aria-pressed": String(date === selected),
          onClick: () => pick(date),
        },
        h("span", { class: "num" }, d.getDate()),
        evs.slice(0, 3).map((ev) => h("span", { class: "cal-ev", style: { background: ev.color } }, ev.time ? `${formatTime(ev.time)} ` : "", ev.title)),
        evs.length > 3 ? h("span", { class: "cal-more" }, `+${evs.length - 3} more`) : null,
        evs.length ? h("span", { class: "dots" }, evs.slice(0, 4).map((ev) => h("span", { class: "dot", style: { background: ev.color } }))) : null
      )
    );
    if (i === 34 && new Date(start.getFullYear(), start.getMonth(), start.getDate() + 35).getMonth() !== sm - 1) break;
  }

  const dayEvents = events[selected] || [];
  const agendaItem = (ev) =>
    h(
      "button",
      {
        class: "agenda-ev",
        onClick: () => {
          if (ev.go) app.go(ev.go);
          else app.dialog({ title: ev.title, body: h("div", { class: "stack" }, h("p", { class: "muted" }, `${ev.sub}${ev.time ? `, ${formatTime(ev.time)}` : ""}`), ev.location ? h("p", null, `📍 ${ev.location}`) : null, ev.description ? h("p", { style: { whiteSpace: "pre-wrap" } }, ev.description) : null), actions: [{ label: "Close", primary: true }] });
        },
      },
      h("span", { class: "bar", style: { background: ev.color } }),
      h("span", { style: { flex: 1, minWidth: 0 } }, h("div", { style: { textDecoration: ev.done ? "line-through" : null } }, ev.title), h("div", { class: "small muted" }, `${ev.label} · ${ev.sub}`)),
      h("span", { class: "small muted" }, ev.time ? formatTime(ev.time) : "All day")
    );

  const upcoming = [];
  for (let i = 1; i <= 14; i++) {
    const date = addDays(selected, i);
    if (events[date]) upcoming.push(h("div", { class: "agenda-day" }, h("h3", null, formatDate(date)), events[date].map(agendaItem)));
  }

  const dow = Array.from({ length: 7 }, (_, i) => new Date(2023, 0, 1 + i + weekStart).toLocaleDateString(undefined, { weekday: app.narrow ? "narrow" : "short" }));
  let lateCount = 0;
  for (const [kind, collection] of [["checklist", "checklists"], ["task", "tasks"]]) {
    for (const parent of app.data[collection] || []) lateCount += flatten(parent.items).filter((f) => !isDone(f.item, kind) && f.item.dueDate && f.item.dueDate < today).length;
  }
  return h(
    "div",
    { class: "wrap stack" },
    lateCount ? h("div", { class: "banner overdue-banner", role: "status" }, `⚠️ ${lateCount} overdue ${lateCount === 1 ? "item" : "items"}. Days with late items show them in red.`) : null,
    h(
      "div",
      { class: "card" },
      h(
        "div",
        { class: "row", style: { marginBottom: "12px" } },
        h("button", { class: "icon-btn", "aria-label": "Previous month", onClick: () => setMonth(sy, sm - 1) }, "‹"),
        h("h2", { style: { flex: 1, textAlign: "center" }, "aria-live": "polite" }, `${MONTHS[sm - 1]} ${sy}`),
        h("button", { class: "icon-btn", "aria-label": "Next month", onClick: () => setMonth(sy, sm + 1) }, "›"),
        h("button", { class: "btn small", onClick: () => { app.ui.calDay = today; app.ui.calMonth = today.slice(0, 7); app.requestRender(); } }, "Today")
      ),
      h("div", { class: "cal-grid", role: "grid" }, dow.map((d) => h("div", { class: "cal-dow", "aria-hidden": "true" }, d)), cells)
    ),
    h(
      "div",
      { class: "card" },
      h("div", { class: "row" }, h("h2", { style: { flex: 1 } }, formatDate(selected, { full: true })), h("button", { class: "btn small", onClick: () => addOnDay(app, selected) }, "+ Add item due")),
      dayEvents.length ? dayEvents.map(agendaItem) : h("p", { class: "muted" }, "Nothing on this day."),
      upcoming.length ? h("div", null, h("h3", { class: "muted", style: { marginTop: "16px" } }, "Next two weeks"), upcoming) : null
    )
  );
}

async function addOnDay(app, date) {
  const parents = [
    ...(app.data.checklists || []).map((p) => ({ value: `checklist:${p.id}`, label: `List: ${p.title}` })),
    ...(app.data.tasks || []).map((p) => ({ value: `task:${p.id}`, label: `Tasks: ${p.title}` })),
  ];
  if (!parents.length) {
    app.toast("Create a list or task list first", null, true);
    return;
  }
  const values = await app.form({
    title: `Due ${formatDate(date, { full: true })}`,
    fields: [
      { name: "parent", label: "Add to", type: "select", options: parents, value: app.ui.calParent || parents[0].value },
      { name: "text", label: "Item", required: true, maxlength: 500 },
      { name: "time", label: "Time (optional)", type: "time" },
    ],
    submitText: "Add",
  });
  if (!values) return;
  app.ui.calParent = values.parent;
  const [kind, id] = values.parent.split(":");
  const data = kind === "task" ? { task_id: id } : { checklist_id: id };
  Object.assign(data, { text: values.text.trim(), due_date: date });
  if (values.time) data.due_time = values.time;
  await app.call(kind === "task" ? "add_task_item" : "add_checklist_item", data, { success: "Added" });
}

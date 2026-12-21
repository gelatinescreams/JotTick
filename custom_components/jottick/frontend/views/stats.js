import { h, flatten, isDone, dueState, todayStr, addDays, colorFor } from "../lib.js";
import { avatar } from "./shared.js";

export function renderStats(app) {
  const d = app.data;
  const all = [];
  for (const [kind, collection] of [["checklist", "checklists"], ["task", "tasks"]]) {
    for (const parent of d[collection] || []) for (const f of flatten(parent.items)) all.push({ ...f, kind, parent });
  }
  const done = all.filter((x) => isDone(x.item, x.kind));
  const overdue = all.filter((x) => dueState(x.item, x.kind) === "overdue");
  const today = todayStr();
  const dueToday = all.filter((x) => dueState(x.item, x.kind) === "today");
  const rate = all.length ? Math.round((done.length / all.length) * 100) : 0;

  const days = Array.from({ length: 14 }, (_, i) => addDays(today, i - 13));
  const perDay = days.map((day) => done.filter((x) => x.item.completedAt && todayStr(new Date(x.item.completedAt)) === day).length);
  const max = Math.max(1, ...perDay);
  const thisWeek = perDay.slice(7).reduce((a, b) => a + b, 0);
  const lastWeek = perDay.slice(0, 7).reduce((a, b) => a + b, 0);

  const tiles = [
    ["Open items", all.length - done.length],
    ["Done", done.length],
    ["Due today", dueToday.length],
    ["Overdue", overdue.length],
    ["Completion", `${rate}%`],
    ["Notes", (d.notes || []).length],
    ["Lists", (d.checklists || []).length],
    ["Task lists", (d.tasks || []).length],
    ["Items", all.length],
  ];

  const parents = [...(d.checklists || []).map((p) => ({ p, kind: "checklist", path: "lists" })), ...(d.tasks || []).map((p) => ({ p, kind: "task", path: "tasks" }))];
  const users = Object.values(d.points_users || {}).sort((a, b) => (b.lifetime_points || 0) - (a.lifetime_points || 0));

  return h(
    "div",
    { class: "wrap stack" },
    h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))" } }, tiles.map(([label, value]) => h("div", { class: "card stat" }, h("div", { class: "num" }, value), h("div", { class: "muted small" }, label)))),
    h(
      "div",
      { class: "card" },
      h("div", { class: "row" }, h("h2", { style: { flex: 1 } }, "Finished in the last two weeks"), h("span", { class: "muted small" }, `${thisWeek} this week, ${lastWeek} the week before`)),
      h("div", { class: "bars", role: "img", "aria-label": `Items finished per day: ${perDay.join(", ")}` }, perDay.map((n, i) => h("div", { class: "bar-col", title: `${days[i]}: ${n}` }, h("span", { class: "small" }, n || ""), h("div", { class: "bar", style: { height: `${(n / max) * 100}%` } }), h("span", { class: "lbl" }, new Date(`${days[i]}T12:00:00`).toLocaleDateString(undefined, { weekday: "narrow" }))))),
      h("p", { class: "muted small" }, "Counts items finished since JotTick 2.0, which started recording when items are done.")
    ),
    parents.length
      ? h(
          "div",
          { class: "card" },
          h("h2", null, "Progress by list"),
          h(
            "table",
            { class: "table" },
            h(
              "tbody",
              null,
              parents.map(({ p, kind, path }) => {
                const items = flatten(p.items);
                const n = items.filter((f) => isDone(f.item, kind)).length;
                const late = items.filter((f) => dueState(f.item, kind) === "overdue").length;
                return h(
                  "tr",
                  { style: { cursor: "pointer" }, onClick: () => app.go(`${path}/${p.id}`) },
                  h("td", null, p.title, h("div", { class: "small muted" }, kind === "task" ? "Task list" : "List")),
                  h("td", { style: { width: "40%" } }, h("div", { class: "progress" }, h("span", { style: { width: `${items.length ? (n / items.length) * 100 : 0}%` } }))),
                  h("td", { class: "small" }, `${n}/${items.length}`, late ? h("span", { class: "badge overdue", style: { marginLeft: "6px" } }, `${late} late`) : null)
                );
              })
            )
          )
        )
      : null,
    users.length && app.setting("points_enabled", true)
      ? h("div", { class: "card" }, h("h2", null, "Points earned in total"), users.map((u) => h("div", { class: "row", style: { margin: "8px 0" } }, avatar(u.name, colorFor(u.name)), h("span", { style: { width: "120px" } }, u.name), h("div", { class: "progress", style: { flex: 1 } }, h("span", { style: { width: `${((u.lifetime_points || 0) / Math.max(1, users[0].lifetime_points || 0)) * 100}%`, background: "#f5b301" } })), h("strong", null, u.lifetime_points || 0))))
      : null,
    h("p", { class: "muted small" }, "The JotTick sensors in Home Assistant keep long term history. Add a statistics graph card on any dashboard to chart them.")
  );
}

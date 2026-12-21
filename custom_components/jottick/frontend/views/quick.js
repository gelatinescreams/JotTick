import { h } from "../lib.js";

const pad = (n) => String(n).padStart(2, "0");

async function make(app, service, data, path, success) {
  const created = await app.call(service, data, { success });
  if (created && created.id) app.go(path ? `${path}/${created.id}` : "notes");
}

export function quickAdd(app, anchor) {
  const now = new Date();
  const weekday = now.toLocaleDateString(undefined, { weekday: "long" });
  app.menu(anchor, [
    { label: "New list", run: () => newNamed(app, "create_checklist", "list", "lists") },
    { label: "New task list", run: () => newNamed(app, "create_task", "task list", "tasks") },
    { label: "New note", run: () => { app.ui.open = { ...app.ui.open, composer: true }; app.saveUi(); app.go("notes"); app.requestRender(); } },
    "-",
    { label: "Shopping List", run: () => make(app, "create_checklist", { title: "Shopping List", type: "simple" }, "lists", "Shopping List added") },
    { label: "Packing List", run: () => make(app, "create_checklist", { title: "Packing List", type: "simple" }, "lists", "Packing List added") },
    { label: `To Do Today (${weekday} Tasks)`, run: () => make(app, "create_task", { title: `${weekday} Tasks` }, "tasks", "Task list added") },
    { label: `Task list for ${pad(now.getMonth() + 1)}/${pad(now.getDate())}`, run: () => make(app, "create_task", { title: `Tasks ${pad(now.getMonth() + 1)}/${pad(now.getDate())}` }, "tasks", "Task list added") },
    { label: "Quick Note", run: () => make(app, "create_note", { title: `Note: ${pad(now.getHours())}:${pad(now.getMinutes())}`, content: "" }, null, "Note added") },
    { label: "Reminder note", run: () => make(app, "create_note", { title: "Reminder", content: "Don't forget to..." }, null, "Note added") },
    { label: "Meal Plan", run: () => make(app, "create_note", { title: "Meal Plan", content: "Monday:\nTuesday:\nWednesday:\nThursday:\nFriday:\nSaturday:\nSunday:" }, null, "Note added") },
  ]);
}

async function newNamed(app, service, noun, path) {
  const values = await app.form({ title: `New ${noun}`, fields: [{ name: "title", label: "Name", required: true, maxlength: 200 }], submitText: "Create" });
  if (values) await make(app, service, { title: values.title.trim() }, path, `Added ${values.title.trim()}`);
}

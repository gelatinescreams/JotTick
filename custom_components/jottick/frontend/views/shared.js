import { h } from "../lib.js";

export async function pickTargets(app, current) {
  const notifiers = await app.notifiers();
  const selected = String(current || "").split(",").map((s) => s.trim()).filter(Boolean);
  const devices = app.data.user_devices || {};
  const options = notifiers.map((n) => {
    const owner = Object.values(devices).find((d) => d.device === n.service);
    return { value: n.service, label: owner ? `${n.name} (${owner.name})` : n.name };
  });
  for (const value of selected) if (!options.some((o) => o.value === value)) options.push({ value, label: `${value} (missing)` });
  return { options, selected };
}

export async function reminderForm(app, parent, kind) {
  const config = (app.data.reminders || {})[parent.id];
  const { options, selected } = await pickTargets(app, config ? config.targets || config.target : "");
  if (!options.length) {
    app.dialog({ title: "No devices found", body: h("p", null, "Reminders are sent with Home Assistant notify actions. Install the Home Assistant app on a phone, or set up another notify service, then try again."), actions: [{ label: "OK", primary: true }] });
    return;
  }
  const values = await app.form({
    title: `Reminder for ${parent.title}`,
    intro: "While there are open items, a notification listing them is sent at this interval.",
    fields: [
      { name: "targets", label: "Send to", type: "checks", value: selected, options, required: true },
      { name: "interval", label: "Every", type: "select", value: (config && config.interval) || "1 hour", options: ["30 minutes", "1 hour", "2 hours", "4 hours", "8 hours", "12 hours", "Once a day"].map((v) => ({ value: v, label: v })) },
      { name: "days", label: "Days", type: "select", value: (config && config.days) || "every_day", options: [{ value: "every_day", label: "Every day" }, { value: "weekdays", label: "Weekdays" }, { value: "weekends", label: "Weekends" }] },
      { name: "start", label: "From", type: "time", value: (config && config.start) || "08:00" },
      { name: "end", label: "Until", type: "time", value: (config && config.end) || "20:00" },
      { name: "custom_title", label: "Custom title (optional)", value: (config && config.custom_title) || "", maxlength: 120 },
      { name: "custom_message", label: "Custom message (optional)", type: "textarea", rows: 2, value: (config && config.custom_message) || "", maxlength: 500 },
    ],
    extraActions: config ? [{ id: "remove", label: "Turn off", danger: true }] : [],
  });
  if (!values) return;
  if (values.__action === "remove") {
    await app.call("remove_reminder", { item_id: parent.id }, { success: "Reminder turned off" });
    return;
  }
  await app.call("set_reminder", { item_id: parent.id, item_type: kind, targets: values.targets.join(","), interval: values.interval, days: values.days, start: values.start, end: values.end, custom_title: values.custom_title, custom_message: values.custom_message }, { success: "Reminder saved" });
}

export function avatar(name, color) {
  return h("span", { class: "avatar", style: { background: color }, "aria-hidden": "true" }, String(name || "?").trim().slice(0, 1).toUpperCase() || "?");
}

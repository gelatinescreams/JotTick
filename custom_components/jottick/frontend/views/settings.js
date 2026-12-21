import { h, formatStamp, recurringSummary } from "../lib.js";

const ask = (app, title, message, run) => async () => {
  if (await app.confirm({ title, message, confirmText: "Remove" })) await run();
};
import { pickTargets } from "./shared.js";
import { EVENT_TYPES } from "./calendar.js";

export function renderSettings(app) {
  const d = app.data;
  const findParent = (id) => (d.checklists || []).find((c) => c.id === id) || (d.tasks || []).find((t) => t.id === id);
  const legacy = Object.entries(d.legacy || {}).filter(([, on]) => on).map(([name]) => name.replace("_", " "));

  const reminders = Object.entries(d.reminders || {});
  const recurring = Object.entries(d.recurring || {});
  const scheduled = Object.entries(d.scheduled_notes || {});

  const remindersCard = h(
    "div",
    { class: "card" },
    h("h2", null, "Reminders and repeats"),
    !reminders.length && !recurring.length && !scheduled.length ? h("p", { class: "muted" }, "Nothing is set up. Use the ⋮ menu on a list to add a reminder or a repeat.") : null,
    reminders.length
      ? h("table", { class: "table" }, h("tbody", null, reminders.map(([id, c]) => {
          const parent = findParent(id);
          return h("tr", null, h("td", null, "🔔 ", parent ? parent.title : "Deleted list"), h("td", { class: "small muted" }, `${c.interval || "1 hour"}, ${String(c.days || "every_day").replace("_", " ")}, ${c.start} to ${c.end}`), h("td", null, h("button", { class: "btn small danger", onClick: ask(app, "Remove this reminder?", "No more reminder notifications for this list.", () => app.call("remove_reminder", { item_id: id }, { success: "Reminder removed" })) }, "Remove")));
        })))
      : null,
    recurring.length
      ? h("table", { class: "table" }, h("tbody", null, recurring.map(([key, c]) => {
          const parent = findParent(c.parent_id || key);
          let label = parent ? parent.title : "Deleted list";
          if (c.item_id && parent) {
            const stack = [...(parent.items || [])];
            while (stack.length) {
              const item = stack.shift();
              if (item.id === c.item_id) {
                label = `${parent.title}: ${item.text}`;
                break;
              }
              stack.push(...(item.children || []));
            }
          }
          return h("tr", null, h("td", null, "↻ ", label), h("td", { class: "small muted" }, recurringSummary(c)), h("td", null, h("button", { class: "btn small danger", onClick: ask(app, "Stop this repeat?", "Items will no longer reset on this schedule.", () => app.call("remove_recurring", { key }, { success: "Repeat removed" })) }, "Remove")));
        })))
      : null,
    d.user.is_admin && (reminders.length || recurring.length || scheduled.length)
      ? h(
          "div",
          { class: "row", style: { marginTop: "8px" } },
          [["reminders", "Clear all reminders", reminders.length], ["recurring", "Clear all repeats", recurring.length], ["scheduled_notes", "Clear all scheduled sends", scheduled.length]]
            .filter(([, , n]) => n)
            .map(([scope, label]) => h("button", { class: "btn small danger", onClick: ask(app, `${label}?`, "This removes them for everyone and cannot be undone.", () => app.call("clear_schedules", { scope }, { success: "Cleared" })) }, label))
        )
      : null,
    scheduled.length
      ? h("table", { class: "table" }, h("tbody", null, scheduled.map(([id, s]) => h("tr", null, h("td", null, "⏰ ", s.title), h("td", { class: "small muted" }, formatStamp(s.scheduled_time)), h("td", null, h("button", { class: "btn small danger", onClick: ask(app, "Cancel this scheduled send?", "The note will not be sent.", () => app.call("cancel_scheduled_note", { schedule_id: id }, { success: "Cancelled" })) }, "Cancel"))))))
      : null
  );

  const devices = Object.entries(d.user_devices || {});
  const aliasesByDevice = {};
  for (const [name, device] of Object.entries(d.aliases || {})) (aliasesByDevice[device] = aliasesByDevice[device] || []).push(name);
  const devicesCard = h(
    "div",
    { class: "card" },
    h("h2", null, "Phones and names"),
    h("p", { class: "muted small" }, "Save which phone belongs to whom, and names Assist can use, like mom or kitchen tablet."),
    devices.length ? h("table", { class: "table" }, h("tbody", null, devices.map(([uid, dev]) => h("tr", null, h("td", null, dev.name), h("td", { class: "small muted" }, dev.device), h("td", null, h("button", { class: "btn small danger", onClick: ask(app, `Forget the phone for ${dev.name}?`, "Reminders that use this person will not find a phone.", () => app.call("remove_user_device", { user_id: uid }, { success: "Removed" })) }, "Remove")))))) : null,
    Object.keys(aliasesByDevice).length ? h("table", { class: "table" }, h("tbody", null, Object.entries(aliasesByDevice).map(([device, names]) => h("tr", null, h("td", null, names.join(", ")), h("td", { class: "small muted" }, device), h("td", null, h("button", { class: "btn small danger", onClick: ask(app, "Remove these names?", `Assist will no longer know ${names.join(", ")}.`, () => app.call("remove_aliases", { device }, { success: "Names removed" })) }, "Remove")))))) : null,
    h(
      "div",
      { class: "row" },
      h("button", { class: "btn", onClick: async () => {
        const { options } = await pickTargets(app, "");
        if (!options.length) return app.toast("No phones found", null, true);
        const values = await app.form({ title: "Save my phone", fields: [{ name: "device", label: "My phone", type: "select", options }] });
        if (values) await app.call("set_user_device", { user_id: d.user.id, user_name: d.user.name, device: values.device }, { success: "Saved" });
      } }, "Save my phone"),
      h("button", { class: "btn", onClick: async () => {
        const { options } = await pickTargets(app, "");
        if (!options.length) return app.toast("No phones found", null, true);
        const values = await app.form({ title: "Add names", fields: [{ name: "device", label: "Phone", type: "select", options }, { name: "names", label: "Names", placeholder: "mom, kitchen", required: true }] });
        if (values) await app.call("set_aliases", { device: values.device, names: values.names }, { success: "Names saved" });
      } }, "Add names")
    )
  );

  const sources = d.ical_sources || [];
  const calendarCard = h(
    "div",
    { class: "card" },
    h("h2", null, "Calendars"),
    sources.length
      ? h("table", { class: "table" }, h("tbody", null, sources.map((s) => h("tr", null, h("td", null, s.name || "Calendar", h("div", { class: "small muted" }, s.url)), h("td", { class: "small muted" }, `${s.event_count || 0} events`, s.last_refresh ? `, ${formatStamp(s.last_refresh)}` : ""), h("td", null, d.user.is_admin ? h("button", { class: "btn small danger", onClick: async () => {
          if (await app.confirm({ title: `Remove ${s.name}?`, message: "Its events are removed from JotTick." })) await app.call("remove_ical_import", { source_id: s.id }, { success: "Removed" });
        } }, "Remove") : null)))))
      : h("p", { class: "muted" }, "No calendars imported."),
    h(
      "div",
      { class: "row" },
      d.user.is_admin ? h("button", { class: "btn", onClick: async () => {
        const values = await app.form({ title: "Import a calendar", intro: "Paste an iCal link (it often ends in .ics). Private links are never shown again after import.", fields: [{ name: "url", label: "iCal link", required: true, type: "url" }, { name: "name", label: "Name", maxlength: 60 }, { name: "auto", label: "Refresh it automatically", type: "checkbox", value: true }] });
        if (values) await app.call("import_ical", { url: values.url.trim(), name: values.name.trim() || undefined, auto_refresh: values.auto }, { success: "Imported" });
      } }, "Import a calendar") : null,
      d.user.is_admin && sources.length ? h("button", { class: "btn", onClick: () => app.call("refresh_ical_imports", {}, { success: "Refreshed" }) }, "Refresh now") : null,
      h("button", { class: "btn", onClick: async () => {
        const values = await app.form({
          title: "Download as iCal",
          fields: [
            { name: "filename", label: "File name", value: "jottick", required: true, maxlength: 60 },
            { name: "include_notes", label: "Notes", type: "checkbox", value: true },
            { name: "include_lists", label: "List due dates", type: "checkbox", value: true },
            { name: "include_tasks", label: "Task due dates", type: "checkbox", value: true },
            { name: "include_reminders", label: "Scheduled note sends", type: "checkbox", value: true },
          ],
          submitText: "Download",
        });
        if (!values) return;
        const name = values.filename.trim().replace(/\.ics$/i, "").replace(/\s+/g, "_").replace(/[^A-Za-z0-9_-]/g, "").slice(0, 64) || "jottick";
        const ok = await app.call("export_ical", { filename: name, include_notes: values.include_notes, include_lists: values.include_lists, include_tasks: values.include_tasks, include_reminders: values.include_reminders });
        if (ok) {
          try {
            await app.download(`/api/jottick/calendar/${encodeURIComponent(name)}.ics`, `${name}.ics`);
          } catch (err) {
            app.toast(err.message, null, true);
          }
        }
      } }, "Download as iCal")
    )
  );

  const set = (key, value) => app.call("update_settings", { settings: { [key]: value } });
  const calendarSettings = h(
    "div",
    { class: "card" },
    h("h2", null, "Calendar look"),
    h("label", { class: "row", style: { margin: "8px 0" } }, h("span", null, "Weeks start on"), h("select", { style: { width: "auto" }, "aria-label": "Weeks start on", onChange: (ev) => set("calendar_week_start", ev.target.value) }, [["sunday", "Sunday"], ["monday", "Monday"]].map(([v, l]) => h("option", { value: v, selected: app.setting("calendar_week_start", "sunday") === v }, l)))),
    h(
      "table",
      { class: "table" },
      h("thead", null, h("tr", null, h("th", null, "Show"), h("th", null, "What"), h("th", null, "Color"))),
      h(
        "tbody",
        null,
        EVENT_TYPES.map(([key, label, defColor, defShow]) =>
          h(
            "tr",
            null,
            h("td", null, h("input", { type: "checkbox", "aria-label": `Show ${label}`, checked: !!app.setting(`calendar_show_${key}`, defShow), onChange: (ev) => set(`calendar_show_${key}`, ev.target.checked) })),
            h("td", null, label),
            h("td", null, h("input", { type: "color", "aria-label": `${label} color`, value: String(app.setting(`calendar_color_${key}`, defColor)).toLowerCase(), style: { width: "56px", padding: "2px", minHeight: "36px" }, onChange: (ev) => set(`calendar_color_${key}`, ev.target.value) }))
          )
        )
      )
    ),
    h("p", { class: "muted small" }, "These are shared with everyone and with the classic dashboard.")
  );

  const maintenance = d.user.is_admin
    ? h(
        "div",
        { class: "card" },
        h("h2", null, "Clear points data"),
        h("p", { class: "muted small" }, "These cannot be undone."),
        h(
          "div",
          { class: "row" },
          [["history", "Points history"], ["prizes", "Prizes"], ["achievements", "Achievements"], ["user_achievements", "Earned achievements"], ["users", "People and their points"]].map(([scope, label]) =>
            h("button", { class: "btn small danger", onClick: async () => {
              if (await app.confirm({ title: `Clear ${label.toLowerCase()}?`, message: "This removes it for everyone and cannot be undone.", confirmText: "Clear" })) await app.call("clear_points_data", { scope }, { success: `Cleared ${label.toLowerCase()}` });
            } }, label)
          )
        )
      )
    : null;

  return h(
    "div",
    { class: "wrap stack" },
    legacy.length ? h("div", { class: "banner" }, `Your old JotTick automations for ${legacy.join(", ")} are still on, so JotTick leaves those to them. Update the JotTick package to let JotTick handle them.`) : null,
    remindersCard,
    devicesCard,
    calendarCard,
    calendarSettings,
    maintenance,
    h("p", { class: "muted small" }, `JotTick ${d.version}. Signed in as ${d.user.name}${d.user.is_admin ? " (admin)" : ""}${d.user.points_user ? `, points as ${app.pointsUserName(d.user.points_user)}` : ""}.`)
  );
}

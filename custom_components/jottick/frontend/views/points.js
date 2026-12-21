import { h, colorFor, formatStamp } from "../lib.js";
import { pickTargets, avatar } from "./shared.js";

function achIcon(a, fallback = "🏆") {
  if (a && a.image && a.image.startsWith("/api/jottick/media/")) return h("img", { class: "ach-img", "data-media": a.image, alt: "" });
  return fallback;
}

function everyone(app) {
  const d = app.data;
  const list = d.achievements || [];
  const rows = Object.values(d.points_users || {})
    .map((u) => ({ u, got: ((d.user_achievements || {})[u.id] || []).map((e) => ({ e, a: list.find((x) => x.id === (e.achievement_id || e.id || e)) })).filter((x) => x.a) }))
    .filter((x) => x.got.length);
  if (!rows.length) return null;
  const admin = d.user.is_points_admin;
  return h(
    "div",
    { class: "card" },
    h("h3", null, "Everyone's achievements"),
    h(
      "table",
      { class: "table" },
      h(
        "tbody",
        null,
        rows.map(({ u, got }) =>
          h(
            "tr",
            null,
            h("td", { style: { width: "30%" } }, h("span", { class: "row" }, avatar(u.name, colorFor(u.name)), u.name)),
            h(
              "td",
              null,
              h(
                "div",
                { class: "row" },
                got.map(({ e, a }) =>
                  h(
                    "span",
                    { class: "badge", style: { padding: "4px 8px" }, title: `${a.description || a.name}${e.awarded_at ? `, given ${formatStamp(e.awarded_at)}` : ""}` },
                    achIcon(a),
                    ` ${a.name}`,
                    admin
                      ? h("button", { class: "icon-btn", style: { width: "26px", height: "26px", fontSize: "13px" }, "aria-label": `Take back ${a.name} from ${u.name}`, onClick: async () => {
                          if (await app.confirm({ title: `Take back ${a.name}?`, message: `${u.name} loses this achievement.`, confirmText: "Take back" })) await app.call("revoke_achievement", { user_id: u.id, achievement_id: a.id }, { success: "Taken back" });
                        } }, "✕")
                      : null
                  )
                )
              )
            )
          )
        )
      )
    )
  );
}

function available(prize) {
  if (prize.quantity === undefined || prize.quantity === null || Number(prize.quantity) < 0) return Infinity;
  return Math.max(0, Number(prize.quantity) - Number(prize.redeemed_count || 0));
}

export function renderPoints(app) {
  const d = app.data;
  const users = Object.values(d.points_users || {}).sort((a, b) => (b.points || 0) - (a.points || 0));
  const meId = d.user.points_user;
  const me = meId ? d.points_users[meId] : null;
  const admin = d.user.is_points_admin;
  const prizes = d.points_prizes || [];
  const tab = app.ui.pointsTab || "mine";
  const showBoard = admin || app.setting("points_show_leaderboard", true);
  const showHistory = admin || app.setting("points_show_history", true);
  const tabs = [["mine", me ? "My points" : "Shop"], showBoard ? ["board", "Leaderboard"] : null, showHistory ? ["history", "History"] : null, admin ? ["admin", "Manage"] : null].filter(Boolean);

  const header = h("div", { class: "row", role: "tablist", "aria-label": "Points sections" }, tabs.map(([id, label]) => h("button", { class: `chip ${tab === id ? "active" : ""}`, role: "tab", "aria-selected": String(tab === id), onClick: () => { app.ui.pointsTab = id; app.requestRender(); } }, label)));

  if (!users.length && !admin) {
    return h("div", { class: "wrap" }, h("div", { class: "empty" }, h("h2", null, "Points are not set up"), h("p", null, "Ask an admin to add people under Points, Manage.")));
  }

  let body;
  if (tab === "board" && showBoard) body = leaderboard(app, users);
  else if (tab === "history" && showHistory) body = history(app);
  else if (tab === "admin" && admin) body = adminView(app, users);
  else body = mine(app, me, prizes);
  const off = !app.setting("points_enabled", true) ? h("div", { class: "banner" }, "Points are turned off, so only points admins see this page. Turn them back on under Manage.") : null;
  return h("div", { class: "wrap stack" }, off, header, body);
}

function mine(app, me, prizes) {
  const d = app.data;
  const people = Object.values(d.points_users || {});
  const buyerId = app.ui.buyer && d.points_users[app.ui.buyer] ? app.ui.buyer : me ? me.id : (people[0] || {}).id;
  const buyer = buyerId ? d.points_users[buyerId] : null;
  const sorted = prizes.slice().sort((a, b) => (a.cost || 0) - (b.cost || 0));
  const next = me ? sorted.find((p) => (p.cost || 0) > (me.points || 0) && available(p) > 0) : null;
  const earned = me ? (d.user_achievements || {})[me.id] || [] : [];
  const achievements = d.achievements || [];
  const top = me
    ? h(
        "div",
        { class: "card" },
        h("div", { class: "row" }, avatar(me.name, colorFor(me.name)), h("div", { style: { flex: 1 } }, h("h2", null, me.name), h("div", { class: "muted small" }, `${me.lifetime_points || 0} earned in total`)), h("div", { class: "stat" }, h("div", { class: "num" }, me.points || 0), h("div", { class: "muted small" }, "points"))),
        next
          ? h("div", { class: "stack", style: { marginTop: "12px" } }, h("div", { class: "small" }, `${next.cost - (me.points || 0)} more for ${next.name}`), h("div", { class: "progress", role: "progressbar", "aria-valuenow": me.points || 0, "aria-valuemax": next.cost }, h("span", { style: { width: `${Math.min(100, ((me.points || 0) / next.cost) * 100)}%`, background: "#f5b301" } })))
          : null
      )
    : h("div", { class: "banner" }, "Your Home Assistant user is not linked to a points person yet. You can still redeem for someone below, and an admin can link you under Manage.");
  const picker = people.length
    ? h("label", { class: "row" }, h("span", { class: "muted" }, "Who is buying"), h("select", { style: { width: "auto" }, "aria-label": "Who is buying", onChange: (ev) => { app.ui.buyer = ev.target.value; app.requestRender(); } }, people.map((u) => h("option", { value: u.id, selected: u.id === buyerId }, `${u.name} (${u.points || 0})`))))
    : null;

  const shop = sorted.length
    ? h(
        "div",
        { class: "grid" },
        sorted.map((p) => {
          const left = available(p);
          const out = left === 0;
          const afford = buyer && (buyer.points || 0) >= (p.cost || 0);
          return h(
            "article",
            { class: "card prize", "aria-label": p.name },
            p.image ? h("img", { "data-media": p.image.startsWith("/api/jottick/media/") ? p.image : null, src: p.image.startsWith("/api/jottick/media/") ? null : p.image, alt: "" }) : null,
            h("div", { class: "row" }, h("h3", { style: { flex: 1 } }, p.name), h("span", { class: "badge points" }, `★ ${p.cost}`)),
            p.description ? h("p", { class: "muted small", style: { margin: 0 } }, p.description) : null,
            h("div", { class: "small muted" }, out ? "Out of stock" : left === Infinity ? "Unlimited" : `${left} left`),
            buyer
              ? h("button", { class: "btn primary", disabled: out || !afford, onClick: () => redeem(app, buyer, p) }, out ? "Out of stock" : afford ? "Redeem" : `Need ${(p.cost || 0) - (buyer.points || 0)} more`)
              : null
          );
        })
      )
    : h("div", { class: "card empty" }, "No prizes yet.");

  const badges = achievements.length
    ? h(
        "div",
        { class: "card" },
        h("h3", null, "Achievements"),
        h(
          "div",
          { class: "row", style: { marginTop: "8px" } },
          achievements.map((a) => {
            const got = earned.some((e) => (e.achievement_id || e.id || e) === a.id);
            return h("span", { class: "badge", style: { opacity: got ? 1 : 0.45, padding: "6px 10px" }, title: a.description || "" }, got ? achIcon(a) : "🔒", ` ${a.name}`, a.points_threshold ? ` (${a.points_threshold})` : "");
          })
        )
      )
    : null;
  return h("div", { class: "stack" }, top, h("div", { class: "section-title" }, h("h2", null, "Prize shop"), picker), shop, me ? badges : null, everyone(app));
}

async function redeem(app, me, prize) {
  const mine = me.id === app.data.user.points_user;
  if (!(await app.confirm({ title: `Redeem ${prize.name}${mine ? "" : ` for ${me.name}`}?`, message: `This uses ${prize.cost} of ${mine ? "your" : `${me.name}'s`} ${me.points || 0} points.`, confirmText: "Redeem", danger: false }))) return;
  await app.call("redeem_prize", { user_id: me.id, prize_id: prize.id }, { success: `Redeemed ${prize.name}` });
}

function leaderboard(app, users) {
  if (!users.length) return h("div", { class: "card empty" }, "No people yet.");
  const d = app.data;
  const totals = [
    ["People", users.length],
    ["Points now", users.reduce((a, u) => a + (u.points || 0), 0)],
    ["Prizes", (d.points_prizes || []).length],
    ["Earned in total", users.reduce((a, u) => a + (u.lifetime_points || 0), 0)],
  ];
  const medals = ["🥇", "🥈", "🥉"];
  const admins = d.points_admins || [];
  return h(
    "div",
    { class: "stack" },
    h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))" } }, totals.map(([label, value]) => h("div", { class: "card stat" }, h("div", { class: "num" }, value), h("div", { class: "muted small" }, label)))),
    h(
      "div",
      { class: "card" },
      h(
        "table",
        { class: "table" },
        h("thead", null, h("tr", null, h("th", null, "#"), h("th", null, "Person"), h("th", null, "Points"), h("th", null, "Earned in total"))),
        h(
          "tbody",
          null,
          users.map((u, i) =>
            h(
              "tr",
              null,
              h("td", { style: { fontSize: i < 3 ? "20px" : null } }, medals[i] || i + 1),
              h("td", null, h("span", { class: "row" }, avatar(u.name, colorFor(u.name)), u.name, u.id === d.user.points_user ? h("span", { class: "badge" }, "You") : null, admins.includes(u.id) ? h("span", { class: "badge" }, "Admin") : null)),
              h("td", null, h("strong", null, u.points || 0)),
              h("td", null, u.lifetime_points || 0)
            )
          )
        )
      )
    )
  );
}

function history(app) {
  const entries = (app.data.points_history || []).slice().reverse();
  if (!entries.length) return h("div", { class: "card empty" }, "No points history yet.");
  const rows = entries.slice(0, 200).map((e) => {
    const amount = e.amount || 0;
    return h(
      "tr",
      null,
      h("td", { class: "small muted" }, formatStamp(e.timestamp)),
      h("td", null, e.user_name || app.pointsUserName(e.user_id)),
      h("td", null, e.reason || e.type || ""),
      h("td", { style: { color: amount < 0 ? "var(--jt-danger)" : "var(--jt-ok)", fontWeight: 600 } }, amount > 0 ? `+${amount}` : amount)
    );
  });
  const head = h("thead", null, h("tr", null, h("th", null, "When"), h("th", null, "Who"), h("th", null, "What"), h("th", null, "Points")));
  return h("div", { class: "card" }, h("table", { class: "table" }, head, h("tbody", null, rows)));
}

function adminView(app, users) {
  const d = app.data;
  const isHaAdmin = d.user.is_admin;
  const people = h(
    "div",
    { class: "card" },
    users.length
      ? h(
          "table",
          { class: "table" },
          h("thead", null, h("tr", null, h("th", null, "Person"), h("th", null, "Points"), h("th", null, "Linked to"), h("th", null, ""))),
          h(
            "tbody",
            null,
            users.map((u) =>
              h(
                "tr",
                null,
                h("td", null, h("span", { class: "row" }, avatar(u.name, colorFor(u.name)), u.name, (d.points_admins || []).includes(u.id) ? h("span", { class: "badge" }, "Points admin") : null)),
                h("td", null, u.points || 0),
                h("td", { class: "small muted" }, u.linked_ha_user ? "Home Assistant user" : "Not linked", u.linked_device ? `, ${u.linked_device.replace("notify.", "")}` : ""),
                h("td", null, h("button", { class: "icon-btn", "aria-label": `Options for ${u.name}`, onClick: (ev) => personMenu(app, u, ev.currentTarget) }, "⋮"))
              )
            )
          )
        )
      : h("p", { class: "muted" }, "Add the people who earn points."),
    h("button", { class: "btn", onClick: () => personForm(app, null) }, "+ Add person")
  );

  const prizes = h(
    "div",
    { class: "card" },
    (d.points_prizes || []).length
      ? h("table", { class: "table" }, h("tbody", null, (d.points_prizes || []).map((p) => h("tr", null, h("td", null, p.name), h("td", null, `★ ${p.cost}`), h("td", { class: "small muted" }, available(p) === Infinity ? "Unlimited" : `${available(p)} left`), h("td", null, h("button", { class: "icon-btn", "aria-label": `Options for ${p.name}`, onClick: (ev) => prizeMenu(app, p, ev.currentTarget) }, "⋮"))))))
      : h("p", { class: "muted" }, "No prizes yet."),
    h("button", { class: "btn", onClick: () => prizeForm(app, null) }, "+ Add prize")
  );

  const achievements = h(
    "div",
    { class: "card" },
    (d.achievements || []).length
      ? h("table", { class: "table" }, h("tbody", null, (d.achievements || []).map((a) => h("tr", null, h("td", null, h("span", { class: "row" }, achIcon(a), a.name)), h("td", { class: "small muted" }, a.points_threshold ? `Automatic at ${a.points_threshold} lifetime points` : "Given by hand"), h("td", null, h("button", { class: "icon-btn", "aria-label": `Options for ${a.name}`, onClick: (ev) => achievementMenu(app, a, ev.currentTarget) }, "⋮"))))))
      : h("p", { class: "muted" }, "No achievements yet."),
    h("button", { class: "btn", onClick: () => achievementForm(app, null) }, "+ Add achievement")
  );

  const set = (key, value) => app.call("update_settings", { settings: { [key]: value } });
  const toggle = (key, label) => h("label", { class: "field inline", style: { marginBottom: 0 } }, h("input", { type: "checkbox", checked: !!app.setting(key, true), onChange: (ev) => set(key, ev.target.checked) }), h("span", null, label));
  const number = (key, label) => h("label", { class: "row" }, h("span", null, label), h("input", { type: "number", min: 0, max: 100000, value: app.setting(key, 0), style: { width: "100px" }, "aria-label": label, onChange: (ev) => set(key, Number(ev.target.value) || 0) }));
  const settingsCard = h(
    "div",
    { class: "card stack" },
    toggle("points_enabled", "Points are on"),
    toggle("points_show_on_lists", "Show points on list items"),
    toggle("points_show_on_tasks", "Show points on task items"),
    toggle("points_allow_self_claim", "Let people claim points themselves"),
    toggle("points_show_leaderboard", "Show the leaderboard to everyone"),
    toggle("points_show_history", "Show the history to everyone"),
    number("points_default_list_item", "Default points for a list item"),
    number("points_default_task_item", "Default points for a task item"),
    h("p", { class: "muted small", style: { margin: 0 } }, "Default points count for items that have no points of their own when someone claims them.")
  );
  return h(
    "div",
    { class: "stack" },
    !d.self_claim ? h("div", { class: "banner" }, "Self claiming is off, so only points admins can claim points for items.") : null,
    h("div", { class: "section-title" }, h("h2", null, "Settings")),
    settingsCard,
    h("div", { class: "section-title" }, h("h2", null, "People")),
    people,
    h("div", { class: "section-title" }, h("h2", null, "Prizes")),
    prizes,
    h("div", { class: "section-title" }, h("h2", null, "Achievements")),
    achievements,
    isHaAdmin ? h("p", { class: "muted small" }, "Points admins can manage people, prizes and achievements. Home Assistant admins always can. Make someone a points admin from their options.") : null
  );
}

async function personForm(app, user) {
  let haUsers = [];
  if (app.data.user.is_admin) {
    try {
      haUsers = (await app.ws("jottick/ha_users")).users;
    } catch (err) {
      haUsers = [];
    }
  }
  const { options } = await pickTargets(app, "");
  const fields = [
    { name: "name", label: "Name", value: user ? user.name : "", required: true, maxlength: 60 },
    app.data.user.is_admin
      ? { name: "linked_ha_user", label: "Home Assistant user", type: "select", value: user ? user.linked_ha_user || "" : "", options: [{ value: "", label: "Not linked" }, ...haUsers.map((u) => ({ value: u.id, label: u.name }))], help: "Linked people get points for items they check off, and see My points." }
      : null,
    { name: "linked_device", label: "Phone for overdue alerts", type: "select", value: user ? user.linked_device || "" : "", options: [{ value: "", label: "None" }, ...options] },
  ].filter(Boolean);
  const values = await app.form({ title: user ? `Edit ${user.name}` : "Add person", fields });
  if (!values) return;
  const data = { name: values.name.trim(), linked_device: values.linked_device };
  if ("linked_ha_user" in values) data.linked_ha_user = values.linked_ha_user;
  if (user) await app.call("update_points_user", { user_id: user.id, ...data }, { success: "Saved" });
  else await app.call("create_points_user", data, { success: `Added ${data.name}` });
}

function personMenu(app, u, anchor) {
  const isPointsAdmin = (app.data.points_admins || []).includes(u.id);
  app.menu(anchor, [
    { label: "Edit", run: () => personForm(app, u) },
    { label: "Add or remove points", run: async () => {
      const values = await app.form({ title: `Points for ${u.name}`, fields: [{ name: "amount", label: "Amount (use a minus sign to remove)", type: "number", value: 10, required: true }, { name: "reason", label: "Reason", maxlength: 200 }] });
      if (values) await app.call("adjust_user_points", { user_id: u.id, amount: Number(values.amount), reason: values.reason || "Adjusted by an admin" }, { success: "Points updated" });
    } },
    { label: "Give an achievement", run: async () => {
      const list = app.data.achievements || [];
      if (!list.length) return app.toast("Add an achievement first", null, true);
      const values = await app.form({ title: `Achievement for ${u.name}`, fields: [{ name: "id", label: "Achievement", type: "select", options: list.map((a) => ({ value: a.id, label: a.name })) }] });
      if (values) await app.call("award_achievement", { user_id: u.id, achievement_id: values.id }, { success: "Awarded" });
    } },
    ...(((app.data.user_achievements || {})[u.id]) || []).map((e) => {
      const id = e.achievement_id || e.id || e;
      const a = (app.data.achievements || []).find((x) => x.id === id);
      return a ? { label: `Take back ${a.name}`, run: () => app.call("revoke_achievement", { user_id: u.id, achievement_id: id }, { success: "Taken back" }) } : null;
    }),
    app.data.user.is_admin ? { label: isPointsAdmin ? "Remove as points admin" : "Make points admin", run: () => app.call(isPointsAdmin ? "remove_points_admin" : "add_points_admin", { admin_id: u.id }, { success: "Saved" }) } : null,
    "-",
    { label: "Reset points to zero", danger: true, run: async () => {
      if (await app.confirm({ title: `Reset ${u.name}?`, message: "Their points go back to zero. Lifetime points stay.", confirmText: "Reset" })) await app.call("reset_user_points", { user_id: u.id }, { success: "Reset" });
    } },
    { label: "Delete person", danger: true, run: async () => {
      if (await app.confirm({ title: `Delete ${u.name}?`, message: "Their points and achievements are removed." })) await app.call("delete_points_user", { user_id: u.id }, { success: "Deleted" });
    } },
  ]);
}

async function prizeForm(app, prize) {
  const values = await app.form({
    title: prize ? `Edit ${prize.name}` : "Add prize",
    fields: [
      { name: "name", label: "Name", value: prize ? prize.name : "", required: true, maxlength: 80 },
      { name: "cost", label: "Cost in points", type: "number", min: 1, value: prize ? prize.cost : 100, required: true },
      { name: "quantity", label: "How many are available", type: "number", min: 0, value: prize && prize.quantity >= 0 ? prize.quantity : "", help: "Leave empty for unlimited. 0 means none are left." },
      { name: "description", label: "Description", type: "textarea", rows: 2, value: prize ? prize.description || "" : "", maxlength: 300 },
    ],
  });
  if (!values) return;
  const quantity = values.quantity === "" ? -1 : Math.max(0, Number(values.quantity));
  const data = { name: values.name.trim(), cost: Number(values.cost), description: values.description, quantity };
  if (prize) await app.call("update_prize", { prize_id: prize.id, ...data }, { success: "Saved" });
  else await app.call("create_prize", data, { success: `Added ${data.name}` });
}

function pickImage(app, url, field, id) {
  const input = h("input", { type: "file", accept: "image/*" });
  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return;
    const form = new FormData();
    form.append(field, id);
    form.append("file", file, file.name);
    try {
      await app.upload(url, form);
      app.toast("Picture saved");
    } catch (err) {
      app.toast(err.message, null, true);
    }
  });
  input.click();
}

function prizeMenu(app, p, anchor) {
  app.menu(anchor, [
    { label: "Edit", run: () => prizeForm(app, p) },
    { label: p.image ? "Change picture" : "Add a picture", run: () => pickImage(app, "/api/jottick/prize-upload", "prize_id", p.id) },
    "-",
    { label: "Delete", danger: true, run: async () => {
      if (await app.confirm({ title: `Delete ${p.name}?`, message: "It is removed from the shop." })) await app.call("delete_prize", { prize_id: p.id }, { success: "Deleted" });
    } },
  ]);
}

async function achievementForm(app, a) {
  const values = await app.form({
    title: a ? `Edit ${a.name}` : "Add achievement",
    fields: [
      { name: "name", label: "Name", value: a ? a.name : "", required: true, maxlength: 80 },
      { name: "description", label: "Description", value: a ? a.description || "" : "", maxlength: 200 },
      { name: "points_threshold", label: "Give automatically at this many lifetime points", type: "number", min: 0, value: a ? a.points_threshold || 0 : 0, help: "Use 0 to give it only by hand." },
    ],
  });
  if (!values) return;
  const data = { name: values.name.trim(), description: values.description, points_threshold: Number(values.points_threshold) || 0 };
  if (a) await app.call("update_achievement", { achievement_id: a.id, ...data }, { success: "Saved" });
  else await app.call("create_achievement", data, { success: `Added ${data.name}` });
}

function achievementMenu(app, a, anchor) {
  app.menu(anchor, [
    { label: "Edit", run: () => achievementForm(app, a) },
    { label: a.image ? "Change picture" : "Add a picture", run: () => pickImage(app, "/api/jottick/achievement-upload", "achievement_id", a.id) },
    "-",
    { label: "Delete", danger: true, run: async () => {
      if (await app.confirm({ title: `Delete ${a.name}?`, message: "Anyone who has it loses it." })) await app.call("delete_achievement", { achievement_id: a.id }, { success: "Deleted" });
    } },
  ]);
}

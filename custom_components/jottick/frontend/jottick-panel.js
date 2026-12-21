import { h, MediaSigner } from "./lib.js";
import { STYLES } from "./styles.js";
import { renderNotes } from "./views/notes.js";
import { renderLists } from "./views/lists.js";
import { renderCalendar } from "./views/calendar.js";
import { renderPoints } from "./views/points.js";
import { renderStats } from "./views/stats.js";
import { renderSettings } from "./views/settings.js";
import { quickAdd } from "./views/quick.js";

const VIEWS = [
  { id: "lists", label: "Lists", icon: "M3 5h2v2H3V5zm4 0h14v2H7V5zM3 11h2v2H3v-2zm4 0h14v2H7v-2zm-4 6h2v2H3v-2zm4 0h14v2H7v-2z", render: (app) => renderLists(app, "checklist") },
  { id: "tasks", label: "Tasks", icon: "M19 3h-4.18C14.4 1.84 13.3 1 12 1s-2.4.84-2.82 2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2zm-7 0a1 1 0 1 1 0 2 1 1 0 0 1 0-2zm-2 14l-4-4 1.41-1.41L10 14.17l6.59-6.59L18 9l-8 8z", render: (app) => renderLists(app, "task") },
  { id: "notes", label: "Notes", icon: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z", render: renderNotes },
  { id: "calendar", label: "Calendar", icon: "M19 4h-1V2h-2v2H8V2H6v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2zm0 16H5V10h14v10zM7 12h5v5H7z", render: renderCalendar },
  { id: "points", label: "Points", icon: "M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z", render: renderPoints },
  { id: "stats", label: "Stats", icon: "M5 9.2h3V19H5V9.2zM10.6 5h2.8v14h-2.8V5zm5.6 8H19v6h-2.8v-6z", render: renderStats },
  { id: "settings", label: "Settings", icon: "M19.14 12.94a7.07 7.07 0 0 0 0-1.88l2.03-1.58a.5.5 0 0 0 .12-.64l-1.92-3.32a.5.5 0 0 0-.61-.22l-2.39.96a7 7 0 0 0-1.62-.94l-.36-2.54A.5.5 0 0 0 13.9 2h-3.84a.5.5 0 0 0-.49.42l-.36 2.54a7 7 0 0 0-1.62.94l-2.39-.96a.5.5 0 0 0-.61.22L2.67 8.48a.5.5 0 0 0 .12.64l2.03 1.58a7.07 7.07 0 0 0 0 1.88l-2.03 1.58a.5.5 0 0 0-.12.64l1.92 3.32c.13.22.39.3.61.22l2.39-.96c.5.38 1.04.7 1.62.94l.36 2.54c.05.24.25.42.49.42h3.84c.24 0 .44-.18.49-.42l.36-2.54a7 7 0 0 0 1.62-.94l2.39.96c.22.08.48 0 .61-.22l1.92-3.32a.5.5 0 0 0-.12-.64l-2.03-1.58zM12 15.5A3.5 3.5 0 1 1 12 8.5a3.5 3.5 0 0 1 0 7z", render: renderSettings },
];

const MENU_ICON = "M3 18h18v-2H3v2zm0-5h18v-2H3v2zm0-7v2h18V6H3z";

export function icon(path, size = 24) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("d", path);
  p.setAttribute("fill", "currentColor");
  svg.appendChild(p);
  return svg;
}

class JotTickPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this.data = null;
    this.error = null;
    this.ui = this._loadUi();
    this.signer = new MediaSigner(() => this._hass);
    this._unsub = null;
    this._renderQueued = false;
    this._toastTimer = null;
    this._dialogs = [];
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._subscribe();
  }

  get hass() {
    return this._hass;
  }

  set narrow(value) {
    const changed = this._narrow !== value;
    this._narrow = value;
    if (changed) this.requestRender();
  }

  get narrow() {
    return !!this._narrow || window.innerWidth < 700;
  }

  set route(route) {
    this._route = route;
    this.requestRender();
  }

  set panel(panel) {
    this._panel = panel;
  }

  connectedCallback() {
    this.shadowRoot.innerHTML = "";
    this.shadowRoot.appendChild(h("style", null, STYLES));
    this.root = h("div", { class: "app" });
    this.overlay = h("div", { class: "overlay-root" });
    this.toastEl = h("div", { class: "toast", role: "status", "aria-live": "polite" });
    this.shadowRoot.append(this.root, this.overlay, this.toastEl);
    this._resize = () => this.requestRender();
    window.addEventListener("resize", this._resize);
    if (this._hass && !this._unsub) this._subscribe();
    this.requestRender();
  }

  disconnectedCallback() {
    window.removeEventListener("resize", this._resize);
    if (this._unsub) {
      this._unsub.then((unsub) => unsub()).catch(() => {});
      this._unsub = null;
    }
  }

  _subscribe() {
    if (!this._hass || this._unsub) return;
    this._unsub = this._hass.connection
      .subscribeMessage(
        (snapshot) => {
          this.data = snapshot;
          this.error = null;
          this.requestRender();
        },
        { type: "jottick/subscribe" }
      )
      .catch((err) => {
        this.error = err.message || "Could not connect to JotTick";
        this._unsub = null;
        this.requestRender();
      });
  }

  _loadUi() {
    try {
      const saved = JSON.parse(localStorage.getItem("jottick-ui") || "{}");
      return { drafts: {}, ...saved, open: saved.open || {} };
    } catch (err) {
      return { drafts: {}, open: {} };
    }
  }

  saveUi() {
    const keep = { drafts: this.ui.drafts, selected: this.ui.selected, filters: this.ui.filters, hideDone: this.ui.hideDone, hideDoneTasks: this.ui.hideDoneTasks, boardLayout: this.ui.boardLayout, taskMode: this.ui.taskMode, open: this.ui.open };
    try {
      localStorage.setItem("jottick-ui", JSON.stringify(keep));
    } catch (err) {
      this.ui.drafts = {};
    }
  }

  get views() {
    const settings = (this.data && this.data.settings) || {};
    const pointsOn = settings.points_enabled !== false || (this.data && this.data.user.is_points_admin);
    return VIEWS.filter((v) => v.id !== "points" || pointsOn);
  }

  setting(key, fallback) {
    const settings = (this.data && this.data.settings) || {};
    return key in settings ? settings[key] : fallback;
  }

  get view() {
    const path = (this._route && this._route.path) || "";
    const id = path.split("/").filter(Boolean)[0];
    return this.views.find((v) => v.id === id) || this.views[0];
  }

  get subpath() {
    const path = (this._route && this._route.path) || "";
    return path.split("/").filter(Boolean).slice(1);
  }

  go(path) {
    const url = `/jottick/${path}`;
    if (location.pathname === url) return;
    history.pushState(null, "", url);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  requestRender() {
    if (this._renderQueued || !this.root) return;
    this._renderQueued = true;
    setTimeout(() => {
      this._renderQueued = false;
      this._render();
    }, 0);
  }

  _render() {
    const active = this.shadowRoot.activeElement;
    const focusKey = active && active.dataset ? active.dataset.key : null;
    const selection = focusKey && typeof active.selectionStart === "number" ? [active.selectionStart, active.selectionEnd] : null;
    const main = this.root.querySelector(".main");
    const scroll = main ? main.scrollTop : 0;
    const view = this.view;

    const header = h(
      "header",
      { class: "topbar" },
      this.narrow
        ? h("button", { class: "icon-btn menu-btn", "aria-label": "Open the sidebar", onClick: () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })) }, icon(MENU_ICON))
        : null,
      h("div", { class: "brand" }, "JotTick"),
      this.data ? h("button", { class: "icon-btn", "aria-label": "Quick add", title: "Quick add", onClick: (ev) => quickAdd(this, ev.currentTarget) }, "＋") : null,
      this.data && this.data.user && this.setting("points_enabled", true) && this.data.user.points_user && this.data.points_users[this.data.user.points_user]
        ? h("button", { class: "chip points-chip", onClick: () => this.go("points"), "aria-label": "My points" }, `★ ${this.data.points_users[this.data.user.points_user].points || 0}`)
        : null
    );

    const nav = h(
      "nav",
      { class: "tabs", "aria-label": "JotTick sections" },
      this.views.map((v) =>
        h(
          "a",
          {
            href: `/jottick/${v.id}`,
            class: `tab ${v.id === view.id ? "active" : ""}`,
            "aria-current": v.id === view.id ? "page" : null,
            onClick: (ev) => {
              ev.preventDefault();
              this.go(v.id);
            },
          },
          icon(v.icon, 20),
          h("span", null, v.label)
        )
      )
    );

    let body;
    if (this.error) {
      body = h("div", { class: "empty" }, h("h2", null, "JotTick is not available"), h("p", null, this.error), h("button", { class: "btn primary", onClick: () => { this.error = null; this._subscribe(); this.requestRender(); } }, "Try again"));
    } else if (!this.data) {
      body = h("div", { class: "empty" }, h("div", { class: "spinner", role: "progressbar", "aria-label": "Loading" }));
    } else {
      try {
        body = view.render(this);
      } catch (err) {
        console.error(err);
        body = h("div", { class: "empty" }, h("h2", null, "Something went wrong"), h("p", null, String(err.message || err)));
      }
    }

    const mainEl = h("main", { class: `main view-${view.id}` }, body);
    this.root.replaceChildren(header, nav, mainEl);
    mainEl.scrollTop = scroll;
    this.signer.apply(this.root);
    if (focusKey) {
      const target = this.root.querySelector(`[data-key="${CSS.escape(focusKey)}"]`);
      if (target) {
        target.focus({ preventScroll: true });
        if (selection && typeof target.setSelectionRange === "function") {
          try {
            target.setSelectionRange(selection[0], selection[1]);
          } catch (err) {
            target.blur();
            target.focus({ preventScroll: true });
          }
        }
      }
    }
  }

  async call(service, data = {}, opts = {}) {
    try {
      const result = await this._hass.callWS({ type: "call_service", domain: "jottick", service, service_data: data, return_response: true });
      if (opts.success) this.toast(opts.success, opts.undo ? { label: "Undo", run: opts.undo } : null);
      return (result && result.response) || {};
    } catch (err) {
      const message = (err && (err.message || err.error || err.code)) || String(err);
      this.toast(message.replace(/^JotTick [a-z_]+: /, ""), null, true);
      if (opts.rethrow) throw err;
      return null;
    }
  }

  ws(type, extra = {}) {
    return this._hass.callWS({ type, ...extra });
  }

  async token() {
    const auth = this._hass.auth;
    if (auth.expired) await auth.refreshAccessToken();
    return auth.data.access_token;
  }

  async upload(url, form) {
    const token = await this.token();
    if (!token) throw new Error("Not signed in");
    const resp = await fetch(url, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form });
    let body = {};
    try {
      body = await resp.json();
    } catch (err) {
      body = {};
    }
    if (!resp.ok || body.success === false) throw new Error(body.error || `Upload failed (${resp.status})`);
    return body;
  }

  async download(url, filename) {
    const token = await this.token();
    if (!token) throw new Error("Not signed in");
    const resp = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
    if (!resp.ok) throw new Error(`Download failed (${resp.status})`);
    const blob = await resp.blob();
    const link = h("a", { href: URL.createObjectURL(blob), download: filename });
    this.shadowRoot.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }

  toast(message, action = null, isError = false) {
    clearTimeout(this._toastTimer);
    const parts = [h("span", null, message)];
    if (action) parts.push(h("button", { class: "toast-action", onClick: async () => { this.toastEl.classList.remove("show"); await action.run(); } }, action.label));
    this.toastEl.replaceChildren(...parts);
    this.toastEl.classList.toggle("error", isError);
    this.toastEl.classList.add("show");
    this._toastTimer = setTimeout(() => this.toastEl.classList.remove("show"), action ? 7000 : isError ? 6000 : 3000);
  }

  dialog({ title, body, actions = [], wide = false, onClose }) {
    const previous = this.shadowRoot.activeElement;
    let closed = false;
    const close = () => {
      if (closed) return;
      closed = true;
      wrap.remove();
      document.removeEventListener("keydown", onKey, true);
      this._dialogs = this._dialogs.filter((d) => d !== close);
      if (onClose) onClose();
      if (previous && previous.isConnected) previous.focus({ preventScroll: true });
    };
    const onKey = (ev) => {
      if (ev.key === "Escape" && this._dialogs[this._dialogs.length - 1] === close) {
        ev.stopPropagation();
        close();
      }
    };
    const titleId = `dlg-${Math.random().toString(36).slice(2)}`;
    const box = h(
      "div",
      { class: `dialog ${wide ? "wide" : ""}`, role: "dialog", "aria-modal": "true", "aria-labelledby": titleId },
      h("div", { class: "dialog-head" }, h("h2", { id: titleId }, title), h("button", { class: "icon-btn", "aria-label": "Close", onClick: close }, "✕")),
      h("div", { class: "dialog-body" }, body),
      actions.length
        ? h(
            "div",
            { class: "dialog-actions" },
            actions.map((a) =>
              h(
                "button",
                {
                  class: `btn ${a.primary ? "primary" : ""} ${a.danger ? "danger" : ""}`,
                  type: a.submit ? "submit" : "button",
                  disabled: a.disabled,
                  onClick: async (ev) => {
                    if (a.onClick) {
                      const btn = ev.currentTarget;
                      btn.disabled = true;
                      try {
                        const keep = await a.onClick(close);
                        if (keep !== true) close();
                      } finally {
                        if (btn.isConnected) btn.disabled = false;
                      }
                    } else close();
                  },
                },
                a.label
              )
            )
          )
        : null
    );
    const wrap = h("div", { class: "scrim", onMousedown: (ev) => { if (ev.target === wrap) close(); } }, box);
    this.overlay.appendChild(wrap);
    this._dialogs.push(close);
    document.addEventListener("keydown", onKey, true);
    requestAnimationFrame(() => {
      const focusable = box.querySelector(".dialog-body input:not([type=checkbox]), .dialog-body textarea, .dialog-body select") || box.querySelector(".dialog-actions .primary") || box.querySelector("button");
      if (focusable) focusable.focus();
    });
    return close;
  }

  confirm({ title, message, confirmText = "Delete", danger = true }) {
    return new Promise((resolve) => {
      let answered = false;
      this.dialog({
        title,
        body: h("p", null, message),
        actions: [
          { label: "Cancel", onClick: () => { answered = true; resolve(false); } },
          { label: confirmText, primary: !danger, danger, onClick: () => { answered = true; resolve(true); } },
        ],
        onClose: () => {
          if (!answered) resolve(false);
        },
      });
    });
  }

  form({ title, fields, submitText = "Save", intro, extraActions = [] }) {
    return new Promise((resolve) => {
      let done = false;
      const inputs = {};
      const errorEl = h("p", { class: "form-error", role: "alert" });
      const rows = fields.map((f) => {
        if (f.type === "note") return h("p", { class: "muted small" }, f.text);
        const id = `f-${f.name}-${Math.random().toString(36).slice(2, 7)}`;
        let input;
        if (f.type === "select") {
          input = h("select", { id }, f.options.map((o) => h("option", { value: o.value, selected: String(o.value) === String(f.value ?? "") }, o.label)));
        } else if (f.type === "textarea") {
          input = h("textarea", { id, rows: f.rows || 5, placeholder: f.placeholder || "", maxlength: f.maxlength || null }, f.value || "");
        } else if (f.type === "checkbox") {
          input = h("input", { id, type: "checkbox", checked: !!f.value });
        } else if (f.type === "checks") {
          input = h(
            "div",
            { class: "check-group", role: "group", "aria-label": f.label },
            f.options.map((o) => h("label", { class: "check-pill" }, h("input", { type: "checkbox", value: o.value, checked: (f.value || []).includes(o.value) }), h("span", null, o.label)))
          );
        } else {
          input = h("input", { id, type: f.type || "text", value: f.value ?? "", placeholder: f.placeholder || "", min: f.min, max: f.max, step: f.step, maxlength: f.maxlength || null, autocomplete: f.type === "password" ? "new-password" : "off" });
        }
        const row = f.type === "checkbox"
          ? h("label", { class: "field inline", for: id }, input, h("span", null, f.label))
          : h("div", { class: "field" }, h("label", { for: id }, f.label), input, f.help ? h("small", { class: "muted" }, f.help) : null);
        inputs[f.name] = { f, input, row };
        return row;
      });
      for (const { f, input } of Object.values(inputs)) {
        if (f.onPick) input.addEventListener("change", () => f.onPick(input.value, (name, value) => { if (inputs[name]) inputs[name].input.value = value; }));
      }
      const refresh = () => {
        const values = read();
        for (const { f, row } of Object.values(inputs)) if (f.showIf) row.style.display = f.showIf(values) ? "" : "none";
      };
      const read = () => {
        const values = {};
        for (const [name, { f, input }] of Object.entries(inputs)) {
          if (f.type === "checkbox") values[name] = input.checked;
          else if (f.type === "checks") values[name] = [...input.querySelectorAll("input:checked")].map((i) => i.value);
          else values[name] = input.value;
        }
        return values;
      };
      const submit = async (close) => {
        const values = read();
        for (const { f, row } of Object.values(inputs)) {
          if (row.style.display === "none") continue;
          if (f.required && (values[f.name] === "" || (Array.isArray(values[f.name]) && !values[f.name].length))) {
            errorEl.textContent = `${f.label} is required`;
            return true;
          }
        }
        done = true;
        resolve(values);
        close();
        return true;
      };
      const formEl = h("form", { class: "form", onSubmit: (ev) => { ev.preventDefault(); submit(closeFn); }, onChange: refresh }, intro ? h("p", { class: "muted" }, intro) : null, rows, errorEl, h("button", { type: "submit", class: "sr-only", tabindex: "-1", "aria-hidden": "true" }, submitText));
      refresh();
      const closeFn = this.dialog({
        title,
        body: formEl,
        actions: [
          ...extraActions.map((a) => ({ ...a, onClick: (close) => { done = true; resolve({ __action: a.id, ...read() }); close(); } })),
          { label: "Cancel" },
          { label: submitText, primary: true, onClick: submit },
        ],
        onClose: () => {
          if (!done) resolve(null);
        },
      });
    });
  }

  menu(anchor, items) {
    const rect = anchor.getBoundingClientRect();
    let closed = false;
    const close = () => {
      if (closed) return;
      closed = true;
      wrap.remove();
      document.removeEventListener("keydown", onKey, true);
      if (anchor.isConnected) anchor.focus({ preventScroll: true });
    };
    const onKey = (ev) => {
      if (ev.key === "Escape") {
        ev.stopPropagation();
        close();
      } else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        const buttons = [...list.querySelectorAll("button")];
        const idx = buttons.indexOf(this.shadowRoot.activeElement);
        const next = ev.key === "ArrowDown" ? (idx + 1) % buttons.length : (idx - 1 + buttons.length) % buttons.length;
        buttons[next].focus();
      }
    };
    const list = h(
      "div",
      { class: "menu", role: "menu" },
      items.filter(Boolean).map((item) =>
        item === "-"
          ? h("hr")
          : h("button", { role: "menuitem", class: item.danger ? "danger" : "", onClick: () => { close(); item.run(); } }, item.label)
      )
    );
    const wrap = h("div", { class: "menu-scrim", onMousedown: (ev) => { if (ev.target === wrap) close(); } }, list);
    this.overlay.appendChild(wrap);
    const width = 240;
    const left = Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8));
    const spaceBelow = window.innerHeight - rect.bottom - 12;
    const spaceAbove = rect.top - 12;
    list.style.left = `${left}px`;
    const needed = list.scrollHeight;
    if (needed > spaceBelow && spaceAbove > spaceBelow) {
      list.style.bottom = `${window.innerHeight - rect.top + 4}px`;
      list.style.maxHeight = `${spaceAbove}px`;
    } else {
      list.style.top = `${rect.bottom + 4}px`;
      list.style.maxHeight = `${spaceBelow}px`;
    }
    document.addEventListener("keydown", onKey, true);
    requestAnimationFrame(() => {
      const first = list.querySelector("button");
      if (first) first.focus();
    });
  }

  draft(key, value) {
    if (value === undefined) return this.ui.drafts[key] || "";
    if (value) this.ui.drafts[key] = value;
    else delete this.ui.drafts[key];
    this._saveDrafts();
    return value;
  }

  _saveDrafts() {
    clearTimeout(this._draftTimer);
    this._draftTimer = setTimeout(() => this.saveUi(), 400);
  }

  pointsUserName(id) {
    const user = this.data && this.data.points_users[id];
    return user ? user.name : "";
  }

  notifiers() {
    if (!this._notifiers) {
      this._notifiers = this.ws("jottick/notifiers")
        .then((r) => r.notifiers)
        .catch(() => []);
    }
    return this._notifiers;
  }
}

if (!customElements.get("jottick-panel")) customElements.define("jottick-panel", JotTickPanel);

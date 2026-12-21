import { h, isLocked, isMarkdown, stripMarker, renderMarkdown, sanitizeHtml, plainText, encryptContent, decryptContent, formatStamp, MD_MARKER } from "../lib.js";
import { pickTargets } from "./shared.js";

const unlocked = new Map();

function bodyFor(content) {
  const text = stripMarker(content);
  return isMarkdown(content) ? renderMarkdown(text) : sanitizeHtml(text);
}

export function renderNotes(app) {
  const notes = (app.data.notes || []).slice().sort((a, b) => String(b.updatedAt || b.createdAt || "").localeCompare(String(a.updatedAt || a.createdAt || "")));
  const query = (app.ui.noteQuery || "").trim().toLowerCase();
  const shown = query
    ? notes.filter((n) => (n.title || "").toLowerCase().includes(query) || (!isLocked(n.content) && plainText(n.content).toLowerCase().includes(query)) || (unlocked.get(n.id) && unlocked.get(n.id).text.toLowerCase().includes(query)))
    : notes;

  const toolbar = h(
    "div",
    { class: "toolbar" },
    h("input", { type: "search", placeholder: "Search notes", "aria-label": "Search notes", "data-key": "note-search", value: app.ui.noteQuery || "", onInput: (ev) => { app.ui.noteQuery = ev.target.value; app.requestRender(); } })
  );

  const grid = shown.length
    ? h("div", { class: "grid" }, shown.map((note) => noteCard(app, note)))
    : h("div", { class: "empty" }, notes.length ? h("p", null, "No notes match your search.") : [h("h2", null, "No notes yet"), h("p", null, "Write your first note above. Notes can use Markdown, hold photos, be locked with a password and be sent to phones.")]);

  return h("div", { class: "wrap stack" }, composer(app), toolbar, grid);
}

function composer(app) {
  const open = !!(app.ui.open && app.ui.open.composer);
  const d = (k) => app.draft(`note-new-${k}`);
  const files = app._noteFiles || [];
  const details = h(
    "details",
    { class: "card composer", open: open || null, onToggle: (ev) => { app.ui.open = { ...app.ui.open, composer: ev.target.open }; app.saveUi(); } },
    h("summary", null, "＋ New note")
  );
  const title = h("input", { type: "text", placeholder: "Title", "aria-label": "Note title", "data-key": "note-new-title", maxlength: 200, value: d("title"), onInput: (ev) => app.draft("note-new-title", ev.target.value) });
  const markdown = d("format") !== "html";
  const content = h("textarea", { rows: 6, placeholder: markdown ? "Write in Markdown: **bold**, # heading, - list, - [ ] task" : "Content (simple HTML tags allowed)", "aria-label": "Note content", "data-key": "note-new-content", value: d("content"), onInput: (ev) => app.draft("note-new-content", ev.target.value) });
  const lock = !!app.ui.noteLock;
  const pwd = h("input", { type: "password", placeholder: "Password", "aria-label": "Password for the locked note", autocomplete: "new-password", style: { display: lock ? null : "none" } });
  const fileInput = h("input", { type: "file", accept: "image/*", multiple: true, class: "sr-only", id: "note-files", onChange: (ev) => { app._noteFiles = [...files, ...ev.target.files].slice(0, 12); app.requestRender(); } });
  const status = h("p", { class: "small muted", role: "status" });
  const create = async (ev) => {
    const btn = ev.currentTarget;
    const t = title.value.trim();
    if (!t) {
      status.textContent = "Add a title first";
      title.focus();
      return;
    }
    if (lock && !pwd.value) {
      status.textContent = "Enter a password to lock the note";
      pwd.focus();
      return;
    }
    btn.disabled = true;
    try {
      let body = content.value;
      if (markdown) body = MD_MARKER + body;
      if (lock) {
        status.textContent = "Locking…";
        body = await encryptContent(body, pwd.value);
      }
      const note = await app.call("create_note", { title: t, content: body });
      if (!note || !note.id) return;
      let failed = 0;
      for (let i = 0; i < files.length; i++) {
        status.textContent = `Uploading photo ${i + 1} of ${files.length}…`;
        const form = new FormData();
        form.append("note_id", note.id);
        form.append("file", files[i], files[i].name);
        try {
          await app.upload("/api/jottick/upload", form);
        } catch (err) {
          failed += 1;
          app.toast(`${files[i].name}: ${err.message}`, null, true);
        }
      }
      app._noteFiles = [];
      app.draft("note-new-title", "");
      app.draft("note-new-content", "");
      app.ui.noteLock = false;
      app.ui.open = { ...app.ui.open, composer: false };
      app.saveUi();
      if (!failed) app.toast("Note created");
      app.requestRender();
    } finally {
      if (btn.isConnected) btn.disabled = false;
    }
  };
  details.append(
    h(
      "div",
      { class: "stack" },
      title,
      h("div", { class: "row", role: "group", "aria-label": "Format" }, [["md", "Markdown"], ["html", "HTML"]].map(([id, label]) => h("button", { class: `chip ${(markdown ? "md" : "html") === id ? "active" : ""}`, "aria-pressed": String((markdown ? "md" : "html") === id), onClick: () => { app.draft("note-new-format", id === "html" ? "html" : ""); app.requestRender(); } }, label))),
      content,
      files.length
        ? h("div", { class: "thumbs" }, files.map((f, i) => h("div", { class: "thumb" }, h("img", { src: URL.createObjectURL(f), alt: f.name }), h("button", { class: "icon-btn", style: { position: "absolute", top: "0", right: "0", background: "rgba(0,0,0,.5)", color: "#fff" }, "aria-label": `Remove ${f.name}`, onClick: () => { app._noteFiles = files.filter((_, j) => j !== i); app.requestRender(); } }, "✕"))))
        : null,
      h(
        "div",
        { class: "row" },
        h("label", { class: "btn", for: "note-files", tabindex: "0", onKeydown: (ev) => { if (ev.key === "Enter") fileInput.click(); } }, "📷 Add photos"),
        fileInput,
        h("label", { class: "field inline", style: { marginBottom: 0 } }, h("input", { type: "checkbox", checked: lock, onChange: (ev) => { app.ui.noteLock = ev.target.checked; pwd.style.display = ev.target.checked ? "" : "none"; if (ev.target.checked) pwd.focus(); } }), h("span", null, "Lock with a password")),
        pwd,
        h("span", { class: "spacer" }),
        h("button", { class: "btn primary", onClick: create }, "Create")
      ),
      status
    )
  );
  return details;
}

function noteCard(app, note) {
  const locked = isLocked(note.content);
  const opened = unlocked.get(note.id);
  const schedules = Object.entries(app.data.scheduled_notes || {}).filter(([, s]) => s.note_id === note.id);
  let body;
  if (locked && !opened) {
    body = h("div", { class: "row" }, h("span", { class: "muted" }, "🔒 Locked"), h("button", { class: "btn small", onClick: () => unlockDialog(app, note) }, "Unlock"));
  } else {
    const content = opened ? opened.text : note.content;
    body = h("div", { class: "note-body", html: bodyFor(content) });
  }
  const images = note.images || [];
  return h(
    "article",
    { class: "card note-card", "aria-label": note.title },
    h("div", { class: "row" }, h("h3", { style: { flex: 1, minWidth: 0, overflowWrap: "anywhere" } }, note.title), locked ? h("span", { title: "Locked note", "aria-label": "Locked" }, opened ? "🔓" : "🔒") : null, h("button", { class: "icon-btn", "aria-label": `Options for ${note.title}`, onClick: (ev) => noteMenu(app, note, ev.currentTarget) }, "⋮")),
    body,
    images.length
      ? h("div", { class: "thumbs" }, images.map((img, i) => h("div", { class: "thumb" }, h("img", { "data-media": img.url, alt: img.caption || `Photo ${i + 1}`, tabindex: "0", onClick: () => imageDialog(app, note, img), onKeydown: (ev) => { if (ev.key === "Enter") imageDialog(app, note, img); } }), img.caption ? h("span", { class: "cap" }, img.caption) : null)))
      : null,
    schedules.length ? h("div", { class: "row small" }, schedules.map(([id, s]) => h("span", { class: "badge" }, `⏰ ${formatStamp(s.scheduled_time)}`, h("button", { class: "icon-btn", style: { width: "28px", height: "28px" }, "aria-label": "Cancel this scheduled send", onClick: () => app.call("cancel_scheduled_note", { schedule_id: id }, { success: "Scheduled send cancelled" }) }, "✕")))) : null,
    h("div", { class: "small muted" }, `Updated ${formatStamp(note.updatedAt || note.createdAt)}`)
  );
}

async function unlockDialog(app, note) {
  const values = await app.form({ title: `Unlock ${note.title}`, fields: [{ name: "password", label: "Password", type: "password", required: true }], submitText: "Unlock" });
  if (!values) return;
  try {
    const text = await decryptContent(note.content, values.password);
    unlocked.set(note.id, { text, password: values.password });
    app.requestRender();
  } catch (err) {
    app.toast(err.message, null, true);
  }
}

function noteMenu(app, note, anchor) {
  const locked = isLocked(note.content);
  const opened = unlocked.get(note.id);
  app.menu(anchor, [
    { label: "Edit", run: () => (locked && !opened ? unlockDialog(app, note).then(() => unlocked.get(note.id) && editDialog(app, note)) : editDialog(app, note)) },
    { label: "Add photos", run: () => addPhotos(app, note) },
    locked && opened ? { label: "Lock again", run: () => { unlocked.delete(note.id); app.requestRender(); } } : null,
    locked && opened ? { label: "Change password", run: () => changePassword(app, note) } : null,
    locked && opened ? { label: "Remove the lock", run: async () => {
      await app.call("update_note", { note_id: note.id, content: opened.text }, { success: "Lock removed" });
      unlocked.delete(note.id);
    } } : null,
    !locked ? { label: "Lock with a password", run: () => changePassword(app, note) } : null,
    { label: "Send to a phone now", run: () => sendDialog(app, note, false) },
    { label: "Schedule a send", run: () => sendDialog(app, note, true) },
    { label: "Duplicate", run: () => app.call("duplicate_note", { note_id: note.id }, { success: "Duplicated" }) },
    "-",
    { label: "Delete", danger: true, run: async () => {
      if (await app.confirm({ title: `Delete ${note.title}?`, message: "The note and its photos are removed. This cannot be undone." })) {
        await app.call("delete_note", { note_id: note.id }, { success: `Deleted ${note.title}` });
        unlocked.delete(note.id);
      }
    } },
  ]);
}

async function editDialog(app, note) {
  const opened = unlocked.get(note.id);
  const raw = opened ? opened.text : note.content || "";
  const md = isMarkdown(raw);
  const values = await app.form({
    title: "Edit note",
    fields: [
      { name: "title", label: "Title", value: note.title, required: true, maxlength: 200 },
      { name: "format", label: "Format", type: "select", value: md ? "md" : "html", options: [{ value: "md", label: "Markdown" }, { value: "html", label: "HTML" }] },
      { name: "content", label: "Content", type: "textarea", rows: 12, value: stripMarker(raw) },
    ],
  });
  if (!values) return;
  let content = values.format === "md" ? MD_MARKER + values.content : values.content;
  if (opened) {
    const plain = content;
    content = await encryptContent(content, opened.password);
    unlocked.set(note.id, { text: plain, password: opened.password });
  }
  await app.call("update_note", { note_id: note.id, title: values.title.trim(), content }, { success: "Saved" });
}

async function changePassword(app, note) {
  const opened = unlocked.get(note.id);
  const values = await app.form({
    title: opened ? "Change password" : "Lock note",
    intro: "Nobody can read a locked note without the password, and it cannot be recovered if you forget it.",
    fields: [
      { name: "password", label: "New password", type: "password", required: true },
      { name: "again", label: "Repeat the password", type: "password", required: true },
    ],
  });
  if (!values) return;
  if (values.password !== values.again) {
    app.toast("The passwords do not match", null, true);
    return;
  }
  const plain = opened ? opened.text : note.content || "";
  const content = await encryptContent(plain, values.password);
  const ok = await app.call("update_note", { note_id: note.id, content }, { success: opened ? "Password changed" : "Note locked" });
  if (ok) unlocked.delete(note.id);
}

async function addPhotos(app, note) {
  const input = h("input", { type: "file", accept: "image/*", multiple: true });
  input.addEventListener("change", async () => {
    const files = [...input.files];
    let done = 0;
    for (const file of files) {
      const form = new FormData();
      form.append("note_id", note.id);
      form.append("file", file, file.name);
      try {
        await app.upload("/api/jottick/upload", form);
        done += 1;
      } catch (err) {
        app.toast(`${file.name}: ${err.message}`, null, true);
      }
    }
    if (done) app.toast(`Added ${done} photo${done === 1 ? "" : "s"}`);
  });
  input.click();
}

function imageDialog(app, note, img) {
  const images = note.images || [];
  const idx = images.findIndex((i) => i.id === img.id);
  const picture = h("img", { class: "lightbox", alt: img.caption || "Photo" });
  app.signer.sign(img.url).then((path) => (picture.src = path)).catch(() => (picture.alt = "Image unavailable"));
  const caption = h("input", { type: "text", value: img.caption || "", placeholder: "Caption", "aria-label": "Caption", maxlength: 200 });
  const reorder = async (delta) => {
    const ids = images.map((i) => i.id);
    const [moved] = ids.splice(idx, 1);
    ids.splice(idx + delta, 0, moved);
    await app.call("reorder_note_images", { note_id: note.id, image_ids: ids }, { success: "Moved" });
  };
  app.dialog({
    title: note.title,
    wide: true,
    body: h("div", { class: "stack" }, picture, caption),
    actions: [
      { label: "Delete photo", danger: true, onClick: async () => {
        if (!(await app.confirm({ title: "Delete this photo?", message: "It cannot be undone." }))) return true;
        await app.call("delete_note_image", { note_id: note.id, image_id: img.id }, { success: "Photo deleted" });
      } },
      idx > 0 ? { label: "Move earlier", onClick: () => reorder(-1) } : null,
      idx < images.length - 1 ? { label: "Move later", onClick: () => reorder(1) } : null,
      { label: "Save caption", primary: true, onClick: () => app.call("update_note_image_caption", { note_id: note.id, image_id: img.id, caption: caption.value.trim() }, { success: "Caption saved" }) },
    ].filter(Boolean),
  });
}

async function sendDialog(app, note, schedule) {
  const { options } = await pickTargets(app, "");
  if (!options.length) {
    app.toast("No devices can receive notifications", null, true);
    return;
  }
  const now = new Date(Date.now() + 60 * 60 * 1000);
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const values = await app.form({
    title: schedule ? "Schedule a send" : "Send now",
    intro: isLocked(note.content) ? "Locked notes are sent as a short message that asks the reader to open JotTick." : null,
    fields: [
      { name: "targets", label: "Send to", type: "checks", options, value: [], required: true },
      schedule ? { name: "when", label: "When", type: "datetime-local", value: local, required: true } : null,
      schedule ? { name: "auto_delete", label: "Delete the note after it is sent", type: "checkbox", value: false } : null,
    ].filter(Boolean),
    submitText: schedule ? "Schedule" : "Send",
  });
  if (!values) return;
  if (schedule) {
    const when = new Date(values.when);
    await app.call("schedule_note", { note_id: note.id, targets: values.targets.join(","), scheduled_time: when.toISOString(), auto_delete: values.auto_delete }, { success: `Scheduled for ${formatStamp(when.toISOString())}` });
  } else {
    await app.call("send_note", { note_id: note.id, targets: values.targets.join(",") }, { success: "Sent" });
  }
}

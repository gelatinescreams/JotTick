export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  if (props) {
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "class") el.className = value;
      else if (key === "style" && typeof value === "object") Object.assign(el.style, value);
      else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2).toLowerCase(), value);
      else if (key === "html") el.innerHTML = value;
      else if (key === "value") el.value = value;
      else if (key === "checked") el.checked = !!value;
      else if (key === "dataset") Object.assign(el.dataset, value);
      else if (value === true) el.setAttribute(key, "");
      else el.setAttribute(key, value);
    }
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) append(el, child);
    else if (child instanceof Node) el.appendChild(child);
    else el.appendChild(document.createTextNode(String(child)));
  }
}

export function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export const MD_MARKER = "<!--MD-->";
export const ENC_PREFIX = "<!--ENC:";

export function isLocked(content) {
  return typeof content === "string" && content.startsWith(ENC_PREFIX);
}

export function isMarkdown(content) {
  return typeof content === "string" && content.startsWith(MD_MARKER);
}

export function stripMarker(content) {
  return isMarkdown(content) ? content.slice(MD_MARKER.length) : content || "";
}

function inlineMd(text) {
  let out = escapeHtml(text);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/__([^_]+)__/g, "<strong>$1</strong>");
  out = out.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
  out = out.replace(/~~([^~]+)~~/g, "<s>$1</s>");
  out = out.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, label, url) => {
    const safe = /^(https?:|mailto:|\/)/i.test(url.replace(/&amp;/g, "&")) ? url : "#";
    return `<a href="${safe}" target="_blank" rel="noopener noreferrer">${label}</a>`;
  });
  return out;
}

export function renderMarkdown(source) {
  const lines = String(source || "").replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let list = null;
  let inCode = false;
  let code = [];
  const closeList = () => {
    if (list) {
      html.push(`</${list}>`);
      list = null;
    }
  };
  for (const raw of lines) {
    if (raw.trim().startsWith("```")) {
      if (inCode) {
        html.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
        code = [];
        inCode = false;
      } else {
        closeList();
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      code.push(raw);
      continue;
    }
    const line = raw.trimEnd();
    let m;
    if (!line.trim()) {
      closeList();
      continue;
    }
    if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      closeList();
      const level = Math.min(m[1].length + 2, 6);
      html.push(`<h${level}>${inlineMd(m[2])}</h${level}>`);
    } else if (/^(-{3,}|\*{3,})$/.test(line.trim())) {
      closeList();
      html.push("<hr>");
    } else if ((m = line.match(/^>\s?(.*)$/))) {
      closeList();
      html.push(`<blockquote>${inlineMd(m[1])}</blockquote>`);
    } else if ((m = line.match(/^\s*[-*+]\s+\[( |x|X)\]\s+(.*)$/))) {
      if (list !== "ul") {
        closeList();
        html.push('<ul class="md-tasks">');
        list = "ul";
      }
      const done = m[1].toLowerCase() === "x";
      html.push(`<li class="${done ? "done" : ""}"><span class="md-box">${done ? "☑" : "☐"}</span> ${inlineMd(m[2])}</li>`);
    } else if ((m = line.match(/^\s*[-*+]\s+(.*)$/))) {
      if (list !== "ul") {
        closeList();
        html.push("<ul>");
        list = "ul";
      }
      html.push(`<li>${inlineMd(m[1])}</li>`);
    } else if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
      if (list !== "ol") {
        closeList();
        html.push("<ol>");
        list = "ol";
      }
      html.push(`<li>${inlineMd(m[1])}</li>`);
    } else {
      closeList();
      html.push(`<p>${inlineMd(line)}</p>`);
    }
  }
  if (inCode) html.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
  closeList();
  return html.join("");
}

const ALLOWED_TAGS = new Set([
  "B", "STRONG", "I", "EM", "U", "S", "P", "BR", "DIV", "SPAN", "UL", "OL", "LI", "H1", "H2", "H3", "H4", "H5", "H6",
  "BLOCKQUOTE", "PRE", "CODE", "A", "IMG", "TABLE", "THEAD", "TBODY", "TR", "TD", "TH", "HR", "SMALL", "MARK", "SUB", "SUP",
]);

export function sanitizeHtml(source) {
  const doc = new DOMParser().parseFromString(`<div>${source || ""}</div>`, "text/html");
  const root = doc.body.firstElementChild;
  const walk = (node) => {
    for (const child of [...node.childNodes]) {
      if (child.nodeType === Node.COMMENT_NODE) {
        child.remove();
        continue;
      }
      if (child.nodeType !== Node.ELEMENT_NODE) continue;
      if (!ALLOWED_TAGS.has(child.tagName)) {
        if (["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "SVG", "MATH", "FORM", "TEMPLATE", "LINK", "META"].includes(child.tagName)) {
          child.remove();
        } else {
          walk(child);
          child.replaceWith(...child.childNodes);
        }
        continue;
      }
      for (const attr of [...child.attributes]) {
        const name = attr.name.toLowerCase();
        const keep =
          (child.tagName === "A" && name === "href") ||
          (child.tagName === "IMG" && (name === "src" || name === "alt")) ||
          ((child.tagName === "TD" || child.tagName === "TH") && (name === "colspan" || name === "rowspan"));
        if (!keep) child.removeAttribute(attr.name);
      }
      if (child.tagName === "A") {
        const href = child.getAttribute("href") || "";
        if (!/^(https?:|mailto:|\/)/i.test(href)) child.removeAttribute("href");
        child.setAttribute("target", "_blank");
        child.setAttribute("rel", "noopener noreferrer");
      }
      if (child.tagName === "IMG") {
        const src = child.getAttribute("src") || "";
        if (src.startsWith("/api/jottick/media/")) {
          child.setAttribute("data-media", src);
          child.removeAttribute("src");
        } else if (!/^data:image\/(png|jpe?g|gif|webp);/i.test(src)) {
          const label = document.createElement("span");
          label.className = "blocked-img";
          label.textContent = "Outside image not loaded";
          child.replaceWith(label);
          continue;
        }
      }
      walk(child);
    }
  };
  walk(root);
  return root.innerHTML;
}

export function plainText(content) {
  if (isLocked(content)) return "";
  const text = stripMarker(content);
  if (isMarkdown(content)) return text;
  const doc = new DOMParser().parseFromString(`<div>${sanitizeHtml(text)}</div>`, "text/html");
  return doc.body.textContent || "";
}

const b64 = (buf) => {
  const bytes = new Uint8Array(buf);
  let out = "";
  for (let i = 0; i < bytes.length; i += 8192) out += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
  return btoa(out);
};
const unb64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));

async function deriveKey(password, salt, usage) {
  const material = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", salt, iterations: 100000, hash: "SHA-256" }, material, { name: "AES-GCM", length: 256 }, false, [usage]);
}

export async function encryptContent(plain, password) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await deriveKey(password, salt, "encrypt");
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, new TextEncoder().encode(plain));
  return `${ENC_PREFIX}${b64(salt)}:${b64(iv)}-->${b64(data)}`;
}

export async function decryptContent(content, password) {
  const match = /^<!--ENC:([^:]+):([^-]+)-->(.*)$/s.exec(content || "");
  if (!match) throw new Error("This note is not locked");
  const key = await deriveKey(password, unb64(match[1]), "decrypt");
  try {
    const data = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(match[2]) }, key, unb64(match[3]));
    return new TextDecoder().decode(data);
  } catch (err) {
    throw new Error("Wrong password");
  }
}

export function ordinal(n) {
  const v = n % 100;
  if (v >= 11 && v <= 13) return `${n}th`;
  return `${n}${{ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th"}`;
}

export const pad = (n) => String(n).padStart(2, "0");

export function todayStr(date = new Date()) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function addDays(dateStr, days) {
  const [y, m, d] = dateStr.split("-").map(Number);
  return todayStr(new Date(y, m - 1, d + days));
}

export function formatDate(dateStr, opts = {}) {
  if (!dateStr) return "";
  const [y, m, d] = dateStr.slice(0, 10).split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const today = todayStr();
  if (!opts.full) {
    if (dateStr === today) return "Today";
    if (dateStr === addDays(today, 1)) return "Tomorrow";
    if (dateStr === addDays(today, -1)) return "Yesterday";
  }
  return date.toLocaleDateString(undefined, { weekday: opts.full ? "long" : "short", month: "short", day: "numeric", year: y !== new Date().getFullYear() ? "numeric" : undefined });
}

export function formatTime(time) {
  if (!time) return "";
  const [hh, mm] = time.split(":").map(Number);
  const date = new Date(2000, 0, 1, hh, mm);
  return date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export function formatStamp(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export function flatten(items, prefix = "", depth = 0, parent = null, out = []) {
  (items || []).forEach((item, i) => {
    const path = prefix ? `${prefix}.${i}` : String(i);
    out.push({ item, path, depth, parent });
    if (item.children && item.children.length) flatten(item.children, path, depth + 1, item, out);
  });
  return out;
}

export function isDone(item, kind) {
  return kind === "task" ? item.status === "completed" : !!item.completed;
}

export function dueState(item, kind) {
  if (!item.dueDate || isDone(item, kind)) return "";
  const today = todayStr();
  if (item.dueDate < today) return "overdue";
  if (item.dueDate === today) {
    if (item.dueTime) {
      const now = new Date();
      if (`${pad(now.getHours())}:${pad(now.getMinutes())}` > item.dueTime) return "overdue";
    }
    return "today";
  }
  return "upcoming";
}

const DAY_NAMES = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function recurringSummary(config) {
  if (!config) return "";
  const times = (config.reset_times || []).map(formatTime).join(", ");
  const days = config.days || "every_day";
  let when;
  if (days === "weekdays") when = "every weekday";
  else if (days === "weekends") when = "every weekend day";
  else if (days === "monthly") when = `on the ${ordinal(config.monthly_day || 1)} of every month`;
  else if (days === "monthly_last") when = "on the last day of every month";
  else if (days === "quarterly") when = `on the ${ordinal(config.monthly_day || 1)} of January, April, July and October`;
  else if (days === "quarterly_last") when = "on the last day of each quarter";
  else if (days === "yearly") when = `every ${MONTHS[(config.yearly_month || 1) - 1]} ${ordinal(config.yearly_day || 1)}`;
  else if (days.startsWith("specific:")) {
    const names = days.slice(9).split(",").map((d) => DAY_NAMES[d.trim()] || d);
    when = `every ${names.length > 1 ? names.slice(0, -1).join(", ") + " and " + names[names.length - 1] : names[0]}`;
  } else when = "every day";
  return `Resets ${when} at ${times}`;
}

export { MONTHS };

export class MediaSigner {
  constructor(getHass) {
    this.getHass = getHass;
    this.cache = new Map();
  }

  async sign(url) {
    const cached = this.cache.get(url);
    if (cached && cached.expires > Date.now()) return cached.path;
    const hass = this.getHass();
    const result = await hass.callWS({ type: "auth/sign_path", path: url, expires: 3600 });
    this.cache.set(url, { path: result.path, expires: Date.now() + 3000 * 1000 });
    return result.path;
  }

  apply(root) {
    root.querySelectorAll("img[data-media]:not([data-signed])").forEach((img) => {
      img.dataset.signed = "1";
      this.sign(img.dataset.media)
        .then((path) => {
          img.src = path;
        })
        .catch(() => {
          img.alt = "Image unavailable";
        });
    });
  }
}

export function debounce(fn, wait) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

export function colorFor(text) {
  let hash = 0;
  for (const ch of String(text || "")) hash = (hash * 31 + ch.charCodeAt(0)) | 0;
  return `hsl(${Math.abs(hash) % 360} 55% 45%)`;
}

export function initials(name) {
  return String(name || "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");
}

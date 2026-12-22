export const STYLES = `
:host {
  display: block;
  height: 100%;
  --jt-bg: var(--primary-background-color, #f5f5f5);
  --jt-card: var(--card-background-color, #fff);
  --jt-text: var(--primary-text-color, #212121);
  --jt-muted: var(--secondary-text-color, #6b6b6b);
  --jt-line: var(--divider-color, rgba(0,0,0,.12));
  --jt-accent: var(--primary-color, #03a9f4);
  --jt-accent-text: var(--text-primary-color, #fff);
  --jt-danger: var(--error-color, #db4437);
  --jt-ok: var(--success-color, #43a047);
  --jt-warn: var(--warning-color, #ffa600);
  --jt-radius: var(--ha-card-border-radius, 12px);
  --jt-tap: 44px;
  color: var(--jt-text);
  background: var(--jt-bg);
  font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, sans-serif));
  -webkit-font-smoothing: antialiased;
}
* { box-sizing: border-box; }
button, input, select, textarea { font: inherit; color: inherit; }
.app { display: flex; flex-direction: column; height: 100%; }
.topbar { display: flex; align-items: center; gap: 8px; min-height: 56px; padding: 0 12px 0 16px; background: var(--app-header-background-color, var(--jt-card)); color: var(--app-header-text-color, var(--jt-text)); border-bottom: 1px solid var(--app-header-border-bottom, var(--jt-line)); }
.brand { font-size: 20px; font-weight: 500; flex: 1; }
.tabs { display: flex; gap: 2px; overflow-x: auto; scrollbar-width: none; background: var(--jt-card); border-bottom: 1px solid var(--jt-line); padding: 0 8px; }
.tabs::-webkit-scrollbar { display: none; }
.tab { display: inline-flex; align-items: center; gap: 6px; min-height: var(--jt-tap); padding: 0 14px; color: var(--jt-muted); text-decoration: none; border-bottom: 3px solid transparent; white-space: nowrap; font-weight: 500; }
.tab:hover { color: var(--jt-text); }
.tab.active { color: var(--jt-accent); border-bottom-color: var(--jt-accent); }
.tab:focus-visible, button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, [tabindex]:focus-visible { outline: 2px solid var(--jt-accent); outline-offset: 2px; }
.main { flex: 1; overflow-y: auto; padding: 16px; padding-bottom: 96px; }
.wrap { max-width: 1100px; margin: 0 auto; }
h1, h2, h3 { margin: 0; font-weight: 500; }
h1 { font-size: 24px; }
h2 { font-size: 20px; }
h3 { font-size: 16px; }
p { line-height: 1.5; }
.muted { color: var(--jt-muted); }
.small { font-size: 13px; }
.row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.spacer { flex: 1; }
.card { background: var(--jt-card); border-radius: var(--jt-radius); box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0,0,0,.12)); border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--jt-line)); padding: 16px; }
.stack > * + * { margin-top: 12px; }
.grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); align-items: start; }
.btn { min-height: var(--jt-tap); padding: 0 16px; border-radius: 22px; border: 1px solid var(--jt-line); background: transparent; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; font-weight: 500; }
.btn:hover { background: rgba(127,127,127,.08); }
.btn.primary { background: var(--jt-accent); color: var(--jt-accent-text); border-color: var(--jt-accent); }
.btn.primary:hover { filter: brightness(1.08); }
.btn.danger { color: var(--jt-danger); border-color: var(--jt-danger); }
.btn.small { min-height: 36px; padding: 0 12px; font-size: 14px; }
.btn:disabled { opacity: .5; cursor: default; }
.icon-btn { width: var(--jt-tap); height: var(--jt-tap); border: none; border-radius: 50%; background: transparent; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; color: var(--jt-muted); flex: none; font-size: 18px; }
.icon-btn:hover { background: rgba(127,127,127,.12); color: var(--jt-text); }
.chip { min-height: 32px; padding: 0 12px; border-radius: 16px; border: 1px solid var(--jt-line); background: var(--jt-card); cursor: pointer; display: inline-flex; align-items: center; gap: 4px; font-size: 14px; white-space: nowrap; }
.chip.active { background: var(--jt-accent); color: var(--jt-accent-text); border-color: var(--jt-accent); }
.points-chip { font-weight: 600; min-height: 36px; }
.badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 10px; font-size: 12px; background: rgba(127,127,127,.14); color: var(--jt-text); white-space: nowrap; }
.badge.overdue { background: color-mix(in srgb, var(--jt-danger) 18%, transparent); color: var(--jt-danger); }
.badge.today { background: color-mix(in srgb, var(--jt-warn) 22%, transparent); }
.badge.points { background: color-mix(in srgb, #f5b301 24%, transparent); }
.badge.repeat { background: color-mix(in srgb, var(--jt-accent) 16%, transparent); }
input[type=text], input[type=search], input[type=password], input[type=number], input[type=date], input[type=time], input[type=datetime-local], input:not([type]), select, textarea { min-height: var(--jt-tap); padding: 8px 12px; border-radius: 8px; border: 1px solid var(--jt-line); background: var(--jt-card); width: 100%; }
textarea { resize: vertical; line-height: 1.5; }
input[type=checkbox] { width: 22px; height: 22px; accent-color: var(--jt-accent); cursor: pointer; margin: 0; }
.field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 14px; }
.field > label { font-size: 14px; color: var(--jt-muted); }
.field.inline { flex-direction: row; align-items: center; gap: 10px; min-height: var(--jt-tap); cursor: pointer; }
.form-error { color: var(--jt-danger); min-height: 1em; margin: 0; }
.check-group { display: flex; flex-wrap: wrap; gap: 6px; }
.check-pill { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--jt-line); border-radius: 18px; cursor: pointer; min-height: 40px; }
.empty { text-align: center; padding: 48px 16px; color: var(--jt-muted); }
.empty h2 { color: var(--jt-text); margin-bottom: 8px; }
.empty .btn { margin-top: 12px; }
.spinner { width: 36px; height: 36px; border: 3px solid var(--jt-line); border-top-color: var(--jt-accent); border-radius: 50%; animation: spin 1s linear infinite; margin: 40px auto; }
@keyframes spin { to { transform: rotate(360deg); } }
.toast { position: fixed; left: 50%; bottom: 24px; transform: translate(-50%, calc(100% + 40px)); visibility: hidden; background: #323232; color: #fff; padding: 10px 12px 10px 16px; border-radius: 8px; display: flex; align-items: center; gap: 12px; max-width: calc(100vw - 32px); transition: transform .2s ease; z-index: 30; box-shadow: 0 4px 12px rgba(0,0,0,.3); min-height: 48px; }
.toast > span { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.toast.show { transform: translate(-50%, 0); visibility: visible; }
.toast.error { background: var(--jt-danger); }
.toast-action { background: transparent; border: none; color: #8ecbff; font-weight: 600; cursor: pointer; min-height: 40px; padding: 0 8px; text-transform: uppercase; }
.toast.error .toast-action { color: #fff; }
.scrim, .menu-scrim { position: fixed; inset: 0; z-index: 20; }
.scrim { background: rgba(0,0,0,.45); display: flex; align-items: center; justify-content: center; padding: 16px; }
.dialog { background: var(--jt-card); color: var(--jt-text); border-radius: 16px; width: min(480px, 100%); max-height: calc(100vh - 32px); display: flex; flex-direction: column; box-shadow: 0 12px 40px rgba(0,0,0,.35); }
.dialog.wide { width: min(760px, 100%); }
.dialog-head { display: flex; align-items: center; gap: 8px; padding: 12px 8px 4px 20px; }
.dialog-head h2 { flex: 1; font-size: 18px; }
.dialog-body { padding: 8px 20px; overflow-y: auto; }
.dialog-actions { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 16px 16px; flex-wrap: wrap; }
.menu { position: fixed; width: 240px; background: var(--jt-card); border-radius: 10px; box-shadow: 0 8px 28px rgba(0,0,0,.3); padding: 6px 0; max-height: 70vh; overflow-y: auto; }
.menu button { display: block; width: 100%; text-align: left; min-height: var(--jt-tap); padding: 0 16px; border: none; background: transparent; cursor: pointer; }
.menu button:hover, .menu button:focus { background: rgba(127,127,127,.12); outline: none; }
.menu button.danger { color: var(--jt-danger); }
.menu hr { border: none; border-top: 1px solid var(--jt-line); margin: 6px 0; }
.toolbar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.toolbar input[type=search] { flex: 1; min-width: 180px; }
.scroller { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px; scrollbar-width: thin; }
.split { display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: 16px; align-items: start; }
.split > *, .stack > * { min-width: 0; }
.side-list { display: flex; flex-direction: column; gap: 4px; }
.side-item { display: flex; align-items: center; gap: 8px; min-height: var(--jt-tap); padding: 0 12px; border-radius: 10px; border: none; background: transparent; cursor: pointer; text-align: left; width: 100%; }
.side-item:hover { background: rgba(127,127,127,.08); }
.side-item.active { background: color-mix(in srgb, var(--jt-accent) 14%, transparent); color: var(--jt-accent); font-weight: 500; }
.side-item .count { margin-left: auto; color: var(--jt-muted); font-size: 13px; }
.progress { height: 6px; border-radius: 3px; background: var(--jt-line); overflow: hidden; }
.progress > span { display: block; height: 100%; background: var(--jt-ok); border-radius: 3px; transition: width .3s; }
.list-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.list-title { font-size: 22px; font-weight: 500; flex: 1; min-width: 0; border: 1px solid transparent; border-radius: 8px; padding: 4px 8px; margin-left: -8px; background: transparent; }
.list-title:hover { border-color: var(--jt-line); }
.add-row { display: flex; gap: 8px; margin: 12px 0; }
.add-row input { flex: 1; }
.items { list-style: none; margin: 0; padding: 0; }
.item { display: flex; align-items: flex-start; gap: 4px; min-height: var(--jt-tap); padding: 4px 4px 4px 0; border-radius: 8px; }
.item:hover { background: rgba(127,127,127,.06); }
.item.dragging { opacity: .4; }
.item.drop-before { box-shadow: inset 0 3px 0 var(--jt-accent); }
.item.drop-after { box-shadow: inset 0 -3px 0 var(--jt-accent); }
.item .check { width: var(--jt-tap); height: var(--jt-tap); display: flex; align-items: center; justify-content: center; flex: none; }
.item .body { flex: 1; min-width: 0; padding-top: 10px; }
.item .text { word-break: break-word; cursor: text; border-radius: 4px; }
.item.done .text { text-decoration: line-through; color: var(--jt-muted); }
.item .meta { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
.item .text-edit { width: 100%; }
.handle { cursor: grab; color: var(--jt-muted); width: 28px; height: var(--jt-tap); display: flex; align-items: center; justify-content: center; flex: none; touch-action: none; }
.status-select { min-height: 36px; width: auto; padding: 4px 8px; font-size: 13px; border-radius: 16px; }
.board { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(260px, 1fr); gap: 12px; overflow-x: auto; padding-bottom: 8px; align-items: start; }
.board.vertical { grid-auto-flow: row; grid-auto-columns: auto; grid-template-columns: 1fr; }
.ksubs { list-style: none; margin: 6px 0 0; padding: 0; font-size: 13px; color: var(--jt-muted); }
.ksubs li { display: flex; align-items: center; gap: 6px; min-height: 20px; }
.column { background: rgba(127,127,127,.08); border-radius: var(--jt-radius); padding: 10px; min-height: 120px; }
.column.drop { outline: 2px dashed var(--jt-accent); }
.column-head { display: flex; align-items: center; gap: 6px; margin-bottom: 8px; font-weight: 500; }
.column-dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
.kcard { user-select: none; background: var(--jt-card); border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; box-shadow: 0 1px 2px rgba(0,0,0,.12); cursor: grab; }
.kcard .ktext { word-break: break-word; }
.kcard .meta { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
.kcard .sub { font-size: 13px; color: var(--jt-muted); margin-top: 4px; }
.note-card { display: flex; flex-direction: column; gap: 8px; }
.note-card .note-body { overflow-wrap: anywhere; line-height: 1.5; max-height: 360px; overflow: auto; }
.note-card .note-body img, .note-body img { max-width: 100%; border-radius: 8px; }
.note-body h3, .note-body h4, .note-body h5, .note-body h6 { margin: .6em 0 .3em; }
.note-body pre { background: rgba(127,127,127,.12); padding: 8px; border-radius: 6px; overflow-x: auto; }
.note-body code { background: rgba(127,127,127,.14); padding: 0 4px; border-radius: 4px; }
.note-body blockquote { border-left: 3px solid var(--jt-line); margin: 0; padding-left: 12px; color: var(--jt-muted); }
.note-body .md-tasks { list-style: none; padding-left: 4px; }
.note-body .md-tasks li.done { color: var(--jt-muted); text-decoration: line-through; }
.blocked-img { display: inline-block; font-size: 12px; color: var(--jt-muted); border: 1px dashed var(--jt-line); padding: 2px 6px; border-radius: 4px; }
.thumbs { display: grid; grid-template-columns: repeat(auto-fill, minmax(88px, 1fr)); gap: 6px; }
.thumb { position: relative; border-radius: 8px; overflow: hidden; background: rgba(127,127,127,.12); aspect-ratio: 1; }
.thumb img { width: 100%; height: 100%; object-fit: cover; display: block; cursor: zoom-in; }
.thumb .cap { position: absolute; left: 0; right: 0; bottom: 0; font-size: 11px; padding: 2px 4px; background: rgba(0,0,0,.55); color: #fff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lock-box { display: flex; gap: 8px; }
.composer summary { cursor: pointer; min-height: var(--jt-tap); display: flex; align-items: center; font-weight: 500; list-style: none; }
.composer summary::-webkit-details-marker { display: none; }
.cal-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
.cal-dow { text-align: center; font-size: 12px; color: var(--jt-muted); padding: 4px 0; }
.cal-day { min-height: 92px; border-radius: 8px; border: 1px solid var(--jt-line); background: var(--jt-card); padding: 4px; cursor: pointer; text-align: left; display: flex; flex-direction: column; gap: 2px; overflow: hidden; }
.cal-day.other { opacity: .55; }
.cal-day.today .num { background: var(--jt-accent); color: var(--jt-accent-text); border-radius: 50%; }
.cal-day.selected { outline: 2px solid var(--jt-accent); outline-offset: -1px; }
.cal-day .num { width: 26px; height: 26px; display: inline-flex; align-items: center; justify-content: center; font-size: 13px; }
.cal-ev { font-size: 11px; padding: 1px 4px; border-radius: 4px; color: #fff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cal-more { font-size: 11px; color: var(--jt-muted); }
.agenda-day { margin-top: 16px; }
.agenda-ev { display: flex; gap: 10px; align-items: center; min-height: var(--jt-tap); padding: 6px 8px; border-radius: 8px; cursor: pointer; border: none; background: transparent; width: 100%; text-align: left; }
.agenda-ev:hover { background: rgba(127,127,127,.08); }
.agenda-ev .bar { width: 4px; align-self: stretch; border-radius: 2px; flex: none; }
.stat { text-align: center; }
.stat .num { font-size: 32px; font-weight: 600; }
.bars { display: flex; align-items: flex-end; gap: 6px; height: 140px; padding-top: 8px; }
.bars .bar-col { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 4px; height: 100%; justify-content: flex-end; }
.bars .bar { width: 100%; background: var(--jt-accent); border-radius: 4px 4px 0 0; min-height: 2px; }
.bars .lbl { font-size: 11px; color: var(--jt-muted); }
.avatar { width: 36px; height: 36px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; color: #fff; font-weight: 600; font-size: 14px; flex: none; }
.prize { display: flex; flex-direction: column; gap: 8px; }
.prize img { width: 100%; aspect-ratio: 16 / 10; object-fit: cover; border-radius: 8px; background: rgba(127,127,127,.12); }
.table { width: 100%; border-collapse: collapse; }
.table td, .table th { text-align: left; padding: 8px 6px; border-bottom: 1px solid var(--jt-line); vertical-align: middle; }
.table th { font-size: 13px; color: var(--jt-muted); font-weight: 500; }
.section-title { display: flex; align-items: center; gap: 8px; margin: 24px 0 10px; }
.section-title h2 { flex: 1; }
.banner.overdue-banner { background: color-mix(in srgb, var(--jt-danger) 16%, transparent); }
.ach-img { width: 22px; height: 22px; border-radius: 50%; object-fit: cover; vertical-align: middle; }
.banner { padding: 12px 16px; border-radius: 10px; background: color-mix(in srgb, var(--jt-warn) 18%, transparent); margin-bottom: 12px; }
.lightbox { max-width: 100%; max-height: 70vh; display: block; margin: 0 auto; border-radius: 8px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
@media (max-width: 700px) {
  .main { padding: 12px; padding-bottom: 96px; }
  .split { grid-template-columns: 1fr; }
  .tab span { display: none; }
  .tab { padding: 0 12px; flex: 1; justify-content: center; }
  .cal-day { min-height: 52px; }
  .cal-ev { display: none; }
  .cal-day .dots { display: flex; gap: 2px; flex-wrap: wrap; }
  .grid { grid-template-columns: 1fr; }
  .board { grid-auto-columns: 85%; }
}
@media (min-width: 701px) { .cal-day .dots { display: none; } }
.dot { width: 6px; height: 6px; border-radius: 50%; }
`;

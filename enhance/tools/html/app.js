/* enhance · editor de filtros — interfaz (JS puro, sin dependencias).
   El servidor renderiza la vista previa con el mismo motor que procesa los videos. */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const clone = (o) => JSON.parse(JSON.stringify(o));
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const NAME_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$/;
const COLORS = { rojo: "#ef4444", naranja: "#f97316", amarillo: "#eab308", verde: "#22c55e",
  aguamarina: "#14b8a6", azul: "#3b82f6", morado: "#8b5cf6", magenta: "#ec4899" };
const ICONS = {
  success: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg>',
  error: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 8v5m0 3h.01"/></svg>',
  chev: '<svg class="chev" viewBox="0 0 24 24"><path d="m9 6 6 6-6 6"/></svg>',
  updown: '<svg viewBox="0 0 24 24"><path d="m8 9 4-4 4 4M8 15l4 4 4-4"/></svg>',
  check: '<svg class="check" viewBox="0 0 24 24"><path d="m5 12 5 5 9-10"/></svg>',
};

function el(tag, attrs = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v == null) continue;
    if (k === "class") node.className = v;
    else if (k === "html") node.innerHTML = v;
    else if (k === "style") node.style.cssText = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null) node.append(kid);
  return node;
}
const getAt = (obj, path) => path.reduce((o, k) => o[k], obj);
function setAt(obj, path, value) {
  path.slice(0, -1).reduce((o, k) => o[k], obj)[path.at(-1)] = value;
}
const fmt = (v) => String(Number(Number(v).toFixed(3)));
function debounce(fn, ms) {
  let t;
  const wrapped = (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  wrapped.cancel = () => clearTimeout(t);
  return wrapped;
}

// ------------------------------------------------------------------ state
const state = {
  schema: null, luts: [], filters: [], errors: {},
  name: null, persisted: false, description: "", baseDescription: "",
  familia: "", baseFamilia: "", orden: 50, baseOrden: 50,
  values: null, base: null, defaults: null,
  source: null, mode: "compare", split: 50,
};
const controls = new Map();      // path string -> { update(value), el }
const sectionEls = new Map();    // section key -> { count(), el }

function neutralValues() {
  const out = {};
  for (const section of state.schema.sections) out[section.key] = defaultsOf(section.fields);
  return out;
}
function defaultsOf(fields) {
  const out = {};
  for (const f of fields) out[f.key] = f.kind === "node" ? defaultsOf(f.fields) : f.default;
  return out;
}
function* leaves(fields, base = []) {
  for (const f of fields) {
    if (f.kind === "node") yield* leaves(f.fields, [...base, f.key]);
    else yield { field: f, path: [...base, f.key] };
  }
}
function isModified(path, field) {
  const a = getAt(state.values, path);
  const b = getAt(state.defaults, path);
  return a !== b && !(typeof a === "number" && Math.abs(a - b) < 1e-9);
}
const isDirty = () =>
  !state.persisted || JSON.stringify(state.values) !== JSON.stringify(state.base) ||
  state.description !== state.baseDescription || state.familia !== state.baseFamilia ||
  state.orden !== state.baseOrden;

// ------------------------------------------------------------------ api
async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let message = `Error ${res.status}`;
    let body = {};
    try { body = await res.json(); message = body.error || message; } catch { /* not json */ }
    throw Object.assign(new Error(message), { status: res.status, body });
  }
  return res;
}
const post = (path, data, extra = {}) => api(path, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data), ...extra });

// ------------------------------------------------------------------ toasts & dialogs
function toast(message, kind = "success") {
  const node = el("div", { class: `toast ${kind}`, role: "status" }, el("span", { html: ICONS[kind] }), message);
  $("#toasts").append(node);
  setTimeout(() => { node.classList.add("out"); setTimeout(() => node.remove(), 250); }, kind === "error" ? 5000 : 2800);
}

function openDialog(dialog, setup) {
  return new Promise((resolve) => {
    const finish = (value) => { dialog.close(); resolve(value); };
    dialog.onclose = () => resolve(null);
    $$("[data-close]", dialog).forEach((b) => { b.onclick = () => finish(null); });
    setup(finish);
    dialog.showModal();
  });
}
function askName({ title, help, value = "", confirm = "Aceptar" }) {
  const dialog = $("#nameDialog"), input = $("#nameInput"), error = $("#nameError");
  $("#nameTitle").textContent = title;
  if (help) $("#nameHelp").innerHTML = help;
  $("#nameOk").textContent = confirm;
  input.value = value; error.textContent = "";
  return openDialog(dialog, (finish) => {
    input.oninput = () => { error.textContent = ""; };
    $("#nameForm").onsubmit = (event) => {
      event.preventDefault();
      const name = input.value.trim();
      if (!NAME_RE.test(name)) {
        error.textContent = name ? "Usa solo letras, números, guion y guion bajo (máx. 40, sin espacios ni barras)."
          : "Escribe un nombre para el filtro.";
        input.focus();
        return;
      }
      if (name.toLowerCase() === "normal") { error.textContent = "'normal' es un nombre reservado."; return; }
      finish(name);
    };
    setTimeout(() => { input.focus(); input.select(); }, 30);
  });
}
function confirmDialog({ title, text, ok = "Continuar" }) {
  $("#confirmTitle").textContent = title;
  $("#confirmText").textContent = text;
  $("#confirmOk").textContent = ok;
  return openDialog($("#confirmDialog"), (finish) => {
    $("#confirmForm").onsubmit = (event) => { event.preventDefault(); finish(true); };
    setTimeout(() => $("#confirmOk").focus(), 30);
  });
}

// ------------------------------------------------------------------ tooltip
const tip = { node: null, timer: 0 };
function attachTip(target, info, delay = 350) {
  const show = () => {
    clearTimeout(tip.timer);
    tip.timer = setTimeout(() => {
      const node = $("#tooltip");
      node.replaceChildren(
        el("b", {}, info.label),
        info.range ? el("span", { class: "rng" }, info.range + (info.unit && info.range.indexOf(info.unit) < 0 && info.unit !== "°" ? ` ${info.unit}` : "")) : null,
        info.help ? el("p", {}, (info.approx ? "[aproximado] " : "") + info.help) : null,
        info.reset ? el("div", { class: "tip-foot" }, "Doble clic para volver a neutro") : null);
      node.hidden = false;
      const r = target.getBoundingClientRect();
      const w = node.offsetWidth, h = node.offsetHeight;
      let left = r.left - w - 14;
      if (left < 8) left = Math.min(innerWidth - w - 8, r.right + 14);
      node.style.left = `${left}px`;
      node.style.top = `${clamp(r.top - 4, 8, innerHeight - h - 8)}px`;
    }, delay);
  };
  const hide = () => { clearTimeout(tip.timer); $("#tooltip").hidden = true; };
  target.addEventListener("pointerenter", show);
  target.addEventListener("pointerleave", hide);
  target.addEventListener("focusin", show);
  target.addEventListener("focusout", hide);
  target.addEventListener("pointerdown", hide);
}

// ------------------------------------------------------------------ combobox
let openPop = null;
function closePop(restore = true) {
  if (!openPop) return;
  const { pop, trigger } = openPop;
  pop.remove(); trigger.setAttribute("aria-expanded", "false");
  document.removeEventListener("pointerdown", openPop.outside, true);
  if (restore) trigger.focus();
  openPop = null;
}

/** items: [{value, label, sub?, group?}] — returns {root, setValue, setItems}. */
function createCombo({ items, value, onChange, searchable = false, placeholder = "Elegir…", label = "", cls = "" }) {
  let current = value;
  const trigger = el("button", { type: "button", class: `combo-btn ${cls}`, role: "combobox",
    "aria-haspopup": "listbox", "aria-expanded": "false", "aria-label": label || null });
  const render = () => {
    const item = items.find((i) => i.value === current);
    trigger.replaceChildren(el("span", { class: item ? "val" : "val ph" }, item ? item.label : placeholder),
      el("span", { html: ICONS.updown }));
  };
  const choose = (item) => { current = item.value; render(); closePop(); onChange?.(item.value); };

  function open() {
    if (openPop && openPop.trigger === trigger) return closePop();
    closePop(false);
    const list = el("ul", { role: "listbox", tabindex: "-1" });
    const search = searchable ? el("input", { type: "text", placeholder: "Buscar…", "aria-label": "Buscar", autocomplete: "off", spellcheck: "false" }) : null;
    const pop = el("div", { class: "pop" }, search, list);
    let rows = [], active = 0;
    const paint = () => {
      const q = (search?.value || "").toLowerCase();
      const shown = items.filter((i) => !q || `${i.label} ${i.sub || ""} ${i.group || ""}`.toLowerCase().includes(q));
      list.replaceChildren(); rows = []; let group = null;
      if (!shown.length) list.append(el("div", { class: "empty" }, "Sin resultados"));
      for (const item of shown.slice(0, 400)) {
        if (item.group && item.group !== group) { group = item.group; list.append(el("li", { class: "group", role: "presentation" }, group)); }
        const li = el("li", { role: "option", "aria-selected": String(item.value === current) },
          el("div", { class: "l" }, el("span", {}, item.label), el("span", { html: ICONS.check })),
          item.sub ? el("span", { class: "sub" }, item.sub) : null);
        li.addEventListener("pointerdown", (e) => { e.preventDefault(); choose(item); });
        li.addEventListener("pointermove", () => setActive(rows.indexOf(li)));
        rows.push(li); li._item = item; list.append(li);
      }
      active = Math.max(0, rows.findIndex((r) => r._item.value === current));
      setActive(active, !q);
    };
    const setActive = (i, scroll = true) => {
      rows[active]?.classList.remove("active"); active = clamp(i, 0, rows.length - 1);
      const row = rows[active]; if (!row) return; row.classList.add("active");
      if (scroll) row.scrollIntoView({ block: "nearest" });
    };
    const keys = (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); setActive(active + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); setActive(active - 1); }
      else if (e.key === "Home") { e.preventDefault(); setActive(0); }
      else if (e.key === "End") { e.preventDefault(); setActive(rows.length - 1); }
      else if (e.key === "Enter") { e.preventDefault(); if (rows[active]) choose(rows[active]._item); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closePop(); }
      else if (e.key === "Tab") closePop(false);
    };
    pop.addEventListener("keydown", keys);
    search?.addEventListener("input", paint);
    document.body.append(pop);
    const r = trigger.getBoundingClientRect();
    const width = Math.max(r.width, 240);
    pop.style.width = `${width}px`;
    pop.style.left = `${clamp(r.left, 8, innerWidth - width - 8)}px`;
    const below = innerHeight - r.bottom - 12;
    if (below < 220 && r.top > below) { pop.style.bottom = `${innerHeight - r.top + 6}px`; pop.style.maxHeight = `${Math.min(360, r.top - 16)}px`; }
    else { pop.style.top = `${r.bottom + 6}px`; pop.style.maxHeight = `${Math.min(360, below)}px`; }
    const outside = (e) => { if (!pop.contains(e.target) && !trigger.contains(e.target)) closePop(false); };
    document.addEventListener("pointerdown", outside, true);
    openPop = { pop, trigger, outside };
    trigger.setAttribute("aria-expanded", "true");
    paint();
    (search || list).focus();
    if (!search) list.addEventListener("blur", () => setTimeout(() => { if (openPop?.pop === pop && !pop.contains(document.activeElement)) closePop(false); }, 0));
  }
  trigger.addEventListener("click", open);
  trigger.addEventListener("keydown", (e) => {
    if (["ArrowDown", "ArrowUp"].includes(e.key) && !openPop) { e.preventDefault(); open(); }
  });
  render();
  return { root: trigger,
    setValue(v) { current = v; render(); },
    setItems(next) { items = next; render(); } };
}

// ------------------------------------------------------------------ controls
function register(path, update, element) { controls.set(path.join("."), { update, el: element }); }

function onValue(path, value) {
  setAt(state.values, path, value);
  refreshChrome();
  scheduleRender();
}
function modMark(rowEl, path, field) { rowEl.dataset.mod = String(isModified(path, field)); }

function trackFill(slider, field) {
  const span = field.hi - field.lo;
  const pct = (v) => ((clamp(v, field.lo, field.hi) - field.lo) / span) * 100;
  const origin = pct(clamp(0, field.lo, field.hi));
  const here = pct(Number(slider.value));
  slider.style.setProperty("--a", `${Math.min(origin, here)}%`);
  slider.style.setProperty("--b", `${Math.max(origin, here)}%`);
}

/** Slider + editable number. opts.track = CSS gradient (replaces the fill), opts.compact */
function sliderRow(field, path, opts = {}) {
  const id = `c-${path.join("-")}`;
  const step = field.step || 1;
  const slider = el("input", { type: "range", class: "slider", id, min: field.lo, max: field.hi, step,
    "aria-label": field.label });
  if (opts.track) { slider.dataset.track = "1"; slider.style.setProperty("--track", opts.track); }
  const num = el("input", { type: "number", class: "num", min: field.lo, max: field.hi, step,
    "aria-label": `${field.label}, valor` });
  const label = el("label", { class: "row-label", for: id }, field.label,
    field.approx ? el("span", { class: "approx" }, "aprox.") : null);
  const unit = field.unit ? el("span", { class: "unit" }, field.unit) : null;
  const row = el("div", { class: "row slider-row" }, el("div", { class: "row-head" }, label, num, unit), slider);
  const apply = (value, emit) => {
    const v = clamp(Number(value), field.lo, field.hi);
    slider.value = v; if (document.activeElement !== num) num.value = fmt(v);
    trackFill(slider, field); modMark(row, path, field);
    opts.onVisual?.(v);
    if (emit) onValue(path, Number(fmt(v)));
  };
  slider.addEventListener("input", () => { num.value = fmt(slider.value); apply(slider.value, true); });
  num.addEventListener("input", () => {
    const v = parseFloat(num.value);
    num.classList.toggle("bad", Number.isNaN(v) || v < field.lo || v > field.hi);
    if (!Number.isNaN(v) && v >= field.lo && v <= field.hi) apply(v, true);
  });
  num.addEventListener("change", () => { const v = parseFloat(num.value); apply(Number.isNaN(v) ? field.default : v, true); num.value = fmt(slider.value); num.classList.remove("bad"); });
  num.addEventListener("keydown", (e) => { if (e.key === "Enter") num.blur(); });
  const reset = () => { apply(field.default, true); num.value = fmt(field.default); };
  row.addEventListener("dblclick", (e) => { if (e.target !== num) reset(); });
  attachTip(row, { ...field, reset: true });
  register(path, (v) => { apply(v, false); num.value = fmt(v); }, row);
  apply(getAt(state.values, path), false);
  return row;
}

function toggleRow(field, path) {
  const sw = el("button", { type: "button", class: "switch", role: "switch", "aria-checked": "false", "aria-label": field.label });
  const row = el("div", { class: "row toggle-row" }, el("div", { class: "row-head" },
    el("div", { class: "row-label" }, field.label, el("span", { class: "hint" }, field.help)), sw));
  const apply = (v, emit) => { sw.setAttribute("aria-checked", String(!!v)); modMark(row, path, field); if (emit) onValue(path, !!v); };
  sw.addEventListener("click", () => apply(sw.getAttribute("aria-checked") !== "true", true));
  row.addEventListener("dblclick", () => apply(field.default, true));
  register(path, (v) => apply(v, false), row);
  apply(getAt(state.values, path), false);
  return row;
}

const OPTION_LABELS = { no: "Desactivado", suave: "Suave", fuerte: "Fuerte", rapida: "Rápida", alta: "Alta" };
function choiceRow(field, path) {
  const combo = createCombo({ label: field.label,
    items: field.options.map((o) => ({ value: o, label: OPTION_LABELS[o] || o })),
    value: getAt(state.values, path), onChange: (v) => { modMark(row, path, field); onValue(path, v); } });
  const row = el("div", { class: "row" },
    el("div", { class: "row-head" }, el("span", { class: "row-label" }, field.label)), combo.root,
    el("p", { class: "hint" }, field.help));
  register(path, (v) => { combo.setValue(v); modMark(row, path, field); }, row);
  modMark(row, path, field);
  return row;
}

function lutRow(field, path) {
  const items = [{ value: "", label: "Ninguno", sub: "Sin LUT" },
    ...state.luts.map((l) => ({ value: l.path, label: l.path.split("/").pop().replace(/\.(png|cube)$/i, ""), group: l.group }))];
  const combo = createCombo({ items, searchable: true, label: field.label, placeholder: "Ninguno",
    value: getAt(state.values, path), onChange: (v) => { modMark(row, path, field); onValue(path, v); } });
  const row = el("div", { class: "row" },
    el("div", { class: "row-head" }, el("span", { class: "row-label" }, "Look (LUT)")), combo.root,
    el("p", { class: "hint" }, `${state.luts.length} instalados. Se aplica con la intensidad de abajo.`));
  register(path, (v) => { combo.setValue(v); modMark(row, path, field); }, row);
  modMark(row, path, field);
  return row;
}

const CURVE_PRESETS = [["Fílmica suave", "0/0.03 0.25/0.22 0.75/0.78 1/0.97"],
  ["Contraste en S", "0/0 0.25/0.18 0.75/0.82 1/1"], ["Levantar negros", "0/0.06 1/1"], ["Quitar", ""]];
const CURVE_RE = /^\s*(\d*\.?\d+\/\d*\.?\d+)(\s+\d*\.?\d+\/\d*\.?\d+)*\s*$/;
function curveRow(field, path) {
  const input = el("input", { type: "text", class: "curve-input", placeholder: "0/0 0.5/0.55 1/1", spellcheck: "false",
    "aria-label": `Curva ${field.label}` });
  const row = el("div", { class: "row" }, el("div", { class: "row-head" }, el("span", { class: "row-label" }, field.label)), input);
  const apply = (v, emit) => {
    input.value = v; modMark(row, path, field);
    const bad = v.trim() !== "" && !CURVE_RE.test(v);
    input.classList.toggle("bad", bad);
    if (emit && !bad) onValue(path, v.trim());
  };
  input.addEventListener("input", () => apply(input.value, true));
  row.addEventListener("dblclick", (e) => { if (e.target !== input) apply("", true); });
  attachTip(row, { ...field, range: 'puntos "entrada/salida" de 0 a 1', reset: true });
  register(path, (v) => apply(v, false), row);
  apply(getAt(state.values, path), false);
  return row;
}

function fieldRow(field, path) {
  if (field.kind === "num") return sliderRow(field, path);
  if (field.kind === "bool") return toggleRow(field, path);
  if (field.kind === "choice") return choiceRow(field, path);
  if (field.kind === "curve") return curveRow(field, path);
  if (field.widget === "lut") return lutRow(field, path);
  return el("div", {});
}

// ---- sections
const HUE_TRACK = `linear-gradient(90deg, ${[0, 40, 60, 120, 180, 215, 255, 300, 360].map((h) => `hsl(${h} 85% 55%)`).join(",")})`;

function colorMixView(section) {
  const names = section.fields.map((f) => f.key);
  const wrap = el("div", {});
  const tabs = el("div", { class: "tabs", role: "tablist", "aria-label": "Color a ajustar" });
  const panels = el("div", {});
  let selected = names.includes("naranja") ? "naranja" : names[0];
  const refresh = () => {
    for (const t of $$(".tab", tabs)) {
      t.setAttribute("aria-selected", String(t.dataset.color === selected)); t.tabIndex = t.dataset.color === selected ? 0 : -1;
      const f = section.fields.find((x) => x.key === t.dataset.color);
      t.dataset.mod = String([...leaves(f.fields, [section.key, f.key])].some((l) => isModified(l.path, l.field)));
    }
    for (const p of $$(".color-panel", panels)) p.hidden = p.dataset.color !== selected;
  };
  section.fields.forEach((group, i) => {
    const color = COLORS[group.key];
    const prev = COLORS[names[(i + names.length - 1) % names.length]], next = COLORS[names[(i + 1) % names.length]];
    const tab = el("button", { type: "button", class: "tab", role: "tab", "data-color": group.key, style: `--c:${color}` },
      el("span", { class: "sw" }), group.label.replace(/s$/, ""));
    tab.addEventListener("click", () => { selected = group.key; refresh(); });
    tab.addEventListener("keydown", (e) => {
      const d = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 4, ArrowUp: -4 }[e.key]; if (!d) return;
      e.preventDefault(); selected = names[(names.indexOf(selected) + d + names.length) % names.length]; refresh(); $(`.tab[data-color="${selected}"]`, tabs).focus();
    });
    tabs.append(tab);
    const tracks = { tono: `linear-gradient(90deg, ${prev}, ${color}, ${next})`,
      saturacion: `linear-gradient(90deg, #6b6b6b, ${color})`, luminancia: `linear-gradient(90deg, #000, ${color}, #fff)` };
    const panel = el("div", { class: "color-panel", "data-color": group.key },
      el("div", { class: "tab-note" }, el("b", {}, group.label), group.help.replace(/^[^(]*\(?/, "").replace(/\)$/, "") && "" ),
      el("p", { class: "hint", style: "margin:0 0 4px" }, group.help),
      group.fields.map((f) => sliderRow(f, [section.key, group.key, f.key], { track: tracks[f.key], onVisual: refresh })));
    panels.append(panel);
  });
  wrap.append(tabs, panels);
  refresh();
  state.refreshMix = refresh;
  return wrap;
}

function hsl(h, s, l) { return `hsl(${h} ${s}% ${l}%)`; }
function gradeView(section) {
  return el("div", {}, section.fields.map((zone) => {
    const path = [section.key, zone.key];
    const swatch = el("span", { class: "swatch" });
    const paint = () => {
      const { tono, saturacion } = getAt(state.values, path);
      swatch.style.setProperty("--sw", saturacion ? hsl(tono, 30 + saturacion * 0.7, 50) : "#000");
    };
    const [hue, sat] = zone.fields;
    const satTrack = () => `linear-gradient(90deg, #555, ${hsl(getAt(state.values, path).tono, 85, 55)})`;
    const satRow = sliderRow(sat, [...path, "saturacion"], { track: satTrack(), onVisual: () => { paint(); } });
    const hueRow = sliderRow(hue, [...path, "tono"], { track: HUE_TRACK, onVisual: () => {
      paint(); $(".slider", satRow).style.setProperty("--track", satTrack()); } });
    paint();
    return el("div", { class: "zone" }, el("div", { class: "zone-head" }, swatch, el("b", {}, zone.label),
      el("span", { class: "muted" }, zone.help)), hueRow, satRow);
  }));
}

function curveView(section) {
  const wrap = el("div", {});
  wrap.append(el("div", { class: "presets", role: "group", "aria-label": "Curvas de ejemplo" },
    CURVE_PRESETS.map(([name, pts]) => el("button", { type: "button", class: "preset", title: pts || "Sin curva",
      onclick: () => { for (const key of ["maestra"]) { const c = controls.get(`${section.key}.${key}`); c.update(pts); onValue([section.key, key], pts); } } }, name))));
  for (const f of section.fields) wrap.append(curveRow(f, [section.key, f.key]));
  return wrap;
}

function genericView(fields, base) {
  const wrap = el("div", {});
  for (const f of fields) {
    if (f.kind === "node") { wrap.append(el("div", { class: "subhead" }, f.label)); wrap.append(genericView(f.fields, [...base, f.key])); }
    else wrap.append(fieldRow(f, [...base, f.key]));
  }
  return wrap;
}

function buildAccordion() {
  const root = $("#accordion"); root.replaceChildren(); controls.clear(); sectionEls.clear();
  state.schema.sections.forEach((section, index) => {
    const count = el("span", { class: "acc-count", hidden: true });
    const reset = el("button", { type: "button", class: "acc-reset", title: "Volver a neutro todos los controles de esta sección" }, "Restablecer");
    const head = el("button", { type: "button", class: "acc-head", "aria-expanded": "false", id: `h-${section.key}`, "aria-controls": `b-${section.key}` },
      el("span", { html: ICONS.chev }), el("span", { class: "acc-num" }, String(index + 1)), el("span", {}, section.title),
      count, el("span", { class: "spacer" }), reset);
    const body = el("div", { class: "acc-body", id: `b-${section.key}`, role: "region", "aria-labelledby": `h-${section.key}` });
    const acc = el("section", { class: "acc", "data-open": "false" }, head, body);
    let built = false;
    const build = () => {
      if (built) return; built = true;
      body.append(el("p", { class: "acc-intro" }, section.intro[0].toUpperCase() + section.intro.slice(1) + "."));
      for (const note of section.notes) body.append(el("p", { class: "acc-note" }, note));
      body.append(section.key === "mezcla_colores" ? colorMixView(section)
        : section.key === "gradacion_color" ? gradeView(section)
        : section.key === "curva" ? curveView(section) : genericView(section.fields, [section.key]));
    };
    const toggle = (open) => { if (open) build(); acc.dataset.open = String(open); head.setAttribute("aria-expanded", String(open)); };
    head.addEventListener("click", (e) => { if (e.target === reset) return; toggle(acc.dataset.open !== "true"); });
    reset.addEventListener("click", (e) => { e.stopPropagation(); resetSection(section); });
    sectionEls.set(section.key, { acc, toggle, build, section, count, reset,
      refresh() { const n = [...leaves(section.fields, [section.key])].filter((l) => isModified(l.path, l.field)).length;
        count.textContent = String(n); count.hidden = n === 0; reset.hidden = n === 0; } });
    root.append(acc);
  });
}

function resetSection(section) {
  for (const l of leaves(section.fields, [section.key])) {
    const def = getAt(state.defaults, l.path); setAt(state.values, l.path, def);
    controls.get(l.path.join("."))?.update(def);
  }
  state.refreshMix?.(); refreshChrome(); scheduleRender();
}

/** Push `state.values` into every built control. */
function syncControls() {
  for (const [key, c] of controls) c.update(getAt(state.values, key.split(".")));
  $("#descInput").value = state.description;
  familyCombo.setValue(state.familia); $("#ordenInput").value = state.orden;
  state.refreshMix?.(); refreshChrome();
}

// ------------------------------------------------------------------ chrome (badges, buttons)
let filterCombo = null, familyCombo = null;
function refreshChrome() {
  for (const s of sectionEls.values()) s.refresh();
  const dirty = isDirty();
  $("#dirtyBadge").hidden = !dirty;
  $("#btnRevert").disabled = !dirty || !state.persisted && JSON.stringify(state.values) === JSON.stringify(state.base) && !isDirty();
  $("#btnFork").disabled = false;
  $("#yamlFile").textContent = `${state.name || "sin-titulo"}.yaml`;
  const items = state.filters.map((f) => ({ value: f.name, label: f.name, sub: f.description }));
  if (state.name && !items.some((i) => i.value === state.name)) items.unshift({ value: state.name, label: state.name, sub: "Nuevo, sin guardar" });
  filterCombo.setItems(items);
  filterCombo.setValue(state.name);
  scheduleYaml();
}

// ------------------------------------------------------------------ preview
const view = { renderSeq: 0, controller: null, url: null };
const renderNow = async () => {
  if (!state.source || !state.values) return;
  view.controller?.abort();
  const controller = view.controller = new AbortController();
  const seq = ++view.renderSeq;
  setStatus("busy", "Renderizando…");
  $("#frame").dataset.busy = "true";
  try {
    const res = await post("/api/render", { values: state.values }, { signal: controller.signal });
    const blob = await res.blob();
    if (seq !== view.renderSeq) return;
    const url = URL.createObjectURL(blob);
    const probe = new Image(); probe.src = url; await probe.decode();
    if (seq !== view.renderSeq) { URL.revokeObjectURL(url); return; }
    $("#imgResult").src = url;
    if (view.url) URL.revokeObjectURL(view.url);
    view.url = url;
    $("#frame").dataset.busy = "false";
    setStatus("ok", `Renderizado en ${res.headers.get("X-Render-Ms")} ms`);
  } catch (err) {
    if (err.name === "AbortError" || seq !== view.renderSeq) return;
    $("#frame").dataset.busy = "false";
    setStatus("error", err.message);
  }
};
const scheduleRender = (() => {
  const d = debounce(renderNow, 150);
  return () => { if (state.source) { leaveClip(true); $("#frame").dataset.busy = "true"; } d(); };
})();

function setStatus(kind, text) {
  const node = $("#renderStatus");
  node.className = `status ${kind === "ok" ? "" : kind}`;
  node.replaceChildren(el("span", { class: "dot" }), text);
}

function layoutFrame() {
  const img = $("#imgOrig"); const frame = $("#frame"); const vp = $("#viewport");
  if (!img.naturalWidth) return;
  const pad = 28, aw = vp.clientWidth - pad * 2, ah = vp.clientHeight - pad * 2;
  const ratio = img.naturalWidth / img.naturalHeight;
  let w = aw, h = aw / ratio;
  if (h > ah) { h = ah; w = ah * ratio; }
  frame.style.width = `${Math.max(1, Math.floor(w))}px`; frame.style.height = `${Math.max(1, Math.floor(h))}px`;
  applyZoom();
}
new ResizeObserver(layoutFrame).observe($("#viewport"));

function setMode(mode) {
  state.mode = mode; $("#frame").dataset.mode = mode;
  $$(".seg button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.mode === mode)));
}
function setSplit(pct) {
  state.split = clamp(pct, 0, 100);
  const d = $("#divider"); d.style.setProperty("--split", `${state.split}%`);
  $("#frame").style.setProperty("--split", `${state.split}%`);
  $("#handle").setAttribute("aria-valuenow", String(Math.round(state.split)));
}
function setupDivider() {
  const frame = $("#frame");
  const move = (e) => { const r = frame.getBoundingClientRect(); setSplit(((e.clientX - r.left) / r.width) * 100); };
  frame.addEventListener("pointerdown", (e) => {
    $("#viewport").focus({ preventScroll: true });
    const onHandle = e.target.closest("#handle");
    if (zoom.s > 1 && !onHandle) {
      frame.setPointerCapture(e.pointerId); frame.dataset.panning = "true";
      let last = [e.clientX, e.clientY];
      const drag = (ev) => { zoom.x += ev.clientX - last[0]; zoom.y += ev.clientY - last[1]; last = [ev.clientX, ev.clientY]; applyZoom(); };
      const up = () => { delete frame.dataset.panning; frame.removeEventListener("pointermove", drag); frame.removeEventListener("pointerup", up); frame.removeEventListener("pointercancel", up); };
      frame.addEventListener("pointermove", drag); frame.addEventListener("pointerup", up); frame.addEventListener("pointercancel", up);
      return;
    }
    if (state.mode !== "compare") return;
    frame.setPointerCapture(e.pointerId); move(e);
    const up = () => { frame.removeEventListener("pointermove", move); frame.removeEventListener("pointerup", up); };
    frame.addEventListener("pointermove", move); frame.addEventListener("pointerup", up);
  });
  $("#handle").addEventListener("keydown", (e) => {
    const step = e.shiftKey ? 10 : 2;
    if (e.key === "ArrowLeft") setSplit(state.split - step);
    else if (e.key === "ArrowRight") setSplit(state.split + step);
    else if (e.key === "Home") setSplit(0);
    else if (e.key === "End") setSplit(100);
    else return;
    e.preventDefault();
  });
  $$(".seg button").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
}

// ------------------------------------------------------------------ zoom (solo cliente)
const zoom = { s: 1, x: 0, y: 0 };
const ZOOM_LEVELS = [1, 1.5, 2, 3, 4, 6, 8];
function applyZoom() {
  const frame = $("#frame"), w = frame.clientWidth, h = frame.clientHeight;
  zoom.s = clamp(zoom.s, 1, 8);
  zoom.x = clamp(zoom.x, w - w * zoom.s, 0); zoom.y = clamp(zoom.y, h - h * zoom.s, 0);
  frame.style.setProperty("--zs", String(zoom.s));
  frame.style.setProperty("--zx", `${zoom.x}px`); frame.style.setProperty("--zy", `${zoom.y}px`);
  frame.dataset.zoomed = String(zoom.s > 1.001);
  $("#zoomLevel").textContent = `${Math.round(zoom.s * 100)}%`;
  $("#zoomIn").disabled = zoom.s >= 8; $("#zoomOut").disabled = zoom.s <= 1;
}
function zoomAt(next, cx, cy) {
  const frame = $("#frame"), ns = clamp(next, 1, 8), k = ns / zoom.s;
  cx ??= frame.clientWidth / 2; cy ??= frame.clientHeight / 2;
  zoom.x = cx - (cx - zoom.x) * k; zoom.y = cy - (cy - zoom.y) * k; zoom.s = ns;
  applyZoom();
}
function zoomStep(dir) {
  const next = dir > 0 ? ZOOM_LEVELS.find((l) => l > zoom.s + 1e-6) ?? 8 : [...ZOOM_LEVELS].reverse().find((l) => l < zoom.s - 1e-6) ?? 1;
  zoomAt(next);
}
function zoomFit() { zoom.s = 1; zoom.x = zoom.y = 0; applyZoom(); }
function setupZoom() {
  $("#zoomIn").addEventListener("click", () => zoomStep(1));
  $("#zoomOut").addEventListener("click", () => zoomStep(-1));
  $("#zoomFit").addEventListener("click", zoomFit);
  $("#viewport").addEventListener("wheel", (e) => {
    if (!e.ctrlKey || $("#frame").hidden) return;
    e.preventDefault();
    const r = $("#frame").getBoundingClientRect();
    const inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
    zoomAt(zoom.s * Math.exp(-e.deltaY * 0.0025), inside ? e.clientX - r.left : undefined, inside ? e.clientY - r.top : undefined);
  }, { passive: false });
  applyZoom();
}

// ------------------------------------------------------------------ clip de 5 s (reproducción)
const clip = { active: false, playing: false, preparing: false, seq: 0, controller: null, key: null,
  start: 0, duration: 0, urls: [], raf: 0 };
const vids = () => [$("#vidResult"), $("#vidOrig")];
const isVideo = () => state.source?.kind === "video" && !!state.source.duration;
const cursor = () => parseFloat($("#frameSlider").value) || 0;
const valuesKey = () => JSON.stringify(state.values);
function setCursor(t) {
  const slider = $("#frameSlider");
  slider.value = t; paintFrameSlider();
  $("#frameTime").textContent = `${fmtTime(t)} / ${fmtTime(parseFloat(slider.dataset.dur))}`;
}
function setClipStatus(kind, text) {
  const node = $("#clipStatus");
  node.hidden = !text; node.textContent = text || ""; node.dataset.kind = kind || "";
}
function paintTransport() {
  const btn = $("#playBtn");
  btn.dataset.playing = String(clip.playing);
  btn.setAttribute("aria-label", clip.playing ? "Pausar" : "Reproducir");
  btn.title = clip.playing ? "Pausar (Espacio)" : "Reproducir 5 s con el filtro (Espacio)";
}
function showClip(on) {
  vids().forEach((v) => { v.hidden = !on; });
  $("#imgOrig").hidden = $("#imgResult").hidden = on;
}
function pauseClip() {
  cancelAnimationFrame(clip.raf);
  const [main, other] = vids();
  main.pause(); other.pause();
  if (clip.active) other.currentTime = main.currentTime;
  clip.playing = false; paintTransport();
}
function startVideos() {
  const [main, other] = vids();
  other.currentTime = main.currentTime;
  clip.playing = true; paintTransport();
  main.play().catch(() => {}); other.play().catch(() => {});
  const tick = () => {
    if (!clip.playing) return;
    if (Math.abs(other.currentTime - main.currentTime) > 0.1) other.currentTime = main.currentTime;
    setCursor(clip.start + main.currentTime);
    clip.raf = requestAnimationFrame(tick);
  };
  clip.raf = requestAnimationFrame(tick);
}
function leaveClip(syncFrame) {
  clip.seq++; clip.controller?.abort(); clip.preparing = false;
  const was = clip.active;
  if (clip.playing) pauseClip();
  clip.active = false; clip.key = null;
  showClip(false);
  setClipStatus(was ? "stale" : "", was ? "clip desactualizado: ▶ lo regenera" : "");
  if (was && syncFrame && state.source && Math.abs(cursor() - state.source.t) > 0.05) seekNow(cursor());
}
const loaded = (v) => new Promise((resolve, reject) => {
  if (v.readyState >= 2) return resolve();
  v.addEventListener("loadeddata", resolve, { once: true });
  v.addEventListener("error", () => reject(new Error("El navegador no pudo reproducir el clip.")), { once: true });
});
async function generateClip(t) {
  clip.controller?.abort();
  const controller = clip.controller = new AbortController();
  const seq = ++clip.seq, key = valuesKey(), signal = controller.signal;
  clip.preparing = true; setClipStatus("busy", "preparando…");
  $("#frameBar").dataset.busy = "true";
  try {
    const [res, orig] = await Promise.all([
      post("/api/clip", { start: t, values: state.values }, { signal }),
      post("/api/clip", { start: t, original: true }, { signal })]);
    const [blobR, blobO] = await Promise.all([res.blob(), orig.blob()]);
    if (seq !== clip.seq) return;
    clip.urls.forEach((u) => URL.revokeObjectURL(u));
    clip.urls = [URL.createObjectURL(blobR), URL.createObjectURL(blobO)];
    const [vr, vo] = vids();
    vr.src = clip.urls[0]; vo.src = clip.urls[1];
    await Promise.all([loaded(vr), loaded(vo)]);
    if (seq !== clip.seq) return;
    clip.start = parseFloat(res.headers.get("X-Clip-Start"));
    clip.duration = parseFloat(res.headers.get("X-Clip-Duration"));
    clip.key = key; clip.active = true; clip.preparing = false;
    vr.currentTime = vo.currentTime = 0;
    showClip(true); setClipStatus("", "");
    setCursor(clip.start);
    if (Math.abs(clip.start - state.source.t) > 0.05) seekNow(clip.start);
    startVideos();
  } catch (err) {
    if (err.name === "AbortError" || seq !== clip.seq) return;
    clip.preparing = false; setClipStatus("error", err.message); toast(err.message, "error");
  } finally {
    if (seq === clip.seq) { clip.preparing = false; delete $("#frameBar").dataset.busy; }
  }
}
async function togglePlay() {
  if (!isVideo()) return;
  if (clip.playing) return pauseClip();
  if (clip.preparing) { leaveClip(false); setClipStatus("", ""); delete $("#frameBar").dataset.busy; return; }
  const t = cursor(), end = clip.start + clip.duration;
  if (clip.active && clip.key === valuesKey() && t >= clip.start - 0.02 && t <= end + 0.02) {
    const [main] = vids();
    main.currentTime = t >= end - 0.05 ? 0 : Math.max(0, t - clip.start);
    return startVideos();
  }
  await generateClip(t);
}
function stepFrame(dir) {
  if (!isVideo()) return;
  const fps = state.source.fps || 25, dur = state.source.duration;
  const t = clamp((Math.round(cursor() * fps) + dir) / fps, 0, Math.max(dur - 0.1, 0));
  leaveClip(false); setClipStatus("", "");
  setCursor(t); seek(t);
}
function setupClip() {
  const [main] = vids();
  main.addEventListener("ended", () => {
    pauseClip(); setCursor(clip.start + (main.duration || clip.duration));
  });
  $("#playBtn").addEventListener("click", togglePlay);
  $("#stepBack").addEventListener("click", () => stepFrame(-1));
  $("#stepFwd").addEventListener("click", () => stepFrame(1));
  $("#viewport").addEventListener("keydown", (e) => {
    if (e.target !== $("#viewport") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "ArrowLeft") stepFrame(-1); else if (e.key === "ArrowRight") stepFrame(1); else return;
    e.preventDefault();
  });
  paintTransport();
}

// ------------------------------------------------------------------ source
const fmtTime = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;
async function applySource(info) {
  state.source = info;
  const orig = $("#imgOrig");
  await new Promise((resolve) => { orig.onload = resolve; orig.onerror = resolve; orig.src = `/api/frame?v=${info.version}`; });
  $("#dropzone").hidden = true; $("#frame").hidden = false;
  $("#sourceName").textContent = info.name;
  const video = info.kind === "video" && info.duration;
  $("#frameBar").hidden = !video;
  if (video) {
    const slider = $("#frameSlider");
    slider.max = info.duration.toFixed(2); slider.step = "0.01"; slider.dataset.dur = info.duration;
    if (!clip.active) setCursor(info.t);
    else paintFrameSlider();
  }
  layoutFrame();
  $("#imgResult").src = orig.src;
  renderNow();
}
function paintFrameSlider() {
  const s = $("#frameSlider"); const p = (s.value / s.max) * 100;
  s.style.setProperty("--a", "0%"); s.style.setProperty("--b", `${p}%`);
}
async function uploadFile(file) {
  if (!file) return;
  leaveClip(false); setClipStatus("", ""); zoomFit();
  setStatus("busy", `Cargando ${file.name}…`);
  try {
    const res = await post_raw(file);
    await applySource((await res.json()).source);
    toast(`Cargado ${file.name}`);
  } catch (err) { setStatus("error", err.message); toast(err.message, "error"); }
}
const post_raw = (file) => api("/api/source", { method: "POST", body: file, headers: { "X-Filename": encodeURIComponent(file.name) } });
async function seekNow(t) {
  try { const res = await api(`/api/source?t=${t}`, { method: "POST" }); await applySource((await res.json()).source); }
  catch (err) { toast(err.message, "error"); }
}
const seek = debounce(seekNow, 200);

function setupSource() {
  const input = $("#fileInput");
  const pick = () => input.click();
  $("#dropzone").addEventListener("click", pick);
  $("#dropzone").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
  $("#btnSource").addEventListener("click", pick);
  input.addEventListener("change", () => { uploadFile(input.files[0]); input.value = ""; });
  let depth = 0;
  addEventListener("dragenter", (e) => { e.preventDefault(); depth++; $("#dropOverlay").hidden = false; });
  addEventListener("dragover", (e) => e.preventDefault());
  addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) $("#dropOverlay").hidden = true; });
  addEventListener("drop", (e) => { e.preventDefault(); depth = 0; $("#dropOverlay").hidden = true; uploadFile(e.dataTransfer.files[0]); });
  const slider = $("#frameSlider");
  slider.addEventListener("input", () => {
    const t = parseFloat(slider.value), dur = parseFloat(slider.dataset.dur);
    leaveClip(false); setClipStatus("", "");
    $("#frameTime").textContent = `${fmtTime(t)} / ${fmtTime(dur)}`; paintFrameSlider(); seek(t);
  });
}

// ------------------------------------------------------------------ yaml panel
const yamlState = { seq: 0 };
const highlightYaml = (text) => text.split("\n").map((line) => {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  if (/^#\s*[=]{5,}/.test(line) || /^# \d\./.test(line)) return `<span class="h">${esc(line)}</span>`;
  const i = line.search(/\s#\s/);
  const [code, comment] = i >= 0 ? [line.slice(0, i), line.slice(i)] : [line, ""];
  if (code.trim().startsWith("#")) return `<span class="c">${esc(line)}</span>`;
  const m = code.match(/^(\s*)([\w]+)(:)(\s*)(.*)$/);
  const body = m ? `${m[1]}<span class="k">${m[2]}</span>${m[3]}${m[4]}<span class="${/^-?[\d.]+$/.test(m[5]) ? "n" : "v"}">${esc(m[5])}</span>` : esc(code);
  return body + (comment ? `<span class="c">${esc(comment)}</span>` : "");
}).join("\n");

async function refreshYaml() {
  if ($("#yamlPanel").dataset.open !== "true") return;
  const seq = ++yamlState.seq;
  try {
    const res = await post("/api/yaml", { name: state.name || "sin-titulo", description: state.description, familia: state.familia, orden: state.orden, values: state.values });
    const text = await res.text(); if (seq !== yamlState.seq) return;
    yamlState.text = text; $("#yamlBody").innerHTML = highlightYaml(text);
  } catch (err) { if (seq === yamlState.seq) $("#yamlBody").textContent = `# ${err.message}`; }
}
const scheduleYaml = debounce(refreshYaml, 250);
function setupYaml() {
  const toggle = () => {
    const open = $("#yamlPanel").dataset.open !== "true";
    $("#yamlPanel").dataset.open = String(open); $("#yamlToggle").setAttribute("aria-expanded", String(open));
    $("#yamlBody").hidden = !open; if (open) refreshYaml();
  };
  $("#yamlToggle").addEventListener("click", (e) => { if (e.target.closest("#yamlCopy")) return; toggle(); });
  $("#yamlCopy").addEventListener("click", async (e) => {
    e.stopPropagation();
    if ($("#yamlPanel").dataset.open !== "true") await refreshYaml(); else await new Promise((r) => setTimeout(r, 0));
    try { await navigator.clipboard.writeText(yamlState.text || ""); toast("YAML copiado"); } catch { toast("No se pudo copiar", "error"); }
  });
}

// ------------------------------------------------------------------ filters: select / new / fork / save
async function discardOk() {
  if (!isDirty() || (!state.persisted && !state.name)) return true;
  return !!(await confirmDialog({ title: "Hay cambios sin guardar", text: "Si continúas se descartan los cambios de este filtro.", ok: "Descartar" }));
}
function load(name, values, description, persisted, familia = "", orden = 50) {
  state.name = name; state.persisted = persisted;
  state.values = clone(values); state.base = clone(values);
  state.description = description; state.baseDescription = description;
  state.familia = state.baseFamilia = familia; state.orden = state.baseOrden = orden;
  syncControls(); scheduleRender();
}
async function selectFilter(name) {
  const f = state.filters.find((x) => x.name === name);
  if (!f || name === state.name) { filterCombo.setValue(state.name); return; }
  if (!(await discardOk())) { filterCombo.setValue(state.name); return; }
  load(f.name, f.values, f.description, true, f.familia, f.orden);
}
async function newFilter() {
  if (!(await discardOk())) return;
  load(null, neutralValues(), "", false);
  toast("Filtro nuevo: todos los controles en neutro");
}
async function forkFilter() {
  const base = state.name || "filtro";
  const name = await askName({ title: "Duplicar filtro", value: `${base}-copia`, confirm: "Duplicar",
    help: `Crea una copia de <b>${base}</b> con otro nombre. Se guarda al pulsar Guardar.` });
  if (!name) return;
  state.name = name; state.persisted = false; state.base = clone(state.values); state.baseDescription = state.description;
  state.baseFamilia = state.familia; state.baseOrden = state.orden;
  refreshChrome(); toast(`Copia «${name}» lista: ajústala y guarda`);
}
async function saveFilter(name, overwrite) {
  try {
    await post("/api/save", { name, description: state.description, familia: state.familia, orden: state.orden, values: state.values, overwrite });
  } catch (err) {
    if (err.status === 409 && err.body.exists) {
      const ok = await confirmDialog({ title: `Sobrescribir «${name}»`, text: `filtros/${name}.yaml ya existe. Se reemplaza con los valores actuales.`, ok: "Sobrescribir" });
      return ok ? saveFilter(name, true) : false;
    }
    toast(err.message, "error"); return false;
  }
  await reloadFilters();
  state.name = name; state.persisted = true; state.base = clone(state.values); state.baseDescription = state.description;
  state.baseFamilia = state.familia; state.baseOrden = state.orden;
  refreshChrome(); toast(`Guardado en filtros/${name}.yaml`);
  return true;
}
async function save() {
  if (!state.name) return saveAs();
  if (state.persisted) {
    if (!isDirty()) { toast("No hay cambios que guardar", "error"); return; }
    const ok = await confirmDialog({ title: `Guardar «${state.name}»`, text: `Se sobrescribe filtros/${state.name}.yaml con los cambios.`, ok: "Guardar" });
    if (ok) await saveFilter(state.name, true);
  } else await saveFilter(state.name, false);
}
async function saveAs() {
  const name = await askName({ title: "Guardar como", value: state.name || "", confirm: "Guardar",
    help: "Se guarda como <span class=\"mono\">filtros/&lt;nombre&gt;.yaml</span> con todos los campos comentados." });
  if (name) await saveFilter(name, false);
}
async function revert() {
  if (!isDirty()) return;
  state.values = clone(state.base); state.description = state.baseDescription;
  state.familia = state.baseFamilia; state.orden = state.baseOrden;
  syncControls(); scheduleRender(); toast("Se deshicieron los cambios");
}
async function reloadFilters() {
  const data = await (await api("/api/filters")).json();
  state.filters = data.filters; state.errors = data.errors;
  for (const msg of Object.values(data.errors)) toast(msg, "error");
}

// ------------------------------------------------------------------ boot
function setupChrome() {
  filterCombo = createCombo({ items: [], value: null, searchable: true, label: "Filtro", placeholder: "Elegir filtro", cls: "top",
    onChange: selectFilter });
  $("#filterCombo").append(filterCombo.root);
  $("#btnNew").addEventListener("click", newFilter);
  $("#btnFork").addEventListener("click", forkFilter);
  $("#btnSave").addEventListener("click", save);
  $("#btnSaveAs").addEventListener("click", saveAs);
  $("#btnRevert").addEventListener("click", revert);
  familyCombo = createCombo({ items: [], value: "", label: "Familia", placeholder: "Sin familia", onChange: (v) => { state.familia = v; refreshChrome(); } });
  $("#familyCombo").append(familyCombo.root);
  $("#ordenInput").addEventListener("input", (e) => { state.orden = Math.min(99, Math.max(0, Math.round(Number(e.target.value) || 0))); refreshChrome(); });
  $("#descInput").addEventListener("input", (e) => { state.description = e.target.value; refreshChrome(); });
  $("#expandAll").addEventListener("click", () => sectionEls.forEach((s) => s.toggle(true)));
  $("#collapseAll").addEventListener("click", () => sectionEls.forEach((s) => s.toggle(false)));
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); return; }
    if (e.target.closest("input, textarea, select, [role=combobox], dialog") || e.ctrlKey || e.metaKey || e.altKey) return;
    const mode = { 1: "compare", 2: "original", 3: "result" }[e.key];
    if (mode) setMode(mode);
    else if (!state.source) return;
    else if (e.key === "+" || e.key === "=") zoomStep(1);
    else if (e.key === "-" || e.key === "_") zoomStep(-1);
    else if (e.key === "0") zoomFit();
    else if (e.key === " " && !e.target.closest("button, a, [role=slider]")) { e.preventDefault(); togglePlay(); }
  });
  addEventListener("beforeunload", (e) => { if (isDirty() && state.values) { e.preventDefault(); e.returnValue = ""; } });
}

async function boot() {
  setupChrome(); setupDivider(); setupZoom(); setupClip(); setupSource(); setupYaml();
  try {
    const [schema, filters, current] = await Promise.all([
      api("/api/schema").then((r) => r.json()), api("/api/filters").then((r) => r.json()), api("/api/state").then((r) => r.json())]);
    state.schema = schema.schema; state.luts = schema.luts; state.filters = filters.filters; state.errors = filters.errors;
    familyCombo.setItems([{ value: "", label: "Sin familia", sub: "Va antes de blanco y negro" },
      ...schema.schema.meta.find((m) => m.key === "familia").options.map((o) => ({ value: o, label: o }))]);
    state.defaults = neutralValues();
    state.values = neutralValues(); state.base = neutralValues();
    buildAccordion();
    const first = state.filters.find((f) => f.name === "normal") || state.filters[0];
    if (first) load(first.name, first.values, first.description, true, first.familia, first.orden); else load(null, neutralValues(), "", false);
    for (const msg of Object.values(filters.errors)) toast(msg, "error");
    if (current.source) await applySource(current.source);
    else setStatus("", "Sin imagen: arrastra una o elígela");
  } catch (err) { setStatus("error", err.message); toast(err.message, "error"); }
}
boot();

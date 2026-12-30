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
  pop.remove(); trigger.setAttribute("aria-expanded", "false"); openPop.cleanup?.();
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
  scheduleThumbRefresh();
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

// ------------------------------------------------------------------ miniaturas perezosas
/** Caché de miniaturas del cliente: clave = cuadro | alto | valores resueltos (hash). */
const thumbCache = new Map();
const loaders = new Set();
const THUMB_BATCH = 48, THUMB_CACHE_MAX = 1500;
function hashText(s) { let h = 5381; for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0; return (h >>> 0).toString(36); }
/** variante = { values?, set? }: los valores completos de la miniatura (values reemplaza a los actuales). */
function resolveVariant(variant) {
  const values = clone(variant.values ?? state.values);
  for (const [k, v] of Object.entries(variant.set || {})) setAt(values, k.split("."), v);
  return values;
}
const thumbKey = (variant, size) => `${state.source?.version}|${size}|${hashText(JSON.stringify(resolveVariant(variant)))}`;
function storeThumb(key, uri) {
  thumbCache.set(key, uri);
  if (thumbCache.size > THUMB_CACHE_MAX) thumbCache.delete(thumbCache.keys().next().value);
}
/** Pide ahora las miniaturas que faltan (una petición) y devuelve los data URI en el mismo orden. */
async function getThumbsNow(variants, size) {
  const keys = variants.map((v) => thumbKey(v, size));
  const missing = keys.map((k, i) => i).filter((i) => !thumbCache.has(keys[i]));
  if (missing.length) {
    const out = await fetchThumbs(missing.map((i, n) => ({ id: String(n), ...variants[i] })), size, state.values);
    missing.forEach((i, n) => { if (out[n]) storeThumb(keys[i], out[n]); });
  }
  return keys.map((k) => thumbCache.get(k) || null);
}

/** Carga solo las miniaturas visibles (IntersectionObserver), en lotes de a lo sumo 48. Cada <img> se
 *  registra con `observe(img, () => variante)`; `refresh()` recalcula las claves (cuadro o valores nuevos). */
function createThumbLoader({ root = null, size = 96 }) {
  const cells = new Set(), visible = new Set(), waiting = new Map();
  let timer = 0, busy = false, dead = false;
  const show = (img, uri) => { img.src = uri; img.classList.remove("loading", "err"); };
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) { visible.delete(e.target); continue; }
      visible.add(e.target); want(e.target);
    }
  }, { root, rootMargin: "120px" });
  function want(img) {
    if (dead || !state.source || !state.values) return;
    const variant = img._variant();
    const key = thumbKey(variant, size);
    img._key = key;
    const hit = thumbCache.get(key);
    if (hit) { show(img, hit); return; }
    img.classList.add("loading");
    if (!waiting.has(key)) waiting.set(key, { variant, imgs: new Set() });
    waiting.get(key).imgs.add(img);
    clearTimeout(timer); timer = setTimeout(flush, 60);
  }
  async function load(batch) {
    try {
      const out = await fetchThumbs(batch.map(([, e], i) => ({ id: String(i), ...e.variant })), size, state.values);
      batch.forEach(([key, e], i) => {
        if (!out[i]) return;
        storeThumb(key, out[i]);
        for (const img of e.imgs) if (img._key === key) show(img, out[i]);
      });
    } catch (err) {
      if (batch.length > 1) {   // un valor roto no debe dejar sin miniatura a todo el lote
        const half = batch.length >> 1;
        await load(batch.slice(0, half)); await load(batch.slice(half));
      } else for (const img of batch[0][1].imgs) { img.classList.remove("loading"); img.classList.add("err"); img.title = err.message; }
    }
  }
  async function flush() {
    if (dead || busy) return;
    const batch = [];
    for (const [key, entry] of waiting) {
      if (![...entry.imgs].some((i) => visible.has(i))) { waiting.delete(key); continue; }
      if (batch.length < THUMB_BATCH) { batch.push([key, entry]); waiting.delete(key); }
    }
    if (!batch.length) return;
    busy = true;
    await load(batch);
    busy = false;
    if (waiting.size) flush();
  }
  const loader = {
    observe(img, variantFn) { img._variant = variantFn; cells.add(img); io.observe(img); },
    unobserve(img) { cells.delete(img); visible.delete(img); io.unobserve(img); },
    refresh() {
      if (!root && ![...cells].some((c) => c.isConnected)) return loader.destroy();
      if (root && !root.isConnected) return loader.destroy();
      waiting.clear();
      for (const img of cells) { io.unobserve(img); io.observe(img); }
    },
    destroy() { dead = true; clearTimeout(timer); io.disconnect(); loaders.delete(loader); },
  };
  loaders.add(loader);
  return loader;
}
const scheduleThumbRefresh = debounce(() => loaders.forEach((l) => l.refresh()), 350);

// ------------------------------------------------------------------ selector con cuadrícula (filtros y LUTs)
/** items: [{value, label, sub?, group?, variant?}]; `variantOf(item)` da la variante de la miniatura.
 *  Misma interfaz que createCombo: {root, setValue, setItems}. */
function createGridPicker({ items, value, onChange, label = "", placeholder = "Elegir…", cls = "", size = 96, variantOf, searchPlaceholder = "Buscar…", width = 600 }) {
  let current = value;
  const trigger = el("button", { type: "button", class: `combo-btn ${cls}`, "aria-haspopup": "dialog", "aria-expanded": "false", "aria-label": label || null });
  const render = () => {
    const item = items.find((i) => i.value === current);
    trigger.replaceChildren(el("span", { class: item ? "val" : "val ph" }, item ? item.label : placeholder), el("span", { html: ICONS.updown }));
  };
  const choose = (item) => { current = item.value; render(); closePop(); onChange?.(item.value); };

  function open() {
    if (openPop && openPop.trigger === trigger) return closePop();
    closePop(false);
    const search = el("input", { type: "text", placeholder: searchPlaceholder, "aria-label": "Buscar", autocomplete: "off", spellcheck: "false", role: "combobox", "aria-expanded": "true", "aria-controls": "gridList" });
    const scroll = el("div", { class: "gscroll", role: "listbox", id: "gridList", "aria-label": label || "Opciones" });
    const pop = el("div", { class: "pop gpop", role: "dialog", "aria-label": label || "Selector" }, search, scroll);
    const loader = createThumbLoader({ root: scroll, size });
    let cellEls = [], active = -1;
    const setActive = (i, scrollTo = true) => {
      cellEls[active]?.classList.remove("active");
      active = clamp(i, 0, cellEls.length - 1);
      const c = cellEls[active]; if (!c) { search.removeAttribute("aria-activedescendant"); return; }
      c.classList.add("active"); search.setAttribute("aria-activedescendant", c.id);
      if (scrollTo) c.scrollIntoView({ block: "nearest" });
    };
    const paint = () => {
      const q = search.value.trim().toLowerCase();
      const shown = items.filter((i) => !q || `${i.label} ${i.sub || ""} ${i.group || ""}`.toLowerCase().includes(q));
      for (const old of cellEls) loader.unobserve?.(old);
      scroll.replaceChildren(); cellEls = [];
      if (!shown.length) scroll.append(el("div", { class: "empty" }, "Sin resultados"));
      let grid = null, group = Symbol();
      shown.forEach((item, n) => {
        if (!grid || item.group !== group) {
          group = item.group; grid = el("div", { class: "ggrid", role: "presentation" });
          if (item.group) scroll.append(el("div", { class: "gtitle", role: "presentation" }, item.group));
          scroll.append(grid);
        }
        const img = el("img", { class: "gthumb loading", alt: "", draggable: "false", width: 160, height: 90 });
        const cell = el("div", { class: "gcell", role: "option", id: `gc-${n}`, "aria-selected": String(item.value === current), title: item.sub ? `${item.label}: ${item.sub}` : item.label },
          img, el("span", { class: "gname" }, item.label), el("span", { html: ICONS.check }));
        cell._item = item;
        cell.addEventListener("click", () => choose(item));
        cell.addEventListener("pointermove", () => { const i = cellEls.indexOf(cell); if (i !== active) setActive(i, false); });
        grid.append(cell); cellEls.push(cell);
        loader.observe(img, () => variantOf(item));
      });
      const at = cellEls.findIndex((c) => c._item.value === current);
      setActive(at >= 0 ? at : 0, !q);
    };
    const vertical = (dir) => {
      const cur = cellEls[active]?.getBoundingClientRect(); if (!cur) return;
      const cx = cur.left + cur.width / 2;
      let best = -1, bestKey = null;
      cellEls.forEach((c, i) => {
        const r = c.getBoundingClientRect();
        if (dir > 0 ? r.top < cur.bottom - 4 : r.bottom > cur.top + 4) return;
        const key = [Math.abs(r.top - cur.top), Math.abs(r.left + r.width / 2 - cx)];
        if (!bestKey || key[0] < bestKey[0] - 4 || (Math.abs(key[0] - bestKey[0]) <= 4 && key[1] < bestKey[1])) { best = i; bestKey = key; }
      });
      if (best >= 0) setActive(best);
    };
    pop.addEventListener("keydown", (e) => {
      const horizontal = !search.value;
      if (e.key === "ArrowDown") { e.preventDefault(); vertical(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); vertical(-1); }
      else if (e.key === "ArrowRight" && horizontal) { e.preventDefault(); setActive(active + 1); }
      else if (e.key === "ArrowLeft" && horizontal) { e.preventDefault(); setActive(active - 1); }
      else if (e.key === "Home" && horizontal) { e.preventDefault(); setActive(0); }
      else if (e.key === "End" && horizontal) { e.preventDefault(); setActive(cellEls.length - 1); }
      else if (e.key === "Enter") { e.preventDefault(); if (cellEls[active]) choose(cellEls[active]._item); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closePop(); }
      else if (e.key === "Tab") closePop(false);
    });
    search.addEventListener("input", paint);
    document.body.append(pop);
    const r = trigger.getBoundingClientRect();
    const w = Math.min(width, innerWidth - 16);
    pop.style.width = `${w}px`;
    pop.style.left = `${clamp(r.left, 8, innerWidth - w - 8)}px`;
    const below = innerHeight - r.bottom - 14;
    if (below < 300 && r.top > below) { pop.style.bottom = `${innerHeight - r.top + 6}px`; pop.style.maxHeight = `${Math.min(620, r.top - 16)}px`; }
    else { pop.style.top = `${r.bottom + 6}px`; pop.style.maxHeight = `${Math.min(620, below)}px`; }
    const outside = (e) => { if (!pop.contains(e.target) && !trigger.contains(e.target)) closePop(false); };
    document.addEventListener("pointerdown", outside, true);
    openPop = { pop, trigger, outside, cleanup: () => loader.destroy() };
    trigger.setAttribute("aria-expanded", "true");
    paint();
    search.focus();
  }
  trigger.addEventListener("click", open);
  trigger.addEventListener("keydown", (e) => {
    if (["ArrowDown", "ArrowUp"].includes(e.key) && !openPop) { e.preventDefault(); open(); }
  });
  render();
  return { root: trigger, setValue(v) { current = v; render(); }, setItems(next) { items = next; render(); } };
}

// ------------------------------------------------------------------ opciones con miniaturas (quitar_bloques, calidad)
const OPTION_LABELS = { no: "Desactivado", suave: "Suave", fuerte: "Fuerte", rapida: "Rápida", alta: "Alta" };
const OPT_THUMB = 96, OPT_ZOOM = 280;
function optionVariant(path, option) {
  const set = { [path.join(".")]: option };
  const parent = path.slice(0, -1);
  const noise = path.at(-1) === "calidad" ? getAt(state.values, parent) : null;
  if (noise && !Number(noise.luminancia) && !Number(noise.color)) {
    set[[...parent, "luminancia"].join(".")] = 50; set[[...parent, "color"].join(".")] = 50;   // sin fuerza no se vería diferencia
  }
  return { set };
}
let zoomCard = null;
function hideZoom() { zoomCard?.remove(); zoomCard = null; }
/** Ampliación del centro del cuadro con todas las opciones lado a lado; la del cursor queda resaltada. */
async function showZoom(group, path, options, hovered) {
  if (zoomCard && zoomCard._group === group) { zoomCard.querySelectorAll("figure").forEach((f) => f.classList.toggle("on", f.dataset.opt === hovered)); return; }
  hideZoom();
  const card = el("div", { class: "zoomcard", role: "presentation" });
  card._group = group;
  const imgs = options.map((o) => {
    const img = el("img", { alt: "", draggable: "false" });
    card.append(el("figure", { "data-opt": o, class: o === hovered ? "on" : "" }, el("div", { class: "zc-crop loading" }, img), el("figcaption", {}, OPTION_LABELS[o] || o)));
    return img;
  });
  document.body.append(card); zoomCard = card;
  const place = () => {
    const panel = $(".panel").getBoundingClientRect(), g = group.getBoundingClientRect();
    card.style.left = `${Math.max(8, panel.left - card.offsetWidth - 10)}px`;
    card.style.top = `${clamp(g.top - 20, 8, innerHeight - card.offsetHeight - 8)}px`;
  };
  place();
  try {
    const uris = await getThumbsNow(options.map((o) => optionVariant(path, o)), OPT_ZOOM);
    if (zoomCard !== card) return;
    uris.forEach((u, i) => { if (u) { imgs[i].src = u; imgs[i].parentElement.classList.remove("loading"); } });
  } catch { /* la ampliación es opcional */ }
}
function choiceRow(field, path) {
  const options = field.options.slice();
  let current = getAt(state.values, path);
  const buttons = options.map((o) => {
    const img = el("img", { class: "gthumb loading", alt: "", draggable: "false", width: 160, height: 90 });
    const btn = el("button", { type: "button", class: "opt", role: "radio", "data-opt": o, "aria-checked": "false", tabindex: "-1" },
      img, el("span", { class: "gname" }, OPTION_LABELS[o] || o));
    btn._img = img;
    return btn;
  });
  const group = el("div", { class: "opt-grid", role: "radiogroup", "aria-label": field.label }, buttons);
  const paint = () => buttons.forEach((b) => {
    const on = b.dataset.opt === current;
    b.setAttribute("aria-checked", String(on)); b.tabIndex = on ? 0 : -1;
  });
  const choose = (o, focus = false) => {
    if (o === current) return;
    current = o; paint(); modMark(row, path, field); onValue(path, o);
    if (focus) buttons.find((b) => b.dataset.opt === o)?.focus();
  };
  const loader = createThumbLoader({ size: OPT_THUMB });
  for (const b of buttons) {
    loader.observe(b._img, () => optionVariant(path, b.dataset.opt));
    b.addEventListener("click", () => choose(b.dataset.opt));
    for (const ev of ["pointerenter", "focus"]) b.addEventListener(ev, () => showZoom(group, path, options, b.dataset.opt));
    b.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault(); choose(options[clamp(options.indexOf(current) + step, 0, options.length - 1)], true);
    });
  }
  group.addEventListener("pointerleave", hideZoom);
  group.addEventListener("focusout", (e) => { if (!group.contains(e.relatedTarget)) hideZoom(); });
  group.addEventListener("keydown", (e) => { if (e.key === "Escape") hideZoom(); });
  const row = el("div", { class: "row" },
    el("div", { class: "row-head" }, el("span", { class: "row-label" }, field.label)), group,
    el("p", { class: "hint" }, `${field.help}. Pasa el cursor para ampliar el centro.`));
  register(path, (v) => { current = v; paint(); modMark(row, path, field); }, row);
  paint(); modMark(row, path, field);
  return row;
}

// ------------------------------------------------------------------ LUTs
const lutGroupLabel = (group) => {
  const parts = group.split("/").filter((p) => p && p !== "rawtherapee");
  if (!parts.length) return group === "filtros" ? "Mis LUTs (filtros/)" : "Otros";
  const kind = { Color: "color", "Black-and-White": "B/N" }[parts[0]];
  return kind && parts[1] ? `${parts[1]} (${kind})` : parts.join(" · ");
};
function lutRow(field, path) {
  const items = [{ value: "", label: "Sin LUT", sub: "Los valores actuales sin LUT" },
    ...state.luts.map((l) => ({ value: l.path, label: l.path.split("/").pop().replace(/\.(png|cube)$/i, ""), sub: l.path, group: lutGroupLabel(l.group) }))];
  const variantOf = (item) => {
    const strength = Number(state.values.lut?.intensidad) || 0;
    return { set: { "lut.archivo": item.value, "lut.intensidad": strength > 0 ? strength : 100 } };
  };
  const picker = createGridPicker({ items, label: "Look (LUT)", placeholder: "Sin LUT", size: 96, variantOf, searchPlaceholder: "Buscar LUT o marca (Kodak, Fuji…)",
    value: getAt(state.values, path), onChange: (v) => { modMark(row, path, field); onValue(path, v); } });
  const row = el("div", { class: "row" },
    el("div", { class: "row-head" }, el("span", { class: "row-label" }, "Look (LUT)")), picker.root,
    el("p", { class: "hint" }, `${state.luts.length} instalados. Se aplica con la intensidad de abajo.`));
  register(path, (v) => { picker.setValue(v); modMark(row, path, field); }, row);
  modMark(row, path, field);
  return row;
}

// ------------------------------------------------------------------ curva (editor gráfico)
const CURVE_PRESETS = [["Fílmica suave", "0/0.03 0.25/0.22 0.75/0.78 1/0.97"],
  ["Contraste en S", "0/0 0.25/0.18 0.75/0.82 1/1"], ["Levantar negros", "0/0.06 1/1"], ["Quitar", ""]];
const CURVE_RE = /^\s*(\d*\.?\d+\/\d*\.?\d+)(\s+\d*\.?\d+\/\d*\.?\d+)*\s*$/;
const CURVE_CHANNELS = [["maestra", "Maestra", "#ededed"], ["rojo", "R", "#ef4444"],
  ["verde", "G", "#22c55e"], ["azul", "B", "#3b82f6"]];
const CURVE_SIZE = 256, CURVE_PAD = 14, MIN_GAP = 0.01, HIT_RADIUS = 11;

/** "x/y x/y" -> [[x, y], ...] (null if it is not a valid curve; [] when empty). */
function parsePoints(text) {
  const t = (text || "").trim();
  if (!t) return [];
  if (!CURVE_RE.test(t)) return null;
  const pts = t.split(/\s+/).map((p) => p.split("/").map(Number));
  for (let i = 0; i < pts.length; i++) {
    const [x, y] = pts[i];
    if (!(x >= 0 && x <= 1 && y >= 0 && y <= 1) || (i && x <= pts[i - 1][0])) return null;
  }
  return pts;
}
const formatPoints = (pts) => pts.map(([x, y]) => `${fmt(x)}/${fmt(y)}`).join(" ");

/** Monotone cubic (pchip, Fritsch-Carlson) like ffmpeg's `interp=pchip`; flat outside the points. */
function pchipFn(pts) {
  const n = pts.length;
  if (n === 0) return (x) => x;
  if (n === 1) return () => pts[0][1];
  const h = [], d = [];
  for (let i = 0; i < n - 1; i++) { h.push(pts[i + 1][0] - pts[i][0]); d.push((pts[i + 1][1] - pts[i][1]) / h[i]); }
  const m = new Array(n).fill(0);
  if (n === 2) m[0] = m[1] = d[0];
  else {
    for (let i = 1; i < n - 1; i++) {
      if (d[i - 1] * d[i] > 0) {
        const w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1];
        m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
      }
    }
    const edge = (h0, h1, d0, d1) => {
      let v = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1);
      if (Math.sign(v) !== Math.sign(d0)) v = 0;
      else if (Math.sign(d0) !== Math.sign(d1) && Math.abs(v) > 3 * Math.abs(d0)) v = 3 * d0;
      return v;
    };
    m[0] = edge(h[0], h[1], d[0], d[1]);
    m[n - 1] = edge(h[n - 2], h[n - 3], d[n - 2], d[n - 3]);
  }
  return (x) => {
    if (x <= pts[0][0]) return pts[0][1];
    if (x >= pts[n - 1][0]) return pts[n - 1][1];
    let i = 0; while (x > pts[i + 1][0]) i++;
    const t = (x - pts[i][0]) / h[i], t2 = t * t, t3 = t2 * t;
    const y = (2 * t3 - 3 * t2 + 1) * pts[i][1] + (t3 - 2 * t2 + t) * h[i] * m[i]
      + (-2 * t3 + 3 * t2) * pts[i + 1][1] + (t3 - t2) * h[i] * m[i + 1];
    return clamp(y, 0, 1);
  };
}
function curvePath(pts) {
  const f = pchipFn(pts), S = CURVE_SIZE, parts = [];
  for (let i = 0; i <= 128; i++) { const x = i / 128; parts.push(`${i ? "L" : "M"}${(x * S).toFixed(1)} ${((1 - f(x)) * S).toFixed(1)}`); }
  return parts.join("");
}

/** Luminance histogram (64 bins) of the original frame, read from the already loaded <img>. */
function frameHistogram(img) {
  if (!img.naturalWidth) return null;
  const w = 96, h = Math.max(1, Math.round(w * img.naturalHeight / img.naturalWidth));
  const canvas = el("canvas", { width: w, height: h });
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0, w, h);
  const px = ctx.getImageData(0, 0, w, h).data, bins = new Array(64).fill(0);
  for (let i = 0; i < px.length; i += 4) {
    bins[Math.min(63, Math.floor((0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]) / 4))]++;
  }
  const top = Math.max(...bins.map(Math.sqrt)) || 1;
  return bins.map((b) => Math.sqrt(b) / top);
}

const SVGNS = "http://www.w3.org/2000/svg";
function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

/** Thumbnails of the current frame (server-side, `POST /api/thumbs`).
 *  `sets` = [{ id, set: { "seccion.campo": valor } }] applied over `base` (default: the current values);
 *  returns { id: dataURI }. Reused by every visual selector of the editor. */
async function fetchThumbs(sets, size = 140, base = state.values) {
  const res = await post("/api/thumbs", { values: base, variants: sets, size });
  return (await res.json()).thumbs;
}

function curveView(section) {
  const wrap = el("div", { class: "curve-editor" });
  const S = CURVE_SIZE, P = CURVE_PAD;
  let active = "maestra", selected = -1, dragging = false;
  const pathOf = (key) => [section.key, key];
  const read = (key) => parsePoints(getAt(state.values, pathOf(key))) || [];
  const fieldOf = (key) => section.fields.find((f) => f.key === key);
  const colorOf = () => CURVE_CHANNELS.find(([k]) => k === active)[2];

  const tabs = el("div", { class: "tabs", role: "tablist", "aria-label": "Canal de la curva" });
  const tabEls = {};
  for (const [key, label, color] of CURVE_CHANNELS) {
    const tab = el("button", { type: "button", class: "tab", role: "tab", id: `ct-${key}`, "aria-controls": "curvePanel",
      style: `--c:${color}`, title: fieldOf(key)?.help || "", onclick: () => setActive(key) },
    el("span", { class: "sw" }), label);
    tab.addEventListener("keydown", (e) => {
      const i = CURVE_CHANNELS.findIndex(([k]) => k === active), n = CURVE_CHANNELS.length;
      const next = e.key === "ArrowRight" ? (i + 1) % n : e.key === "ArrowLeft" ? (i + n - 1) % n : -1;
      if (next >= 0) { e.preventDefault(); setActive(CURVE_CHANNELS[next][0]); tabEls[CURVE_CHANNELS[next][0]].focus(); }
    });
    tabEls[key] = tab; tabs.append(tab);
  }

  const svg = svgEl("svg", { viewBox: `${-P} ${-P} ${S + 2 * P} ${S + 2 * P}`, class: "curve-graph", id: "curveGraph",
    role: "application", tabindex: "0",
    "aria-label": "Gráfico de la curva: clic agrega un punto, arrastra para moverlo, doble clic lo quita, flechas lo ajustan" });
  const hist = svgEl("path", { class: "curve-hist" });
  const grid = svgEl("g", { class: "curve-grid" });
  for (let i = 0; i <= 4; i++) {
    const p = (i * S) / 4;
    grid.append(svgEl("line", { x1: p, y1: 0, x2: p, y2: S }), svgEl("line", { x1: 0, y1: p, x2: S, y2: p }));
  }
  const diag = svgEl("line", { class: "curve-diag", x1: 0, y1: S, x2: S, y2: 0 });
  const lines = {};
  for (const [key, , color] of CURVE_CHANNELS) lines[key] = svgEl("path", { class: "curve-line", stroke: color, fill: "none" });
  const dots = svgEl("g", { class: "curve-dots" });
  svg.append(grid, hist, diag, ...Object.values(lines), dots);

  const readout = el("div", { class: "curve-readout mono muted", "aria-live": "polite" }, "\u00a0");
  const reset = el("button", { type: "button", class: "btn small", onclick: () => { selected = -1; commit([], false); } }, "Restablecer");
  const text = el("input", { type: "text", class: "curve-input", id: "curveText", placeholder: "0/0 0.5/0.55 1/1", spellcheck: "false" });
  const textRow = el("div", { class: "curve-text" }, el("label", { class: "curve-text-label", for: "curveText" }, "Valor"), text);

  const X = (x) => x * S, Y = (y) => (1 - y) * S;
  const locked = (pts, i) => pts[i][0] === 0 || pts[i][0] === 1;

  function paint() {
    const pts = read(active), color = colorOf();
    for (const [key] of CURVE_CHANNELS) {
      const mine = read(key);
      lines[key].setAttribute("d", mine.length ? curvePath(mine) : "");
      lines[key].classList.toggle("on", key === active);
      lines[key].classList.toggle("faint", key !== active);
      tabEls[key].setAttribute("aria-selected", String(key === active));
      tabEls[key].tabIndex = key === active ? 0 : -1;
      tabEls[key].dataset.mod = String(mine.length > 0);
    }
    $("#curvePanel", wrap)?.setAttribute("aria-labelledby", `ct-${active}`);
    diag.classList.toggle("hide", pts.length > 0);
    dots.replaceChildren();
    if (selected >= pts.length) selected = pts.length - 1;
    pts.forEach(([x, y], i) => {
      const g = svgEl("g", { class: "curve-pt", "data-i": i, tabindex: "0", role: "slider",
        "aria-label": `Punto ${i + 1} de ${pts.length}`, "aria-valuemin": "0", "aria-valuemax": "100",
        "aria-valuenow": String(Math.round(y * 100)), "aria-valuetext": `entrada ${fmt(x)}, salida ${fmt(y)}` });
      g.append(svgEl("circle", { cx: X(x), cy: Y(y), r: 14, class: "hit" }),
        svgEl("circle", { cx: X(x), cy: Y(y), r: i === selected ? 6.5 : 5, fill: i === selected ? color : "#000", stroke: color, class: "dot" }));
      if (i === selected) g.classList.add("sel");
      g.addEventListener("focus", () => { selected = i; showReadout(read(active), i); markSelected(); });
      dots.append(g);
    });
    if (document.activeElement !== text) text.value = getAt(state.values, pathOf(active));
    text.classList.remove("bad");
    reset.disabled = pts.length === 0;
    text.setAttribute("aria-label", `Curva ${fieldOf(active).label}, valor en texto`);
    showReadout(pts, selected);
  }
  function markSelected() {
    const color = colorOf();
    $$(".curve-pt", dots).forEach((g, i) => {
      const dot = g.querySelector(".dot"), on = i === selected;
      g.classList.toggle("sel", on); dot.setAttribute("r", on ? 6.5 : 5); dot.setAttribute("fill", on ? color : "#000");
    });
  }
  function showReadout(pts, i) {
    readout.textContent = i >= 0 && pts[i] ? `Entrada ${fmt(pts[i][0])} → salida ${fmt(pts[i][1])}` : "\u00a0";
  }
  function commit(pts, refocus = true) {
    onValue(pathOf(active), formatPoints(pts));
    paint();
    if (refocus && selected >= 0) dots.querySelector(`[data-i="${selected}"]`)?.focus({ preventScroll: true });
  }
  function setActive(key) { active = key; selected = -1; paint(); refreshThumbs(); }

  const toUnit = (e) => {
    const r = svg.getBoundingClientRect(), k = (S + 2 * P) / r.width;
    return [((e.clientX - r.left) * k - P) / S, 1 - ((e.clientY - r.top) * k - P) / S, k];
  };
  const hit = (pts, ux, uy, k) => {
    let best = -1, bestD = (HIT_RADIUS * k) / S;
    pts.forEach(([x, y], i) => { const d = Math.hypot(x - ux, y - uy); if (d <= bestD) { best = i; bestD = d; } });
    return best;
  };
  const round3 = (v) => Math.round(v * 1000) / 1000;
  function moveTo(pts, i, ux, uy) {
    const lo = i > 0 ? pts[i - 1][0] + MIN_GAP : 0, hi = i < pts.length - 1 ? pts[i + 1][0] - MIN_GAP : 1;
    const x = locked(pts, i) ? pts[i][0] : clamp(round3(ux), Math.min(lo, hi), Math.max(lo, hi));
    pts[i] = [x, clamp(round3(uy), 0, 1)];
  }
  svg.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    let pts = read(active);
    const [ux, uy, k] = toUnit(e);
    let i = hit(pts, ux, uy, k);
    if (i < 0) {
      if (!pts.length) pts = [[0, 0], [1, 1]];
      const nx = round3(clamp(ux, 0, 1));
      if (pts.some(([x]) => Math.abs(x - nx) < MIN_GAP)) return;
      pts.push([nx, clamp(round3(uy), 0, 1)]);
      pts.sort((a, b) => a[0] - b[0]);
      selected = pts.findIndex(([x]) => x === nx);
      commit(pts, false);
    } else { selected = i; paint(); }
    dragging = true;
    svg.setPointerCapture(e.pointerId);
    svg.focus({ preventScroll: true });
    const move = (ev) => {
      const cur = read(active), [mx, my] = toUnit(ev);
      if (!cur[selected]) return;
      moveTo(cur, selected, mx, my); commit(cur, false);
    };
    const up = () => {
      dragging = false;
      svg.removeEventListener("pointermove", move); svg.removeEventListener("pointerup", up); svg.removeEventListener("pointercancel", up);
    };
    svg.addEventListener("pointermove", move); svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
  });
  function removeAt(i) {
    const pts = read(active);
    if (!pts[i] || pts.length <= 2 || locked(pts, i)) return false;
    pts.splice(i, 1); selected = Math.min(i, pts.length - 1); commit(pts); return true;
  }
  svg.addEventListener("dblclick", (e) => {
    const [ux, uy, k] = toUnit(e), i = hit(read(active), ux, uy, k);
    if (i >= 0) removeAt(i);
  });
  svg.addEventListener("keydown", (e) => {
    const pts = read(active);
    if (selected < 0 || !pts[selected]) return;
    if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); removeAt(selected); return; }
    const step = e.shiftKey ? 0.05 : 0.01;
    const dx = e.key === "ArrowRight" ? step : e.key === "ArrowLeft" ? -step : 0;
    const dy = e.key === "ArrowUp" ? step : e.key === "ArrowDown" ? -step : 0;
    if (!dx && !dy) return;
    e.preventDefault();
    const [x, y] = pts[selected];
    moveTo(pts, selected, x + dx, y + dy); commit(pts);
  });

  text.addEventListener("input", () => {
    const pts = parsePoints(text.value);
    text.classList.toggle("bad", pts === null);
    if (pts === null) return;
    selected = -1;
    onValue(pathOf(active), text.value.trim());
    paint();
  });

  // Histograma del cuadro original (solo en el navegador)
  const img = $("#imgOrig");
  const drawHist = () => {
    const bins = frameHistogram(img);
    if (!bins) { hist.setAttribute("d", ""); return; }
    const w = S / bins.length, top = (b) => (S - b * S * 0.9).toFixed(1);
    hist.setAttribute("d", `M0 ${S}` + bins.map((b, i) => `L${(i * w).toFixed(1)} ${top(b)}L${((i + 1) * w).toFixed(1)} ${top(b)}`).join("") + `L${S} ${S}Z`);
  };

  // Ejemplos: miniaturas del cuadro actual con la curva aplicada al canal activo
  const presetBtns = CURVE_PRESETS.map(([name, pts]) => {
    const image = el("img", { alt: `Ejemplo ${name}`, width: 120, height: 68, draggable: "false" });
    const btn = el("button", { type: "button", class: "preset-thumb", title: pts || "Sin curva",
      onclick: () => { selected = -1; commit(parsePoints(pts) || [], false); } }, image, el("span", {}, name));
    return { btn, image, pts };
  });
  const presets = el("div", { class: "preset-grid", role: "group", "aria-label": "Curvas de ejemplo" }, presetBtns.map((p) => p.btn));
  let thumbSeq = 0;
  const refreshThumbs = debounce(async () => {
    if (!state.source || !state.values || !wrap.isConnected) return;
    const seq = ++thumbSeq, field = `${section.key}.${active}`;
    try {
      const thumbs = await fetchThumbs(presetBtns.map((p, i) => ({ id: String(i), set: { [field]: p.pts } })), 120);
      if (seq !== thumbSeq) return;
      presetBtns.forEach((p, i) => { if (thumbs[i]) p.image.src = thumbs[i]; });
    } catch { /* las miniaturas son opcionales */ }
  }, 300);
  img.addEventListener("load", () => { drawHist(); refreshThumbs(); });
  state.onRendered = () => { if (wrap.isConnected) refreshThumbs(); };

  for (const [key] of CURVE_CHANNELS) register(pathOf(key), () => { if (!dragging) paint(); }, wrap);
  const hint = el("p", { class: "hint" }, "Clic agrega un punto, arrastra para moverlo, doble clic lo quita. Con un punto elegido usa las flechas (Shift = más rápido).");
  wrap.append(presets, tabs,
    el("div", { class: "curve-box", id: "curvePanel", role: "tabpanel", "aria-labelledby": `ct-${active}` }, svg),
    el("div", { class: "curve-bar" }, readout, reset), hint, textRow);
  paint(); drawHist(); refreshThumbs();
  return wrap;
}

function fieldRow(field, path) {
  if (field.kind === "num") return sliderRow(field, path);
  if (field.kind === "bool") return toggleRow(field, path);
  if (field.kind === "choice") return choiceRow(field, path);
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
  const items = state.filters.map((f) => ({ value: f.name, label: f.name, sub: f.description, group: f.familia || "Sin familia", values: f.values }));
  if (state.name && !items.some((i) => i.value === state.name)) items.unshift({ value: state.name, label: state.name, sub: "Nuevo, sin guardar", group: "Nuevo", values: null });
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
    state.onRendered?.();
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
  scheduleThumbRefresh();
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
  syncControls(); scheduleRender(); scheduleThumbRefresh();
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
  filterCombo = createGridPicker({ items: [], value: null, label: "Filtro", placeholder: "Elegir filtro", cls: "top", size: 96,
    searchPlaceholder: "Buscar filtro…", width: 640, onChange: selectFilter,
    variantOf: (item) => ({ values: item.values || state.values }) });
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

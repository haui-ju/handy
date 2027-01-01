"""Static HTML page: a mosaic of filter previews with an on-demand viewer."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path

from enhance_shared.grading import Grade

INDEX_NAME = "index.html"

STYLE = """
:root {
  --bg: #000; --card: #0a0a0a; --line: #262626; --line-hover: #3f3f3f;
  --text: #ededed; --muted: #a1a1a1; --head: 52px;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 14px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
kbd {
  background: var(--card); border: 1px solid var(--line); border-radius: 5px;
  padding: 0 6px; color: var(--text); font: 500 11px var(--mono);
}
.top {
  position: sticky; top: 0; z-index: 10; height: var(--head); padding: 0 16px;
  display: flex; align-items: center; gap: 20px;
  background: rgba(0,0,0,.8); backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--line);
}
.top h1 {
  margin: 0; font-size: 14px; font-weight: 600; letter-spacing: -.2px; white-space: nowrap;
}
.hint { color: var(--muted); font-size: 12px; white-space: nowrap; }
.frames { margin-left: auto; display: flex; gap: 6px; }
.frames label { cursor: pointer; }
.frames input { position: absolute; opacity: 0; pointer-events: none; }
.frames span {
  display: flex; align-items: center; gap: 8px; height: 30px; padding: 0 12px 0 8px;
  border: 1px solid var(--line); border-radius: 8px; color: var(--muted);
  font-size: 13px; transition: border-color .15s, color .15s, background .15s;
}
.frames span::before {
  content: ""; width: 16px; height: 16px; border-radius: 5px; display: grid;
  place-items: center; color: #000; font: 700 11px/1 system-ui;
  border: 1px solid var(--line-hover); transition: background-color .15s, border-color .15s;
}
.frames label:hover span { border-color: var(--line-hover); color: var(--text); }
.frames input:checked + span {
  color: var(--text); border-color: var(--line-hover); background: var(--card);
}
.frames input:checked + span::before {
  background-color: #fff; border-color: #fff;
  content: "\\2713";
}
.frames input:focus-visible + span { outline: 2px solid #fff; outline-offset: 2px; }
.app { display: grid; grid-template-columns: 1fr; }
body.open .app { grid-template-columns: minmax(0, 1fr) 46%; }
.mosaic {
  display: grid; gap: 0; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  align-content: start;
}
.cell {
  position: relative; display: block; color: var(--text); background: #111; overflow: hidden;
}
.cell[hidden] { display: none; }
.cell img { display: block; width: 100%; height: auto; transition: opacity .15s; }
.cell:hover img { opacity: .85; }
.cell b {
  position: absolute; top: 6px; left: 6px; max-width: calc(100% - 12px);
  padding: 1px 7px; border-radius: 5px; background: rgba(0,0,0,.85); color: #fff;
  font: 600 12px/18px var(--mono);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.cell.rec::after {
  content: "\\2605 recomendado"; position: absolute; right: 6px; bottom: 6px;
  padding: 1px 7px; border-radius: 5px; background: #ffd54a; color: #000;
  font: 700 11px/18px var(--mono);
}
.cell em {
  position: absolute; left: 6px; bottom: 6px; padding: 1px 7px; border-radius: 5px;
  background: #ff8a3d; color: #000; font: normal 700 11px/18px var(--mono);
}
.recs { padding: 8px 16px; border-bottom: 1px solid var(--line); font-size: 13px; }
.recs strong { color: #ffd54a; margin-right: 8px; }
.recs span { margin-right: 16px; white-space: nowrap; }
.cell.active { outline: 2px solid #fff; outline-offset: -2px; z-index: 1; }
.viewer {
  position: sticky; top: var(--head); height: calc(100vh - var(--head));
  display: flex; flex-direction: column; background: var(--card);
  border-left: 1px solid var(--line);
}
.viewer[hidden] { display: none; }
.viewer header {
  display: flex; align-items: center; justify-content: space-between;
  height: 40px; padding: 0 8px 0 14px; border-bottom: 1px solid var(--line);
  font: 500 13px var(--mono);
}
.viewer header span { color: var(--muted); }
.viewer button {
  width: 28px; height: 28px; border: 1px solid transparent; border-radius: 7px;
  background: none; color: var(--muted); font-size: 14px; cursor: pointer;
}
.viewer button:hover { color: var(--text); border-color: var(--line-hover); }
.viewer img { flex: 1; min-height: 0; width: 100%; object-fit: contain; padding: 12px; }
footer { color: var(--muted); padding: 16px; font-size: 12px; }
@media (max-width: 999px) {
  .hint { display: none; }
  body.open .app { grid-template-columns: 1fr; }
  .viewer { position: fixed; inset: var(--head) 0 0 0; height: auto; z-index: 5; }
}
"""


SCRIPT = """
const root = document.documentElement;
const cells = [...document.querySelectorAll(".cell")];
const boxes = [...document.querySelectorAll(".frames input")];
const viewer = document.querySelector(".viewer");
const image = viewer.querySelector("img");
const title = viewer.querySelector("header strong");
const subtitle = viewer.querySelector("header span");
const KEYS = {ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0]};
let active = null;

const visible = () => cells.filter(cell => !cell.hidden);

function close() {
  active?.classList.remove("active");
  active = null;
  viewer.hidden = true;
  document.body.classList.remove("open");
}

function open(cell) {
  active?.classList.remove("active");
  active = cell;
  cell.classList.add("active");
  const {number, filter, index} = cell.dataset;
  title.textContent = `${number} \\u00b7 ${filter}`;
  subtitle.textContent = ` \\u00b7 cuadro ${index}`;
  image.src = cell.href;
  image.alt = cell.querySelector("img").alt;
  viewer.hidden = false;
  document.body.classList.add("open");
  cell.scrollIntoView({block: "nearest", behavior: "smooth"});
}

function refresh() {
  const shown = boxes.filter(box => box.checked).map(box => box.value);
  cells.forEach(cell => { cell.hidden = !shown.includes(cell.dataset.index); });
  if (active?.hidden) close();
}

// Next cell for an arrow key among the visible ones; stays put at the edges.
function step(key, from) {
  const list = visible();
  const [dFilter, dCell] = KEYS[key];
  if (dCell) return list[list.indexOf(from) + dCell] ?? from;
  const names = [...new Set(list.map(cell => cell.dataset.filter))];
  const target = names[names.indexOf(from.dataset.filter) + dFilter];
  return list.find(cell => cell.dataset.filter === target
    && cell.dataset.index === from.dataset.index) ?? from;
}

root.classList.add("js");
boxes.forEach(box => box.addEventListener("change", () => {
  if (!boxes.some(other => other.checked)) box.checked = true;  // keep one on
  refresh();
}));
cells.forEach(cell => cell.addEventListener("click", event => {
  event.preventDefault();
  open(cell);
}));
viewer.querySelector("button").addEventListener("click", close);
document.addEventListener("keydown", event => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
  if (event.key === "Escape") return close();
  if (!(event.key in KEYS)) return;
  event.preventDefault();
  open(active ? step(event.key, active) : visible()[0]);
});
refresh();
"""


def render(filters: Mapping[str, Grade], image_names: Sequence[str],
           recommended: Mapping[str, str] | None = None,
           warnings: Mapping[str, str] | None = None) -> str:
    """Full HTML document: sticky header, mosaic of cells and a hidden viewer."""
    recommended = recommended or {}
    warnings = warnings or {}
    cells = "\n".join(_cell(number, name, index, image, recommended.get(name),
                            warnings.get(name))
                      for number, name in enumerate(filters, 1)
                      for index, image in enumerate(image_names, 1))
    boxes = "\n".join(
        f'  <label><input type="checkbox" name="frame" value="{index}"'
        f' checked><span>Cuadro {index}</span></label>'
        for index in range(1, len(image_names) + 1))
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vistas previas de filtros · enhance</title>
<style>{STYLE}</style>
</head>
<body>
<div class="top">
  <h1>Vistas previas de filtros</h1>
  <span class="hint">{len(filters)} filtros · <kbd>←</kbd> <kbd>→</kbd> imagen ·
  <kbd>↑</kbd> <kbd>↓</kbd> filtro · <kbd>Esc</kbd> cierra</span>
  <div class="frames">
{boxes}
  </div>
</div>
{_note(filters, recommended)}<div class="app">
<main class="mosaic">
{cells}
</main>
<aside class="viewer" hidden>
  <header><div><strong></strong><span></span></div>
  <button type="button" aria-label="Cerrar">✕</button></header>
  <img alt="">
</aside>
</div>
<footer>Generado por enhance · las imágenes se crean sobre el video original,
sin la mejora con IA. Escribe el número o nombre del filtro en la terminal.</footer>
<script>{SCRIPT}</script>
</body>
</html>
"""


def _note(filters: Mapping[str, Grade], recommended: Mapping[str, str]) -> str:
    """The "Recomendados" line under the header, in recommendation order."""
    if not recommended:
        return ""
    names = list(filters)
    items = "".join(f"<span><b>{names.index(name) + 1} {escape(name)}</b> — {escape(reason)}</span>"
                    for name, reason in recommended.items())
    return f'<div class="recs"><strong>★ Recomendados</strong>{items}</div>\n'


def _cell(number: int, name: str, index: int, image: str, reason: str | None = None,
          warning: str | None = None) -> str:
    folder = escape(name, quote=True)
    hint = f' title="{escape(reason, quote=True)}"' if reason else ""
    css = "cell rec" if reason else "cell"
    badge = f"<em>⚠ {escape(warning)}</em>" if warning else ""
    return (
        f'<a class="{css}" href="{folder}/{escape(image, quote=True)}" target="_blank" '
        f'data-filter="{folder}" data-index="{index}" data-number="{number}"{hint}>'
        f'<img src="{folder}/{escape(image, quote=True)}" alt="{folder} · cuadro {index}" '
        f'loading="lazy"><b>{number} {escape(name)}</b>{badge}</a>')


def write_index(folder: Path, filters: Mapping[str, Grade], image_names: Sequence[str],
                recommended: Mapping[str, str] | None = None,
                warnings: Mapping[str, str] | None = None) -> Path:
    """Write `index.html` into the previews folder and return its path."""
    path = folder / INDEX_NAME
    path.write_text(render(filters, image_names, recommended, warnings), encoding="utf-8")
    return path

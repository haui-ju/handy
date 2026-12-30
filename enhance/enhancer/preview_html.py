"""Static HTML page that shows every filter preview side by side (arrow keys optional)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path

from enhancer.grading import Grade

INDEX_NAME = "index.html"

STYLE = """
:root {
  --bg: #000; --card: #0a0a0a; --line: #262626; --line-hover: #3f3f3f;
  --text: #ededed; --muted: #a1a1a1; --accent: #fff;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
header { padding: 28px 24px 8px; width: 46%; }
h1 { margin: 0 0 6px; font-size: 24px; font-weight: 600; letter-spacing: -.4px; }
header p { margin: 0; color: var(--muted); }
kbd {
  background: var(--card); border: 1px solid var(--line); border-radius: 6px;
  padding: 1px 7px; color: var(--text); font: 500 12px var(--mono);
}
.layout { padding: 16px 24px 24px; }
.list { display: grid; gap: 14px; width: 46%; }
article {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 14px; transition: border-color .15s;
}
article:hover { border-color: var(--line-hover); }
.title { display: flex; align-items: center; gap: 10px; margin-bottom: 4px; }
.num {
  flex: none; min-width: 28px; padding: 0 8px; height: 24px; display: grid;
  place-items: center; border-radius: 999px; border: 1px solid var(--line-hover);
  font: 500 12px var(--mono); color: var(--text);
}
h2 { margin: 0; font-size: 16px; font-weight: 600; }
.desc { margin: 0 0 12px; color: var(--muted); font-size: 13px; }
.frames { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.frames a {
  display: block; border-radius: 8px; overflow: hidden; background: #111;
  border: 1px solid var(--line); transition: border-color .15s;
}
.frames a:hover { border-color: #777; }
.frames img { display: block; width: 100%; height: auto; }
.viewer {
  position: fixed; top: 24px; right: 24px; bottom: 24px; width: calc(54% - 48px);
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px; display: flex; flex-direction: column; overflow: hidden;
}
.viewer figure { display: none; margin: 0; min-height: 0; flex: 1; flex-direction: column; }
.viewer figure:target { display: flex; }
.viewer figcaption { margin-bottom: 12px; font: 500 14px var(--mono); }
.viewer figcaption span { color: var(--muted); }
.viewer img {
  flex: 1; min-height: 0; width: 100%; object-fit: contain; border-radius: 8px;
  background: #000;
}
.viewer .empty {
  flex: 1; display: grid; place-items: center; text-align: center;
  color: var(--muted); border: 1px dashed var(--line-hover); border-radius: 8px;
}
.viewer:has(:target) .empty { display: none; }
.hint { margin: 12px 0 0; color: var(--muted); font-size: 13px; text-align: center; }
footer { color: var(--muted); padding: 8px 24px 32px; font-size: 13px; width: 46%; }
@media (max-width: 999px) {
  .list, header, footer { width: auto; }
  .viewer {
    position: static; width: auto; margin-top: 14px; min-height: 60vh;
  }
  .viewer img { flex: none; height: auto; max-height: 80vh; }
}
"""


SCRIPT = """
const rows = [...document.querySelectorAll("article")]
  .map(card => [...card.querySelectorAll(".frames a")]);
const MOVES = {ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0]};

// Next [filter, image] for an arrow key; stays put at the edges.
function nextPosition(key, [row, col]) {
  const [dRow, dCol] = MOVES[key];
  if (dRow) {
    const target = row + dRow;
    return target >= 0 && target < rows.length && col < rows[target].length
      ? [target, col] : [row, col];
  }
  const flat = rows.flat();
  const at = flat.indexOf(rows[row][col]) + dCol;
  if (at < 0 || at >= flat.length) return [row, col];
  const link = flat[at];
  const target = rows.findIndex(r => r.includes(link));
  return [target, rows[target].indexOf(link)];
}

document.addEventListener("keydown", event => {
  if (!(event.key in MOVES) || event.ctrlKey || event.metaKey || event.altKey
      || event.shiftKey) return;
  event.preventDefault();
  const row = rows.findIndex(r => r.some(a => a.hash === location.hash));
  const [r, c] = row < 0 ? [0, 0]
    : nextPosition(event.key, [row, rows[row].findIndex(a => a.hash === location.hash)]);
  const link = rows[r][c];
  if (link.hash !== location.hash) location.replace(link.hash);
  link.scrollIntoView({block: "nearest", behavior: "smooth"});
});
"""


def _active_rules(filters: Mapping[str, Grade], image_names: Sequence[str]) -> str:
    """Highlight the thumbnail whose figure is the current `:target`."""
    ids = [_figure_id(name, index) for name in filters for index in range(1, len(image_names) + 1)]
    return "\n".join(
        f'body:has(#{i}:target) .frames a[href="#{i}"] {{ border-color: #fff; }}'
        for i in ids)


def _figure_id(name: str, index: int) -> str:
    return f"v-{name}-{index}"


def render(filters: Mapping[str, Grade], image_names: Sequence[str]) -> str:
    """Full HTML document: a list of numbered cards plus a `:target` viewer."""
    cards = "\n".join(_card(number, name, grade.description, image_names)
                      for number, (name, grade) in enumerate(filters.items(), 1))
    figures = "\n".join(_figure(number, name, image_names)
                        for number, name in enumerate(filters, 1))
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vistas previas de filtros · enhance</title>
<style>{STYLE}{_active_rules(filters, image_names)}</style>
</head>
<body>
<header>
  <h1>Vistas previas de filtros</h1>
  <p>Compara los {len(filters)} filtros y escribe su <kbd>número</kbd> o nombre
  en la terminal. <kbd>Enter</kbd> sin nada elige <strong>normal</strong>.
  Haz clic en una imagen para verla en grande a la derecha.</p>
</header>
<div class="layout">
<main class="list">
{cards}
</main>
<aside class="viewer">
<div class="empty"><p>Haz clic en una imagen<br>para verla aquí en grande.</p></div>
{figures}
<p class="hint"><kbd>←</kbd> <kbd>→</kbd> imagen · <kbd>↑</kbd> <kbd>↓</kbd> filtro</p>
</aside>
</div>
<footer>Generado por enhance · las imágenes se crean sobre el video original,
sin la mejora con IA</footer>
<script>{SCRIPT}</script>
</body>
</html>
"""


def _card(number: int, name: str, description: str, image_names: Sequence[str]) -> str:
    folder = escape(name, quote=True)
    frames = "\n".join(
        f'      <a href="#{escape(_figure_id(name, index), quote=True)}" '
        f'data-filter="{folder}" data-index="{index}">'
        f'<img src="{folder}/{escape(image, quote=True)}" '
        f'alt="{folder} · cuadro {index}"></a>'
        for index, image in enumerate(image_names, 1))
    return f"""  <article id="{folder}">
    <div class="title"><span class="num">{number}</span><h2>{escape(name)}</h2></div>
    <p class="desc">{escape(description)}</p>
    <div class="frames">
{frames}
    </div>
  </article>"""


def _figure(number: int, name: str, image_names: Sequence[str]) -> str:
    folder = escape(name, quote=True)
    return "\n".join(
        f'<figure id="{escape(_figure_id(name, index), quote=True)}">'
        f'<figcaption>{number} · {escape(name)} <span>· cuadro {index}</span></figcaption>'
        f'<img src="{folder}/{escape(image, quote=True)}" alt="{folder} · cuadro {index}">'
        f'</figure>'
        for index, image in enumerate(image_names, 1))


def write_index(folder: Path, filters: Mapping[str, Grade], image_names: Sequence[str]) -> Path:
    """Write `index.html` into the previews folder and return its path."""
    path = folder / INDEX_NAME
    path.write_text(render(filters, image_names), encoding="utf-8")
    return path

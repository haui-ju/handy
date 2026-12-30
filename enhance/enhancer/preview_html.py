"""Static HTML page that shows every filter preview side by side (no JavaScript)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path

from enhancer.grading import Grade

INDEX_NAME = "index.html"

STYLE = """
:root {
  --bg: #0a1730; --card: #12254a; --card-hover: #183160; --line: #24406f;
  --text: #e8eef9; --muted: #9fb2d4; --accent: #5cc8ff;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
header { padding: 32px 24px 8px; max-width: 1600px; margin: 0 auto; }
h1 { margin: 0 0 6px; font-size: 26px; font-weight: 650; letter-spacing: .2px; }
header p { margin: 0; color: var(--muted); }
header kbd {
  background: var(--card); border: 1px solid var(--line); border-radius: 6px;
  padding: 1px 7px; color: var(--accent); font: 600 13px ui-monospace, monospace;
}
main {
  display: grid; gap: 20px; padding: 24px; max-width: 1600px; margin: 0 auto;
  grid-template-columns: repeat(auto-fill, minmax(440px, 1fr));
}
article {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 16px; transition: background .15s, transform .15s;
}
article:hover { background: var(--card-hover); transform: translateY(-2px); }
.title { display: flex; align-items: baseline; gap: 10px; margin-bottom: 4px; }
.num {
  flex: none; min-width: 30px; height: 30px; display: grid; place-items: center;
  border-radius: 8px; background: var(--accent); color: var(--bg); font-weight: 700;
}
h2 { margin: 0; font-size: 18px; font-weight: 600; }
.desc { margin: 0 0 12px; color: var(--muted); font-size: 14px; min-height: 2.6em; }
.frames { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; align-items: start; }
.frames a { display: block; border-radius: 8px; overflow: hidden; background: #000; }
.frames img { display: block; width: 100%; height: auto; transition: opacity .15s; }
.frames a:hover img { opacity: .85; }
footer { text-align: center; color: var(--muted); padding: 8px 24px 32px; font-size: 13px; }
"""


def render(filters: Mapping[str, Grade], image_names: Sequence[str]) -> str:
    """Full HTML document: one numbered card per filter, in the terminal's order."""
    cards = "\n".join(_card(number, name, grade.description, image_names)
                      for number, (name, grade) in enumerate(filters.items(), 1))
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vistas previas de filtros · enhance</title>
<style>{STYLE}</style>
</head>
<body>
<header>
  <h1>Vistas previas de filtros</h1>
  <p>Compara los {len(filters)} filtros y escribe su <kbd>número</kbd> o nombre
  en la terminal. <kbd>Enter</kbd> sin nada elige <strong>normal</strong>.
  Haz clic en una imagen para verla en grande.</p>
</header>
<main>
{cards}
</main>
<footer>Generado por enhance · las imágenes se crean sobre el video original,
sin la mejora con IA</footer>
</body>
</html>
"""


def _card(number: int, name: str, description: str, image_names: Sequence[str]) -> str:
    folder = escape(name, quote=True)
    frames = "\n".join(
        f'      <a href="{folder}/{escape(image, quote=True)}" target="_blank">'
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


def write_index(folder: Path, filters: Mapping[str, Grade], image_names: Sequence[str]) -> Path:
    """Write `index.html` into the previews folder and return its path."""
    path = folder / INDEX_NAME
    path.write_text(render(filters, image_names), encoding="utf-8")
    return path

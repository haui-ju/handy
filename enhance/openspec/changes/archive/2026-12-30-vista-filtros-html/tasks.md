# Tasks

## 1. Página HTML

- [x] 1.1 Crear `enhancer/preview_html.py` con `render(filters, image_names) -> str`, pura y con los textos escapados (fondo azul marino, una cuadrícula adaptable de tarjetas numeradas, 3 imágenes por tarjeta enlazadas a su tamaño completo y nada de JavaScript), y `write_index(folder, filters) -> Path`. Verifica: `tests/test_preview_html.py` (14 tarjetas numeradas en orden, rutas `nombre/1.jpg`, escapado de `<&`, sin `<script>`).
- [x] 1.2 Llamar a `write_index` desde `preview.generate` y mostrar en la terminal la ruta `file://` de la página. Verifica: `tests/test_preview.py` comprueba que existe `index.html` junto a las carpetas, y una generación real sobre el video de muestra produce la página, que reviso con una captura.
- [x] 1.3 Documentar la página en la sección `--filtro` del README. Verifica: `uv run pytest -q` y `uv run ruff check .` sin fallos.

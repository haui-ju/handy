# Tasks

## 1. Mosaico, checkboxes y visor

- [x] 1.1 Rehacer `enhancer/preview_html.py` con estos elementos:
  - header fijo y compacto tipo Next.js: título, ayuda breve y 3 checkboxes estilizados ("Cuadro 1", "Cuadro 2", "Cuadro 3"), con solo el 1 marcado por defecto y el último marcado imposible de desmarcar;
  - mosaico de celdas, con grid de `minmax(~200px, 1fr)` para unas 7 por fila a 1600 px, nombre del filtro superpuesto (y "· K" si hay más de un cuadro visible) y hover sutil;
  - visor como columna derecha que aparece al hacer clic, con su header ("N · filtro · cuadro K"), un botón ✕ y Esc para cerrar, y el mosaico pasando a la columna izquierda;
  - flechas sobre las celdas visibles según el spec.

  Tema negro tipo Next.js (el actual). Sin JavaScript: los 3 cuadros visibles y enlaces a la imagen. Verifica: tests de estructura en `tests/test_preview_html.py` (celdas con `data-filter` y `data-index`, 3 checkboxes con solo el primero marcado, botón de cerrar, script único sin `src`, escapado).
- [x] 1.2 Probar en un navegador real con Playwright, sirviendo `/tmp/claude-1000/enh-html/filtros/` con un servidor local tras regenerar la página con `write_index`. Probar todos los escenarios: vista inicial con 14, marcar el 3 para tener 28, no poder desmarcar el último, abrir y cerrar con ✕ y con Esc, → y ↓ con los cuadros 1 y 3. Capturas del mosaico inicial, con los cuadros 1 y 3, y con el visor abierto, revisadas a ojo y pulidas. Verifica: la evidencia por escenario en el informe.
- [x] 1.3 Actualizar la frase del README. Integración: `uv run pytest -q` y `uv run ruff check .`.

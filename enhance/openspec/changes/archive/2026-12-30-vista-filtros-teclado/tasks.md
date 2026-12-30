# Tasks

## 1. Teclado

- [x] 1.1 Agregar a `enhancer/preview_html.py` un `<script>` pequeño incluido en la página, que no rompe la página sin JavaScript. Debe hacer lo siguiente:
  - deducir del DOM la cuadrícula de filtros × imágenes (por ejemplo con `data-filter` y `data-index`);
  - manejar ←/→ en orden de lectura y ↑/↓ conservando la columna, quedándose quieto en los extremos y abriendo la primera imagen si no hay selección;
  - actualizar el hash con `history.replaceState` y forzar el `:target` (o aplicar una clase equivalente);
  - hacer `scrollIntoView({block: "nearest", behavior: "smooth"})` de la miniatura activa;
  - llamar a `preventDefault` solo para las flechas.

  Mostrar en el visor la ayuda "← → imagen · ↑ ↓ filtro" con estilo `kbd`. Mantener el resaltado de la miniatura activa también cuando la selección viene del teclado. Verifica: `tests/test_preview_html.py` (hay un único `<script>` sin `src`, los atributos de datos están completos y ordenados, y aparece la ayuda); el test de "sin JavaScript" se reemplaza por "sin recursos externos".
- [x] 1.2 Verificar el comportamiento en un navegador real. Opción 1: las herramientas de Playwright, si están disponibles (abrir `file:///tmp/claude-1000/enh-html/filtros/index.html`, presionar las secuencias de los escenarios y comprobar el hash o la figura visible tras cada tecla, con una captura final). Opción 2: un test en node que ejecute la función de navegación extraída del script. Verifica: los 6 escenarios del spec pasan, con la evidencia en el informe.
- [x] 1.3 Actualizar la frase del README sobre `filtros/index.html` con las teclas. Integración: `uv run pytest -q` y `uv run ruff check .` sin fallos.

## 1. Servidor

- [x] 1.1 `render.py`: `Workspace.thumb(grade, size)` que reduce el cuadro actual una vez por cuadro y lo pasa por `build_graph` (sin Vulkan), con caché por (cuadro, valores, tamaño). Verificación: pytest que genera un JPEG pequeño y que la segunda llamada sale de la caché.
- [x] 1.2 `server.py`: `POST /api/thumbs` (`values`, `variants[{id,set}]`, `size`) con límites de tamaño y de variantes, errores 400 y 422. Verificación: pytest por HTTP (varias variantes distintas, caché, variante inválida, `set` con ruta desconocida).

## 2. Editor gráfico

- [x] 2.1 Gráfico SVG con cuadrícula, diagonal, pestañas Maestra/R/G/B, canales tenues y curva pchip. Verificación: Playwright, captura y forma de la S sin sobreoscilación.
- [x] 2.2 Interacción: clic agrega, arrastre mueve (extremos solo en vertical), doble clic quita, flechas y Supr, "Restablecer" por canal. Verificación: Playwright en cada canal.
- [x] 2.3 Texto `x/y` pequeño, sincronizado en ambos sentidos, con validación; vista previa con debounce al arrastrar. Verificación: Playwright (texto y render cambian) y pytest del viaje de valores de la curva.
- [x] 2.4 Histograma tenue del cuadro original en el navegador. Verificación: Playwright, cambia al mover el cursor.

## 3. Ejemplos con miniaturas

- [x] 3.1 Miniaturas de los ejemplos desde `/api/thumbs`, regeneradas al cambiar de cuadro, con un clic para aplicar. Verificación: Playwright.

## 4. Cierre

- [x] 4.1 Documentar el editor de curvas y el contrato de `/api/thumbs` en `tools/html/README.md` y el README. Verificación: lectura.
- [x] 4.2 Probar guardar un filtro de prueba `prueba-curvas` y revisar el campo de curva del YAML; borrar el archivo. Verificación: Playwright y `cat`.
- [x] 4.3 `uv run pytest -q tests/test_editor_server.py tests/test_editor_clip.py tests/test_editor_thumbs.py`, `uv run ruff check enhancer/editor tests` y `openspec validate editor-curvas-graficas --strict` en verde.

## 1. Servidor

- [x] 1.1 `render.py`: `clip_window(t, duración)` con la regla de los 5 s (inicio = max(0, duración - 5)). Verificación: pytest de los casos 10/11 s, 38/40.2 s, video de 3 s y cursor negativo.
- [x] 1.2 `render.py`: `Workspace.clip(grade, t, cancel)` con ffmpeg y `build_graph`, 540 px, sin audio, y caché por (archivo, inicio, valores). Verificación: pytest que genera un mp4 válido y que la segunda llamada no ejecuta ffmpeg.
- [x] 1.3 `server.py`: `POST /api/clip` (`start`, `values`, `original`), cabeceras `X-Clip-Start` y `X-Clip-Duration`, cancelación del clip anterior, error 400 en fotos. Verificación: pytest del endpoint por HTTP.
- [x] 1.4 `FrameInfo` incluye `fps` para el paso por cuadros. Verificación: pytest de `/api/state`.

## 2. Zoom

- [x] 2.1 Estructura del marco con capas con zoom y divisor fijo; botones +, −, "Ajustar" y porcentaje. Verificación: Playwright, el divisor queda alineado con zoom 400%.
- [x] 2.2 Ctrl+rueda, teclas `+ - 0`, niveles 100%-800%, arrastre con cursor de mano. Verificación: Playwright.

## 3. Reproducción

- [x] 3.1 Botones ⏮ ▶/⏸ ⏭ en la barra de cuadro, ocultos en fotos, y "preparando…". Verificación: Playwright.
- [x] 3.2 Dos `<video>` sincronizados bajo el divisor y el zoom; cursor sigue la reproducción; ventana corrida cerca del final. Verificación: Playwright a 10 s (10→15) y a 38 s de 40.2 s (35.2→40.2 y el cursor salta).
- [x] 3.3 Clip desactualizado al cambiar un control y regeneración solo con ▶; Espacio y ←/→. Verificación: Playwright.

## 4. Cierre

- [x] 4.1 Documentar en `tools/html/README.md` y en el README. Verificación: lectura.
- [x] 4.2 `uv run pytest -q tests/test_editor_server.py`, `uv run ruff check enhancer/editor tests` y `openspec validate editor-reproduccion-zoom --strict` en verde.

# Proposal

## Why

El editor muestra un solo cuadro fijo del video: no se puede ver cómo se mueve el filtro (parpadeos, ruido, grano, cambios de luz) ni mirar un detalle de cerca para juzgar nitidez o ruido. Hoy hay que adivinar con un cuadro y reprocesar el video entero para comprobar.

## What Changes

- Zoom en la vista previa (solo en el cliente): botones +, − y "Ajustar", Ctrl+rueda, teclas `+`, `-` y `0`, niveles de 100% a 800%, arrastrar para mover la imagen cuando hay zoom. El divisor antes/después y los dos lados siguen alineados, tanto en pausa como reproduciendo.
- Reproducción de un clip filtrado de 5 segundos: botón ▶/⏸ (Espacio). El servidor genera el clip con el mismo motor que la salida final (`grading.build_graph` vía ffmpeg), reducido a unos 540 px de alto y sin audio.
  - La ventana siempre son 5 s desde el cursor; si no quedan 5 s, se corre hacia atrás para terminar en el final del video (`inicio = max(0, duración - 5)`) y el cursor salta al nuevo inicio.
  - El original y el filtrado se reproducen sincronizados bajo el mismo divisor y el mismo zoom.
  - Mientras se genera se muestra "preparando…" en la barra de cuadro.
  - Cambiar cualquier control deja el clip desactualizado; se regenera al volver a pulsar ▶, no con cada movimiento de un slider.
- Pasar de a un cuadro con ⏮/⏭ (también ←/→ con la vista previa enfocada).
- Nuevo endpoint `POST /api/clip`, con caché por (archivo, inicio, valores) que cancela el clip anterior en curso.
- En fotos no se muestran los controles de reproducción.

Fuera de alcance: audio en la vista previa, clips más largos o con duración configurable, exportar el clip, cambios en el CLI, runner u otros módulos fuera del editor.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `editor-de-filtros`: zoom, reproducción del clip y paso por cuadros.

## Impact

- Código: `tools/html/{index.html,styles.css,app.js}`, `enhancer/editor/{server.py,render.py}`, tests del editor y la documentación del editor (`tools/html/README.md`, README).
- Depende de `grading.build_graph` (sin cambios). Puede correr en paralelo con los demás changes: no toca runner, ui, runlog, state, frames, upscale ni cli.

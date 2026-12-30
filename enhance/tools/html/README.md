# Editor de filtros

Interfaz del editor visual de filtros. Necesita el servidor local: **no funciona abriendo `index.html`
directamente** en el navegador.

## Cómo levantarlo

```bash
cd /home/fer/Docs/@fer/handy/enhance
uv run enhance.py editor /home/fer/Downloads/video_2026-12-29_21-19-00.mp4
```

En general: `uv run enhance.py editor <imagen-o-video>`, o `uv run enhance.py editor` sin ruta para
arrastrar el archivo al navegador.

- El navegador se abre solo; si no, abre la URL `http://127.0.0.1:<puerto>/` que imprime la terminal.
- Deja la terminal abierta mientras lo usas; Ctrl+C lo cierra.
- Cada arranque usa un puerto nuevo, así que las pestañas viejas muestran "Failed to fetch": ciérralas
  y usa la nueva.

## Archivos

- `index.html`: estructura de la página.
- `styles.css`: estilos (tema oscuro).
- `app.js`: lógica del editor (controles, filtros, guardado).

## Zoom y reproducción

- Zoom 100%-800% (solo cliente): botones +, −, Ajustar; Ctrl+rueda; teclas `+`, `-`, `0`; arrastrar
  para mover cuando hay zoom. Se aplica a una capa compartida, así el divisor queda alineado.
- ▶ / Espacio: clip filtrado de 5 s desde el cursor (`POST /api/clip`, mismo motor que la salida final,
  ~540 px, sin audio, en caché por archivo, inicio y valores). Cerca del final la ventana se corre atrás
  y el cursor salta al nuevo inicio. Cambiar un control lo deja desactualizado; se regenera con ▶.
- ⏮ / ⏭ o ← / → (con la vista previa enfocada): un cuadro. En fotos no hay controles de reproducción.

La vista previa la renderiza el servidor (`enhancer/editor/server.py`) con el mismo motor ffmpeg que
procesa los videos, así que lo que ves es lo que obtienes. Los filtros guardados van a
`enhance/filtros/<nombre>.yaml`.

Más detalle: [Editor de filtros en el README](../../README.md#editor-de-filtros) y
[formato de los filtros](../../filtros/README.md).

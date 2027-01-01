# Editor de filtros

Interfaz del editor visual de filtros. Necesita el servidor local: **no funciona abriendo `index.html`
directamente** en el navegador.

## Cómo levantarlo

```bash
cd /home/fer/Docs/@fer/handy/enhance/video && uv run enhance.py editor
```

También tiene comando propio: `uv run enhance-editor [imagen-o-video]`.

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

## Curvas

La sección "Curva" es un gráfico SVG (`curveView` en `app.js`): pestañas Maestra/R/G/B, clic agrega un
punto, arrastrar mueve (extremos x=0 y x=1 solo en vertical), doble clic o Supr quita, flechas
mueven (Shift = paso grande), "Restablecer" por canal. La curva se dibuja con pchip (Fritsch-Carlson,
como `interp=pchip` de ffmpeg) y el histograma sale del `<img>` del original en un canvas. El texto
`x/y x/y` (0 a 1, x creciente) queda debajo, editable y sincronizado; el valor guardado en el YAML es
ese mismo texto.

## Miniaturas: `POST /api/thumbs` (reutilizable)

Genérico para cualquier selector visual (curvas, filtros, LUTs, opciones): variantes de los valores
actuales renderizadas sobre el cuadro cargado, con el mismo motor que la vista previa (ruta CPU).

```jsonc
// petición
{ "values": { /* valores base del editor */ },
  "variants": [ { "id": "a", "set": { "curva.maestra": "0/0 0.25/0.18 0.75/0.82 1/1" } } ],
  "size": 140 }          // alto en px, se limita a 48-320; opcional
// respuesta 200
{ "size": 140, "thumbs": { "a": "data:image/jpeg;base64,..." } }
```

- `set` aplica rutas `seccion.campo` sobre `values` (sin `set`, la variante es el base). Hasta 48
  variantes por petición; se renderizan en paralelo (4 a la vez).
- Caché en memoria por (cuadro, valores, tamaño): al cambiar de cuadro las claves cambian solas.
- Errores: 400 sin cuadro cargado, sin variantes o con tamaño no numérico; 422 con valor inválido
  (mensaje en español).
- Cada variante puede traer `values`: reemplaza a los valores base antes de aplicar `set` (así la miniatura
  de un filtro usa todos sus valores). `values` que no es un objeto responde 422.
- Cliente: `fetchThumbs(sets, size, base = state.values)` en `app.js` devuelve `{ id: dataURI }`.

## Selectores visuales

- Filtros (barra superior) y LUTs (sección LUT): popover con cuadrícula de miniaturas del cuadro actual
  (`createGridPicker`), buscador, flechas (también arriba/abajo entre filas), Enter elige, Esc cierra.
  Filtros agrupados por familia; LUTs por marca ("Kodak (color)", "Ilford (B/N)"), con "Sin LUT" primero.
  La miniatura de un LUT usa los valores actuales con ese LUT a la intensidad actual (100% si es 0).
- `quitar_bloques` y calidad del ruido: miniaturas lado a lado (`choiceRow`); al pasar el cursor o enfocar
  aparece una ampliación del centro con todas las opciones. Con ruido en 0 la miniatura de calidad usa 50
  para que se note la diferencia.
- Carga perezosa (`createThumbLoader`): IntersectionObserver, solo celdas visibles, lotes de 48 como máximo,
  caché en el cliente por cuadro, alto y valores resueltos; se refresca al cambiar de cuadro o de valores.
- `familia` sigue siendo un combobox de texto.

La vista previa la renderiza el servidor (`enhance_shared/editor/server.py`) con el mismo motor ffmpeg que
procesa los videos, así que lo que ves es lo que obtienes. Los filtros guardados van a
`enhance/shared/filtros/<nombre>.yaml`.

Más detalle: [Editor de filtros en el README](../../README.md#editor-de-filtros) y
[formato de los filtros](../../filtros/README.md).

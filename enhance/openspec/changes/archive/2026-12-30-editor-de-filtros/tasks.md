# Tasks

## 1. Metadatos y escritura de YAML

- [x] 1.1 Agregar a la tabla de campos de `enhancer/grading/schema.py` los metadatos `label`, `help` y `unit` por campo (los textos actuales de los comentarios de los YAML), sin cambiar la validación. Exponer `schema_description() -> dict`, serializable a JSON, con secciones, campos, tipos, rangos, opciones, neutros y textos. Verifica: test de que todos los campos tienen metadatos y de que `load_filters` sigue igual.
- [x] 1.2 Crear `enhancer/grading/yaml_writer.py` con `dump(grade) -> str`: el YAML completo con el encabezado, las 8 secciones numeradas y un comentario de rango y efecto en cada campo, generado desde los metadatos. Verifica: test de ida y vuelta (`load` de `dump(grade)` da el mismo `Grade`, con la misma huella) para los 14 filtros incluidos.

## 2. Servidor

- [x] 2.1 Crear `enhancer/editor/server.py` (biblioteca estándar, `ThreadingHTTPServer`, solo 127.0.0.1, puerto libre) con estos endpoints:
  - estáticos de `enhance/tools/html/`;
  - `GET /api/schema`;
  - `GET /api/filters`: nombres, descripciones y valores;
  - `POST /api/source`: subir una imagen o un video, o usar la ruta pasada al CLI, con `?t=` para el cuadro de un video;
  - `POST /api/render`: valores → JPG renderizado con `build_graph(for_still(grade))` sobre la fuente reducida a unos 1080 px de alto, cancelando renders viejos;
  - `POST /api/save`: validación, nombre seguro (sin `/`, `..` ni nombres reservados) y confirmación de sobrescritura.

  Más el subcomando `editor` en `cli.py`, que abre el navegador con `webbrowser`. Verifica: `tests/test_editor_server.py` levanta el servidor en un hilo y prueba cada endpoint (render devuelve JPG; save rechaza `../x`; save sin confirmación no sobrescribe).

## 3. Interfaz

- [x] 3.1 Crear `enhance/tools/html/index.html`, `styles.css` y `app.js` con el tema oscuro tipo Next.js (fondo `#000`, superficies `#0a0a0a`, bordes `#262626`, texto `#ededed`, secundario `#a1a1a1` y acento blanco). Elementos:
  - barra superior con el combobox de filtros y los botones Nuevo, Duplicar, Guardar, Guardar como y Deshacer cambios;
  - zona de carga con arrastrar y soltar;
  - control de cuadro para video;
  - vista previa con divisor antes/después;
  - panel lateral con acordeón de las 8 secciones, sliders con número editable, combobox, interruptores, pestañas de color y tono con saturación;
  - ayudas al pasar el cursor;
  - doble clic para volver a neutro;
  - panel con el YAML resultante;
  - avisos de guardado y error.

  Peticiones de render agrupadas (unos 150 ms) y con cancelación. Controles accesibles por teclado. Verifica: con Playwright (servidor local), cargar el video de muestra, mover `sombras`, `temperatura` y un color de la mezcla, comparar con el divisor, duplicar `invierno` como `prueba-editor`, guardar y comprobar el YAML; capturas en `/tmp/claude-1000/enh-editor/` revisadas a ojo y pulidas hasta que se vean profesionales. Borrar `prueba-editor.yaml` al final.

## 4. Documentación e integración

- [x] 4.1 Sección "Editor de filtros" en el README y mención en `filtros/README.md`. Integración: `uv run pytest -q` y `uv run ruff check .` sin fallos.

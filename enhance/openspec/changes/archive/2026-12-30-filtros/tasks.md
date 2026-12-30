# Tasks

## 1. Esquema YAML

- [x] 1.1 Agregar `pyyaml` y `numpy` con `uv add pyyaml numpy`. Verifica: `uv lock --check` y `uv run python -c "import yaml, numpy"`.
- [x] 1.2 Crear `enhancer/grading/schema.py`: dataclasses por sección, la tabla declarativa de campos (tipo y rango), `load_filters(dir)` con errores por archivo (campo desconocido con sugerencia, rango, tipo, YAML con número de línea, LUT inexistente) y `fingerprint` sobre el `Grade` normalizado. Verifica: `tests/test_grading_schema.py` (filtro válido; `sombra` sugiere `sombras`; `contraste: 150`; YAML roto con línea; un archivo roto no afecta a los demás; cambiar solo comentarios no cambia la huella).

## 2. Traducción a ffmpeg

- [x] 2.1 Crear `enhancer/grading/mapping.py` con una función pura por sección y las fórmulas de `docs/investigacion-filtros.md`, con todos los factores como constantes. Verifica: `tests/test_grading_mapping.py` con valores conocidos por control (por ejemplo `sombras: 40` mueve el punto 0.25 hacia arriba; `morado` genera `colors=b+m`; la gradación con tono 0 sube el rojo; `enfoque.cantidad: 150` da `cas=strength=1`; la claridad usa unsharp 13x13; `calidad: alta` genera nlmeans_vulkan entre hwupload y hwdownload, o nlmeans en CPU si no hay Vulkan).
- [x] 2.2 Crear `enhancer/grading/graph.py` con `build_graph(grade, measured)` en el orden del design, el envoltorio de 10 bits y la cadena vacía si no hay nada que aplicar. Verifica: test del orden y un test que ejecuta ffmpeg con el grafo de cada filtro incluido sobre una imagen sintética sin errores.
- [x] 2.3 Crear `enhancer/grading/analysis.py`: medir 5 cuadros reducidos (RGB crudo con `ctx.run`, numpy), ganancias de balance con tope ±10 % ignorando los extremos, y percentiles 1/99. Verifica: `tests/test_grading_analysis.py` con un video sintético teñido de verde (ganancias que reducen el verde, dentro del tope) y uno neutro (ganancias ≈ 1).

## 3. Filtros incluidos

- [x] 3.1 Crear `enhance/filtros/` con los 14 YAML (valores del catálogo de la segunda investigación, todas las secciones comentadas con rango y efecto) y `filtros/README.md` (cada control, su rango, su efecto, cuáles son aproximados, la regla de piel, cómo usar los LUTs de `--luts` y enlaces a otros packs con su licencia). Verifica: `load_filters` carga los 14 sin errores, y un test comprueba la regla de piel en todos los filtros incluidos.
- [x] 3.2 Calibración visual: generar cartas de prueba en `/tmp/claude-1000/enh-carta/` (cada control de `basico` en −100, −50, 0, 50 y 100, y cada uno de los 14 filtros) sobre 3 cuadros del video de muestra; revisarlas y ajustar los factores de `mapping.py` para que ±50 sea un cambio claro pero natural y ±100 fuerte sin romper la imagen. Confirmar el signo de la temperatura. Verifica: un test que mide el promedio azul/rojo con `temperatura` −30 y +30, y las cartas finales guardadas con sus rutas en el informe.

## 4. Etapa y opciones

- [x] 4.1 Agregar `filter_name` y `filter_grade` a `Options`, con la huella solo si el filtro no es `normal`. Verifica: tests (normal = sin filtro; editar un valor cambia la huella; editar solo comentarios no).
- [x] 4.2 Crear `enhancer/stages/filter.py` (`FilterStage`) y registrarla en `build_chain` entre clean/upscale e interpolate. Verifica: `tests/test_filter_stage.py` (en video se mantienen resolución, fps, duración y audio; `invierno` sube la luminancia media y baja la relación rojo/azul; `realce` sube la energía de bordes; una foto sale en PNG; `normal` se salta) y tests del orden de la cadena.
- [x] 4.3 Agregar a `install.sh` la opción `--luts` (descarga del pack de RawTherapee, SHA-256 fijado tras descargarlo de verdad, extracción a `vendor/luts/rawtherapee/`, `ATRIBUCION.md` e idempotencia) y a `doctor` la fila de LUTs como informativa. Verifica: `tests/test_install_sh.py` (la ayuda menciona `--luts`; sin `--luts` no se descarga nada), una ejecución real de `./install.sh --luts` y un filtro de prueba con un HaldCLUT del pack.
- [x] 4.4 Probar fotos en modo clean con filtro. Verifica: test del runner con una carpeta mixta en modo clean con `--filtro cine`.

## 5. Vistas previas y CLI

- [x] 5.1 Crear `enhancer/preview.py` (elegir cuadros, extraerlos una vez, aplicar cada filtro y escribir `filtros/<nombre>/{1,2,3}.jpg`, reemplazando lo anterior). Verifica: `tests/test_preview.py` (entrada de un archivo: 14 carpetas con 3 JPG junto al video; entrada de una carpeta: `<output>/filtros/` y la entrada sin cambios).
- [x] 5.2 Implementar la elección interactiva (lista numerada, número o nombre, Enter = normal, repetir si la respuesta es inválida). Verifica: tests con entrada simulada.
- [x] 5.3 Agregar `--filtro [NOMBRE]` al CLI (validación con código 2 y lista, ayuda con los filtros, error sin TTY, elección antes de la pantalla en vivo). Verifica: `tests/test_cli.py`.

## 6. Prueba real y documentación

- [x] 6.1 Prueba real: con un recorte de 10 s del video de muestra, `--filtro` con entrada simulada `invierno` en modo clean light y con `--log`; revisar las 42 vistas previas y el resultado, y anotar el tiempo de la etapa filtro según el log. Verifica: `filtros/` correcto, resultado con fps, duración y audio intactos, y el tiempo anotado en el README.
- [x] 6.2 Documentar en `README.md` la opción `--filtro`, el flujo de vistas previas, cómo crear o ajustar un filtro (enlazando `filtros/README.md`) y el costo de tiempo. Verifica: los comandos documentados corren tal cual.
- [x] 6.3 Integración: `uv run ruff check .` y `uv run pytest -q` sin fallos. Verifica: ambos salen con 0.

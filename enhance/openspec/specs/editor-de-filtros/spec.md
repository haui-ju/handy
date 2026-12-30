# editor-de-filtros Specification

## Purpose

Crear y ajustar filtros de forma visual, viendo el resultado exacto mientras se mueven los controles, y guardarlos como YAML comentado.

## Requirements

### Requirement: Abrir el editor
`uv run enhance.py editor [ruta]` SHALL levantar un servidor local escuchando solo en 127.0.0.1, en un puerto libre, y abrir el navegador en el editor. Si se pasa una imagen o un video, MUST quedar cargado. Ctrl+C MUST cerrar el servidor.

#### Scenario: Con un video
- **WHEN** el usuario ejecuta `uv run enhance.py editor /home/fer/Downloads/video.mp4`
- **THEN** se abre el navegador con el editor y un cuadro del video cargado, y la terminal muestra la URL

#### Scenario: Sin ruta
- **WHEN** el usuario ejecuta `uv run enhance.py editor`
- **THEN** el editor se abre vacío y permite arrastrar o elegir una imagen o un video

### Requirement: Vista previa exacta
Cada cambio de un control SHALL actualizar la vista previa con una imagen renderizada por el mismo motor que procesa los videos (los mismos grafos de ffmpeg), sobre una versión reducida de la imagen. Los cambios rápidos MUST agruparse para no saturar el servidor. La vista previa MUST permitir comparar antes y después con un divisor deslizable.

#### Scenario: Mover un slider
- **WHEN** el usuario mueve `sombras` a +40
- **THEN** en menos de un segundo la vista previa muestra las sombras abiertas, igual que en un video procesado con ese valor

#### Scenario: Comparar
- **WHEN** el usuario arrastra el divisor
- **THEN** a un lado se ve el original y al otro el resultado

### Requirement: Controles de todas las secciones
El editor SHALL ofrecer todos los campos del esquema de filtros, agrupados por sección: sliders con un valor numérico editable para los números, combobox para las opciones (incluidos los LUTs instalados), interruptores para los booleanos, y mezcla de colores por color. Cada control MUST mostrar su rango y su ayuda, con los mismos textos que los comentarios del YAML.

#### Scenario: Ayuda del control
- **WHEN** el usuario pasa el cursor sobre `claridad`
- **THEN** ve su rango (-100 a 100) y qué hace

#### Scenario: Volver a cero
- **WHEN** el usuario hace doble clic en un slider
- **THEN** el control vuelve a su valor neutro

### Requirement: Editar, duplicar y crear filtros
El editor SHALL permitir elegir un filtro existente para editarlo, duplicarlo con otro nombre (fork) o crear uno nuevo desde cero (todos los controles neutros). Guardar MUST validar con el mismo esquema que el procesamiento, escribir `enhance/filtros/<nombre>.yaml` con los comentarios de rango y efecto de cada campo, y pedir confirmación antes de sobrescribir. Un nombre inválido MUST rechazarse con un mensaje claro.

#### Scenario: Fork
- **WHEN** el usuario elige `invierno`, pulsa Duplicar, lo llama `invierno-suave`, baja la temperatura y guarda
- **THEN** existe `enhance/filtros/invierno-suave.yaml` comentado, `invierno.yaml` no cambió, y `--filtro invierno-suave` funciona

#### Scenario: Nuevo desde cero
- **WHEN** el usuario pulsa Nuevo, ajusta controles y guarda como `mio`
- **THEN** existe `enhance/filtros/mio.yaml` válido, con todas las secciones comentadas

#### Scenario: Nombre inválido
- **WHEN** el usuario intenta guardar con el nombre `../otro` o vacío
- **THEN** se rechaza con un mensaje y no se escribe nada

### Requirement: Interfaz profesional
La interfaz SHALL usar un tema oscuro tipo Next.js (fondo negro, bordes finos, tipografía de sistema, estados hover y foco visibles) y ser usable solo con el teclado en los controles, sin recursos externos.

#### Scenario: Primer uso
- **WHEN** el usuario abre el editor por primera vez
- **THEN** entiende sin ayuda dónde cargar la imagen, elegir un filtro, mover los controles y guardar

### Requirement: Zoom de la vista previa
La vista previa SHALL permitir acercar y alejar la imagen entre 100% y 800% con los botones +, − y "Ajustar", con Ctrl+rueda y con las teclas `+`, `-` y `0`. Con zoom mayor a 100%, arrastrar MUST mover la imagen (cursor de mano). El original, el resultado y el divisor MUST permanecer alineados, en pausa y reproduciendo. El zoom MUST ocurrir solo en el navegador, sin pedir nada al servidor.

#### Scenario: Acercar con botones
- **WHEN** el usuario pulsa + tres veces
- **THEN** el zoom sube por niveles hasta mostrar el porcentaje correspondiente y ambos lados muestran la misma zona ampliada

#### Scenario: Ctrl+rueda sobre un punto
- **WHEN** el usuario gira la rueda con Ctrl sobre un detalle
- **THEN** el zoom cambia manteniendo ese detalle bajo el cursor y no se pide ninguna imagen nueva al servidor

#### Scenario: Mover con zoom
- **WHEN** el zoom es mayor a 100% y el usuario arrastra la imagen
- **THEN** la imagen se desplaza sin salirse del marco y el divisor sigue en su posición

#### Scenario: Ajustar
- **WHEN** el usuario pulsa "Ajustar" o la tecla `0`
- **THEN** el zoom vuelve a 100% y la imagen se centra

### Requirement: Reproducción de un clip filtrado
Con un video cargado, ▶/⏸ (y Espacio) SHALL reproducir un clip de 5 segundos que el servidor genera con el mismo motor que la salida final (`grading.build_graph` con ffmpeg), a unos 540 px de alto y sin audio. El original y el filtrado MUST reproducirse sincronizados bajo el mismo divisor y zoom. En fotos los controles de reproducción MUST NOT mostrarse.

#### Scenario: Reproducir desde el cursor
- **WHEN** el cursor está en el segundo 10 de un video largo y el usuario pulsa ▶
- **THEN** se reproducen los segundos 10 a 15 y el cursor avanza con la reproducción

### Requirement: Ventana del clip
La ventana del clip MUST empezar en el cursor. Si el video no tiene 5 s desde ahí, MUST correrse hacia atrás para terminar en el final (`inicio = max(0, duración - 5)`) y el cursor MUST moverse al nuevo inicio.

#### Scenario: Cerca del final
- **WHEN** el video dura 11 s, el cursor está en 10 y el usuario pulsa ▶
- **THEN** se reproducen los segundos 6 a 11 y el cursor salta a 6

#### Scenario: Video corto
- **WHEN** el video dura 3 s y el usuario pulsa ▶
- **THEN** se reproduce de 0 a 3 s

#### Scenario: Preparando
- **WHEN** el clip se está generando
- **THEN** la barra de cuadro muestra "preparando…" hasta que empieza la reproducción

#### Scenario: Foto
- **WHEN** se carga una imagen
- **THEN** no aparecen ▶, ⏮ ni ⏭

### Requirement: Clip desactualizado
Cambiar cualquier control, el cursor o el archivo MUST marcar el clip como desactualizado y volver a la imagen fija. El clip MUST regenerarse solo al pulsar ▶ de nuevo, no con cada movimiento de un slider. El servidor MUST guardar en caché los clips por (archivo, inicio, valores) y cancelar la generación anterior cuando llega otra.

#### Scenario: Mover un slider
- **WHEN** el usuario mueve un slider después de reproducir
- **THEN** la vista vuelve a la imagen fija con el cambio y no se genera ningún clip hasta pulsar ▶

#### Scenario: Repetir sin cambios
- **WHEN** el usuario pulsa ▶ dos veces con el mismo cursor y los mismos valores
- **THEN** la segunda respuesta sale de la caché sin volver a ejecutar ffmpeg

### Requirement: Pasar por cuadros
⏮ y ⏭ (y las flechas ← y → con la vista previa enfocada) SHALL mover el cursor un cuadro atrás o adelante y actualizar el cuadro mostrado.

#### Scenario: Un cuadro adelante
- **WHEN** el usuario pulsa ⏭
- **THEN** el cursor avanza `1/fps` segundos y se muestra ese cuadro con el filtro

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

### Requirement: Editor gráfico de curvas
La sección "Curva" SHALL mostrar un gráfico cuadrado con cuadrícula y la diagonal neutra, con pestañas Maestra, R, G y B. La línea del canal activo MUST dibujarse en su color y los demás canales con curva MUST verse tenues. Cada canal SHALL tener un botón para restablecerlo. Todo MUST poder hacerse con teclado y tener etiquetas accesibles.

#### Scenario: Restablecer un canal
- **WHEN** el usuario pulsa "Restablecer" en la pestaña R
- **THEN** la curva del canal rojo queda vacía y las demás no cambian

#### Scenario: Canales tenues
- **WHEN** Maestra y Azul tienen curva y la pestaña activa es Maestra
- **THEN** la línea azul se dibuja tenue y la maestra con su color pleno

### Requirement: Edición de puntos de la curva
Un clic en el gráfico MUST agregar un punto y arrastrar un punto MUST moverlo. Los extremos MUST quedar en x=0 y x=1 y solo moverse en vertical; los demás puntos MUST mantener el orden creciente de x. El doble clic sobre un punto intermedio MUST quitarlo. Con un punto seleccionado, las flechas MUST moverlo un paso pequeño (Shift, un paso grande) y Supr MUST quitarlo.

#### Scenario: Agregar un punto
- **WHEN** el usuario hace clic en el gráfico de la pestaña Maestra sobre un lugar sin punto
- **THEN** aparece un punto en esa posición, el valor de `curva.maestra` incluye ese punto en orden y la vista previa se vuelve a renderizar

#### Scenario: Arrastrar un extremo
- **WHEN** el usuario arrastra el punto de x=0 hacia la derecha y hacia arriba
- **THEN** el punto sube pero su x sigue siendo 0

#### Scenario: Quitar un punto
- **WHEN** el usuario hace doble clic en un punto intermedio
- **THEN** el punto desaparece del gráfico y del texto

#### Scenario: Teclado
- **WHEN** hay un punto seleccionado y el usuario pulsa la flecha arriba
- **THEN** el punto sube un paso pequeño y el texto se actualiza

### Requirement: Curva suave idéntica a la del motor
El gráfico MUST dibujar la curva con interpolación monótona cúbica por tramos (pchip), la misma que usa `curves=...:interp=pchip` de ffmpeg, de modo que la forma dibujada coincida con la aplicada a la imagen. Sin puntos el canal MUST mostrarse como la diagonal neutra.

#### Scenario: Curva en S
- **WHEN** la curva maestra es `0/0 0.25/0.18 0.75/0.82 1/1`
- **THEN** el gráfico muestra una S suave sin sobreoscilaciones entre puntos

### Requirement: Valor de texto sincronizado
Bajo el gráfico SHALL existir el valor `x/y x/y ...` del canal activo, en tamaño pequeño y secundario, editable. Editarlo con un valor válido MUST actualizar el gráfico y la vista previa; un valor inválido MUST marcarse sin cambiar el filtro; mover puntos en el gráfico MUST actualizar el texto. El formato guardado en el YAML MUST seguir siendo puntos `x/y` entre 0 y 1.

#### Scenario: Editar el texto
- **WHEN** el usuario escribe `0/0.1 1/1` en el texto de Maestra
- **THEN** el gráfico muestra la curva con esos dos puntos

#### Scenario: Texto inválido
- **WHEN** el usuario escribe `0/0 abc`
- **THEN** el texto se marca como inválido y el filtro conserva el último valor correcto

#### Scenario: Guardar
- **WHEN** el usuario arrastra puntos de Maestra y guarda el filtro
- **THEN** el YAML tiene `curva.maestra` con puntos `x/y` entre 0 y 1 en orden creciente

### Requirement: Histograma del cuadro
El gráfico SHOULD mostrar, detrás de la curva y muy tenue, el histograma de luminosidad del cuadro original actual, calculado en el navegador sin pedir nada al servidor. MUST actualizarse al cambiar de cuadro o de archivo.

#### Scenario: Cambiar de cuadro
- **WHEN** el usuario mueve el cursor del video a otro cuadro
- **THEN** el histograma del gráfico se recalcula con ese cuadro

### Requirement: Ejemplos con miniaturas
Los ejemplos de curva ("Fílmica suave", "Contraste en S", "Levantar negros", "Quitar") MUST mostrarse como miniaturas pequeñas del cuadro actual con esa curva aplicada, renderizadas por el servidor, con su nombre debajo. Un clic MUST aplicar la curva a la pestaña activa. Las miniaturas MUST regenerarse al cambiar de cuadro o de archivo y MUST tener texto alternativo.

#### Scenario: Aplicar un ejemplo
- **WHEN** el usuario hace clic en la miniatura "Contraste en S" con la pestaña Maestra activa
- **THEN** la curva maestra pasa a `0/0 0.25/0.18 0.75/0.82 1/1`, el gráfico y el texto se actualizan y la vista previa se renderiza

#### Scenario: Cambiar de cuadro
- **WHEN** el usuario mueve el cursor a otro cuadro del video
- **THEN** las miniaturas se regeneran con ese cuadro

### Requirement: Endpoint de miniaturas
El servidor SHALL ofrecer `POST /api/thumbs` con los valores base, una lista de variantes (`id` y `set` de `"sección.campo"` a valor) y un tamaño opcional, y MUST responder una miniatura JPEG del cuadro actual por variante (`thumbs[id]` como data URI), con el mismo motor que la vista previa y en caché por (cuadro, valores). El tamaño MUST limitarse (140 px de alto por defecto).

#### Scenario: Varias variantes
- **WHEN** el cliente pide dos variantes con distinta `curva.maestra`
- **THEN** la respuesta trae dos miniaturas JPEG distintas, de unos 140 px de alto

#### Scenario: Repetir la petición
- **WHEN** se repite la misma petición sin cambiar de cuadro
- **THEN** las miniaturas salen de la caché sin volver a ejecutar ffmpeg

#### Scenario: Variante inválida
- **WHEN** una variante pone `curva.maestra` en `0/0 abc`
- **THEN** el servidor responde 422 con un mensaje en español

#### Scenario: Sin cuadro cargado
- **WHEN** no hay imagen ni video cargado y se pide una miniatura
- **THEN** el servidor responde 400 con un mensaje en español

### Requirement: Selector visual de filtros
El selector de filtros de la barra superior SHALL ser una cuadrícula de miniaturas del cuadro actual, una por filtro con todos sus valores, agrupada por familia en el orden de la lista, con nombre, buscador y filtro actual resaltado. MUST poder usarse con teclado y cerrarse con Esc.

#### Scenario: Abrir el selector
- **WHEN** el usuario abre el selector con un cuadro cargado
- **THEN** ve una miniatura por filtro agrupada por familia y el filtro actual resaltado

#### Scenario: Buscar y elegir con teclado
- **WHEN** escribe parte de un nombre, usa las flechas y pulsa Enter
- **THEN** el filtro se carga y el selector se cierra

#### Scenario: Cerrar con Esc
- **WHEN** pulsa Esc con el selector abierto
- **THEN** se cierra sin cambiar el filtro y el foco vuelve al botón

### Requirement: Selector visual de LUTs
El selector de LUT SHALL mostrar una cuadrícula agrupada por marca o carpeta con buscador, la opción "Sin LUT" y el LUT actual resaltado. Cada miniatura MUST usar los valores actuales con ese LUT a la intensidad actual, o 100% si es 0. Las miniaturas SHALL cargarse al aparecer en pantalla, en lotes de 48 como máximo.

#### Scenario: Carga perezosa
- **WHEN** el usuario abre el selector y desplaza la cuadrícula
- **THEN** solo se piden miniaturas de las celdas visibles, en peticiones de 48 variantes o menos

#### Scenario: Elegir un LUT
- **WHEN** el usuario elige una miniatura
- **THEN** `lut.archivo` toma ese valor y la vista previa se actualiza

#### Scenario: Sin LUT
- **WHEN** el usuario elige "Sin LUT"
- **THEN** `lut.archivo` queda vacío

### Requirement: Opciones con miniaturas
`quitar_bloques` y la calidad del ruido SHALL mostrar una miniatura por opción, lado a lado, y al pasar el cursor MUST ampliarse el centro del cuadro. La opción actual SHALL quedar marcada.

#### Scenario: Ampliar al pasar el cursor
- **WHEN** el cursor está sobre una miniatura de opción
- **THEN** aparece una ampliación del centro de esa miniatura

#### Scenario: Elegir una opción
- **WHEN** el usuario hace clic en una miniatura
- **THEN** el valor cambia y la vista previa se actualiza

### Requirement: Miniaturas de valores completos
Cada variante de `POST /api/thumbs` MAY incluir `values`, que SHALL reemplazar los valores base antes de aplicar `set`. Un `values` inválido MUST responder 422 en español.

#### Scenario: Variante con valores completos
- **WHEN** se pide una variante con `values` distintos del base
- **THEN** la miniatura refleja `values`, no el base

#### Scenario: Valores inválidos
- **WHEN** `values` de una variante no es un objeto
- **THEN** la respuesta es 422 con un mensaje en español

### Requirement: Refresco y caché de miniaturas
Las miniaturas MUST refrescarse al cambiar de cuadro, y las de LUT y opciones también al cambiar valores relevantes. El cliente SHALL pedir solo las visibles y guardarlas en caché por clave.

#### Scenario: Cambio de cuadro
- **WHEN** el usuario mueve el cursor a otro cuadro y reabre un selector
- **THEN** las miniaturas se piden de nuevo para ese cuadro

#### Scenario: Reabrir sin cambios
- **WHEN** reabre un selector sin cambiar cuadro ni valores
- **THEN** las miniaturas salen de la caché sin nuevas peticiones

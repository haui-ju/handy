# filtros Specification

## Purpose

Dar a videos y fotos un acabado profesional (corrección técnica, luz, color, look y acabado) con filtros definidos en archivos YAML comentados que usan los controles estándar de Lightroom, elegidos viendo vistas previas.

## Requirements

### Requirement: Filtros en YAML comentado
Cada filtro SHALL ser un archivo `enhance/filtros/<nombre>.yaml` con `nombre`, `descripcion` y secciones opcionales `correccion`, `basico`, `curva`, `mezcla_colores`, `gradacion_color`, `lut`, `detalle` y `efectos`. Toda sección y todo campo MUST ser opcional: lo ausente no cambia nada. El nombre del filtro es el del archivo sin extensión.

#### Scenario: Filtro nuevo del usuario
- **WHEN** el usuario crea `enhance/filtros/mio.yaml` con `basico: { sombras: 20 }`
- **THEN** `mio` aparece en la lista de filtros y `--filtro mio` solo abre las sombras

#### Scenario: Comentarios
- **WHEN** un YAML tiene comentarios con `#` al lado de los campos
- **THEN** se cargan igual que sin comentarios

### Requirement: Validación con mensajes claros
El sistema SHALL rechazar un filtro con una sección o un campo desconocido, un valor fuera de rango, un tipo incorrecto o un YAML mal formado. El mensaje MUST estar en español y nombrar el archivo, el campo y el rango o la línea. Un filtro inválido MUST NOT impedir usar los demás.

#### Scenario: Campo mal escrito
- **WHEN** un YAML tiene `basico: { sombra: 20 }`
- **THEN** se informa que `basico.sombra` no existe y se sugiere `sombras`, y los demás filtros siguen disponibles

#### Scenario: Valor fuera de rango
- **WHEN** un YAML tiene `basico: { contraste: 150 }`
- **THEN** se informa que `basico.contraste` admite de -100 a 100

#### Scenario: YAML mal formado
- **WHEN** un archivo tiene un error de sintaxis YAML
- **THEN** se informa el archivo y la línea del error

### Requirement: Controles estándar
Los filtros SHALL ofrecer los controles del panel Básico de Lightroom en español, con escala de -100 a 100 (la exposición, en EV de -3 a 3), además de curva de tonos, mezcla de colores por 8 colores, gradación de color, LUT, detalle (ruido, enfoque, bandas) y efectos (viñeta, granulado, blanco y negro). Cada control, su rango y su efecto MUST documentarse en `enhance/filtros/README.md`.

#### Scenario: Abrir sombras
- **WHEN** se aplica un filtro con `basico: { sombras: 40 }`
- **THEN** las zonas oscuras del resultado quedan más claras y las iluminaciones apenas cambian

#### Scenario: Realzar morados
- **WHEN** se aplica `mezcla_colores: { morado: { saturacion: 30 } }`
- **THEN** los tonos morados quedan más saturados y la saturación de los demás colores no cambia por ese ajuste

#### Scenario: Más frío
- **WHEN** se aplica `basico: { temperatura: -30 }`
- **THEN** el resultado es más azul que el original, y con `temperatura: 30` es más amarillo

### Requirement: Corrección técnica automática
La sección `correccion` SHALL permitir `balance_blancos_auto`, `niveles_auto`, `antiparpadeo`, `quitar_bloques` (`false`, `suave` o `fuerte`), `tinte_sombras` y `tinte_luces`. El balance de blancos y los niveles automáticos MUST medirse una sola vez por archivo, con varios cuadros, y aplicarse de forma constante a todo el video. La corrección de balance MUST limitarse a un máximo de ±10 % por canal.

#### Scenario: Tinte de luces de interior
- **WHEN** un video con dominante verdosa se procesa con `balance_blancos_auto: true`
- **THEN** el promedio de color del resultado es más neutro que el original y la corrección es igual en todos los cuadros

#### Scenario: Video sin problemas de color
- **WHEN** un video ya neutro se procesa con `balance_blancos_auto: true`
- **THEN** la corrección aplicada es mínima

### Requirement: Reducción de ruido en dos calidades
`detalle.reduccion_ruido` SHALL admitir `calidad: rapida` (por defecto) o `calidad: alta`. La calidad alta MUST usar la GPU por Vulkan cuando está disponible y, si no, el mismo algoritmo en CPU, con un aviso de que será más lento. El resultado MUST ser equivalente con GPU y con CPU.

#### Scenario: Calidad alta con GPU
- **WHEN** un filtro pide `reduccion_ruido: { luminancia: 30, calidad: alta }` y hay GPU Vulkan
- **THEN** el ruido se reduce en la GPU y el resultado conserva más detalle que la calidad rápida con el mismo valor

#### Scenario: Calidad alta sin GPU
- **WHEN** no hay GPU Vulkan
- **THEN** se procesa en CPU y se muestra un aviso de que tardará más

### Requirement: Filtros incluidos
El sistema SHALL incluir al menos estos filtros: `normal` (sin ajustes), `natural`, `sobrio`, `claro-aireado`, `invierno`, `moody`, `pelicula-calida`, `pelicula-fria`, `cine`, `vivido`, `mate-pastel`, `hora-dorada`, `bn-contraste` y `bn-clasico`.

#### Scenario: Lista de filtros
- **WHEN** el usuario pide la elección de filtro
- **THEN** la lista contiene al menos esos 14 filtros, cada uno con su descripción

### Requirement: Carácter de los filtros clave
`natural` SHALL mejorar la luz y la definición sin cambiar el tono. `invierno` SHALL aumentar el brillo, abrir las sombras, enfriar la temperatura y realzar los morados. `sobrio` SHALL oscurecer levemente, bajar la saturación general y profundizar los negros sin teñir la imagen de azul.

#### Scenario: Sobrio no es azul
- **WHEN** se aplica `sobrio` a un video neutro
- **THEN** la luminancia media baja, la saturación media baja, y la relación azul/rojo del resultado cambia menos que con `invierno`

### Requirement: Filtros incluidos protegen la piel
Ningún filtro incluido, salvo los de blanco y negro, SHALL subir la saturación de naranja o rojo más de +10, bajar su luminancia ni usar una saturación de gradación en sombras mayor a 20.

#### Scenario: Revisión de los filtros incluidos
- **WHEN** se revisan los valores de los filtros incluidos en color
- **THEN** todos cumplen los límites de naranja, rojo y sombras

### Requirement: Aplicación del filtro al resultado
Con un filtro distinto de `normal`, el sistema SHALL aplicar sus ajustes a cada video y foto procesados, después de la limpieza o el escalado y antes de la interpolación, sin cambiar la resolución, los fps, la duración, el audio ni los metadatos. Con `normal`, o sin `--filtro`, MUST NOT agregarse ningún paso.

#### Scenario: Video con invierno
- **WHEN** se procesa un video con `--filtro invierno`
- **THEN** el resultado tiene la misma resolución, fps, duración y audio que sin filtro, y su luminancia media es mayor y su tono más frío

#### Scenario: Foto en modo clean
- **WHEN** se procesa una carpeta con fotos en modo clean con `--filtro cine`
- **THEN** las fotos se guardan con el filtro aplicado, en lugar de saltarse

#### Scenario: Normal
- **WHEN** se procesa con `--filtro normal`
- **THEN** el resultado es idéntico al de procesar sin `--filtro`

### Requirement: Cambios en el filtro reprocesan
La huella de opciones SHALL incluir el nombre del filtro y su contenido normalizado, de modo que editar un YAML haga reprocesar lo hecho con ese filtro. Editar solo comentarios MUST NOT provocar el reprocesamiento.

#### Scenario: Ajuste editado
- **WHEN** el usuario edita un valor de `invierno.yaml` y repite el comando
- **THEN** los archivos hechos con `invierno` se procesan de nuevo

#### Scenario: Solo comentarios
- **WHEN** el usuario cambia solo comentarios del YAML y repite el comando
- **THEN** los archivos hechos se saltan como hechos

### Requirement: LUT con intensidad
La sección `lut` SHALL aceptar `archivo` (ruta a un `.cube` o a un HaldCLUT `.png`, absoluta, relativa a `enhance/filtros/` o relativa a la carpeta de packs descargados) e `intensidad` de 0 a 100. Un archivo inexistente o ilegible MUST rechazar el filtro con un mensaje claro.

#### Scenario: LUT a media intensidad
- **WHEN** un filtro usa un `.cube` con `intensidad: 50`
- **THEN** el resultado queda a mitad de camino entre la imagen sin LUT y la imagen con el LUT completo

#### Scenario: LUT inexistente
- **WHEN** `archivo` apunta a un `.cube` que no existe
- **THEN** el filtro se rechaza nombrando la ruta

### Requirement: Vistas previas de los filtros
Con `--filtro` sin valor, el sistema SHALL tomar 3 cuadros del video (al 25 %, 50 % y 75 % de su duración) y crear una carpeta `filtros/` con una subcarpeta por filtro disponible, incluida `normal`, con esas 3 imágenes y el filtro aplicado (`1.jpg`, `2.jpg`, `3.jpg`). Si la carpeta ya existe, sus imágenes MUST reemplazarse.

#### Scenario: Generar vistas previas
- **WHEN** el usuario ejecuta `uv run enhance.py /home/fer/Downloads/video.mp4 /home/fer/Downloads --mode ai --filtro`
- **THEN** existe `/home/fer/Downloads/filtros/<nombre>/1.jpg`, `2.jpg` y `3.jpg` para cada filtro

### Requirement: Elección interactiva del filtro
Después de generar las vistas previas, el sistema SHALL mostrar la lista numerada de filtros con su descripción y la ruta de las vistas previas, y esperar el número o el nombre. Enter sin texto MUST elegir `normal`. Una respuesta inválida MUST volver a preguntar. Sin terminal interactiva, el programa MUST terminar con código 2 y pedir `--filtro <nombre>`.

#### Scenario: Enter
- **WHEN** el usuario presiona Enter sin escribir nada
- **THEN** el procesamiento continúa con `normal`

#### Scenario: Respuesta inválida
- **WHEN** el usuario escribe un número o un nombre que no existe
- **THEN** se muestra un aviso y se vuelve a preguntar

#### Scenario: Filtro directo
- **WHEN** el usuario pasa `--filtro invierno` o `--filtro normal`
- **THEN** no se crea la carpeta `filtros/`, no se pregunta nada y el procesamiento empieza directo

#### Scenario: Sin terminal
- **WHEN** se pasa `--filtro` sin valor y la entrada estándar no es una terminal
- **THEN** el programa termina con código 2 pidiendo indicar el filtro

### Requirement: Ubicación de las vistas previas
La carpeta `filtros/` SHALL crearse junto al video cuando la entrada es un archivo. Cuando la entrada es una carpeta, MUST crearse en `<output>/filtros/` para no modificar la entrada.

#### Scenario: Entrada de un archivo
- **WHEN** la entrada es `/home/fer/Downloads/video.mp4`
- **THEN** las vistas previas quedan en `/home/fer/Downloads/filtros/`

#### Scenario: Entrada de una carpeta
- **WHEN** la entrada es una carpeta con varios videos
- **THEN** las vistas previas quedan en `<output>/filtros/` y la carpeta de entrada no cambia

### Requirement: Página HTML de vistas previas
Al generar las vistas previas, el sistema SHALL escribir `filtros/index.html`: una página estática, sin JavaScript ni recursos externos, con fondo azul marino y una tarjeta por filtro en el mismo orden y con la misma numeración de la lista de la terminal. Cada tarjeta muestra el número, el nombre, la descripción y las 3 imágenes. La terminal MUST mostrar la ruta de la página.

#### Scenario: Abrir la página
- **WHEN** se generan las vistas previas de 14 filtros
- **THEN** existe `filtros/index.html`, que al abrirse en un navegador muestra 14 tarjetas numeradas del 1 al 14 con sus 3 imágenes cada una, y la terminal muestra la ruta `file://` de la página

#### Scenario: Ver una imagen en grande
- **WHEN** el usuario hace clic en una imagen de la página
- **THEN** se abre esa imagen en tamaño completo

#### Scenario: Textos del usuario
- **WHEN** la descripción de un filtro del usuario contiene caracteres como `<` o `&`
- **THEN** la página los muestra como texto, sin romper el HTML

### Requirement: Página de vistas previas con visor
La página de vistas previas SHALL tener dos columnas: a la izquierda una tarjeta por fila por filtro, con sus 3 imágenes en una fila; a la derecha un panel fijo que muestra en grande la imagen en la que se hizo clic, con el número y el nombre de su filtro. Abrir una imagen MUST NOT desplazar la lista ni abrir otra pestaña, y la página MUST seguir funcionando sin JavaScript.

#### Scenario: Abrir una imagen
- **WHEN** el usuario hace clic en la segunda imagen del filtro `invierno`
- **THEN** el panel derecho muestra esa imagen en grande con "7 · invierno" (su número y nombre) y la lista no se mueve

#### Scenario: Sin selección
- **WHEN** la página se abre por primera vez
- **THEN** el panel derecho muestra una indicación para hacer clic en una imagen

#### Scenario: Pantalla angosta
- **WHEN** la ventana mide menos de 1000 px de ancho
- **THEN** el panel queda debajo de la lista y la página sigue siendo usable

### Requirement: Tema oscuro tipo Next.js
La página SHALL usar un tema negro: fondo negro puro, tarjetas con borde fino gris, texto blanco y gris para lo secundario.

#### Scenario: Colores
- **WHEN** se abre la página
- **THEN** el fondo es negro (`#000`), no azul marino, y las tarjetas se distinguen por un borde fino

### Requirement: Navegación con teclado en la página de vistas previas
La página de vistas previas SHALL permitir cambiar la imagen abierta con las flechas del teclado. Izquierda y derecha MUST moverse a la imagen anterior y siguiente en orden de lectura, pasando de la última imagen de un filtro a la primera del siguiente. Arriba y abajo MUST moverse al filtro anterior y siguiente conservando el número de imagen. En los extremos la selección MUST quedarse donde está. Sin JavaScript, la página MUST seguir funcionando con clic.

#### Scenario: Derecha dentro de un filtro y al siguiente
- **WHEN** está abierta la imagen 2 del filtro A y el usuario presiona → dos veces
- **THEN** se abre la imagen 3 del filtro A y luego la imagen 1 del filtro B

#### Scenario: Abajo conserva la posición
- **WHEN** está abierta la imagen 2 del filtro A y el usuario presiona ↓
- **THEN** se abre la imagen 2 del filtro B

#### Scenario: Arriba conserva la posición
- **WHEN** está abierta la imagen 1 del filtro B y el usuario presiona ↑
- **THEN** se abre la imagen 1 del filtro A

#### Scenario: Extremos
- **WHEN** está abierta la imagen 3 del último filtro y el usuario presiona → o ↓
- **THEN** la selección no cambia

#### Scenario: Sin selección
- **WHEN** no hay ninguna imagen abierta y el usuario presiona una flecha
- **THEN** se abre la imagen 1 del primer filtro

#### Scenario: La miniatura activa queda a la vista
- **WHEN** la selección pasa a un filtro que está fuera de la vista de la lista
- **THEN** la lista se desplaza hasta mostrarlo

### Requirement: Looks con normalización y carácter
Los looks de color incluidos SHALL partir de una normalización (niveles automáticos) y MUST NOT verse lechosos sobre video de celular con poco contraste: la luminancia del 2 % más oscuro del resultado MUST quedar por debajo de 0,12 en escala 0–1, salvo en `mate-pastel`, cuyo negro levantado es intencional (máximo 0,18). `hora-dorada` MUST desplazar el balance hacia el amarillo-naranja en las luces y `cine` MUST separar sombras frías y luces cálidas de forma medible.

#### Scenario: Sin lechosidad
- **WHEN** se aplican los looks de color a 3 cuadros del video de muestra
- **THEN** el percentil 2 de luminancia de cada resultado cumple el límite

#### Scenario: Cine separa sombras y luces
- **WHEN** se aplica `cine`
- **THEN** en las sombras la relación azul/rojo sube y en las luces baja, respecto del original

### Requirement: Mosaico de vistas previas
La página de vistas previas SHALL mostrar las imágenes como un mosaico continuo, en orden de filtro, con el nombre del filtro superpuesto en cada imagen, sin tarjetas por filtro.

#### Scenario: Vista inicial
- **WHEN** se abre la página con 14 filtros
- **THEN** se ven 14 imágenes (el cuadro 1 de cada filtro) en un mosaico, cada una con su nombre encima

### Requirement: Selección de cuadros visibles
Un header pequeño SHALL ofrecer 3 checkboxes, uno por cuadro. Solo se muestran las imágenes de los cuadros marcados. Por defecto MUST estar marcado solo el cuadro 1, y siempre MUST quedar al menos uno marcado.

#### Scenario: Cuadros 1 y 3
- **WHEN** el usuario marca también el cuadro 3
- **THEN** el mosaico muestra 28 imágenes: los cuadros 1 y 3 de cada filtro, agrupados por filtro

#### Scenario: Último marcado
- **WHEN** solo está marcado un cuadro y el usuario intenta desmarcarlo
- **THEN** el checkbox sigue marcado

### Requirement: Visor que aparece al hacer clic
El visor SHALL aparecer como columna derecha solo al hacer clic en una imagen, con un header que muestra el número y el nombre del filtro y el número de cuadro, y un botón para cerrarlo. Esc MUST cerrarlo. Cerrado, el mosaico ocupa todo el ancho.

#### Scenario: Abrir y cerrar
- **WHEN** el usuario hace clic en una imagen y luego pulsa el botón de cerrar
- **THEN** primero aparece la columna derecha con la imagen grande y después desaparece, y el mosaico vuelve a ocupar todo el ancho

### Requirement: Flechas sobre las imágenes visibles
Las flechas SHALL moverse solo entre imágenes visibles: ← y → en orden de lectura del mosaico, ↑ y ↓ al mismo cuadro del filtro anterior o siguiente. En los extremos la selección MUST quedarse quieta. Sin visor abierto, una flecha MUST abrirlo en la primera imagen visible.

#### Scenario: Derecha con cuadros 1 y 3
- **WHEN** están marcados los cuadros 1 y 3, está abierta la imagen 3 del filtro A y el usuario presiona →
- **THEN** se abre la imagen 1 del filtro B

#### Scenario: Abajo conserva el cuadro
- **WHEN** está abierta la imagen 3 del filtro A y el usuario presiona ↓
- **THEN** se abre la imagen 3 del filtro B

### Requirement: Presentación ajustada del mosaico
El mosaico SHALL abrir con los 3 cuadros marcados, mostrar las imágenes sin espacios entre sí y con su proporción natural, sin recorte, y etiquetar cada imagen solo con el número y el nombre del filtro sobre un fondo casi opaco.

#### Scenario: Vista inicial
- **WHEN** se abre la página con 14 filtros
- **THEN** están marcados Cuadro 1, 2 y 3, se ven 42 imágenes pegadas sin espacios y cada una tiene una etiqueta como `14 vivido`

#### Scenario: Proporción respetada
- **WHEN** las vistas previas son verticales (9:16)
- **THEN** las celdas son verticales con la misma proporción, sin recorte ni deformación

### Requirement: Catálogo ampliado de looks profesionales
El sistema SHALL incluir, además de los 14 filtros originales, los filtros `comercial`, `teal-naranja`, `editorial`, `energia`, `documental`, `neon-noche`, `retro-70`, `luminoso`, `bn-dramatico` y `ektar-vivo`, cada uno como YAML comentado completo con `descripcion`. Cada look de color MUST respetar la regla de piel (naranja y rojo con saturación ≤ +10 y luminancia ≥ 0; saturación de la gradación de sombras ≤ 20), activar `niveles_auto` y no dejar negros lechosos.

#### Scenario: Los nuevos cargan sin errores
- **WHEN** se cargan los filtros con el pack de LUT instalado
- **THEN** los 24 filtros están disponibles, sin errores, y cada uno tiene descripción

#### Scenario: Regla de piel y negros
- **WHEN** se aplica cualquiera de los looks de color nuevos a un cuadro plano de bajo contraste
- **THEN** su percentil 2 de luminancia queda por debajo de 0,12 y su configuración cumple la regla de piel

### Requirement: Filtros con LUT de película y degradación sin el pack
Los filtros `teal-naranja`, `documental`, `retro-70` y `ektar-vivo` SHALL usar un LUT HaldCLUT de `vendor/luts/rawtherapee/` con una `intensidad` menor a 100, y su descripción MUST indicar que necesitan `./install.sh --luts`. Sin el pack instalado, esos filtros MUST informarse con un error de carga que nombre el LUT faltante, y el resto de los filtros MUST seguir disponibles.

#### Scenario: Pack instalado
- **WHEN** `vendor/luts/` contiene el pack de RawTherapee y se aplica `ektar-vivo` a un cuadro
- **THEN** el grafo incluye el LUT mezclado por su intensidad y el cuadro resultante difiere del de `normal`

#### Scenario: Pack ausente
- **WHEN** se cargan los filtros sin `vendor/luts/`
- **THEN** `FilterSet.errors` contiene los 4 filtros con LUT, con el mensaje del archivo que no existe, y los otros 20 filtros cargan normalmente

### Requirement: Filtro sin pasada extra de codificación
Cuando la cadena tiene una etapa que codifica el video (clean, o una etapa por tramos), el sistema SHALL aplicar el filtro dentro de esa codificación y MUST NOT agregar una pasada aparte que decodifique y vuelva a codificar el video completo. El resultado final MUST codificarse una sola vez después de la etapa de mejora.

#### Scenario: Modo ai con filtro
- **WHEN** se procesa un video con `--mode ai --filtro invierno --log`
- **THEN** el log no tiene un paso "aplicando filtro" sobre el video completo, y el tiempo total baja respecto de la versión anterior

#### Scenario: Modo clean con filtro
- **WHEN** se procesa un video con `--preset light --filtro cine`
- **THEN** hay una sola pasada de ffmpeg sobre el video, que limpia y aplica el filtro

### Requirement: Corrección técnica antes de la mejora
La parte de corrección técnica del filtro (balance de blancos y niveles medidos, antiparpadeo, quitar bloques, tinte por zonas y reducción de ruido) SHALL aplicarse a los cuadros antes del escalado con IA o la interpolación, y el look después. La medición automática MUST hacerse sobre el archivo original.

#### Scenario: La IA recibe cuadros corregidos
- **WHEN** se procesa con `--mode ai` y un filtro con `quitar_bloques: suave` y reducción de ruido
- **THEN** los cuadros que recibe Real-ESRGAN ya tienen esas correcciones aplicadas

#### Scenario: Mismo aspecto que antes
- **WHEN** se procesa el mismo video con el mismo filtro antes y después de este cambio
- **THEN** el color y la luz del resultado son equivalentes (diferencia media de luminancia y color menor al 3 %)

### Requirement: Orden por familia tonal
Los filtros SHALL ordenarse por familia en este orden fijo: original, natural, luminosa, fria, neutra, intensa, calida, cine, suave, estilizada, bn. Dentro de cada familia se ordenan por `orden` y luego por nombre. `normal` MUST ir primero, los de la familia `bn` MUST ir al final, y un filtro sin familia MUST ir justo antes de `bn`. Ese orden MUST usarse en la terminal, en las vistas previas, en el editor y en `--help`.

#### Scenario: Blanco y negro al final
- **WHEN** se listan los filtros incluidos
- **THEN** `normal` es el 1, y `bn-clasico`, `bn-contraste` y `bn-dramatico` son los últimos

#### Scenario: Vecinos parecidos
- **WHEN** se abre el mosaico de vistas previas
- **THEN** los filtros fríos aparecen juntos, los cálidos juntos y los de cine juntos

#### Scenario: Filtro del usuario sin familia
- **WHEN** el usuario crea `mio.yaml` sin `familia`
- **THEN** `mio` aparece justo antes de los filtros de blanco y negro

### Requirement: Color puntual horneado en un LUT
Al procesar video, el sistema SHALL hornear una vez en un HaldCLUT de 16 bit las operaciones de color que dependen solo del color de cada píxel y aplicarlas con `haldclut=interp=tetrahedral`, conservando el orden del grafo. Las operaciones espaciales, temporales o dependientes de la posición MUST seguir como filtros vivos. El resultado MUST ser visualmente idéntico a la cadena viva (PSNR de al menos 40 dB).

#### Scenario: Bloque puntual horneado
- **WHEN** se aplica un filtro con dos o más operaciones puntuales a un video
- **THEN** el comando de ffmpeg lee un LUT horneado con `haldclut` en lugar de repetir cada operación puntual

#### Scenario: Viñeta y blanco y negro siguen vivos
- **WHEN** el filtro tiene viñeta o blanco y negro
- **THEN** esas operaciones se aplican después del LUT, en su orden original

### Requirement: Caché del LUT por valores
El LUT horneado MUST guardarse en el directorio de trabajo del archivo con una clave derivada de la cadena puntual (que incluye el grado y los valores medidos) y del archivo LUT del usuario. Cambiar el filtro, un valor medido o el LUT del usuario MUST producir otra clave; repetir el mismo comando MUST reutilizar el archivo.

#### Scenario: Reutilización
- **WHEN** se repite el comando con el mismo filtro y los mismos valores medidos
- **THEN** no se vuelve a hornear

#### Scenario: Cambio de valores
- **WHEN** cambia la ganancia medida de balance de blancos
- **THEN** se hornea un LUT nuevo

### Requirement: Respaldo a la cadena viva
Si el horneado del LUT falla, el sistema MUST aplicar la cadena puntual viva y continuar sin error.

#### Scenario: Falla el horneado
- **WHEN** ffmpeg falla al hornear el LUT
- **THEN** el grafo contiene las operaciones puntuales vivas y el video se procesa igual

### Requirement: Filtros recomendados según el video
Al generar las vistas previas, el sistema SHALL analizar los cuadros elegidos y recomendar 3 filtros con un motivo breve. Los recomendados MUST destacarse en la lista de la terminal y en el mosaico, sin cambiar la elección por defecto.

#### Scenario: Video oscuro y apagado
- **WHEN** los cuadros tienen luminosidad media baja y poca saturación
- **THEN** se recomiendan filtros luminosos o vívidos, con el motivo "video oscuro y apagado"

#### Scenario: Tinte cálido de interior
- **WHEN** los cuadros tienen un tinte amarillo fuerte
- **THEN** se recomiendan filtros que neutralizan o enfrían el color

#### Scenario: La elección sigue siendo del usuario
- **WHEN** el usuario pulsa Enter sin escribir nada
- **THEN** se usa `normal`, aunque haya recomendados

### Requirement: Los filtros no queman luces ni aplastan sombras
Al aplicar un filtro, el sistema SHALL suavizar la llegada a blanco y negro puros con una curva de hombro y pie, y MUST limitar el recorte: la proporción de píxeles casi blancos o casi negros con el filtro no puede superar la del original en más de un margen configurado. Si la supera, MUST reducir automáticamente los ajustes de luz del filtro hasta respetarlo.

#### Scenario: Filtro luminoso sobre un cielo claro
- **WHEN** se aplica `luminoso` a una imagen con cielo claro
- **THEN** el cielo conserva gradación y no se vuelve una mancha blanca

#### Scenario: Filtro contrastado sobre ropa oscura
- **WHEN** se aplica `moody` o `bn-contraste` a una imagen con ropa negra
- **THEN** la ropa conserva algo de detalle y no queda como negro plano

#### Scenario: Desactivar a propósito
- **WHEN** se pasa `--sin-proteccion`
- **THEN** el filtro se aplica tal cual, sin curva ni límite

#### Scenario: Aviso en vistas previas
- **WHEN** un filtro igualmente recorta mucho en esa imagen
- **THEN** la vista previa y la lista lo marcan con un aviso

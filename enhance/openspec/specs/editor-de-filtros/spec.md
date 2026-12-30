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

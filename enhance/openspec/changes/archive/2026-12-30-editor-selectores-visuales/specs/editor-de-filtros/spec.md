# Spec Delta

## ADDED Requirements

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

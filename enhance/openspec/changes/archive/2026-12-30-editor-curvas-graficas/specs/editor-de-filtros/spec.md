## ADDED Requirements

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

# mejora-de-imagen Specification

## Purpose

Mejorar fotos con la máxima calidad posible en la máquina local, para cualquier orientación, tamaño y calidad de origen.

## Requirements

### Requirement: Entrada de archivo o carpeta de un nivel
La herramienta SHALL aceptar una imagen o una carpeta como entrada. De una carpeta MUST procesar solo las imágenes del primer nivel cuyos formatos estén en la lista de formatos válidos, e ignorar subcarpetas y otros archivos.

#### Scenario: Carpeta con subcarpetas
- **WHEN** la entrada es una carpeta con 3 fotos, un video, un `.txt` y una subcarpeta con fotos
- **THEN** se procesan solo las 3 fotos del primer nivel

#### Scenario: Una sola imagen
- **WHEN** la entrada es `foto.jpg`
- **THEN** el resultado queda en `<salida>/enhanced/foto.png`

### Requirement: Calidad máxima para cualquier forma y tamaño
La herramienta SHALL procesar imágenes verticales, horizontales y cuadradas de cualquier tamaño, eligiendo el factor de escala según el tamaño de entrada y respetando un tope de tamaño de salida, en RGB de 16 bits de punta a punta, con tiles solapados que no dejen costuras ni líneas.

#### Scenario: Orientaciones
- **WHEN** se procesan una imagen vertical, una horizontal y una cuadrada
- **THEN** cada resultado conserva su proporción exacta y la orientación EXIF correcta

#### Scenario: Imagen grande
- **WHEN** la entrada ya mide 4000 px de lado largo
- **THEN** se usa un factor menor o ninguno para no superar el tope de salida, y se informa

#### Scenario: Sin líneas ni costuras
- **WHEN** se amplía el resultado al 400 %
- **THEN** no hay líneas horizontales ni bordes de tiles visibles

### Requirement: Filtros compartidos con el video
La herramienta SHALL ofrecer los mismos filtros y la misma recomendación que el video, con vistas previas sobre la propia imagen.

#### Scenario: Filtro por nombre
- **WHEN** se pasa `--filtro invierno`
- **THEN** la foto recibe el mismo look que tendría un video con ese filtro

### Requirement: Limpieza proporcional y textura natural en fotos
La herramienta de imagen SHALL ajustar la limpieza de bloques de JPEG a la compresión real del archivo y MUST conservar la textura natural del original mediante una transferencia de detalle, de modo que las superficies (piedra, madera, tela) no queden lisas ni con aspecto pintado.

#### Scenario: JPEG de calidad alta
- **WHEN** se procesa una foto JPEG de calidad alta con bloques leves
- **THEN** la limpieza es suave o nula, y la textura de las superficies se conserva

#### Scenario: JPEG muy comprimido
- **WHEN** se procesa una foto JPEG con bloques fuertes
- **THEN** los bloques desaparecen sin que las superficies queden planas

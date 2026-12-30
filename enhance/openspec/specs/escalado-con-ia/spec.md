# escalado-con-ia Specification

## Purpose

Define cómo el modo `ai` escala videos e imágenes con Real-ESRGAN en la GPU local: modelos, factores, límite de resolución, progreso y errores.

## Requirements

### Requirement: Escalado de videos e imágenes en modo ai
Con `--mode ai`, el sistema SHALL escalar cada video e imagen por el factor `--scale` usando Real-ESRGAN, sin modificar el original.

#### Scenario: Video escalado
- **WHEN** se procesa un video de 640x360 con `--mode ai --scale 2`
- **THEN** el resultado es un `.mp4` de 1280x720, con la misma duración (±1 cuadro) y el mismo número de cuadros que el original

#### Scenario: Imagen escalada
- **WHEN** se procesa una imagen JPEG de 800x600 con `--mode ai --scale 2`
- **THEN** el resultado es un `.png` sin pérdida de 1600x1200 con la orientación EXIF ya aplicada

#### Scenario: Audio y metadatos conservados
- **WHEN** el video original tiene audio
- **THEN** el resultado conserva el audio original y los metadatos del contenedor

#### Scenario: Rotación aplicada
- **WHEN** el video tiene metadatos de rotación de 90 grados
- **THEN** el resultado se ve en la orientación correcta y no conserva la marca de rotación

### Requirement: Selección de modelo
El sistema SHALL usar `realesr-animevideov3` con `--model fast` y `realesrgan-x4plus` con `--model quality`.

#### Scenario: Modelo rápido con factor nativo
- **WHEN** se usa `--model fast --scale 3`
- **THEN** se escala directamente por ×3 sin pasos de reducción adicionales

#### Scenario: Modelo de calidad con factor menor a 4
- **WHEN** se usa `--model quality --scale 2`
- **THEN** se escala por ×4 y el resultado se reduce a ×2 con ffmpeg (lanczos), y el plan o la estimación indica que este camino tarda más que `fast`

#### Scenario: Modelo de calidad con factor 4
- **WHEN** se usa `--model quality --scale 4`
- **THEN** no hay reducción posterior

### Requirement: Límite de resolución
El sistema SHALL NOT producir un resultado con lado largo mayor que 3840 px y SHALL saltar los archivos cuyo lado largo original supere 1920 px.

#### Scenario: Factor reducido por el límite
- **WHEN** un archivo de 1600x900 se procesa con `--scale 4`
- **THEN** el factor se reduce al mayor que respete 3840 px (×2), se emite un aviso en español y el resultado mide 3200x1800

#### Scenario: Original ya de alta resolución
- **WHEN** el lado largo original es mayor que 1920 px
- **THEN** el archivo se salta con el motivo "ya es de alta resolución" y no se genera salida ni se cuenta como fallo

#### Scenario: Factor dentro del límite
- **WHEN** el resultado cabe en 3840 px
- **THEN** se usa el factor pedido sin aviso

### Requirement: Progreso en español
Durante el escalado de video, el sistema SHALL reportar etapas en español y una fracción de avance igual a los cuadros terminados sobre el total.

#### Scenario: Etapas visibles
- **WHEN** un video se procesa
- **THEN** el reporte pasa por "extrayendo cuadros", "escalando con IA" y "armando video"

#### Scenario: Avance monótono
- **WHEN** el escalado está en curso
- **THEN** la fracción reportada no retrocede y llega a 1.0 al terminar el último cuadro

### Requirement: Estimación de costo
El sistema SHALL estimar el costo de cada archivo en función de los cuadros, los megapíxeles y el modelo, para el plan de `--dry-run` y la barra global, usando la velocidad medida en corridas anteriores cuando exista y las constantes por defecto si no.

#### Scenario: Más cuadros, más costo
- **WHEN** se comparan dos videos de igual resolución y modelo, uno con el doble de cuadros
- **THEN** el costo estimado del segundo es el doble

#### Scenario: Modelo de calidad más caro
- **WHEN** se compara el mismo archivo con `quality` y con `fast` sin calibración
- **THEN** el costo estimado con `quality` es mayor

#### Scenario: Velocidad medida
- **WHEN** existe una velocidad medida para ese modelo, escala y megapíxeles
- **THEN** el costo estimado usa esa velocidad

### Requirement: Errores de herramienta
El sistema SHALL tratar un fallo de Real-ESRGAN como fallo de ese archivo y un binario ausente como error que aborta la corrida.

#### Scenario: GPU Vulkan no disponible o caída del binario
- **WHEN** Real-ESRGAN falla por falta de dispositivo Vulkan o termina con error
- **THEN** el archivo se marca como fallido con un mensaje en español que sugiere ejecutar `python3 enhance.py doctor`, y los demás archivos continúan

#### Scenario: Binario ausente
- **WHEN** no existe el binario de Real-ESRGAN ni sus modelos
- **THEN** la corrida aborta con un mensaje en español que indica cómo instalarlo

#### Scenario: Cancelación
- **WHEN** el usuario cancela con Ctrl+C durante el escalado
- **THEN** el proceso externo termina y el avance de los tramos ya terminados se conserva

### Requirement: Configuración de GPU calibrada
El sistema SHALL ejecutar Real-ESRGAN con los hilos (`-j`) y, si el modelo es el medido, el tile (`-t`) guardados por el benchmark; sin calibración MUST usar `-j 1:2:2 -t 0`.

#### Scenario: Con calibración
- **WHEN** la calibración guarda hilos `2:2:2` y tile `256` para el modelo `fast`
- **THEN** el comando de Real-ESRGAN lleva `-j 2:2:2 -t 256`

#### Scenario: Otro modelo
- **WHEN** se usa el modelo `quality` y la calibración se midió con `fast`
- **THEN** el comando usa los hilos calibrados y `-t 0`

#### Scenario: Sin calibración
- **WHEN** no existe archivo de calibración
- **THEN** el comando lleva `-j 1:2:2 -t 0`

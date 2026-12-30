# Spec Delta

## ADDED Requirements

### Requirement: Resumen final completo
Al terminar, el sistema SHALL mostrar por cada archivo procesado: modo (con modelo y dispositivo si es ai), filtro, resolución antes y después, tamaño y bitrate antes y después, tiempo con su reparto por paso, estimado contra real, y la ruta del resultado y del `.log` si existe. Con más de un archivo MUST mostrar una tabla compacta y los totales.

#### Scenario: Un video
- **WHEN** termina el procesamiento de un video con `--mode ai --filtro pelicula-fria --log`
- **THEN** la terminal muestra el modo, el filtro, `576x1024 → 1152x2048`, los tamaños, el reparto del tiempo, el estimado contra real y las rutas del video y del log

#### Scenario: Varios archivos
- **WHEN** termina una carpeta con 10 videos
- **THEN** se muestra una tabla con una fila por archivo (estado, resolución, tiempo) y los totales

#### Scenario: Tiempo de las vistas previas
- **WHEN** se usó `--filtro` sin valor
- **THEN** el tiempo total incluye la generación de las vistas previas, y el tiempo que el usuario tardó en elegir se muestra aparte

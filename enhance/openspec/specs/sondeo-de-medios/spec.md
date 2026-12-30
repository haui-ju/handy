# sondeo-de-medios Specification

## Purpose

Define los metadatos que el sistema obtiene de cada video o imagen antes de procesarlo y cómo se reporta un archivo ilegible.

## Requirements

### Requirement: Metadatos de video
El sistema SHALL obtener de un video: resolución, duración, fps promedio, cantidad de cuadros (estimada si el contenedor no la trae), si es entrelazado, si tiene audio y su códec, y la rotación (0, 90, 180 o 270).

#### Scenario: Video progresivo con audio
- **WHEN** se lee un video progresivo de 320x240 con audio AAC
- **THEN** el resultado indica ancho 320, alto 240, no entrelazado, con audio y códec `aac`

#### Scenario: Video entrelazado
- **WHEN** se lee un video cuyo orden de campos no es progresivo ni desconocido
- **THEN** el resultado indica entrelazado

#### Scenario: Video sin audio
- **WHEN** el video no tiene pista de audio
- **THEN** el resultado indica sin audio y sin códec de audio

#### Scenario: Video rotado
- **WHEN** el video lleva una rotación de 90 grados en sus metadatos
- **THEN** el resultado informa rotación 90

#### Scenario: Cuadros estimados
- **WHEN** el contenedor no informa la cantidad de cuadros
- **THEN** se estima a partir de duración y fps

### Requirement: Metadatos de imagen
El sistema SHALL distinguir imágenes de videos y reportar para ellas solo resolución, sin duración, fps ni cuadros.

#### Scenario: PNG
- **WHEN** se lee un PNG de 64x48
- **THEN** el tipo es imagen, 64x48, y duración, fps y cantidad de cuadros no aplican

### Requirement: Archivo ilegible
El sistema SHALL reportar un error de lectura claro cuando ffprobe no puede interpretar un archivo.

#### Scenario: Archivo corrupto
- **WHEN** se lee un archivo con extensión de video pero contenido inválido
- **THEN** se informa un error de lectura con el nombre del archivo, y el lote continúa con los demás

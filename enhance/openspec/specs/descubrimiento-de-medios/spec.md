# descubrimiento-de-medios Specification

## Purpose

Define qué archivos de la entrada se consideran para mejora, cuáles se ignoran o se saltan con motivo, y dónde se escribe cada resultado.

## Requirements

### Requirement: Búsqueda recursiva de medios
El sistema SHALL encontrar videos (mp4, mov, m4v, mkv, avi, mts, m2ts, 3gp, webm, mpg, mpeg, wmv) e imágenes (jpg, jpeg, png, webp, bmp, tiff, heic) en `<input>` y todas sus subcarpetas, sin distinguir mayúsculas en la extensión. `<input>` puede ser un archivo suelto.

#### Scenario: Carpeta con subcarpetas
- **WHEN** `<input>` contiene `a/b/clip.MP4` y `foto.jpg`
- **THEN** ambos se descubren, en orden estable por ruta

#### Scenario: Archivo suelto
- **WHEN** `<input>` es un solo video
- **THEN** se descubre únicamente ese archivo

#### Scenario: Otras extensiones
- **WHEN** la carpeta contiene `notas.txt` o `datos.csv`
- **THEN** no se descubren ni se reportan como fallo

### Requirement: Exclusiones
El sistema SHALL ignorar archivos y carpetas ocultos (nombre con punto inicial) y la carpeta de salida si cae dentro de la entrada.

#### Scenario: Archivo oculto
- **WHEN** existe `.cache/clip.mp4` o `.clip.mp4` en la entrada
- **THEN** no se descubre

### Requirement: Imágenes según la cadena activa
El sistema SHALL procesar imágenes solo si alguna etapa de la cadena las acepta; en caso contrario las salta con motivo explícito.

#### Scenario: Foto en modo clean
- **WHEN** el modo es `clean` y hay `foto.jpg`
- **THEN** la foto queda como saltada con el motivo "las fotos solo se mejoran con --mode ai" y no genera salida

#### Scenario: Foto en modo ai
- **WHEN** el modo es `ai` y hay `foto.jpg`
- **THEN** la foto se planifica con salida `.png`

#### Scenario: HEIC ilegible
- **WHEN** hay un `.heic` que ffmpeg no puede leer
- **THEN** queda como saltado con motivo en español y no detiene el lote

### Requirement: Ruta de salida espejo
El sistema SHALL calcular la salida de cada archivo bajo `<output>/enhanced/`, con las mismas subcarpetas relativas y la extensión que indica la cadena de etapas.

#### Scenario: Video en subcarpeta
- **WHEN** `<input>/viaje/dia1/clip.mov` se procesa
- **THEN** la salida es `<output>/enhanced/viaje/dia1/clip.mp4`

#### Scenario: Colisión de nombres
- **WHEN** `a.mov` y `a.mp4` están en la misma carpeta
- **THEN** cada uno recibe una salida distinta y ninguno sobrescribe al otro

#### Scenario: Entrada intacta
- **WHEN** termina cualquier corrida
- **THEN** ningún archivo de `<input>` fue modificado

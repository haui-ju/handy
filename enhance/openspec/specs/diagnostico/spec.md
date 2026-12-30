# diagnostico Specification

## Purpose

Decirle al usuario, antes de procesar nada, qué falta en su máquina, cómo arreglarlo y qué modos de `enhance` puede usar.

## Requirements

### Requirement: Comando de diagnóstico
`uv run enhance.py doctor` SHALL revisar el entorno e imprimir una tabla en español con una fila por chequeo y un estado: ✓ (correcto), ✗ (falla) o ! (advertencia).

#### Scenario: Entorno completo
- **WHEN** todo está instalado y hay GPU Vulkan
- **THEN** todas las filas muestran ✓ y el código de salida es 0

#### Scenario: Salida legible sin color
- **WHEN** la salida no es una terminal
- **THEN** la tabla sigue siendo legible y conserva los símbolos de estado

### Requirement: Chequeos del modo clean
El diagnóstico SHALL verificar que `uv` esté instalado, Python 3.11 o superior, que `rich` se pueda importar, y que ffmpeg y ffprobe existan y ffmpeg incluya el codificador libx265 y el filtro vidstab. Las sugerencias para corregir dependencias de Python MUST indicar `uv sync`, no pacman.

#### Scenario: ffmpeg sin libx265
- **WHEN** ffmpeg está instalado pero no tiene libx265
- **THEN** la fila de libx265 muestra ✗ con el comando para instalar un ffmpeg completo y el código de salida es distinto de 0

#### Scenario: ffmpeg ausente
- **WHEN** ffmpeg o ffprobe no se encuentran
- **THEN** la fila muestra ✗ con `sudo pacman -S --needed ffmpeg` y el código de salida es distinto de 0

#### Scenario: Python antiguo
- **WHEN** la versión de Python es menor a 3.11
- **THEN** la fila muestra ✗ indicando la versión requerida

#### Scenario: uv ausente
- **WHEN** `uv` no se encuentra
- **THEN** la fila de uv muestra ! con `sudo pacman -S --needed uv`, sin impedir los demás chequeos

#### Scenario: rich no importable
- **WHEN** `rich` no se puede importar
- **THEN** la fila muestra ✗ con la sugerencia `uv sync`

### Requirement: Chequeos de las herramientas de IA
El diagnóstico SHALL verificar Real-ESRGAN con sus modelos, RIFE con el modelo `rife-v4.6`, y que haya una GPU visible por Vulkan. Si `vulkaninfo` no está disponible, SHALL comprobarlo ejecutando Real-ESRGAN sobre una imagen mínima generada. Estas faltas MUST ser advertencias (!) con el comando de arreglo, no fallos.

#### Scenario: Falta Real-ESRGAN
- **WHEN** el binario o sus modelos no están en `vendor/`
- **THEN** la fila muestra ! con `./install.sh` como arreglo y el código de salida sigue siendo 0 si ffmpeg está bien

#### Scenario: Falta RIFE
- **WHEN** RIFE o `rife-v4.6` no están
- **THEN** la fila muestra ! sugiriendo `./install.sh` (sin `--no-rife`)

#### Scenario: Sin GPU Vulkan
- **WHEN** no hay ningún dispositivo Vulkan visible
- **THEN** la fila muestra ! con el paquete `vulkan-intel` como arreglo

#### Scenario: Sin vulkaninfo
- **WHEN** `vulkaninfo` no está instalado y Real-ESRGAN sí
- **THEN** la GPU se evalúa con la prueba sobre una imagen mínima y el resultado se refleja en la fila

### Requirement: Modos disponibles y código de salida
El diagnóstico SHALL terminar indicando qué modos están disponibles: `clean` (requiere ffmpeg correcto), `ai` (requiere además Real-ESRGAN y GPU) y `fps` (requiere RIFE y GPU). El código de salida SHALL ser 0 si el modo `clean` puede correr y distinto de 0 en caso contrario.

#### Scenario: Solo clean
- **WHEN** ffmpeg está bien pero no hay binarios de IA
- **THEN** se informa que solo `clean` está disponible y el código de salida es 0

#### Scenario: clean y ai sin fps
- **WHEN** Real-ESRGAN y la GPU están bien pero falta RIFE
- **THEN** se informa `clean` y `ai` disponibles, `fps` no, y el código de salida es 0

#### Scenario: Nada disponible
- **WHEN** ffmpeg falla
- **THEN** se informa que ningún modo puede correr y el código de salida es distinto de 0

### Requirement: Un fallo no oculta a los demás
Un chequeo que falle o lance un error inesperado MUST NOT impedir que los demás se ejecuten ni que la tabla se imprima completa.

#### Scenario: Herramienta que se cuelga o falla
- **WHEN** una herramienta externa devuelve error durante un chequeo
- **THEN** esa fila muestra el error y el resto de las filas se evalúan normalmente

### Requirement: Estado de la calibración
El diagnóstico SHALL incluir una fila "Calibración de GPU" con ✓, la fecha del benchmark y la configuración elegida cuando existe calibración, o ! sugiriendo `enhance.py benchmark` cuando no existe. Esta fila MUST NOT afectar los modos disponibles ni el código de salida.

#### Scenario: Con calibración
- **WHEN** existe un archivo de calibración válido
- **THEN** la fila muestra ✓ con la fecha y los hilos y tile elegidos

#### Scenario: Sin calibración
- **WHEN** no existe
- **THEN** la fila muestra ! con `enhance.py benchmark` y el código de salida no cambia

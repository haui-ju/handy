# Spec Delta

## MODIFIED Requirements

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

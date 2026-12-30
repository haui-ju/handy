# Spec Delta

## MODIFIED Requirements

### Requirement: Instalación de dependencias de sistema
El instalador SHALL instalar con pacman solo los paquetes de sistema necesarios cuando se ejecuta en Arch Linux (ffmpeg, soporte Vulkan para Intel, unzip, curl y uv), sin reinstalar los que ya están, y MUST NOT instalar librerías de Python con pacman. En otras distribuciones MUST imprimir la lista de paquetes a instalar y continuar con el resto de los pasos.

#### Scenario: Arch Linux
- **WHEN** el usuario ejecuta `./install.sh` en Arch
- **THEN** se instalan ffmpeg, el soporte Vulkan para Intel, unzip, curl y uv, omitiendo los ya instalados, y no se instala ningún paquete `python-*`

#### Scenario: Otra distribución
- **WHEN** el usuario ejecuta `./install.sh` en un sistema que no es Arch
- **THEN** se imprime la lista de paquetes a instalar manualmente y el script continúa con el entorno de Python y los binarios de IA

#### Scenario: Todo instalado
- **WHEN** todos los paquetes de sistema ya están instalados
- **THEN** el instalador no pide la contraseña de sudo

### Requirement: Cierre con diagnóstico
Al terminar, si existe `enhance.py`, el instalador SHALL ejecutar `uv run enhance.py doctor` para mostrar el estado final.

#### Scenario: Con punto de entrada
- **WHEN** termina la instalación y `enhance.py` existe
- **THEN** se muestra la tabla del diagnóstico ejecutada dentro del entorno de uv

#### Scenario: Sin punto de entrada
- **WHEN** `enhance.py` aún no existe
- **THEN** el instalador termina sin error y omite el diagnóstico

## ADDED Requirements

### Requirement: Entorno de Python con uv
El instalador SHALL crear o actualizar el entorno de Python del proyecto con `uv sync`, usando las versiones fijadas en `uv.lock`, sin `sudo`. El entorno MUST quedar dentro de `enhance/` e ignorado por git.

#### Scenario: Primera instalación
- **WHEN** se ejecuta `./install.sh` y no existe el entorno
- **THEN** queda un entorno con `rich`, `pytest` y `ruff` en las versiones de `uv.lock`, y `uv run enhance.py --help` funciona

#### Scenario: Segunda ejecución
- **WHEN** se ejecuta `./install.sh` otra vez con el entorno al día
- **THEN** `uv sync` no descarga nada y el código de salida es 0

#### Scenario: uv ausente fuera de Arch
- **WHEN** uv no está instalado y no se puede instalar con pacman
- **THEN** el instalador termina con un mensaje en español que indica cómo instalar uv

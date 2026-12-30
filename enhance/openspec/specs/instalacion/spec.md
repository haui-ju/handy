# instalacion Specification

## Purpose

Dejar la máquina lista para usar `enhance` con un solo comando repetible: dependencias de sistema y binarios de IA fijados y verificados dentro de `vendor/`.

## Requirements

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

### Requirement: Descarga verificada de binarios de IA
El instalador SHALL descargar las versiones fijadas de Real-ESRGAN y RIFE, verificar el SHA-256 de cada zip antes de extraerlo y colocar los binarios en `vendor/bin/` con permiso de ejecución y los modelos en `vendor/models/realesrgan/` y `vendor/models/rife/`. De RIFE MUST conservarse solo el modelo `rife-v4.6`. Los zips MUST borrarse al terminar.

#### Scenario: Instalación limpia
- **WHEN** se ejecuta `./install.sh` y `vendor/` no existe
- **THEN** quedan ejecutables `realesrgan-ncnn-vulkan` y `rife-ncnn-vulkan` en `vendor/bin/`, los modelos en sus carpetas y ningún zip

#### Scenario: Hash que no coincide
- **WHEN** un zip descargado tiene un SHA-256 distinto al fijado
- **THEN** el instalador aborta con un mensaje en español, no extrae nada y borra el zip dañado

#### Scenario: Falla de red
- **WHEN** la descarga falla
- **THEN** el instalador termina con código distinto de 0 y un mensaje que indica cómo reintentar

### Requirement: Idempotencia
Ejecutar el instalador varias veces SHALL producir el mismo resultado y MUST NOT volver a descargar ni extraer lo que ya está presente.

#### Scenario: Segunda ejecución
- **WHEN** se ejecuta `./install.sh` otra vez con todo instalado
- **THEN** no se descarga nada, se informa que cada pieza ya está y el código de salida es 0

#### Scenario: Instalación interrumpida
- **WHEN** una ejecución anterior se cortó a medio camino
- **THEN** la siguiente completa solo lo que falta

### Requirement: Opciones del instalador
El instalador SHALL aceptar `--no-ai` (no descarga nada a `vendor/`), `--no-rife` (omite RIFE, pero sí instala Real-ESRGAN) y `--help` (imprime el uso en español y sale con 0).

#### Scenario: Sin IA
- **WHEN** se ejecuta `./install.sh --no-ai`
- **THEN** solo se tratan las dependencias de sistema y `vendor/` no se toca

#### Scenario: Sin RIFE
- **WHEN** se ejecuta `./install.sh --no-rife`
- **THEN** no se descargan los 430 MB de RIFE y Real-ESRGAN queda instalado

#### Scenario: Ayuda
- **WHEN** se ejecuta `./install.sh --help`
- **THEN** se imprime el uso con las opciones disponibles y no se instala nada

#### Scenario: Opción desconocida
- **WHEN** se pasa una opción que no existe
- **THEN** se imprime un error y el uso, y el código de salida es distinto de 0

### Requirement: Cierre con diagnóstico
Al terminar, si existe `enhance.py`, el instalador SHALL ejecutar `uv run enhance.py doctor` para mostrar el estado final.

#### Scenario: Con punto de entrada
- **WHEN** termina la instalación y `enhance.py` existe
- **THEN** se muestra la tabla del diagnóstico ejecutada dentro del entorno de uv

#### Scenario: Sin punto de entrada
- **WHEN** `enhance.py` aún no existe
- **THEN** el instalador termina sin error y omite el diagnóstico

### Requirement: Árbol de trabajo limpio
`vendor/`, cachés de Python y salidas de pruebas SHALL estar ignorados por git en `enhance/`.

#### Scenario: Después de instalar
- **WHEN** se instalan los binarios y se corren los tests
- **THEN** `git status` no muestra archivos de `vendor/`, `__pycache__/` ni `.pytest_cache/`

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

### Requirement: Packs de LUT opcionales
El instalador SHALL aceptar `--luts`, que descarga la colección de emulación de película de RawTherapee (HaldCLUT, CC BY-SA 4.0) en `vendor/luts/`, verifica su SHA-256, la extrae y deja junto a ella un archivo con la licencia y la atribución. Sin `--luts` MUST NOT descargarse ningún pack. Una segunda ejecución con el pack presente MUST NOT descargarlo otra vez.

#### Scenario: Con --luts
- **WHEN** el usuario ejecuta `./install.sh --luts`
- **THEN** quedan los HaldCLUT en `vendor/luts/rawtherapee/` con el archivo de atribución, y se pueden usar desde `lut.archivo` en un filtro

#### Scenario: Sin --luts
- **WHEN** el usuario ejecuta `./install.sh`
- **THEN** no se descarga ningún pack de LUT

#### Scenario: Pack ya descargado
- **WHEN** se ejecuta `./install.sh --luts` con el pack presente
- **THEN** no se descarga nada y se informa que ya está

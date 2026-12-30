# linea-de-comandos Specification

## Purpose

Define la interfaz de línea de comandos de `enhance`: argumentos, valores por defecto, validación y el subcomando de diagnóstico, con mensajes en español.

## Requirements

### Requirement: Invocación y opciones con valores por defecto
El sistema SHALL aceptar `python3 enhance.py <input> <output> [opciones]` con las opciones y valores por defecto definidos en `docs/arquitectura.md` (`--mode`, `--preset`, `--stabilize`, `--scale`, `--model`, `--fps`, `--crf`, `--dry-run`).

#### Scenario: Solo rutas obligatorias
- **WHEN** el usuario ejecuta `enhance.py in out` sin opciones
- **THEN** se usa modo `clean`, preset `medium`, sin estabilizar, scale 2, modelo `fast`, sin cambio de fps, crf 18 y sin dry-run

#### Scenario: Valor fuera de rango
- **WHEN** el usuario pasa `--crf 60` o `--scale 5` o `--fps 0`
- **THEN** el programa termina con código distinto de cero y un mensaje en español que indica el valor aceptado

#### Scenario: Ayuda
- **WHEN** el usuario ejecuta `enhance.py --help`
- **THEN** la ayuda se muestra en español y describe cada opción

### Requirement: Validación de rutas
El sistema SHALL rechazar rutas inválidas antes de procesar nada.

#### Scenario: Entrada inexistente
- **WHEN** `<input>` no existe
- **THEN** el programa termina con error en español y no crea nada en `<output>`

#### Scenario: Salida dentro de la entrada
- **WHEN** `<output>` está dentro de `<input>` (o es la misma carpeta)
- **THEN** el programa termina con error en español explicando que la salida no puede estar dentro de la entrada

#### Scenario: Salida es un archivo
- **WHEN** `<output>` existe y no es una carpeta
- **THEN** el programa termina con error en español

### Requirement: Opciones que no aplican al modo
El sistema SHALL avisar, sin fallar, cuando se pasan opciones de un modo que no está activo.

#### Scenario: Scale sin modo ai
- **WHEN** el usuario pasa `--scale 4` o `--model quality` con `--mode clean`
- **THEN** se muestra una advertencia en español de que se ignoran y el procesamiento continúa

#### Scenario: Preset con modo ai
- **WHEN** el usuario pasa `--preset strong` o `--stabilize` con `--mode ai`
- **THEN** se muestra una advertencia en español de que se ignoran y el procesamiento continúa

### Requirement: Subcomando doctor
El sistema SHALL ofrecer `python3 enhance.py doctor` y delegarlo al diagnóstico de otro módulo.

#### Scenario: Diagnóstico disponible
- **WHEN** el usuario ejecuta `enhance.py doctor` y el módulo de diagnóstico existe
- **THEN** se ejecuta ese diagnóstico y su código de salida es el del programa

#### Scenario: Diagnóstico no disponible
- **WHEN** el usuario ejecuta `enhance.py doctor` y el módulo de diagnóstico no existe
- **THEN** se muestra un mensaje en español que indica que el diagnóstico aún no está instalado y el código de salida es distinto de cero

### Requirement: Códigos de salida
El sistema SHALL distinguir el resultado de una corrida por su código de salida.

#### Scenario: Todo bien
- **WHEN** todos los archivos se procesan o se saltan sin fallos
- **THEN** el código de salida es 0

#### Scenario: Hubo fallos
- **WHEN** al menos un archivo falla pero el lote termina
- **THEN** el código de salida es distinto de cero y el resumen final menciona `failed.md`

#### Scenario: Interrumpido
- **WHEN** el usuario cancela con Ctrl+C
- **THEN** el código de salida es 130 y el mensaje final dice que el avance quedó guardado

### Requirement: Arranque sin dependencias de Python
Si el punto de entrada se ejecuta con un Python que no tiene las dependencias del proyecto, el sistema SHALL terminar con un mensaje en español de una o dos líneas que indique ejecutar `uv run enhance.py ...` (o `./install.sh` si el entorno no existe), con código de salida 3 y sin traceback.

#### Scenario: python3 del sistema sin rich
- **WHEN** el usuario ejecuta `python3 enhance.py <input> <output>` con un Python sin `rich`
- **THEN** ve el mensaje que sugiere `uv run enhance.py <input> <output>`, no ve un traceback y el código de salida es 3

#### Scenario: Con uv
- **WHEN** el usuario ejecuta `uv run enhance.py --help`
- **THEN** se muestra la ayuda normal del CLI

### Requirement: Opción --log
El CLI SHALL aceptar la bandera `--log`, que activa el registro detallado por archivo. La bandera MUST NOT cambiar el resultado de video ni forzar el reprocesamiento de archivos ya hechos.

#### Scenario: Activar el registro
- **WHEN** el usuario ejecuta `uv run enhance.py <input> <output> --log`
- **THEN** el procesamiento es el mismo y cada resultado tiene su `.log` al lado

#### Scenario: Agregar --log a una corrida terminada
- **WHEN** todos los archivos ya están hechos y el usuario repite el comando agregando `--log`
- **THEN** los archivos se saltan como hechos y no se reprocesan

### Requirement: Opción --filtro
El CLI SHALL aceptar `--filtro` con un valor opcional. Con un nombre aplica ese filtro. Sin valor activa las vistas previas y la elección interactiva. Si se omite, no se aplica filtro. Un nombre inexistente o un filtro inválido MUST rechazarse con código 2, mostrando el motivo y la lista de filtros válidos. `--help` MUST listar los filtros disponibles.

#### Scenario: Nombre inexistente
- **WHEN** el usuario pasa `--filtro primavera` y no existe `primavera.yaml`
- **THEN** el programa termina con código 2 e imprime los filtros disponibles

#### Scenario: Filtro inválido
- **WHEN** el usuario pasa `--filtro mio` y `mio.yaml` tiene un error
- **THEN** el programa termina con código 2 e imprime el error del archivo

#### Scenario: Ayuda
- **WHEN** el usuario ejecuta `uv run enhance.py --help`
- **THEN** la ayuda describe `--filtro` y lista los filtros disponibles

#### Scenario: Con --dry-run
- **WHEN** se pasa `--filtro` sin valor junto con `--dry-run`
- **THEN** se generan las vistas previas y se pregunta, y luego se muestra el plan sin procesar

### Requirement: Subcomando benchmark
`enhance.py benchmark [video]` SHALL ejecutar el ajuste de GPU sin exigir `<entrada>` ni `<salida>`, aceptar `--frames N` y `--completo`, y devolver 0 si guardó una calibración, o un código distinto de 0 si no pudo medir.

#### Scenario: Uso
- **WHEN** se ejecuta `enhance.py benchmark video.mp4 --frames 20`
- **THEN** el ajuste corre con 20 cuadros y no se exige carpeta de salida

#### Scenario: Archivo inexistente
- **WHEN** el video indicado no existe
- **THEN** se muestra un error en español y el código de salida es 2

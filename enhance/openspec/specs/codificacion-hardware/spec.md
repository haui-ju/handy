# codificacion-hardware Specification

## Purpose

TBD - created by archiving change codificacion-hardware. Update Purpose after archive.

## Requirements

### Requirement: Elección del codificador
El sistema SHALL ofrecer `--codificador auto|hw|cpu` con valor por defecto `auto`. En `auto` el sistema MUST usar `hevc_vaapi` si está disponible y funciona, y libx265 si no. `cpu` MUST usar siempre libx265. `hw` MUST fallar con un error de uso en español si el hardware no está disponible.

#### Scenario: Auto con hardware disponible
- **WHEN** se ejecuta sin `--codificador` y la prueba de disponibilidad pasa
- **THEN** los encodes usan `hevc_vaapi`

#### Scenario: Auto sin hardware
- **WHEN** la prueba de disponibilidad falla
- **THEN** los encodes usan libx265 sin mostrar error

#### Scenario: hw sin hardware
- **WHEN** se pide `--codificador hw` y no hay hardware disponible
- **THEN** el programa termina con un error de uso en español

#### Scenario: Valor inválido
- **WHEN** se pasa `--codificador gpu`
- **THEN** el programa termina con un error de uso que lista los valores válidos

### Requirement: Correspondencia de calidad
`--crf` SHALL seguir siendo la única perilla de calidad. En hardware, el sistema MUST usar `qp = min(51, crf + 4)` con perfil `main10`, `-rc_mode CQP`, salida 10-bit y etiqueta `hvc1`. La correspondencia MUST ser monótona no decreciente.

#### Scenario: Valor por defecto
- **WHEN** `--crf` es 18 en hardware
- **THEN** el encode usa `-qp 22`

#### Scenario: Acotado
- **WHEN** `--crf` es 51 en hardware
- **THEN** el encode usa `-qp 51`

### Requirement: Disponibilidad comprobada una vez
El sistema MUST comprobar el hardware con un encode de prueba mínimo una sola vez por corrida y reutilizar el resultado. `doctor` SHALL mostrar una fila "Codificación por hardware" que, si no está disponible, es una advertencia y no un fallo.

#### Scenario: Una sola prueba
- **WHEN** se piden varias veces los argumentos de video en la misma corrida
- **THEN** la prueba de disponibilidad se ejecuta una sola vez

#### Scenario: Doctor sin hardware
- **WHEN** el hardware no está disponible
- **THEN** la fila aparece como advertencia y los modos siguen disponibles

### Requirement: Respaldo automático a CPU
Si un encode por hardware falla, el sistema MUST repetirlo con libx265, informar una nota y usar CPU para el resto de la corrida. Una cancelación MUST NOT activar el respaldo.

#### Scenario: Fallo del hardware
- **WHEN** un comando con `hevc_vaapi` termina con error
- **THEN** se repite con libx265, se registra una nota y la corrida termina bien

#### Scenario: Cancelación
- **WHEN** el usuario cancela durante un encode por hardware
- **THEN** no se reintenta con CPU

### Requirement: Filtros con Vulkan
Cuando la cadena de filtros de un comando ya usa un dispositivo de filtros Vulkan, el sistema MUST codificar ese comando con libx265 para no mezclar dispositivos de `hwupload`.

#### Scenario: Cadena con Vulkan
- **WHEN** el comando incluye `-filter_hw_device vk`
- **THEN** el encode de ese comando usa libx265

### Requirement: Visibilidad y huella
El encabezado del log y el resumen final MUST mostrar el codificador usado. La huella de las opciones MUST incluir el codificador efectivo.

#### Scenario: Log
- **WHEN** se corre con `--log` y hardware
- **THEN** el encabezado contiene una línea `codificador:` con `hevc_vaapi`

#### Scenario: Huella
- **WHEN** se comparan las opciones con `--codificador cpu` y `--codificador hw`
- **THEN** las huellas son distintas

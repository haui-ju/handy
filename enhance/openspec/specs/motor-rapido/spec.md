# motor-rapido Specification

## Purpose

TBD - created by archiving change motor-rapido. Update Purpose after archive.

## Requirements

### Requirement: Modelo rapido por defecto
`--mode ai` SHALL usar el modelo `rapido` (streaming con OpenVINO) por defecto; `--model fast` y `--model quality` MUST seguir usando ncnn. Si OpenVINO, los pesos o la GPU no están disponibles, o la escala pedida no es 2, o la fuente es una foto, o el tamaño final supera 3840 px, el sistema MUST usar `fast` y avisar la causa.

#### Scenario: OpenVINO no disponible
- **WHEN** se ejecuta `--mode ai` sin OpenVINO instalado
- **THEN** se procesa con `fast` y se muestra un aviso en español con la causa

#### Scenario: Modelo elegido explícitamente
- **WHEN** se ejecuta `--model quality`
- **THEN** no se usa el motor de streaming

### Requirement: Mezcla configurable
`--ia-mezcla N` (0 a 100, por defecto 50) MUST fijar el peso de la IA frente al escalado lanczos de la fuente. Valores fuera de rango MUST rechazarse con un error en español. El modelo y la mezcla MUST formar parte de la huella de reanudación.

#### Scenario: Valor inválido
- **WHEN** se ejecuta con `--ia-mezcla 150`
- **THEN** sale con código de uso y un mensaje en español

### Requirement: Tramos reanudables
El motor SHALL procesar el video en tramos de unos 15 s, cada uno codificado como parte independiente, y unirlos con copia de flujo y el audio original. Un tramo ya terminado MUST NOT repetirse tras una interrupción.

#### Scenario: Reanudar
- **WHEN** se interrumpe tras terminar el tramo 1 y se repite el comando
- **THEN** el tramo 1 se reutiliza y solo se procesan los siguientes

### Requirement: Tuberías sin interbloqueo
La tubería MUST usar hilos dedicados por tubería, colas acotadas y un perro guardián que aborte con un error claro (incluyendo el stderr de ffmpeg) si un proceso falla o no hay avance durante el tiempo límite. Cancelar MUST terminar todos los procesos hijos.

#### Scenario: Proceso hijo muere
- **WHEN** un ffmpeg de la tubería termina con error
- **THEN** el otro proceso se termina y se informa el error sin colgarse

#### Scenario: Ctrl+C
- **WHEN** se cancela durante un tramo
- **THEN** no queda ningún proceso hijo vivo

### Requirement: Estimación y resumen
El plan (`--dry-run`) MUST estimar el tiempo de `rapido` con el costo aprendido (o uno por defecto), la barra de progreso MUST mostrar los cuadros, y el registro (`--log`) MUST incluir los tiempos de decodificar, IA y codificar de cada tramo.

#### Scenario: Aprendizaje
- **WHEN** termina una corrida de `rapido` de más de 10 cuadros
- **THEN** su velocidad queda guardada en la calibración

### Requirement: Entrada de IA configurable
`--ia-entrada N` (50 a 100, por defecto 60) MUST fijar el porcentaje de la resolución de entrada que ve la IA en el modelo `rapido`. Valores fuera de rango MUST rechazarse con un error en español, y el valor MUST formar parte de la huella de reanudación.

#### Scenario: Valor inválido
- **WHEN** se ejecuta con `--ia-entrada 30`
- **THEN** sale con un mensaje en español

#### Scenario: Entrada al 60 %
- **WHEN** se procesa un video de 592x1280 con el valor por defecto
- **THEN** la IA recibe cuadros de 356x768 y entrega 1424x3072 que se reducen a la salida final

### Requirement: Realce final suave
Con mezcla mayor que 0, la tubería SHALL aplicar un realce `cas` suave después de mezclar.

#### Scenario: Sin IA
- **WHEN** se ejecuta con `--ia-mezcla 0`
- **THEN** no se aplica el realce

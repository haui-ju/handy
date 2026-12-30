# ejecucion-de-procesos Specification

## Purpose

Define cómo el sistema localiza y ejecuta herramientas externas de forma cancelable, con errores comprensibles y lectura del progreso de ffmpeg.

## Requirements

### Requirement: Localización de binarios
El sistema SHALL buscar cada herramienta primero en `vendor/bin/` y luego en el PATH, y SHALL informar con un mensaje en español, incluyendo cómo instalarla, cuando no la encuentre.

#### Scenario: Herramienta en vendor
- **WHEN** existe `vendor/bin/<nombre>` y también en el PATH
- **THEN** se usa la de `vendor/bin/`

#### Scenario: Herramienta ausente
- **WHEN** la herramienta no está en ninguna de las dos ubicaciones
- **THEN** se informa que falta y cómo instalarla (por ejemplo ejecutar `./install.sh`)

#### Scenario: Carpeta de modelos ausente
- **WHEN** se pide la carpeta de modelos de una herramienta y `vendor/models/<herramienta>/` no existe
- **THEN** se informa en español que faltan los modelos y cómo instalarlos

### Requirement: Ejecución sin shell y con salida en vivo
El sistema SHALL ejecutar procesos sin shell, en su propio grupo de procesos, y entregar cada línea de salida (stdout y stderr) a quien la pida.

#### Scenario: Líneas recibidas
- **WHEN** un proceso imprime tres líneas
- **THEN** quien llamó recibe las tres líneas, sin salto de línea final

### Requirement: Fallo de herramienta
El sistema SHALL informar el comando, el código de salida y las últimas líneas de stderr cuando un proceso termina con código distinto de cero.

#### Scenario: Código de salida distinto de cero
- **WHEN** un proceso sale con código 3 y escribe "boom" en stderr
- **THEN** el error incluye el comando, el código 3 y el texto "boom"

### Requirement: Cancelación
El sistema SHALL terminar el proceso y todo su grupo cuando se activa la señal de cancelación: primero pide terminar y, si sigue vivo a los 5 segundos, lo mata.

#### Scenario: Cancelar un proceso largo
- **WHEN** se activa la cancelación mientras corre un proceso que no termina por sí solo
- **THEN** el proceso muere en pocos segundos, no quedan procesos hijos y se señala la cancelación

#### Scenario: Proceso que ignora la petición
- **WHEN** el proceso ignora la petición de terminar
- **THEN** a los 5 segundos se lo mata a la fuerza

### Requirement: Progreso de ffmpeg
El sistema SHALL convertir la salida de progreso de ffmpeg en una fracción de 0 a 1 respecto a la duración total esperada.

#### Scenario: Mitad del video
- **WHEN** ffmpeg informa un tiempo procesado igual a la mitad de la duración total
- **THEN** se reporta 0.5

#### Scenario: Más allá del total
- **WHEN** el tiempo informado excede la duración total
- **THEN** se reporta 1.0 como máximo

#### Scenario: Líneas no relacionadas
- **WHEN** llegan líneas que no son de progreso
- **THEN** se ignoran sin error

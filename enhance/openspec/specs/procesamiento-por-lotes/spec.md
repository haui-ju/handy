# procesamiento-por-lotes Specification

## Purpose

Define cómo se procesa un conjunto de archivos: orden, salidas seguras, registros, cancelación, aislamiento de fallos, estimación y plan previo con `--dry-run`.

## Requirements

### Requirement: Procesamiento secuencial por archivo
El sistema SHALL procesar un archivo a la vez, aplicando en orden las etapas de la cadena, donde la salida de una etapa es la entrada de la siguiente.

#### Scenario: Cadena de dos etapas
- **WHEN** la cadena tiene dos etapas
- **THEN** la segunda recibe como entrada el resultado de la primera y el resultado final es el de la segunda

#### Scenario: Etapa no implementada
- **WHEN** las opciones piden una etapa cuyo módulo aún no existe
- **THEN** el programa termina antes de procesar nada con un mensaje en español que dice que esa etapa no está implementada todavía

### Requirement: Salida atómica
El sistema SHALL escribir cada resultado como `<nombre>.part.<ext>` y renombrarlo al nombre final solo cuando está completo, y SHALL copiar la fecha de modificación del original al resultado.

#### Scenario: Éxito
- **WHEN** un archivo termina bien
- **THEN** existe el archivo final, no queda ningún `.part` y su fecha de modificación es la del original

#### Scenario: Interrupción
- **WHEN** el proceso se corta a medio archivo
- **THEN** no existe un archivo final incompleto con el nombre definitivo

### Requirement: Saltar lo ya hecho
El sistema SHALL saltar un archivo cuyo destino existe y cuyo diario dice hecho con la misma huella de opciones.

#### Scenario: Repetir el comando
- **WHEN** se ejecuta dos veces el mismo comando y la primera terminó todo
- **THEN** la segunda no vuelve a procesar nada y lo informa como ya hecho

#### Scenario: Destino borrado
- **WHEN** el diario dice hecho pero el archivo de salida fue borrado
- **THEN** el archivo se vuelve a procesar

### Requirement: Aislamiento de fallos
El sistema SHALL continuar con los demás archivos cuando uno falla, y SHALL registrar el motivo.

#### Scenario: Un archivo falla
- **WHEN** el segundo de tres archivos falla
- **THEN** el primero y el tercero se procesan, el segundo queda marcado fallido y aparece en `failed.md` con su motivo

#### Scenario: Reintento posterior
- **WHEN** se repite el comando
- **THEN** los archivos fallidos se intentan de nuevo y los hechos se saltan

### Requirement: Herramienta faltante
El sistema SHALL abortar el lote al inicio, sin dejar archivos fallidos falsos, cuando falta una herramienta imprescindible.

#### Scenario: Falta ffmpeg
- **WHEN** ffmpeg no se encuentra
- **THEN** el programa termina de inmediato con el mensaje de cómo instalarlo y sin marcar archivos como fallidos

### Requirement: Cancelación con Ctrl+C
El sistema SHALL detenerse de forma limpia en el primer Ctrl+C, guardando el avance, y SHALL poder continuar repitiendo el mismo comando.

#### Scenario: Ctrl+C a medio archivo
- **WHEN** el usuario presiona Ctrl+C mientras se procesa un archivo
- **THEN** el proceso externo se detiene, se muestra "avance guardado", el archivo queda pendiente y no hay resultado parcial con nombre final

#### Scenario: Continuar
- **WHEN** se repite el comando tras la cancelación
- **THEN** los archivos ya hechos se saltan y el procesamiento sigue con el pendiente

### Requirement: Registros de la corrida
El sistema SHALL escribir `enhanced/enhance.log` con una línea por archivo (estado, duración, resolución antes → después) y `enhanced/failed.md` solo si hubo fallos o saltos con motivo relevante.

#### Scenario: Corrida sin fallos
- **WHEN** todos los archivos terminan bien
- **THEN** existe `enhance.log` con una línea por archivo y no existe `failed.md`

#### Scenario: Corrida con fallos
- **WHEN** un archivo falla
- **THEN** `failed.md` lista el archivo y el motivo en español

### Requirement: Estimación ponderada
El sistema SHALL estimar el tiempo restante ponderando cada archivo por el costo relativo que declaran las etapas de su cadena.

#### Scenario: Archivos de distinto costo
- **WHEN** hay un archivo largo y uno corto en la cola
- **THEN** la estimación asigna más tiempo al largo y se afina con el tiempo real de los archivos ya terminados

### Requirement: Plan previo con dry-run
El sistema SHALL, con `--dry-run`, mostrar una tabla con archivo, resolución antes → después y tiempo estimado, y terminar sin procesar ni escribir salidas.

#### Scenario: Dry-run
- **WHEN** el usuario ejecuta con `--dry-run`
- **THEN** se imprime la tabla con los archivos a procesar y los saltados con su motivo, el código de salida es 0 y `<output>` no contiene archivos de resultado

#### Scenario: Sin nada que hacer
- **WHEN** la entrada no contiene medios procesables
- **THEN** se informa en español que no hay nada que procesar y el código de salida es 0

### Requirement: Origen de la estimación en el plan
El plan de `--dry-run` SHALL indicar, cuando incluye etapas de IA, si la estimación está calibrada con velocidades medidas en esta máquina o usa los valores por defecto, y en ese caso MUST sugerir `enhance.py benchmark`.

#### Scenario: Estimación calibrada
- **WHEN** existe velocidad medida para las etapas del plan
- **THEN** bajo la tabla aparece una nota que dice que la estimación está calibrada

#### Scenario: Estimación por defecto
- **WHEN** no hay velocidad medida
- **THEN** la nota dice que usa valores por defecto y sugiere `enhance.py benchmark`

#### Scenario: Sin etapas de IA
- **WHEN** el plan es del modo clean sin `--fps`
- **THEN** no aparece ninguna nota

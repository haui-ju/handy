# procesamiento-por-tramos Specification

## Purpose

Define el procesamiento de video en tramos de duración acotada, para limitar el uso de disco con cuadros PNG y permitir continuar a medio archivo; lo reutilizan las etapas que transforman cuadros.

## Requirements

### Requirement: Plan de tramos
El sistema SHALL dividir un video en tramos consecutivos de la duración configurada (10 s por defecto) que cubran toda la duración sin huecos ni solapes.

#### Scenario: Duración múltiplo exacto
- **WHEN** un video dura 30 s con tramos de 10 s
- **THEN** hay 3 tramos de 10 s

#### Scenario: Último tramo corto
- **WHEN** un video dura 25 s con tramos de 10 s
- **THEN** hay 3 tramos y el último dura 5 s

#### Scenario: Video más corto que un tramo
- **WHEN** un video dura 4 s
- **THEN** hay un solo tramo de 4 s

### Requirement: Cuadros a velocidad constante
El sistema SHALL extraer los cuadros de cada tramo a la velocidad de cuadros promedio del original, con orientación vertical correcta, y reensamblar con esa misma velocidad.

#### Scenario: Ida y vuelta sin pérdida de cuadros
- **WHEN** un video sintético se extrae, se reensambla y se concatena sin transformar
- **THEN** el resultado tiene la misma duración y número de cuadros que el original con diferencia de a lo más 1 cuadro

#### Scenario: Audio conservado
- **WHEN** el original tiene audio
- **THEN** el resultado concatenado contiene el audio original completo

### Requirement: Disco acotado
El sistema SHALL mantener en disco los PNG de un solo tramo a la vez y borrarlos al terminar cada tramo.

#### Scenario: Limpieza por tramo
- **WHEN** un tramo termina
- **THEN** sus carpetas de PNG de entrada y salida ya no existen y solo queda el fragmento de video ensamblado

### Requirement: Reanudación por tramo
El sistema SHALL registrar cada tramo terminado y, al repetir la corrida, saltar los terminados y reiniciar desde cero el tramo que quedó a medias.

#### Scenario: Reanudar tras cancelar
- **WHEN** una corrida se cancela durante el segundo de tres tramos y se repite
- **THEN** el primer tramo no se vuelve a procesar, el segundo se rehace completo, el tercero se procesa, y el resultado final es idéntico en duración y cuadros al de una corrida sin interrupción

#### Scenario: Restos de un tramo a medias
- **WHEN** el tramo interrumpido dejó PNG parciales
- **THEN** se descartan antes de reiniciarlo y no se mezclan con los nuevos

### Requirement: Transformación intercambiable
El sistema SHALL aceptar cualquier transformación de carpeta de cuadros de entrada a carpeta de cuadros de salida, con una velocidad de salida propia.

#### Scenario: Cambio de velocidad de cuadros
- **WHEN** la transformación devuelve el doble de cuadros y la velocidad de salida es el doble
- **THEN** cada tramo conserva su duración original

#### Scenario: Transformación sin GPU
- **WHEN** se usa una transformación que solo copia o escala los PNG con ffmpeg
- **THEN** todo el flujo (extraer, ensamblar, concatenar, reanudar) funciona sin GPU

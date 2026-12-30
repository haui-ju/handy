# progreso-en-pantalla Specification

## Purpose

Define la pantalla en vivo que muestra el avance de la corrida, con la misma presentación que las herramientas de `media/`.

## Requirements

### Requirement: Pantalla de avance
El sistema SHALL mostrar durante la corrida los indicadores PROGRESO, LISTOS, FALTAN y TIEMPO, una barra de progreso global, la lista EN PROCESO y los resultados recientes.

#### Scenario: Corrida en curso
- **WHEN** se procesa un lote en una terminal interactiva
- **THEN** la pantalla se actualiza en vivo con el porcentaje, archivos listos y faltantes, y tiempo transcurrido y restante

#### Scenario: Archivo en proceso
- **WHEN** una etapa reporta su avance
- **THEN** EN PROCESO muestra el nombre del archivo, el nombre de la etapa en español y su fracción

#### Scenario: Resultados recientes
- **WHEN** un archivo termina, falla o se salta
- **THEN** aparece en los resultados recientes con su estado y, si aplica, el motivo

### Requirement: Salida sin terminal interactiva
El sistema SHALL escribir líneas de texto simples en lugar de la pantalla en vivo cuando la salida no es una terminal.

#### Scenario: Salida redirigida
- **WHEN** la salida estándar se redirige a un archivo
- **THEN** se escribe una línea por evento (inicio, fin, fallo) sin códigos de control

### Requirement: Cierre limpio
El sistema SHALL restaurar la terminal y mostrar un resumen final aunque la corrida termine por error o cancelación.

#### Scenario: Resumen final
- **WHEN** termina la corrida
- **THEN** se muestra la cantidad de hechos, saltados y fallidos, el tiempo total y la ruta de `enhance.log`

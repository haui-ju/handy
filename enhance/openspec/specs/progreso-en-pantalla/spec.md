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

### Requirement: Panel detallado del archivo en proceso
Mientras un archivo se procesa en una terminal, la pantalla SHALL mostrar un panel con: resolución antes y después; modo con su modelo o preset y el dispositivo que trabaja (GPU o CPU); el tramo actual con su número, el total de tramos y su rango de tiempo dentro del video; la lista de pasos del tramo actual, con los terminados marcados como hechos y el actual con su avance; y el avance global en tramos y cuadros.

#### Scenario: Escalado con IA de un video
- **WHEN** se procesa un video de 40 s con `--mode ai` y va por el segundo tramo
- **THEN** el panel muestra "Tramo 2 de 5 (0:10 – 0:20)", el paso "extraer cuadros" como hecho con su cantidad de cuadros, el paso "escalar con IA" con "cuadro X / Y", su velocidad en cuadros por segundo y el tiempo restante del paso, y los pasos pendientes del tramo

#### Scenario: Modo clean
- **WHEN** se procesa un video con `--mode clean --stabilize`
- **THEN** el panel muestra la pasada actual ("analizando movimiento" o "limpiando"), los segundos de video procesados sobre el total y la velocidad como múltiplo del tiempo real (por ejemplo "1,8× tiempo real")

#### Scenario: Foto
- **WHEN** se procesa una foto con `--mode ai`
- **THEN** el panel muestra el paso actual y la resolución antes y después, sin tramos ni cuadros

### Requirement: Velocidad y tiempo restante del paso
La velocidad mostrada SHALL calcularse con el avance real reciente del paso (unidades hechas por segundo en una ventana móvil), y el tiempo restante del paso MUST derivarse de esa velocidad. Mientras no haya datos suficientes, la pantalla MUST mostrar "calculando…" en vez de un número.

#### Scenario: Inicio de un paso
- **WHEN** un paso acaba de empezar y aún no completó ninguna unidad
- **THEN** la velocidad y el tiempo restante muestran "calculando…"

#### Scenario: Paso en marcha
- **WHEN** el paso lleva varias unidades completadas
- **THEN** se muestran la velocidad y el tiempo restante, y se actualizan al menos una vez por segundo

### Requirement: Salida sin terminal
Cuando la salida no es una terminal, el sistema SHALL escribir una línea por cambio de paso o de tramo, sin códigos de control y sin una línea por cuadro.

#### Scenario: Redirección a archivo
- **WHEN** se ejecuta con la salida redirigida a un archivo
- **THEN** el archivo contiene líneas como "tramo 2/5 · escalar con IA · 300 cuadros", y no contiene una línea por cada cuadro

### Requirement: Resumen final completo
Al terminar, el sistema SHALL mostrar por cada archivo procesado: modo (con modelo y dispositivo si es ai), filtro, resolución antes y después, tamaño y bitrate antes y después, tiempo con su reparto por paso, estimado contra real, y la ruta del resultado y del `.log` si existe. Con más de un archivo MUST mostrar una tabla compacta y los totales.

#### Scenario: Un video
- **WHEN** termina el procesamiento de un video con `--mode ai --filtro pelicula-fria --log`
- **THEN** la terminal muestra el modo, el filtro, `576x1024 → 1152x2048`, los tamaños, el reparto del tiempo, el estimado contra real y las rutas del video y del log

#### Scenario: Varios archivos
- **WHEN** termina una carpeta con 10 videos
- **THEN** se muestra una tabla con una fila por archivo (estado, resolución, tiempo) y los totales

#### Scenario: Tiempo de las vistas previas
- **WHEN** se usó `--filtro` sin valor
- **THEN** el tiempo total incluye la generación de las vistas previas, y el tiempo que el usuario tardó en elegir se muestra aparte

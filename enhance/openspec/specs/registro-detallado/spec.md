# registro-detallado Specification

## Purpose

Dejar, cuando el usuario lo pide, un registro detallado de cada archivo procesado para analizar en qué se va el tiempo y qué ajustar para ganar velocidad o calidad.

## Requirements

### Requirement: Archivo de log junto al resultado
Con `--log`, el sistema SHALL escribir para cada archivo procesado un archivo de texto `<nombre>.log` en la misma carpeta y con el mismo nombre base que el resultado. Sin `--log` MUST NOT crearse ese archivo.

#### Scenario: Con --log
- **WHEN** se procesa `video.mp4` con `--log`
- **THEN** junto a `enhanced/video.mp4` queda `enhanced/video.log`

#### Scenario: Sin --log
- **WHEN** se procesa sin `--log`
- **THEN** no se crea ningún `.log` junto a los resultados

### Requirement: Contenido del encabezado
El log SHALL empezar con: fecha y hora, la línea de comando completa, las opciones efectivas, las versiones de enhance (commit si está disponible), Python, ffmpeg, los binarios de IA usados y el nombre de la GPU Vulkan si la hay, y los datos del original: resolución, fps, duración, códecs, rotación, entrelazado, tamaño y bitrate.

#### Scenario: Encabezado completo
- **WHEN** se abre el log de un video procesado con `--mode ai`
- **THEN** el encabezado incluye las opciones, la versión de Real-ESRGAN y su modelo, la GPU y los datos del original

### Requirement: Línea de tiempo de pasos y comandos
El log SHALL registrar cada paso de cada tramo con su hora de inicio, duración, unidades procesadas y velocidad; y cada comando externo ejecutado con la línea de comando completa, su duración y su código de salida. Si un comando falla MUST incluirse la cola de su salida de error.

#### Scenario: Tramo escalado
- **WHEN** termina el tramo 3 de 5 en modo ai
- **THEN** el log contiene, para ese tramo, las líneas de "extraer cuadros", "escalar con IA" y "armar tramo", cada una con duración, cuadros y cuadros por segundo, y los comandos ffmpeg y realesrgan con su duración

#### Scenario: Comando que falla
- **WHEN** un comando externo termina con error
- **THEN** el log contiene el comando, su código de salida y las últimas líneas de su salida de error

### Requirement: Resumen para analizar
Al terminar un archivo, el log SHALL cerrar con un resumen que incluya: tiempo total; reparto del tiempo por tipo de paso (por ejemplo extraer, IA, codificar, unir) en segundos y porcentaje; velocidad efectiva en cuadros por segundo; tiempo estimado al inicio contra tiempo real; pico de espacio en disco de trabajo; y resolución, tamaño y bitrate antes y después.

#### Scenario: Resumen de un video
- **WHEN** termina un video procesado con `--log`
- **THEN** el resumen muestra qué porcentaje del tiempo se fue en el paso de IA y en la codificación, la estimación contra lo real y el tamaño antes y después

### Requirement: Corridas reanudadas y fallidas
Si un archivo se reanuda tras Ctrl+C, el sistema SHALL agregar al mismo log una sección nueva marcada como reanudación, sin borrar lo anterior. Si el archivo falla, el log MUST conservarse con el motivo del fallo.

#### Scenario: Reanudación
- **WHEN** se corta con Ctrl+C a mitad de un video con `--log` y se repite el comando
- **THEN** el log contiene la primera corrida, una marca de reanudación y la segunda corrida con los tramos que faltaban

#### Scenario: Fallo
- **WHEN** un archivo falla durante el procesamiento con `--log`
- **THEN** su log existe y termina con el motivo del fallo

### Requirement: Encabezado con las opciones efectivas
El encabezado del log SHALL mostrar solo las opciones que aplican al modo usado, más el filtro con su huella cuando hay uno.

#### Scenario: Modo ai con filtro
- **WHEN** se procesa con `--mode ai --filtro pelicula-fria --log`
- **THEN** el encabezado muestra `filtro=pelicula-fria` y su huella, y no muestra `preset` ni `stabilize`

### Requirement: Tramos reutilizados y reanudación
Cuando un archivo continúa trabajo de una corrida anterior, el log SHALL marcarlo como reanudación y anotar qué tramos se reutilizaron sin procesarlos de nuevo.

#### Scenario: Continuar tras Ctrl+C
- **WHEN** una corrida con `--log` se cortó después de 2 tramos y se repite el mismo comando
- **THEN** el log conserva la corrida anterior, agrega la marca de reanudación y anota "tramos 1–2 reutilizados"

### Requirement: Registro de diagnóstico con --debug
Con `--debug`, el sistema SHALL escribir `<nombre>.debug.log` junto al resultado, con una sección por componente (entorno, tramos, ia, filtro, estabilizacion, recomendacion, arranque, fps, codificador) y una sección final de sugerencias derivadas de los números. Sin `--debug` MUST NOT crearse ese archivo ni medirse nada extra que cueste tiempo.

#### Scenario: Diagnóstico de una corrida lenta
- **WHEN** se procesa un video con `--mode ai --debug`
- **THEN** el `.debug.log` muestra la latencia por cuadro de la IA, cuánto esperó a la decodificación y a la codificación, el plan de tramos, y al menos una sugerencia concreta

#### Scenario: Sin --debug
- **WHEN** se procesa sin `--debug`
- **THEN** no se crea `.debug.log` y el tiempo es el mismo que antes

#### Scenario: Componente no usado
- **WHEN** no se usa estabilización
- **THEN** la sección `[estabilizacion]` dice "no se usó"

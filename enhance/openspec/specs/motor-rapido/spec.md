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
La tubería MUST NOT quedar colgada: cada hilo MUST respetar el evento de aborto, el vigilante MUST abortar por cancelación, por un hijo que sale mal y por falta de avance, y la espera de cada cuadro de inferencia MUST tener un tope. El límite de falta de avance SHALL ser adaptativo: el máximo fijo (120 s o `ENHANCE_STALL_SECONDS`) hasta medir 10 cuadros y después 50 veces el mayor intervalo reciente entre cuadros, entre 30 s y ese máximo.

#### Scenario: Proceso hijo muere
- **WHEN** un ffmpeg termina con error
- **THEN** el tramo aborta con el stderr en el mensaje y sin procesos huérfanos

#### Scenario: Ctrl+C
- **WHEN** el usuario cancela
- **THEN** los tramos completos se conservan y no quedan procesos vivos

#### Scenario: Cuadros rápidos y luego bloqueo
- **WHEN** el avance era de unos 0,3 s por cuadro y se detiene
- **THEN** el vigilante aborta a los 30 s en vez de a los 120 s

#### Scenario: Máquina lenta
- **WHEN** los cuadros tardan 4 s cada uno
- **THEN** el límite sube a 120 s (el máximo) y no aborta antes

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

### Requirement: Sin filtros Vulkan en el motor rápido
El motor rápido MUST NOT ejecutar filtros Vulkan (`nlmeans_vulkan`, `libplacebo`) en el ffmpeg de CPU, porque la iGPU la usa OpenVINO. La reducción de ruido `calidad: alta` SHALL usar `nlmeans` de CPU con ventana de búsqueda 5 y el quitar bandas SHALL usar `deband` de CPU.

#### Scenario: Filtro con reducción de ruido alta
- **WHEN** se procesa con `--mode ai --filtro sobrio`
- **THEN** el comando de P1 contiene `nlmeans=` y no contiene `vulkan` ni `libplacebo`, y no inicia dispositivo Vulkan

### Requirement: Reintento automático de tramos
Un tramo que falla por error de tubería, de inferencia o por falta de avance MUST reintentarse una vez antes de fallar el archivo, y antes del reintento el motor de IA SHALL recuperarse (recompilar el modelo en la GPU). Una cancelación del usuario MUST NOT reintentarse.

#### Scenario: Fallo puntual de la GPU
- **WHEN** la inferencia de un tramo lanza un error y el segundo intento funciona
- **THEN** el tramo se completa, se avisa del reintento y el archivo termina sin error

#### Scenario: Falla dos veces
- **WHEN** el segundo intento también falla
- **THEN** el archivo falla con el mensaje del último intento

### Requirement: Tramos adaptados a la duración
El motor rápido SHALL elegir la duración de los tramos según la duración del video, de modo que haya al menos 4 tramos cuando el video dura 12 s o más, con tramos de entre 3 y 15 s. Los videos de menos de 12 s MUST dividirse en tramos de al menos 3 s.

#### Scenario: Video corto
- **WHEN** se procesa un video de 15,7 s con el motor rápido
- **THEN** se divide en al menos 4 tramos y dos se procesan en paralelo

#### Scenario: Video largo
- **WHEN** se procesa un video de 10 min
- **THEN** los tramos duran 15 s, como hasta ahora

#### Scenario: Reanudación
- **WHEN** se corta con Ctrl+C y se repite el mismo comando
- **THEN** los tramos terminados se reutilizan

### Requirement: Arranque rápido
El sistema SHALL generar las vistas previas de los filtros en paralelo y adelantar el análisis de estabilización y la carga del modelo de IA mientras el usuario elige el filtro. El resultado final MUST ser idéntico al de hacerlo en secuencia.

#### Scenario: Vistas previas
- **WHEN** se generan las vistas previas de 24 filtros
- **THEN** tardan claramente menos que en secuencia (objetivo: unos 8 s o menos en esta laptop)

#### Scenario: Trabajo adelantado
- **WHEN** el usuario tarda en elegir el filtro
- **THEN** al elegir, la IA empieza sin esperar el análisis de movimiento

### Requirement: Más cuadros por segundo en el motor rápido
Con `--fps N` mayor que los fps del original, el motor rápido SHALL interpolar en cada tramo a la resolución original antes de la IA, sin pasar al camino clásico. La duración y el audio MUST conservarse, y `--dry-run` MUST mostrar el tiempo estimado incluyendo la interpolación.

#### Scenario: 60 fps en un video corto
- **WHEN** se procesa `end.mp4` (29,7 fps) con `--mode ai --fps 60`
- **THEN** la salida tiene 60 fps, la misma duración y audio, y el tiempo total es mucho menor que el del camino clásico

#### Scenario: Estimación
- **WHEN** se pasa `--fps 60 --dry-run`
- **THEN** el plan muestra el tiempo total con la interpolación incluida

### Requirement: Menos ruido y parpadeo en video
El motor rápido SHALL aplicar una reducción de ruido temporal ligera antes de la IA y una estabilización temporal de la salida en zonas quietas, de modo que el parpadeo medido en zonas quietas baje respecto de la versión anterior sin estelas visibles en movimiento.

#### Scenario: Zonas quietas
- **WHEN** se procesa `ejemplo-video.mp4` con `--model calidad`
- **THEN** el parpadeo medido en el cielo y en zonas fijas es menor que antes

#### Scenario: Movimiento rápido
- **WHEN** se procesa un video de baile
- **THEN** los brazos y las piernas no muestran estelas

### Requirement: Robustez ante la GPU integrada
El motor SHALL ejecutar la IA de un solo tramo a la vez, SHALL dividir en `calidad` los cuadros grandes en tiles solapados sin costuras visibles y, ante una inferencia que no responde, SHALL reiniciarse en un proceso nuevo que continúa desde el último tramo terminado, hasta 2 veces. El proceso SHALL terminar siempre después de un fallo.

#### Scenario: Cuelgue de la GPU
- **WHEN** una inferencia no responde
- **THEN** la corrida se reinicia sin repetir los tramos terminados

#### Scenario: Cuelgues repetidos
- **WHEN** la GPU se cuelga por tercera vez
- **THEN** el archivo queda como fallido y el proceso termina con código de error

### Requirement: Modo calidad sin sobre-suavizado
En el modo `calidad`, el motor SHALL conservar el detalle fino del original (gotas, bruma, textura de piel y tela): sin reducción de ruido previa por defecto, con estabilización de la salida suave, con mezcla de IA moderada y con transferencia de detalle.

#### Scenario: Agua en una fuente nocturna
- **WHEN** se procesa un video nocturno de una fuente de agua con `--model calidad`
- **THEN** el chorro conserva la textura de gotas y bruma, y no queda como una superficie lisa

### Requirement: Remuestreo de la estabilización según el modo
Con la estabilización activa, el motor SHALL remuestrear con interpolación bicúbica en el modo `calidad` y MAY usar bilineal en `rapido`, donde la IA ve la entrada reducida y la diferencia no se aprecia.

#### Scenario: Video estabilizado en modo calidad
- **WHEN** se procesa un video con `--model calidad` y `--estabilizar suave`
- **THEN** el filtro de estabilización de cada segmento usa `interpol=bicubic`

#### Scenario: Video estabilizado en modo rápido
- **WHEN** se procesa un video con `--model rapido` y estabilización, sin `--fps`
- **THEN** el filtro de estabilización de cada segmento usa `interpol=bilinear`

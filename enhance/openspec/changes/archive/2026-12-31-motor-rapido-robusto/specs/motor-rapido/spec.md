## ADDED Requirements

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

## MODIFIED Requirements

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

# interpolacion-de-cuadros Specification

## Purpose

TBD - created by archiving change interpolacion-fps. Update Purpose after archive.

## Requirements

### Requirement: Aumento de fps con --fps
Cuando el usuario indica `--fps N` y el video tiene una tasa de origen menor que N, el sistema MUST producir un video de salida con tasa N, con cuadros intermedios generados por interpolación, aplicado después del modo elegido (`clean` o `ai`). La razón N / fps de origen MAY ser no entera.

#### Scenario: Duplicar la tasa
- **WHEN** se procesa un video de 2 s a 30 fps con `--fps 60`
- **THEN** el resultado dura 2 s (±1 cuadro de salida), reporta 60 fps y tiene 120 ± 2 cuadros

#### Scenario: Razón no entera
- **WHEN** se procesa un video de 10 s a 25 fps con `--fps 60`
- **THEN** el resultado reporta 60 fps y tiene 600 cuadros con tolerancia de ±1 por cada tramo de procesamiento

#### Scenario: Combinado con el modo IA
- **WHEN** se usa `--mode ai --scale 2 --fps 60` sobre un video de 30 fps
- **THEN** el resultado tiene la resolución escalada y 60 fps

### Requirement: Omisión cuando no hay que interpolar
Si N es menor o igual a la tasa de origen del archivo, el sistema MUST omitir la etapa para ese archivo, avisar el motivo en español y conservar el resultado de las etapas anteriores sin tratarlo como fallo.

#### Scenario: Objetivo menor o igual al origen
- **WHEN** se usa `--fps 30` sobre un video de 30 fps, o `--fps 24` sobre uno de 30 fps
- **THEN** el archivo se procesa con el resto de la cadena, la tasa no cambia, se muestra un aviso y el archivo no queda marcado como fallido

#### Scenario: Un archivo omitido no detiene a los demás
- **WHEN** una carpeta mezcla un video de 24 fps y uno de 60 fps con `--fps 48`
- **THEN** el de 24 fps se interpola a 48 fps y el de 60 fps se omite con aviso

### Requirement: Límite y validación de N
El sistema MUST limitar N a 120, avisando cuando lo ajuste, y MUST rechazar valores menores que 1 con un mensaje claro en español sin procesar ningún archivo. La etapa misma MUST fallar con un error claro si recibe un valor fuera de rango.

#### Scenario: N por encima del límite
- **WHEN** se usa `--fps 240` sobre un video de 30 fps
- **THEN** la salida es de 120 fps y se avisa que se limitó a 120

#### Scenario: N inválido
- **WHEN** se usa `--fps 0` o `--fps -5`
- **THEN** el programa termina con un error en español y no se procesa ningún archivo

### Requirement: Solo videos
La etapa MUST aceptar únicamente videos. Las imágenes MUST pasar sin cambios por esta etapa aunque se indique `--fps`.

#### Scenario: Imagen con --fps
- **WHEN** se procesa una foto con `--fps 60`
- **THEN** la foto se mejora con el modo elegido y no se interpola ni se avisa de error

### Requirement: Continuidad entre tramos
Como el video se procesa por tramos, el sistema MUST generar los cuadros de cada frontera usando el cuadro vecino del tramo siguiente, de modo que no haya tirones ni cuadros repetidos o faltantes en la unión. El conteo total de cuadros MUST ser igual a la duración por N con un máximo de ±1 cuadro por tramo.

#### Scenario: Video de varios tramos
- **WHEN** se interpola un video de 35 s a 30 fps con `--fps 60`
- **THEN** el resultado tiene 2100 cuadros con tolerancia de ±4 (cuatro tramos), y el espaciado temporal entre cuadros es uniforme también en las fronteras

#### Scenario: Último tramo
- **WHEN** el último tramo es más corto que los demás
- **THEN** el video termina en la misma marca de tiempo que el original, sin cuadros de más

### Requirement: Audio, metadatos y sincronía
El resultado MUST conservar el audio original y los metadatos, y su duración MUST coincidir con la del original con diferencia máxima de un cuadro de salida.

#### Scenario: Video con audio
- **WHEN** se interpola un video con audio
- **THEN** el audio del resultado es el del original y la diferencia de duración con el original es menor o igual a 1/N s

### Requirement: Avance a medio archivo
El sistema MUST reutilizar los tramos ya interpolados si el proceso se interrumpe (Ctrl+C) y se repite el comando, sin repetir el trabajo de esos tramos.

#### Scenario: Continuar tras Ctrl+C
- **WHEN** se interrumpe la interpolación de un video largo y se repite el comando
- **THEN** solo se procesan los tramos pendientes y el resultado final es equivalente al de una corrida sin interrupción

### Requirement: Progreso y errores comprensibles
La etapa MUST reportar su avance con la etiqueta "interpolando cuadros" y fracción 0..1, y MUST ofrecer un estimado de costo (para `--dry-run`) proporcional a cuadros por megapíxeles. Si falta el binario o el modelo, o falla RIFE, MUST informar un error en español que indique cómo resolverlo.

#### Scenario: Avance visible
- **WHEN** la etapa corre sobre un video
- **THEN** la pantalla muestra "interpolando cuadros" con un porcentaje que crece de 0 a 100 %

#### Scenario: Falta RIFE
- **WHEN** no está instalado el binario o el modelo `rife-v4.6`
- **THEN** el archivo falla con un mensaje en español que sugiere ejecutar `./install.sh` o `enhance.py doctor`

### Requirement: Limitación conocida en cortes de escena
La documentación MUST declarar que en cortes de escena abruptos pueden aparecer fantasmas de uno o pocos cuadros; la v1 no los detecta.

#### Scenario: README
- **WHEN** el usuario lee la sección "Más cuadros por segundo" del README
- **THEN** encuentra esta limitación y las reglas de omisión y límite de N

### Requirement: Configuración de GPU calibrada y estimación medida
El sistema SHALL ejecutar RIFE con los hilos guardados por el benchmark (por defecto `1:2:2`) y estimar su costo con la velocidad medida en corridas anteriores cuando exista, o la constante por defecto si no.

#### Scenario: Con calibración
- **WHEN** la calibración guarda hilos `2:4:2` para RIFE
- **THEN** el comando de RIFE lleva `-j 2:4:2`

#### Scenario: Sin calibración
- **WHEN** no hay calibración
- **THEN** el comando lleva `-j 1:2:2` y la estimación usa la constante por defecto

# ajuste-de-gpu Specification

## Purpose

TBD - created by archiving change ajuste-gpu. Update Purpose after archive.

## Requirements

### Requirement: Subcomando benchmark
`uv run enhance.py benchmark [video]` SHALL medir Real-ESRGAN, y RIFE si está instalado, sobre 30 cuadros reales del video indicado (o un clip sintético si no se indica) con distintos tamaños de tile y distribuciones de hilos, y SHALL mostrar en una tabla en español los fps de cada configuración y la elegida. MUST NOT modificar el video de entrada.

#### Scenario: Con un video
- **WHEN** el usuario ejecuta `enhance.py benchmark video.mp4`
- **THEN** se muestra una tabla con una fila por configuración probada y sus fps, se marca la mejor y se informa la ganancia contra la configuración por defecto

#### Scenario: Sin video
- **WHEN** el usuario ejecuta `enhance.py benchmark` sin argumentos
- **THEN** la medición usa un clip sintético generado con ffmpeg

#### Scenario: Herramienta ausente
- **WHEN** Real-ESRGAN no está instalado
- **THEN** se informa en español con `./install.sh` y el código de salida es distinto de 0

#### Scenario: Configuración que falla
- **WHEN** una configuración termina con error (p. ej. memoria insuficiente)
- **THEN** aparece como fallida en la tabla y no puede ser la elegida

### Requirement: Elección de la mejor configuración
El benchmark SHALL elegir la configuración con más fps, salvo que no supere por más de 10 % a la configuración por defecto, en cuyo caso MUST conservar la de por defecto.

#### Scenario: Diferencia dentro del ruido
- **WHEN** la mejor configuración supera a la de por defecto por 5 %
- **THEN** se guarda la configuración por defecto

#### Scenario: Mejora real
- **WHEN** la mejor configuración supera a la de por defecto por 25 %
- **THEN** se guarda la mejor y se informa la ganancia

### Requirement: Archivo de calibración
El sistema SHALL guardar la configuración elegida, las velocidades medidas y la fecha en `~/.config/enhance/calibracion.json` (o `$XDG_CONFIG_HOME/enhance/`, o la ruta de `ENHANCE_CALIBRATION`), con escritura atómica. Un archivo ausente, corrupto o de otra versión MUST tratarse como si no hubiera calibración.

#### Scenario: Archivo corrupto
- **WHEN** el archivo contiene JSON inválido
- **THEN** las etapas usan los valores por defecto y no fallan

### Requirement: Aprendizaje de velocidades
Al terminar una etapa de `upscale` o `interpolate` que procesó al menos 10 cuadros, el sistema SHALL guardar su velocidad medida (segundos por megapíxel-cuadro de la etapa completa) por etapa, modelo, escala y megapíxeles, combinándola con la anterior mediante media móvil exponencial. Las etapas fallidas o canceladas MUST NOT registrar nada.

#### Scenario: Primera corrida real
- **WHEN** termina un upscale de 150 cuadros sin velocidad guardada para ese caso
- **THEN** el archivo contiene la velocidad medida para esa clave

#### Scenario: Corrida cancelada
- **WHEN** el usuario cancela con Ctrl+C
- **THEN** el archivo de calibración no cambia

### Requirement: Estimación calibrada con respaldo
`weight()` de `upscale` e `interpolate` SHALL usar la velocidad medida de la cubeta de megapíxeles exacta o, si no existe, de la más cercana dentro de un factor 3, y las constantes actuales en cualquier otro caso.

#### Scenario: Sin calibración
- **WHEN** no hay archivo de calibración
- **THEN** la estimación es idéntica a la de las constantes actuales

#### Scenario: Con velocidad medida
- **WHEN** hay una velocidad medida para el modelo, escala y megapíxeles del archivo
- **THEN** la estimación es cuadros × megapíxeles × esa velocidad

## ADDED Requirements

### Requirement: Configuración de GPU calibrada
El sistema SHALL ejecutar Real-ESRGAN con los hilos (`-j`) y, si el modelo es el medido, el tile (`-t`) guardados por el benchmark; sin calibración MUST usar `-j 1:2:2 -t 0`.

#### Scenario: Con calibración
- **WHEN** la calibración guarda hilos `2:2:2` y tile `256` para el modelo `fast`
- **THEN** el comando de Real-ESRGAN lleva `-j 2:2:2 -t 256`

#### Scenario: Otro modelo
- **WHEN** se usa el modelo `quality` y la calibración se midió con `fast`
- **THEN** el comando usa los hilos calibrados y `-t 0`

#### Scenario: Sin calibración
- **WHEN** no existe archivo de calibración
- **THEN** el comando lleva `-j 1:2:2 -t 0`

## MODIFIED Requirements

### Requirement: Estimación de costo
El sistema SHALL estimar el costo de cada archivo en función de los cuadros, los megapíxeles y el modelo, para el plan de `--dry-run` y la barra global, usando la velocidad medida en corridas anteriores cuando exista y las constantes por defecto si no.

#### Scenario: Más cuadros, más costo
- **WHEN** se comparan dos videos de igual resolución y modelo, uno con el doble de cuadros
- **THEN** el costo estimado del segundo es el doble

#### Scenario: Modelo de calidad más caro
- **WHEN** se compara el mismo archivo con `quality` y con `fast` sin calibración
- **THEN** el costo estimado con `quality` es mayor

#### Scenario: Velocidad medida
- **WHEN** existe una velocidad medida para ese modelo, escala y megapíxeles
- **THEN** el costo estimado usa esa velocidad

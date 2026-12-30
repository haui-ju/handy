## ADDED Requirements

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

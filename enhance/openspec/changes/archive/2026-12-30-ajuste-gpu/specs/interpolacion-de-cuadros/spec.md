## ADDED Requirements

### Requirement: Configuración de GPU calibrada y estimación medida
El sistema SHALL ejecutar RIFE con los hilos guardados por el benchmark (por defecto `1:2:2`) y estimar su costo con la velocidad medida en corridas anteriores cuando exista, o la constante por defecto si no.

#### Scenario: Con calibración
- **WHEN** la calibración guarda hilos `2:4:2` para RIFE
- **THEN** el comando de RIFE lleva `-j 2:4:2`

#### Scenario: Sin calibración
- **WHEN** no hay calibración
- **THEN** el comando lleva `-j 1:2:2` y la estimación usa la constante por defecto

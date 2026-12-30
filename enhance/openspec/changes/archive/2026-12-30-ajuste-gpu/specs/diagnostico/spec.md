## ADDED Requirements

### Requirement: Estado de la calibración
El diagnóstico SHALL incluir una fila "Calibración de GPU" con ✓, la fecha del benchmark y la configuración elegida cuando existe calibración, o ! sugiriendo `enhance.py benchmark` cuando no existe. Esta fila MUST NOT afectar los modos disponibles ni el código de salida.

#### Scenario: Con calibración
- **WHEN** existe un archivo de calibración válido
- **THEN** la fila muestra ✓ con la fecha y los hilos y tile elegidos

#### Scenario: Sin calibración
- **WHEN** no existe
- **THEN** la fila muestra ! con `enhance.py benchmark` y el código de salida no cambia

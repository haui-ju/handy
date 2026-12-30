# Spec Delta

## ADDED Requirements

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

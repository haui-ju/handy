# Spec Delta

## ADDED Requirements

### Requirement: Orden por familia tonal
Los filtros SHALL ordenarse por familia en este orden fijo: original, natural, luminosa, fria, neutra, intensa, calida, cine, suave, estilizada, bn. Dentro de cada familia se ordenan por `orden` y luego por nombre. `normal` MUST ir primero, los de la familia `bn` MUST ir al final, y un filtro sin familia MUST ir justo antes de `bn`. Ese orden MUST usarse en la terminal, en las vistas previas, en el editor y en `--help`.

#### Scenario: Blanco y negro al final
- **WHEN** se listan los filtros incluidos
- **THEN** `normal` es el 1, y `bn-clasico`, `bn-contraste` y `bn-dramatico` son los últimos

#### Scenario: Vecinos parecidos
- **WHEN** se abre el mosaico de vistas previas
- **THEN** los filtros fríos aparecen juntos, los cálidos juntos y los de cine juntos

#### Scenario: Filtro del usuario sin familia
- **WHEN** el usuario crea `mio.yaml` sin `familia`
- **THEN** `mio` aparece justo antes de los filtros de blanco y negro

# Spec Delta

## ADDED Requirements

### Requirement: Filtros recomendados según el video
Al generar las vistas previas, el sistema SHALL analizar los cuadros elegidos y recomendar 3 filtros con un motivo breve. Los recomendados MUST destacarse en la lista de la terminal y en el mosaico, sin cambiar la elección por defecto.

#### Scenario: Video oscuro y apagado
- **WHEN** los cuadros tienen luminosidad media baja y poca saturación
- **THEN** se recomiendan filtros luminosos o vívidos, con el motivo "video oscuro y apagado"

#### Scenario: Tinte cálido de interior
- **WHEN** los cuadros tienen un tinte amarillo fuerte
- **THEN** se recomiendan filtros que neutralizan o enfrían el color

#### Scenario: La elección sigue siendo del usuario
- **WHEN** el usuario pulsa Enter sin escribir nada
- **THEN** se usa `normal`, aunque haya recomendados

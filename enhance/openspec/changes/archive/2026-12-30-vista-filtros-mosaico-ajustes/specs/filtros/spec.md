# Spec Delta

## ADDED Requirements

### Requirement: Presentación ajustada del mosaico
El mosaico SHALL abrir con los 3 cuadros marcados, mostrar las imágenes sin espacios entre sí y con su proporción natural, sin recorte, y etiquetar cada imagen solo con el número y el nombre del filtro sobre un fondo casi opaco.

#### Scenario: Vista inicial
- **WHEN** se abre la página con 14 filtros
- **THEN** están marcados Cuadro 1, 2 y 3, se ven 42 imágenes pegadas sin espacios y cada una tiene una etiqueta como `14 vivido`

#### Scenario: Proporción respetada
- **WHEN** las vistas previas son verticales (9:16)
- **THEN** las celdas son verticales con la misma proporción, sin recorte ni deformación

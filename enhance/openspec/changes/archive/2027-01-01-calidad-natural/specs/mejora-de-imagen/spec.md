# Spec Delta

## ADDED Requirements

### Requirement: Limpieza proporcional y textura natural en fotos
La herramienta de imagen SHALL ajustar la limpieza de bloques de JPEG a la compresión real del archivo y MUST conservar la textura natural del original mediante una transferencia de detalle, de modo que las superficies (piedra, madera, tela) no queden lisas ni con aspecto pintado.

#### Scenario: JPEG de calidad alta
- **WHEN** se procesa una foto JPEG de calidad alta con bloques leves
- **THEN** la limpieza es suave o nula, y la textura de las superficies se conserva

#### Scenario: JPEG muy comprimido
- **WHEN** se procesa una foto JPEG con bloques fuertes
- **THEN** los bloques desaparecen sin que las superficies queden planas

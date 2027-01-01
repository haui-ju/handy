# Spec Delta

## ADDED Requirements

### Requirement: Modo calidad sin sobre-suavizado
En el modo `calidad`, el motor SHALL conservar el detalle fino del original (gotas, bruma, textura de piel y tela): sin reducción de ruido previa por defecto, con estabilización de la salida suave, con mezcla de IA moderada y con transferencia de detalle.

#### Scenario: Agua en una fuente nocturna
- **WHEN** se procesa un video nocturno de una fuente de agua con `--model calidad`
- **THEN** el chorro conserva la textura de gotas y bruma, y no queda como una superficie lisa

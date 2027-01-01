# Spec Delta

## ADDED Requirements

### Requirement: Remuestreo de la estabilización según el modo
Con la estabilización activa, el motor SHALL remuestrear con interpolación bicúbica en el modo `calidad` y MAY usar bilineal en `rapido`, donde la IA ve la entrada reducida y la diferencia no se aprecia.

#### Scenario: Video estabilizado en modo calidad
- **WHEN** se procesa un video con `--model calidad` y `--estabilizar suave`
- **THEN** el filtro de estabilización de cada segmento usa `interpol=bicubic`

#### Scenario: Video estabilizado en modo rápido
- **WHEN** se procesa un video con `--model rapido` y estabilización, sin `--fps`
- **THEN** el filtro de estabilización de cada segmento usa `interpol=bilinear`

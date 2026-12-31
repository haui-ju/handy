# Spec Delta

## ADDED Requirements

### Requirement: Más cuadros por segundo en el motor rápido
Con `--fps N` mayor que los fps del original, el motor rápido SHALL interpolar en cada tramo a la resolución original antes de la IA, sin pasar al camino clásico. La duración y el audio MUST conservarse, y `--dry-run` MUST mostrar el tiempo estimado incluyendo la interpolación.

#### Scenario: 60 fps en un video corto
- **WHEN** se procesa `end.mp4` (29,7 fps) con `--mode ai --fps 60`
- **THEN** la salida tiene 60 fps, la misma duración y audio, y el tiempo total es mucho menor que el del camino clásico

#### Scenario: Estimación
- **WHEN** se pasa `--fps 60 --dry-run`
- **THEN** el plan muestra el tiempo total con la interpolación incluida

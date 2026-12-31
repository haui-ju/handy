# Spec Delta

## ADDED Requirements

### Requirement: Tope de zoom de la estabilización
Si la intensidad de estabilización elegida necesita un zoom mayor que el tope (8 % por defecto, ajustable con `--estabilizar-zoom-max`), el sistema SHALL bajar a la intensidad inmediatamente más suave hasta respetar el tope y MUST avisarlo en la terminal y en el log con la intensidad y el zoom finales.

#### Scenario: Video con paneos fuertes
- **WHEN** se procesa `end.mp4` con `--estabilizar normal` y `normal` necesita 19 % de zoom
- **THEN** se usa una intensidad más suave con zoom de 8 % o menos, y el aviso dice cuál se usó

#### Scenario: Sin tope
- **WHEN** se pasa `--estabilizar-zoom-max 30`
- **THEN** se usa la intensidad pedida aunque el zoom sea alto

#### Scenario: Ni suave cumple
- **WHEN** incluso `suave` supera el tope
- **THEN** se usa `suave` y se avisa del zoom real

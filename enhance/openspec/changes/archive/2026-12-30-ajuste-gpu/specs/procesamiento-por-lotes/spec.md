## ADDED Requirements

### Requirement: Origen de la estimación en el plan
El plan de `--dry-run` SHALL indicar, cuando incluye etapas de IA, si la estimación está calibrada con velocidades medidas en esta máquina o usa los valores por defecto, y en ese caso MUST sugerir `enhance.py benchmark`.

#### Scenario: Estimación calibrada
- **WHEN** existe velocidad medida para las etapas del plan
- **THEN** bajo la tabla aparece una nota que dice que la estimación está calibrada

#### Scenario: Estimación por defecto
- **WHEN** no hay velocidad medida
- **THEN** la nota dice que usa valores por defecto y sugiere `enhance.py benchmark`

#### Scenario: Sin etapas de IA
- **WHEN** el plan es del modo clean sin `--fps`
- **THEN** no aparece ninguna nota

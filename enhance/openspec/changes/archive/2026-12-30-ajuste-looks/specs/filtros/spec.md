# Spec Delta

## ADDED Requirements

### Requirement: Looks con normalización y carácter
Los looks de color incluidos SHALL partir de una normalización (niveles automáticos) y MUST NOT verse lechosos sobre video de celular con poco contraste: la luminancia del 2 % más oscuro del resultado MUST quedar por debajo de 0,12 en escala 0–1, salvo en `mate-pastel`, cuyo negro levantado es intencional (máximo 0,18). `hora-dorada` MUST desplazar el balance hacia el amarillo-naranja en las luces y `cine` MUST separar sombras frías y luces cálidas de forma medible.

#### Scenario: Sin lechosidad
- **WHEN** se aplican los looks de color a 3 cuadros del video de muestra
- **THEN** el percentil 2 de luminancia de cada resultado cumple el límite

#### Scenario: Cine separa sombras y luces
- **WHEN** se aplica `cine`
- **THEN** en las sombras la relación azul/rojo sube y en las luces baja, respecto del original

# Spec Delta

## ADDED Requirements

### Requirement: Arranque rápido
El sistema SHALL generar las vistas previas de los filtros en paralelo y adelantar el análisis de estabilización y la carga del modelo de IA mientras el usuario elige el filtro. El resultado final MUST ser idéntico al de hacerlo en secuencia.

#### Scenario: Vistas previas
- **WHEN** se generan las vistas previas de 24 filtros
- **THEN** tardan claramente menos que en secuencia (objetivo: unos 8 s o menos en esta laptop)

#### Scenario: Trabajo adelantado
- **WHEN** el usuario tarda en elegir el filtro
- **THEN** al elegir, la IA empieza sin esperar el análisis de movimiento

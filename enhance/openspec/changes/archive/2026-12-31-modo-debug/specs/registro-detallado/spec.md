# Spec Delta

## ADDED Requirements

### Requirement: Registro de diagnóstico con --debug
Con `--debug`, el sistema SHALL escribir `<nombre>.debug.log` junto al resultado, con una sección por componente (entorno, tramos, ia, filtro, estabilizacion, recomendacion, arranque, fps, codificador) y una sección final de sugerencias derivadas de los números. Sin `--debug` MUST NOT crearse ese archivo ni medirse nada extra que cueste tiempo.

#### Scenario: Diagnóstico de una corrida lenta
- **WHEN** se procesa un video con `--mode ai --debug`
- **THEN** el `.debug.log` muestra la latencia por cuadro de la IA, cuánto esperó a la decodificación y a la codificación, el plan de tramos, y al menos una sugerencia concreta

#### Scenario: Sin --debug
- **WHEN** se procesa sin `--debug`
- **THEN** no se crea `.debug.log` y el tiempo es el mismo que antes

#### Scenario: Componente no usado
- **WHEN** no se usa estabilización
- **THEN** la sección `[estabilizacion]` dice "no se usó"

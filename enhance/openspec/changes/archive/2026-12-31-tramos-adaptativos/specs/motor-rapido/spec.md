# Spec Delta

## ADDED Requirements

### Requirement: Tramos adaptados a la duración
El motor rápido SHALL elegir la duración de los tramos según la duración del video, de modo que haya al menos 4 tramos cuando el video dura 12 s o más, con tramos de entre 3 y 15 s. Los videos de menos de 12 s MUST dividirse en tramos de al menos 3 s.

#### Scenario: Video corto
- **WHEN** se procesa un video de 15,7 s con el motor rápido
- **THEN** se divide en al menos 4 tramos y dos se procesan en paralelo

#### Scenario: Video largo
- **WHEN** se procesa un video de 10 min
- **THEN** los tramos duran 15 s, como hasta ahora

#### Scenario: Reanudación
- **WHEN** se corta con Ctrl+C y se repite el mismo comando
- **THEN** los tramos terminados se reutilizan

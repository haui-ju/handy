# Spec Delta

## ADDED Requirements

### Requirement: Menos ruido y parpadeo en video
El motor rápido SHALL aplicar una reducción de ruido temporal ligera antes de la IA y una estabilización temporal de la salida en zonas quietas, de modo que el parpadeo medido en zonas quietas baje respecto de la versión anterior sin estelas visibles en movimiento.

#### Scenario: Zonas quietas
- **WHEN** se procesa `ejemplo-video.mp4` con `--model calidad`
- **THEN** el parpadeo medido en el cielo y en zonas fijas es menor que antes

#### Scenario: Movimiento rápido
- **WHEN** se procesa un video de baile
- **THEN** los brazos y las piernas no muestran estelas

### Requirement: Robustez ante la GPU integrada
El motor SHALL ejecutar la IA de un solo tramo a la vez, SHALL dividir en `calidad` los cuadros grandes en tiles solapados sin costuras visibles y, ante una inferencia que no responde, SHALL reiniciarse en un proceso nuevo que continúa desde el último tramo terminado, hasta 2 veces. El proceso SHALL terminar siempre después de un fallo.

#### Scenario: Cuelgue de la GPU
- **WHEN** una inferencia no responde
- **THEN** la corrida se reinicia sin repetir los tramos terminados

#### Scenario: Cuelgues repetidos
- **WHEN** la GPU se cuelga por tercera vez
- **THEN** el archivo queda como fallido y el proceso termina con código de error

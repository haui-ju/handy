# Spec Delta

## ADDED Requirements

### Requirement: Filtro sin pasada extra de codificación
Cuando la cadena tiene una etapa que codifica el video (clean, o una etapa por tramos), el sistema SHALL aplicar el filtro dentro de esa codificación y MUST NOT agregar una pasada aparte que decodifique y vuelva a codificar el video completo. El resultado final MUST codificarse una sola vez después de la etapa de mejora.

#### Scenario: Modo ai con filtro
- **WHEN** se procesa un video con `--mode ai --filtro invierno --log`
- **THEN** el log no tiene un paso "aplicando filtro" sobre el video completo, y el tiempo total baja respecto de la versión anterior

#### Scenario: Modo clean con filtro
- **WHEN** se procesa un video con `--preset light --filtro cine`
- **THEN** hay una sola pasada de ffmpeg sobre el video, que limpia y aplica el filtro

### Requirement: Corrección técnica antes de la mejora
La parte de corrección técnica del filtro (balance de blancos y niveles medidos, antiparpadeo, quitar bloques, tinte por zonas y reducción de ruido) SHALL aplicarse a los cuadros antes del escalado con IA o la interpolación, y el look después. La medición automática MUST hacerse sobre el archivo original.

#### Scenario: La IA recibe cuadros corregidos
- **WHEN** se procesa con `--mode ai` y un filtro con `quitar_bloques: suave` y reducción de ruido
- **THEN** los cuadros que recibe Real-ESRGAN ya tienen esas correcciones aplicadas

#### Scenario: Mismo aspecto que antes
- **WHEN** se procesa el mismo video con el mismo filtro antes y después de este cambio
- **THEN** el color y la luz del resultado son equivalentes (diferencia media de luminancia y color menor al 3 %)

## ADDED Requirements

### Requirement: Color puntual horneado en un LUT
Al procesar video, el sistema SHALL hornear una vez en un HaldCLUT de 16 bit las operaciones de color que dependen solo del color de cada píxel y aplicarlas con `haldclut=interp=tetrahedral`, conservando el orden del grafo. Las operaciones espaciales, temporales o dependientes de la posición MUST seguir como filtros vivos. El resultado MUST ser visualmente idéntico a la cadena viva (PSNR de al menos 40 dB).

#### Scenario: Bloque puntual horneado
- **WHEN** se aplica un filtro con dos o más operaciones puntuales a un video
- **THEN** el comando de ffmpeg lee un LUT horneado con `haldclut` en lugar de repetir cada operación puntual

#### Scenario: Viñeta y blanco y negro siguen vivos
- **WHEN** el filtro tiene viñeta o blanco y negro
- **THEN** esas operaciones se aplican después del LUT, en su orden original

### Requirement: Caché del LUT por valores
El LUT horneado MUST guardarse en el directorio de trabajo del archivo con una clave derivada de la cadena puntual (que incluye el grado y los valores medidos) y del archivo LUT del usuario. Cambiar el filtro, un valor medido o el LUT del usuario MUST producir otra clave; repetir el mismo comando MUST reutilizar el archivo.

#### Scenario: Reutilización
- **WHEN** se repite el comando con el mismo filtro y los mismos valores medidos
- **THEN** no se vuelve a hornear

#### Scenario: Cambio de valores
- **WHEN** cambia la ganancia medida de balance de blancos
- **THEN** se hornea un LUT nuevo

### Requirement: Respaldo a la cadena viva
Si el horneado del LUT falla, el sistema MUST aplicar la cadena puntual viva y continuar sin error.

#### Scenario: Falla el horneado
- **WHEN** ffmpeg falla al hornear el LUT
- **THEN** el grafo contiene las operaciones puntuales vivas y el video se procesa igual

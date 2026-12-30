## ADDED Requirements

### Requirement: Zoom de la vista previa
La vista previa SHALL permitir acercar y alejar la imagen entre 100% y 800% con los botones +, − y "Ajustar", con Ctrl+rueda y con las teclas `+`, `-` y `0`. Con zoom mayor a 100%, arrastrar MUST mover la imagen (cursor de mano). El original, el resultado y el divisor MUST permanecer alineados, en pausa y reproduciendo. El zoom MUST ocurrir solo en el navegador, sin pedir nada al servidor.

#### Scenario: Acercar con botones
- **WHEN** el usuario pulsa + tres veces
- **THEN** el zoom sube por niveles hasta mostrar el porcentaje correspondiente y ambos lados muestran la misma zona ampliada

#### Scenario: Ctrl+rueda sobre un punto
- **WHEN** el usuario gira la rueda con Ctrl sobre un detalle
- **THEN** el zoom cambia manteniendo ese detalle bajo el cursor y no se pide ninguna imagen nueva al servidor

#### Scenario: Mover con zoom
- **WHEN** el zoom es mayor a 100% y el usuario arrastra la imagen
- **THEN** la imagen se desplaza sin salirse del marco y el divisor sigue en su posición

#### Scenario: Ajustar
- **WHEN** el usuario pulsa "Ajustar" o la tecla `0`
- **THEN** el zoom vuelve a 100% y la imagen se centra

### Requirement: Reproducción de un clip filtrado
Con un video cargado, ▶/⏸ (y Espacio) SHALL reproducir un clip de 5 segundos que el servidor genera con el mismo motor que la salida final (`grading.build_graph` con ffmpeg), a unos 540 px de alto y sin audio. El original y el filtrado MUST reproducirse sincronizados bajo el mismo divisor y zoom. En fotos los controles de reproducción MUST NOT mostrarse.

#### Scenario: Reproducir desde el cursor
- **WHEN** el cursor está en el segundo 10 de un video largo y el usuario pulsa ▶
- **THEN** se reproducen los segundos 10 a 15 y el cursor avanza con la reproducción

### Requirement: Ventana del clip
La ventana del clip MUST empezar en el cursor. Si el video no tiene 5 s desde ahí, MUST correrse hacia atrás para terminar en el final (`inicio = max(0, duración - 5)`) y el cursor MUST moverse al nuevo inicio.

#### Scenario: Cerca del final
- **WHEN** el video dura 11 s, el cursor está en 10 y el usuario pulsa ▶
- **THEN** se reproducen los segundos 6 a 11 y el cursor salta a 6

#### Scenario: Video corto
- **WHEN** el video dura 3 s y el usuario pulsa ▶
- **THEN** se reproduce de 0 a 3 s

#### Scenario: Preparando
- **WHEN** el clip se está generando
- **THEN** la barra de cuadro muestra "preparando…" hasta que empieza la reproducción

#### Scenario: Foto
- **WHEN** se carga una imagen
- **THEN** no aparecen ▶, ⏮ ni ⏭

### Requirement: Clip desactualizado
Cambiar cualquier control, el cursor o el archivo MUST marcar el clip como desactualizado y volver a la imagen fija. El clip MUST regenerarse solo al pulsar ▶ de nuevo, no con cada movimiento de un slider. El servidor MUST guardar en caché los clips por (archivo, inicio, valores) y cancelar la generación anterior cuando llega otra.

#### Scenario: Mover un slider
- **WHEN** el usuario mueve un slider después de reproducir
- **THEN** la vista vuelve a la imagen fija con el cambio y no se genera ningún clip hasta pulsar ▶

#### Scenario: Repetir sin cambios
- **WHEN** el usuario pulsa ▶ dos veces con el mismo cursor y los mismos valores
- **THEN** la segunda respuesta sale de la caché sin volver a ejecutar ffmpeg

### Requirement: Pasar por cuadros
⏮ y ⏭ (y las flechas ← y → con la vista previa enfocada) SHALL mover el cursor un cuadro atrás o adelante y actualizar el cuadro mostrado.

#### Scenario: Un cuadro adelante
- **WHEN** el usuario pulsa ⏭
- **THEN** el cursor avanza `1/fps` segundos y se muestra ese cuadro con el filtro

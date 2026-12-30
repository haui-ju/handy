# Spec Delta

## ADDED Requirements

### Requirement: Página de vistas previas con visor
La página de vistas previas SHALL tener dos columnas: a la izquierda una tarjeta por fila por filtro, con sus 3 imágenes en una fila; a la derecha un panel fijo que muestra en grande la imagen en la que se hizo clic, con el número y el nombre de su filtro. Abrir una imagen MUST NOT desplazar la lista ni abrir otra pestaña, y la página MUST seguir funcionando sin JavaScript.

#### Scenario: Abrir una imagen
- **WHEN** el usuario hace clic en la segunda imagen del filtro `invierno`
- **THEN** el panel derecho muestra esa imagen en grande con "7 · invierno" (su número y nombre) y la lista no se mueve

#### Scenario: Sin selección
- **WHEN** la página se abre por primera vez
- **THEN** el panel derecho muestra una indicación para hacer clic en una imagen

#### Scenario: Pantalla angosta
- **WHEN** la ventana mide menos de 1000 px de ancho
- **THEN** el panel queda debajo de la lista y la página sigue siendo usable

### Requirement: Tema oscuro tipo Next.js
La página SHALL usar un tema negro: fondo negro puro, tarjetas con borde fino gris, texto blanco y gris para lo secundario.

#### Scenario: Colores
- **WHEN** se abre la página
- **THEN** el fondo es negro (`#000`), no azul marino, y las tarjetas se distinguen por un borde fino

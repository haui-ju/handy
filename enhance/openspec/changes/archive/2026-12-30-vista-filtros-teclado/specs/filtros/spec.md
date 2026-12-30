# Spec Delta

## ADDED Requirements

### Requirement: Navegación con teclado en la página de vistas previas
La página de vistas previas SHALL permitir cambiar la imagen abierta con las flechas del teclado. Izquierda y derecha MUST moverse a la imagen anterior y siguiente en orden de lectura, pasando de la última imagen de un filtro a la primera del siguiente. Arriba y abajo MUST moverse al filtro anterior y siguiente conservando el número de imagen. En los extremos la selección MUST quedarse donde está. Sin JavaScript, la página MUST seguir funcionando con clic.

#### Scenario: Derecha dentro de un filtro y al siguiente
- **WHEN** está abierta la imagen 2 del filtro A y el usuario presiona → dos veces
- **THEN** se abre la imagen 3 del filtro A y luego la imagen 1 del filtro B

#### Scenario: Abajo conserva la posición
- **WHEN** está abierta la imagen 2 del filtro A y el usuario presiona ↓
- **THEN** se abre la imagen 2 del filtro B

#### Scenario: Arriba conserva la posición
- **WHEN** está abierta la imagen 1 del filtro B y el usuario presiona ↑
- **THEN** se abre la imagen 1 del filtro A

#### Scenario: Extremos
- **WHEN** está abierta la imagen 3 del último filtro y el usuario presiona → o ↓
- **THEN** la selección no cambia

#### Scenario: Sin selección
- **WHEN** no hay ninguna imagen abierta y el usuario presiona una flecha
- **THEN** se abre la imagen 1 del primer filtro

#### Scenario: La miniatura activa queda a la vista
- **WHEN** la selección pasa a un filtro que está fuera de la vista de la lista
- **THEN** la lista se desplaza hasta mostrarlo

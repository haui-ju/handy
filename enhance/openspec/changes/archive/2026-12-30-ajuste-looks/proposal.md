# Proposal

## Why

Al revisar las vistas previas sobre el video real, `invierno`, `vivido`, `moody`, `sobrio` y los blanco y negro funcionan, pero `claro-aireado`, `mate-pastel`, `pelicula-calida`, `hora-dorada` y `cine` se ven lechosos o lavados, `hora-dorada` casi no se ve dorado y `cine` apenas muestra el teal y naranja. La causa: las recetas están pensadas para fotos con buen rango dinámico y levantan negros y bajan contraste. Sobre un video de celular, plano, con luz fluorescente y recomprimido, el resultado queda lechoso. Un colorista primero normaliza y después aplica el look.

## What Changes

- Todos los looks de color activan `niveles_auto` (y `balance_blancos_auto` donde corresponda), para partir de negros y blancos en su lugar.
- Se reajustan los 5 looks flojos con menos levantamiento de negros, más contraste base y un carácter más marcado: `hora-dorada` claramente dorado sin naranjar la piel, `pelicula-calida` cálido de verdad, `cine` con teal en sombras y naranja en luces visibles, y `claro-aireado` y `mate-pastel` luminosos y suaves pero no lechosos.
- `natural` y `sobrio` se revisan para que tengan un poco más de presencia.
- La calibración se hace sobre cuadros del video real, con hojas de comparación revisadas a ojo, sin romper la regla de piel.

Fuera de alcance: cambiar el motor o las fórmulas de `mapping.py`.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: los looks incluidos parten de una normalización y tienen un carácter más marcado.

## Impact

- Solo `enhance/filtros/*.yaml` (valores y comentarios) y, si hace falta, los tests de carácter de los filtros.

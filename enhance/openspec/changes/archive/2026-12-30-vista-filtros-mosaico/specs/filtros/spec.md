# Spec Delta

## ADDED Requirements

### Requirement: Mosaico de vistas previas
La página de vistas previas SHALL mostrar las imágenes como un mosaico continuo, en orden de filtro, con el nombre del filtro superpuesto en cada imagen, sin tarjetas por filtro.

#### Scenario: Vista inicial
- **WHEN** se abre la página con 14 filtros
- **THEN** se ven 14 imágenes (el cuadro 1 de cada filtro) en un mosaico, cada una con su nombre encima

### Requirement: Selección de cuadros visibles
Un header pequeño SHALL ofrecer 3 checkboxes, uno por cuadro. Solo se muestran las imágenes de los cuadros marcados. Por defecto MUST estar marcado solo el cuadro 1, y siempre MUST quedar al menos uno marcado.

#### Scenario: Cuadros 1 y 3
- **WHEN** el usuario marca también el cuadro 3
- **THEN** el mosaico muestra 28 imágenes: los cuadros 1 y 3 de cada filtro, agrupados por filtro

#### Scenario: Último marcado
- **WHEN** solo está marcado un cuadro y el usuario intenta desmarcarlo
- **THEN** el checkbox sigue marcado

### Requirement: Visor que aparece al hacer clic
El visor SHALL aparecer como columna derecha solo al hacer clic en una imagen, con un header que muestra el número y el nombre del filtro y el número de cuadro, y un botón para cerrarlo. Esc MUST cerrarlo. Cerrado, el mosaico ocupa todo el ancho.

#### Scenario: Abrir y cerrar
- **WHEN** el usuario hace clic en una imagen y luego pulsa el botón de cerrar
- **THEN** primero aparece la columna derecha con la imagen grande y después desaparece, y el mosaico vuelve a ocupar todo el ancho

### Requirement: Flechas sobre las imágenes visibles
Las flechas SHALL moverse solo entre imágenes visibles: ← y → en orden de lectura del mosaico, ↑ y ↓ al mismo cuadro del filtro anterior o siguiente. En los extremos la selección MUST quedarse quieta. Sin visor abierto, una flecha MUST abrirlo en la primera imagen visible.

#### Scenario: Derecha con cuadros 1 y 3
- **WHEN** están marcados los cuadros 1 y 3, está abierta la imagen 3 del filtro A y el usuario presiona →
- **THEN** se abre la imagen 1 del filtro B

#### Scenario: Abajo conserva el cuadro
- **WHEN** está abierta la imagen 3 del filtro A y el usuario presiona ↓
- **THEN** se abre la imagen 3 del filtro B

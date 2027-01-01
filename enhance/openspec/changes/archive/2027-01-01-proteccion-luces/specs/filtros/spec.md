# Spec Delta

## ADDED Requirements

### Requirement: Los filtros no queman luces ni aplastan sombras
Al aplicar un filtro, el sistema SHALL suavizar la llegada a blanco y negro puros con una curva de hombro y pie, y MUST limitar el recorte: la proporción de píxeles casi blancos o casi negros con el filtro no puede superar la del original en más de un margen configurado. Si la supera, MUST reducir automáticamente los ajustes de luz del filtro hasta respetarlo.

#### Scenario: Filtro luminoso sobre un cielo claro
- **WHEN** se aplica `luminoso` a una imagen con cielo claro
- **THEN** el cielo conserva gradación y no se vuelve una mancha blanca

#### Scenario: Filtro contrastado sobre ropa oscura
- **WHEN** se aplica `moody` o `bn-contraste` a una imagen con ropa negra
- **THEN** la ropa conserva algo de detalle y no queda como negro plano

#### Scenario: Desactivar a propósito
- **WHEN** se pasa `--sin-proteccion`
- **THEN** el filtro se aplica tal cual, sin curva ni límite

#### Scenario: Aviso en vistas previas
- **WHEN** un filtro igualmente recorta mucho en esa imagen
- **THEN** la vista previa y la lista lo marcan con un aviso

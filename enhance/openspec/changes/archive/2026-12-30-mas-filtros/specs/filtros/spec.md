# Spec Delta

## ADDED Requirements

### Requirement: Catálogo ampliado de looks profesionales
El sistema SHALL incluir, además de los 14 filtros originales, los filtros `comercial`, `teal-naranja`, `editorial`, `energia`, `documental`, `neon-noche`, `retro-70`, `luminoso`, `bn-dramatico` y `ektar-vivo`, cada uno como YAML comentado completo con `descripcion`. Cada look de color MUST respetar la regla de piel (naranja y rojo con saturación ≤ +10 y luminancia ≥ 0; saturación de la gradación de sombras ≤ 20), activar `niveles_auto` y no dejar negros lechosos.

#### Scenario: Los nuevos cargan sin errores
- **WHEN** se cargan los filtros con el pack de LUT instalado
- **THEN** los 24 filtros están disponibles, sin errores, y cada uno tiene descripción

#### Scenario: Regla de piel y negros
- **WHEN** se aplica cualquiera de los looks de color nuevos a un cuadro plano de bajo contraste
- **THEN** su percentil 2 de luminancia queda por debajo de 0,12 y su configuración cumple la regla de piel

### Requirement: Filtros con LUT de película y degradación sin el pack
Los filtros `teal-naranja`, `documental`, `retro-70` y `ektar-vivo` SHALL usar un LUT HaldCLUT de `vendor/luts/rawtherapee/` con una `intensidad` menor a 100, y su descripción MUST indicar que necesitan `./install.sh --luts`. Sin el pack instalado, esos filtros MUST informarse con un error de carga que nombre el LUT faltante, y el resto de los filtros MUST seguir disponibles.

#### Scenario: Pack instalado
- **WHEN** `vendor/luts/` contiene el pack de RawTherapee y se aplica `ektar-vivo` a un cuadro
- **THEN** el grafo incluye el LUT mezclado por su intensidad y el cuadro resultante difiere del de `normal`

#### Scenario: Pack ausente
- **WHEN** se cargan los filtros sin `vendor/luts/`
- **THEN** `FilterSet.errors` contiene los 4 filtros con LUT, con el mensaje del archivo que no existe, y los otros 20 filtros cargan normalmente

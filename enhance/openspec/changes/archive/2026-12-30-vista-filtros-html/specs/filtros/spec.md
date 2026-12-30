# Spec Delta

## ADDED Requirements

### Requirement: Página HTML de vistas previas
Al generar las vistas previas, el sistema SHALL escribir `filtros/index.html`: una página estática, sin JavaScript ni recursos externos, con fondo azul marino y una tarjeta por filtro en el mismo orden y con la misma numeración de la lista de la terminal. Cada tarjeta muestra el número, el nombre, la descripción y las 3 imágenes. La terminal MUST mostrar la ruta de la página.

#### Scenario: Abrir la página
- **WHEN** se generan las vistas previas de 14 filtros
- **THEN** existe `filtros/index.html`, que al abrirse en un navegador muestra 14 tarjetas numeradas del 1 al 14 con sus 3 imágenes cada una, y la terminal muestra la ruta `file://` de la página

#### Scenario: Ver una imagen en grande
- **WHEN** el usuario hace clic en una imagen de la página
- **THEN** se abre esa imagen en tamaño completo

#### Scenario: Textos del usuario
- **WHEN** la descripción de un filtro del usuario contiene caracteres como `<` o `&`
- **THEN** la página los muestra como texto, sin romper el HTML

# Tasks

## 1. Servidor

- [x] 1.1 `variant.values` reemplaza al base en `/api/thumbs` (422 si no es objeto)
- [x] 1.2 Pruebas del servidor para `values` y su error

## 2. Interfaz

- [x] 2.1 Componente de popover con cuadrícula (buscador, flechas, Enter, Esc, foco) y caché/carga perezosa de miniaturas
- [x] 2.2 Selector de filtros en la barra superior
- [x] 2.3 Selector de LUTs agrupado, con "Sin LUT" y carga perezosa
- [x] 2.4 Miniaturas de opciones con ampliación al pasar el cursor
- [x] 2.5 Estilos y README de `tools/html`

## 3. Verificación

- [x] 3.1 `uv run pytest -q` de editor y `ruff check` verdes
- [x] 3.2 Playwright: abrir cada selector, desplazar LUTs, buscar, elegir, ampliar opciones
- [x] 3.3 `openspec validate editor-selectores-visuales --strict`

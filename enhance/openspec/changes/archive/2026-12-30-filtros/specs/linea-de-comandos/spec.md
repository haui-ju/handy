# Spec Delta

## ADDED Requirements

### Requirement: Opción --filtro
El CLI SHALL aceptar `--filtro` con un valor opcional. Con un nombre aplica ese filtro. Sin valor activa las vistas previas y la elección interactiva. Si se omite, no se aplica filtro. Un nombre inexistente o un filtro inválido MUST rechazarse con código 2, mostrando el motivo y la lista de filtros válidos. `--help` MUST listar los filtros disponibles.

#### Scenario: Nombre inexistente
- **WHEN** el usuario pasa `--filtro primavera` y no existe `primavera.yaml`
- **THEN** el programa termina con código 2 e imprime los filtros disponibles

#### Scenario: Filtro inválido
- **WHEN** el usuario pasa `--filtro mio` y `mio.yaml` tiene un error
- **THEN** el programa termina con código 2 e imprime el error del archivo

#### Scenario: Ayuda
- **WHEN** el usuario ejecuta `uv run enhance.py --help`
- **THEN** la ayuda describe `--filtro` y lista los filtros disponibles

#### Scenario: Con --dry-run
- **WHEN** se pasa `--filtro` sin valor junto con `--dry-run`
- **THEN** se generan las vistas previas y se pregunta, y luego se muestra el plan sin procesar

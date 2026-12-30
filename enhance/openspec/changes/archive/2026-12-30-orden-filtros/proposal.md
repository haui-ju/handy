# Proposal

## Why

Hay 24 filtros ordenados alfabéticamente. Para compararlos conviene que los parecidos queden juntos, de modo que se vean las diferencias entre vecinos, y que los blanco y negro vayan al final.

## What Changes

- Cada YAML gana dos campos opcionales: `familia` (una de: `original`, `natural`, `luminosa`, `fria`, `neutra`, `intensa`, `calida`, `cine`, `suave`, `estilizada`, `bn`) y `orden` (número dentro de la familia, de más suave a más fuerte).
- La lista de filtros se ordena primero por familia, en ese orden fijo; después por `orden` y, a igualdad, por nombre. `normal` siempre va primero y los blanco y negro al final. Un filtro sin `familia` va justo antes de `bn`.
- El mismo orden se usa en la lista numerada de la terminal, el mosaico de vistas previas, el combobox del editor y `--help`.
- El editor permite elegir la familia (combobox) y el orden. `yaml_writer` escribe ambos campos con su comentario.
- Se asigna una familia y un orden a los 24 filtros incluidos.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: los filtros se ordenan por familia tonal.

## Impact

- `enhancer/grading/schema.py` (campos, metadatos y orden de `FilterSet`), `yaml_writer.py`, la interfaz del editor (`tools/html/app.js`, si el campo no aparece solo desde el esquema), `filtros/*.yaml`, `filtros/README.md` y los tests.

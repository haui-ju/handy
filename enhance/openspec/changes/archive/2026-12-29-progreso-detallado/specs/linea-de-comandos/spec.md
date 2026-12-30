# Spec Delta

## ADDED Requirements

### Requirement: Opción --log
El CLI SHALL aceptar la bandera `--log`, que activa el registro detallado por archivo. La bandera MUST NOT cambiar el resultado de video ni forzar el reprocesamiento de archivos ya hechos.

#### Scenario: Activar el registro
- **WHEN** el usuario ejecuta `uv run enhance.py <input> <output> --log`
- **THEN** el procesamiento es el mismo y cada resultado tiene su `.log` al lado

#### Scenario: Agregar --log a una corrida terminada
- **WHEN** todos los archivos ya están hechos y el usuario repite el comando agregando `--log`
- **THEN** los archivos se saltan como hechos y no se reprocesan

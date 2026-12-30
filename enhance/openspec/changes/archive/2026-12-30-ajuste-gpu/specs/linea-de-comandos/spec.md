## ADDED Requirements

### Requirement: Subcomando benchmark
`enhance.py benchmark [video]` SHALL ejecutar el ajuste de GPU sin exigir `<entrada>` ni `<salida>`, aceptar `--frames N` y `--completo`, y devolver 0 si guardó una calibración, o un código distinto de 0 si no pudo medir.

#### Scenario: Uso
- **WHEN** se ejecuta `enhance.py benchmark video.mp4 --frames 20`
- **THEN** el ajuste corre con 20 cuadros y no se exige carpeta de salida

#### Scenario: Archivo inexistente
- **WHEN** el video indicado no existe
- **THEN** se muestra un error en español y el código de salida es 2

# Spec Delta

## ADDED Requirements

### Requirement: Packs de LUT opcionales
El instalador SHALL aceptar `--luts`, que descarga la colección de emulación de película de RawTherapee (HaldCLUT, CC BY-SA 4.0) en `vendor/luts/`, verifica su SHA-256, la extrae y deja junto a ella un archivo con la licencia y la atribución. Sin `--luts` MUST NOT descargarse ningún pack. Una segunda ejecución con el pack presente MUST NOT descargarlo otra vez.

#### Scenario: Con --luts
- **WHEN** el usuario ejecuta `./install.sh --luts`
- **THEN** quedan los HaldCLUT en `vendor/luts/rawtherapee/` con el archivo de atribución, y se pueden usar desde `lut.archivo` en un filtro

#### Scenario: Sin --luts
- **WHEN** el usuario ejecuta `./install.sh`
- **THEN** no se descarga ningún pack de LUT

#### Scenario: Pack ya descargado
- **WHEN** se ejecuta `./install.sh --luts` con el pack presente
- **THEN** no se descarga nada y se informa que ya está

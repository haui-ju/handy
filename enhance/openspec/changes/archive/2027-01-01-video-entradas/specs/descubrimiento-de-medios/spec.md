# Spec Delta

## ADDED Requirements

### Requirement: Solo videos del primer nivel
La herramienta de video SHALL procesar un video suelto o los videos del primer nivel de una carpeta, con los formatos de la lista única de formatos válidos, e ignorar subcarpetas, imágenes y otros archivos. Si la entrada es una imagen MUST avisar que se use la herramienta de imagen.

#### Scenario: Carpeta mixta
- **WHEN** la entrada es una carpeta con 2 videos, 2 fotos y una subcarpeta con videos
- **THEN** se procesan solo los 2 videos del primer nivel

#### Scenario: Imagen como entrada
- **WHEN** la entrada es `foto.jpg`
- **THEN** la herramienta termina con un aviso que indica usar `image/enhance.py`

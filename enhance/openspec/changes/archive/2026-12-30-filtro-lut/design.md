## Context

`docs/arquitectura.md` (Filtros) fija el orden: deflicker/deblock, denoise, bloque de color en 16 bit, detalle, viñeta, blanco y negro, grano. En ese orden el bloque de color (balance medido, niveles, tinte, look) es contiguo y puntual; lo único puntual que queda después es blanco y negro.

## Goals / Non-Goals

**Goals:** mismo orden y mismo resultado visual (PSNR >= 40 dB frente a la cadena viva), 5-6 veces menos tiempo en el bloque de color, caída segura a la cadena viva.
**Non-Goals:** previews/editor, nuevos controles, cambiar el orden de operaciones.

## Decisions

- **Qué se hornea**: `_fixes` (pre: balance, niveles, tinte por zonas) y `_look` (post: exposición ... LUT del usuario). Son contiguos, de modo que reemplazarlos por un LUT conserva el orden. Blanco y negro queda vivo tras la viñeta (conmuta con ella y con el detalle de luma casi exactamente, pero moverlo cambiaría el orden documentado). Viñeta depende de la posición: nunca puntual.
- **Aplicación**: sin cambiar la firma de `-vf` ni de `Graph`; el LUT se lee dentro de la cadena con `movie=` (igual que el LUT del usuario): `format=gbrp16le[m];movie=ruta,format=gbrp16le[h];[m][h]haldclut=interp=tetrahedral`. `extra_inputs` sigue vacío.
- **Horneado**: la identidad es una rejilla exacta de 16 bit (`rgb48le` crudo generado con numpy, porque `haldclutsrc` es de 8 bit y deja los nodos hasta medio nivel fuera: 48 dB de techo) en vez de `haldclutsrc`; `ffmpeg -f rawvideo -i identidad.raw -frames:v 1 -vf "format=gbrp16le,<cadena puntual>,format=rgb48le" lut.png`. Nivel 8 (64³, 512x512): nivel 12 da el mismo PSNR (el límite son los recortes de las curvas, no la rejilla) pero hornear cuesta 4 s en vez de 0,6 s y aplicar es más lento. Solo se hornea si el bloque tiene >= 2 filtros (uno solo ya es barato).
- **Caché**: `<workdir>/lut/<pre|post>-<sha1(cadena + nivel + tamaño/mtime del LUT del usuario)[:16]>.png`. La cadena ya contiene el grado y los valores medidos, así que cambiar cualquiera cambia la clave. Escritura atómica (archivo temporal + rename).
- **Caída**: si ffmpeg falla al hornear, `lut.prepare` devuelve `None` y se usa la cadena viva. Cancelar (Ctrl+C) se propaga.
- **Contrato**: `build_*` ganan un parámetro opcional `baked: BakedLuts | None`; sin él devuelven exactamente lo de antes.

- **haldclut y formatos planares**: ffmpeg intercambia rojo y azul con `gbrp*`; se aplica en `rgb48le` (entrada y LUT) y se vuelve a `gbrp16le`. Esto también corrige el LUT PNG del usuario (`mapping.lut`), que tenía el mismo defecto.

## Risks / Trade-offs

- Cuantización del LUT: tetrahedral entre nodos de 64 niveles es exacto para curvas suaves; el riesgo son funciones con cortes duros (colorlevels recortando). Se mide el PSNR de todos los filtros.
- Coste de horneado ~0,3 s por filtro, amortizado por la caché.

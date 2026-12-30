# Investigación: acabado profesional con ffmpeg

Resumen de la investigación (diciembre de 2026) usada para diseñar los filtros. Los factores de escala son puntos de partida y se calibran mirando cuadros reales (tarea de calibración del change `filtros`).

## Orden de trabajo de un colorista

1. **Corrección técnica:** antiparpadeo, quitar bloques, ruido, balance de blancos y niveles.
2. **Primarias:** exposición, contraste, curvas, temperatura y matiz.
3. **Secundarias:** HSL por color.
4. **Look:** gradación de color y LUT.
5. **Acabado:** claridad, nitidez, viñeta y grano.

Se trabaja en 10 bits para evitar bandas entre filtros.

## Lightroom (es) → ffmpeg 8

Fidelidad: **F** fiel, **A** aproximado, **N** no existe. `v` es el valor del control, de -100 a 100.

| Control | Fidelidad | ffmpeg | Conversión inicial |
|---|---|---|---|
| Temperatura | A | `colortemperature=temperature=K:pl=0.5` | K = 6500 − v·30 (verificar el signo) |
| Matiz | A | `colorbalance` gs/gm/gh | g = −v/100·0.08 (+ = magenta) |
| Exposición | F | `exposure=exposure=EV` | EV directo (−5..5, recortado a −3..3) |
| Contraste | A | `eq=contrast` | 1 + v/100·0.5 |
| Iluminaciones / Sombras / Blancos / Negros | A (buena) | un solo `curves=master` | puntos x=0.75 / 0.25 / 0.9 / 0.1 movidos ±0.10 / ±0.10 / ±0.06 / ±0.06 |
| Textura | N → aprox | `unsharp` 5x5 luma | la = v/100·0.8 |
| Claridad | A | `unsharp` 21x21 luma, `ca=0` | la = v/100·0.6 (más allá aparecen halos) |
| Neblina | A (floja) | `colorlevels` + curva S + saturación | punto negro +0.03·v/100 |
| Intensidad | A (buena) | `vibrance=intensity` | v/100·0.8 |
| Saturación | F | `eq=saturation` | 1 + v/100 |
| Curva de tonos (puntos) | F | `curves=master/r/g/b` | puntos "x/y" de 0 a 1 |
| Mezcla de colores (HSL) | A | `huesaturation=colors=…` | tono v·0.3°, saturación v/100, luminancia v/100; naranja ≈ r+y, morado ≈ b+m |
| Gradación de color | A | `colorbalance` (sombras ≈ lift, medios ≈ gamma, luces ≈ gain) | (tono, sat) → RGB: sat/100·0.3·cos(tono, tono−120°, tono+120°), menos la media |
| Enfoque | A | `cas=strength` | cantidad/150 |
| Reducción de ruido | A | `hqdn3d` (luma y croma) | ls = v/100·6, lt = v/100·8 |
| Viñeta | A | `vignette=angle` | π/2·(1 − 0.75·v/100); solo oscurecer |
| Granulado | A | `noise=alls:allf=t+u` | cantidad·0.4 |
| Fusión, Balance, Punto medio, Tamaño y Aspereza del grano, Detalle y Máscara del enfoque, Perfil, Óptica, Calibración | N | — | fuera de la v1 |

## Corrección técnica automática

- **Balance de blancos:** medirlo una vez por clip con 3 a 5 cuadros y aplicar ganancias fijas con `colorchannelmixer`, con un tope de ±10 %. `grayworld` por cuadro puede parpadear y sobrecorregir.
- **Niveles:** medir los percentiles 1 y 99 una vez y aplicar `colorlevels` estático. `normalize` por cuadro es agresivo.
- **`deflicker`** (size 5–9) para luces fluorescentes. **`deblock`** para videos recomprimidos por WhatsApp o Telegram.
- Si el móvil graba HDR/HLG, hace falta `tonemap`. Queda fuera de la v1 (detectarlo en `doctor`).

## Descartados

- `normalize` por cuadro: puede parpadear.
- `selectivecolor`: `huesaturation` lo cubre.
- `colorcontrast` y `colorize`: son solo estilos.
- `nlmeans` y `bm3d`: demasiado lentos para video.
- `lenscorrection`: requiere el perfil de la cámara.
- Dehaze real y protección de piel: no existen en ffmpeg.

## LUTs gratuitos

- Clipabay: 16 looks, se declara CC0. Confirmar la redistribución antes de incluirlos.
- slaycamera/luts: CC BY 4.0, requiere atribución.

Por ahora se referencian en el README y no se incluyen en el repo.

## Audio (para un change futuro)

`highpass=f=80` → `afftdn=nr=10:nf=-30` → `loudnorm=I=-16:TP=-1.5:LRA=11`, luego AAC a 160k.

## Fuentes

- https://ffmpeg.org/ffmpeg-filters.html y `ffmpeg -h filter=<nombre>` (ffmpeg 8 local)
- https://forum.blackmagicdesign.com/viewtopic.php?f=21&t=165668
- https://www.passionfuelsambition.com/the-correct-color-grading-order-a-beginners-step-by-step-node-workflow/
- https://ffmpeg-cookbook.com/en/articles/unsharp-filter/
- https://clipabay.com/free-luts · https://github.com/slaycamera/luts

## Segunda investigación: looks, LUTs y herramientas (verificado en esta máquina)

### Mediciones en la iGPU Intel Arrow Lake

Clip de 576x1024, 10 s:

| Filtro | fps |
|---|---|
| hqdn3d | 659 |
| nlmeans CPU `s=3:p=3:r=7` | 21 |
| nlmeans_vulkan `s=3:p=3:r=7` | 37 |
| nlmeans_vulkan `p=7:r=15` | 9 (CPU: 1.6) |
| libplacebo deband + color | 307 |
| libplacebo LUT | 343 |
| lut3d CPU | 467 |
| haldclut | ~330 |
| eq + curves + huesaturation | 473 |
| noise | 1809 |
| vignette | 541 |

Conclusiones:

- El color y los LUTs son baratos; el cuello de botella es la reducción de ruido fuerte y la IA.
- **`unsharp` admite como máximo 13x13** (límite (lx/2+ly/2)·2 ≤ 25), así que la claridad usa 13x13.
- `nlmeans_vulkan` funciona con `format=yuv420p,hwupload,nlmeans_vulkan=…,hwdownload,format=yuv420p` y el prefijo `-init_hw_device vulkan=vk:0 -filter_hw_device vk`. Su resultado es prácticamente igual al de la CPU (PSNR 41.6 dB).

### Looks profesionales

Son una síntesis de recetas publicadas por theeditingstudio, amateurphotographerguide, gradecolor, impact-photography, vunkyblog e imaging-resource.

| Look | Idea |
|---|---|
| natural | mejora discreta para todo uso |
| claro-aireado | luminoso sin lavar la piel |
| invierno | brillante, sombras abiertas, frío y morado (pedido por el usuario) |
| moody | oscuro y dramático |
| pelicula-calida | estilo Portra: piel cálida y suave |
| pelicula-fria | estilo Fuji: apagado, sombras frías |
| cine | teal y naranja sin teñir la cara |
| vivido | colorido para redes |
| mate-pastel | lavado, con negro levantado |
| hora-dorada | luz de tarde sin naranjar la piel |
| bn-contraste | blanco y negro dramático |
| bn-clasico | blanco y negro suave de retrato |

Regla de piel: naranja y rojo con saturación ≤ +10 y luminancia ≥ 0, y saturación de la gradación de sombras ≤ 20.

### Packs de LUT

- RawTherapee Film Simulation Collection: HaldCLUT PNG nivel 12, 402 MB, más de 300 películas, CC BY-SA 4.0 (atribución a Pat David, Pavlov Dmitry y Michael Ezra). Recomendación: descarga opcional con `install.sh --luts`.
- G'MIC: sin licencia declarada para las tablas, no se incluye.

### Librerías

- numpy: sí, para medir el balance de blancos y los percentiles.
- OpenCV y colour-science: no compensan la dependencia.

### Fuentes adicionales

- https://theeditingstudio.co/blog/bright-and-airy-lightroom-presets
- https://theeditingstudio.co/blog/kodak-portra-400-lightroom-preset
- https://theeditingstudio.co/blog/golden-hour-lightroom-preset-guide
- https://theeditingstudio.co/blog/fujifilm-look-lightroom-preset
- https://amateurphotographerguide.com/photo-editing-styles-for-beginners/
- https://gradecolor.com/teal-and-orange-color-grading/
- https://www.impact-photography.com/how-to-color-grade-photos-to-look-cinematic-in-lightroom-a-complete-walkthrough/
- https://rawpedia.pixls.us/film_simulation/
- https://patdavid.net/2015/03/film-emulation-in-rawtherapee/

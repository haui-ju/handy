# Fotos: ganador y ajustes (`lab-modelos-imagen`)

Equipo: portátil con iGPU Intel (ARL), OpenVINO. Todo el trabajo está en `lab/work/imagen/`.

## 1. Origen de las líneas

![original, ruta actual y ruta nueva](lineas_antes_despues.png)

(Piso de `ejemplo-foto.jpg`, contraste exagerado.)

**Las líneas vienen del propio JPEG**, que está muy degradado: bloques de 8 px y estriaciones, más fuertes
en filas que en columnas (puntaje de cuadrícula 1,60 / 1,45; 1,0 = sin cuadrícula). Su cabecera dice
calidad ≈87, así que es una recompresión de una fuente ya dañada.

- `x4plus` solo las limpia en parte: en zonas planas toma restos de bloque y estrías como textura.
- La ruta actual (15 % de original con lanczos + `cas`) vuelve a meter algo: 1,09 → 1,11 en la foto
  entera y más en el recorte. El cambio global es pequeño; lo que se ve es local (piso, zonas lisas).
- Descartado: el decodificador (ffmpeg y PIL dan lo mismo), la ruta de video yuv 10 bit (las fotos sin
  filtro van en RGB) y las costuras entre tiles (la periodicidad es la de los bloques de la fuente).
- No probado: la ruta de fotos **con filtro**, que sí pasa por `yuv420p10le`.
- No había ninguna salida de la ruta actual hecha por el usuario; se reprodujo con el mismo binario ncnn.

## 2. Ganador

1. **Detectar bloques** (`blockiness` en `scripts/grid.py`): salto medio en la mejor de las 8 fases
   dividido por el salto medio; se toma el eje más débil. Las fases importan porque un recorte desplaza
   la cuadrícula. Medido: con bloques 1,36–1,44; limpias 1,01–1,16. **Umbral 1,3.**
2. Si supera el umbral: **FBCNN con calidad forzada 20**. En automático limpia poco, porque la
   recompresión lo engaña.
3. **`RealESRGAN_x4plus` y `4xNomosWebPhoto_RealPLKSR`, promedio 50/50.** `x4plus` solo deja piel y
   superficies pintadas; RealPLKSR solo graba relieve en el pavimento.
4. Sin mezcla con la fuente y sin enfoque: ambos devuelven la cuadrícula o los halos.

| Ajuste | Valor |
|---|---|
| Tile / solapamiento | 256 / 48 px, rampa lineal, 8 px de cada borde interior descartados, relleno reflejado 16 px |
| Precisión | f16 en las redes convolucionales; f32 obligatorio en DAT2 y HAT (f16 da NaN) |
| Escala, entrada ≤ 2,5 MP | x4 nativo, los dos modelos |
| Escala, entrada > 2,5 MP | solo `x4plus`, salida x2 (x4 reducido por área) |
| Tope | lado largo 7680 px |
| Profundidad | float32 de punta a punta; PNG de 8 bit (la fuente es de 8 bit). PNG de 16 bit solo si la entrada lo es |

**Validar la salida es obligatorio.** En esta iGPU se vieron dos fallos:
- Un tile de `x4plus` salió como basura de colores, sin ningún error. Al repetirlo salió bien.
  `engine.py` compara cada tile reducido con su entrada y lo reintenta.
- Una petición se perdió (`i915 Fence expiration time out` en el kernel) y la inferencia quedó girando
  23 minutos. `engine.py` espera 90 s como máximo y sale con código 75 para reintentar.

## 3. Candidatos

Segundos por tile de 256 px (una foto de 720×1280 son 28 tiles).

| Modelo | Licencia | s/tile | Veredicto |
|---|---|---|---|
| RealESRGAN_x4plus | BSD-3-Clause | 1,3 | **Ganador (mitad)**: limpio; solo, algo pintado |
| 4xNomosWebPhoto_RealPLKSR | CC-BY-4.0 | 1,1 | **Ganador (mitad)**: textura natural; solo, relieve |
| FBCNN color (1x, previo) | Apache-2.0 | ~1 | **Ganador** para fuentes con bloques |
| 1xDeJPG_realplksr_otf | CC-BY-4.0 | 1,0 | Deja restos y motas |
| 4xRealWebPhoto_v4_dat2 | CC-BY-4.0 | 17 (f32) | El más natural en fotos limpias, pero ~8 min por foto de 1,2 MP |
| Real_HAT_GAN_sharper | repo HAT (confirmar) | 13 (f32) | Pintado, texto deformado, lento |
| 4xNomos2_hq_dat2 | CC-BY-4.0 | 10–14 | Descartado: conserva toda la cuadrícula |
| 4xNomos2_realplksr_dysample | CC-BY-4.0 | 1,3 | Conserva bloques en zonas planas |
| 4xNomosWebPhoto_esrgan | CC-BY-4.0 | 1,3 | Motas y bordes dibujados |
| 4xNomos8kSCHAT-L | CC-BY-4.0 | — | No terminó un tile en 280 s |
| ATD | CC-BY-4.0 | — | Omitido: salida negra en el intento anterior |
| DRCT-L | CC-BY-4.0 | — | Pesos bajados, sin probar |

### Origen de los candidatos

| Modelo | SHA-256 (`.pth`) | URL |
|---|---|---|
| 4xRealWebPhoto_v4_dat2 | `9b82f8f60826e59b9d2e56a6e6ad9a842b84d57a9ec5ed7377bf120032b2c4c9` | https://github.com/Phhofm/models/releases/download/4xRealWebPhoto_v4_dat2/4xRealWebPhoto_v4_dat2.pth |
| 4xNomos2_hq_dat2 | `1f2be2b4786b5031776aed90e1818564f5576ab1e44da9355c7f3788ea25bdea` | https://github.com/Phhofm/models/releases/download/4xNomos2_hq_dat2/4xNomos2_hq_dat2.pth |
| 4xNomos2_realplksr_dysample | `96c8476ed2c42107628d10562b32ae89e7be3c2f7a53d29504823e9bafe8121d` | https://github.com/Phhofm/models/releases/download/4xNomos2_realplksr_dysample/4xNomos2_realplksr_dysample.pth |
| 4xNomosWebPhoto_esrgan | `131bb044af9fff0c748e460df1dce5aff018e2cd44340bbc6d97e683cdc0d491` | https://github.com/Phhofm/models/releases/download/4xNomosWebPhoto_esrgan/4xNomosWebPhoto_esrgan.pth |
| 1xDeJPG_realplksr_otf | `3bf4959fbd4b39b8877e73ea97a54d4280755371fe4bd64a2836c707d7fd485b` | https://github.com/Phhofm/models/releases/download/1xDeJPG_realplksr_otf/1xDeJPG_realplksr_otf.pth |
| 4xNomos8kSCHAT-L | `9e7726ba191fdf05b87ea8585d78164b6e96e2ee04fdbb3285c3efa37db4b5b0` | https://drive.google.com/file/d/1gh7HDKzf9aZw-rA8WYQy1ZZ8D0MAIHxR |
| Real_HAT_GAN_sharper | `5800b67136006eb8cab3b4ed7c8d73b6a195bb18e6cc709b674f9aa069c00271` | https://github.com/XPixelGroup/HAT (enlaces de descarga en su README) |

## 4. Resultado y límites

Tiempo por foto (incluye FBCNN): `ejemplo-foto` 80 s, `junta` 76 s, `amigos` 45 s, cuadros de video 45 s.
Medido con la máquina poco cargada; con otros trabajos en la GPU puede tardar mucho más.

- En `ejemplo-foto` desaparecen bloques y líneas, pero las flores quedan pintadas, «Centro Comercial»
  sigue algo deformado y las caras pequeñas no se recuperan: ese detalle no está en la fuente.
- En `junta` y `amigos` la mejora es más discreta; el desenfoque de movimiento de `amigos` no se corrige.
- El umbral 1,3 sale de pocas imágenes. Una fuente dañada y luego reescalada (las variantes de 270 px y
  3000 px) pierde la cuadrícula de 8 px, no se detecta y queda mal. Conviene una opción para forzar el
  de-JPEG.

### Variantes (`lab/work/imagen/sheets/variants.png`)

| Entrada | De-JPEG | Salida | s | Veredicto |
|---|---|---|---|---|
| 1:1 720×720 | sí | 2880×2880 | 49 | Bien |
| horizontal 720×405 | sí | 2880×1620 | 25 | Bien |
| JPEG q40 720×1280 | sí | 2880×5120 | 83 | Bien |
| pequeña 270×480 | no | 1080×1920 | 13 | **Mal**: texto inventado |
| grande 1688×3000 | no | 3376×6000 | 172 | Regular: sigue tosca, sin líneas |

Para revisar: `~/Downloads/enhance-resultados/imagenes/` (`*_mejorada.png`, `comparacion_*.png`).

## 5. Pesos listos para `vendor/image/`

En `lab/work/imagen/weights/` (moverlos antes de limpiar `lab/work/`).

| Archivo | SHA-256 | URL |
|---|---|---|
| `RealESRGAN_x4plus.pth` | `4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1` | https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth |
| `4xNomosWebPhoto_RealPLKSR.pth` | `a9db66c9b674c6a5025b6ef3bee71a57c33b8605d8a2de0980470f89002efbbe` | https://github.com/Phhofm/models/releases/download/4xNomosWebPhoto_RealPLKSR/4xNomosWebPhoto_RealPLKSR.pth |
| `fbcnn_color.pth` | `8b0e4ef23d59cf7ac934a342cb31a17619e4fa4a0b3374a9d78c5174312387e8` | https://github.com/jiaxi-jiang/FBCNN/releases/download/v1.0/fbcnn_color.pth |

CC-BY-4.0 exige atribuir a Philip Hofmann (Phhofm). Versiones OpenVINO (no necesitan torch) en
`lab/work/imagen/ir/` (entrada estática de 256×256):

| Archivo | SHA-256 |
|---|---|
| `RealESRGAN_x4plus-256.xml` / `.bin` | `c6fbfa8f…0695e2` / `e4f3c206…625cff` |
| `4xNomosWebPhoto_RealPLKSR-256.xml` / `.bin` | `786933cb…4c6ec5` / `ed9d28c6…811a6d` |
| `fbcnn_color_q20-256.xml` / `.bin` (calidad 20 fija) | `c7eb17cc…e9e166` / `2ef8c9f2…14d780` |

FBCNN en OpenVINO, por tiles, difiere 0,44/255 de media de torch sobre la imagen entera y tarda 3,7 s en
la GPU. Las otras dos se usan igual que en `scripts/engine.py`.

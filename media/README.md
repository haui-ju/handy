# media

| Script                     | Para qué                                                       |
| -------------------------- | -------------------------------------------------------------- |
| [`repair.py`](#repair)     | Copia y repara fotos y videos de una USB o tarjeta que lee mal |
| [`optimize.py`](#optimize) | Baja el peso de fotos y videos cuidando la calidad             |

Los dos se usan igual, y las dos rutas son **obligatorias**:

```bash
python3 <script>.py <input> <output> [opciones]
```

- **`<input>`**: una carpeta, con todas sus subcarpetas, o un solo video o imagen. Nunca se modifica.
- **`<output>`**: siempre una carpeta. Dentro se crea `optimized/` o `repaired/`, con las mismas subcarpetas.
- **Ctrl+C** guarda el avance. Al repetir el mismo comando, continúa.

**Requisitos:** Linux, Python 3.11 o superior, `ffmpeg`, `rich`, `Pillow` y `libjpeg-turbo`. En Arch:

```bash
sudo pacman -S --needed ffmpeg python-rich python-pillow libjpeg-turbo
```

`oxipng` es opcional: ayuda a comprimir mejor los PNG.

---

## Repair

Lee cada archivo varias veces, compara las lecturas y se queda con los datos correctos. Sirve cuando la memoria **a veces** lee bien. Si el daño ya es fijo, guarda la mejor versión posible.

El trabajo se divide en **tandas** de unos 30 minutos. Sin opciones, muestra el pronóstico y pregunta cuál ejecutar.

```bash
python3 repair.py <input> <output> [--next | --batch <N> | --all] [--minutes <N>] [--attempts <N>]
```

Ejemplos:

```bash
# Ver el pronóstico y elegir la tanda
python3 repair.py /run/media/fer/DS1 /mnt/data/result

# Un solo video o una sola imagen (sin tandas)
python3 repair.py /run/media/fer/DS1/playa.mp4 /mnt/data/result
python3 repair.py /run/media/fer/DS1/foto.jpg /mnt/data/result
```

Para saber la ruta de tu USB, conéctala y ejecuta:

```bash
lsblk -o NAME,SIZE,LABEL,MOUNTPOINTS
```

La columna `MOUNTPOINTS` muestra la ruta completa, por ejemplo `/run/media/fer/DS1`. Esa es la que va en `<input>`. Si no aparece ninguna ruta, abre la USB en el gestor de archivos para que se monte y vuelve a ejecutar el comando.

### Parámetros

`--next`, `--batch` y `--all` son para carpetas y se usa solo uno a la vez.

| Parámetro        | Qué hace                                                      | Por defecto            |
| ---------------- | ------------------------------------------------------------- | ---------------------- |
| `--next`         | Ejecuta la siguiente tanda pendiente                          |                        |
| `--batch <N>`    | Ejecuta la tanda `<N>`, o `final` para los archivos difíciles |                        |
| `--all`          | Ejecuta todas, incluida la final                              |                        |
| `--minutes <N>`  | Duración aproximada de cada tanda                             | `30`                   |
| `--attempts <N>` | Intentos por cada trozo dañado                                | `1000` (final: `5000`) |

```bash
# Seguir con la siguiente tanda
python3 repair.py /run/media/fer/DS1 /mnt/data/result --next

# Una tanda específica
python3 repair.py /run/media/fer/DS1 /mnt/data/result --batch 3

# Solo los archivos difíciles, al final
python3 repair.py /run/media/fer/DS1 /mnt/data/result --batch final

# Todo de una vez, por ejemplo de noche
python3 repair.py /run/media/fer/DS1 /mnt/data/result --all

# Tandas más cortas, de unos 10 minutos
python3 repair.py /run/media/fer/DS1 /mnt/data/result --minutes 10 --next

# Insistir más con los difíciles
python3 repair.py /run/media/fer/DS1 /mnt/data/result --batch final --attempts 10000
```

### Estados

| Icono | Significa                                           |
| ----- | --------------------------------------------------- |
| `✓`   | Sano: se copió tal cual                             |
| `◆`   | Reparado                                            |
| `▲`   | Parcial: es la mejor versión, pero aún tiene fallos |
| `✗`   | Fallido: no se pudo leer                            |
| `+`   | Extra: no es foto ni video; se copia sin revisar    |

Junto al estado de cada archivo se ve su **daño**, por ejemplo `daño 120→3`. El primer número son los trozos de 512 B que se leyeron distinto al empezar. El segundo son los que siguen sin confirmar al terminar. Si el segundo es 0, el archivo quedó bien leído.

Al final de cada tanda aparece una tabla con los parciales y fallidos, con su daño y sus errores. Si alguno todavía puede mejorar, se muestra el comando para intentarlo otra vez. Cada vez que lo repites, el script insiste el doble que la vez anterior.

Un parcial con `daño fijo` se leyó igual todas las veces pero no abre bien. Ese daño ya venía en el archivo, así que más intentos no lo arreglan.

### Resultado

```
/mnt/data/result/repaired/
├── DS1/...          fotos y videos, con las mismas subcarpetas
├── extra/           lo que no es foto ni video, todo junto
├── batches.md       tandas hechas y pendientes
├── not_copied.md    lo que no se copió y por qué
└── repair.log       detalle de cada archivo
```

El avance se guarda en `/mnt/data/result/.repair`, una carpeta oculta. No la borres hasta terminar.

> No desconectes la memoria mientras trabaja, y no la formatees hasta revisar los resultados.

---

## Optimize

Mide cada archivo y elige la compresión más ligera que conserva la calidad. Los videos salen en MP4 (H.265), los JPG siguen en JPG y los PNG se comprimen sin pérdida.

Copia el original, sin cambios, cuando:

- un **video** pesa menos de 10 MB (se cambia con `--min-size`) o no baja de peso
- una **foto** ahorra menos del 10 %
- el archivo está dañado o ya usa un formato moderno

```bash
python3 optimize.py <input> <output> [--quality <N>] [--denoise <auto|si|no>] [--min-size <MB>]
```

Ejemplos:

```bash
# Una carpeta completa
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/

# Un solo video o una sola imagen
python3 optimize.py /mnt/data/result/repaired/DS1/playa.mp4 /mnt/data/result/optimize/
python3 optimize.py /mnt/data/result/repaired/DS1/foto.jpg /mnt/data/result/optimize/
```

### Parámetros

| Parámetro                  | Qué hace                                                | Por defecto |
| -------------------------- | ------------------------------------------------------- | ----------- |
| `--quality <N>`            | Parecido con el original, de 70 a 98. Más alto pesa más | `95`        |
| `--denoise <auto\|si\|no>` | Limpia el ruido: si lo detecta, siempre o nunca         | `auto`      |
| `--min-size <MB>`          | Copia tal cual los videos más ligeros. `0`: ninguno     | `10`        |

```bash
# Más calidad, algo más de peso
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/ --quality 97

# Más ligero, para compartir
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/ --quality 88

# Limpiar siempre el ruido, por ejemplo en videos de noche
python3 optimize.py /mnt/data/result/repaired/DS1/noche /mnt/data/result/optimize/ --denoise si

# No tocar nunca la imagen, y con más calidad
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/ --denoise no --quality 97

# Optimizar también los videos de 5 a 10 MB
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/ --min-size 5

# Optimizar todos los videos, sin importar el peso
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/ --min-size 0
```

### Estados

| Icono | Significa                                      |
| ----- | ---------------------------------------------- |
| `✓`   | Optimizado                                     |
| `=`   | Copiado sin cambios (el motivo está en el log) |
| `✗`   | Fallido                                        |

### Resultado

```
/mnt/data/result/optimize/optimized/
├── DS1/...          los archivos, con las mismas subcarpetas
└── optimize.log     qué pasó con cada uno
```

> Si cambias los nombres dentro de `optimized/` y repites el comando, los volverá a crear.

---

## Los dos juntos

Primero reparar y después optimizar. Así nunca se comprime un video dañado que todavía se podía arreglar:

```bash
python3 repair.py /run/media/fer/DS1 /mnt/data/result --all
python3 optimize.py /mnt/data/result/repaired/ /mnt/data/result/optimize/
```

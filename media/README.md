# media

| Script | Para qué |
|---|---|
| [`optimize.py`](#optimize) | Baja el peso de fotos y videos cuidando la calidad |
| [`repair.py`](#repair) | Copia y repara fotos y videos de una USB o tarjeta que lee mal |

Los dos se usan igual, y las dos rutas son **obligatorias**:

```bash
python3 SCRIPT.py ENTRADA SALIDA [opciones]
```

- **ENTRADA**: una carpeta, con todas sus subcarpetas, o un solo video o imagen. Nunca se modifica.
- **SALIDA**: siempre una carpeta. Dentro se crea `optimized/` o `repaired/`, con las mismas subcarpetas.
- **Ctrl+C** guarda el avance. Al repetir el mismo comando, continúa.

**Requisitos:** Linux, Python 3.11 o superior, `ffmpeg`, `rich`, `Pillow` y `libjpeg-turbo`. En Arch:

```bash
sudo pacman -S --needed ffmpeg python-rich python-pillow libjpeg-turbo
```

`oxipng` es opcional: ayuda a comprimir mejor los PNG.

---

## Optimize

Mide cada archivo y elige la compresión más ligera que conserva la calidad. Los videos salen en MP4 (H.265), los JPG siguen en JPG y los PNG se comprimen sin pérdida. Si un archivo está dañado o no vale la pena comprimirlo, copia el original.

```bash
# Una carpeta completa
python3 optimize.py ~/Videos/viaje /mnt/data/result

# Un solo video o una sola imagen
python3 optimize.py ~/Videos/playa.mp4 /mnt/data/result
python3 optimize.py ~/Imágenes/foto.jpg /mnt/data/result
```

### Parámetros

| Parámetro | Qué hace | Por defecto |
|---|---|---|
| `--quality N` | Parecido con el original, de 70 a 98. Más alto pesa más | `95` |
| `--denoise auto\|si\|no` | Limpia el ruido: si lo detecta, siempre o nunca | `auto` |

```bash
# Más calidad, algo más de peso
python3 optimize.py ~/Videos/viaje /mnt/data/result --quality 97

# Más ligero, para compartir
python3 optimize.py ~/Videos/viaje /mnt/data/result --quality 88

# Limpiar siempre el ruido, por ejemplo en videos de noche
python3 optimize.py ~/Videos/noche /mnt/data/result --denoise si

# No tocar nunca la imagen, y con más calidad
python3 optimize.py ~/Videos/viaje /mnt/data/result --denoise no --quality 97
```

### Estados

| Icono | Significa |
|---|---|
| `✓` | Optimizado |
| `=` | Copiado sin cambios (el motivo está en el log) |
| `✗` | Fallido |

### Resultado

```
/mnt/data/result/optimized/
├── viaje/...        los archivos, con las mismas subcarpetas
└── optimize.log     qué pasó con cada uno
```

> Si cambias los nombres dentro de `optimized/` y repites el comando, los volverá a crear.

---

## Repair

Lee cada archivo varias veces, compara las lecturas y se queda con los datos correctos. Sirve cuando la memoria **a veces** lee bien. Si el daño ya es fijo, guarda la mejor versión posible.

El trabajo se divide en **tandas** de unos 30 minutos. Sin opciones, muestra el pronóstico y pregunta cuál ejecutar.

```bash
# Ver el pronóstico y elegir la tanda
python3 repair.py /run/media/usuario/USB /mnt/data/result

# Un solo video o una sola imagen (sin tandas)
python3 repair.py /run/media/usuario/USB/playa.mp4 /mnt/data/result
python3 repair.py /run/media/usuario/USB/foto.jpg /mnt/data/result
```

### Parámetros

`--next`, `--batch` y `--all` son para carpetas y se usa solo uno a la vez.

| Parámetro | Qué hace | Por defecto |
|---|---|---|
| `--next` | Ejecuta la siguiente tanda pendiente | |
| `--batch N` | Ejecuta la tanda `N`, o `final` para los archivos difíciles | |
| `--all` | Ejecuta todas, incluida la final | |
| `--minutes N` | Duración aproximada de cada tanda | `30` |
| `--attempts N` | Intentos por cada trozo dañado | `1000` (final: `5000`) |

```bash
# Seguir con la siguiente tanda
python3 repair.py /run/media/usuario/USB /mnt/data/result --next

# Una tanda específica
python3 repair.py /run/media/usuario/USB /mnt/data/result --batch 3

# Solo los archivos difíciles, al final
python3 repair.py /run/media/usuario/USB /mnt/data/result --batch final

# Todo de una vez, por ejemplo de noche
python3 repair.py /run/media/usuario/USB /mnt/data/result --all

# Tandas más cortas, de unos 10 minutos
python3 repair.py /run/media/usuario/USB /mnt/data/result --minutes 10 --next

# Insistir más con los difíciles
python3 repair.py /run/media/usuario/USB /mnt/data/result --batch final --attempts 10000
```

### Estados

| Icono | Significa |
|---|---|
| `✓` | Sano: se copió tal cual |
| `◆` | Reparado |
| `▲` | Parcial: es la mejor versión, pero aún tiene fallos |
| `✗` | Fallido: no se pudo leer |
| `+` | Extra: no es foto ni video; se copia sin revisar |

### Resultado

```
/mnt/data/result/repaired/
├── USB/...          fotos y videos, con las mismas subcarpetas
├── extra/           lo que no es foto ni video, todo junto
├── batches.md       tandas hechas y pendientes
├── not_copied.md    lo que no se copió y por qué
└── repair.log       detalle de cada archivo
```

El avance se guarda en `/mnt/data/result/.repair`, una carpeta oculta. No la borres hasta terminar.

> No desconectes la memoria mientras trabaja, y no la formatees hasta revisar los resultados.

---

## Los dos juntos

Primero reparar y después optimizar. Así nunca se comprime un video dañado que todavía se podía arreglar:

```bash
python3 repair.py /run/media/usuario/USB /mnt/data/result --all
python3 optimize.py /mnt/data/result/repaired /mnt/data/result
```

# Design

## Context

Ver proposal.md (Why). Este change es dueño de `install.sh`, el layout de `vendor/`, `.gitignore` y `enhancer/doctor.py` (ver "Dueños por change" en `docs/arquitectura.md`). El contrato de `enhancer/tools.py` (`find`, `models_dir`, `run`, `ToolMissing`, `ToolFailed`) lo posee `nucleo-cli`; aquí solo se consume, sin cambiarlo. `cli.py` (de `nucleo-cli`) llama a `doctor.main()`. Ambos changes corren en paralelo, así que `doctor` se prueba con `tools` simulado.

## Goals / Non-Goals

**Goals:**
- Un comando que deja la máquina lista y puede repetirse sin efectos secundarios.
- Versiones y contenido de los binarios reproducibles (versión y hash fijos).
- Un diagnóstico que degrada con gracia: reporta lo que sirve y lo que no.

**Non-Goals:**
- Actualizar binarios, soportar otras plataformas o GPU, o empaquetar en venv/Docker.
- Que `doctor` instale algo: solo informa el comando de arreglo.

## Decisions

**1. Zips oficiales en `vendor/` en lugar de paquetes AUR.** La carpeta queda autocontenida, con versiones fijas y sin depender de AUR helpers ni compilar. Alternativas: AUR (`realesrgan-ncnn-vulkan`, `rife-ncnn-vulkan`; versiones variables, compilación, requiere helper); compilar desde fuente (lento, exige toolchain y Vulkan SDK). `tools.find` ya busca primero en `vendor/bin/`, por lo que un binario del sistema también funciona si el usuario lo prefiere.

**2. SHA-256 fijado en el script.** Los hashes viven como constantes al inicio de `install.sh`, junto a la URL y el nombre del zip. Protege contra descargas truncadas y contra un asset reemplazado en GitHub. Alternativa: confiar en HTTPS sin hash (no detecta corrupción ni cambios de asset). Los hashes reales aún no se conocen: una tarea los calcula descargando los zips una vez y los fija. Si cambia la versión, se cambian URL y hash en un solo lugar.

**3. Idempotencia por presencia del resultado, no por marcadores.** Cada pieza se considera instalada si existen su binario ejecutable y su carpeta de modelos esperada; si no, se descarga a un archivo temporal, se verifica, se extrae a un directorio temporal y solo entonces se mueve a `vendor/`. Una interrupción no deja piezas a medias. Alternativa: archivo de estado (se desincroniza con el disco).

**4. Solo se conserva `rife-v4.6`.** El zip de RIFE pesa unos 430 MB por traer muchos modelos; se extrae solo lo necesario y se borra el zip. Se acepta la descarga completa porque el release no ofrece assets por modelo. `--no-rife` evita esa descarga.

**5. Pacman con `--needed`, sin reimplementar un gestor.** En Arch se llama a `sudo pacman -S --needed`; en otras distribuciones se imprime la lista y se sigue, porque el paso de `vendor/` no depende de pacman. Alternativa: detectar apt/dnf (fuera de alcance, multiplicaría la matriz de pruebas). La detección de Arch se hace con `/etc/arch-release` o `pacman` en PATH.

**6. `doctor` es una lista de chequeos independientes.** Cada chequeo es una función pura que devuelve un resultado (estado, detalle, arreglo) y atrapa sus propios errores (`ToolMissing`, `ToolFailed`, cualquier excepción), de modo que uno roto no oculta a los demás. Los modos disponibles se derivan de los resultados. Solo usa `enhancer.tools` para localizar y ejecutar; nunca `subprocess`. Los chequeos de ffmpeg consultan `-encoders` y `-filters`. Alternativa: abortar en el primer fallo (obliga a arreglar de a uno y esconde el panorama).

**7. Los fallos de IA son advertencias.** El modo `clean` es útil por sí solo y solo necesita ffmpeg, así que el código de salida depende únicamente de él. Alternativa: exigir todo (haría fallar el doctor en máquinas donde el usuario eligió `--no-ai`).

**8. GPU: `vulkaninfo --summary` y, si no existe, prueba real.** `vulkaninfo` es rápido y no depende de los binarios de vendor. Si falta, se genera con ffmpeg un PNG de 64x64 y se ejecuta Real-ESRGAN sobre él en un directorio temporal: es lo más cercano a lo que usará el modo `ai`. Alternativa: solo la prueba real (más lenta y requiere Real-ESRGAN para evaluar la GPU de RIFE).

**9. Pruebas.** `doctor` se prueba con `monkeypatch` sobre `enhancer.tools` y una función de salida inyectable; `install.sh` con `bash -n`, `shellcheck` si existe y `--help`. No se prueban las descargas reales (red y 430 MB); se verifican a mano en la tarea de integración.

## Risks / Trade-offs

- [Hash incorrecto o release que cambia] → Tarea explícita para calcularlos de la fuente real y un mensaje de error que nombra el archivo y el hash esperado.
- [GitHub caído o sin red] → `curl --fail --retry`, mensaje con cómo reintentar; lo ya instalado no se pierde.
- [Zip de 430 MB agota disco o tiempo] → `--no-rife`; el zip se borra al terminar.
- [Binarios de 2022 sin soporte futuro] → Aceptado: versión fijada a propósito; actualizar es un cambio manual de constantes.
- [Nombres de paquetes distintos entre ffmpeg de Arch y variantes] → `doctor` revisa capacidades reales (libx265, vidstab), no el nombre del paquete.
- [`tools.py` aún no existe durante la ola 1] → Los tests lo simulan; la integración real se confirma cuando ambos changes estén aplicados.

## Migration Plan

Sin migración: es greenfield. Para volver atrás basta borrar `vendor/`; `install.sh` lo recrea.

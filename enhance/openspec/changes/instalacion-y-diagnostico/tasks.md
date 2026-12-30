## 1. Base del repositorio

- [ ] 1.1 Crear `.gitignore` de `enhance/` con `vendor/`, `__pycache__/`, `.pytest_cache/` y carpetas de salida de pruebas. Verificar: tras crear `vendor/bin/x` y `__pycache__/`, `git status --short` no los lista.

## 2. install.sh: esqueleto y opciones

- [ ] 2.1 Crear `install.sh` ejecutable con `set -euo pipefail`, constantes de versión/URL/hash al inicio, funciones cortas y mensajes en español. Verificar: `bash -n install.sh` sin errores.
- [ ] 2.2 Implementar el parseo de `--no-ai`, `--no-rife`, `--help` y el error por opción desconocida (código distinto de 0). Verificar: `./install.sh --help` imprime el uso y sale con 0; `./install.sh --nope` sale con código distinto de 0.
- [ ] 2.3 Escribir `tests/test_install_sh.py`: `bash -n install.sh` pasa, `shellcheck install.sh` pasa (saltar con `skipif` si no está instalado), `--help` imprime el uso y menciona `--no-ai` y `--no-rife`, y una opción desconocida falla. Verificar: `python -m pytest tests/test_install_sh.py -q`.

## 3. install.sh: dependencias de sistema

- [ ] 3.1 Detectar Arch e instalar con `sudo pacman -S --needed` ffmpeg, python, python-rich, python-pytest, vulkan-intel, vulkan-icd-loader, vulkan-tools, unzip y curl (ruff opcional, solo se sugiere). En otras distros, imprimir la lista y continuar. Verificar: en Arch la segunda ejecución no reinstala nada; simulando no-Arch (variable de entorno de prueba o PATH sin pacman) se imprime la lista y el script continúa.

## 4. install.sh: binarios de IA

- [ ] 4.1 Calcular los SHA-256 reales: descargar una vez `realesrgan-ncnn-vulkan-20220424-ubuntu.zip` (release `v0.2.5.0` de xinntao/Real-ESRGAN) y `rife-ncnn-vulkan-20221029-ubuntu.zip` (release `20221029` de nihui/rife-ncnn-vulkan), ejecutar `sha256sum` y fijar los valores en las constantes de `install.sh`. Los hashes aún no se conocen; no inventarlos. Verificar: `sha256sum` de cada zip coincide con la constante.
- [ ] 4.2 Implementar una función de descarga con `curl --fail --location --retry`, verificación de SHA-256 y borrado del zip si no coincide, con mensaje que nombra el archivo y el hash esperado. Verificar: alterar a mano una constante hace abortar al script sin extraer nada y sin dejar el zip.
- [ ] 4.3 Instalar Real-ESRGAN: extraer a un directorio temporal, mover el binario a `vendor/bin/` con `chmod +x` y los modelos a `vendor/models/realesrgan/`, borrar el zip. Verificar: `vendor/bin/realesrgan-ncnn-vulkan -h` se ejecuta y existen modelos en `vendor/models/realesrgan/`.
- [ ] 4.4 Instalar RIFE: igual que 4.3, conservando solo `rife-v4.6` en `vendor/models/rife/`; respetar `--no-rife`. Verificar: existe `vendor/models/rife/rife-v4.6/` y ningún otro modelo; con `--no-rife` no se descarga RIFE.
- [ ] 4.5 Hacer ambos pasos idempotentes (omitir si binario y modelos ya existen) y respetar `--no-ai`. Verificar: segunda ejecución sin descargas y con código 0; `./install.sh --no-ai` no crea `vendor/`.
- [ ] 4.6 Al final, ejecutar `python3 enhance.py doctor` si `enhance.py` existe; si no, omitirlo sin error. Verificar: ambos casos observados con y sin `enhance.py`.

## 5. doctor: chequeos

- [ ] 5.1 Crear `enhancer/doctor.py` con un resultado inmutable por chequeo (estado ok/warn/fail, detalle, arreglo) y un envoltorio que convierte cualquier excepción en una fila de error. Usar solo `enhancer.tools` (`find`, `models_dir`, `run`). Verificar: `tests/test_doctor.py` prueba que un chequeo que lanza no impide a los demás.
- [ ] 5.2 Implementar chequeos de Python 3.11+ y de importación de `rich`. Verificar: test con versión simulada menor a 3.11 produce fallo con la versión requerida.
- [ ] 5.3 Implementar chequeos de ffmpeg/ffprobe, libx265 (`-encoders`) y vidstab (`-filters`), con el comando de arreglo en cada fallo. Verificar: tests con `tools` simulado cubren ausente, sin libx265, sin vidstab y todo correcto.
- [ ] 5.4 Implementar chequeos de Real-ESRGAN + modelos y RIFE + `rife-v4.6` como advertencias con `./install.sh` como arreglo. Verificar: tests con binario ausente y con modelos ausentes dan advertencia, no fallo.
- [ ] 5.5 Implementar el chequeo de GPU: `vulkaninfo --summary`; si no está, ejecutar Real-ESRGAN sobre un PNG mínimo generado en un directorio temporal. Verificar: tests cubren con GPU, sin dispositivos, y sin `vulkaninfo` (camino de la prueba real).

## 6. doctor: salida y modos

- [ ] 6.1 Derivar los modos disponibles (`clean`: ffmpeg ok; `ai`: Real-ESRGAN y GPU; `fps`: RIFE y GPU) y definir `main() -> int` que devuelve 0 si `clean` puede correr y 1 si no. Verificar: tests de las combinaciones solo clean, clean+ai, todo y nada.
- [ ] 6.2 Imprimir la tabla `rich` en español con ✓ / ✗ / ! y el arreglo por cada fila no correcta, y una línea final con los modos disponibles. Verificar: test que captura la salida y comprueba símbolos, arreglos y la línea de modos; revisión visual con `python3 -c "from enhancer import doctor; doctor.main()"` en la máquina real.

## 7. Documentación e integración

- [ ] 7.1 Agregar la sección "Instalación" a `README.md` (crear el archivo solo con esa sección si `nucleo-cli` aún no lo hizo): `./install.sh`, opciones, `python3 enhance.py doctor`, requisitos, tono de `media/README.md`. Verificar: leer la sección y ejecutar sus comandos tal cual.
- [ ] 7.2 Verificación de punta a punta en la máquina: `./install.sh`, segunda ejecución sin descargas, `python3 enhance.py doctor` con los tres modos disponibles. Verificar: salida observada; `ruff check .` (si está instalado) y `python -m pytest -q` en verde.

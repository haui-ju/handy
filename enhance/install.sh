#!/usr/bin/env bash
# Instala las dependencias de enhance: paquetes de sistema, entorno de Python (uv)
# y binarios de IA en vendor/. Objetivos: video, image (sin objetivo: los dos).
# Es idempotente: repetirlo solo completa lo que falta.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$ROOT/vendor"
VIDEO_VENDOR="$VENDOR/video"   # binarios y modelos de la herramienta de video

# --- Versiones fijadas (cambiar URL y hash juntos) ---------------------------
ESRGAN_URL="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-ubuntu.zip"
ESRGAN_SHA256="e5aa6eb131234b87c0c51f82b89390f5e3e642b7b70f2b9bbe95b6a285a40c96"
RIFE_URL="https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/rife-ncnn-vulkan-20221029-ubuntu.zip"
RIFE_SHA256="1e2c7ee7fa7daa326542d50622f0afedc80cf6f1858bda411d16385ffa5cdf68"
RIFE_MODEL="rife-v4.6"
OPENVINO_WEIGHTS_URL="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-animevideov3.pth"
OPENVINO_WEIGHTS_SHA256="b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d"
OPENVINO_DIR="$VIDEO_VENDOR/models/openvino"
LUTS_URL="https://rawtherapee.com/shared/HaldCLUT.zip"
LUTS_SHA256="0ffca81f30c72d7bbb85adab0ed98bbdeb0e1034cd6f5986f9f993bb66999dc2"
LUTS_DIR="$VENDOR/luts/rawtherapee"

PACMAN_PACKAGES=(ffmpeg vulkan-intel vulkan-icd-loader vulkan-tools unzip curl uv)
# Motor rápido (OpenVINO en la GPU): runtime OpenCL y Level Zero de Intel. Opcionales: sin ellos
# --model rapido cae a ncnn.
OPENVINO_PACKAGES=(intel-compute-runtime level-zero-loader)
OPTIONAL_PACKAGES=(ruff shellcheck)

WITH_VIDEO=0
WITH_IMAGE=0
WITH_AI=1
WITH_RIFE=1
WITH_LUTS=0
WORK_DIR=""
EXTRACTED=""

usage() {
  cat <<'USAGE'
Uso: ./install.sh [video] [image] [opciones]

Instala las dependencias de sistema (pacman en Arch), crea el entorno de
Python con uv (uv sync --frozen, versiones de uv.lock; incluye OpenVINO y NNCF
para el motor rápido) y descarga a vendor/video/ los binarios de Real-ESRGAN y
RIFE y los pesos del motor rápido, verificando su SHA-256.

Objetivos (sin ninguno se instalan los dos):
  video       herramienta de video (video/)
  image       herramienta de imagen (todavía no hay nada que descargar)

Opciones:
  --no-ai     no descarga nada a vendor/ (solo dependencias de sistema)
  --no-rife   omite RIFE (unos 430 MB); Real-ESRGAN sí se instala
  --luts      descarga además los LUT de película de RawTherapee (HaldCLUT,
              unos 400 MB, CC BY-SA 4.0) a vendor/luts/rawtherapee/
  --help      muestra esta ayuda

Variable de entorno:
  ENHANCE_SKIP_PACMAN=1   no usa pacman: solo informa los paquetes faltantes
  ENHANCE_SKIP_UV=1       no crea el entorno de Python (omite uv sync)
USAGE
}

log() { printf '%s\n' "$*"; }
warn() { printf '! %s\n' "$*" >&2; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

cleanup() {
  if [[ -n "$WORK_DIR" ]]; then rm -rf "$WORK_DIR"; fi
}
trap cleanup EXIT

init_work_dir() {
  mkdir -p "$VENDOR"
  WORK_DIR="$(mktemp -d "$VENDOR/.tmp.XXXXXX")"
}

parse_args() {
  local arg
  for arg in "$@"; do
    case "$arg" in
      video) WITH_VIDEO=1 ;;
      image) WITH_IMAGE=1 ;;
      --no-ai) WITH_AI=0 ;;
      --no-rife) WITH_RIFE=0 ;;
      --luts) WITH_LUTS=1 ;;
      --help | -h) usage; exit 0 ;;
      *) printf 'Opción desconocida: %s\n\n' "$arg" >&2; usage >&2; exit 2 ;;
    esac
  done
  if ((WITH_VIDEO == 0 && WITH_IMAGE == 0)); then
    WITH_VIDEO=1
    WITH_IMAGE=1
  fi
}

# --- Dependencias de sistema -------------------------------------------------
is_arch() {
  [[ -f /etc/arch-release ]] || command -v pacman >/dev/null 2>&1
}

# Un uv ya presente en el PATH (pacman, ~/.local/bin, etc.) cuenta como instalado.
package_installed() {
  if [[ "$1" == "uv" ]] && command -v uv >/dev/null 2>&1; then return 0; fi
  pacman -Q "$1" >/dev/null 2>&1
}

missing_packages() {
  local pkg
  for pkg in "$@"; do
    package_installed "$pkg" || printf '%s\n' "$pkg"
  done
}

install_system_packages() {
  local missing=()
  if [[ "${ENHANCE_SKIP_PACMAN:-0}" == "1" ]] || ! is_arch; then
    log "Instala a mano estos paquetes: ${PACMAN_PACKAGES[*]}"
    log "Recomendados (opcionales): ${OPTIONAL_PACKAGES[*]}"
    return 0
  fi
  mapfile -t missing < <(missing_packages "${PACMAN_PACKAGES[@]}")
  if ((${#missing[@]} == 0)); then
    log "Paquetes de sistema: ya están instalados."
  else
    log "Instalando paquetes faltantes: ${missing[*]}"
    sudo pacman -S --needed "${missing[@]}" ||
      die "pacman falló. Reintenta: sudo pacman -S --needed ${missing[*]}"
  fi
  suggest_optional
}

suggest_optional() {
  local opt=()
  mapfile -t opt < <(missing_packages "${OPTIONAL_PACKAGES[@]}")
  if ((${#opt[@]} > 0)); then
    log "Opcionales sin instalar (desarrollo): sudo pacman -S --needed ${opt[*]}"
  fi
}

report_missing_after_skip() {
  local missing=()
  is_arch || return 0
  mapfile -t missing < <(missing_packages "${PACMAN_PACKAGES[@]}" "${OPTIONAL_PACKAGES[@]}")
  if ((${#missing[@]} > 0)); then
    warn "Faltan paquetes de sistema: ${missing[*]}"
    warn "Instálalos con: sudo pacman -S --needed ${missing[*]}"
  fi
}

# --- Descarga verificada -----------------------------------------------------
download_verified() {
  local url="$1" expected="$2" dest="$3" actual
  log "Descargando $(basename "$url")..." >&2
  curl --fail --silent --show-error --location --retry 3 --retry-delay 2 --output "$dest" "$url" ||
    { rm -f "$dest"; die "no se pudo descargar $url. Revisa tu conexión y vuelve a ejecutar ./install.sh"; }
  actual="$(sha256sum "$dest" | cut -d' ' -f1)"
  if [[ "$actual" != "$expected" ]]; then
    rm -f "$dest"
    die "SHA-256 distinto para $(basename "$url"): esperado $expected, obtenido $actual"
  fi
}

fetch_and_extract() {
  # fetch_and_extract NAME URL SHA256 -> deja el contenido en $EXTRACTED
  local name="$1"
  mkdir -p "$WORK_DIR/$name"
  download_verified "$2" "$3" "$WORK_DIR/$name/pkg.zip"
  unzip -q "$WORK_DIR/$name/pkg.zip" -d "$WORK_DIR/$name/out"
  rm -f "$WORK_DIR/$name/pkg.zip"
  EXTRACTED="$WORK_DIR/$name/out"
}

esrgan_installed() {
  [[ -x "$VIDEO_VENDOR/bin/realesrgan-ncnn-vulkan" ]] &&
    compgen -G "$VIDEO_VENDOR/models/realesrgan/*.param" >/dev/null
}

rife_installed() {
  [[ -x "$VIDEO_VENDOR/bin/rife-ncnn-vulkan" ]] &&
    [[ -d "$VIDEO_VENDOR/models/rife/$RIFE_MODEL" ]]
}

install_esrgan() {
  local out
  if esrgan_installed; then
    log "Real-ESRGAN: ya está instalado."
    return 0
  fi
  fetch_and_extract esrgan "$ESRGAN_URL" "$ESRGAN_SHA256"
  out="$EXTRACTED"
  mkdir -p "$VIDEO_VENDOR/bin" "$VIDEO_VENDOR/models"
  rm -rf "$VIDEO_VENDOR/models/realesrgan"
  mv "$out/models" "$VIDEO_VENDOR/models/realesrgan"
  install -m 755 "$out/realesrgan-ncnn-vulkan" "$VIDEO_VENDOR/bin/realesrgan-ncnn-vulkan"
  log "Real-ESRGAN: instalado."
}

install_rife() {
  local out root
  if ((WITH_RIFE == 0)); then
    log "RIFE: omitido (--no-rife)."
    return 0
  fi
  if rife_installed; then
    log "RIFE: ya está instalado."
    return 0
  fi
  fetch_and_extract rife "$RIFE_URL" "$RIFE_SHA256"
  out="$EXTRACTED"
  root="$(find "$out" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  mkdir -p "$VIDEO_VENDOR/bin" "$VIDEO_VENDOR/models/rife"
  rm -rf "${VIDEO_VENDOR:?}/models/rife/$RIFE_MODEL"
  mv "$root/$RIFE_MODEL" "$VIDEO_VENDOR/models/rife/$RIFE_MODEL"
  install -m 755 "$root/rife-ncnn-vulkan" "$VIDEO_VENDOR/bin/rife-ncnn-vulkan"
  log "RIFE: instalado ($RIFE_MODEL)."
}

openvino_weights_installed() {
  [[ -f "$OPENVINO_DIR/realesr-animevideov3.pth" ]] &&
    [[ "$(sha256sum "$OPENVINO_DIR/realesr-animevideov3.pth" | cut -d' ' -f1)" == "$OPENVINO_WEIGHTS_SHA256" ]]
}

# Pesos del modo `--model calidad` (mismo release oficial que animevideov3).
OPENVINO_BASE_URL="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0"
CALIDAD_WEIGHTS=(
  "realesr-general-x4v3.pth:8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292"
  "realesr-general-wdn-x4v3.pth:1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca"
)

install_calidad_weights() {
  local entry file digest
  mkdir -p "$OPENVINO_DIR"
  for entry in "${CALIDAD_WEIGHTS[@]}"; do
    file="${entry%%:*}"
    digest="${entry##*:}"
    if [[ -f "$OPENVINO_DIR/$file" &&
      "$(sha256sum "$OPENVINO_DIR/$file" | cut -d' ' -f1)" == "$digest" ]]; then
      continue
    fi
    download_verified "$OPENVINO_BASE_URL/$file" "$digest" "$OPENVINO_DIR/$file"
  done
  log "Modo calidad: pesos instalados."
}

install_openvino_weights() {
  if openvino_weights_installed; then
    log "Motor rápido: pesos ya instalados."
    return 0
  fi
  mkdir -p "$OPENVINO_DIR"
  download_verified "$OPENVINO_WEIGHTS_URL" "$OPENVINO_WEIGHTS_SHA256" "$OPENVINO_DIR/realesr-animevideov3.pth"
  log "Motor rápido: pesos instalados (la red se construye al primer uso de cada tamaño)."
}

report_openvino_packages() {
  local missing=()
  is_arch || return 0
  mapfile -t missing < <(missing_packages "${OPENVINO_PACKAGES[@]}")
  if ((${#missing[@]} > 0)); then
    warn "Motor rápido: faltan paquetes de GPU: ${missing[*]}"
    warn "Instálalos con: sudo pacman -S --needed ${missing[*]}"
  fi
}

install_ai_binaries() {
  if ((WITH_AI == 0)); then
    log "Binarios de IA: omitidos (--no-ai)."
    return 0
  fi
  init_work_dir
  install_esrgan
  install_rife
  install_openvino_weights
  install_calidad_weights
  report_openvino_packages
}

# --- LUT de película (opcional, --luts) ---------------------------------------
luts_installed() {
  [[ -f "$LUTS_DIR/ATRIBUCION.md" ]] && compgen -G "$LUTS_DIR/*/*/*.png" >/dev/null
}

write_luts_attribution() {
  cat >"$LUTS_DIR/ATRIBUCION.md" <<ATTRIBUTION
# RawTherapee Film Simulation Collection

Colección de HaldCLUT (emulación de película), versión 2015-09-20.

- Licencia: Creative Commons Attribution-ShareAlike 4.0 (CC BY-SA 4.0),
  https://creativecommons.org/licenses/by-sa/4.0/
- Autores: Pat David, Pavlov Dmitry, Michael Ezra
- Origen: $LUTS_URL
  (más información: https://rawpedia.rawtherapee.com/Film_Simulation)
- SHA-256 del zip original: $LUTS_SHA256

Los nombres de marca que aparecen en los archivos son solo informativos: indican
qué película se aproxima. Los autores no están afiliados a esas marcas.
Los LUT no se modificaron; si los adaptas y los redistribuyes, la licencia
exige atribución y la misma licencia.
ATTRIBUTION
}

install_luts() {
  local root
  if ((WITH_LUTS == 0)); then return 0; fi
  if luts_installed; then
    log "LUT de película: ya están instalados."
    return 0
  fi
  [[ -n "$WORK_DIR" ]] || init_work_dir
  fetch_and_extract luts "$LUTS_URL" "$LUTS_SHA256"
  root="$EXTRACTED/HaldCLUT"
  [[ -d "$root" ]] || die "el pack de LUT no tiene la estructura esperada (falta HaldCLUT/)"
  rm -rf "${LUTS_DIR:?}"
  mkdir -p "$VENDOR/luts"
  mv "$root" "$LUTS_DIR"
  write_luts_attribution
  log "LUT de película: instalados en vendor/luts/rawtherapee/ (CC BY-SA 4.0)."
}

# --- Entorno de Python (uv) ---------------------------------------------------
setup_python_env() {
  if [[ "${ENHANCE_SKIP_UV:-0}" == "1" ]]; then
    log "Entorno de Python: omitido (ENHANCE_SKIP_UV=1)."
    return 0
  fi
  command -v uv >/dev/null 2>&1 ||
    die "uv no está instalado. En Arch: sudo pacman -S --needed uv. En otras distribuciones: https://docs.astral.sh/uv/getting-started/installation/"
  log "Creando el entorno de Python con uv..."
  (cd "$ROOT" && uv sync --frozen --all-packages --group openvino) ||
    die "uv sync falló. Si uv.lock está desactualizado, ejecuta: uv lock"
}

run_doctor() {
  if [[ -f "$ROOT/video/enhance.py" ]] && command -v uv >/dev/null 2>&1; then
    log ""
    (cd "$ROOT/video" && uv run enhance.py doctor) || true
  fi
}

main() {
  parse_args "$@"
  install_system_packages
  setup_python_env
  if ((WITH_VIDEO)); then install_ai_binaries; fi
  if ((WITH_IMAGE)); then log "Imagen: todavía no hay nada que instalar."; fi
  install_luts
  report_missing_after_skip
  if ((WITH_VIDEO)); then run_doctor; fi
}

main "$@"

"""Pure functions turning each YAML section into ffmpeg filter fragments.

Every scale factor is a named constant below (calibrated by eye, see docs/investigacion-filtros.md
and the contact sheets of the `filtros` change). A function returns "" (or an empty list) when its
section changes nothing. Values `v` are Lightroom-style controls from -100 to 100 unless noted.
"""
from __future__ import annotations

import math
from pathlib import Path

from enhance_shared.grading.schema import (
    Basic,
    ColorAdjust,
    ColorGrade,
    ColorMix,
    Correction,
    Curve,
    Detail,
    Effects,
    Lut,
    Points,
    Zone,
)

# ffmpeg's colorlevels is broken in gbrp10le/gbrp12le, so the color block works in 16 bit.
WORKING_FORMAT = "gbrp16le"
# ffmpeg's haldclut mixes up the planes of planar gbr formats (red and blue come out swapped),
# so it runs in packed 16-bit RGB.
HALD_FORMAT = "rgb48le"
# --- temperature (negative = cooler; in ffmpeg a HIGHER kelvin value looks bluer) ---
TEMP_NEUTRAL_K = 6500.0
TEMP_K_PER_POINT = 30.0
TEMP_PRESERVE_LIGHTNESS = 0.5
# --- exposure: video is gamma-encoded, so 1 EV of light is about 1/2.2 EV on the pixel values ---
EXPOSURE_GAMMA = 2.2
# --- tint (positive = magenta, so green is removed) ---
TINT_PER_POINT = 0.0012
# --- contrast / saturation / vibrance ---
CONTRAST_PER_POINT = 0.004
CONTRAST_X = 0.20                    # S curve: points this far from mid grey
CONTRAST_END = 0.08                  # ... and this far from black and white, where
CONTRAST_END_SLOPE = 0.85            # the slope never goes below this
SATURATION_PER_POINT = 0.01
VIBRANCE_PER_POINT = 0.012
# --- tone curve: (x of the point, how far v=100 moves it) ---
BLACKS_X, BLACKS_SHIFT = 0.10, 0.10
DEEP_X = 0.04                        # extra point in the deep darks, see `tone_points`
SHADOWS_X, SHADOWS_SHIFT = 0.25, 0.20
HIGHLIGHTS_X, HIGHLIGHTS_SHIFT = 0.75, 0.20
WHITES_X, WHITES_SHIFT = 0.90, 0.12
# --- highlight shoulder and shadow toe (protection, last point-wise step) ---
# The ends stay just outside the near-white / near-black thresholds of `protection`, so the
# curve softens the way into pure white and black without hiding clipping.
PROTECTION_CURVE = ((0.0, 0.012), (0.10, 0.104), (0.25, 0.25), (0.70, 0.70), (0.85, 0.845),
                    (1.0, 0.984))
# --- texture / clarity: luma-only unsharp. ffmpeg's unsharp overflows with large kernels in
# 10-bit formats, so it runs in 8-bit yuv444p; 13x13 is the largest kernel it accepts ---
TEXTURE_PER_POINT = 0.015
TEXTURE_SIZE = 5
CLARITY_PER_POINT = 0.011
CLARITY_SIZE = 13
DETAIL_FORMAT = "yuv444p"
# --- haze (approximation: black point + contrast + saturation) ---
HAZE_BLACK_PER_POINT = 0.0004
HAZE_CONTRAST_PER_POINT = 0.003
HAZE_SATURATION_PER_POINT = 0.003
# --- HSL mixer ---
HUE_DEGREES_PER_POINT = 0.3
HSL_SATURATION_PER_POINT = 0.01
HSL_LUMINANCE_PER_POINT = 0.005
COMPOSITE_COLOR_SHARE = 0.5          # orange = red+yellow, purple = blue+magenta
HSL_RANGES = {
    "rojo": ("r", 1.0), "naranja": ("r+y", COMPOSITE_COLOR_SHARE), "amarillo": ("y", 1.0),
    "verde": ("g", 1.0), "aguamarina": ("c", 1.0), "azul": ("b", 1.0),
    "morado": ("b+m", COMPOSITE_COLOR_SHARE), "magenta": ("m", 1.0),
}
# --- color grading (colorbalance) ---
GRADE_PER_POINT = 0.003
# --- technical correction ---
CORRECT_TINT_PER_POINT = 0.002
DEFLICKER_SIZE = 7
DEBLOCK = {
    "suave": "deblock=filter=weak:block=8",
    "fuerte": "deblock=filter=strong:block=8:alpha=0.12:beta=0.07:gamma=0.06:delta=0.06",
}
# --- detail ---
SHARPEN_MAX = 150.0                  # `cantidad` 150 -> cas strength 1
HQDN3D_SPATIAL_PER_POINT = 0.06
HQDN3D_TEMPORAL_PER_POINT = 0.08
NLMEANS_MIN, NLMEANS_PER_POINT = 1.0, 0.07
NLMEANS_PATCH, NLMEANS_RESEARCH = 3, 7
NLMEANS_RESEARCH_FAST = 5                  # CPU path of the fast engine: half the cost, same look
DEBAND_PLACEBO_THRESHOLD = (1.0, 0.07)     # base, per point
DEBAND_PLACEBO_GRAIN = 3
DEBAND_CPU_THRESHOLD = (0.01, 0.0005)
# --- effects ---
VIGNETTE_MAX_ANGLE = 0.9             # ffmpeg: a LARGER angle darkens MORE (0 = none); v=-100
GRAIN_PER_POINT = 0.4
LUMA_WEIGHTS = (0.2126, 0.7152, 0.0722)


def num(value: float) -> str:
    """Compact number for filter arguments."""
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def quote(value: str | Path) -> str:
    """Quote a path for a filtergraph option (spaces, commas and colons are safe)."""
    return "'" + str(value).replace("'", "'\\''") + "'"


def _hue_rgb(hue: float) -> tuple[float, float, float]:
    """Unit direction of a hue in degrees (0 red, 120 green, 240 blue) as an RGB offset."""
    rad = math.radians(hue)
    return (math.cos(rad), math.cos(rad - 2 * math.pi / 3), math.cos(rad + 2 * math.pi / 3))


# ------------------------------------------------------------------ correction

def deflicker(correction: Correction) -> str:
    return f"deflicker=size={DEFLICKER_SIZE}" if correction.antiparpadeo else ""


def deblock(correction: Correction) -> str:
    return DEBLOCK.get(correction.quitar_bloques, "")


def white_balance(gains: tuple[float, float, float]) -> str:
    if all(abs(g - 1) < 0.002 for g in gains):
        return ""
    r, g, b = gains
    return f"colorchannelmixer=rr={num(r)}:gg={num(g)}:bb={num(b)}"


def levels(black: float, white: float) -> str:
    if black < 0.004 and white > 0.996:
        return ""
    ends = (f"{c}imin={num(black)}:{c}imax={num(white)}" for c in "rgb")
    return "colorlevels=" + ":".join(ends)


def zone_tint(correction: Correction) -> str:
    """colorcorrect: warm/cool push of shadows and highlights (positive = warmer)."""
    shadows = correction.tinte_sombras * CORRECT_TINT_PER_POINT
    lights = correction.tinte_luces * CORRECT_TINT_PER_POINT
    if not shadows and not lights:
        return ""
    return (f"colorcorrect=rl={num(shadows)}:bl={num(-shadows)}"
            f":rh={num(lights)}:bh={num(-lights)}")


# ------------------------------------------------------------------ basic

def exposure(basic: Basic) -> str:
    return f"exposure=exposure={num(basic.exposicion / EXPOSURE_GAMMA)}" if basic.exposicion else ""


def temperature(basic: Basic) -> str:
    if not basic.temperatura:
        return ""
    kelvin = TEMP_NEUTRAL_K - basic.temperatura * TEMP_K_PER_POINT
    return f"colortemperature=temperature={num(kelvin)}:pl={num(TEMP_PRESERVE_LIGHTNESS)}"


def tint(basic: Basic) -> str:
    if not basic.matiz:
        return ""
    green = -basic.matiz * TINT_PER_POINT
    return f"colorbalance=gs={num(green)}:gm={num(green)}:gh={num(green)}:pl=1"


def tone_points(basic: Basic) -> Points:
    """One master curve for blacks, shadows, highlights and whites (empty if all are 0)."""
    moves = ((BLACKS_X, basic.negros * BLACKS_SHIFT), (SHADOWS_X, basic.sombras * SHADOWS_SHIFT),
             (HIGHLIGHTS_X, basic.iluminaciones * HIGHLIGHTS_SHIFT),
             (WHITES_X, basic.blancos * WHITES_SHIFT))
    if not any(shift for _, shift in moves):
        return ()
    # A point on the straight line to the blacks point: without it pchip would bend the deep
    # darks (even a lifting curve would darken them).
    first = min(1.0, max(0.0, BLACKS_X + moves[0][1] / 100))
    points = [(0.0, 0.0), (DEEP_X, first * DEEP_X / BLACKS_X)]
    for x, shift in moves:
        y = min(1.0, max(0.0, x + shift / 100))
        points.append((x, max(y, points[-1][1])))
    points.append((1.0, 1.0))
    return tuple(points)


def _curves_arg(master: Points, red: Points = (), green: Points = (), blue: Points = ()) -> str:
    def fmt(points: Points) -> str:
        return " ".join(f"{num(x)}/{num(y)}" for x, y in points)
    parts = [f"{name}='{fmt(points)}'"
             for name, points in (("master", master), ("r", red), ("g", green), ("b", blue))
             if points]
    return "curves=" + ":".join(parts) + ":interp=pchip" if parts else ""


def basic_curve(basic: Basic) -> str:
    return _curves_arg(tone_points(basic))


def user_curve(curve: Curve) -> str:
    return _curves_arg(curve.maestra, curve.rojo, curve.verde, curve.azul)


def shoulder_toe() -> str:
    """Soft shoulder in the highlights and toe in the shadows."""
    return _curves_arg(PROTECTION_CURVE)


def haze_levels(basic: Basic) -> str:
    """[aproximado] Dehaze (+) darkens the black point; haze (-) lifts it."""
    black = basic.neblina * HAZE_BLACK_PER_POINT
    if black > 0:
        return f"colorlevels=rimin={num(black)}:gimin={num(black)}:bimin={num(black)}"
    if black < 0:
        lift = num(-black)
        return f"colorlevels=romin={lift}:gomin={lift}:bomin={lift}"
    return ""


def _contrast(basic: Basic) -> float:
    """Contrast factor at mid grey, with the haze contribution."""
    return (1 + basic.contraste * CONTRAST_PER_POINT) * (
        1 + basic.neblina * HAZE_CONTRAST_PER_POINT)


def contrast_curve(basic: Basic) -> str:
    """More contrast as an S curve: the asked slope at mid grey, and the ends stay at 0 and 1
    (a linear stretch would turn dark and light areas into flat black and white)."""
    contrast = _contrast(basic)
    if contrast - 1 < 1e-4:
        return ""
    spread = CONTRAST_X * contrast
    # Without a point next to each end, pchip would flatten a strong S there.
    end = CONTRAST_END * max(CONTRAST_END_SLOPE, (0.5 - spread) / (0.5 - CONTRAST_X))
    return _curves_arg(((0.0, 0.0), (CONTRAST_END, end), (0.5 - CONTRAST_X, 0.5 - spread),
                        (0.5, 0.5), (0.5 + CONTRAST_X, 0.5 + spread),
                        (1.0 - CONTRAST_END, 1.0 - end), (1.0, 1.0)))


def eq(basic: Basic) -> str:
    """Saturation and less contrast (with the haze contribution) in a single eq."""
    contrast = min(1.0, _contrast(basic))
    saturation = (1 + basic.saturacion * SATURATION_PER_POINT) * (
        1 + basic.neblina * HAZE_SATURATION_PER_POINT)
    if abs(contrast - 1) < 1e-4 and abs(saturation - 1) < 1e-4:
        return ""
    return f"eq=contrast={num(contrast)}:saturation={num(saturation)}"


def vibrance(basic: Basic) -> str:
    return f"vibrance=intensity={num(basic.intensidad * VIBRANCE_PER_POINT)}" if (
        basic.intensidad) else ""


def _unsharp(size: int, amount: float) -> str:
    return f"unsharp={size}:{size}:{num(amount)}:{size}:{size}:0"


def texture(basic: Basic) -> str:
    """[aproximado] Fine-detail contrast: small unsharp."""
    if not basic.textura:
        return ""
    return _unsharp(TEXTURE_SIZE, basic.textura * TEXTURE_PER_POINT)


def clarity(basic: Basic) -> str:
    """Mid-tone contrast: large unsharp (13x13 max in ffmpeg; 21x21 fails)."""
    if not basic.claridad:
        return ""
    return _unsharp(CLARITY_SIZE, basic.claridad * CLARITY_PER_POINT)


def luma_detail(basic: Basic) -> str:
    """Texture and clarity together, wrapped in 8-bit YUV so only luma is sharpened."""
    parts = [part for part in (texture(basic), clarity(basic)) if part]
    if not parts:
        return ""
    return ",".join([f"format={DETAIL_FORMAT}", *parts, f"format={WORKING_FORMAT}"])


# ------------------------------------------------------------------ color mix

def _hsl_one(adjust: ColorAdjust, colors: str, share: float) -> str:
    if not (adjust.tono or adjust.saturacion or adjust.luminancia):
        return ""
    return (f"huesaturation=colors={colors}"
            f":hue={num(adjust.tono * HUE_DEGREES_PER_POINT * share)}"
            f":saturation={num(adjust.saturacion * HSL_SATURATION_PER_POINT * share)}"
            f":intensity={num(adjust.luminancia * HSL_LUMINANCE_PER_POINT * share)}")


def color_mix(mix: ColorMix) -> list[str]:
    """One huesaturation per adjusted color; orange and purple are approximations."""
    fragments = (_hsl_one(getattr(mix, name), colors, share)
                 for name, (colors, share) in HSL_RANGES.items())
    return [fragment for fragment in fragments if fragment]


# ------------------------------------------------------------------ color grade

def _zone_offsets(zone: Zone) -> tuple[float, float, float]:
    strength = zone.saturacion * GRADE_PER_POINT
    return tuple(c * strength for c in _hue_rgb(zone.tono))  # type: ignore[return-value]


def color_grade(grade: ColorGrade) -> str:
    zones = (("s", grade.sombras), ("m", grade.medios), ("h", grade.luces))
    parts = []
    for letter, zone in zones:
        if zone.saturacion:
            red, green, blue = _zone_offsets(zone)
            parts += [f"r{letter}={num(red)}", f"g{letter}={num(green)}", f"b{letter}={num(blue)}"]
    # pl: tinting keeps the lightness, so a blue shadow does not turn into a black one
    return "colorbalance=" + ":".join(parts) if parts else ""


# ------------------------------------------------------------------ LUT

def lut(lut_section: Lut) -> str:
    """LUT blended by intensity. `.cube` uses lut3d; HaldCLUT `.png` is read with `movie=`."""
    if lut_section.path is None or lut_section.intensidad <= 0:
        return ""
    path = lut_section.path
    opacity = lut_section.intensidad / 100
    if path.suffix.lower() == ".png":
        return (f"split[l0][l1];movie={quote(path)},format={HALD_FORMAT}[hald];"
                f"[l1]format={HALD_FORMAT}[l2];[l2][hald]haldclut=interp=tetrahedral,"
                f"format={WORKING_FORMAT}[lg];[lg][l0]blend=all_opacity={num(opacity)}")
    cube = f"lut3d=file={quote(path)}:interp=tetrahedral"
    if opacity >= 1:
        return cube
    return f"split[l0][l1];[l1]{cube}[lg];[lg][l0]blend=all_opacity={num(opacity)}"


# ------------------------------------------------------------------ detail

def sharpen(detail: Detail) -> str:
    amount = detail.enfoque.cantidad
    return f"cas=strength={num(min(1.0, amount / SHARPEN_MAX))}" if amount else ""


def noise_strength(detail: Detail) -> float:
    return max(detail.reduccion_ruido.luminancia, detail.reduccion_ruido.color)


def denoise(detail: Detail, *, vulkan: bool,
            research: int = NLMEANS_RESEARCH) -> tuple[str, bool]:
    """Return (fragment, uses_vulkan). `rapida` is hqdn3d; `alta` is nlmeans (GPU if possible)."""
    nr = detail.reduccion_ruido
    if not (nr.luminancia or nr.color):
        return "", False
    if nr.calidad == "rapida":
        ls, cs = (v * HQDN3D_SPATIAL_PER_POINT for v in (nr.luminancia, nr.color))
        lt, ct = (v * HQDN3D_TEMPORAL_PER_POINT for v in (nr.luminancia, nr.color))
        return f"hqdn3d={num(ls)}:{num(cs)}:{num(lt)}:{num(ct)}", False
    strength = num(NLMEANS_MIN + noise_strength(detail) * NLMEANS_PER_POINT)
    args = f"s={strength}:p={NLMEANS_PATCH}:r={research}"
    if vulkan:
        return (f"format=yuv420p10le,hwupload,nlmeans_vulkan={args},hwdownload,"
                "format=yuv420p10le"), True
    return f"nlmeans={args}", False


def deband(detail: Detail, *, vulkan: bool) -> tuple[str, bool]:
    """Return (fragment, uses_vulkan): libplacebo on the GPU or the CPU `deband` filter."""
    amount = detail.quitar_bandas
    if not amount:
        return "", False
    if vulkan:
        base, per = DEBAND_PLACEBO_THRESHOLD
        iterations = 1 + round(amount / 50)
        return ("format=yuv420p10le,libplacebo=deband=1:deband_iterations="
                f"{iterations}:deband_threshold={num(base + amount * per)}"
                f":deband_grain={DEBAND_PLACEBO_GRAIN}:format=yuv420p10le,"
                f"format={WORKING_FORMAT}"), True
    base, per = DEBAND_CPU_THRESHOLD
    thr = num(base + amount * per)
    return f"deband=1thr={thr}:2thr={thr}:3thr={thr}:blur=1", False


# ------------------------------------------------------------------ effects

def vignette(effects: Effects) -> str:
    if not effects.vineta:
        return ""
    angle = VIGNETTE_MAX_ANGLE * abs(effects.vineta) / 100
    return f"vignette=angle={num(angle)}:eval=init"


def black_and_white(effects: Effects) -> str:
    if not effects.blanco_negro:
        return ""
    row = ":".join(num(w) for w in LUMA_WEIGHTS)
    return f"colorchannelmixer={row}:0:{row}:0:{row}"


def grain(effects: Effects) -> str:
    """Luma-only temporal+uniform noise (run on a YUV format so c0 is luma)."""
    if not effects.granulado:
        return ""
    return f"noise=c0s={num(effects.granulado * GRAIN_PER_POINT)}:c0f=t+u"

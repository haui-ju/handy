"""Immutable run options, their validation and the fingerprint used to resume work."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Literal

from enhance_shared.grading import NORMAL, Grade, fingerprint, is_identity
from enhancer import stabilize as stab

MODES = ("clean", "ai")
PRESETS = ("light", "medium", "strong")
SCALES = (2, 3, 4)
MODELS = ("rapido", "calidad", "fast", "quality")
# (--ia-entrada, --ia-mezcla) when not given, per streaming model
STREAM_DEFAULTS = {"rapido": (60, 50), "calidad": (100, 60)}
CALIDAD_RECIPE = 2                # bump when the polish of `calidad` changes
IA_MIX_RANGE = (0, 100)
IA_INPUT_RANGE = (50, 100)
CRF_RANGE = (0, 51)
ENCODERS = ("auto", "hw", "cpu")


class OptionsError(ValueError):
    """Invalid option value; the message is Spanish and ready to show."""


@dataclass(frozen=True)
class Options:
    mode: Literal["clean", "ai"] = "clean"
    preset: Literal["light", "medium", "strong"] = "medium"
    stabilize: str | None = None      # strength name (suave, normal, fuerte, tripode) or off
    stabilize_zoom_max: int = stab.DEFAULT_ZOOM_MAX   # percent; 30 = no cap
    scale: Literal[2, 3, 4] = 2
    model: Literal["rapido", "calidad", "fast", "quality"] = "rapido"
    ia_input: int | None = None       # % of the input resolution the AI sees, 50-100
    ia_mix: int | None = None         # weight of the AI against the lanczos source, 0-100
    fps: int | None = None
    crf: int = 18
    encoder: Literal["auto", "hw", "cpu"] = "auto"
    dry_run: bool = False
    log: bool = False
    debug: bool = False               # diagnostic file; implies log
    filter_name: str | None = None
    filter_grade: Grade | None = None
    protect: bool = True              # highlight/shadow protection of the filter

    def __post_init__(self) -> None:
        if self.debug:
            object.__setattr__(self, "log", True)
        if self.stabilize is True:          # legacy boolean: the old flag meant `normal`
            object.__setattr__(self, "stabilize", stab.DEFAULT_STRENGTH)
        elif self.stabilize is False:
            object.__setattr__(self, "stabilize", None)
        elif self.stabilize is not None:
            try:
                stab.resolve(self.stabilize)
            except stab.StabilizeError as exc:
                raise OptionsError(str(exc)) from exc
        low, high = stab.ZOOM_MAX_RANGE
        if not low <= self.stabilize_zoom_max <= high:
            raise OptionsError(f"--estabilizar-zoom-max debe estar entre {low} y {high}.")
        _check("--mode", self.mode, MODES)
        _check("--preset", self.preset, PRESETS)
        _check("--scale", self.scale, SCALES)
        _check("--model", self.model, MODELS)
        _check("--codificador", self.encoder, ENCODERS)
        if not IA_MIX_RANGE[0] <= self.mix <= IA_MIX_RANGE[1]:
            raise OptionsError(f"--ia-mezcla debe estar entre {IA_MIX_RANGE[0]} y "
                               f"{IA_MIX_RANGE[1]}.")
        if not IA_INPUT_RANGE[0] <= self.input_percent <= IA_INPUT_RANGE[1]:
            raise OptionsError(f"--ia-entrada debe estar entre {IA_INPUT_RANGE[0]} y "
                               f"{IA_INPUT_RANGE[1]}.")
        if not CRF_RANGE[0] <= self.crf <= CRF_RANGE[1]:
            raise OptionsError(f"--crf debe estar entre {CRF_RANGE[0]} y {CRF_RANGE[1]}.")
        if self.fps is not None and self.fps < 1:
            raise OptionsError("--fps debe ser un entero mayor o igual a 1.")

    @property
    def input_percent(self) -> int:
        """`--ia-entrada`, or the default of the streaming model."""
        return self.ia_input if self.ia_input is not None else _stream_defaults(self.model)[0]

    @property
    def mix(self) -> int:
        """`--ia-mezcla` for videos, or the default of the streaming model."""
        return self.ia_mix if self.ia_mix is not None else _stream_defaults(self.model)[1]

    @property
    def has_filter(self) -> bool:
        """True when a filter that changes the image is selected (`normal` is no filter)."""
        grade = self.filter_grade
        return grade is not None and self.filter_name != NORMAL and not is_identity(grade)

    def fingerprint(self) -> str:
        """Stable hash of what affects the result (ignores dry_run, log, debug and unused options).

        The filter counts only when active, through its normalized content (comments excluded).
        """
        data = asdict(self)
        data["stabilize"] = self.stabilize or False       # keeps the hash of unstabilized runs
        if not self.stabilize:
            del data["stabilize_zoom_max"]
        data["encoder"] = _effective_encoder(self)        # auto -> hw invalidates cpu results
        for name in ("dry_run", "log", "debug", "filter_name", "filter_grade", "protect"):
            del data[name]
        if self.has_filter:
            assert self.filter_grade is not None
            data["filter"] = [self.filter_name, fingerprint(self.filter_grade),
                              "protegido" if self.protect else "sin-proteccion"]
        if self.mode == "ai" and self.model == "calidad":
            data["recipe"] = CALIDAD_RECIPE
        for name in _ignored_fields(self.mode, self.model):
            del data[name]
        blob = json.dumps(data, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


def _stream_defaults(model: str) -> tuple[int, int]:
    return STREAM_DEFAULTS.get(model, STREAM_DEFAULTS["rapido"])


def _effective_encoder(options: Options) -> str:
    from enhancer import encode  # lazy: encode imports this module
    return encode.backend(options)


def _ignored_fields(mode: str, model: str = "rapido") -> tuple[str, ...]:
    if mode != "ai":
        return ("scale", "model", "ia_mix", "ia_input")
    return ("preset",) if model in STREAM_DEFAULTS else ("preset", "ia_mix", "ia_input")


def _check(flag: str, value: object, allowed: tuple) -> None:
    if value not in allowed:
        valid = ", ".join(str(a) for a in allowed)
        raise OptionsError(f"{flag} debe ser uno de: {valid}.")

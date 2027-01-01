"""Per-file diagnostic collector behind `--debug`, written as `<name>.debug.log`.

Any module records numbers with `event`, `samples` or `timer` on the `Debug` it receives
(`StageContext.debug`). Without `--debug` that object is a `NullDebug`, which does nothing;
guard anything costly to compute with `debug.enabled`. Keys ending in `_s`, `_ms` or `_pct`
carry their unit.
"""
from __future__ import annotations

import statistics
import threading
import time
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from pathlib import Path

SECTIONS = ("entorno", "tramos", "ia", "pulido", "filtro", "estabilizacion", "recomendacion",
            "arranque", "fps", "codificador")
HINTS_SECTION = "sugerencias"
UNUSED = "no se usó"

AI_BOUND = 0.85          # share of the AI thread spent inferring
WAIT_HIGH = 0.30         # share spent waiting for the decoder or the encoder
ZOOM_HIGH = 8.0          # percent
ESTIMATE_OFF = 0.40      # |real / estimated - 1|
ESTIMATE_MIN_S = 10.0    # short runs are dominated by start-up noise
BUSY_LOAD = 0.5          # load average per core


class NullDebug:
    """Records nothing (used without `--debug`)."""

    enabled = False

    def event(self, component: str, key: str, value: object) -> None:
        """Record one fact of a component (repeated keys are all kept)."""

    def samples(self, component: str, key: str, value: float) -> None:
        """Add one sample to a distribution (min/median/p95/max in the log)."""

    def timer(self, component: str, key: str) -> AbstractContextManager[None]:
        """Time the `with` block and add the seconds as a sample of `key`."""
        return nullcontext()


class Debug(NullDebug):
    """Collects the facts of one file; safe to call from several threads."""

    enabled = True

    def __init__(self, seed: Debug | None = None) -> None:
        """`seed`: facts gathered before the file started (e.g. the filter previews)."""
        self._lock = threading.Lock()
        self._events: dict[str, list[tuple[str, object]]] = {}
        self._samples: dict[str, dict[str, list[float]]] = {}
        if seed is not None:
            self._events = {c: list(e) for c, e in seed._events.items()}
            self._samples = {c: {k: list(v) for k, v in s.items()}
                             for c, s in seed._samples.items()}

    def event(self, component: str, key: str, value: object) -> None:
        with self._lock:
            self._events.setdefault(component, []).append((key, value))

    def samples(self, component: str, key: str, value: float) -> None:
        with self._lock:
            self._samples.setdefault(component, {}).setdefault(key, []).append(value)

    @contextmanager
    def timer(self, component: str, key: str) -> Iterator[None]:
        started = time.monotonic()
        try:
            yield
        finally:
            self.samples(component, key, time.monotonic() - started)

    # --- reading -----------------------------------------------------------
    def values(self, component: str, key: str) -> list:
        """Every value recorded under `key` (events first, then samples)."""
        found = [v for k, v in self._events.get(component, []) if k == key]
        return found + self._samples.get(component, {}).get(key, [])

    def last(self, component: str, key: str, default: object = None) -> object:
        found = self.values(component, key)
        return found[-1] if found else default

    # --- writing -----------------------------------------------------------
    def render(self) -> str:
        lines: list[str] = []
        for component in SECTIONS:
            lines.append(f"[{component}]")
            body = [f"{key}: {_text(value)}" for key, value in self._events.get(component, [])]
            body += [f"{key}: {distribution(key, data)}"
                     for key, data in self._samples.get(component, {}).items()]
            lines += [*(body or [UNUSED]), ""]
        lines.append(f"[{HINTS_SECTION}]")
        lines += [f"- {hint}" for hint in suggestions(self)]
        return "\n".join(lines) + "\n"

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.render(), encoding="utf-8")


def _text(value: object) -> str:
    return f"{value:.2f}" if isinstance(value, float) else str(value)


def percentile(ordered: list[float], fraction: float) -> float:
    """Nearest-rank percentile of an already sorted, non-empty list."""
    return ordered[min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))]


def distribution(key: str, data: list[float]) -> str:
    ordered = sorted(data)
    text = (f"n={len(ordered)} · mín {ordered[0]:.2f} · mediana {statistics.median(ordered):.2f}"
            f" · p95 {percentile(ordered, 0.95):.2f} · máx {ordered[-1]:.2f}")
    return f"{text} · total {sum(ordered):.2f}" if key.endswith("_s") else text


# --- suggestions -------------------------------------------------------------
def suggestions(debug: Debug) -> list[str]:
    """Spanish hints derived only from the recorded numbers."""
    hints = [*_ai_hints(debug), *_parallel_hints(debug), *_zoom_hints(debug)]
    if debug.values("codificador", "vuelta_a_cpu"):
        hints.append("el codificador por hardware falló y se usó la CPU (mucho más lento): "
                     "revisa `enhance.py doctor`")
    hints += _estimate_hints(debug)
    return hints or ["nada destacable en los números de esta corrida"]


def _ai_hints(debug: Debug) -> list[str]:
    total = sum(debug.values("ia", "hilo_s"))
    if total <= 0:
        return []
    active, decode, code = (sum(debug.values("ia", key)) / total for key in
                            ("activa_s", "espera_decodificar_s", "espera_codificar_s"))
    hints = []
    if active > AI_BOUND:
        lower = debug.last("ia", "entrada_pct", 100) > 50
        advice = ("probar `--ia-entrada 50`" if lower
                  else "ya usa `--ia-entrada 50`: es el límite de la GPU")
        hints.append(f"la IA ocupó el {active:.0%} del tiempo: {advice}")
    if decode > WAIT_HIGH:
        hints.append(f"la IA esperó a la decodificación el {decode:.0%}: el límite es la CPU "
                     "(filtros o estabilización)")
    if code > WAIT_HIGH:
        hints.append(f"la IA esperó a la codificación el {code:.0%}: el límite es el "
                     "codificador")
    return hints or [f"sin cuello de botella claro: IA {active:.0%}, esperando decodificar "
                     f"{decode:.0%}, esperando codificar {code:.0%}"]


def _parallel_hints(debug: Debug) -> list[str]:
    parallel = debug.last("tramos", "en_paralelo")
    if parallel is None or parallel >= 2:
        return []
    return ["solo hubo 1 tramo a la vez (video corto, pocos tramos pendientes o un solo "
            "trabajador): la CPU y la GPU no se solapan entre tramos"]


def _zoom_hints(debug: Debug) -> list[str]:
    zoom = debug.last("estabilizacion", "zoom_pct")
    if zoom is None or zoom <= ZOOM_HIGH:
        return []
    used = debug.last("estabilizacion", "usada", debug.last("estabilizacion", "pedida"))
    if used == "suave":
        return [f"el zoom de estabilización fue {zoom:.0f} % aun con `suave`: valora no "
                "estabilizar"]
    return [f"el zoom de estabilización fue {zoom:.0f} %: usar `--estabilizar suave`"]


def _estimate_hints(debug: Debug) -> list[str]:
    estimated = debug.last("entorno", "estimado_s", 0.0)
    real = debug.last("entorno", "real_s", 0.0)
    if estimated <= 0 or real < ESTIMATE_MIN_S or abs(real / estimated - 1) <= ESTIMATE_OFF:
        return []
    load = max(debug.last("entorno", "carga_inicial", 0.0),
               debug.last("entorno", "carga_final", 0.0))
    cores = debug.last("entorno", "nucleos", 1)
    text = f"la estimación se desvió (estimado {estimated:.0f} s, real {real:.0f} s)"
    if real > estimated and load > BUSY_LOAD * cores:
        return [f"{text}: la máquina estaba ocupada (carga {load:.1f} con {cores} núcleos)"]
    return [f"{text} con carga {load:.1f} de {cores} núcleos: no parece culpa de otros programas"]

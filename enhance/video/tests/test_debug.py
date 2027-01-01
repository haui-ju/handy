"""`--debug`: collector, rules, CLI flag and the sections written by a run with a fake AI."""
from __future__ import annotations

import threading

import pytest
from rich.console import Console

from enhance_shared import debug as dbg
from enhance_shared.grading.recommend import Metrics, recommend
from enhance_shared.probe import probe
from enhancer import doctor, runlog, stream
from enhancer.cli import _options_from, build_parser
from enhancer.options import Options
from enhancer.runner import run_batch
from enhancer.stages.base import StageContext
from tests.fakes import FakeStage, NullUI
from tests.test_stream import FakeEngine


def section(text: str, name: str) -> str:
    return text.split(f"[{name}]\n", 1)[1].split("\n\n", 1)[0]


def test_empty_log_has_every_section_in_order():
    text = dbg.Debug().render()
    names = [line[1:-1] for line in text.splitlines() if line.startswith("[")]
    assert names == [*dbg.SECTIONS, dbg.HINTS_SECTION]
    assert section(text, "estabilizacion") == dbg.UNUSED


def test_events_samples_timer_and_seed(tmp_path):
    seed = dbg.Debug()
    seed.event("recomendacion", "mean", 0.5)
    debug = dbg.Debug(seed)
    for value in (4.0, 1.0, 3.0, 2.0):
        debug.samples("ia", "latencia_ms", value)
    with debug.timer("arranque", "vistas_s"):
        pass
    debug.write(tmp_path / "a.debug.log")
    text = (tmp_path / "a.debug.log").read_text()
    assert "latencia_ms: n=4 · mín 1.00 · mediana 2.50 · p95 4.00 · máx 4.00" in text
    assert "mean: 0.50" in section(text, "recomendacion")
    assert "total" in section(text, "arranque")


def test_null_debug_records_nothing():
    null = dbg.NullDebug()
    null.event("ia", "a", 1)
    null.samples("ia", "b", 1.0)
    with null.timer("ia", "c"):
        pass
    assert not null.enabled


def make(**facts: dict) -> dbg.Debug:
    debug = dbg.Debug()
    for component, values in facts.items():
        for key, value in values.items():
            debug.event(component, key, value)
    return debug


def hints(**facts: dict) -> str:
    return "\n".join(dbg.suggestions(make(**facts)))


def ia(active: float, decode: float, code: float, entry: int = 60) -> dict:
    return {"hilo_s": 100.0, "activa_s": active, "espera_decodificar_s": decode,
            "espera_codificar_s": code, "entrada_pct": entry}


def test_bottleneck_rules():
    assert "--ia-entrada 50" in hints(ia=ia(93, 4, 3))
    assert "límite de la GPU" in hints(ia=ia(93, 4, 3, entry=50))
    assert "límite es la CPU" in hints(ia=ia(40, 55, 5))
    assert "límite es el codificador" in hints(ia=ia(40, 5, 55))
    assert "sin cuello de botella" in hints(ia=ia(70, 15, 15))


def test_other_rules():
    assert "1 tramo" in hints(tramos={"en_paralelo": 1})
    assert "suave" in hints(estabilizacion={"zoom_pct": 19.0, "pedida": "normal"})
    assert "valora no" in hints(estabilizacion={"zoom_pct": 19.0, "pedida": "suave"})
    assert "nada destacable" in hints(estabilizacion={"zoom_pct": 3.0}, tramos={"en_paralelo": 2})
    assert "CPU" in hints(codificador={"vuelta_a_cpu": "x"})
    busy = {"estimado_s": 100.0, "real_s": 200.0, "carga_inicial": 12.0, "nucleos": 14}
    assert "ocupada" in hints(entorno=busy)
    assert "no parece" in hints(entorno={**busy, "carga_inicial": 1.0})
    assert "estimación" not in hints(entorno={**busy, "real_s": 120.0})


def test_recommend_records_metrics_and_scores():
    debug = dbg.Debug()
    picked = recommend(Metrics(0.2, 0.0, 0.9, 0.6, 0.0, 0.0), ["energia", "natural"], debug)
    text = section(debug.render(), "recomendacion")
    assert "saturation: 0.60" in text
    assert "filtro energia: 1 regla(s) · recomendado" in text
    assert picked


def test_flag_implies_log_and_stays_out_of_the_fingerprint(tmp_path):
    parsed = build_parser().parse_args([str(tmp_path), str(tmp_path / "o"), "--debug"])
    options = _options_from(parsed, None)
    assert options.debug and options.log
    assert options.fingerprint() == Options().fingerprint()


@pytest.mark.parametrize("enabled", [True, False])
def test_stream_fills_the_ai_and_segment_sections(video_progressive, tmp_path, enabled):
    info = probe(video_progressive)
    geo = stream.geometry(info.width, info.height, (info.width * 2, info.height * 2), 50)
    debug = dbg.Debug() if enabled else dbg.NullDebug()
    ctx = StageContext(Options(mode="ai"), tmp_path / "work", threading.Event(),
                       lambda event: None, debug=debug)
    stream.process(video_progressive, tmp_path / "out.mp4", info, ctx,
                   FakeEngine(*geo.ai_in[::-1]), geo)
    if not enabled:
        return
    text = debug.render()
    assert "latencia_ms: n=50" in section(text, "ia")
    assert "espera_decodificar_s" in section(text, "ia")
    assert "espera_codificar_s" in section(text, "ia")
    assert "plan: " in section(text, "tramos") and "tramo 1: " in section(text, "tramos")
    assert dbg.suggestions(debug)


def test_run_writes_the_file_only_with_debug(video_progressive, tmp_path, monkeypatch):
    monkeypatch.setattr(runlog, "environment_lines", lambda *a: ["ffmpeg: x"])
    monkeypatch.setattr(doctor, "gpu_names", lambda: "GPU de prueba")
    for folder, options in (("plain", Options()), ("diag", Options(debug=True))):
        run_batch(video_progressive, tmp_path / folder, options, chain=[FakeStage()],
                  screen=NullUI(), console=Console(quiet=True))
    assert not list((tmp_path / "plain").rglob("*.debug.log"))
    (path,) = (tmp_path / "diag").rglob("*.debug.log")
    assert path.with_name(path.name.replace(".debug.log", ".log")).exists()
    text = path.read_text()
    assert "carga_inicial" in section(text, "entorno") and "carga_final" in text
    assert "gpu: GPU de prueba" in section(text, "entorno")
    assert "usado: " in section(text, "codificador")
    assert section(text, "estabilizacion") == dbg.UNUSED

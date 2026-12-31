"""Stabilization building blocks: presets, analysis cache, chunk alignment, zoom and stats."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from enhancer import stabilize as st
from tests.conftest import needs_ffmpeg

HAS_VIDSTAB = bool(shutil.which("ffmpeg")) and "vidstabdetect" in subprocess.run(
    ["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
needs_vidstab = pytest.mark.skipif(not (HAS_VIDSTAB), reason="ffmpeg sin libvidstab")


def _fake_trf(path: Path, frames: int) -> Path:
    lines = ["VID.STAB 1", "#  accuracy = 15"]
    lines += [f"Frame {i} (List 1 [(LM {i} {-i} 10 10 16 0.5 0.1)])" for i in range(1, frames + 1)]
    path.write_text("\n".join(lines) + "\n")
    return path


def _real_run(cmd, on_line=None, cwd=None) -> None:
    proc = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-400:]
    for line in (proc.stdout + proc.stderr).splitlines():
        if on_line:
            on_line(line)


def test_resolve_names_alias_and_default() -> None:
    assert st.resolve(None) is st.STRENGTHS["normal"]
    assert st.resolve("stabilize") is st.STRENGTHS["normal"]
    assert st.STRENGTHS["suave"].smoothing < st.STRENGTHS["normal"].smoothing
    assert st.STRENGTHS["normal"].smoothing < st.STRENGTHS["fuerte"].smoothing
    assert st.resolve("tripode").tripod


def test_resolve_unknown_lists_options() -> None:
    with pytest.raises(st.StabilizeError, match="suave, normal, fuerte, tripode"):
        st.resolve("enorme")


def test_trf_shared_between_smoothing_strengths() -> None:
    names = {st.trf_name(st.resolve(n)) for n in ("suave", "normal", "fuerte")}
    assert names == {st.TRF_NAME}
    assert st.trf_name(st.resolve("tripode")) == st.TRF_TRIPOD_NAME


def test_detect_filter_ascii_fps_and_tripod() -> None:
    chain = st.detect_filter(st.resolve("normal"), result="a.trf", fps="30/1")
    assert chain.startswith("fps=30/1,vidstabdetect=")
    assert "fileformat=ascii" in chain and "tripod" not in chain
    assert "tripod=1" in st.detect_filter(st.resolve("tripode"), result="a.trf")


def test_transform_filter_modes() -> None:
    normal = st.transform_filter("x.trf", st.resolve("normal"))
    assert "smoothing=15" in normal and "optalgo=gauss" in normal and "optzoom=1" in normal
    fixed = st.transform_filter("x.trf", st.resolve("suave"), zoom=7.5)
    assert "optzoom=0" in fixed and "zoom=7.500000" in fixed
    assert "tripod=1" in st.transform_filter("x.trf", st.resolve("tripode"))


def test_analyze_runs_once_and_caches(tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def run(cmd, on_line=None, cwd=None) -> None:
        calls.append([str(c) for c in cmd])
        (Path(cwd) / "motion.trf.part").write_text("VID.STAB 1\n")

    src = tmp_path / "v.mp4"
    first = st.analyze(src, tmp_path / "work", st.resolve("normal"), run, fps="25/1")
    again = st.analyze(src, tmp_path / "work", st.resolve("fuerte"), run, fps="25/1")
    assert first == again == tmp_path / "work" / "motion.trf"
    assert len(calls) == 1 and "result=motion.trf.part" in " ".join(calls[0])
    assert not (tmp_path / "work" / "motion.trf.part").exists()


def test_analyze_interrupted_leaves_no_final_file(tmp_path: Path) -> None:
    def run(cmd, on_line=None, cwd=None) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        st.analyze(tmp_path / "v.mp4", tmp_path / "w", st.resolve("normal"), run)
    assert not (tmp_path / "w" / "motion.trf").exists()


def test_parse_zoom() -> None:
    assert st.parse_zoom(["x", "[vidstabtransform @ 0x1] Final zoom: 10.610666"]) == 10.610666
    assert st.parse_zoom(["nothing"]) is None


def test_probe_zoom_caches(tmp_path: Path) -> None:
    trf = _fake_trf(tmp_path / "motion.trf", 5)
    calls = []

    def run(cmd, on_line=None, cwd=None) -> None:
        calls.append(cmd)
        on_line("[vidstabtransform @ 0x1] Final zoom: 12.5")

    strength = st.resolve("normal")
    assert st.probe_zoom(tmp_path / "v.mp4", trf, strength, run) == 12.5
    assert st.probe_zoom(tmp_path / "v.mp4", trf, strength, run) == 12.5
    assert len(calls) == 1


def test_probe_zoom_without_log_fails(tmp_path: Path) -> None:
    trf = _fake_trf(tmp_path / "motion.trf", 5)
    with pytest.raises(st.StabilizeError):
        st.probe_zoom(tmp_path / "v.mp4", trf, st.resolve("normal"), lambda *a, **k: None)


def test_plan_chunk_margins_and_clipping() -> None:
    s = st.resolve("normal")
    m = st.margin(s)
    assert st.plan_chunk(0, 300, 750, s) == st.ChunkPlan(0, 0, 300)
    mid = st.plan_chunk(300, 300, 750, s)
    assert (mid.decode_first, mid.lead, mid.count) == (300 - m, m, 300)
    last = st.plan_chunk(600, 300, 750, s)
    assert last.count == 150


def test_slice_trf_renumbers_and_covers_margin(tmp_path: Path) -> None:
    s = st.resolve("suave")
    trf = _fake_trf(tmp_path / "motion.trf", 100)
    plan = st.plan_chunk(40, 20, 100, s)
    out = st.slice_trf(trf, tmp_path / "c.trf", plan, s, 100)
    lines = out.read_text().splitlines()
    assert lines[0] == st.TRF_HEADER
    frames = lines[1:]
    assert frames[0].startswith("Frame 1 ")
    assert len(frames) == plan.lead + plan.count + st.margin(s)
    # first sliced frame is the original frame number decode_first + 1 (its vector is (n, -n))
    assert f"(LM {plan.decode_first + 1} " in frames[0]


def test_slice_trf_end_clipped_at_video_end(tmp_path: Path) -> None:
    s = st.resolve("normal")
    trf = _fake_trf(tmp_path / "motion.trf", 60)
    plan = st.plan_chunk(40, 20, 60, s)
    out = st.slice_trf(trf, tmp_path / "c.trf", plan, s, 60)
    assert len(out.read_text().splitlines()) - 1 == 60 - plan.decode_first


def test_chunk_filter_trims_lead_only_when_needed(tmp_path: Path) -> None:
    s = st.resolve("normal")
    first = st.chunk_filter(tmp_path / "a.trf", st.plan_chunk(0, 300, 750, s), s, 5.0)
    assert "trim=" not in first and "optzoom=0" in first
    mid = st.chunk_filter(tmp_path / "a.trf", st.plan_chunk(300, 300, 750, s), s, 5.0)
    assert f"trim=start_frame={st.margin(s)}" in mid and mid.endswith("setpts=PTS-STARTPTS")


def test_motion_stats_synthetic(tmp_path: Path) -> None:
    jitter = tmp_path / "jitter.trf"
    rng = np.random.default_rng(1)
    lines = ["VID.STAB 1"] + [
        f"Frame {i} (List 1 [(LM {x} {y} 1 1 16 0.5 0.1)])"
        for i, (x, y) in enumerate(rng.integers(-8, 9, size=(200, 2)), start=1)]
    jitter.write_text("\n".join(lines) + "\n")
    still = _fake_trf(tmp_path / "still.trf", 0)
    still.write_text("VID.STAB 1\n" + "\n".join(
        f"Frame {i} (List 1 [(LM 0 0 1 1 16 0.5 0.1)])" for i in range(1, 101)) + "\n")
    strength = st.resolve("normal")
    shaky = st.motion_stats(jitter, strength, 9.0)
    calm = st.motion_stats(still, strength, 0.0)
    assert shaky.frames == 200 and shaky.zoom_percent == 9.0
    assert shaky.max_px >= shaky.mean_px > 1.0
    assert calm.mean_px < 0.01


@needs_ffmpeg
@needs_vidstab
def test_chunked_equals_single_pass(tmp_path: Path) -> None:
    """Real ffmpeg: chunks with margin + global zoom match the one-pass result (no jumps)."""
    w, h, n, size = 128, 96, 90, 30
    src = tmp_path / "shaky.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=160x120:r=30:d={n / 30}",
         "-vf", "crop=128:96:'16+8*sin(2*PI*t*1.7)':'12+6*sin(2*PI*t*2.3)'",
         "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", src], check=True)
    strength = st.resolve("normal")
    work = tmp_path / "work"
    trf = st.analyze(src, work, strength, _real_run, fps="30/1")
    zoom = st.probe_zoom(src, trf, strength, _real_run)
    assert zoom > 0

    def raw(extra: list[str], vf: str) -> np.ndarray:
        cmd = ["ffmpeg", "-v", "error", "-nostdin", *extra[:2], "-i", str(src), "-vf", vf,
               *extra[2:], "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        data = subprocess.run(cmd, capture_output=True, check=True).stdout
        return np.frombuffer(data, np.uint8).reshape(-1, h, w, 3)

    whole = raw(["-ss", "0", ], "fps=30/1," + st.transform_filter(trf, strength, zoom=zoom))
    parts = []
    for first in range(0, n, size):
        plan = st.plan_chunk(first, size, n, strength)
        sl = st.slice_trf(trf, work / f"c{first}.trf", plan, strength, n)
        seek = max(0.0, (plan.decode_first - 0.25) / 30)
        vf = "fps=30/1," + st.chunk_filter(sl, plan, strength, zoom)
        parts.append(raw(["-ss", f"{seek:.6f}", "-frames:v", str(plan.count)], vf))
    chunked = np.concatenate(parts)
    assert chunked.shape == whole.shape
    diff = np.abs(whole.astype(int) - chunked.astype(int)).mean(axis=(1, 2, 3))
    assert diff.mean() < 0.05 and diff.max() < 0.5


def test_require_vidstab_message_mentions_doctor() -> None:
    def run(cmd, on_line=None, cwd=None):
        for line in (" TS cas  V->V  sharpen", " TS bwdif V->V x"):
            on_line(line)

    with pytest.raises(st.StabilizeUnavailable, match="doctor"):
        st.require(run)

    def ok(cmd, on_line=None, cwd=None):
        on_line(" ... vidstabdetect  V->V  detect")

    st.require(ok)


def test_describe_and_analysis_weight() -> None:
    text = st.describe(st.MotionStats(300, 3.04, 12.4, 6.2))
    assert text == "zoom 6,2 %, movimiento corregido medio 3,0 px (máx 12,4 px)"
    assert st.analysis_weight(10.0, 1920, 1080) == pytest.approx(10 * st.ANALYSIS_COST)
    assert st.analysis_weight(None, 1920, 1080) == 0.0


def _zoom_run(zooms: dict[str, float]):
    """Fake ffmpeg: analysis writes a .trf, the zoom probe logs the zoom of that strength."""
    calls: list[str] = []
    keys = {"smoothing=6:": "suave", "smoothing=15:": "normal", "smoothing=45:": "fuerte",
            "tripod=1": "tripode"}

    def run(cmd, on_line=None, cwd=None) -> None:
        chain = str(cmd[cmd.index("-vf") + 1])
        if "vidstabdetect" in chain:
            name = chain.split("result=")[1].split(":")[0]
            _fake_trf(Path(cwd) / name, 5)
            calls.append("detect")
            return
        name = next(n for key, n in keys.items() if key in chain)
        calls.append(name)
        on_line(f"[vidstabtransform @ 0x1] Final zoom: {zooms[name]}")

    return run, calls


ZOOMS = {"tripode": 40.0, "fuerte": 25.0, "normal": 19.3, "suave": 6.0}


def test_zoom_cap_steps_down_reusing_the_analysis(tmp_path: Path) -> None:
    run, calls = _zoom_run(ZOOMS)
    chosen = st.select(tmp_path / "v.mp4", tmp_path / "w", "normal", 8, run)
    assert chosen.used == "suave" and chosen.zoom == 6.0
    assert chosen.tried == (("normal", 19.3), ("suave", 6.0))
    assert calls == ["detect", "normal", "suave"]
    note = st.cap_warning(chosen.stats())
    assert "19,3 %" in note and "se usa `suave` con 6,0 %" in note
    assert "intensidad suave en lugar de normal" in st.describe(chosen.stats())


def test_zoom_cap_from_tripod_needs_one_more_analysis(tmp_path: Path) -> None:
    run, calls = _zoom_run(ZOOMS)
    chosen = st.select(tmp_path / "v.mp4", tmp_path / "w", "tripode", 8, run)
    assert chosen.used == "suave" and chosen.trf.name == st.TRF_NAME
    assert calls == ["detect", "tripode", "detect", "fuerte", "normal", "suave"]


def test_zoom_cap_disabled_keeps_the_requested_strength(tmp_path: Path) -> None:
    run, calls = _zoom_run({**ZOOMS, "normal": 45.0})
    chosen = st.select(tmp_path / "v.mp4", tmp_path / "w", "normal", 30, run)
    assert chosen.used == "normal" and calls == ["detect", "normal"]
    assert st.cap_warning(chosen.stats()) is None


def test_zoom_cap_falls_back_to_suave_and_warns(tmp_path: Path) -> None:
    run, _ = _zoom_run(ZOOMS)
    chosen = st.select(tmp_path / "v.mp4", tmp_path / "w", "normal", 3, run)
    assert chosen.used == "suave"
    assert "ni `suave` respeta el tope de 3 %" in st.cap_warning(chosen.stats())


def test_zoom_within_cap_says_nothing(tmp_path: Path) -> None:
    run, _ = _zoom_run(ZOOMS)
    chosen = st.select(tmp_path / "v.mp4", tmp_path / "w", "suave", 8, run)
    assert chosen.used == "suave" and st.cap_warning(chosen.stats()) is None

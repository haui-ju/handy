"""The filter rides inside the chunk stages: pre when extracting, post when assembling."""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from enhance_shared import probe
from enhance_shared.grading import Grade, Measured, Share
from enhance_shared.grading.schema import Basic, Correction
from enhancer import frames
from enhancer.options import Options
from enhancer.stages import assign_filter
from enhancer.stages.base import StageContext
from tests.conftest import needs_ffmpeg

RED_BIAS = Measured(gains=(1.1, 1.0, 0.9), black=0.0, white=1.0)
GRADE = Grade(name="x", correccion=Correction(balance_blancos_auto=True),
              basico=Basic(exposicion=3.0))


def _ctx(workdir: Path, share: Share | None) -> StageContext:
    return StageContext(Options(mode="ai"), workdir, threading.Event(), lambda _: None,
                        share=share)


def _mean_rgb(png: Path, tmp: Path) -> np.ndarray:
    import subprocess
    raw = tmp / "m.rgb"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", png, "-vf", "scale=16:16",
                    "-pix_fmt", "rgb24", "-f", "rawvideo", raw], check=True)
    return np.fromfile(raw, dtype=np.uint8).reshape(-1, 3).mean(axis=0)


class Stage:
    def __init__(self, name: str) -> None:
        self.name = name


def test_share_graphs_split_by_role() -> None:
    ctx = _ctx(Path("."), Share(GRADE, RED_BIAS, True, False, protect=False))
    pre, post = frames.share_graphs(ctx)
    assert pre is not None and "colorchannelmixer" in pre.chain and post is None
    pre, post = frames.share_graphs(_ctx(Path("."), Share(GRADE, RED_BIAS, False, True,
                                                  protect=False)))
    assert pre is None and post is not None and "exposure" in post.chain
    assert frames.share_graphs(_ctx(Path("."), None)) == (None, None)


@needs_ffmpeg
def test_pre_applies_before_the_transform_and_post_after(video_progressive, tmp_path) -> None:
    info = probe.probe(video_progressive)
    seen: list[np.ndarray] = []

    def transform(in_dir: Path, out_dir: Path, chunk) -> None:
        first = sorted(in_dir.glob("*.png"))[0]
        seen.append(_mean_rgb(first, tmp_path))
        for png in in_dir.glob("*.png"):
            (out_dir / png.name).write_bytes(png.read_bytes())

    def run(share: Share | None, name: str) -> Path:
        dst = tmp_path / f"{name}.mp4"
        frames.process_by_chunks(video_progressive, dst, info,
                                 _ctx(tmp_path / f"w_{name}", share), transform, info.fps)
        return dst

    run(None, "plain")
    run(Share(GRADE, RED_BIAS, True, False), "pre")
    plain, corrected = seen
    assert corrected[0] / corrected[2] > plain[0] / plain[2]      # the AI would see the fix

    brighter = run(Share(GRADE, RED_BIAS, False, True), "post")
    unchanged = run(None, "plain2")
    assert _luma(brighter, tmp_path) > _luma(unchanged, tmp_path) + 3     # look after


def _luma(video: Path, tmp: Path) -> float:
    import subprocess
    raw = tmp / "l.gray"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-frames:v", "1", "-vf",
                    "scale=16:16", "-pix_fmt", "gray", "-f", "rawvideo", raw], check=True)
    return float(np.fromfile(raw, dtype=np.uint8).mean())


@needs_ffmpeg
def test_assign_filter_roles(video_progressive, image_png) -> None:
    video, photo = probe.probe(video_progressive), probe.probe(image_png)
    names = lambda stages: [s.name for s in stages]  # noqa: E731
    f = Stage("filter")
    kept, roles = assign_filter([Stage("upscale"), f], video)
    assert names(kept) == ["upscale"] and roles == {"upscale": (True, True)}
    kept, roles = assign_filter([Stage("upscale"), f, Stage("interpolate")], video)
    assert names(kept) == ["upscale", "interpolate"]
    assert roles == {"upscale": (True, False), "interpolate": (False, True)}
    kept, roles = assign_filter([Stage("clean"), f], video)
    assert names(kept) == ["clean"] and roles == {"clean": (True, True)}
    kept, roles = assign_filter([f], video)                      # nothing can absorb it
    assert names(kept) == ["filter"] and roles == {"filter": (True, True)}
    kept, roles = assign_filter([Stage("upscale"), f], photo)    # photos keep the full graph
    assert names(kept) == ["upscale", "filter"] and roles == {"filter": (True, True)}
    assert assign_filter([Stage("clean")], video)[1] == {}       # no filter, no roles


@needs_ffmpeg
def test_plan_absorbs_the_filter_for_videos_and_keeps_it_for_photos(
        video_progressive, image_png, tmp_path) -> None:
    from enhancer.discovery import Job
    from enhancer.runner import _plan_one, describe
    from enhancer.stages import build_chain

    options = Options(mode="ai", model="fast", fps=60, filter_name="x", filter_grade=GRADE)
    chain = build_chain(options)
    job = Job(src=video_progressive, rel="v.mp4", dst=tmp_path / "v.mp4", kind="video")
    item = _plan_one(job, chain, options)
    assert [s.name for s in item.stages] == ["upscale", "interpolate"]
    assert item.roles == {"upscale": (True, False), "interpolate": (False, True)}
    assert item.absorbed and "filtro · x" in describe(item, options).mode
    assert "midiendo color" in describe(item, options).steps
    assert "aplicando filtro" not in describe(item, options).steps

    photo = _plan_one(Job(src=image_png, rel="p.png", dst=tmp_path / "p.png", kind="image"),
                      chain, options)
    assert [s.name for s in photo.stages] == ["upscale", "filter"] and not photo.absorbed


@needs_ffmpeg
def test_clean_fuses_the_whole_filter_in_one_pass(video_progressive, tmp_path) -> None:
    from enhancer.stages.clean import CleanStage

    commands: list[list[str]] = []

    class Trace:
        def command(self, cmd, seconds, code, tail) -> None:
            commands.append(list(cmd))

    options = Options(preset="light", filter_name="x", filter_grade=GRADE)
    ctx = StageContext(options, tmp_path / "w", threading.Event(), lambda _: None, Trace(),
                       Share(GRADE, RED_BIAS, True, True))
    dst = tmp_path / "out.mp4"
    info = probe.probe(video_progressive)
    CleanStage().run(video_progressive, dst, info, ctx)
    encode = commands[-1]            # an earlier command may bake the point-wise color into a LUT
    chain = encode[encode.index("-vf") + 1]
    assert sum("-vf" in c and "-progress" in c for c in commands) == 1
    assert "haldclut" in chain or "exposure" in chain
    assert _luma(dst, tmp_path) > _luma(video_progressive, tmp_path) + 3

import json

from enhancer.state import Journal


def test_unknown_file_is_pending(tmp_path):
    assert Journal(tmp_path, "fp").status("a.mp4") == "pending"


def test_persists_between_instances(tmp_path):
    Journal(tmp_path, "fp").mark("a.mp4", "done")
    Journal(tmp_path, "fp").mark("b.mp4", "failed", "boom")
    again = Journal(tmp_path, "fp")
    assert again.status("a.mp4") == "done"
    assert (again.status("b.mp4"), again.detail("b.mp4")) == ("failed", "boom")


def test_other_fingerprint_resets_states_and_work(tmp_path):
    first = Journal(tmp_path, "crf18")
    first.mark("a.mp4", "done")
    leftover = first.workdir("a.mp4", "clean") / "partial.bin"
    leftover.write_bytes(b"x")
    second = Journal(tmp_path, "crf22")
    assert second.status("a.mp4") == "pending"
    assert not leftover.exists()


def test_same_fingerprint_keeps_work(tmp_path):
    first = Journal(tmp_path, "fp")
    keep = first.workdir("a.mp4", "clean") / "partial.bin"
    keep.write_bytes(b"x")
    Journal(tmp_path, "fp")
    assert keep.exists()


def test_workdirs_are_distinct_stable_and_under_work(tmp_path):
    j = Journal(tmp_path, "fp")
    a, b, c = j.workdir("a.mp4", "clean"), j.workdir("b.mp4", "clean"), j.workdir("a.mp4", "up")
    assert len({a, b, c}) == 3
    assert all((tmp_path / ".enhance" / "work") in p.parents for p in (a, b, c))
    assert Journal(tmp_path, "fp").workdir("a.mp4", "clean") == a


def test_clear_work_removes_every_stage_of_a_file(tmp_path):
    j = Journal(tmp_path, "fp")
    stage_dir = j.workdir("a.mp4", "clean")
    j.clear_work("a.mp4")
    assert not stage_dir.exists()


def test_write_is_atomic_and_leaves_no_tmp(tmp_path):
    j = Journal(tmp_path, "fp")
    for i in range(5):
        j.mark(f"{i}.mp4", "done")
    names = sorted(p.name for p in (tmp_path / ".enhance").iterdir())
    assert names == ["journal.json"]
    assert json.loads(j.path.read_text())["files"]["4.mp4"]["status"] == "done"


def test_corrupt_journal_is_treated_as_empty_with_warning(tmp_path):
    (tmp_path / ".enhance").mkdir()
    (tmp_path / ".enhance" / "journal.json").write_text("{not json")
    (tmp_path / "result.mp4").write_bytes(b"keep")
    j = Journal(tmp_path, "fp")
    assert j.status("a.mp4") == "pending"
    assert j.warning and "dañado" in j.warning
    assert (tmp_path / "result.mp4").exists()

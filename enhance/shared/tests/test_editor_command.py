"""The editor's own command (`enhance-editor`): arguments only, no server."""
from __future__ import annotations

from enhance_shared.editor.__main__ import main


def test_help_exits_ok(capsys):
    assert main(["--help"]) == 0
    assert "enhance-editor" in capsys.readouterr().out


def test_missing_file_is_a_usage_error(tmp_path):
    assert main([str(tmp_path / "nope.mp4")]) == 2
    assert main(["a", "b"]) == 2

"""python -m pytest test_fast.py : checks fast.py without the game."""
import json

import pytest

import fast

INI = "; comment\r\n[Limiter]\r\nInGameFPS=60.0\r\nOutOfFocusFPS = 60.0 ; note\r\nLoadingScreenFPS=350.0\r\nFixPapyrusSpeed=true\r\n"


def test_only_the_cap_changes():
    assert fast.without_cap(INI) == INI.replace("InGameFPS=60.0", "InGameFPS=0.0").replace("= 60.0", "= 0.0").replace("Speed=true", "Speed=false")


def test_a_changed_file_is_noticed():
    with pytest.raises(SystemExit):
        fast.without_cap(INI.replace("InGameFPS", "GameFPS"))


def test_list(tmp_path):
    installed = tmp_path / "installed.ini"
    installed.write_bytes(INI.encode())
    (tmp_path / "temp").mkdir()
    (tmp_path / "runner").mkdir()
    made = json.loads(fast.changes(tmp_path / "temp", installed, {"fallout4prefs.ini": {}}, tmp_path / "runner").read_text())
    assert made["add"][1] == str(tmp_path / "runner") and made["ini"] == {"fallout4prefs.ini": {}}
    assert b"InGameFPS=0.0\r\n" in (tmp_path / "temp" / "no frame cap" / fast.CAP_FILE).read_bytes()


def test_copies_in_real_time_are_named(tmp_path):
    for n, line in ((1, "suite\tevery frame counts as 1/60 s; speed without a limit"), (2, "suite\treal time: x")):
        (tmp_path / f"copy-{n}").mkdir()
        (tmp_path / f"copy-{n}" / "trace.tsv").write_text(f"suite\tstarted\n{line}\n")
    assert fast.not_fast(tmp_path, 3) == ["copy-2", "copy-3"]

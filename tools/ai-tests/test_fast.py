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


def test_no_cap_mod(tmp_path):
    (tmp_path / "installed.ini").write_bytes(INI.encode())
    mod = fast.no_cap_mod(tmp_path, tmp_path / "installed.ini")
    assert b"InGameFPS=0.0\r\n" in (mod / fast.CAP_FILE).read_bytes()


def test_own_changes_are_kept():
    graphics = {"fallout4.ini": {"Grass": {"a": 0, "b": 0}}}
    own = {"replace": {"Enemy Awareness (dev only)": "0.8.20"}, "without": ["X"], "add": ["mine"], "ini": {"fallout4.ini": {"Grass": {"b": 1}, "General": {"c": 2}}}}
    assert fast.merged(own, ["runner"], graphics) == {
        "replace": own["replace"], "without": ["X"], "add": ["mine", "runner"], "ini": {"fallout4.ini": {"Grass": {"a": 0, "b": 1}, "General": {"c": 2}}}}
    assert graphics == {"fallout4.ini": {"Grass": {"a": 0, "b": 0}}}


@pytest.mark.parametrize("normal", [False, True])
def test_a_session(tmp_path, monkeypatch, capsys, normal):
    """The whole script against a stand-in for game.py that writes down how it was called."""
    slots, calls = tmp_path / "slots", tmp_path / "calls.txt"
    cap = tmp_path / "mo2" / "mods" / fast.CAP_MOD / fast.CAP_FILE
    for folder in (slots, cap.parent):
        folder.mkdir(parents=True)
    cap.write_bytes(INI.encode())
    (slots / "config.json").write_text(json.dumps({"manager": str(tmp_path / "mo2" / "ModOrganizer.exe")}))
    (slots / "own_list.py").touch()
    (slots / "game.py").write_text(f"""
import json, sys
import own_list
from pathlib import Path
class Trouble(Exception): pass
def read_changes(file): return json.loads(Path(file).read_text())
if __name__ == "__main__":
    a = sys.argv[3:]
    with open({str(calls)!r}, "a") as f:
        print(json.dumps([*a, json.loads(Path(a[a.index("--list") + 1]).read_text())] if a[0] == "claim" else a), file=f)
    if a[0] == "claim": print("Claim ab12cd: slot 2, for 20 minutes.")
    if a[0] == "run":
        out = Path(a[a.index("--out") + 1]) / "copy-1"
        out.mkdir(parents=True)
        (out / "trace.tsv").write_text("suite\\tevery frame counts as 1/60 s; x\\n")
""")
    (tmp_path / "own.json").write_text('{"replace": {"EA": "new"}}')
    (tmp_path / "plan.txt").touch()
    monkeypatch.setattr("sys.argv", ["fast.py", "--slots", str(slots), "--as", "T", "--for", "F", "--plan", str(tmp_path / "plan.txt"), "--out", str(tmp_path / "out"),
                                     "--copies", "1", "--list", str(tmp_path / "own.json"), *(["--normal"] if normal else [])])
    with pytest.raises(SystemExit) as end:
        fast.main()
    assert end.value.code == 0, capsys.readouterr()
    claim, run, release = map(json.loads, calls.read_text().splitlines())
    assert claim[0] == "claim" and "--no-ui" in claim and claim[-1]["replace"] == {"EA": "new"}
    assert len(claim[-1]["add"]) == (0 if normal else 1) and ("IRONMAN_FIXED_STEP=60" in run) != normal
    assert release == ["release", "ab12cd"]


def test_copies_in_real_time_are_named(tmp_path):
    for n, line in ((1, "suite\tevery frame counts as 1/60 s; speed without a limit"), (2, "suite\treal time: x")):
        (tmp_path / f"copy-{n}").mkdir()
        (tmp_path / f"copy-{n}" / "trace.tsv").write_text(f"suite\tstarted\n{line}\n")
    assert fast.not_fast(tmp_path, 3) == ["copy-2", "copy-3"]

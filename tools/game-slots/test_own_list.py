import pytest

from own_list import BadSpec, compose, prepare, version, with_values


@pytest.fixture
def base(tmp_path):
    base = tmp_path / "manager"
    for mod, files in {"Guns": ["Guns.esp", "a.txt"], "Rig": ["Rig.esp"], "Old Rig": ["Rig.esp"], "Off": ["Off.esp"], "F4SE": ["Root/loader.exe"]}.items():
        for file in files:
            (base / "mods" / mod / file).parent.mkdir(parents=True, exist_ok=True)
            (base / "mods" / mod / file).write_text(mod)
    profile = base / "profiles" / "Tests"
    profile.mkdir(parents=True)
    (profile / "modlist.txt").write_text("# made by Mod Organizer\n+Rig\n-Off\n+Guns\n+F4SE\n*DLC: Far Harbor\n")
    (profile / "plugins.txt").write_text("# made by Mod Organizer\n*Guns.esp\n*Rig.esp\n")
    (profile / "loadorder.txt").write_text("Guns.esp\nRig.esp\n")
    (profile / "fallout4.ini").write_text("[General]\n")
    (base / "overwrite" / "MCM").mkdir(parents=True)
    (base / "overwrite" / "MCM" / "Rig.ini").write_text("shared")
    return base


@pytest.fixture
def new(tmp_path):
    folder = tmp_path / "new"
    folder.mkdir()
    (folder / "New.esp").write_text("new")
    return folder


def lines(base, spec):
    layers, plugins = compose(base, base / "profiles" / "Tests", spec)
    return [f.name for f in layers], [n for n in plugins.splitlines() if not n.startswith("#")]


def test_without_changes_it_is_the_profile(base):
    assert lines(base, {}) == (["F4SE", "Guns", "Rig"], ["*Guns.esp", "*Rig.esp"])


def test_an_added_mod_wins_and_its_plugin_loads_last(base, new):
    assert lines(base, {"add": [str(new)]}) == (["F4SE", "Guns", "Rig", "new"], ["*Guns.esp", "*Rig.esp", "*New.esp"])


def test_a_new_plugin_can_load_after_another(base, new):
    assert lines(base, {"add": [str(new)], "plugins_after": {"New.esp": "guns.esp"}})[1] == ["*Guns.esp", "*New.esp", "*Rig.esp"]


def test_a_mod_that_is_out_takes_its_plugin_along(base):
    assert lines(base, {"without": ["Rig"]}) == (["F4SE", "Guns"], ["*Guns.esp"])


def test_a_replaced_mod_keeps_its_place_and_its_plugin(base, new):
    (new / "New.esp").rename(new / "Guns.esp")
    assert lines(base, {"replace": {"Guns": str(new)}}) == (["F4SE", "new", "Rig"], ["*Guns.esp", "*Rig.esp"])


@pytest.mark.parametrize("spec", [{"without": ["Off"]}, {"replace": {"Nothing": "x"}}, {"add": ["/no/such/folder"]}, {"adds": []}, {"ini": {"other.ini": {}}}])
def test_a_spec_that_cannot_work_is_refused(base, spec):
    with pytest.raises(BadSpec):
        compose(base, base / "profiles" / "Tests", spec)


def test_the_version_depends_on_the_files(new):
    first = version("abc", {"add": [str(new)]})
    assert first == version("abc", {"add": [str(new)]}) != version("abd", {"add": [str(new)]})
    (new / "New.esp").write_text("newer")
    assert version("abc", {"add": [str(new)]}) != first != version("abc", {})


def test_a_copy_gets_its_own_settings_and_saves(base, tmp_path):
    folder = tmp_path / "copy"
    links = prepare(base, base / "profiles" / "Tests", {}, folder, tmp_path / "game", tmp_path / "documents", tmp_path / "appdata")
    assert (folder / "overwrite" / "MCM" / "Rig.ini").read_text() == "shared"
    writable = [source for source, _, new_files in links if new_files]
    assert writable == [folder / "overwrite", folder / "profile" / "saves"]
    to_data = [source.name for source, target, _ in links if target == tmp_path / "game" / "Data"]
    assert to_data == ["F4SE", "Guns", "Rig", "overwrite", "overwrite"]
    assert (base / "mods" / "F4SE" / "Root", tmp_path / "game", False) in links
    assert (folder / "profile" / "fallout4.ini", tmp_path / "documents" / "fallout4.ini", False) in links


def test_a_copy_gets_its_own_settings_files_of_the_mods(base, tmp_path):
    for mod, text in ("Guns", "loses"), ("Rig", "wins"):
        (base / "mods" / mod / "F4SE" / "Plugins").mkdir(parents=True)
        (base / "mods" / mod / "F4SE" / "Plugins" / ("a.ini" if mod == "Rig" else "A.ini")).write_text(text)
        (base / "mods" / mod / "F4SE" / "Plugins" / "a.dll").write_text(text)
    prepare(base, base / "profiles" / "Tests", {}, tmp_path / "copy", tmp_path / "game", tmp_path, tmp_path)
    own = tmp_path / "copy" / "overwrite" / "F4SE" / "Plugins"
    assert [f.name for f in own.iterdir()] == ["A.ini"] and (own / "A.ini").read_text() == "wins"


def test_ini_values_change_or_are_added():
    text = "[Display]\niSize W=1280\nbFull=1\n[Audio]\nx=1\n"
    new = with_values(text, {"display": {"isize w": 640, "iShadow": 512}, "New": {"a": 1}})
    assert new.splitlines() == ["[Display]", "isize w=640", "bFull=1", "iShadow=512", "[Audio]", "x=1", "[New]", "a=1"]


def test_ini_values_reach_only_the_copy(base, tmp_path):
    spec = {"ini": {"fallout4.ini": {"General": {"a": 1}}}}
    prepare(base, base / "profiles" / "Tests", spec, tmp_path / "copy", tmp_path / "game", tmp_path, tmp_path)
    assert (tmp_path / "copy" / "profile" / "fallout4.ini").read_text().split() == ["[General]", "a=1"]
    assert (base / "profiles" / "Tests" / "fallout4.ini").read_text() == "[General]\n"
    assert version("abc", spec) != version("abc", {})


def test_explicit_mcm_ini_wins_only_inside_private_copy(base, new, tmp_path):
    saved = base / "overwrite" / "MCM"
    (saved / "Other.ini").write_text("other")
    (new / "MCM").mkdir()
    (new / "MCM" / "Rig.ini").write_text("test")
    folder = tmp_path / "copy"
    prepare(base, base / "profiles" / "Tests", {"add": [str(new)]}, folder, tmp_path / "game", tmp_path / "docs", tmp_path / "app")
    private = folder / "overwrite" / "MCM"
    assert (private / "Rig.ini").read_text() == "test"
    assert (private / "Other.ini").read_text() == "other"
    assert (saved / "Rig.ini").read_text() == "shared"

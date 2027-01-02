import sys
from pathlib import Path
import csv, json, struct
import lists
from build import Build
from links import offsets
from esp import Plugin, pack_fields


def rec(sig, fid, fs):
    d = pack_fields(fs)
    return struct.pack('<4sIIIQ', sig, len(d), 0, fid, 0) + d


def test_plugin_round_trip_and_long_fields(tmp_path):
    big = b'x' * 70000
    w = rec(b'WEAP', 0x01000801, [(b'EDID', b'Gun\0'), (b'DATA', big)])
    head = rec(b'TES4', 0, [(b'HEDR', bytes(12)), (b'MAST', b'Fallout4.esm\0'), (b'DATA', bytes(8))])
    f = tmp_path / 'A.esp'
    f.write_bytes(head + struct.pack('<4sI4sIII', b'GRUP', len(w) + 24, b'WEAP', 0, 0, 0) + w)
    p = Plugin(str(f))
    r, = p.recs
    assert r.edid == 'Gun' and r.get(b'DATA') == big
    assert pack_fields(r.fields()) == r.data
    assert p.owner(r.fid) == ('a.esp', 0x801)
    assert p.owner(0x00001234) == ('fallout4.esm', 0x1234)
    assert p.owner(0x07000801) == ('a.esp', 0x801)      # too high a number means the plugin itself


def merge(tmp_path):
    m = tmp_path / 'm'
    m.mkdir()
    (m / 'report.json').write_text(json.dumps({'guns': ['gun.esp'], 'empty': []}))
    (m / 'ids.tsv').write_text('plugin\told\tnew\ttype\teditor ID\nGun.esp\t000FA5\t003FA5\tWEAP\tG\nGun.esp\t000801\t003801\tKYWD\tK\n')
    return m


def remap(tmp_path, name, text):
    src = tmp_path / 'in'
    src.mkdir()
    (src / name).write_bytes(text.encode())
    lists.remap(src, merge(tmp_path), tmp_path / 'out')
    return (tmp_path / 'out' / name).read_bytes().decode()


def test_lists_keep_their_format(tmp_path):
    t = remap(tmp_path, 'a.txt', 'gun.esp|000FA5|x\r\nGUN.esp:FA5  y\r\nOtherGun.esp|000FA5\r\n')
    assert t == 'IronManGuns.esp|003FA5|x\r\nIronManGuns.esp:003FA5  y\r\nOtherGun.esp|000FA5\r\n'


def test_left_behind_lines_go_and_star_lines_name_a_range(tmp_path):
    t = remap(tmp_path, 'a.txt', 'gun.esp|000999|gone\ngun.esp|*|Mod|Author\nend')
    assert t == 'IronManGuns.esp|3000-3FFF|Mod|Author\nend'


def test_script_lines_are_never_dropped(tmp_path):
    t = remap(tmp_path, 'a.js', '{"forms":["gun.esp|000FA5"]},\n{"forms":["gun.esp|000999"]},')
    assert t == '{"forms":["IronManGuns.esp|003FA5"]},\n{"forms":["gun.esp|000999"]},'


def test_a_line_that_pairs_a_gun_with_a_left_behind_part_goes(tmp_path):
    t = remap(tmp_path, 'a.txt', 'barrel|gun.esp|000FA5|gun.esp|000999|39\nend')
    assert t == 'end'


def test_compiled_script_gets_the_new_number(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent.parent / 'gear-test-cell'))
    from pex import CALL, CAST, STATIC, Name, script

    def make(plugin, a, b):
        give = (CALL, [Name('Give'), Name('self'), Name('x')], [Name('player'), plugin, a, 1, 'Gun'], 1)
        load = (STATIC, [Name('Game'), Name('GetFormFromFile'), Name('x')], [b, plugin], 2)
        cast = (CAST, [Name('y'), Name('x')], None, 2)
        other = (STATIC, [Name('Game'), Name('GetFormFromFile'), Name('x')], [0xFA5, 'Other.esp'], 3)
        return script('S', 'Form', [('F', [], [], [give, load, cast, other])], 's.psc', 'u', 'm')

    ids, guns, _ = lists.load(merge(tmp_path))
    out, done, lost = lists.pex(make('Gun.esp', 0xFA5, 0x801), ids, guns)
    assert out == make('IronManGuns.esp', 0x3FA5, 0x3801) and len(done) == 2 and not lost


def test_compiled_script_keeps_what_stays(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent.parent / 'gear-test-cell'))
    from pex import STATIC, Name, script
    load = lambda i, p, line: (STATIC, [Name('Game'), Name('GetFormFromFile'), Name('x')], [i, p], line)
    make = lambda *a: script('S', 'Form', [('F', [], [], [load(*x, 1) for x in a])], 's.psc', 'u', 'm')
    ids, _, _ = lists.load(merge(tmp_path))
    out, done, lost = lists.pex(make((0xFA5, 'Gun.esp'), (0x999, 'Gun.esp')), ids, set())
    assert len(done) == 1 and not lost and out.count(b'IronManGuns.esp') == 1 and out.count(b'Gun.esp') == 1


def test_a_mods_own_animation_graph_is_told_from_the_games():
    from esp import Rec
    from select_records import graphs, own_graph
    own, game = b'Actors\\Character\\_1stPerson\\Behaviors\\GunBehaviorHoneyBadger.hkx\0', b'Actors\\Character\\_1stPerson\\Behaviors\\GunBehavior.hkx\0'
    def r(sig, fs): return Rec(sig, 0, 1, 0, pack_fields(fs), ())
    race = r(b'RACE', [(b'SGNM', own), (b'SGNM', game)])
    assert own_graph(r(b'IDLE', [(b'DNAM', own.upper())])) in graphs(race)
    assert own_graph(r(b'IDLE', [(b'DNAM', game)])) is None
    assert own_graph(race) is None


def test_guns_and_armor_get_their_own_names_and_numbers():
    import os, subprocess
    def ask(kind):
        out = subprocess.run([sys.executable, '-c', 'import kind; print(kind.NAME, kind.FIRST_BLOCK, len(kind.FUNCTIONS) > 0)'],
                             cwd=Path(__file__).parent, env={**os.environ, 'MERGE': kind}, capture_output=True, text=True)
        return out.stdout.split()
    assert ask('guns') == ['IronManGuns.esp', '1', 'False']
    assert ask('armor') == ['IronManArmor.esp', str(0x200), 'True']


def test_body_part_links_are_found_off_the_four_byte_grid():
    v = bytearray(101); struct.pack_into('<I', v, 66, 0x36D4B); v[72:76] = b'\x00\x00\x03\x00'      # a health value and three plain counts
    o = offsets('BPTD', 'BPND', bytes(v))
    assert 66 in o and not {72, 73, 74, 75} & set(o) and max(o) + 4 <= len(v)


def test_unknown_types_block_only_when_a_master_moves(tmp_path):
    from types import SimpleNamespace as N
    rec = N(sig=b'WTHR', edid='W', fields=lambda: [(b'NAM0', struct.pack('<II', 0x02000801, 0x3F800000))])
    p = N(recs=[rec], owner=lambda x: ('b.esp', x & 0xffffff)); s = N(d=N(field=lambda *a: [], ver={('b.esp', 0x801)}))
    assert Build.shifted(s, p, {'WTHR'}, [2]) == [('W', 'NAM0', 0)]
    assert Build.shifted(s, p, {'WTHR'}, [1]) == []

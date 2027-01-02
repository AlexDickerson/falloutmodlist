import csv, json, struct
import lists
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
    (m / 'report.json').write_text(json.dumps({'guns': ['gun.esp']}))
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


def test_left_behind_lines_go_and_star_lines_name_each_item(tmp_path):
    t = remap(tmp_path, 'a.txt', 'gun.esp|000999|gone\ngun.esp|*|Mod|Author\nend')
    assert t == 'IronManGuns.esp|3FA5|Mod|Author\nend'


def test_script_lines_are_never_dropped(tmp_path):
    t = remap(tmp_path, 'a.js', '{"forms":["gun.esp|000FA5"]},\n{"forms":["gun.esp|000999"]},')
    assert t == '{"forms":["IronManGuns.esp|003FA5"]},\n{"forms":["gun.esp|000999"]},'


def test_a_line_that_pairs_a_gun_with_a_left_behind_part_goes(tmp_path):
    t = remap(tmp_path, 'a.txt', 'barrel|gun.esp|000FA5|gun.esp|000999|39\nend')
    assert t == 'end'

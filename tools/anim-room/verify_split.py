"""Check the standalone graphs and optional room against the verified two-set input."""
import sys
from pathlib import Path

from room import NAME, LANES, ROW_STRIDE, SETS, entries, esp, race_id, struct
from modded import GUNS

CORE = 'IronManEnemyAnimations.esp'
ADAPTER = 'IronManEnemyAnimGuns.esp'
WEAPONS = 'IronManAnimWeapons.esp'
BANK = 'IronManClips0.esp'


def records(folder, name, masters):
    plugin = esp.Plugin(folder / name, name)
    assert plugin.light and plugin.masters == [m.lower() for m in masters]
    rows = list(plugin.walk(next(plugin.groups())[1], len(plugin.buf)))
    assert len(rows) == struct.unpack_from('<I', plugin.buf, 34)[0]
    result = {}
    for sig, fid, *rest in rows:
        if sig == 'GRUP':
            continue
        if (sig, fid) != ('NAVI', 0xff1):
            assert fid >> 24 == len(masters) and 0x800 <= fid & 0xffffff <= 0xfff
        key = sig, fid & 0xffffff
        assert key not in result
        result[key] = plugin.data(*rest)
    plugin.buf.close()
    return result


def files(root):
    return {p.relative_to(root) for p in root.rglob('*') if p.is_file()}


def verify_split(source, regular, dev):
    original = files(source)
    meshes = {p for p in original if p.parts[0].lower() == 'meshes'}
    assert files(regular) == meshes | {Path(CORE), Path(ADAPTER)}
    assert files(dev) == original - meshes
    for path in original - {Path(NAME), Path(WEAPONS)}:
        owner = regular if path in meshes else dev
        assert (source / path).read_bytes() == (owner / path).read_bytes(), path

    base = ['Fallout4.esm']
    guns = base + [name for name, _ in GUNS]
    old_room = records(source, NAME, base)
    old_adapter = records(source, WEAPONS, guns + [NAME])
    core = records(regular, CORE, base)
    adapter = records(regular, ADAPTER, guns + [CORE])
    room = records(dev, NAME, base + [CORE])
    weapons = records(dev, WEAPONS, base)
    assert set(core) == {('RACE', (race_id(i) & 0xffffff) + j)
                         for i in range(len(SETS)) for j in (0, 1)}
    assert len(adapter) == len(SETS)
    assert set(room) == set(old_room) - set(core)
    assert set(weapons) == {('WEAP', 0x801), ('WEAP', 0x802)}
    for key, data in core.items():
        assert list(entries(data)) == list(entries(old_room[key]))
        fields = dict(esp.subs(data))
        assert fields['FULL'] == b'Human\x00'
        if 'SRAC' in fields:
            assert fields['SRAC'] == dict(esp.subs(old_room[key]))['SRAC']
    for key, data in adapter.items():
        assert key[0] == 'RACE' and data == old_adapter[key]
    for key, data in weapons.items():
        assert data == old_adapter[key]
    for (sig, local), data in room.items():
        if sig == 'NPC_':
            lane = LANES.index((local - 0x840) % ROW_STRIDE)
            expected = race_id(lane - 1) if lane else 0x13746
            assert dict(esp.subs(data))['RNAM'] == struct.pack('<I', expected)
    print('Verified standalone graphs, adapter, room references and file ownership')


if __name__ == '__main__':
    verify_split(*map(Path, sys.argv[1:]))

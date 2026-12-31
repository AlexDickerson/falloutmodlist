import room


def test_passive():
    raw = dict(room.esp.subs(room.npc(0, 'Reference')[24:]))
    ai = raw['AIDT']
    assert len(ai) == 24 and not any(ai[:2] + ai[5:])
    assert 'SNAM' not in raw and 'TPLT' not in raw
    assert raw['RNAM'] == room.u(0x13746)


def test_graph_isolation():
    class Base:
        def records(self, wanted):
            yield 'RACE', 0x166729

        def data(self):
            common = room.fields(STKD=0x1f947, SGNM='Weapon.hkx', SAPT=room.ROOT, SRAF=1)
            return common + room.fields(SAKD=0x6b508) + common + room.fields(SAKD=0x1abc07) + common

    blob = room.graphs(Base(), {tag: {''} for tag, _ in room.SETS})
    rows = list(room.entries(blob[24:]))
    assert len(rows) == len(room.SETS)
    for i, (entry, role) in enumerate(rows):
        assert entry[0] == ('SAKD', room.u(room.OWN + 0x810 + i))
        assert role == 1 and b'\\IMSets\\' in entry[-2][1]
        assert entry[-1][1] == room.zstring(room.ROOT)


def test_members():
    for team in range(4):
        for i in range(len(room.SETS) + 1):
            raw = dict(room.esp.subs(room.npc(i, 'test', team)[24:]))
            assert raw['ACBS'][0] & 1 == team // 2
            assert (room.u(0x24593) in raw.get('KWDA', b'')) == (team % 2 == 0)
            if i:
                assert room.u(room.OWN + 0x80f + i) in raw['KWDA']


def test_priority():
    paths = [room.ROOT + suffix for suffix in (r'\MT\Irritated\Female', r'\MT\Irritated', r'\MT\Neutral', '')]
    folders = {r'mt\player', r'mt\neutral', ''}
    assert [p.split('MGS\\')[1] for p in room.candidates(paths, 'MGSPlayer', 'MGS', folders)[:2]] == [
        r'mt\player', r'mt\neutral']
    assert room.candidates(paths, 'MGS', 'MGS', folders)[0].endswith(r'mt\neutral')


def test_direct_bank():
    from catalog import bank, normalize, lookup
    from pathlib import Path
    src = [room.ROOT + r'\IMSets\MGS\mt\player\test.hkx']
    blob = bank(src)
    assert room.zstring(src[0]) in blob
    assert normalize(Path('MGS/mt/player/test.hkx')) == normalize(Path('MGS/mt/neutral/test.hkx'))
    code = lookup(['test'], [[0] + [-1] * (len(room.SETS)-1)])
    assert 'result[0] = 1' in code and 'result[1] =' not in code

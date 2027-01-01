import room


def test_passive():
    raw = dict(room.esp.subs(room.npc(0, 'Reference')[24:]))
    ai = raw['AIDT']
    assert len(ai) == 24 and not any(ai[:2] + ai[5:])
    assert 'SNAM' not in raw and 'TPLT' not in raw
    assert raw['RNAM'] == room.u(0x13746)


def test_graph_isolation():
    common = room.fields(STKD=0x1f947, SGNM='Weapon.hkx', SAPT=room.ROOT, SRAF=1)
    data = common + room.fields(SAKD=0x6b508) + common + room.fields(SAKD=0x1abc07) + common
    raw = room.race_copy(data, 0x166729, room.race_id(0)+1, 'June', 'June', {''})
    rows = list(room.entries(raw[24:]))
    assert len(rows) == 3
    assert rows[0][0][0][0] == 'STKD'
    assert b'\\IMSets\\' in rows[0][0][-2][1]
    assert raw.endswith(data[len(common):])
    human = room.race_copy(room.fields(SRAC=0x166729), 0x13746, room.race_id(0), 'June', 'June', set())
    assert dict(room.esp.subs(human[24:])) == {'RNAM': room.u(0x13746), 'SRAC': room.u(room.race_id(0)+1)}


def test_members():
    for team in range(4):
        for i in range(len(room.SETS) + 1):
            raw = dict(room.esp.subs(room.npc(i, 'test', team)[24:]))
            assert raw['ACBS'][0] & 1 == team // 2
            assert (room.u(0x24593) in raw.get('KWDA', b'')) == (team % 2 == 0)
            if i:
                assert raw['RNAM'] == room.u(room.race_id(i - 1))
                assert raw.get('KWDA', b'') in (b'', room.u(0x24593))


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


def test_emitted_search_order():
    root = room.ROOT
    private = root + r'\IMSets\MGS'
    examples = [
        ([r'Weapon\Machinegun', 'Paired', ''], ['Weapon\\Machinegun', 'Paired', '+player', '+', '']),
        ([r'Weapon\Pistol10mm', r'Weapon\Pistol', ''], [r'Weapon\Pistol10mm',
         r'+weapon\pistol\player', r'+weapon\pistol', r'Weapon\Pistol', '+player', '+', '']),
        ([r'Weapon\CombatShotgun', r'Weapon\GripRifleStraight', ''], [r'Weapon\CombatShotgun',
         r'+weapon\gripriflestraight\player', r'+weapon\gripriflestraight', r'Weapon\GripRifleStraight',
         '+player', '+', '']),
        (['H2H', 'Paired', ''], ['+h2h', 'H2H', 'Paired', '+player', '+', '']),
        ([r'MT\Irritated', r'MT\Neutral', ''], [r'+mt\player', r'+mt\neutral', r'MT\Irritated',
          r'MT\Neutral', '+player', '+', '']),
    ]

    def expand(sub):
        return ((private if sub.startswith('+') else root) + '\\' + sub.lstrip('+')).rstrip('\\')

    class Fake:
        def records(self, wanted):
            yield 'RACE', 0x166729

        def data(self):
            return b''.join(room.fields(SAKD=0x24593 if i == 4 else 0x345ae, SGNM='Test.hkx')
                            + b''.join(room.fields(SAPT=expand(p)) for p in paths)
                            + room.fields(SRAF=0 if i == 4 else 1) for i, (paths, _) in enumerate(examples))

    available = {s[1:] for _, order in examples for s in order if s.startswith('+')}
    blob = room.race_copy(Fake().data(), 0x166729, room.race_id(11)+1, 'MGSPlayer', 'MGS', available)
    found = [[v[:-1].decode() for k, v in entry if k == 'SAPT']
             for entry, _ in room.entries(blob[24:])]
    assert found == [[expand(s) for s in expected] for _, expected in examples]
    custom = [root + r'\Weapon\Custom', root]
    for grip in ('pistol', 'gripriflestraight', 'assault'):
        paths = room.ordered(custom, 'MGSPlayer', 'MGS', available, grip)
        assert (paths.index(private) < paths.index(custom[0])) == (grip == 'assault')

    for i, key in enumerate((0x1f947, 0x1f948, 0x464ef)):
        entry = [('STKD', room.u(key))] + [('SAPT', room.zstring(expand(p))) for p in examples[i][0]]
        paths = room.search_order(entry, 1, 'MGSPlayer', 'MGS', available)
        assert paths[0] == expand(['+player', r'+weapon\pistol\player', r'+weapon\gripriflestraight\player'][i])
        if i:
            assert paths.index(private) > paths.index(expand(examples[i][0][1]))


def test_private_gun_targets():
    from modded import additions
    import struct
    rows = [[room.fields(SGNM='Test.hkx', SAPT=room.ROOT, SRAF=1)] for _ in room.SETS]
    blob = additions(['Fallout4.esm', room.NAME], rows)
    offset = 24
    for i in range(len(rows)):
        sig, size, flags, fid = struct.unpack_from('<4sIII', blob, offset)
        assert sig == b'RACE' and fid == 0x2000810 + i
        data = blob[offset+24:offset+24+size]
        assert dict(room.esp.subs(data))['SADD'] == room.u(room.race_id(i) + 1)
        assert len(list(room.entries(data))) == 1
        offset += 24 + size
    assert offset == len(blob)

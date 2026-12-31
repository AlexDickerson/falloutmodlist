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

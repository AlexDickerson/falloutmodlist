from reviewbox import contents


def test_master_indices_follow_load_order():
    kit = [{"kit": [{"plugin": "B.esp", "id": "FE201801"},
                    {"plugin": "a.esl", "id": "820"},
                    {"plugin": "A.esl", "id": "820", "count": 3},
                    {"plugin": "Fallout4.esm", "id": "F"}]}]
    masters, entries = contents(kit, ["Fallout4.esm", "Unused.esp", "A.esl", "B.esp"])
    assert masters == ["Fallout4.esm", "A.esl", "B.esp"]
    assert [(i, n) for i, n, _ in entries] == [(0x02000801, 1), (0x01000820, 3), (15, 1)]


def test_invalid_order():
    for order in ([], ["Fallout4.esm"], ["B.esp", "Fallout4.esm"], ["Fallout4.esm", "B.esp", "b.esp"]):
        try:
            contents([{"kit": [{"plugin": "B.esp", "id": "801"}]}], order)
        except ValueError:
            continue
        raise AssertionError(order)


def test_box_references(tmp_path):
    import struct

    import esp
    from ownbox import BOX_ID, PLACED_ID, ROOM, container

    masters = ["Fallout4.esm", "A.esl", "B.esp"]
    model = dict(OBND=bytes(12), MODL=b"test\0", MODT=b"")
    path = tmp_path / "GearTestCheck.esp"
    path.write_bytes(container([], model, masters, "Test", (1, 2),
                               [(0x01000801, 1, "a"), (0x02000042, 5, "b")], path.name))
    p = esp.Plugin(path, path.name)
    assert p.light and p.master_names == masters
    records = {sig: (form, list(esp.subs(p.data(flags, offset, size))))
               for sig, form, flags, offset, size in p.records(["CONT", "CELL"])}
    assert records["CELL"][0] == ROOM
    assert records["REFR"][0] == 0x03000000 | PLACED_ID
    assert records["CONT"][0] == 0x03000000 | BOX_ID
    assert dict(records["REFR"][1])["NAME"] == struct.pack("<I", records["CONT"][0])
    assert [struct.unpack("<Ii", v) for k, v in records["CONT"][1] if k == "CNTO"] == [
        (0x01000801, 1), (0x02000042, 5)]
    p.buf.close()

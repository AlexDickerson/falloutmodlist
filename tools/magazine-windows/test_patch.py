import struct
import math

import clear
import patch


class Shape:
    """Two squares a little apart, each of two triangles with a point of its own for each corner."""
    points = [(0, 0, 0), (1, 0, 0), (0, 0, 1), (1, 0, 0), (1, 0, 1), (0, 0, 1), (0, 0, 3), (1, 0, 3), (0, 0, 4)]
    faces = [(0, 1, 2), (3, 4, 5), (6, 7, 8)]


def test_pieces_join_points_at_the_same_place():
    assert sorted(map(len, patch.pieces(Shape()))) == [1, 2]


def test_fit_gives_value_and_slope():
    z = [0.0, 1.0, 2.0, 3.0, 4.0]
    value, slope = patch.fit(z, [1 + 2 * v + v * v for v in z], 2.5)
    assert math.isclose(value, 12.25, rel_tol=1e-6) and math.isclose(slope, 7.0, rel_tol=1e-6)


def test_follower_of_a_straight_stack_goes_straight():
    centres = [(0.0, 5.0, 10.0 - 0.5 * k) for k in range(36)]
    moves = patch.travel(centres, 30)
    assert len(moves) == 37
    for shown, (forward, up, degrees) in enumerate(moves):
        assert math.isclose(forward, 0, abs_tol=1e-6) and math.isclose(degrees, 0, abs_tol=1e-6)
        assert math.isclose(up, 0.5 * (30 - shown), abs_tol=1e-6)


def test_follower_turns_with_a_bent_stack():
    centres = [(0.0, 8.0 + 0.02 * (0.4 * k) ** 2, 3.0 - 0.4 * k) for k in range(36)]
    moves = patch.travel(centres, 30)
    forward, up, degrees = moves[30]
    assert math.isclose(forward, 0, abs_tol=1e-6) and math.isclose(up, 0, abs_tol=1e-6) and degrees == 0
    assert moves[0][2] < moves[15][2] < 0 < moves[36][2]


def test_each_round_the_window_shows_has_its_own_shape():
    groups = patch.groups(30, 13)
    assert groups[:4] == [(1, 1), (2, 2), (3, 12), (13, 13)] and groups[-1] == (30, 30) and len(groups) == 21
    assert [k for first, last in groups for k in range(first, last + 1)] == list(range(1, 31))


def test_dots_cover_their_share():
    data = clear.dots((10, 20, 30), 0.5, cell=2, width=8)
    pixels = data[148:]
    assert len(pixels) == 8 * 8 * 4
    assert sum(1 for i in range(3, len(pixels), 4) if pixels[i] == 255) == 32
    assert sum(1 for i in range(3, len(clear.dots((0, 0, 0), 0.75, 2, 8)[148:]), 4) if clear.dots((0, 0, 0), 0.75, 2, 8)[148 + i] == 255) == 48


def test_stack_goes_down_the_curve():
    back, slope = clear.polyfit([(z, 7 + 0.01 * z * z) for z in range(-10, 5)])
    magazine = dict(top=4.0, step=0.5, x=[0.0, 0.8], from_back=2.0)
    first, tenth = clear.stack(0, magazine, back, slope), clear.stack(10, magazine, back, slope)
    assert first[0] == 0.0 and clear.stack(1, magazine, back, slope)[0] == 0.8
    assert first[2] == 4.0 and tenth[2] == -1.0 and first[3] == 0 and tenth[3] != 0


def test_each_copy_of_a_shape_gets_its_own_shader():
    class Fake:
        def __init__(self):
            shape = bytearray(12 + clear.SHADER_AT + 8)
            struct.pack_into("<i", shape, 12 + clear.SHADER_AT, 0)
            self.blk = [["BSLightingShaderProperty", bytearray(b"shader")]]
            self.shape = ["BSTriShape", shape]

    nif = Fake()
    used = [struct.unpack_from("<i", patch.own_shader(nif, nif.shape)[1], 12 + clear.SHADER_AT)[0] for _ in range(2)]
    assert used == [1, 2] and nif.blk[1][1] == nif.blk[2][1] == bytearray(b"shader")

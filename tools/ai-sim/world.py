"""Write the killhouse for the simulator: python world.py > killhouse.txt. Meters, from tools/killhouse/layout.py."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "ai-tests"))
import overlay  # noqa: E402

import layout  # noqa: E402

K = overlay.METERS


def lines():
    yield "size", *layout.HALL
    for x0, y0, x1, y1, openings in overlay.walls():
        upright = x0 == x1
        at, end = (y0, y1) if upright else (x0, x1)
        for center, width in [*openings, (None, 0)]:
            stop = end if center is None else center - width / 2
            yield ("wall", x0, at, x0, stop) if upright else ("wall", at, y0, stop, y0)
            if center is not None:
                yield ("door", x0, center, 0) if upright else ("door", center, y0, 1)
                at = center + width / 2
    for kind, x, y, turns in layout.COVER:
        w, h = overlay.SIZE[kind]
        w, h = (h, w) if turns % 2 else (w, h)
        yield "cover", x - w / 2, y - h / 2, x + w / 2, y + h / 2
    for _, x, y, _ in layout.SPOTS:
        yield "spot", x, y


for kind, *numbers in lines():
    last = numbers.pop() if kind == "door" else None
    print(kind, *(f"{n * K:.3f}" for n in numbers), *([last] if last is not None else []))

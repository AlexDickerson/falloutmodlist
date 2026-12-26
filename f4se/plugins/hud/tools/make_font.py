"""Writes src/Font.h: the outlines of M PLUS 1 Code as numbers, so that the HUD can draw it without a font file.

python make_font.py <bold static font file> ../src/Font.h     (needs fonttools, brotli and skia-pathops)
"""
import sys

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.removeOverlaps import removeOverlaps

FIRST, LAST = 33, 126


def contours(glyphs, name):
    """Each contour as [(x, y), (control x, control y, x, y), ...] with y pointing down."""
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    result = []
    for operation, points in pen.value:
        points = [(round(x), round(-y)) for x, y in points]
        if operation == "moveTo":
            result.append([points[0]])
        elif operation == "lineTo":
            result[-1].append(points[0])
        elif operation == "qCurveTo":
            controls, end = points[:-1], points[-1]
            for i, control in enumerate(controls):
                following = controls[i + 1] if i + 1 < len(controls) else None
                stop = ((control[0] + following[0]) // 2, (control[1] + following[1]) // 2) if following else end
                result[-1].append(control + stop)
        elif operation != "closePath":
            raise ValueError(operation)
    return result


def main():
    font = TTFont(sys.argv[1])
    names = [font.getBestCmap()[code] for code in range(FIRST, LAST + 1)]
    removeOverlaps(font, names)
    glyphs = font.getGlyphSet()

    # M x y, L x y, Q control x, control y, x, y, and Z after each contour
    data, starts = [], []
    for name in names:
        starts.append(len(data))
        for contour in contours(glyphs, name):
            for i, point in enumerate(contour):
                data += ["M" if i == 0 else "L" if len(point) == 2 else "Q", *point]
            data.append("Z")
    starts.append(len(data))

    def rows(values):
        lines, line = [], "\t\t"
        for value in values:
            if len(line) > 110:
                lines.append(line.rstrip())
                line = "\t\t"
            line += f"{value}, "
        return "\n".join([*lines, line.rstrip()])

    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as out:
        out.write(f"""#pragma once

// Made by tools/make_font.py. Don't edit.
// Outlines of M PLUS 1 Code Bold, Copyright 2021 The M+ FONTS Project Authors
// (https://github.com/coz-m/MPLUS_FONTS), under the SIL Open Font License 1.1, see data/FieldHUD/F4SE/Plugins/FieldHUD-font-license.txt.

#include <array>
#include <cstdint>

namespace Font
{{
	inline constexpr double UNITS{{ {font['head'].unitsPerEm} }};  // in one em
	inline constexpr double ADVANCE{{ {font['hmtx'][names[0]][0]} }};
	inline constexpr double CAP_HEIGHT{{ {font['OS/2'].sCapHeight} }};
	inline constexpr int    FIRST{{ {FIRST} }};
	inline constexpr int    LAST{{ {LAST} }};

	// Steps of an outline, each followed by its points: M and L have one, Q has a control point and an end.
	inline constexpr std::int16_t M{{ 10000 }};
	inline constexpr std::int16_t L{{ 10001 }};
	inline constexpr std::int16_t Q{{ 10002 }};
	inline constexpr std::int16_t Z{{ 10003 }};

	// Where each character starts in OUTLINES, and the end.
	inline constexpr std::array<std::uint16_t, {len(starts)}> STARTS{{
{rows(starts)}
	}};

	inline constexpr std::array<std::int16_t, {len(data)}> OUTLINES{{
{rows(data)}
	}};
}}
""")


main()

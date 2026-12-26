"""Writes IronManGunSounds.esp: 400 sound records for the DLL to fill, all like the MP5's own player shot.
Usage: python make_esp.py <mod folder>. Also writes the silent files that the records point at."""
import struct, sys
from pathlib import Path

SOUNDS, FIRST = 400, 0x810


def field(name, data):
    return name + struct.pack("<H", len(data)) + data


def record(kind, flags, form, data):
    return kind + struct.pack("<IIIIHH", len(data), flags, form, 0, 131, 0) + data


def text(value):
    return value.encode("ascii") + b"\0"


def sound(slot):
    return record(b"SNDR", 0, 0x01000000 | FIRST + slot, b"".join([
        field(b"EDID", text(f"IronMan_GunShot{slot:03}")),
        field(b"CNAM", bytes.fromhex("0a54ef1e")),  # standard sound
        field(b"GNAM", struct.pack("<I", 0x04AEEF)),  # category and output model of the player's guns in the base game
        field(b"ANAM", text(f"Data\\Sound\\FX\\IronManGunSounds\\shot{slot:03}.wav")),
        field(b"ONAM", struct.pack("<I", 0x038BF0)),
        field(b"LNAM", bytes(4)),
        field(b"BNAM", struct.pack("<bbBBH", 0, 0, 0x80, 0, 0)),  # pitch, its variation, priority, volume variation, volume cut
    ]))


def main(folder):
    records = b"".join(map(sound, range(SOUNDS)))
    group = b"GRUP" + struct.pack("<I4sIII", 24 + len(records), b"SNDR", 0, 0, 0) + records
    header = record(b"TES4", 0x200, 0, b"".join([  # 0x200: light, takes no slot in the load order
        field(b"HEDR", struct.pack("<fII", 1.0, SOUNDS + 1, FIRST + SOUNDS)),
        field(b"CNAM", text("AlexDickerson")),
        field(b"MAST", text("Fallout4.esm")), field(b"DATA", bytes(8)),
    ]))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "IronManGunSounds.esp").write_bytes(header + group)

    files = folder / "Sound" / "FX" / "IronManGunSounds"
    files.mkdir(parents=True, exist_ok=True)
    silence = bytes(480 * 4)
    wav = b"RIFF" + struct.pack("<I4s4sIHHIIHH4sI", 36 + len(silence), b"WAVE", b"fmt ", 16, 1, 2, 48000, 192000, 4, 16, b"data", len(silence)) + silence
    for slot in range(SOUNDS):
        (files / f"shot{slot:03}.wav").write_bytes(wav)


main(Path(sys.argv[1]))

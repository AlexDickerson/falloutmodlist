"""Writes IronManMemories.pex, next to its source, without the Papyrus compiler. Run it again after changing a function.

python script.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "gear-test-cell"))
import pex  # noqa: E402

NATIVE_GLOBAL = 3
TEXT = [("asMemory", "String")]
functions = [(name, params, [], [], "Bool", NATIVE_GLOBAL) for name, params in
             (("Enter", TEXT), ("Finish", []), ("Leave", []), ("IsInside", []), ("IsFinished", TEXT))]
blob = pex.script("IronManMemories", "", functions, "IronManMemories.psc", "ironman", "ironman", const=0, hidden=True)
(HERE / "data" / "IronManMemories" / "Scripts" / "IronManMemories.pex").write_bytes(blob)
print(len(blob), "bytes")

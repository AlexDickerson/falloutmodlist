"""Corrects faults in the CommonLibF4 submodule before it is compiled. Run it before a build of your own too.

Scaleform::RefCountImpl::AddRef adds with a plain ++ while Release, and the game itself, count atomically. A plain
++ on one thread can overwrite a change made on another, so a reference is lost or never goes away. A game menu
with one reference too many is never destroyed: leaving the weapon bench then left the player stuck.
"""
from pathlib import Path

HEADER = Path(__file__).resolve().parent.parent / "lib/commonlibf4/include/Scaleform/R/RefCountBase.h"
WRONG = "REX::TAtomicRef myRefCount{ refCount };\n\t\t\t++refCount;"
RIGHT = "REX::TAtomicRef myRefCount{ refCount };\n\t\t\t++myRefCount;"

text = HEADER.read_bytes().decode("utf-8")
crlf = "\r\n" in text
text = text.replace("\r\n", "\n")
if text.count(WRONG) == 1:
    text = text.replace(WRONG, RIGHT)
    HEADER.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    print("fixed Scaleform::RefCountImpl::AddRef")
elif RIGHT not in text:
    raise SystemExit(f"{HEADER}: AddRef is not as expected. See whether this fix is still needed.")

"""lists.py of the gun merge, for the visual plugin: same commands, other plugin name."""
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "gun-merge")]
import lists
lists.NAME = "IronManVisuals.esp"
{"gather": lists.gather, "remap": lists.remap}[sys.argv[1]](*sys.argv[2:])

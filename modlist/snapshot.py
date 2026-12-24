"""Copy the tracked parts of the live MO2 folder into this checkout.

    python modlist/snapshot.py ["E:\\Games\\Mods\\Fallout 4\\Fallout Iron Man"]

Reads the MO2 folder and never writes to it. Rebuilds modlist/live, mods.csv and
plugins.csv from scratch, so `git diff` afterwards shows what changed in the list.
Close MO2 first, because it writes its profile files on exit. Needs Python 3.9+.
"""
import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = r"E:\Games\Mods\Fallout 4\Fallout Iron Man"
PROFILE = "profiles/Simple Ammo Switch"
XEDIT = "tools/xEdit.4.1.5f(1)/Edit Scripts"
COMPILER_SETTINGS = "_archive-audit/trial.compiler_settings"

# Paths relative to the MO2 folder. Every one must exist.
FILES = [
    *(f"{PROFILE}/{name}" for name in (
        "modlist.txt", "plugins.txt", "loadorder.txt", "lockedorder.txt",
        "plugingroups.txt", "archives.txt", "settings.ini", "initweaks.ini",
        "fallout4.ini", "fallout4custom.ini", "fallout4prefs.ini",
    )),
    # Our own plugins and scripts
    "mods/Weapon Balance/WeaponBalance.esp",
    "mods/Weapon Balance/Scripts/Source/User/Weap/LL_Inject_Manager.psc",
    "mods/Weapon Balance/Scripts/Source/User/fallout4.ppj",
    "mods/General Balance/GameBalance.esp",
    "mods/SCOURGE Balance/ScoureBalance.esp",
    "mods/Perk Overhaul/PerkOverhaul.esp",
    "mods/SimpleAmmoSwitch/SimpleAmmoSwitch.esp",
    "mods/SimpleAmmoSwitch/F4SE/Plugins/RobCo_Patcher/weapon/Simple Ammo Switcher/SAS_Add_AP.ini",
    "mods/SimpleAmmoSwitch/Scripts/Source/User/fallout4.ppj",
    "mods/SimpleAmmoSwitch/Scripts/Source/User/SAS/AmmoSwap3.psc",
    "mods/SimpleAmmoSwitch/Scripts/Source/User/SAS/AmmoSwapQuest.psc",
    # Our xEdit scripts and the data they read
    *(f"{XEDIT}/{name}" for name in (
        "Add Fictional Prefix.pas",
        "Add Selected Weapons to Container Items.pas",
        "Add Unique Prefix to Plugin Weapons.pas",
        "Add Unique Prefix to Weapons.pas",
        "Claude Cull Final.pas",
        "Claude Remove Deleted Mods.pas",
        "Copy WEAP Records to New Plugin.pas",
        "Copy ZOOM Records for Selected Weapons.pas",
        "Export Data Properties.pas",
        "Export Records with DNAM.pas",
        "Extract FormID and Full Name.pas",
        "FO4 - Generate Leveled Lists from JSON.pas",
        "FO4 - Inject Custom Lists into Vanilla.pas",
        "Find Damage-Only Weapon Mods.pas",
        "Log Record Weight.pas",
        "Move Unique Prefix to EditorID.pas",
        "Normalize WEAP Damage by Ammo.pas",
        "Normalize ZOOM Values.pas",
        "Remove Weapon Prefix from FULL.pas",
        "Search Items and Log FormIDs.pas",
        "Set Weapon Damage to Zero.pas",
        "Update Ammo From JSON.pas",
        "ammo.json",
        "dtValues.txt",
        "itemsToSearch.txt",
        "leveled_list_mappings.json",
        "weapons.json",
    )),
]
# Whole mods of ours. Patterns are allowed, and each must match at least one file.
FOLDERS = ["mods/MCM Settings", "mods/Iron Man - *"]

PLUGIN_TYPES = {".esp", ".esm", ".esl"}
HOME_FOLDER = re.compile(rb"[A-Z]:[\\/]+Users[\\/]", re.IGNORECASE)


def copy_files(root, live):
    wanted = list(FILES)
    for folder in FOLDERS:
        found = [p for match in root.glob(folder) for p in match.rglob("*") if p.is_file()]
        if not found:
            sys.exit(f"Nothing found in {root / folder}")
        wanted += [p.relative_to(root).as_posix() for p in found]
    missing = [rel for rel in wanted if not (root / rel).is_file()]
    if missing:
        sys.exit("Missing from the MO2 folder:\n  " + "\n  ".join(missing))

    if live.exists():
        shutil.rmtree(live)
    for rel in wanted:
        target = live / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, target)


def copy_compiler_settings(root, live):
    """Keep the Wabbajack settings, minus the image path in a home folder."""
    settings = json.loads((root / COMPILER_SETTINGS).read_text(encoding="utf-8-sig"))
    if HOME_FOLDER.match(settings["ModListImage"].encode()):
        settings["ModListImage"] = ""
    text = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
    (live / "wabbajack.compiler_settings").write_text(text, encoding="utf-8", newline="\n")


def read_states(root):
    states = {}
    for line in (root / PROFILE / "modlist.txt").read_text(encoding="utf-8-sig").splitlines():
        if line[:1] in "+-" and line:
            states[line[1:]] = "yes" if line[0] == "+" else "no"
    return states


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def list_mods(root, states):
    """One row per installed mod: where it came from and which file."""
    rows = []
    for folder in sorted((root / "mods").iterdir(), key=lambda p: p.name.lower()):
        if not folder.is_dir() or folder.name.endswith("_separator"):
            continue
        meta = folder / "meta.ini"
        text = meta.read_text(encoding="utf-8", errors="replace") if meta.is_file() else ""

        def field(name):
            match = re.search(rf"^{name}=(.*)$", text, re.MULTILINE)
            return match.group(1).strip().strip('"') if match else ""

        mod_id = field("modid")
        archive = re.split(r"[\\/]", field("installationFile"))[-1]
        file_ids = [i for i in dict.fromkeys(
            re.findall(r"^\d+\\fileid=(\d+)", text, re.MULTILINE)) if i != "0"]
        download = root / "downloads" / f"{archive}.meta"
        if not file_ids and archive and download.is_file():
            file_ids = re.findall(r"^fileID=([1-9]\d*)", download.read_text(
                encoding="utf-8", errors="replace"), re.MULTILINE)
        rows.append([
            folder.name,
            states.get(folder.name, "not in profile"),
            field("gameName") if mod_id not in ("", "0", "-1") else "",
            mod_id if mod_id not in ("", "0", "-1") else "",
            ";".join(file_ids),
            field("version"),
            archive,
        ])
    return rows


def list_plugins(root, states):
    """One row per plugin file, hashed so edits to other authors' plugins show up."""
    rows = []
    for path in (root / "mods").glob("*/*"):
        if path.suffix.lower() in PLUGIN_TYPES and path.is_file():
            data = path.read_bytes()
            rows.append([
                path.parent.name, path.name,
                states.get(path.parent.name, "not in profile"),
                len(data), hashlib.sha256(data).hexdigest(),
            ])
    return sorted(rows, key=lambda r: (r[0].lower(), r[1].lower()))


def check_home_folders():
    bad = [p for p in HERE.rglob("*")
           if p.is_file() and p != Path(__file__).resolve() and HOME_FOLDER.search(p.read_bytes())]
    if bad:
        sys.exit("Contains a path in a Windows home folder, don't commit:\n  "
                 + "\n  ".join(map(str, bad)))


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ROOT)
    if not (root / "ModOrganizer.ini").is_file():
        sys.exit(f"No MO2 folder at {root}")
    if HERE.is_relative_to(root.resolve()):
        sys.exit("Keep this checkout outside the MO2 folder")

    live = HERE / "live"
    copy_files(root, live)
    copy_compiler_settings(root, live)
    states = read_states(root)
    mods = list_mods(root, states)
    plugins = list_plugins(root, states)
    write_csv(HERE / "mods.csv",
              ["mod", "enabled", "game", "nexus_mod_id", "nexus_file_ids", "version", "archive"], mods)
    write_csv(HERE / "plugins.csv", ["mod", "plugin", "mod_enabled", "bytes", "sha256"], plugins)
    check_home_folders()
    print(f"{len(mods)} mods, {len(plugins)} plugins, "
          f"{sum(p.is_file() for p in live.rglob('*'))} files copied")


if __name__ == "__main__":
    main()

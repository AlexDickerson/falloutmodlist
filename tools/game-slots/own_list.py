"""Starts a program with its own mod list, without Mod Organizer. See "A list of your own" in README.md.

python own_list.py <spec.json> <new folder for this copy> -- <program> [arguments]

The spec has base (Mod Organizer's folder), game, profile, usvfs (usvfs_x64.dll) and changes, see compose().
For tests of the game use `game.py claim --list` instead.

It uses usvfs, the library with which Mod Organizer shows mods to the game, but gives each copy a file system of its own.
So copies with different lists run side by side, and Mod Organizer can stay closed.
"""
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

from pc import PC

PLUGINS = (".esp", ".esl", ".esm")
OVERWRITE = ("F4SE", "MCM", "CellOffsetCache")  # what the game changes in Mod Organizer's overwrite folder; each copy gets its own
SETTINGS = (".ini", ".mem", ".toml", ".json")   # and of these kinds in F4SE and MCM of a mod, because a game that saves its settings writes to the mod
KEYS = {"replace", "add", "without", "plugins_after", "ini"}


class BadSpec(Exception):
    pass


def enabled(modlist):
    """The mods that are on, from lowest to highest priority. The file has the highest first."""
    return [line[1:] for line in reversed(modlist.splitlines()) if line.startswith("+")]


def plugins_in(folder):
    return sorted(f.name for f in Path(folder).iterdir() if f.suffix.lower() in PLUGINS)


def compose(base, profile, spec):
    """Folders from lowest to highest priority, and the text of plugins.txt.

    spec: replace {mod name: folder}, add [folders, the last one wins], without [mod names],
    plugins_after {new plugin: installed plugin}; other new plugins go to the end of the load order.
    ini {file such as fallout4prefs.ini: {section: {setting: value}}} is for prepare()."""
    if unknown := spec.keys() - KEYS:
        raise BadSpec(f"unknown in the spec: {', '.join(sorted(unknown))}")
    base, profile = Path(base), Path(profile)
    mods = enabled((profile / "modlist.txt").read_text(encoding="utf-8-sig"))
    replace, without = spec.get("replace", {}), set(spec.get("without", []))
    if missing := [f for f in spec.get("ini", {}) if not (profile / f).is_file() or Path(f).suffix.lower() != ".ini"]:
        raise BadSpec(f"no such .ini file in the profile: {', '.join(missing)}")
    if missing := (replace.keys() | without) - set(mods):
        raise BadSpec(f"not switched on in this profile: {', '.join(sorted(missing))}")
    added = [Path(f) for f in spec.get("add", [])]
    for folder in [*map(Path, replace.values()), *added]:
        if not folder.is_dir():
            raise BadSpec(f"no such folder: {folder}")
    layers = [Path(replace.get(m, base / "mods" / m)) for m in mods if m not in without] + added

    lines = (profile / "plugins.txt").read_text(encoding="utf-8-sig").splitlines()
    changed = [base / "mods" / m for m in replace.keys() | without]
    if changed or added:
        # A plugin goes when its mod was taken out and nothing else still brings it.
        gone = {p.lower() for f in changed for p in plugins_in(f)}
        if gone:
            gone -= {p.lower() for f in layers if f.is_dir() for p in plugins_in(f)}
        lines = [n for n in lines if n.lstrip("*").lower() not in gone]
        known = {n.lstrip("*").lower() for n in lines}
        after = {k.lower(): v.lower() for k, v in spec.get("plugins_after", {}).items()}
        for folder in [*map(Path, replace.values()), *added]:
            for plugin in plugins_in(folder):
                if plugin.lower() in known:
                    continue
                at = len(lines)
                if target := after.get(plugin.lower()):
                    names = [n.lstrip("*").lower() for n in lines]
                    if target not in names:
                        raise BadSpec(f"{plugin} should load after {target}, which isn't in the load order")
                    at = names.index(target) + 1
                lines.insert(at, "*" + plugin)
                known.add(plugin.lower())
    return layers, "\r\n".join(lines) + "\r\n"


def version(base_version, spec):
    """A number for the installed list plus the changes of the spec, down to the content of every changed file."""
    parts = [base_version, json.dumps({k: v for k, v in spec.items() if k in ("without", "plugins_after", "ini")}, sort_keys=True)]
    for name, folder in [*sorted(spec.get("replace", {}).items()), *(("", f) for f in spec.get("add", []))]:
        parts.append(name)
        for file in sorted(f for f in Path(folder).rglob("*") if f.is_file()):
            with open(file, "rb") as f:
                parts.append(f"{file.relative_to(folder).as_posix().lower()} {hashlib.file_digest(f, 'md5').hexdigest()}")
    return hashlib.md5("\n".join(parts).encode()).hexdigest()[:8]


def with_values(text, values):
    """The text of an .ini file with other values: {section: {setting: value}}."""
    lines, section, left = [], None, {s.lower(): {k.lower(): (k, v) for k, v in found.items()} for s, found in values.items()}

    def rest():
        lines.extend(f"{k}={v}" for k, v in left.pop(section, {}).values())
    for line in text.splitlines():
        if line.strip().startswith("["):
            rest()
            section = line.strip()[1:].split("]")[0].lower()
        name = line.split("=")[0].strip().lower()
        if "=" in line and name in left.get(section, {}):
            k, v = left[section].pop(name)
            line = f"{k}={v}"
        lines.append(line)
    rest()
    for title in values:
        if section := title.lower() if title.lower() in left else None:
            lines.append(f"[{title}]")
            rest()
    return "\r\n".join(lines) + "\r\n"


def own_settings(layers, own):
    """Copies the settings files that win. The names in own keep the spelling of the first mod that has them."""
    spelled, winners = {}, {}
    for layer in layers:
        for top in ("F4SE", "MCM"):
            for folder, _, files in os.walk(layer / top):
                for file in files:
                    if file.lower().endswith(SETTINGS):
                        source = Path(folder) / file
                        name = source.relative_to(layer).as_posix()
                        winners[spelled.setdefault(name.lower(), name)] = source
    for name, source in winners.items():
        (own / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, own / name)     # without a write protection that the source may have


def prepare(base, profile, spec, folder, game, documents, appdata):
    """Fills the folder of this copy. Returns the links: (source, where the game sees it, new files go to the source)."""
    base, profile, folder, game = Path(base), Path(profile), Path(folder), Path(game)
    layers, plugins = compose(base, profile, spec)
    own_profile, own = folder / "profile", folder / "overwrite"
    own_profile.mkdir(parents=True)
    own.mkdir()
    for file in profile.iterdir():
        if file.suffix.lower() in (".ini", ".txt"):
            shutil.copy2(file, own_profile)
    (own_profile / "plugins.txt").write_text(plugins, encoding="utf-8", newline="")
    for name, values in spec.get("ini", {}).items():
        text = (profile / name).read_text(encoding="cp1252")
        (own_profile / (profile / name).name).write_text(with_values(text, values), encoding="cp1252", newline="")
    (own_profile / "saves").mkdir()
    own_settings(layers, own)
    for name in OVERWRITE:
        if (base / "overwrite" / name).is_dir():
            shutil.copytree(base / "overwrite" / name, own / name, dirs_exist_ok=True)
    # Explicit test INIs take precedence over saved MCM choices in this copy only.
    for added in spec.get("add", []):
        mcm = Path(added) / "MCM"
        for ini in mcm.rglob("*.ini"):
            target = own / "MCM" / ini.relative_to(mcm)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ini, target)
    data = game / "Data"
    links = [(f, data, False) for f in [*layers, base / "overwrite"] if f.is_dir()]
    links += [(f / "Root", game, False) for f in layers if (f / "Root").is_dir()]
    links.append((own, data, True))
    links += [(f, Path(documents) / f.name, False) for f in own_profile.glob("*.ini") if f.name.lower().startswith("fallout4")]
    links += [(own_profile / n, Path(appdata) / n, False) for n in ("plugins.txt", "loadorder.txt")]
    links.append((own_profile / "saves", Path(documents) / "__MO_Saves", True))
    return links


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                *((n, wintypes.DWORD) for n in ("x", "y", "width", "height", "columns", "rows", "fill", "flags")),
                ("show", wintypes.WORD), ("reserved2", wintypes.WORD), ("reserved3", ctypes.c_void_p),
                ("input", wintypes.HANDLE), ("output", wintypes.HANDLE), ("error", wintypes.HANDLE)]


class ProcessInformation(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


class FileSystem:
    """One virtual file system. Lasts as long as this process or a program in it."""
    RECURSIVE, CREATE_TARGET = 8, 4     # measured, not from its header

    def __init__(self, dll, name):
        self.dll = ctypes.WinDLL(str(dll), use_last_error=True)
        d, p, text = self.dll, ctypes.c_void_p, wintypes.LPCWSTR
        d.usvfsCreateParameters.restype = p
        d.usvfsSetInstanceName.argtypes = [p, ctypes.c_char_p]
        d.usvfsSetDebugMode.argtypes = [p, wintypes.BOOL]
        d.usvfsSetLogLevel.argtypes = d.usvfsSetCrashDumpType.argtypes = [p, ctypes.c_uint8]
        d.usvfsSetCrashDumpPath.argtypes = [p, ctypes.c_char_p]
        d.usvfsCreateVFS.argtypes = d.usvfsFreeParameters.argtypes = [p]
        d.usvfsCreateVFS.restype = wintypes.BOOL
        d.usvfsInitLogging.argtypes = [ctypes.c_bool]
        d.usvfsAddSkipFileSuffix.argtypes = d.usvfsAddSkipDirectory.argtypes = d.usvfsBlacklistExecutable.argtypes = [text]
        d.usvfsVirtualLinkDirectoryStatic.argtypes = d.usvfsVirtualLinkFile.argtypes = [text, text, ctypes.c_uint]
        d.usvfsVirtualLinkDirectoryStatic.restype = d.usvfsVirtualLinkFile.restype = wintypes.BOOL
        d.usvfsCreateProcessHooked.argtypes = [text, wintypes.LPWSTR, p, p, wintypes.BOOL, wintypes.DWORD, p, text,
                                               ctypes.POINTER(StartupInfo), ctypes.POINTER(ProcessInformation)]
        d.usvfsCreateProcessHooked.restype = wintypes.BOOL
        d.usvfsGetVFSProcessList2.argtypes = [ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.POINTER(wintypes.DWORD))]
        d.usvfsGetVFSProcessList2.restype = wintypes.BOOL
        d.usvfsInitLogging(True)        # its shared log has one name for all file systems on the PC, so leave that to Mod Organizer
        parameters = d.usvfsCreateParameters()
        d.usvfsSetInstanceName(parameters, name.encode("ascii"))
        d.usvfsSetDebugMode(parameters, False)
        d.usvfsSetLogLevel(parameters, 2)
        d.usvfsSetCrashDumpType(parameters, 0)
        d.usvfsSetCrashDumpPath(parameters, b"")
        made = d.usvfsCreateVFS(parameters)
        d.usvfsFreeParameters(parameters)
        if not made:
            raise ctypes.WinError(ctypes.get_last_error())
        d.usvfsAddSkipFileSuffix(".mohidden")
        d.usvfsAddSkipDirectory(".git")

    def link(self, source, target, new_files):
        if Path(source).is_dir():
            made = self.dll.usvfsVirtualLinkDirectoryStatic(str(source), str(target), self.RECURSIVE | (self.CREATE_TARGET if new_files else 0))
        else:
            made = self.dll.usvfsVirtualLinkFile(str(source), str(target), 0)
        if not made:
            raise OSError(f"couldn't show {source} at {target}: {ctypes.WinError(ctypes.get_last_error())}")

    def start(self, command, folder):
        """Returns the pid and a handle."""
        startup, process = StartupInfo(cb=ctypes.sizeof(StartupInfo)), ProcessInformation()
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
        if not self.dll.usvfsCreateProcessHooked(None, line, None, None, False, 0, None, str(folder), ctypes.byref(startup), ctypes.byref(process)):
            raise ctypes.WinError(ctypes.get_last_error())
        return process.pid, process.process

    def processes(self):
        count, found = ctypes.c_size_t(), ctypes.POINTER(wintypes.DWORD)()
        if not self.dll.usvfsGetVFSProcessList2(ctypes.byref(count), ctypes.byref(found)):
            return []
        return [found[i] for i in range(count.value)]       # a few bytes stay allocated, once a second


def documents_folder():
    buffer = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer)        # CSIDL_PERSONAL
    return Path(buffer.value) / "My Games" / "Fallout4"


def child_of(parent, name, seconds=10):
    """The pid of the program with this name that the parent started."""
    for _ in range(seconds * 10):
        if found := [p.pid for p in PC().processes({name.lower()}) if p.parent == parent]:
            return found[0]
        time.sleep(0.1)
    raise OSError(f"{name} didn't start")


def end(pids):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.TerminateProcess.argtypes, kernel.CloseHandle.argtypes = [wintypes.HANDLE, wintypes.UINT], [wintypes.HANDLE]
    for pid in pids:
        if handle := kernel.OpenProcess(1, False, pid):     # PROCESS_TERMINATE
            kernel.TerminateProcess(handle, 1)
            kernel.CloseHandle(handle)


def run(whole, folder, command, each=lambda: None, report=None):
    """Starts the program and stays until everything in the file system has ended, because that ends with this process.
    Calls `each` every five seconds. Writes started.json with the program's pid once it runs, into `report` or else the folder."""
    base, game, folder = Path(whole["base"]), Path(whole["game"]), Path(folder)
    links = prepare(base, base / "profiles" / whole["profile"], whole["changes"], folder, game, documents_folder(),
                    Path(os.environ["LOCALAPPDATA"]) / "Fallout4")
    began = time.monotonic()
    system = FileSystem(whole["usvfs"], f"ironman_{os.getpid()}")
    for link in links:
        system.link(*link)
    linked = time.monotonic() - began

    def inside():
        return [p for p in system.processes() if p != os.getpid()]
    try:
        if Path(command[0]).name.lower() == "f4se_loader.exe":
            # Often only a mod brings it, and only a program inside sees that. It takes the mod's folder for its own and would look
            # for the game there. And unless it waits, it ends at once, and then nobody can tell whose game that is.
            command = ["cmd.exe", "/c", ".\\f4se_loader.exe", *command[1:], "-waitforclose", "-altexe", str(game / "Fallout4.exe")]
            shell, handle = system.start(command, game)
            pid = child_of(shell, "f4se_loader")
        else:
            pid, handle = system.start(command, game)
        report = Path(report or folder)
        temp = report / "started.tmp"
        temp.write_text(json.dumps({"pid": pid, "links": len(links), "seconds": round(linked, 1)}), encoding="utf-8")
        os.replace(temp, report / "started.json")
        # A program is missing from the list until it has loaded usvfs, so the first one counts by itself, and only a
        # list that stays empty says that all have ended.
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        empty = seconds = 0
        while empty < 5:
            empty = 0 if kernel.WaitForSingleObject(handle, 0) or inside() else empty + 1
            time.sleep(1)
            seconds += 1
            if seconds % 5 == 0:
                each()
    except BaseException:
        end(inside())       # or a game would stay behind that nobody watches
        raise


def main(argv):
    split = argv.index("--")
    (spec, folder), command = argv[:split], argv[split + 1:]
    run(json.loads(Path(spec).read_text(encoding="utf-8")), folder, command)


if __name__ == "__main__":
    main(sys.argv[1:])

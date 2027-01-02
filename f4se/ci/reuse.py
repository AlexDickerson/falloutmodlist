"""Finds which plugins this build has to compile, and copies the others from earlier builds.

  plan    decides what to compile and puts the finished DLLs of the rest in dist/
  finish  checks that dist/ holds every plugin and writes inputs.json for later builds

Every plugin has a hash of all that goes into its DLL. A build uploads those hashes next to its DLLs. If an
earlier build of this repository had the same hash, its DLL is the one we would get, so it is used again.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # f4se/
# Keep packaging, release automation and cache policy out of the compiler inputs.
# Bump the format if the meaning of an input changes.
FORMAT = "f4se-v2"
COMMON = {"xmake.lua", "../.gitmodules", "ci/fix_library.py", "ci/compile/action.yml", "ci/prepare.ps1"}
TEST_DATA = {
    "gameplay": (
        "plugins/gameplay/power-armor-weapons/data/PowerArmorWeapons/F4SE/Plugins/PowerArmorWeapons_SmallGuns.txt",
        "plugins/gunplay/bullet-time/data/GunFamilies/F4SE/Plugins/IronMan_GunFamilies.txt",
    ),
}
PLUGINS_ARTIFACT = "f4se-plugins"
INPUTS_ARTIFACT = "f4se-plugins-inputs"
BUILDS_TO_SEARCH = 15


def run(*command):
    return subprocess.run(command, cwd=ROOT, check=True, capture_output=True, encoding="utf-8").stdout


def tracked():
    """Read the whole input tree once, including modes, gitlinks and paths."""
    lines = run("git", "ls-tree", "-rz", "HEAD", "--", ".", "../.gitmodules")
    return {line.split("\t", 1)[1]: line for line in lines.split("\0") if line and not line.endswith(".md")}


def shared_headers(files, headers, includes):
    """Follow literal includes through shared headers. Overcount ambiguous names on Windows."""
    pending, found = list(files), set()
    while pending:
        path = pending.pop()
        if path not in includes:
            text = (ROOT / path).read_text(encoding="utf-8-sig")
            names = set()
            for include in re.findall(r"^\s*#\s*include\b([^\n]*)", text, re.M):
                literal = re.match(r'\s*[<"]([^>"]+)[>"]', include)
                if not literal:
                    # Macro or line continuation. Assume every shared header is reachable.
                    return set(headers)
                names.add(Path(literal[1].replace("\\", "/")).name.casefold())
            includes[path] = {h for h in headers if Path(h).name.casefold() in names}
        pending.extend(includes[path] - found)
        found.update(includes[path])
    return found


def read_plugins():
    tree = tracked()
    common = {p for p in tree if p.startswith("lib/")}
    recipe = [f"{p} {hashlib.sha256((ROOT / p).read_bytes()).hexdigest()}" for p in sorted(COMMON)]
    headers = {p for p in tree if p.startswith("shared/") and not p.startswith("shared/tests/") and p != "shared/xmake.lua"}
    includes = {}

    def digest(paths):
        lines = [FORMAT, os.environ["TOOLCHAIN"], *recipe, *(tree[p] for p in sorted(common | paths))]
        return hashlib.sha256("\n".join(lines).encode()).hexdigest()

    shared_tests = digest({p for p in tree if p.startswith("shared/")})
    plugins = {}
    for script in sorted(ROOT.glob("plugins/*/xmake.lua")):
        name, text = script.parent.name, script.read_text(encoding="utf-8")
        dlls = [target for target in re.findall(r'^target\("(\w+)"', text, re.M) if not target.endswith("Tests")]
        if len(dlls) != 1 or not re.fullmatch(r"[\w-]+", name):
            raise SystemExit(f"{script} should make one DLL, but has {dlls}")
        prefix = f"plugins/{name}/"
        files = {p for p in tree if p.startswith(prefix) and not re.match(rf"{prefix}([\w-]+/)?data/", p)}
        for other in set(re.findall(r'"\.\./([\w-]+/[\w/-]+)"', text)):
            files.update(p for p in tree if p.startswith(f"plugins/{other}/"))
        sources = {p for p in files if Path(p).suffix.lower() in {".h", ".hpp", ".inl", ".cpp", ".c", ".cc", ".cxx", ".inc", ".hxx"}}
        files.update(shared_headers(sources, headers, includes))
        # Missing or renamed inputs also change the hash and force the test to run.
        files.update(p for p in TEST_DATA.get(name, ()) if p in tree)
        plugins[name] = {"dll": dlls[0], "inputs": digest(files), "shared_tests": shared_tests}
    if not plugins or len({p["dll"].casefold() for p in plugins.values()}) != len(plugins):
        raise SystemExit("Expected a nonempty set of distinct plugin DLLs")
    return plugins


def download(run_id, artifact, folder):
    run("gh", "run", "download", str(run_id), "-R", os.environ["GITHUB_REPOSITORY"], "-n", artifact, "-D", str(folder))


def earlier_builds(folder, plugins):
    found = json.loads(run("gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/artifacts?name={INPUTS_ARTIFACT}&per_page=50"))
    # A pull request from a fork can upload anything under these names, so only builds of our own branches count.
    ours = [a["workflow_run"]["id"] for a in found["artifacts"]
            if not a["expired"] and a["workflow_run"]["head_repository_id"] == a["workflow_run"]["repository_id"]]

    def manifest(run_id):
        try:
            download(run_id, INPUTS_ARTIFACT, folder / str(run_id))
            data = json.loads((folder / str(run_id) / "inputs.json").read_text(encoding="utf-8"))
            return {name: entry for name, entry in data.items()
                    if name in plugins and isinstance(entry, dict) and entry.get("inputs") == plugins[name]["inputs"]
                    and isinstance(entry.get("commit"), str)}
        except (subprocess.CalledProcessError, OSError, AttributeError, ValueError):
            print(f"::warning::Skipping unreadable manifest from {run_id}")
            return {}

    # Prefer one download for a complete match. Bound the number of concurrent gh processes.
    with ThreadPoolExecutor(max_workers=4) as pool:
        candidates = ours[:BUILDS_TO_SEARCH]
        batches = [candidates[:1]] + [candidates[i:i+4] for i in range(1, len(candidates), 4)]
        for batch in batches:
            for run_id, matches in zip(batch, pool.map(manifest, batch)):
                if matches:
                    yield run_id, matches


def reuse(plugins, dist, folder):
    """Prefer a single complete bundle. Otherwise combine the best partial matches."""
    builds, reused = {}, {}

    def copy(run_id, matches):
        source = folder / f"{run_id}-plugins"
        try:
            download(run_id, PLUGINS_ARTIFACT, source)
        except (subprocess.CalledProcessError, OSError):
            print(f"::warning::Skipping unavailable bundle from {run_id}")
            return
        for name in matches:
            dll = plugins[name]["dll"]
            relative = Path(dll) / "F4SE/Plugins"
            files = [source / relative / (dll + suffix) for suffix in (".dll", ".pdb")]
            if not all(file.is_file() and file.stat().st_size for file in files):
                continue
            (dist / relative).mkdir(parents=True, exist_ok=True)
            for file in files:
                shutil.copy2(file, dist / relative)
            reused[name] = matches[name]["commit"]
        print(f"from build {run_id}: {', '.join(n for n in matches if n in reused)}")

    tests_current = False
    for run_id, matches in earlier_builds(folder, plugins):
        tests_current |= any(entry.get("shared_tests") == plugins[n]["shared_tests"] for n, entry in matches.items())
        if len(matches) == len(plugins):
            copy(run_id, {n: entry for n, entry in matches.items() if n not in reused})
            if len(reused) == len(plugins):
                return reused, tests_current
        else:
            builds[run_id] = matches
    while builds:
        run_id = max(builds, key=lambda key: len(builds[key].keys() - reused.keys()))
        matches = {n: entry for n, entry in builds.pop(run_id).items() if n not in reused}
        if not matches:
            break
        copy(run_id, matches)
    return reused, tests_current


def split_plugins(names):
    """Balance four clean builds by source count plus fixed per-DLL overhead for the PCH."""
    groups = [[] for _ in range(4)]
    weights = [0] * len(groups)
    costs = {n: 4 + len(list((ROOT / "plugins" / n).rglob("*.cpp"))) for n in names}
    for name in sorted(names, key=lambda n: -costs[n]):
        index = weights.index(min(weights))
        groups[index].append(name)
        weights[index] += costs[name]
    return [{"id": i + 1, "plugins": ",".join(group)} for i, group in enumerate(groups) if group]


def plan(everything, parallel):
    plugins, dist, reused, tests_current = read_plugins(), ROOT / "dist", {}, False
    if not everything:
        with tempfile.TemporaryDirectory() as folder:
            try:
                reused, tests_current = reuse(plugins, dist, Path(folder))
            except (subprocess.CalledProcessError, OSError, KeyError, ValueError) as error:
                print(f"::warning::Could not use earlier builds, so everything is compiled: {error}")
                shutil.rmtree(dist, ignore_errors=True)
                reused, tests_current = {}, False
    compiled = [name for name in plugins if name not in reused]
    print(f"to compile: {', '.join(compiled) or 'nothing'}")
    (ROOT / "plan.json").write_text(json.dumps({"plugins": plugins, "reused": reused}), encoding="utf-8")
    groups = split_plugins(compiled) if not reused and parallel and len(compiled) >= 8 else []
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
        selection = ",".join(compiled) if compiled else "@shared"
        file.write(f"BUILD_PLUGINS={selection}\n")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write(f"compile={'true' if compiled or not tests_current else 'false'}\n")
        file.write(f"groups={json.dumps(groups)}\n")


def finish():
    planned = json.loads((ROOT / "plan.json").read_text(encoding="utf-8"))
    plugins, reused = planned["plugins"], planned["reused"]
    for name, plugin in plugins.items():
        for suffix in (".dll", ".pdb"):
            file = ROOT / "dist" / plugin["dll"] / "F4SE/Plugins" / (plugin["dll"] + suffix)
            if not file.is_file() or not file.stat().st_size:
                raise SystemExit(f"{file} is missing")
        plugin["commit"] = reused.get(name) or os.environ["BUILD_COMMIT"]
        print(f"{plugin['dll']:<20} {'used again' if name in reused else 'compiled':<11} {plugin['commit']}")
    (ROOT / "inputs.json").write_text(json.dumps(plugins, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        plan(everything="--everything" in sys.argv, parallel="--parallel" in sys.argv)
    else:
        finish()

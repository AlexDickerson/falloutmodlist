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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # f4se/
# A change to any of these compiles everything.
COMMON = ["xmake.lua", "shared", "lib", "ci", "../.github/workflows/f4se-plugins.yml"]
PLUGINS_ARTIFACT = "f4se-plugins"
INPUTS_ARTIFACT = "f4se-plugins-inputs"
BUILDS_TO_SEARCH = 15


def run(*command):
    return subprocess.run(command, cwd=ROOT, check=True, capture_output=True, encoding="utf-8").stdout


def tracked(*paths):
    """Mode, content hash and path of every committed file under these paths."""
    lines = run("git", "ls-tree", "-r", "HEAD", "--", *paths).splitlines()
    if not lines:
        raise SystemExit(f"nothing is committed under {paths}")
    return [line for line in lines if not line.endswith(".md")]


def read_plugins():
    toolchain = os.environ["TOOLCHAIN"]
    common = tracked(*COMMON)
    plugins = {}
    for script in sorted(ROOT.glob("plugins/*/xmake.lua")):
        name, text = script.parent.name, script.read_text(encoding="utf-8")
        dlls = [target for target in re.findall(r'^target\("(\w+)"', text, re.M) if not target.endswith("Tests")]
        if len(dlls) != 1:
            raise SystemExit(f"{script} should make one DLL, but has {dlls}")
        # data/ is copied from the checkout by every build and is not part of the DLL.
        files = [line for line in tracked(f"plugins/{name}") if f"\tplugins/{name}/data/" not in line]
        for other in sorted(set(re.findall(r'"\.\./([\w-]+/[\w/-]+)"', text))):
            files += tracked(f"plugins/{other}")
        content = "\n".join([toolchain, *common, *files])
        plugins[name] = {"dll": dlls[0], "inputs": hashlib.sha256(content.encode()).hexdigest()}
    return plugins


def download(run_id, artifact, folder):
    run("gh", "run", "download", str(run_id), "-R", os.environ["GITHUB_REPOSITORY"], "-n", artifact, "-D", str(folder))


def earlier_builds(folder):
    found = json.loads(run("gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/artifacts?name={INPUTS_ARTIFACT}&per_page=50"))
    # A pull request from a fork can upload anything under these names, so only builds of our own branches count.
    ours = [a["workflow_run"]["id"] for a in found["artifacts"]
            if not a["expired"] and a["workflow_run"]["head_repository_id"] == a["workflow_run"]["repository_id"]]
    for run_id in ours[:BUILDS_TO_SEARCH]:
        download(run_id, INPUTS_ARTIFACT, folder / str(run_id))
        yield run_id, json.loads((folder / str(run_id) / "inputs.json").read_text(encoding="utf-8"))


def reuse(plugins, dist, folder):
    """Copies what it can into dist and returns {plugin: commit it was built from}."""
    builds = dict(earlier_builds(folder))
    reused = {}
    while True:
        matches = {run_id: [name for name, plugin in plugins.items() if name not in reused
                            and build.get(name, {}).get("inputs") == plugin["inputs"]] for run_id, build in builds.items()}
        run_id = max(matches, key=lambda key: len(matches[key]), default=None)
        if run_id is None or not matches[run_id]:
            return reused
        source = folder / f"{run_id}-plugins"
        download(run_id, PLUGINS_ARTIFACT, source)
        for name in matches[run_id]:
            dll = plugins[name]["dll"]
            target = dist / dll / "F4SE/Plugins"
            target.mkdir(parents=True, exist_ok=True)
            for suffix in (".dll", ".pdb"):
                shutil.copy2(source / dll / "F4SE/Plugins" / (dll + suffix), target)
            reused[name] = builds[run_id][name]["commit"]
        print(f"from build {run_id}: {', '.join(matches[run_id])}")


def plan(everything):
    plugins, dist, reused = read_plugins(), ROOT / "dist", {}
    if not everything:
        with tempfile.TemporaryDirectory() as folder:
            try:
                reused = reuse(plugins, dist, Path(folder))
            except (subprocess.CalledProcessError, OSError, KeyError, ValueError) as error:
                print(f"::warning::Could not use earlier builds, so everything is compiled: {error} {getattr(error, 'stderr', '')}")
                shutil.rmtree(dist, ignore_errors=True)
                reused = {}
    compiled = [name for name in plugins if name not in reused]
    print(f"to compile: {', '.join(compiled) or 'nothing'}")
    (ROOT / "plan.json").write_text(json.dumps({"plugins": plugins, "reused": reused}), encoding="utf-8")
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
        # Empty means every plugin, see xmake.lua.
        file.write(f"BUILD_PLUGINS={','.join(compiled) if reused else ''}\n")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write(f"compile={'true' if compiled else 'false'}\nfull={'false' if reused else 'true'}\n")


def finish():
    planned = json.loads((ROOT / "plan.json").read_text(encoding="utf-8"))
    plugins, reused = planned["plugins"], planned["reused"]
    for name, plugin in plugins.items():
        for suffix in (".dll", ".pdb"):
            file = ROOT / "dist" / plugin["dll"] / "F4SE/Plugins" / (plugin["dll"] + suffix)
            if not file.is_file():
                raise SystemExit(f"{file} is missing")
        plugin["commit"] = reused.get(name) or os.environ["BUILD_COMMIT"]
        print(f"{plugin['dll']:<20} {'used again' if name in reused else 'compiled':<11} {plugin['commit']}")
    (ROOT / "inputs.json").write_text(json.dumps(plugins, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        plan(everything="--everything" in sys.argv)
    else:
        finish()

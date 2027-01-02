"""Offline checks for the F4SE planner. No game, network, xmake or built DLLs needed."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import reuse


class PlannerTests(unittest.TestCase):
    def setUp(self):
        # Keep simulated workflow warnings out of the real Actions log.
        self.enterContext(redirect_stdout(io.StringIO()))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "f4se"
        self.env = self.base / "env"
        self.output = self.base / "output"
        self.enterContext(patch.object(reuse, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, TOOLCHAIN="msvc", BUILD_COMMIT="new", GITHUB_REPOSITORY="example/list",
                                     GITHUB_ENV=str(self.env), GITHUB_OUTPUT=str(self.output)))
        self.tree = {}
        self.enterContext(patch.object(reuse, "tracked", return_value=self.tree))
        for path in reuse.COMMON:
            self.put(path, "recipe")
        self.put("shared/Counter.h", '#include "Draw.h"')
        self.put("shared/Draw.h", '#include "Counter.h"')
        self.put("shared/tests/test.cpp", "test")
        self.put("plugins/hud/xmake.lua", 'target("Hud", function()')
        self.put("plugins/hud/src/main.cpp", '#include <Counter.h>')
        self.put("plugins/rig/xmake.lua", 'target("Rig", function()\n    add_includedirs("../hud/include")')
        self.put("plugins/hud/include/API.h", "api")
        self.put("plugins/gameplay/xmake.lua", 'target("Armor", function()')
        for path in reuse.TEST_DATA["gameplay"]:
            self.put(path, "gun")
        self.plugins = reuse.read_plugins()
        self.manifest = {name: dict(entry, commit="old") for name, entry in self.plugins.items()}

    def put(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        self.tree[path] = path + " " + content

    def changed(self):
        return {n for n, p in reuse.read_plugins().items() if p["inputs"] != self.plugins[n]["inputs"]}

    def test_transitive_shared_header_with_cycle(self):
        self.put("shared/Draw.h", "edited")
        self.assertEqual(self.changed(), {"hud"})

    def test_macro_include_is_conservative(self):
        self.put("plugins/hud/src/main.cpp", "#include HEADER")
        self.plugins = reuse.read_plugins()
        self.put("shared/New.h", "ambiguous")
        self.assertEqual(self.changed(), {"hud"})

    def test_sibling_api(self):
        self.put("plugins/hud/include/API.h", "new")
        self.assertEqual(self.changed(), {"hud", "rig"})

    def test_feature_in_a_group(self):
        self.put("plugins/hud/feature/src/main.cpp", '#include "Draw.h"')
        self.assertEqual(self.changed(), {"hud"})
        self.put("plugins/rig/xmake.lua", 'target("Rig", function()\n    add_includedirs("../hud/feature/include")')
        self.plugins = reuse.read_plugins()
        self.put("plugins/hud/feature/include/API.h", "new")
        self.assertEqual(self.changed(), {"hud", "rig"})

    def test_packaging_and_data(self):
        self.put("ci/release.py", "packaging")
        self.put("plugins/hud/data/Hud/menu.ini", "new")
        self.put("plugins/hud/feature/data/Feature/menu.ini", "new")
        self.assertEqual(self.changed(), set())

    def test_data_read_by_tests(self):
        for path in reuse.TEST_DATA["gameplay"]:
            self.put(path, "edited")
            self.assertEqual(self.changed(), {"gameplay"})
            del self.tree[path]
            self.assertEqual(self.changed(), {"gameplay"})
            self.put(path, "gun")

    def test_library_patch(self):
        self.put("ci/fix_library.py", "new")
        self.assertEqual(self.changed(), set(self.plugins))

    def test_shared_tests_alone(self):
        self.put("shared/tests/test.cpp", "edited")
        self.assertEqual(self.changed(), set())
        self.assertNotEqual(reuse.read_plugins()["hud"]["shared_tests"], self.plugins["hud"]["shared_tests"])
        with patch.object(reuse, "reuse", return_value=({"hud": "old", "rig": "old", "gameplay": "old"}, False)):
            reuse.plan(False, True)
        self.assertIn("BUILD_PLUGINS=@shared", self.env.read_text())
        self.assertIn("compile=true", self.output.read_text())

    def bundle(self, run_id, artifact, folder):
        if artifact == reuse.INPUTS_ARTIFACT:
            folder.mkdir()
            (folder / "inputs.json").write_text(json.dumps(self.manifest))
            return
        for plugin in self.plugins.values():
            dll = plugin["dll"]
            target = folder / dll / "F4SE/Plugins"
            target.mkdir(parents=True)
            for suffix in (".dll", ".pdb"):
                (target / (dll + suffix)).write_bytes(b"test")

    def test_newest_complete_match_stops_search(self):
        def artifact(number, head=1):
            return {"expired": False, "workflow_run": {"id": number, "head_repository_id": head, "repository_id": 1}}
        listed = json.dumps({"artifacts": [artifact(3, 2), artifact(2), artifact(1)]})
        with patch.object(reuse, "run", return_value=listed), patch.object(reuse, "download", side_effect=self.bundle) as get:
            reuse.plan(False, True)
        self.assertEqual([c.args[0] for c in get.call_args_list], [2, 2])
        self.assertIn("compile=false", self.output.read_text())
        reuse.finish()
        self.assertEqual(json.loads((self.root / "inputs.json").read_text()), self.manifest)

    def test_unavailable_bundle_falls_back(self):
        def download(run_id, artifact, folder):
            if run_id == 2:
                raise OSError("expired")
            self.bundle(run_id, artifact, folder)
        with patch.object(reuse, "earlier_builds", return_value=[(2, self.manifest), (1, self.manifest)]), \
                patch.object(reuse, "download", side_effect=download):
            reuse.plan(False, True)
        self.assertIn("compile=false", self.output.read_text())

    def test_one_missing_symbol_only_rebuilds_its_owner(self):
        def download(run_id, artifact, folder):
            self.bundle(run_id, artifact, folder)
            (folder / "Rig/F4SE/Plugins/Rig.pdb").unlink()

        with patch.object(reuse, "earlier_builds", return_value=[(1, self.manifest)]), \
                patch.object(reuse, "download", side_effect=download):
            reuse.plan(False, True)
        self.assertIn("BUILD_PLUGINS=rig", self.env.read_text())
        self.assertIn("compile=true", self.output.read_text())
        self.assertIn("groups=[]", self.output.read_text())
        self.assertFalse((self.root / "dist/Rig").exists())

    def test_combines_partial_matches(self):
        builds = [(1, {"hud": self.manifest["hud"]}),
                  (2, {n: p for n, p in self.manifest.items() if n != "hud"})]
        with patch.object(reuse, "earlier_builds", return_value=builds), \
                patch.object(reuse, "download", side_effect=self.bundle):
            reuse.plan(False, True)
        self.assertIn("compile=false", self.output.read_text())
        reuse.finish()
        self.assertEqual(json.loads((self.root / "inputs.json").read_text()), self.manifest)

    def test_assembly_rejects_incomplete_pair(self):
        self.bundle(1, reuse.PLUGINS_ARTIFACT, self.root / "dist")
        (self.root / "dist/Hud/F4SE/Plugins/Hud.pdb").unlink()
        with patch.object(reuse, "reuse") as reuse_call:
            reuse.plan(True, False)
            reuse_call.assert_not_called()
        with self.assertRaisesRegex(SystemExit, "Hud.pdb"):
            reuse.finish()

    def test_clean_parallel_and_serial(self):
        for i in range(13):
            self.put(f"plugins/extra-{i}/xmake.lua", f'target("Extra{i}", function()')
        with patch.object(reuse, "reuse") as reuse_call:
            reuse.plan(True, True)
            groups = json.loads(self.output.read_text().split("groups=")[1])
            self.assertEqual(len(groups), 4)
            self.assertCountEqual([n for group in groups for n in group["plugins"].split(",")], reuse.read_plugins())
            self.output.write_text("")
            reuse.plan(True, False)
            self.assertIn("groups=[]", self.output.read_text())
            reuse_call.assert_not_called()


if __name__ == "__main__":
    unittest.main()

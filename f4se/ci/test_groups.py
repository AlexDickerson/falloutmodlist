"""Two features of one DLL must not give the same name to different things: the linker would silently keep one of them."""
import re
import unittest
from collections import defaultdict
from pathlib import Path

PLUGINS = Path(__file__).resolve().parent.parent / "plugins"
# A declaration at the start of a line, so outside any namespace. Names in an unnamed namespace are never a problem.
NAMED = re.compile(r"^(?:inline |constexpr |static )*(?:namespace|class|struct|union|enum class|enum) (\w+)(?!.*;$)", re.M)
FUNCTION = re.compile(r"^(?!namespace|class|struct|union|enum|using|template|static |extern|return|else|#|//)[\w:<>,&* ]*[\w>&*] \*?(\w+)\(", re.M)
SHARED = {"RE", "REL", "Features"}              # the game's own types, and the list of features
COPIES = {"PrismaUI_F4_API.h"}                  # the same file in each


def clashes(group):
    names = defaultdict(set)
    for file in group.glob("*/src/**/*"):
        if file.suffix in (".h", ".cpp") and file.name not in COPIES:
            text = file.read_text(encoding="utf-8")
            for name in NAMED.findall(text) + FUNCTION.findall(text):
                names[name].add(file.relative_to(group).parts[0])
    return {name: sorted(features) for name, features in names.items() if len(features) > 1 and name not in SHARED}


class GroupTests(unittest.TestCase):
    def test_names_differ_between_features(self):
        for script in PLUGINS.glob("*/main.cpp"):
            with self.subTest(script.parent.name):
                self.assertEqual(clashes(script.parent), {})

    def test_every_feature_is_loaded(self):
        for script in PLUGINS.glob("*/main.cpp"):
            with self.subTest(script.parent.name):
                listed = re.findall(r'^\t\t\{ "(\w+)", "([\w-]+)", Features::(\w+) \}', script.read_text(encoding="utf-8"), re.M)
                self.assertEqual(sorted(folder for _, folder, _ in listed), sorted(p.parent.name for p in script.parent.glob("*/src")))
                ini = next(script.parent.glob("data/*/F4SE/Plugins/*.ini")).read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"^(\w+)=1$", ini, re.M), [name for name, _, _ in listed])


if __name__ == "__main__":
    unittest.main()

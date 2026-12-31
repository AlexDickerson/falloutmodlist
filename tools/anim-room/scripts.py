"""Killhouse compilation convention, native Windows compiler."""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compile_scripts(sdk, out):
    base = sdk / 'Data/Scripts/Source/Base'
    compiler = sdk / 'Papyrus Compiler/PapyrusCompiler.exe'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        for script in sorted(HERE.glob('*.psc')):
            subprocess.run([compiler, script.name, f'-i={HERE};{base}', f'-o={tmp}',
                            f'-f={base / "Institute_Papyrus_Flags.flg"}'],
                           cwd=tmp, check=True)
            name = script.with_suffix('.pex').name
            (out / name).write_bytes((Path(tmp) / name).read_bytes())


if __name__ == '__main__':
    compile_scripts(Path(sys.argv[1]), Path(sys.argv[2]).resolve())

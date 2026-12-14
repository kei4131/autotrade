"""Keep wheel copyright, license and notice texts with the binary."""
from importlib.metadata import distributions
from pathlib import Path
import shutil
for d in distributions():
    for entry in d.files or []:
        if entry.name.lower().startswith(('copyright','license','notice','copying','licence')):
            f=Path(d.locate_file(entry))
            if f.is_file() and '..' not in entry.parts:
                out=Path('dist/AutoTrade/licenses')/d.name/entry
                out.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(f,out)

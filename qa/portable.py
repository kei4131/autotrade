"""UTF-8 ZIP entries for Windows Explorer, including the original Chinese seed names."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys
archive=Path(sys.argv[1])
if len(sys.argv)==2:
    with ZipFile(archive,'w',ZIP_DEFLATED,compresslevel=4) as z:
        for f in sorted(Path('dist/AutoTrade').rglob('*')):
            if f.is_file(): z.write(f,f.relative_to('dist'))
else:
    with ZipFile(archive) as z:
        assert 'AutoTrade/AutoTrade.exe' in z.namelist()
        assert any('人设与思维' in n for n in z.namelist())
        z.extractall(sys.argv[2])

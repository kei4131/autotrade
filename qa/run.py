"""Run each scenario on clean ephemeral records. No API calls."""
import os,sys,subprocess,tempfile,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]
for scenario in ('extra','c2test','profiles'):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for name in ('web','knowledge/seed','sim','microstructure'):
            shutil.copytree(root/name,Path(d)/name,ignore=shutil.ignore_patterns('__pycache__','.live_settings.json','.heat_cache.jsonl'))
        for f in [*root.glob('*.py'),*(root/'qa').glob('*.py')]:shutil.copy(f,d)
        subprocess.run([sys.executable,'-B','-X','utf8',scenario+'.py'],cwd=d,check=True,env=dict(os.environ,AUTOTRADE_PROFILE=d,PYTHONUTF8='1'))

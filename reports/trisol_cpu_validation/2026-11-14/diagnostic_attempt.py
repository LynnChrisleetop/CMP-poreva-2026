import os,json,subprocess,re,time
from pathlib import Path
out=Path('/trisol/output');out.mkdir(exist_ok=True)
files=[Path('/root/.curlrc'),Path('/root/.wgetrc'),Path('/root/.pip/pip.conf'),Path('/root/.condarc')]
files+=list(Path('/root/.config').rglob('*')) if Path('/root/.config').exists() else []
rows=[]
for p in files:
 if not p.is_file():continue
 t=p.read_text(errors='replace')
 rows.append({'path':str(p),'bytes':p.stat().st_size,'credential_indicator':bool(re.search(r'(?i)(password|passwd|token|authorization|secret|credential|api[_-]?key|https?://[^/\s]+:[^/\s]+@)',t))})
print('CONFIG_AUDIT',json.dumps(rows),flush=True)
(out/'config-audit.json').write_text(json.dumps(rows,indent=2))
env=dict(os.environ,LD_LIBRARY_PATH='/opt/bindcraft-env/lib',PATH='/opt/bindcraft-env/bin:/usr/bin:/bin',HOME='/tmp/validation-home',CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',CPU_REPORT_DIR=str(out/'cpu-check'))
Path(env['HOME']).mkdir(exist_ok=True)
for c in [['ldd','/opt/BindCraft/functions/dssp'],['/opt/BindCraft/functions/dssp','--version']]:
 r=subprocess.run(c,env=env,capture_output=True,text=True);print('NATIVE_DIAGNOSTIC',c,r.returncode,r.stdout,r.stderr,flush=True)
r=subprocess.run(['/bin/bash','/opt/poreva/bin/entrypoint.sh','cpu-check'],env=env)
p=out/'cpu-check/preflight.json'
if p.exists():print('FAILED_DETAILS',json.dumps([c for c in json.loads(p.read_text())['checks'] if not c['ok']]),flush=True)
print('CPU_EXIT',r.returncode,flush=True)
print('DIAGNOSTICS_READY_180_SECONDS',flush=True)
time.sleep(180)
raise SystemExit(r.returncode)

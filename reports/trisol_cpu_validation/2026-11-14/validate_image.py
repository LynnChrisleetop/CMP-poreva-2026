import os,json,subprocess
from pathlib import Path
out=Path('/trisol/output');out.mkdir(parents=True,exist_ok=True)
paths=['/root/.ssh','/root/.git-credentials','/root/.vouch','/root/.trisol','/root/.lark-cli','/root/.config','/root/.docker/config.json','/root/.bash_history','/root/.codex','/root/.cursor','/root/.wenyon','/root/.netrc','/root/.aws','/root/.kube/config','/root/.curlrc','/root/.wgetrc','/root/.pip/pip.conf','/root/.condarc']
rows=[]
for name in paths:
 p=Path(name)
 try:
  exists=p.exists();count=sum(1 for f in p.rglob('*') if f.is_file()) if exists and p.is_dir() else int(exists)
  rows.append({'path':name,'exists':exists,'file_count':count})
 except OSError:rows.append({'path':name,'inspection_error':True})
r={'scope':'known credential/config paths; contents not read or printed','findings':rows,'gpu_requested':0}
(out/'credential-path-audit.json').write_text(json.dumps(r,indent=2))
print('CREDENTIAL_PATH_AUDIT',json.dumps(r),flush=True)
env=dict(os.environ,CUDA_VISIBLE_DEVICES='',NVIDIA_VISIBLE_DEVICES='void',JAX_PLATFORMS='cpu',HOME='/tmp/poreva-validation-home',CPU_REPORT_DIR=str(out/'cpu-check'),MPLCONFIGDIR='/tmp/poreva-validation-mpl')
Path(env['HOME']).mkdir(exist_ok=True)
r=subprocess.run(['/bin/bash','/opt/poreva/bin/entrypoint.sh','cpu-check'],env=env)
print('CPU_CHECK_EXIT',r.returncode,flush=True)
raise SystemExit(r.returncode)

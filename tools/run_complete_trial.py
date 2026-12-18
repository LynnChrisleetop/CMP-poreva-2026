#!/usr/bin/env python3
"""Bounded single-GPU trial with telemetry and immutable output manifest."""
import csv,hashlib,json,os,subprocess,threading,time,datetime,shutil
from pathlib import Path
out=Path('/trisol/output/trial-artifacts');out.mkdir(parents=True,exist_ok=True)
root=Path('/opt/poreva');stop=threading.Event();samples=[];errors=[]
def monitor():
    with (out/'gpu_samples.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['utc','elapsed_seconds','index','name','memory_used_MiB','memory_total_MiB','utilization_gpu_percent'])
        while not stop.is_set():
            try:
                r=subprocess.run(['nvidia-smi','--query-gpu=index,name,memory.used,memory.total,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=10)
                if r.returncode:errors.append(r.stderr[-300:])
                for row in csv.reader(r.stdout.splitlines()):
                    if len(row)!=5:continue
                    row=[v.strip() for v in row];w.writerow([datetime.datetime.now(datetime.timezone.utc).isoformat(),round(time.monotonic()-start,2)]+row);f.flush()
                    try:samples.append(float(row[2]))
                    except ValueError:pass
            except Exception as e:errors.append(type(e).__name__)
            stop.wait(5)
start=time.monotonic();start_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
env=dict(os.environ,BINDCRAFT_PYTHON='/opt/bindcraft-env/bin/python',BINDCRAFT_DIR='/opt/BindCraft',BINDCRAFT_OUTPUT=str(out),BINDCRAFT_TIMEOUT_SECONDS='3600',XLA_PYTHON_CLIENT_PREALLOCATE='false',OMP_NUM_THREADS='8',PYTHONUNBUFFERED='1',MPLBACKEND='Agg')
for k in ['JAX_PLATFORMS','CUDA_VISIBLE_DEVICES','NVIDIA_VISIBLE_DEVICES']:env.pop(k,None)
for src in (root/'configs/generation').glob('TNFA_bindcraft_smoke*.json'):shutil.copy2(src,out/src.name)
shutil.copy2(root/'tools/preflight_bindcraft.py',out/'preflight_bindcraft.py')
shutil.copy2(root/'tools/run_bindcraft_smoke.sh',out/'run_bindcraft_smoke.sh')
shutil.copy2(__file__,out/'run_complete_trial.py')
source=Path('/trisol/input/datasets/ds-0/1TNF_assembly_ABC.pdb')
meta={'start_utc':start_utc,'gpu_count':1,'design_timeout_seconds':3600,'sample_interval_seconds':5,'xla_preallocate':False,'target_sha256':hashlib.sha256(source.read_bytes()).hexdigest() if source.exists() else None,'image_ref':os.environ.get('TRIAL_IMAGE_REF'),'intent':'one accepted design or bounded failure; no batch run'}
(out/'run_metadata.json').write_text(json.dumps(meta,indent=2))
t=threading.Thread(target=monitor,daemon=True);t.start();rc=99
try:
    with (out/'runner.log').open('w') as log:
        proc=subprocess.Popen(['/bin/bash',str(root/'tools/run_bindcraft_smoke.sh')],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        for line in proc.stdout:print(line,end='',flush=True);log.write(line);log.flush()
        rc=proc.wait()
finally:
    stop.set();t.join(timeout=15)
    stats={}
    for name in ['trajectory_stats.csv','mpnn_design_stats.csv','final_design_stats.csv']:
        path=out/'designs'/name
        if path.exists():
            with path.open() as f:stats[name]=len(list(csv.DictReader(f)))
    summary={'exit_code':rc,'elapsed_seconds':round(time.monotonic()-start,2),'end_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sampled_peak_gpu_memory_MiB':max(samples) if samples else None,'gpu_sample_count':len(samples),'telemetry_errors':errors[:5],'rows':stats,'accepted_design_found':stats.get('final_design_stats.csv',0)>0,'pdb_count':len(list((out/'designs').rglob('*.pdb')))}
    (out/'trial_summary.json').write_text(json.dumps(summary,indent=2));print('TRIAL_SUMMARY',json.dumps(summary),flush=True)
    manifest=[]
    for f in sorted(out.rglob('*')):
        if f.is_file():manifest.append({'path':str(f.relative_to(out)),'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()})
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    (out/'COMPLETE').write_text('Artifact collection complete; scientific success is recorded in trial_summary.json.\n')
raise SystemExit(rc)

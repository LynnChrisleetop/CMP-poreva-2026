#!/usr/bin/python3
import os, subprocess
from pathlib import Path
subprocess.run(['mount','--make-rprivate','/'],check=True)
for path in ['/personal','/share','/root','/opt/poreva-cpu-cache','/opt/mamba']:
    if Path(path).exists():
        subprocess.run(['mount','-t','tmpfs','-o','size=16m,nosuid,nodev','tmpfs',path],check=True)
report='/opt/poreva/node-validation'
Path(report).mkdir(exist_ok=True)
env={'PATH':'/usr/bin:/bin','HOME':'/tmp/poreva-node-validation-home','LANG':'C.UTF-8','CUDA_VISIBLE_DEVICES':'','JAX_PLATFORMS':'cpu','CPU_REPORT_DIR':report,'MPLCONFIGDIR':'/tmp/poreva-node-validation-mpl'}
Path(env['HOME']).mkdir(exist_ok=True)
subprocess.run(['/bin/bash','/opt/poreva/bin/entrypoint.sh','cpu-check'],env=env,check=True)
print('ISOLATED_NODE_CPU_CHECK_PASSED: excluded directories hidden, clean environment, GPU disabled',flush=True)

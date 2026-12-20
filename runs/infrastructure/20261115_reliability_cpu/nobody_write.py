from pathlib import Path
p=Path('/personal/DPcompetition/poreva-open-2026/runs/infrastructure/20261115_reliability_cpu/nobody-target.bin')
try:
 p.write_bytes(b'nobody\n')
 print('WROTE')
except PermissionError:
 print('DENIED')

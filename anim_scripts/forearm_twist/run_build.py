"""Saves the chosen variant and builds it: python3 run_build.py <in.blend> <out.blend> [kind, 1u]"""
from variants import *
i, o = sys.argv[1:3]; v = make(dump(BLV, 'v2.npz'), (sys.argv[3:] or ['1u'])[0]); save(v, 'arm.npz')
r = subprocess.run([BL_, '-b', i, '--python', os.path.join(HERE, 'build_arm.py'), '--', o, os.path.join(FD, 'arm.npz')], capture_output=True, text=True)
print('\n'.join(l for l in (r.stdout + r.stderr).splitlines() if any(k in l for k in ('RINGS', 'BUILT', 'Error', 'error', 'cycle', 'File "', 'assert', 'Dependency'))))

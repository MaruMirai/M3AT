"""Writes clean weights + half bones with given amplitudes (halfclean.py's halves()).
  python3 halfvariant.py <weights.npz> <out.npz> hip_a0,hip_a1,hip_a2 arm_a0,arm_a1,arm_a2"""
import sys, numpy as np
sys.argv, args = sys.argv[:1] + [sys.argv[1], '/home/t/Programs/rimworld/M3AT/Models/unused/night_weights_data/_unused', '0'], sys.argv[1:]
import importlib.util
src = open(__file__.replace('halfvariant.py', 'halfclean.py')).read()
src = src[:src.index('class Half:')]   # the setup and halves() only, not the fit
g = {'__name__': 'hv'}; exec(compile(src, 'halfclean.py', 'exec'), g)
P = {'hip_h': list(map(float, args[2].split(','))), 'arm_h': list(map(float, args[3].split(',')))}
W = g['halves'](P); b = g['b']; B = g['B']
np.savez(args[1], W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0])
print('written', args[1], P)

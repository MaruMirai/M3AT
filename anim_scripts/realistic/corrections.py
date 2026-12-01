"""The correction keys, each on top of Realistic + its key: the wanted move less the plain one. The
head's keys need none: Realistic only moves the head. Writes realistic_keys.npz."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stack import *
b, s, hd, r = bodies(); L, G = frame(b, s); out = {'body__Realistic': r['D'], 'head__Realistic': r['HD']}
for k in CARRY: out['body__Realistic_' + k] = carried(b, L, b.keys[k]) - b.keys[k]
for k in OWN: out['body__Realistic_' + k] = OWN[k] - b.keys[k]
np.savez(os.path.join(D, 'realistic_keys.npz'), **out); print(list(out))

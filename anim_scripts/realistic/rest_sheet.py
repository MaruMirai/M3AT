"""The chibi and the realistic body side by side at rest.  python rest_sheet.py <out.png> [size]"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'articulation'))
from sheet import *
D = os.path.join(ROOT, 'Models/unused', os.environ.get('REALISTIC_DATA', 'realistic_6heads_data'))
b = Body(os.path.join(D, 'base.npz')); hd = np.load(os.path.join(D, 'head.npz')); r = np.load(os.path.join(D, 'realistic.npz'))
T = np.concatenate([b.T, hd['T'] + len(b.V)])
A = np.concatenate([b.V, hd['V']]); R = np.concatenate([r['P'], r['HV']])
C = {'whole': (0, 0, 14.9), 'back': (0, 0, 14.9), 'trunk': (0, 0, 21), 'leg': (2.2, 0, 8)}
VIEW.update({'whole': ('', 32, [(0, 1, 0), (-1, 0, 0)]), 'back': ('', 32, [(0, -1, 0), (-0.7, 0.7, -0.1)]),
             'trunk': ('', 15, [(0, 1, 0), (-1, 0, 0)]), 'leg': ('', 17, [(0, 1, 0), (-1, 0, 0)])})
sheet(os.path.abspath(sys.argv[1]), [(k, k, 0) for k in C], [('chibi', np.array([A]), T), ('realistic', np.array([R]), T)],
      lambda k, i: np.array(C[k], float), None, int(sys.argv[2]) if len(sys.argv) > 2 else 480)

"""Hips, waist and wrists: the shoulder file without the helpers and with each set merged.  python3 merge_sheet.py <out.png> name=file ..."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../shoulder_rhythm'))
a = sys.argv[1:]; sys.argv = sys.argv[:1]
from blade import *
from width import run
import sheet as S
b = Body(os.path.join(RD, 'ring70.npz')); names, R, base = battery(body())
pick = ['hip forward 90', 'hip forward 120', 'hip sit wide', 'both hips 90', 'hip back 35', 'waist forward 60', 'trunk twist 60', 'wrist roll 150', 'wrist roll 90 bend 60']
ids = [names.index(n) for n in pick]; R = R[ids]
V = [(n, run(os.path.abspath(f), R, base, on=0), b.T) for n, f in (x.split('=', 1) for x in a[1:])]
p = Pose(body(), R, base)
S.sheet(os.path.abspath(a[0]), [(n, S.kind_of(n), i) for i, n in enumerate(pick)], V, S.centre_of(p), None, 250)

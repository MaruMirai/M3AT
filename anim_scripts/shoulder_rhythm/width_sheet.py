"""Close pictures of the shoulder: the files and slider settings of sweep.py side by side, front and back.
  python3 width_sheet.py <out.png> "name=file.blend[:off][;prop=value...]" ..."""
from sweep import *
import sheet as S
out = os.path.abspath(sys.argv[1]); bones = clips()[4]; b = body(); names, R = both(b, bones); V = []
for a in sys.argv[2:]:
    n, spec = a.split('=', 1); X, m, _, _ = measure(spec, names, R, bones); V.append((n, X, m.T))
S.VIEW['c'] = ('shoulder.L', 5.6, [(-0.15, 1, -0.1), (0.15, -1, -0.25)])
rows = [(names[i], 'c', i) for i in [names.index(n) for n in ('side 0', 'side 20', 'side 45', 'side 90', 'side 120', 'side 150', 'side 170', 'forward 60', 'forward 90', 'across 45')]]
S.sheet(out, rows, V, lambda k, i: np.array([2.4, 0.1, 18.1 if not names[i].startswith('side 1') or names[i] == 'side 10' else 18.8]), None, 250)

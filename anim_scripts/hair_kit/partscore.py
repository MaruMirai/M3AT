"""How well a parting finder agrees with the partings marked by eye (partings_truth.tsv): per style found right (a
parting within TOL px of the marked column, or none where none is marked), at the wrong place, missed, or false.

    python3 anim_scripts/hair_kit/partscore.py <build folder> [module.function]   # default mass.Source
"""
import importlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K, mass as M

TOL = 7
VANILLA = {'Core', 'Royalty', 'Ideology', 'Biotech', 'Anomaly', 'Odyssey', '1930877982'}   # 1930877982: vanilla retextured


def column(src, fr):
    return None if src.kind != 'part' else fr['midX'] + (fr['cx'] - src.part_x) / fr['sx']


def main():
    build = sys.argv[1]
    find = M.Source
    if len(sys.argv) > 2:
        mod, fn = sys.argv[2].rsplit('.', 1)
        find = getattr(importlib.import_module(mod), fn)
    fr = K.read_frame(os.path.join(build, 'frame.txt'))
    H = K.Head(fr)
    here = os.path.dirname(os.path.abspath(__file__))
    tally = {'right': 0, 'wrong place': 0, 'missed': 0, 'false': 0}
    plain = dict(tally)   # vanilla's (low-detail art: Maru, 2026-12-10, not worth tuning for), counted apart
    for line in open(os.path.join(here, 'partings_truth.tsv')):
        if line.startswith('#') or not line.strip():
            continue
        st, want = line.split()
        p = os.path.join(build, 'sprites', st)
        if not os.path.exists(p + '_south.rgba'):
            print('%-36s no sprites' % st)
            continue
        got = column(find(H, K.Sprites(p, fr), fr), fr)
        if want == 'N':
            res = 'right' if got is None else 'false'
        elif got is None:
            res = 'missed'
        else:
            res = 'right' if abs(got - float(want)) <= TOL else 'wrong place'
        vanilla = st.split('__')[0] in VANILLA
        (plain if vanilla else tally)[res] += 1
        if res != 'right':
            print('%-36s want %-4s got %s  %s' % (st, want, '-' if got is None else '%.0f' % got, res))
    n = sum(plain.values())
    if n:
        print('vanilla: ' + ' '.join('%s %d' % kv for kv in plain.items()), '| %.0f%% right of %d' % (100 * plain['right'] / n, n))
    n = sum(tally.values())
    print('mods: ' + ' '.join('%s %d' % kv for kv in tally.items()), '| %.0f%% right of %d' % (100 * tally['right'] / n, n))


if __name__ == '__main__':
    main()

"""Two of qa.py's results as one before/after line a garment, to judge a batch change at a glance (qa_compare.py puts
the poses side by side instead):

    python3 anim_scripts/loop_garments/qa_diff.py <before qa.json> <after qa.json> [garment ...] [--all]

Per garment: triangles, slivers under 5 degrees, and the skin coming through and the holes summed over the poses in the
body's own shape (rig units squared, as seen; qa.txt's "over all" numbers), before -> after. Only garments whose numbers
moved are listed, unless garments are named or --all. A garment in one set only is listed as new or gone. Run both
through today's qa.py (and the same body.npz) for a fair comparison."""
import json, sys

KEYS = ('Fat', 'Hulk', 'Thin', 'Female', 'Male')   # body shapes' poses, left out of the sums


def numbers(r):
    """(triangles, under 5 degrees, through, holes) of one garment's qa.py entry."""
    t, h = r.get('through', {}), r.get('holes', {})
    own = [p for p in t if p.split(' ')[0] not in KEYS]
    through = sum(t[p].get('body', [0])[0] for p in own)
    holes = sum(h[p][0] for p in own if p in h)
    return r.get('triangles', 0), r.get('under5', 0), through, holes


def main():
    a = sys.argv[1:]
    every = '--all' in a
    a = [x for x in a if x != '--all']
    before, after = json.load(open(a[0])), json.load(open(a[1]))
    named = a[2:]
    names = named or sorted(set(before) | set(after))
    print('%-22s %15s %9s %17s %17s' % ('garment', 'triangles', '<5 deg', 'through', 'holes'))
    tot = [0.0, 0.0, 0.0, 0.0]
    for n in names:
        if n not in after:
            print('%-22s gone' % n)
            continue
        if n not in before:
            t, s, th, ho = numbers(after[n])
            print('%-22s new: %d triangles, %d under 5, through %.2f, holes %.2f' % (n, t, s, th, ho))
            continue
        b, f = numbers(before[n]), numbers(after[n])
        moved = any(abs(x - y) > 0.005 for x, y in zip(b, f))
        if not (moved or every or named):
            continue
        for i in range(4):
            tot[i] += f[i] - b[i]
        mark = lambda x, y, worse_up=True: '' if abs(y - x) < 0.05 else ('  !' if (y > x) == worse_up and abs(y - x) > 0.3 * max(abs(x), 0.3) else '')
        print('%-22s %6d -> %-6d %3d -> %-3d %6.2f -> %-6.2f %6.2f -> %-6.2f%s' % (
            n[:22], b[0], f[0], b[1], f[1], b[2], f[2], b[3], f[3], mark(b[2], f[2]) or mark(b[3], f[3])))
    print('%-22s %+15d %+9d %+17.2f %+17.2f' % ('change in all listed', tot[0], tot[1], tot[2], tot[3]))
    print('(! marks a garment whose through or holes rose by more than about a third)')


main()

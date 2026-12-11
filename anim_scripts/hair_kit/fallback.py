"""Which styles the kit should leave to the hull builder: those whose kit silhouette scores well under the hull's (score.py's
table), by FALLBACK_MARGIN in mean IoU, or under FALLBACK_LEAST outright (a ghoul's spikes, a saurid's frill: not hair).

    python3 anim_scripts/hair_kit/fallback.py <score.tsv> <hull label> <kit label> <out.txt>

Writes one style id a line; install_test.py leaves them out with KIT_FALLBACK=<out.txt>.
"""
import sys

FALLBACK_MARGIN = 0.05
FALLBACK_LEAST = 0.45


def main():
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    path, hull, kit, out = sys.argv[1:]
    d = {}
    for line in open(path).read().split('\n')[1:]:
        s = line.split('\t')
        if len(s) > 5:
            d.setdefault(s[0], {})[s[1]] = float(s[5])
    bad = sorted(i for i, v in d.items() if kit in v and hull in v and (v[kit] < v[hull] - FALLBACK_MARGIN or v[kit] < FALLBACK_LEAST))
    open(out, 'w').write('\n'.join(bad) + '\n')
    print('fallback: %d of %d styles left to the hull' % (len(bad), len(d)))


if __name__ == '__main__':
    main()

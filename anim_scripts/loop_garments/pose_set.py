"""Clip frames for fitting and testing hem weights (hem_weights.py), split by clip: a clip and its variants (the same
name before ~ or _slab, and a weapon's versions of a move) are all in one half, so a fit is tested on motion it hasn't
seen.  python3 pose_set.py <train.npz> <test.npz> [frames in each, 240]
Half of each set is frames picked evenly at random over its clips, half each clip's most bent frames."""
import os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'night_weights'))
from animread import read

train, test = sys.argv[1:3]
count = int(sys.argv[3]) if len(sys.argv) > 3 else 240
clips, bones, parents, _ = read()
rng = np.random.default_rng(11)


def family(name):
    return re.split(r'~|_slab|_Gun_|_MeleeWeapon_|_Weapon_|_CE_|_rifle|_pistol|_bow|_heavy|_[LR]$|\d+$', name)[0]


families = sorted({family(c) for c in clips})
rng.shuffle(families)
halves = (set(families[::2]), set(families[1::2]))


def bend(R):
    """How far each frame's joints are bent, all together."""
    total = 0
    for b, p in enumerate(parents):
        if p >= 0:
            L = np.einsum('fji,fjk->fik', R[:, p], R[:, b])
            total = total + np.arccos(np.clip((np.trace(L, axis1=1, axis2=2) - 1) / 2, -1, 1)) ** 2
    return total


for path, half in ((train, halves[0]), (test, halves[1])):
    mine = [c for c in clips if family(c) in half]
    picked = set()
    hard = sorted(((bend(clips[c][0]).max(), c, int(bend(clips[c][0]).argmax())) for c in mine), reverse=True)
    seen = {}
    for _, c, f in hard:   # at most two from a family, so one move's many weapons don't fill it
        if seen.get(family(c), 0) < 2 and len(picked) < count // 2:
            seen[family(c)] = seen.get(family(c), 0) + 1
            picked.add((c, f))
    by_family = {}
    for c in mine:
        by_family.setdefault(family(c), []).append(c)
    names = sorted(by_family)
    while len(picked) < count:
        c = rng.choice(by_family[rng.choice(names)])
        picked.add((str(c), int(rng.integers(len(clips[c][0])))))
    picked = sorted(picked)
    np.savez(path, names=np.array(['%s@%d' % p for p in picked]), bones=np.array(bones),
             R=np.array([clips[c][0][f] for c, f in picked]))
    print('%s: %d frames of %d clips in %d families' % (path, len(picked), len({c for c, _ in picked}), len(names)))

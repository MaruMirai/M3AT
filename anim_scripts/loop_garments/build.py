"""Builds garments.json's garments on a body, whatever kind each is, into one folder (run from anywhere, outside Blender;
it runs Blender itself):

    python3 anim_scripts/loop_garments/build.py <out folder> [garment ...] [--rig <.blend>] [--no-paint] [--blend]

- a garment with "loops" and no "skirt": cut out of the body along its loops (loop_cut.py);
- with a "skirt" block and loops: a coat, robe or skirt hung from its loops' cut (make_duster.py --spec);
- with "skirt": {"master": m}: Maru's hand-made skirt tube Models/bases/skirts/<m>.glb (or a path to a .glb), weighted
  (reweight_skirt.py) and, if the garment has loops, joined onto its top, cut by them, as a dress: the top's bottom loop
  must be skirt_waist, the masters' own ring. Then painted (paint_cloth.py: UVs and a fabric image), unless --no-paint.
  "reference" in the block names the top_only garment whose skirt the master's weights are taken from (DressTop).

No garment named: every one but the top_only ones (tops other garments are cut from). --rig: the body (default
Models/v2body.blend). --blend: also <out>/garments.blend, the body with the loop-cut garments on its rig. LOOP_LIB and
the cutter's LOOP_* settings are passed on, as is everything in the environment. Prints each tool's summary lines and
ends with one line a garment: made or FAILED."""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BLENDER = os.environ.get('BLENDER', '/home/t/Programs/blender-5.2.3-linux-x64/blender')
LIB = os.path.abspath(os.environ.get('LOOP_LIB') or HERE)
KEEP = ('LOOPCUT', '  loop', '    hem vs', 'LEAK', 'EASED', 'PATH', 'RINGS', 'SEEDS', 'UNPLANNED', 'UNKNOWN', 'SPEC',
        'SKIRT', 'DRESS', 'REFERENCE', 'PAINT', 'Error', 'rror:', 'Traceback', 'make_duster.py:', 'reweight_skirt.py:',
        'make_formal_shirt.py:')
JOBS = int(os.environ.get('BUILD_JOBS', '4'))
WARN = ('LEAK', 'PATH', 'RINGS', 'SEEDS', 'UNPLANNED', 'UNKNOWN')   # warnings (the cutter indents them)


def resolved(garments, name, seen=()):
    """common.resolved, without Blender."""
    spec = garments[name]
    base = spec.get('like')
    if not base:
        return dict(spec)
    if base in seen or base not in garments:
        raise SystemExit('build.py: %s: "like" names %s, which is %s' % (name, base, 'a loop' if base in seen else 'not there'))
    out = {k: v for k, v in resolved(garments, base, seen + (name,)).items() if k not in ('for', 'top_only')}
    out.update({k: v for k, v in spec.items() if k != 'like'})
    return out


def run(cmd, label, env=None):
    """Runs a Blender command from the repository's root; its summary lines, and whether it went through."""
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)
    text = p.stdout + p.stderr
    lines = [l for l in text.splitlines() if l.startswith(KEEP) or l.strip().startswith(('loop ', 'hem vs', 'thin triangle') + WARN)]
    ok = p.returncode == 0 and 'Traceback' not in text
    if 'Traceback' in text:   # the whole of it: the line saying what went wrong is at its end
        tb = text[text.index('Traceback'):].splitlines()
        lines = [l for l in lines if 'Traceback' not in l] + tb[:40]
    elif not ok:
        lines += text.splitlines()[-15:]
    return ok, ['[%s] %s' % (label, l) for l in lines]


def main():
    a = sys.argv[1:]
    rig = 'Models/v2body.blend'
    if '--rig' in a:
        k = a.index('--rig')
        rig = a[k + 1]
        del a[k:k + 2]
    paint = '--no-paint' not in a
    blend = '--blend' in a
    a = [x for x in a if x not in ('--no-paint', '--blend')]
    if not a:
        sys.exit(__doc__)
    out = os.path.abspath(a[0])
    rig = os.path.abspath(os.path.join(ROOT, rig)) if not os.path.isabs(rig) else rig
    garments = json.load(open(os.path.join(LIB, 'garments.json')))
    names = a[1:] or [n for n in garments if not garments[n].get('top_only')]
    missing = [n for n in names if n not in garments]
    if missing:
        sys.exit('build.py: no garment %s in %s' % (', '.join(missing), os.path.join(LIB, 'garments.json')))
    specs = {n: resolved(garments, n) for n in names}
    plain = [n for n in names if 'skirt' not in specs[n] and specs[n].get('loops')]
    coats = [n for n in names if 'skirt' in specs[n] and 'master' not in specs[n]['skirt']]
    masters = [n for n in names if 'skirt' in specs[n] and 'master' in specs[n]['skirt']]
    frilled = [n for n in names if specs[n].get('frills_on')]
    other = [n for n in names if n not in plain + coats + masters + frilled]
    os.makedirs(out, exist_ok=True)
    work = os.path.join(out, 'bases')
    os.makedirs(work, exist_ok=True)
    result, log = {}, []
    for n in other:
        result[n] = False
        log.append('[%s] neither loops nor a skirt: nothing to build' % n)

    cut = os.path.join(HERE, 'loop_cut.py')
    jobs = []
    if plain:
        jobs.append(([BLENDER, '-b', rig, '--python', cut, '--', out] + plain
                     + (['--blend', os.path.join(out, 'garments.blend')] if blend else []), 'cut', plain))
    tops = [n for n in masters if specs[n].get('loops')]
    if tops:
        jobs.append(([BLENDER, '-b', rig, '--python', cut, '--', work, '--tops'] + tops, 'tops', []))
    for n in coats:
        jobs.append(([BLENDER, '-b', rig, '--python', os.path.join(ROOT, 'anim_scripts', 'make_duster.py'), '--',
                      os.path.join(out, n + '.glb'), '--spec', n], n, [n]))
    with ThreadPoolExecutor(JOBS) as pool:
        done = list(pool.map(lambda j: (j, run(j[0], j[1])), jobs))
    tops_ok = True
    for (cmd, label, made), (ok, lines) in done:
        log += lines
        for n in made:
            result[n] = ok and os.path.exists(os.path.join(out, n + '.glb'))
        if label == 'tops':
            tops_ok = ok

    # "frills_on": a garment made from another by make_formal_shirt.py (the formal shirt's jabot and cuff frills on the
    # collared shirt), after that one is cut: from this run's, or one already in the out folder.
    fjobs = []
    for n in frilled:
        base = os.path.join(out, specs[n]['frills_on'] + '.glb')
        if not os.path.exists(base):
            result[n] = False
            log.append('[%s] no %s to put the frills on' % (n, base))
            continue
        env = dict(os.environ, FORMAL_SHIRT_SOURCE=base)
        fjobs.append(([BLENDER, '-b', rig, '--python', os.path.join(ROOT, 'anim_scripts', 'make_formal_shirt.py'), '--',
                       os.path.join(out, n + '.glb')], n, [n], env))
    with ThreadPoolExecutor(JOBS) as pool:
        done = list(pool.map(lambda j: (j, run(j[0], j[1], j[3])), fjobs))
    for (cmd, label, made, _), (ok, lines) in done:
        log += lines
        for n in made:
            result[n] = ok and os.path.exists(os.path.join(out, n + '.glb'))

    rw = os.path.join(ROOT, 'anim_scripts', 'reweight_skirt.py')
    mjobs = []
    for n in masters:
        sk = specs[n]['skirt']
        m = sk['master']
        master = m if m.endswith('.glb') else os.path.join(ROOT, 'Models', 'bases', 'skirts', m + '.glb')
        if not os.path.exists(master):
            result[n] = False
            log.append('[%s] no skirt master %s' % (n, master))
            continue
        ref = ['--loops', sk.get('reference', 'DressTop')]
        defs = ['--defs', specs[n]['defs']] if specs[n].get('defs') else []
        if specs[n].get('loops'):
            top = os.path.join(work, n + '.top.glb')
            if not (tops_ok and os.path.exists(top)):
                result[n] = False
                log.append('[%s] its top was not cut' % n)
                continue
            cmd = [BLENDER, '-b', rig, '--python', rw, '--', master, os.path.join(work, n + '.skirt.glb'),
                   '--name', n + 'Skirt', '--dress', os.path.join(out, n + '.glb'), '--dress-name', n,
                   '--dress-top', top] + ref + defs
        else:
            cmd = [BLENDER, '-b', rig, '--python', rw, '--', master, os.path.join(out, n + '.glb'), '--name', n] + ref + defs
        mjobs.append((cmd, n, [n]))
    with ThreadPoolExecutor(JOBS) as pool:
        done = list(pool.map(lambda j: (j, run(j[0], j[1])), mjobs))
    for (cmd, label, made), (ok, lines) in done:
        log += lines
        for n in made:
            result[n] = ok and os.path.exists(os.path.join(out, n + '.glb'))
    # Painted by kind (paint_cloth.py --kind; by name it knows only its own garments): a dress with a top, else a
    # skirt, or the block's "paint" (a paint_cloth.py kind, or false for none).
    by_kind = {}
    for n in masters:
        kind = specs[n]['skirt'].get('paint', 'dress' if specs[n].get('loops') else 'skirt')
        if result.get(n) and kind:
            by_kind.setdefault(kind, []).append(os.path.join(out, n + '.glb'))
    for kind, files in sorted(by_kind.items()) if paint else ():
        ok, lines = run([BLENDER, '-b', rig, '--python', os.path.join(ROOT, 'anim_scripts', 'paint_cloth.py'), '--']
                        + files + ['--keep', '', '--kind', kind], 'paint ' + kind)
        log += lines
    for l in log:
        print(l)
    warned = [l for l in log if l.split('] ', 1)[-1].strip().startswith(WARN)]
    print()
    if warned:
        print('WARNINGS (%d): look at these before trusting the garments:' % len(warned))
        for l in warned:
            print('  ' + l)
        print()
    for n in names:
        print('%-22s %s' % (n, ('made ' + os.path.join(out, n + '.glb')) if result.get(n) else 'FAILED'))
    if not all(result.get(n) for n in names):
        sys.exit(1)


if __name__ == '__main__':
    main()

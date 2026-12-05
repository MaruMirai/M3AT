"""Builds garments and draws them, so they can be judged by eye (an agent reads the pictures): at rest from four ways
with their triangles drawn, and posed (in the outfit given, skin that the garment covers at rest drawn red where it
shows), with qa.py's numbers for each.

    python3 anim_scripts/loop_garments/try.py <garment ...> [--out folder] [--with A,B] [--poses p,p,...]
        [--views v,v,...] [--size px] [--against folder] [--no-qa] [--key Name] [--rig .blend]
    (or: anim_scripts/loop_garments/lg.sh try ...)

--out: where (default Models/unused/loop_try/<garments>); the garments are built there (build.py), then
  rest.png   each garment a row: front, back, left side, front-left from above, its triangles' edges drawn
  posed.png  each garment a row: per pose, from the front and the back, worn over the --with garments (built too)
  qa.txt     qa.py's lines: mesh checks, how far off the skin, weights, and skin showing through ("through": area in
             rig units squared, the worst poses; under about 0.3 is little) and holes, per garment
--with: garments worn under it in posed.png (default none; Pants,BasicShirt for a coat or a vest).
--poses: pose names, or their starts (qa_dump.py's: rest, bend:stride, bend:sit 90, bend:kneel, bend:crouch,
  bend:legs apart, bend:arms out, bend:arms up, bend:arms forward, bend:elbows 120, bend:waist forward 60, bend:waist
  back 30, bend:waist side 35, bend:waist twist 45, walk@1, run6@14, sit@0, work_crouch@10, crawl@8, melee_slash@14,
  lie@24, hunker@0, ...). Default: a stride, sitting, arms up, elbows bent, crouching and running.
--against: a folder of garments built on the same body (default Models/unused/v2_loop_garments_2026-12-04, the newest full build)
  to put beside them in rest.png and qa.txt, to see what a change did.
--key: draw posed.png in a body shape (Fat, Hulk, Thin, Female, Male).
--posed-views: the views of posed.png (default front,back; also left (the figure's left side), right, fl, br...).
--views, --size: rest.png's views (default front,back,left,fl) and the pictures' height in pixels (320).
--set Garment.key[.key]=<JSON>: try a change without editing the library: the garments.json entry changed in a copy of
  the library in the out folder (--set Duster.skirt.thigh=[1,0.8] --set Duster.layer='"Middle"'); several allowed.
  (Loops are changed with lg.sh loop ... --dry, or in a LOOP_LIB copy.)
worst.png: the three poses where the garments show the most skin (qa.txt's), from the front, back and both sides.
--room <rig units>: more of the body round the garment in every picture (4 shows the knee under shorts); --room whole:
  the whole figure.
build.txt: the build's own lines (each hem's numbers: off the line, zigzag, where it landed).
--no-paint: leave the masters' dresses and skirts unpainted (their UV checks then read as broken).
Prints the build's summary and where the pictures are. LOOP_LIB and LOOP_* pass through to the build."""
import json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BLENDER = os.environ.get('BLENDER', '/home/t/Programs/blender-5.2.3-linux-x64/blender')
POSES = os.path.join(ROOT, 'Models', 'unused', 'night_weights_data', 'poses.npz')
DEFAULT_POSES = 'bend:stride,bend:sit 90,bend:arms up,bend:elbows 120,bend:crouch,run6@14'
DEFAULT_AGAINST = os.path.join(ROOT, 'Models', 'unused', 'v2_loop_garments_2026-12-04')   # the newest full build on today's body


def option(a, name, default=None):
    if name in a:
        k = a.index(name)
        v = a[k + 1]
        del a[k:k + 2]
        return v
    return default


def main():
    a = sys.argv[1:]
    rig = option(a, '--rig', 'Models/v2body.blend')
    rig = rig if os.path.isabs(rig) else os.path.join(ROOT, rig)
    out = option(a, '--out')
    under = [x for x in option(a, '--with', '').split(',') if x]
    poses = option(a, '--poses', DEFAULT_POSES)
    views = option(a, '--views', 'front,back,left,fl')
    size = option(a, '--size', '320')
    against = option(a, '--against', DEFAULT_AGAINST)
    against = against if not against or os.path.isabs(against) else os.path.join(ROOT, against)
    key = option(a, '--key')
    posed_views = option(a, '--posed-views', 'front,back')
    room = option(a, '--room')   # rig units round the garment in every picture, or "whole" for the whole figure
    sets_ = []
    while '--set' in a:
        sets_.append(option(a, '--set'))
    paint = '--no-paint' not in a
    qa = '--no-qa' not in a
    names = [x for x in a if not x.startswith('--')]
    if not names:
        sys.exit(__doc__)
    out = os.path.abspath(out or os.path.join(ROOT, 'Models', 'unused', 'loop_try', '_'.join(names)[:80]))
    os.makedirs(out, exist_ok=True)
    t0 = time.time()

    env = dict(os.environ)
    if sets_:
        # A copy of the library with the changes, in the out folder.
        lib = os.path.abspath(os.environ.get('LOOP_LIB') or HERE)
        mine = os.path.join(out, 'lib')
        os.makedirs(mine, exist_ok=True)
        shutil.copy2(os.path.join(lib, 'loops.json'), mine)
        g = json.load(open(os.path.join(lib, 'garments.json')))
        for x in sets_:
            path, value = x.split('=', 1)
            keys = path.split('.')
            if keys[0] not in g:
                sys.exit('TRY: --set %s: no garment %s' % (x, keys[0]))
            at = g[keys[0]]
            for k in keys[1:-1]:
                at = at.setdefault(k, {})
            at[keys[-1]] = json.loads(value)
            print('SET %s = %s' % (path, value))
        with open(os.path.join(mine, 'garments.json'), 'w') as f:
            f.write('{\n' + ',\n'.join(' %s: %s' % (json.dumps(k), json.dumps(v)) for k, v in g.items()) + '\n}\n')
        env['LOOP_LIB'] = mine

    # Build (the garments, and those worn under them unless built already).
    todo = names + [u for u in under if u not in names]
    b = subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), out] + todo + ['--rig', rig]
                       + ([] if paint else ['--no-paint']), capture_output=True, text=True, env=env)
    print(b.stdout.rstrip())
    open(os.path.join(out, 'build.txt'), 'w').write(b.stdout)
    if b.returncode != 0:
        print(b.stderr.rstrip()[-3000:])
        print('TRY: the build failed; nothing drawn')
        sys.exit(1)

    # The body, dumped once per body file (and again when it changes).
    npz = os.path.join(ROOT, 'Models', 'unused', 'loop_try',
                       'body_%s_%d.npz' % (os.path.basename(rig).replace('.blend', ''), int(os.path.getmtime(rig))))
    if not os.path.exists(npz):
        os.makedirs(os.path.dirname(npz), exist_ok=True)
        d = subprocess.run([BLENDER, '-b', rig, '--python', os.path.join(HERE, 'qa_dump.py'), '--', npz, POSES],
                           capture_output=True, text=True)
        if not os.path.exists(npz):
            print(d.stdout[-2000:] + d.stderr[-2000:])
            sys.exit('TRY: could not dump the body')

    py = [sys.executable, '-u']
    sets = ['try=%s:%s' % (npz, out)]
    have_against = against and os.path.isdir(against) and os.path.abspath(against) != out and any(
        os.path.exists(os.path.join(against, n + '.glb')) for n in names)
    if have_against:
        sets = ['before=%s:%s' % (npz, against)] + sets
    rest = os.path.join(out, 'rest.png')
    sheet_env = dict(os.environ)
    if room and room != 'whole':
        sheet_env['QA_ROOM'] = room
    elif room == 'whole':
        sheet_env['QA_ROOM'] = '12'
    r = subprocess.run(py + [os.path.join(HERE, 'qa_sheet.py'), rest, views, size, ','.join(names)] + sets,
                       capture_output=True, text=True, cwd=HERE, env=sheet_env)
    if r.returncode != 0:
        print(r.stderr[-2000:])
    posed = os.path.join(out, 'posed.png')
    worst_png = os.path.join(out, 'worst.png')
    rows = ['%s=%s:%s' % (n, out, '+'.join([u for u in under if u != n] + [n])) for n in names]

    def draw_poses(path, which, views):
        r = subprocess.run(py + [os.path.join(HERE, 'qa_poses.py'), path, npz, which, str(int(int(size) * 0.8))] + rows
                           + ['--views', views] + (['--key', key] if key else [])
                           + (['--whole'] if room == 'whole' else ['--room', room] if room else []),
                           capture_output=True, text=True, cwd=HERE)
        if r.returncode != 0:
            print(r.stderr[-2000:])
    draw_poses(posed, poses, posed_views)
    lines = []
    if qa:
        for label, folder in ([('before', against)] if have_against else []) + [('try', out)]:
            todo = [n for n in names if os.path.exists(os.path.join(folder, n + '.glb'))]
            if not todo:
                continue
            q = subprocess.run(py + [os.path.join(HERE, 'qa.py'), npz, folder, os.path.join(out, 'qa_%s.json' % label)]
                               + todo, capture_output=True, text=True, cwd=HERE)
            lines.append('== %s (%s)' % (label, folder))
            lines += [l for l in q.stdout.splitlines() if l.strip()]
            if q.returncode != 0:
                lines.append(q.stderr[-1500:])
        open(os.path.join(out, 'qa.txt'), 'w').write('\n'.join(lines) + '\n')
        print('\n'.join(lines))
        # The poses that showed the most skin, drawn from four sides.
        try:
            res = json.load(open(os.path.join(out, 'qa_try.json')))
            worst = {}
            for n in names:
                for p, t in res.get(n, {}).get('through', {}).items():
                    worst[p] = max(worst.get(p, 0.0), t.get('body', [0.0])[0])
            pick = [p.split(',')[0] for p, _ in sorted(worst.items(), key=lambda kv: -kv[1])][:3]   # (by its start: a name may hold a comma)
            if pick:
                draw_poses(worst_png, ','.join(pick), 'front,back,left,right')
        except (OSError, ValueError) as e:
            print('TRY: no worst poses drawn (%s)' % e)
    print()
    print('TRY %s in %.0f s:' % (', '.join(names), time.time() - t0))
    for p in (rest, posed) + ((worst_png, os.path.join(out, 'qa.txt')) if qa else ()):
        print('  %s%s' % (p, '' if os.path.exists(p) else '  (MISSING)'))
    if have_against:
        print('  (rest.png and qa.txt: "before" is %s, "try" the new build)' % against)


if __name__ == '__main__':
    main()

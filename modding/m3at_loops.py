"""M3AT loop tool: cut garments out of M3AT's body along loops (its hems), the way M3AT's own clothes are made. It comes
with M3AT, in its mod folder's Tools/ (and is in M3AT's repository, https://github.com/MaruMirai/M3AT, modding/): it runs
M3AT's own loop scripts (anim_scripts/ beside it) on M3AT's own library, on the body of the M3AT you give it. See
Docs/Loops.md in M3AT's mod folder.

    blender -b --python "<M3AT mod folder>/Tools/modding/m3at_loops.py" -- --lib <your folder> <command> ...

Blender 4.2 or newer, run from a command line (Windows: "C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe").
--m3at is the M3AT to make garments for, so they are made on the body players have: by default the M3AT the tool came
in (or, run from the repository, the repository's own copy). --lib is your library: a folder of your own for your loops.json and
garments.json (made when first needed), read on top of M3AT's own (anim_scripts/loop_garments/), so your loops and
garments add to M3AT's or replace them by name, and "like" can name one of M3AT's garments. M3AT's own are never written.

Commands:
  loop <command> ...                 loops: list, show, rings, place, move, set, path, even, level, smooth, add, remove,
                                     copy, rename, delete ("loop help" lists them; --dry shows the result, writes nothing)
  build <M3ATgarments folder> [garment ...]
                                     cuts the garments (every one of your library's, if none is named) and writes each as
                                     garment_<Name>.txt there, ready for the game
  try <garment ...> [--with A,B] [--out folder]
                                     cuts them and draws them at rest and posed (pictures in --out, by default
                                     <lib>/try/<garments>); red is skin they cover at rest showing through
  learn <garment file> name=which [name=which ...]
                                     loops learnt from a garment's hems (a garment_<Name>.txt made on M3AT's body, or a
                                     .glb this tool cut, in <lib>/work/built): which is top, bottom, side, side_high,
                                     side_low or a number
  edit [garment] [--out <M3ATgarments folder>]
                                     opens the loop editor in a Blender window of its own: your loops on the body, moved
                                     and placed by hand with the hem and the garment cut live, saved into your library;
                                     Try and Build from its panel (the garment kit's "Open loop editor" runs this)

Distances are in the rig's units, as M3AT's own loops and garments give them: a map cell is about 23.7 of them, the
figure about 29.5 tall (the "body" line of loop show says it exactly).

The body is built from the M3AT's skin.txt, rig.txt and body_uv.txt and kept in <lib>/work/ (made again when it changes)."""
import bpy, os, sys, json, math, shutil, subprocess, importlib.util, time
from concurrent.futures import ThreadPoolExecutor
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)   # M3AT's repository, or the mod's Tools/ (laid out as it): the scripts are run from its root
SCRIPTS = os.path.join(ROOT, 'anim_scripts')
LOOPS = os.path.join(SCRIPTS, 'loop_garments')
OWN_LIB = LOOPS   # M3AT's own loops.json and garments.json
SKIRTS = os.path.join(ROOT, 'Models', 'bases', 'skirts')
# The M3AT to make garments for, unless --m3at names another: the mod this copy came in (Tools/ is in its folder), or
# in the repository, its own copy.
MOD = (os.path.dirname(ROOT) if os.path.isfile(os.path.join(os.path.dirname(ROOT), 'About', 'About.xml'))
       else os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons"))
BLENDER = bpy.app.binary_path
BODY_VERSION = 2   # raised when build_body changes, so a body kept in <lib>/work is built again
TOOL_KEYS = {'layer', 'offset', 'loops', 'seeds', 'lift', 'rings', 'meet', 'like', 'defs', 'top_only', 'skirt',
             'frills_on', 'for', 'texture', 'groups', 'tint', 'hide_hair', 'hide_face', 'genes', 'colour_from',
             'colour', 'only_on', 'hard'}
TRY_POSES = [('walk', 6), ('run3', 6), ('work_bench_sit', 30), ('work_crouch', 16), ('dress_head', 20),
             ('melee_2h', 30), ('wave', 9), ('cower', 18)]
KEEP = ('LOOPCUT', '  loop', '    hem vs', 'LEAK', 'EASED', 'PATH', 'RINGS', 'SEEDS', 'UNPLANNED', 'UNKNOWN', 'SPEC',
        'SKIRT', 'DRESS', 'REFERENCE', 'Error', 'rror:', 'Traceback', 'make_duster.py:', 'reweight_skirt.py:')
WARN = ('LEAK', 'PATH', 'RINGS', 'SEEDS', 'UNPLANNED', 'UNKNOWN')


def say(*a):
    print('m3at_loops:', *a, flush=True)


def fail(text):
    say(text)
    sys.exit(1)


def load_kit():
    spec = importlib.util.spec_from_file_location('m3at_garment_kit', os.path.join(HERE, 'm3at_garment_kit.py'))
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    try:
        kit.register()
    except ValueError:
        pass   # (registered already in this session)
    return kit


def chibi_of(m3at):
    for c in (m3at, os.path.join(m3at, 'Models', 'chibi')):
        if os.path.isfile(os.path.join(c, 'skin.txt')) and os.path.isfile(os.path.join(c, 'rig.txt')):
            return c
    fail('no skin.txt and rig.txt in %s: give --m3at the M3AT folder (this M3AT is older than the V2 body?)' % m3at)


# ------------------------------------------------------------------------------------------------------- the body

def build_body(kit, chibi, path):
    """A stand-in for M3AT's rig file, made from its shipped files: Body and Head (skin.txt, with body_uv.txt's places)
    on metarig (rig.txt: its bones, constraints and drivers), in the rig's units, as the cutting scripts expect."""
    skin = kit.read_piece(os.path.join(chibi, 'skin.txt'))
    rig_data = kit.read_rig(chibi)
    s = rig_data['scale']
    stamp = kit.stamp(os.path.join(chibi, 'skin.txt'))
    uvs = []
    uv_path = os.path.join(chibi, 'body_uv.txt')
    if not os.path.isfile(uv_path):
        fail('no body_uv.txt beside %s\'s skin.txt: this M3AT is older than the loop tool (update it, or use --m3at on a newer one)' % chibi)
    with open(uv_path) as f:
        for line in f:
            p = line.split()
            if p and p[0] == 'body' and p[1] != stamp:
                fail('body_uv.txt was made for another body than this skin.txt: this M3AT\'s files don\'t match')
            if p and p[0] == 'uvt':
                uvs.append([float(x) for x in p[1:7]])
    if len(uvs) != len(skin['f']):
        fail('body_uv.txt has %d triangles, skin.txt %d' % (len(uvs), len(skin['f'])))
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    rig = kit.build_rig(bpy.context, 'metarig', rig_data, None, 1.0)
    pos = [kit.to_blender(*v) / s for v in skin['v']]
    # Body and head: skin.txt has the body's vertices then the head's (one shell each); the head is the one reaching
    # highest.
    n = len(pos)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b, c in skin['f']:
        parent[find(a)] = find(b)
        parent[find(b)] = find(c)
    top = max(range(n), key=lambda i: pos[i].z)
    head = {i for i in range(n) if find(i) == find(top)}
    split = min(head)
    if head != set(range(split, n)):
        fail('skin.txt\'s head is not its last shell: this tool doesn\'t know this body')
    deform = {b['deform']: b['name'] for b in rig_data['bones'] if b['deform'] >= 0}
    for name, lo, hi in (('Body', 0, split), ('Head', split, n)):
        tris = [(k, t) for k, t in enumerate(skin['f']) if lo <= t[0] < hi]
        me = bpy.data.meshes.new(name)
        me.from_pydata([pos[i] for i in range(lo, hi)], [], [(a - lo, c - lo, b - lo) for _, (a, b, c) in tris])
        uv = me.uv_layers.new(name='UVMap')
        for poly, (k, _) in zip(me.polygons, tris):
            ua, va, ub, vb, uc, vc = uvs[k]
            for li, (u, v) in zip(poly.loop_indices, ((ua, va), (uc, vc), (ub, vb))):
                uv.data[li].uv = (u, v)
        for p in me.polygons:
            p.use_smooth = True
        # The body's seams (its texture's islands' edges, which make_duster.py cuts a coat's own places along): an edge
        # whose two faces give its ends different places, or with one face.
        corner = {}
        for poly in me.polygons:
            for li in poly.loop_indices:
                corner.setdefault((poly.index, me.loops[li].vertex_index), tuple(round(c, 5) for c in uv.data[li].uv))
        faces_of = {}
        for poly in me.polygons:
            for ek in poly.edge_keys:
                faces_of.setdefault(ek, []).append(poly.index)
        for e in me.edges:
            fs = faces_of.get(tuple(sorted(e.vertices)), [])
            e.use_seam = len(fs) != 2 or any(corner[(fs[0], v)] != corner[(fs[1], v)] for v in e.vertices)
        o = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(o)
        groups = {}
        for i in range(lo, hi):
            for b, w in skin['w'][i]:
                g = groups.get(b) or o.vertex_groups.new(name=deform[b])
                groups[b] = g
                g.add([i - lo], w, 'REPLACE')
        o.shape_key_add(name='Basis', from_mix=False)
        for key, moves in skin['keys'].items():
            kb = o.shape_key_add(name=key, from_mix=False)
            kb.value = 0.0   # (Blender adds a key at full strength)
            for i, d in moves.items():
                if lo <= i < hi:
                    kb.data[i - lo].co = kit.to_blender(*(skin['v'][i][c] + d[c] for c in range(3))) / s
        o.parent = rig
        o.modifiers.new('Armature', 'ARMATURE').object = rig
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    say('body built from %s: %d vertices, %d bones (%d drivers) -> %s' % (chibi, n, len(rig_data['bones']), len(rig_data['drivers']), path))


def body_blend(kit, chibi, work):
    path = os.path.join(work, 'body_%s_v%d.blend' % (kit.stamp(os.path.join(chibi, 'skin.txt')), BODY_VERSION))
    if not os.path.isfile(path):
        for f in os.listdir(work) if os.path.isdir(work) else []:
            if f.startswith('body_') and f.endswith(('.blend', '.blend1')):
                os.remove(os.path.join(work, f))   # (a body before this one)
        build_body(kit, chibi, path)
    return path


# ------------------------------------------------------------------------------------------------------- the library

def read_json(path):
    if not os.path.isfile(path):
        return {}
    with open(path) as f:
        return json.load(f)


def merged_lib(lib, work):
    """M3AT's library with yours over it, in work/lib (where the scripts read and write): {file: M3AT's own}."""
    own = {}
    out = os.path.join(work, 'lib')
    os.makedirs(out, exist_ok=True)
    for f in ('loops.json', 'garments.json'):
        own[f] = read_json(os.path.join(OWN_LIB, f))
        merged = dict(own[f])
        merged.update(read_json(os.path.join(lib, f)))
        with open(os.path.join(out, f), 'w') as fh:
            json.dump(merged, fh, indent=1)
    return own


def write_back(lib, work, own):
    """What a command changed, into your library: every entry not as M3AT's own has it (new, or changed)."""
    for f in ('loops.json', 'garments.json'):
        merged = read_json(os.path.join(work, 'lib', f))
        mine_path = os.path.join(lib, f)
        mine_before = read_json(mine_path)
        mine = {k: v for k, v in merged.items() if own[f].get(k) != v}
        gone = [k for k in own[f] if k not in merged]
        if gone:
            say('%s: %s are M3AT\'s own and stay (copy one to a new name to change it)' % (f, ', '.join(gone)))
        if mine != mine_before:
            os.makedirs(lib, exist_ok=True)
            with open(mine_path, 'w') as fh:
                json.dump(mine, fh, indent=1)
            say('%s written: %d of your own' % (mine_path, len(mine)))


def resolved(garments, name, seen=()):
    spec = garments[name]
    base = spec.get('like')
    if not base:
        return dict(spec)
    if base in seen or base not in garments:
        fail('%s: "like" names %s, which is %s' % (name, base, 'a loop' if base in seen else 'not there'))
    out = {k: v for k, v in resolved(garments, base, seen + (name,)).items() if k not in ('for', 'top_only')}
    out.update({k: v for k, v in spec.items() if k != 'like'})
    return out


# ------------------------------------------------------------------------------------------------------- running

def run_blender(blend, script, args, work, env_extra=None, label='', stream=False):
    env = dict(os.environ, LOOP_LIB=os.path.join(work, 'lib'), LOOP_BACKUPS=os.path.join(work, 'backups'))
    env.update(env_extra or {})
    cmd = [BLENDER, '-b'] + ([blend] if blend else []) + ['--python', script, '--'] + args
    if stream:
        p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
        for line in (p.stdout + p.stderr).splitlines():
            if not line.startswith(('Blender ', 'Read blend', 'Blender quit')) and 'add-on' not in line and line.strip():
                print(line)
        return p.returncode == 0
    p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    text = p.stdout + p.stderr
    ok = p.returncode == 0 and 'Traceback' not in text
    lines = [l for l in text.splitlines() if l.startswith(KEEP) or l.strip().startswith(('loop ', 'hem vs', 'thin triangle') + WARN)]
    if 'Traceback' in text:
        lines = [l for l in lines if 'Traceback' not in l] + text[text.index('Traceback'):].splitlines()[:40]
    elif not ok:
        lines += text.splitlines()[-15:]
    return ok, ['[%s] %s' % (label, l) for l in lines]


def cut(names, garments, blend, work, out):
    """Each garment cut on the body as a .glb in out: loop-cut, coats and skirts hung from loops, skirt masters."""
    specs = {n: resolved(garments, n) for n in names}
    plain = [n for n in names if 'skirt' not in specs[n] and specs[n].get('loops')]
    coats = [n for n in names if 'skirt' in specs[n] and 'master' not in specs[n]['skirt']]
    masters = [n for n in names if 'skirt' in specs[n] and 'master' in specs[n]['skirt']]
    result, log = {}, []
    for n in names:
        if n not in plain + coats + masters:
            result[n] = False
            log.append('[%s] %s' % (n, 'frills_on is M3AT\'s own (the formal shirt): not made here' if specs[n].get('frills_on')
                                    else 'neither loops nor a skirt: nothing to cut'))
    os.makedirs(out, exist_ok=True)
    bases = os.path.join(work, 'bases')
    os.makedirs(bases, exist_ok=True)
    jobs = []
    if plain:
        jobs.append((os.path.join(LOOPS, 'loop_cut.py'), [out] + plain, 'cut', plain))
    tops = [n for n in masters if specs[n].get('loops')]
    if tops:
        jobs.append((os.path.join(LOOPS, 'loop_cut.py'), [bases, '--tops'] + tops, 'tops', []))
    for n in coats:
        jobs.append((os.path.join(SCRIPTS, 'make_duster.py'), [os.path.join(out, n + '.glb'), '--spec', n], n, [n]))
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda j: (j, run_blender(blend, j[0], j[1], work, label=j[2])), jobs))
    tops_ok = True
    for (script, args, label, made), (ok, lines) in done:
        log += lines
        for n in made:
            result[n] = ok and os.path.exists(os.path.join(out, n + '.glb'))
        if label == 'tops':
            tops_ok = ok
    mjobs = []
    for n in masters:
        sk = specs[n]['skirt']
        m = sk['master']
        master = m if os.path.isabs(m) else os.path.join(SKIRTS, m + '.glb')
        if not master.endswith('.glb') or not os.path.exists(master):
            result[n] = False
            log.append('[%s] no skirt master %s (M3AT\'s: %s, or a .glb by its full path)' % (
                n, m, ', '.join(f[:-4] for f in sorted(os.listdir(SKIRTS)))))
            continue
        ref = ['--loops', sk.get('reference', 'DressTop')]
        if specs[n].get('loops'):
            top = os.path.join(bases, n + '.top.glb')
            if not (tops_ok and os.path.exists(top)):
                result[n] = False
                log.append('[%s] its top was not cut' % n)
                continue
            args = [master, os.path.join(bases, n + '.skirt.glb'), '--name', n + 'Skirt', '--dress', os.path.join(out, n + '.glb'),
                    '--dress-name', n, '--dress-top', top] + ref
        else:
            args = [master, os.path.join(out, n + '.glb'), '--name', n] + ref
        mjobs.append((os.path.join(SCRIPTS, 'reweight_skirt.py'), args, n, [n]))
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda j: (j, run_blender(blend, j[0], j[1], work, label=j[2])), mjobs))
    for (script, args, label, made), (ok, lines) in done:
        log += lines
        for n in made:
            result[n] = ok and os.path.exists(os.path.join(out, n + '.glb'))
    for l in log:
        print(l)
    warned = [l for l in log if l.split('] ', 1)[-1].strip().startswith(WARN)]
    if warned:
        print('\nWARNINGS (%d): look at these before trusting the garments:' % len(warned))
        for l in warned:
            print('  ' + l)
    return result, specs


# ------------------------------------------------------------------------------------------------------- commands

def cmd_loop(a, kit, chibi, lib, work):
    own = merged_lib(lib, work)
    blend = body_blend(kit, chibi, work)
    ok = run_blender(blend, os.path.join(LOOPS, 'loop_tool.py'), a, work, stream=True)
    if '--dry' not in a and (a[:1] or ['help'])[0] not in ('list', 'show', 'rings', 'help'):
        write_back(lib, work, own)
    return ok


def cmd_build(a, kit, chibi, lib, work):
    if not a:
        fail('build <your M3ATgarments folder> [garment ...]')
    out = os.path.abspath(a[0])
    merged_lib(lib, work)
    garments = read_json(os.path.join(work, 'lib', 'garments.json'))
    mine = read_json(os.path.join(lib, 'garments.json'))
    names = a[1:] or [n for n in mine if not mine[n].get('top_only')]
    if not names:
        fail('no garments in %s to build: name them, or add yours (Docs/Loops.md)' % os.path.join(lib, 'garments.json'))
    missing = [n for n in names if n not in garments]
    if missing:
        fail('no garment %s in your library or M3AT\'s' % ', '.join(missing))
    blend = body_blend(kit, chibi, work)
    glbs = os.path.join(work, 'built')
    if os.path.isdir(glbs):
        shutil.rmtree(glbs)
    result, specs = cut(names, garments, blend, work, glbs)
    made = [n for n in names if result.get(n)]
    if made:
        job = os.path.join(work, 'convert.json')
        with open(job, 'w') as f:
            json.dump({'chibi': chibi, 'out': out, 'lib': lib, 'garments': [[n, os.path.join(glbs, n + '.glb'), specs[n]] for n in made]}, f)
        ok = run_blender(None, os.path.abspath(__file__), ['--convert', job], work, stream=True)
        if not ok:
            fail('writing the garment files failed (above)')
    print()
    for n in names:
        print('%-22s %s' % (n, ('written ' + os.path.join(out, 'garment_%s.txt' % n)) if result.get(n) else 'FAILED'))
    return all(result.get(n) for n in names)


def cmd_learn(a, kit, chibi, lib, work):
    if len(a) < 2:
        fail('learn <garment_Name.txt or .glb> name=which [name=which ...]')
    own = merged_lib(lib, work)
    blend = body_blend(kit, chibi, work)
    src = os.path.abspath(a[0])
    glb = src
    if src.endswith('.txt'):
        glb = os.path.join(work, 'learn.glb')
        ok = run_blender(blend, os.path.abspath(__file__), ['--to-glb', src, glb, chibi], work, stream=True)
        if not ok or not os.path.exists(glb):
            fail('could not read %s' % src)
    ok = run_blender(blend, os.path.join(LOOPS, 'learn_loops.py'),
                     [os.path.join(work, 'lib', 'loops.json'), glb] + a[1:], work, stream=True)
    if ok:
        write_back(lib, work, own)
    return ok


def cmd_edit(a, kit, chibi, lib, work):
    """The loop editor (anim_scripts/loop_garments/loop_editor.py) in a Blender window of its own, on the body of this
    M3AT, editing the merged library in work/lib; its Save writes what changed back into yours (write_back), and its
    Try and Build run this tool. Started and left running: this command returns at once."""
    out = None
    if '--out' in a:
        k = a.index('--out')
        out = os.path.abspath(a[k + 1])
        del a[k:k + 2]
    merged_lib(lib, work)
    blend = body_blend(kit, chibi, work)
    env = dict(os.environ, LOOP_LIB=os.path.join(work, 'lib'), LOOP_BACKUPS=os.path.join(work, 'backups'),
               LOOP_EDITOR_BLEND=os.path.join(work, 'loop_editor.blend'), M3AT_LOOPS=os.path.abspath(__file__),
               M3AT_LOOPS_LIB=lib, M3AT_LOOPS_CHIBI=chibi, M3AT_LOOPS_GARMENT=a[0] if a else '',
               M3AT_LOOPS_OUT=out or '')
    cmd = [BLENDER, blend, '--python', os.path.join(LOOPS, 'loop_editor.py')]
    kw = {'start_new_session': True} if os.name == 'posix' else {'creationflags': 0x00000008 | 0x00000200}   # (Windows: detached, own group)
    subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **kw)
    say('loop editor opened on %s (library %s)' % (chibi, lib))
    return True


def cmd_try(a, kit, chibi, lib, work):
    def option(name, default=None):
        if name in a:
            k = a.index(name)
            v = a[k + 1]
            del a[k:k + 2]
            return v
        return default
    under = [x for x in (option('--with', '') or '').split(',') if x]
    out = option('--out')
    names = [x for x in a if not x.startswith('--')]
    if not names:
        fail('try <garment ...> [--with A,B] [--out folder]')
    out = os.path.abspath(out or os.path.join(lib, 'try', '_'.join(names)))
    merged_lib(lib, work)
    garments = read_json(os.path.join(work, 'lib', 'garments.json'))
    missing = [n for n in names + under if n not in garments]
    if missing:
        fail('no garment %s in your library or M3AT\'s' % ', '.join(missing))
    blend = body_blend(kit, chibi, work)
    glbs = os.path.join(out, 'glb')
    result, specs = cut(under + names, garments, blend, work, glbs)
    if not all(result.get(n) for n in names):
        fail('not cut: %s' % ', '.join(n for n in names if not result.get(n)))
    job = os.path.join(out, 'try.json')
    with open(job, 'w') as f:
        json.dump({'chibi': chibi, 'out': out, 'garments': [os.path.join(glbs, n + '.glb') for n in names],
                   'under': [os.path.join(glbs, n + '.glb') for n in under if result.get(n)]}, f)
    ok = run_blender(blend, os.path.abspath(__file__), ['--render', job], work, stream=True)
    if ok:
        say('pictures in %s: rest.png (front, back, sides) and posed.png (%s)' % (out, ', '.join(c for c, _ in TRY_POSES)))
    return ok


# ------------------------------------------------------------------------------------------------------- inside Blender

def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)
    new = [o for o in bpy.data.objects if o not in before]
    mesh = next(o for o in new if o.type == 'MESH')
    world = mesh.matrix_world.copy()
    for o in new:
        if o is not mesh:
            bpy.data.objects.remove(o)
    mesh.parent = None
    mesh.matrix_world = world
    for m in list(mesh.modifiers):
        mesh.modifiers.remove(m)
    return mesh


def do_convert(job_path):
    """The cut .glbs (the rig's units) to garment_<Name>.txt files, by the garment kit's exporter on its own body."""
    kit = load_kit()
    job = read_json(job_path)
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc.m3at_kit.chibi = job['chibi']
    sc.m3at_kit.out = job['out']
    sc.m3at_kit.body = 'chibi'
    bpy.ops.m3at.import_body()
    rig = bpy.data.objects[kit.RIG]
    s = kit.read_rig(job['chibi'])['scale']
    os.makedirs(job['out'], exist_ok=True)
    for name, glb, spec in job['garments']:
        o = import_glb(glb)
        o.matrix_world = Matrix.Scale(s, 4) @ o.matrix_world   # (the rig's units to cells)
        o.name = name
        o.data.name = name
        o.modifiers.new('Armature', 'ARMATURE').object = rig
        g = o.m3at
        defs = spec.get('defs')
        g.defs = ' '.join(defs) if isinstance(defs, list) else (defs or '')
        if 'genes' in spec:
            g.kind = 'GENE'
            g.genes = ' '.join(spec['genes']) if isinstance(spec['genes'], list) else spec['genes']
            if 'colour_from' in spec:
                g.colour_from = spec['colour_from']
        layer = spec.get('layer', 'OnSkin')
        if layer in {x[0] for x in kit.LAYERS}:
            g.layer = layer
        if spec.get('groups'):
            g.stand_in = True
            g.groups = ' '.join(spec['groups']) if isinstance(spec['groups'], list) else spec['groups']
        for key in ('tint', 'hide_hair', 'hide_face'):
            if key in spec:
                setattr(g, key, str(spec[key]))
        if spec.get('only_on'):
            g.only_on = ' '.join(spec['only_on']) if isinstance(spec['only_on'], list) else spec['only_on']
        if spec.get('hard'):
            g.hard = True
        g.own_weights = True   # (the body's own weights under each vertex, as the cutter gave them)
        if 'colour' in spec:
            g.use_colour = True
            g.colour = spec['colour']
        for slot in list(o.material_slots):
            slot.material = None
        if spec.get('texture'):
            path = spec['texture'] if os.path.isabs(spec['texture']) else os.path.join(job['lib'], spec['texture'])
            if not os.path.isfile(path):
                say('%s: no image %s' % (name, path))
            else:
                mat = bpy.data.materials.new(name)
                if mat.node_tree is None:   # (Blender before 5 makes a material without nodes; 6 drops use_nodes)
                    mat.use_nodes = True
                tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
                tex.image = bpy.data.images.load(path)
                mat.node_tree.links.new(tex.outputs['Color'], mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
                o.data.materials.clear()
                o.data.materials.append(mat)
        for x in bpy.context.selected_objects:
            x.select_set(False)
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.m3at.export()
        extra = [k for k in spec if k not in TOOL_KEYS]
        if extra:
            with open(os.path.join(job['out'], 'garment_%s.txt' % kit.garment_name(o)), 'a') as f:
                for k in extra:
                    v = spec[k]
                    f.write('%s %s\n' % (k, ' '.join(str(x) for x in v) if isinstance(v, list) else v))
        bpy.data.objects.remove(o)


def do_to_glb(src, glb, chibi):
    """A garment_<Name>.txt on the body in the rig's units, as a .glb learn_loops.py reads."""
    kit = load_kit()
    s = kit.read_rig(chibi)['scale']
    piece = kit.read_piece(src)
    me = bpy.data.meshes.new('garment')
    me.from_pydata([kit.to_blender(*v) / s for v in piece['v']], [], [(a, c, b) for a, b, c in piece['f']])
    o = bpy.data.objects.new('garment', me)
    bpy.context.collection.objects.link(o)
    for x in bpy.context.selected_objects:
        x.select_set(False)
    o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=glb, use_selection=True, export_format='GLB')


def read_anim(chibi):
    bones, clips, keyed, cur = [], {}, None, None
    with open(os.path.join(chibi, 'anim.txt')) as f:
        for line in f:
            p = line.split()
            if not p or p[0] == '#':
                continue
            if p[0] == 'bone':
                bones.append((p[1], Vector([float(x) for x in p[2:5]])))
            elif p[0] == 'keyed':
                keyed = int(p[1])
            elif p[0] == 'clip':
                cur = p[1]
                clips[cur] = []
            elif p[0] == 'k' and cur is not None:
                clips[cur].append([float(x) for x in p[1:8]])
    return bones, keyed or len(bones), clips


G = Matrix(((-1, 0, 0), (0, 0, 1), (0, -1, 0)))   # game (x, y, z) = (-x, z, -y) of Blender's


def pose_frame(rig, bones, keyed, rows, frame, units):
    """The rig in a clip's frame: each keyed bone's world turn from rest (anim.txt), the root moved; the helpers follow
    by the rig's own drivers, as the game's rig.txt does."""
    names = [b for b, _ in bones[:keyed]]
    fr = rows[frame * keyed:(frame + 1) * keyed]
    R = []
    for r in fr:
        w, x, y, z = r[:4]
        q = Matrix(((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
                    (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
                    (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y))))
        R.append(G.transposed() @ q @ G)
    move = G.transposed() @ (Vector(fr[0][4:7]) - bones[0][1]) * units
    arm = rig.data
    order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
    live = 'arm_aim.L' in arm.bones
    P = {}
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    for b in order:
        n = b.name
        pb = rig.pose.bones[n]
        pk = P[b.parent.name] if b.parent else Matrix.Identity(4)
        at = pk if b.parent else Matrix.Translation(move)
        src = 'upper_arm' + n[7:] if n.startswith('arm_aim.') else n
        if src in names:
            h = b.head_local
            P[n] = Matrix.Translation(at @ h) @ R[names.index(src)].to_4x4() @ Matrix.Translation(-h)
            if live and n.startswith('upper_arm.'):
                continue
            pb.rotation_mode = 'QUATERNION'
            pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ P[n] @ b.matrix_local
        else:
            P[n] = pk
    for _ in range(3):
        bpy.context.view_layer.update()


def do_render(job_path):
    """Pictures of the garments on the body: at rest from four sides, and posed in a few clips' frames. The body's skin
    under the garments at rest is red, so red showing through a garment in a pose is skin it fails to cover."""
    import numpy as np
    job = read_json(job_path)
    out = job['out']
    sc = bpy.context.scene
    rig = bpy.data.objects['metarig']
    body = [bpy.data.objects['Body'], bpy.data.objects['Head']]
    worn = []
    for path, colour in [(p, (0.6, 0.6, 0.62, 1)) for p in job['under']] + [(p, (0.3, 0.55, 0.9, 1)) for p in job['garments']]:   # (tried: blue, as the loop editor shows a cut; worn under it: grey)
        o = import_glb(path)
        o.parent = rig
        o.matrix_parent_inverse = rig.matrix_world.inverted()
        o.modifiers.new('Armature', 'ARMATURE').object = rig
        o.color = colour
        worn.append(o)
    for o in bpy.data.objects:
        o.hide_render = not (o in body or o in worn)
    # The skin each garment covers at rest: a body vertex whose ray out along its normal meets a garment near it.
    dg = bpy.context.evaluated_depsgraph_get()
    from mathutils.bvhtree import BVHTree
    trees = []
    for o in worn:
        me = o.evaluated_get(dg).to_mesh()
        trees.append(BVHTree.FromPolygons([o.matrix_world @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons]))
    skin = bpy.data.materials.new('try_skin')
    skin.diffuse_color = (0.93, 0.78, 0.68, 1)
    red = bpy.data.materials.new('try_covered')
    red.diffuse_color = (0.9, 0.08, 0.08, 1)
    for o in body:
        me = o.data
        me.materials.clear()
        me.materials.append(skin)
        me.materials.append(red)
        covered = []
        for v in me.vertices:
            p = o.matrix_world @ v.co
            n = (o.matrix_world.to_3x3() @ v.normal).normalized()
            covered.append(any(t.ray_cast(p + n * 0.01, n, 1.5)[0] is not None for t in trees))
        for poly in me.polygons:
            poly.material_index = 1 if all(covered[i] for i in poly.vertices) else 0   # (wholly under it: a hem's edge faces are not)
        o.color = (1, 1, 1, 1)
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'MATERIAL'
    sc.display.shading.show_cavity = True
    for o in worn:
        o.data.materials.clear()
        m = bpy.data.materials.new('try_' + o.name)
        m.diffuse_color = o.color
        o.data.materials.append(m)
    sc.render.resolution_x, sc.render.resolution_y = 360, 480
    sc.render.film_transparent = False
    cam = bpy.data.objects.new('TryCam', bpy.data.cameras.new('TryCam'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = 'ORTHO'
    top = max((o.matrix_world @ v.co).z for o in body for v in o.data.vertices)
    cam.data.ortho_scale = top * 1.15
    centre = Vector((0, 0, top * 0.5))

    def shot(path, yaw, pitch=8.0):
        d = Vector((math.sin(math.radians(yaw)), -math.cos(math.radians(yaw)), math.tan(math.radians(pitch))))
        cam.location = centre + d.normalized() * top * 4
        cam.rotation_euler = (math.radians(90 - pitch), 0, math.radians(yaw))
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        return path

    def sheet(paths, cols, path):
        imgs = [bpy.data.images.load(p) for p in paths]
        w, h = imgs[0].size
        rows = (len(imgs) + cols - 1) // cols
        canvas = np.ones((rows * h, cols * w, 4), dtype=np.float32)
        for k, im in enumerate(imgs):
            px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)
            r, c = rows - 1 - k // cols, k % cols
            canvas[r * h:(r + 1) * h, c * w:(c + 1) * w] = px
        res = bpy.data.images.new('sheet', cols * w, rows * h, alpha=True)
        res.pixels = canvas.ravel()
        res.filepath_raw = path
        res.file_format = 'PNG'
        res.save()
        for p in paths:
            os.remove(p)

    tmp = os.path.join(out, 'frames')
    os.makedirs(tmp, exist_ok=True)
    rest = [shot(os.path.join(tmp, 'rest_%d.png' % k), yaw) for k, yaw in enumerate((0, 180, 90, -90))]
    sheet(rest, 4, os.path.join(out, 'rest.png'))
    bones, keyed, clips = read_anim(job['chibi'])
    units = rig.data.bones['spine'].head_local.z / bones[0][1].y
    posed = []
    for k, (clip, frame) in enumerate(TRY_POSES):
        if clip not in clips:
            continue
        pose_frame(rig, bones, keyed, clips[clip], min(frame, len(clips[clip]) // keyed - 1), units)
        for side, yaw in enumerate((0, 180)):
            posed.append(shot(os.path.join(tmp, 'pose_%d_%d.png' % (k, side)), yaw))
    sheet(posed, 4, os.path.join(out, 'posed.png'))
    shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------------- main

def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if argv[:1] == ['--convert']:
        return do_convert(argv[1])
    if argv[:1] == ['--to-glb']:
        return do_to_glb(*argv[1:4])
    if argv[:1] == ['--render']:
        return do_render(argv[1])

    def option(name, default=None):
        if name in argv:
            k = argv.index(name)
            v = argv[k + 1]
            del argv[k:k + 2]
            return v
        return default
    m3at = option('--m3at', MOD)
    lib = option('--lib')
    if not argv or argv[0] in ('help', '-h', '--help') or lib is None:
        print(__doc__)
        sys.exit(0 if argv[:1] in (['help'], ['-h'], ['--help']) else 2)
    lib = os.path.abspath(lib)
    work = os.path.join(lib, 'work')
    os.makedirs(work, exist_ok=True)
    chibi = chibi_of(os.path.abspath(m3at))
    kit = load_kit()
    commands = {'loop': cmd_loop, 'build': cmd_build, 'try': cmd_try, 'learn': cmd_learn, 'edit': cmd_edit}
    if argv[0] not in commands:
        fail('no command %s: %s' % (argv[0], ', '.join(commands)))
    started = time.time()
    ok = commands[argv[0]](argv[1:], kit, chibi, lib, work)
    say('done in %.0f s' % (time.time() - started))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':   # (Blender runs a --python script as __main__; the loop editor imports this file for write_back)
    main()

"""Loops from the command line, for agents and scripts: the loop editor's work (loop_editor.py) without the window. Every
command reads loops.json (and garments.json) afresh, and one that changes a loop writes it back (a copy of both first in
Models/unused/loop_editor_backups/), then shows the loop as the cutter lays and cuts it, and the garments using it.

    anim_scripts/loop_garments/lg.sh loop <command> ...        (runs Blender on Models/v2body.blend; RIG= another body)

Commands (a loop by name; points by number, as `show` lists them, several as 1,2,5 or a range 3-6):
  list                                  every loop: points, mirrored or round the middle, path settings, garments using it
  show <loop> [--rings] [--brief]       its points (number, bone, place, side, height), its hem and where the hem landed
                                        against the drawn line, the garments using it (cut; --brief: not cut);
                                        --rings: the body's rings near it
  rings <loop> [reach]                  the body's own rings near the loop (hems on body edges, no triangle cut) and the
                                        "slide" that reaches each (path "slide": a share of the bones' length)
  place <new loop> <bone>:<share> [--tilt deg] [--side deg] [--points n] [--from front|back|left|right] [--snap s]
        [--replace]                     a new loop: the body sliced by a plane at that share along the bone (round the
                                        trunk for a spine bone, level, tilted forward by --tilt; round the limb for a limb
                                        bone, across it, --tilt forward, --side sideways; round the trunk, --side makes
                                        an asymmetric loop, + higher on the figure's right: a sash), the slice as control points
                                        (one about every 1.4 rig units, or --points). A limb loop is mirrored to both
                                        sides. --from: which way from the bone's line the slice is started (default front)
  move <loop> <points> [--up d] [--x d] [--y d] [--z d]
                                        moves points (rig units: --up along the loop's up, world up round the trunk and
                                        toward the body along a limb; or world x, y, z), back onto the skin. Round the
                                        middle, a point's mirror moves with it (the cutter evens the two sides anyway)
  set <loop> <points|all> snap=<0..1> corner=<0|1>     a point's own snap (blended along the curve to the next
                                        point's) or corner; "snap=" removes it
  path <loop> key=value ...             the loop's "path": snap (0 the drawn line .. 1 the nearest ring), each
                                        (rig units: each hem point onto a body vertex this near), exact (1: the points are the hem),
                                        slide, off, cut,
                                        turn, reach, slip ("key=" removes one)
  even <loop> [n]                       respaced evenly along its curve (corners kept), to n points or one every 1.4
  level <loop>                          redrawn as a horizontal ring at its mean height (also: place ... --level)
  smooth <loop> [points] [--amount a] [--times t]
                                        rounds the drawn curve: each point eased toward its neighbours' middle (a 0..1,
                                        default 0.5, t times, default 2), then back onto the skin; corners stay put
  add <loop> <i>                        a point half way between i and the next
  remove <loop> <points>
  copy <loop> <new loop> | rename <loop> <new name> | delete <loop>
--dry with any command: show the result, write nothing.

Rig units: the figure is about 22 high; a map cell is about 24 of them on V2 (the `BODY` line). Blender's axes: the
figure faces -y (its front), its left (.L) is +x."""
import bpy, json, os, shutil, sys, time
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import common
import loop_cut as lc
import loop_editor as ed

ed.S.lc = lc
ed.S.rig_name = os.path.basename(bpy.data.filepath)
B = lc.body
LOOPS = lc.LOOPS
GFILE = lc.GARMENTS_FILE
CHANGED = {'loops': False, 'garments': False}


class Fail(Exception):
    pass


# ------------------------------------------------------------------------------------------------------------- helpers

def loop(name):
    if name not in LOOPS:
        near = [n for n in LOOPS if name.lower() in n.lower()]
        raise Fail('no loop %s%s' % (name, (' (did you mean %s?)' % ', '.join(near[:6])) if near else ''))
    return LOOPS[name]


def users(name):
    return [g for g in lc.GARMENTS if name in lc.GARMENTS[g].get('loops', [])]


def points_arg(text, n):
    if text == 'all':
        return list(range(n))
    out = []
    for part in text.split(','):
        if '-' in part[1:]:
            a, b = part.split('-', 1)
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    bad = [i for i in out if not 0 <= i < n]
    if bad:
        raise Fail('no point %s (the loop has 0 to %d)' % (', '.join(map(str, bad)), n - 1))
    return out


def world(cp, entry):
    """A control point where the cutter starts from: cast from its bone's axis onto the skin (no slide)."""
    return common.onto_skin_from_axis(B, cp['bone'], common.from_bone(B, cp['bone'], cp['at']))


def anchored(p, mirror, keep=None):
    """loops.json's point for a place on the body (the cutter's rule for its bone), keeping keep's other keys."""
    if mirror and p.x < 0:
        p = Vector((-p.x, p.y, p.z))
    at, no, tri, bc = B.nearest(p)
    bone = common.anchor_bone(B, tri, bc, at, trunk=not mirror)
    cp = {k: v for k, v in (keep or {}).items() if k not in ('bone', 'at')}
    cp['bone'] = bone
    cp['at'] = common.to_bone(B, bone, at)
    return cp


def up_and_centre(name, entry):
    L = lc.laid_one(name, entry)
    up, word = lc.up_of(L)
    return up, word, sum(L.S, Vector()) / len(L.S)


def side_of(p, centre, up, limb=False):
    r = p - centre
    r = r - up * r.dot(up)
    if r.length < 1e-6:
        return 'centre'
    r = r.normalized()
    names = []
    for word, way in (('front', Vector((0, -1, 0))), ('back', Vector((0, 1, 0))), ('left', Vector((1, 0, 0))),
                      ('right', Vector((-1, 0, 0))), ('over', Vector((0, 0, 1))), ('under', Vector((0, 0, -1)))):
        c = r.dot(way)
        if c > 0.38:   # within about 68 degrees of that way
            names.append((c, word))
    names.sort(reverse=True)
    words = [w for _, w in names[:2]]
    if limb:   # a mirrored loop is drawn round the left limb: toward the middle is its inner side
        words = [{'left': 'outer', 'right': 'inner'}.get(w, w) for w in words]
    return '-'.join(words) or 'side'


def report(name, entry, rings=False, cut=True):
    """The loop as the cutter has it: points, hem, landing, garments."""
    mirror = bool(entry.get('mirror'))
    info = ed.compute_info(name, entry)
    up, word, centre = up_and_centre(name, entry)
    raw = [k for k in ('off', 'cut', 'turn', 'reach') if k in entry.get('path', {})]
    print('LOOP %s: %d points, %s%s%s' % (
        name, len(entry['points']), 'mirrored (drawn on the left, +x; the right is its mirror)' if mirror else
        'round the trunk, asymmetric (not evened)' if entry.get('asymmetric') else
        'round the middle (evened to be symmetric)', (', path %s' % json.dumps(entry['path'])) if entry.get('path') else '',
        (', from %s' % entry['from']) if entry.get('from') else ''))
    if raw:
        print('  NOTE: its path sets %s itself, which override what snap gives for %s (path %s to drop them)' % (
            ', '.join(raw), 'those' if len(raw) > 1 else 'that', ' '.join(k + '=' for k in raw)))
    if not mirror and not entry.get('asymmetric'):
        print('  (the stored points; the cutter evens the curve with its mirror, so the hem is symmetric even where they are not)')
    print('  #   bone         place along bone   side            height (%s)  own' % ('z' if not mirror else 'along ' + word.split()[-1]))
    ups = []
    for i, cp in enumerate(entry['points']):
        p = world(cp, entry)
        ups.append(p.dot(up))
    base = min(ups)
    for i, cp in enumerate(entry['points']):
        p = world(cp, entry)
        own = ' '.join(x for x in ('corner' if cp.get(common.CORNER) else '',
                                   ('snap %g' % cp['snap']) if 'snap' in cp else '') if x)
        h = p.z if not mirror else ups[i] - base
        print('  %-3d %-12s %5.2f of it        %-15s %6.2f%s       %s' % (
            i, cp['bone'], cp['at'][1], side_of(p, centre, up, mirror), h, '' if not mirror else ' ', own))
    if info.error:
        print('  ERROR %s' % info.error)
    elif not info.ok:
        print('  HEM: no closed hem found near the curve (the cutter falls back to a plain cut)')
    else:
        off, most, zig, slip = info.stats
        print('  HEM: %d cut edges, %d body vertices on it; off the drawn line %.2f (most %.2f), zigzag %.3f, slip %.2f%s'
              % (info.crossings, info.on, off, most, zig, slip, ' (LEAK: it doesn\'t close round the body)' if info.leak else ''))
        if getattr(info, 'landed', None):
            print('  ' + lc.landed_text(info.landed))
    if rings:
        print_rings(name, entry)
    us = users(name)
    print('  used by: %s' % (', '.join(us) or 'no garment'))
    if cut and us:
        for g in us:
            spec = dict(lc.GARMENTS[g])
            obj, text = ed.quiet(lc.build, g, spec)
            for l in text.splitlines():
                if l.startswith(('LOOPCUT', '  LEAK', '  RINGS', '  SEEDS', '  UNPLANNED', '  PATH', '  EASED')):
                    print('  ' + l.strip())
            bpy.data.objects.remove(obj)


def print_rings(name, entry, reach=0.3):
    rings = lc.rings_near(name, entry, reach=reach)
    base = entry.get('path', {}).get('slide', 0.0)
    if not rings:
        print('  RINGS: none within a slide of %g (no hem wholly on body edges near it)' % reach)
        return
    print('  RINGS near it (hems wholly on body edges; "path <loop> slide=<it> snap=1" gives exactly that hem; its height is')
    print('  measured from the line as drawn now: after the slide, show measures from the slid line, so it reads less):')
    for d, x, n, vs in rings:
        print('    slide=%.3f: %2d vertices, %s' % (d, n, lc.landed_text(x)))
        print('                 body vertices %s' % ' '.join(map(str, vs)))


def save(dry):
    if dry:
        print('(--dry: nothing written)')
        return
    stamp = time.strftime('%Y-%m-%d_%H%M%S')
    # (LOOP_BACKUPS: another folder for them; the modders' copy of this tool keeps them beside their library)
    keep = os.path.join(os.environ.get('LOOP_BACKUPS') or os.path.join(ROOT, 'Models', 'unused', 'loop_editor_backups'), stamp + '_tool')
    os.makedirs(keep, exist_ok=True)
    shutil.copy2(common.LOOPS_JSON, keep)
    shutil.copy2(common.GARMENTS_JSON, keep)
    if CHANGED['loops']:
        with open(common.LOOPS_JSON, 'w') as f:
            json.dump(LOOPS, f, indent=1)
    if CHANGED['garments']:
        with open(common.GARMENTS_JSON, 'w') as f:
            f.write(ed.format_garments(GFILE))
    print('WROTE %s%s' % (common.LOOPS_JSON if CHANGED['loops'] else '',
                          (' ' + common.GARMENTS_JSON) if CHANGED['garments'] else ''))


def changed(name):
    CHANGED['loops'] = True
    lc.GARMENTS.clear()
    lc.GARMENTS.update({n: common.resolved(GFILE, n) for n in GFILE})


def options(a, spec):
    """--key value pairs out of a (spec: {key: type}); flags (type bool) take no value."""
    out = {}
    for k, t in spec.items():
        flag = '--' + k
        if flag in a:
            i = a.index(flag)
            if t is bool:
                out[k] = True
                del a[i]
            else:
                out[k] = t(a[i + 1])
                del a[i:i + 2]
    return out


# ------------------------------------------------------------------------------------------------------------ commands

def cmd_list(a):
    print('%d loops (%s):' % (len(LOOPS), common.LOOPS_JSON))
    for n, e in LOOPS.items():
        print('  %-20s %2d points  %-9s %-40s used by %s' % (
            n, len(e['points']), 'mirrored' if e.get('mirror') else 'middle',
            json.dumps(e['path']) if e.get('path') else '', ', '.join(users(n)) or '-'))


def cmd_show(a):
    o = options(a, {'rings': bool, 'brief': bool})
    report(a[0], loop(a[0]), rings=o.get('rings', False), cut=not o.get('brief', False))


def cmd_rings(a):
    e = loop(a[0])
    print('LOOP %s' % a[0])
    print_rings(a[0], e, float(a[1]) if len(a) > 1 else 0.3)


def cmd_place(a):
    o = options(a, {'tilt': float, 'side': float, 'points': int, 'from': str, 'snap': float, 'replace': bool, 'level': bool})
    name, at = a[0], a[1]
    if name in LOOPS and not o.get('replace'):
        raise Fail('there is a loop %s already (--replace to place it again: its path settings are kept)' % name)
    if name.endswith(('.L', '.R')):
        raise Fail('a loop\'s name can\'t end in .L or .R (a limb loop is made for both sides)')
    bone, share = at.split(':')
    if bone not in B.rig.data.bones:
        raise Fail('no bone %s' % bone)
    h, t = B.bone_line(bone)
    p = h.lerp(t, float(share))
    limb = bone.split('.')[0] in common.LIMBS
    ways = {'front': (0, -1, 0), 'back': (0, 1, 0), 'left': (1, 0, 0), 'right': (-1, 0, 0)}
    way = Vector(ways[o.get('from', 'front')])
    origin = p if limb else Vector((0.0, p.y, p.z))
    P = ed.preview_at(origin, way, 'LIMB' if limb else 'TRUNK', o.get('tilt', 0.0), o.get('side', 0.0), o.get('points', 0),
                      bool(o.get('level')))
    print('PLACE %s' % ' | '.join(P.get('text', '').split(' | ')[:3]))
    if 'info' not in P:
        raise Fail('nothing placed')
    entry = P['info'].entry
    entry['from'] = 'loop_tool'
    if P.get('asymmetric'):
        entry['asymmetric'] = True
    old = LOOPS.get(name, {})
    path = dict(old.get('path', {}))
    if 'snap' in o:
        path['snap'] = o['snap']
    if path:
        entry['path'] = path
    LOOPS[name] = entry
    changed(name)
    report(name, entry)


def cmd_move(a):
    o = options(a, {'up': float, 'x': float, 'y': float, 'z': float})
    name = a[0]
    e = loop(name)
    idx = points_arg(a[1], len(e['points']))
    mirror = bool(e.get('mirror'))
    up, _, _ = up_and_centre(name, e)
    d = up * o.get('up', 0.0) + Vector((o.get('x', 0.0), o.get('y', 0.0), o.get('z', 0.0)))
    P = [world(cp, e) for cp in e['points']]
    moves = {i: d for i in idx}
    if not mirror and not e.get('asymmetric'):   # (an asymmetric loop's points move alone)
        for i in idx:
            if abs(P[i].x) < ed.CENTRE:
                moves[i] = Vector((0.0, d.y, d.z))   # a point on the middle stays on it
                continue
            m = Vector((-P[i].x, P[i].y, P[i].z))
            j = min((k for k in range(len(P)) if k != i), key=lambda k: (P[k] - m).length)
            if (P[j] - m).length < 0.4 and j not in idx:
                moves[j] = Vector((-d.x, d.y, d.z))
    for i, dd in moves.items():
        target = P[i] + dd
        if not mirror and not e.get('asymmetric') and abs(P[i].x) < ed.CENTRE:
            target.x = 0.0
        # Cast out from the bone's line through the target, as the cutter lays points (the nearest skin to a point
        # moved down a sloping chest is only part of the way down: an agent asked for 2 and got 1.06).
        bone = common.nearest_spine(B, target) if not mirror else e['points'][i]['bone']
        q = common.onto_skin_from_axis(B, bone, target)
        e['points'][i] = anchored(q, mirror, e['points'][i])
        got = (q - P[i]).dot(up) if o.get('up') else (q - P[i]).length
        if abs(got - (o.get('up') if o.get('up') else dd.length)) > 0.25:
            print('  point %d moved %.2f (asked %.2f): the skin there is not where the move pointed' % (
                i, got, o.get('up') if o.get('up') else dd.length))
    e['from'] = 'loop_tool'
    print('MOVED points %s%s' % (', '.join(map(str, sorted(moves))), ' (with their mirrors)' if len(moves) > len(idx) else ''))
    changed(name)
    report(name, e)


def partners(e, idx):
    """idx with each point's mirror added, on a loop round the middle (the cutter works out its left half and mirrors
    it, so a setting on one side only would act on half the loop)."""
    if e.get('mirror') or e.get('asymmetric'):
        return list(idx)
    P = [world(cp, e) for cp in e['points']]
    out = set(idx)
    for i in idx:
        if abs(P[i].x) < ed.CENTRE:
            continue
        m = Vector((-P[i].x, P[i].y, P[i].z))
        j = min((k for k in range(len(P)) if k != i), key=lambda k: (P[k] - m).length)
        if (P[j] - m).length < 0.4:
            out.add(j)
    return sorted(out)


def cmd_set(a):
    name = a[0]
    e = loop(name)
    asked = points_arg(a[1], len(e['points']))
    idx = partners(e, asked)
    if len(idx) > len(asked):
        print('SET points %s (with their mirrors)' % ', '.join(map(str, idx)))
    for kv in a[2:]:
        k, v = kv.split('=', 1)
        for i in idx:
            cp = e['points'][i]
            if k == 'snap':
                if v == '':
                    cp.pop('snap', None)
                else:
                    cp['snap'] = max(0.0, min(1.0, float(v)))
            elif k == 'corner':
                if v in ('1', 'true', 'yes'):
                    cp[common.CORNER] = True
                else:
                    cp.pop(common.CORNER, None)
            else:
                raise Fail('a point takes snap= or corner=, not %s' % k)
    changed(name)
    report(name, e)


PATH_KEYS = ('snap', 'each', 'exact', 'slide', 'off', 'cut', 'turn', 'reach', 'slip')


def cmd_path(a):
    name = a[0]
    e = loop(name)
    path = dict(e.get('path', {}))
    for kv in a[1:]:
        k, v = kv.split('=', 1)
        if k not in PATH_KEYS:
            raise Fail('a path takes %s, not %s' % (', '.join(PATH_KEYS), k))
        if v == '':
            path.pop(k, None)
        else:
            path[k] = float(v)
    if path:
        e['path'] = path
    else:
        e.pop('path', None)
    changed(name)
    report(name, e)


def cmd_even(a):
    name = a[0]
    e = loop(name)
    info = ed.compute_info(name, e)
    curve = info.curves[0][0]
    m = int(a[1]) if len(a) > 1 else ed.auto_count(curve)
    corners = [p for p, c in zip(info.ctrl, info.corners) if c]
    pts, flags = ed.resample(curve, m, corners)
    mirror = bool(e.get('mirror'))
    if not mirror and lc.symmetric:
        pts, flags = ed.symmetrize(pts, flags) or (pts, flags)
    new = ed.entry_from_ring(pts, flags, mirror)
    ed.keep_point_snaps(e, new)
    for k in ('path', 'body'):
        if k in e:
            new[k] = e[k]
    new['from'] = 'loop_tool'
    LOOPS[name] = new
    changed(name)
    report(name, new)


def cmd_level(a):
    """Redrawn as a horizontal ring at its mean height, with as many points; its path is kept, its corners are not."""
    name = a[0]
    e = loop(name)
    mirror = bool(e.get('mirror'))
    try:
        pts, flags = ed.levelled(ed.compute_info(name, e), mirror, len(e['points']))
    except ed.RingError as x:
        raise Fail(str(x))
    new = ed.entry_from_ring(pts, flags, mirror)
    for k in ('path', 'body', 'asymmetric'):
        if k in e:
            new[k] = e[k]
    new['from'] = 'loop_tool'
    LOOPS[name] = new
    changed(name)
    report(name, new)


def cmd_smooth(a):
    """Rounds a loop's drawn curve: each chosen point eased toward the middle of its two neighbours (amount 0 to 1,
    times over, each pass followed by a slightly bigger step back out, Taubin's way, so the loop keeps its size), then cast back onto the skin from its bone's axis, as move does, so the loop rounds out without
    shrinking off the body. Corners stay put, and so do points not chosen; a point's own snap and corner are kept."""
    o = options(a, {'amount': float, 'times': int})
    name = a[0]
    e = loop(name)
    n = len(e['points'])
    idx = points_arg(a[1], n) if len(a) > 1 else list(range(n))
    amount = max(0.0, min(1.0, o.get('amount', 0.5)))
    mirror = bool(e.get('mirror'))
    P = [world(cp, e) for cp in e['points']]
    fixed = [bool(cp.get(common.CORNER)) for cp in e['points']]
    # Taubin's smoothing: a step toward the neighbours, then a slightly bigger one away, so the bumps go but the loop
    # keeps its size (easing alone shrank an armhole's top by 0.3 a pass, and twice made it leak).
    for _ in range(max(1, o.get('times', 2))):
        for k in (amount, -1.06 * amount):
            Q = list(P)
            for i in idx:
                if not fixed[i]:
                    Q[i] = P[i] * (1.0 - k) + (P[i - 1] + P[(i + 1) % n]) * (0.5 * k)
            P = Q
    moved = []
    for i in idx:
        if fixed[i]:
            continue
        target = P[i]
        if not mirror and not e.get('asymmetric') and abs(target.x) < ed.CENTRE:
            target.x = 0.0
        bone = common.nearest_spine(B, target) if not mirror else e['points'][i]['bone']
        e['points'][i] = anchored(common.onto_skin_from_axis(B, bone, target), mirror, e['points'][i])
        moved.append(i)
    e['from'] = 'loop_tool'
    print('SMOOTHED points %s (amount %.2f)' % (', '.join(map(str, moved)), amount))
    changed(name)
    report(name, e)


def cmd_add(a):
    name = a[0]
    e = loop(name)
    i = points_arg(a[1], len(e['points']))[0]
    n = len(e['points'])
    p = (world(e['points'][i], e) + world(e['points'][(i + 1) % n], e)) * 0.5
    e['points'].insert(i + 1, anchored(B.nearest(p)[0], bool(e.get('mirror'))))
    changed(name)
    report(name, e)


def cmd_remove(a):
    name = a[0]
    e = loop(name)
    idx = set(points_arg(a[1], len(e['points'])))
    if len(e['points']) - len(idx) < 4:
        raise Fail('a loop keeps 4 points at least')
    e['points'] = [cp for i, cp in enumerate(e['points']) if i not in idx]
    changed(name)
    report(name, e)


def cmd_copy(a):
    loop(a[0])
    if a[1] in LOOPS:
        raise Fail('there is a loop %s already' % a[1])
    LOOPS[a[1]] = json.loads(json.dumps(LOOPS[a[0]]))
    changed(a[1])
    report(a[1], LOOPS[a[1]], cut=False)


def cmd_rename(a):
    loop(a[0])
    if a[1] in LOOPS:
        raise Fail('there is a loop %s already' % a[1])
    if a[1].endswith(('.L', '.R')):
        raise Fail('a loop\'s name can\'t end in .L or .R')
    LOOPS[a[1]] = LOOPS.pop(a[0])
    for g, spec in GFILE.items():
        if a[0] in spec.get('loops', []):
            spec['loops'] = [a[1] if l == a[0] else l for l in spec['loops']]
            CHANGED['garments'] = True
    changed(a[1])
    report(a[1], LOOPS[a[1]])


def cmd_delete(a):
    loop(a[0])
    us = [g for g, s in GFILE.items() if a[0] in s.get('loops', [])]
    if us:
        raise Fail('%s is used by %s: take it out of them first' % (a[0], ', '.join(us)))
    del LOOPS[a[0]]
    changed(a[0])
    print('DELETED %s' % a[0])


COMMANDS = {n[4:]: f for n, f in globals().items() if n.startswith('cmd_')}


def main():
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    dry = '--dry' in a
    a = [x for x in a if x != '--dry']
    if not a or a[0] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    cmd, rest = a[0], a[1:]
    try:
        COMMANDS[cmd](rest)
    except Fail as e:
        print('FAILED %s' % e)
        sys.exit(1)
    except (IndexError, ValueError) as e:
        print('FAILED %s: %s. Its form:' % (cmd, e))
        lines = __doc__.splitlines()
        k = next((i for i, l in enumerate(lines) if l.strip().startswith(cmd + ' ') or l.strip() == cmd), None)
        if k is not None:
            print(lines[k])
            for l in lines[k + 1:]:
                if not l.startswith('    '):
                    break
                print(l)
        sys.exit(1)
    if CHANGED['loops'] or CHANGED['garments']:
        save(dry)


main()

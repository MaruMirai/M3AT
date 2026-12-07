"""Learns where a weapon is placed against the body from the preset poses, per weapon type, so a weapon can be placed by a
general rule instead of by its own stance (Maru, 2026-12-06: "rather than learning specific spots for each weapon, some
of which might be off, learn the general idea of where things are placed, so the bad ones average out").

Run after preview.py in a headless Blender:

    blender -b Models/v2body.blend --python anim_scripts/preview.py --python anim_scripts/grip_detect/learn_places.py [-- --dump presets.json]

For every drafted stance and every aim (at three heights) the preview poses with Auto spots off (the presets as they
are, both hands reaching), it measures the held 3D model's features against the holding shoulder: the butt and muzzle
(the middles of the model's rear and front ends), its centre (the middle of its box) and the holding spot. Then for each
stage ('drafted', 'aim') and weapon type (walk.weapon_type):
- the anchor is the feature whose place spreads least across that type's weapons (the steadiest: the grip for a
  drafted carry, the butt for an aimed rifle, the grip for an aimed pistol...);
- its offset from the holding shoulder is the geometric median of theirs: aimed, in the weapon's own axes (x along
  the weapon toward its front, y its top, z the third), as an aim turns the weapon about the shoulder and the offset
  with it (a pistol swings round, a rifle's butt stays in the shoulder); drafted, in the figure's axes, so a preset's
  way being off doesn't move where its anchor is learnt to be;
- a drafted weapon's way and top are the median ways in the figure's axes (an aimed one's are the aim's).
Medians, not means, so a stance or two posed badly hardly moves the rule. A type with fewer than MIN_WEAPONS weapons
also gets the pooled rule of its family (FAMILY) when that spreads less.
How near the presets let the model come to the head is learnt too (preview.head_gap: its nearest point's distance
outside the posed Head mesh, leg lengths; the CLEAR_PERCENTILE-th over a stage's presets, a low one but not the lowest,
as a few presets go into the head): a weapon placed by the rule is lowered until it is that clear, as the presets of a
bulky weapon (the beam graser, the nerve spiker) were posed lower than the rule puts them.
Only ranged weapons: a melee weapon's blows start and end at its own drafted guard (motion-captured), so moving its
carry would make it jump at each swing; thrown ones (walk.AIMED None: grenades, the pila) are carried their own way.

Figure axes are the armature's (Blender's): x the figure's left, y back, z up; places in model units (export_frames'
scale), for a right-handed hold (a left-handed one is mirrored, x negated, when learning and when placing).
Writes <mod>/Models/weapon_places.txt, read by preview.py (Auto place) and to be read by the game.
"""
import bpy, sys, os, math
import numpy as np
from mathutils import Vector

g = bpy.app.driver_namespace['maru_gait_unregister'].__globals__
walk = g['walk']
p = bpy.context.window_manager.maru_gait
OUT = os.path.join(g['MOD_MODELS'], 'weapon_places.txt')
FEATURES = ('butt', 'grip', 'centre', 'muzzle')
AIM_TIMES = (0.25, 0.5, 0.75)   # (time 1.0 is 0 again: the aim clips loop)
END_SLICE = 0.08                # of the model's length taken as its rear (or front) end
MIN_WEAPONS = 3
CLEAR_PERCENTILE = 25


def placed_by_rule(kind):
    """Whether a WEAPONS entry is placed by a learnt rule: ranged and aimed (not melee, not thrown)."""
    return not walk.weapon_type(kind).startswith('melee') and walk.AIMED.get(kind, {}) is not None


def head_clear(tris, middle, f):
    """How far the model is outside the head, leg lengths (preview.head_gap; f: hold_by_spots's frame, middle the
    weapon's)."""
    T = tris.reshape(-1, 3)
    P = (np.array(middle)[None, :] + np.outer(T[:, 0], f['xu']) * f['dx'] + np.outer(T[:, 1], f['yu']) * f['dy']
         + np.outer(T[:, 2], f['zn']) * f['cell'])
    return g['head_gap'](P)


def features(tris, uv):
    """The model's features (world), from its faces in the art's square (preview.model_tris) and uv: a place on the
    art -> world."""
    T = tris.reshape(-1, 3)
    x, y = T[:, 0] + 0.5, T[:, 1] + 0.5
    lo, hi = x.min(), x.max()
    rear, front = T[x < lo + END_SLICE * (hi - lo)], T[x > hi - END_SLICE * (hi - lo)]
    return {'butt': uv(lo, 0.5 * (rear[:, 1].min() + rear[:, 1].max()) + 0.5),
            'muzzle': uv(hi, 0.5 * (front[:, 1].min() + front[:, 1].max()) + 0.5),
            'centre': uv(0.5 * (lo + hi), 0.5 * (y.min() + y.max()))}


def measure():
    """One record per preset pose: stage, type, the weapon's way and top and each feature's offset from the holding
    shoulder, in the figure's axes, model units, mirrored to a right-handed hold."""
    seen = {}
    orig = g['show_spots']
    def spy(p_, frame, middle):
        seen['frame'], seen['middle'] = dict(frame), middle.copy()
        orig(p_, frame, middle)
    g['show_spots'] = spy
    keep = (p.auto_spots, p.auto_place if hasattr(p, 'auto_place') else None, p.clip, p.time)
    p.step_clips = 'aim'
    aims = g['step_list'](p)
    p.step_clips = 'drafted'
    drafted = g['step_list'](p)
    ms = g['model_scale']()
    out = []
    try:
        for clip in aims + drafted:
            for t in (AIM_TIMES if clip.startswith('aim:') else (0.5,)):
                seen.clear()
                p.weapon, p.weapon_models, p.auto_spots, p.contact_on, p.reach_both = True, True, False, True, True
                if hasattr(p, 'auto_place'):
                    p.auto_place = False
                p.clip, p.time = clip, t
                g['repose']()
                bpy.context.view_layer.update()
                if 'frame' not in seen:
                    continue
                f, mid = seen['frame'], seen['middle']
                tris = g['model_tris'](p, f['kind'])
                if tris is None or not isinstance(f.get('main'), tuple) or not placed_by_rule(f['kind']):
                    continue
                mw, pose = walk.arm.matrix_world, walk.arm.pose.bones
                side = walk.WEAPONS[f['kind']]['hand']
                shoulder = mw @ pose['upper_arm.' + side].head
                inv = mw.to_3x3().normalized().inverted()
                def uv(u, v):
                    return mid + f['xu'] * ((u - 0.5) * f['dx']) + f['yu'] * ((v - 0.5) * f['dy'])
                feats = features(tris, uv)
                feats['grip'] = uv(*f['main'])
                m = np.array([-1.0 if side == 'L' else 1.0, 1.0, 1.0])
                rec = dict(clip=clip, t=t, kind=f['kind'], type=walk.weapon_type(f['kind']),
                           stage='aim' if clip.startswith('aim:') else 'drafted',
                           x=np.array(inv @ f['xu']).astype(float) * m, y=np.array(inv @ f['yu']).astype(float) * m,
                           clear=head_clear(tris, mid, f))
                for k, v in feats.items():
                    rec[k] = np.array(inv @ (v - shoulder)).astype(float) * ms * m
                out.append(rec)
    finally:
        g['show_spots'] = orig
        p.auto_spots, p.clip, p.time = keep[0], keep[2], keep[3]
        if keep[1] is not None:
            p.auto_place = keep[1]
    return out


def geomedian(P, rounds=60):
    """The geometric median of the rows of P (Weiszfeld): the point least far in sum from all, which a few far-off
    rows hardly move."""
    m = np.median(P, 0)
    for _ in range(rounds):
        d = np.maximum(np.linalg.norm(P - m, axis=1), 1e-6)
        m2 = (P / d[:, None]).sum(0) / (1.0 / d).sum()
        if np.linalg.norm(m2 - m) < 1e-7:
            break
        m = m2
    return m


def in_frame(rec, v):
    """v (figure axes) in the axes its stage's offsets are in: an aim's in the weapon's own (along it, toward its top,
    the third, x cross y), a drafted carry's in the figure's."""
    if rec['stage'] == 'drafted':
        return v
    x = rec['x'] / np.linalg.norm(rec['x'])
    y = rec['y'] - x * rec['y'].dot(x)
    y /= np.linalg.norm(y)
    return np.array([v.dot(x), v.dot(y), v.dot(np.cross(x, y))])


# Types pooled when one has too few weapons to learn from on its own.
FAMILY = {'heavy': 'gun', 'launcher': 'gun', 'rifle': 'gun', 'handgun': 'gun', 'melee_1h': 'melee', 'melee_2h': 'melee'}


def fit(records):
    """{(stage, type): rule} as described above."""
    groups = {}
    for r in records:
        groups.setdefault((r['stage'], r['type']), []).append(r)
        if r['type'] in FAMILY:
            groups.setdefault((r['stage'], FAMILY[r['type']]), []).append(r)
    rules = {}
    for key, rs in groups.items():
        best = None
        for feat in FEATURES:
            P = np.array([in_frame(r, r[feat]) for r in rs])
            m = geomedian(P)
            spread = float(np.median(np.linalg.norm(P - m, axis=1)))
            if best is None or spread < best[2]:
                best = (feat, m, spread)
        X = geomedian(np.array([r['x'] for r in rs]))
        X /= np.linalg.norm(X)
        Y = geomedian(np.array([r['y'] - X * r['y'].dot(X) for r in rs]))
        Y -= X * Y.dot(X)
        Y /= np.linalg.norm(Y)
        off_way = float(np.median([math.degrees(math.acos(min(1.0, abs(r['x'].dot(X)) / np.linalg.norm(r['x'])))) for r in rs]))
        rules[key] = dict(anchor=best[0], offset=best[1], spread=best[2], x=X, y=Y, way_spread=off_way,
                          n=len({r['kind'] for r in rs}), kinds=sorted({r['kind'] for r in rs}))
    # a thin type takes its family's rule if that spreads less
    for (stage, typ), r in list(rules.items()):
        fam = rules.get((stage, FAMILY.get(typ)))
        if r['n'] < MIN_WEAPONS and fam is not None and fam['spread'] < r['spread']:
            rules[(stage, typ)] = dict(fam, n=r['n'], kinds=r['kinds'], pooled=True)
    for stage in ('drafted', 'aim'):
        c = [r['clear'] for r in records if r['stage'] == stage]
        if c:
            rules[('clear', stage)] = float(np.percentile(c, CLEAR_PERCENTILE))
    return rules


def write(rules, path=OUT):
    with open(path, 'w') as f:
        f.write('# M3AT: where a weapon is placed against the body, learnt from the preset poses per weapon type by\n'
                '# anim_scripts/grip_detect/learn_places.py (medians, so a few odd presets hardly count). Written, not\n'
                '# edited by hand. Each line: stage type anchor  ox oy oz  wx wy wz  tx ty tz  spread n\n'
                '# anchor: the feature placed (butt, grip, centre, muzzle: the model\'s rear end, holding spot, box middle,\n'
                '# front end); o: its offset from the holding shoulder in model units, aimed in the weapon\'s own axes (along\n'
                '# it to its front, toward its top, the third), drafted in the figure\'s; w, t: a drafted weapon\'s way and top in the figure\'s axes\n'
                '# (Blender\'s: x its left, y back, z up; an aimed weapon takes the aim\'s). For a right-handed hold; a\n'
                '# left-handed one is mirrored (x negated). spread: the anchor\'s median distance from the rule over the\n'
                '# presets (model units); n: weapons learnt from. clear lines: how far (leg lengths) outside the posed head a\n'
                '# stage\'s presets keep the model (preview.head_gap), its %d-th percentile; a weapon placed by a rule is\n'
                '# lowered until it is as clear.\n' % CLEAR_PERCENTILE)
        for (stage, typ), r in sorted(rules.items()):
            if stage == 'clear':
                f.write('clear %s %.4f\n' % (typ, r))
                continue
            f.write('%s %s %s  %.4f %.4f %.4f  %.4f %.4f %.4f  %.4f %.4f %.4f  %.4f %d%s\n' % (
                stage, typ, r['anchor'], *r['offset'], *r['x'], *r['y'], r['spread'], r['n'],
                '   # pooled' if r.get('pooled') else ''))
    print('WROTE', path)


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if '--load' in args:
        import json
        records = [{k: (np.array(v) if isinstance(v, list) else v) for k, v in r.items()} for r in json.load(open(args[args.index('--load') + 1]))]
    else:
        records = measure()
    if '--dump' in args:
        import json
        json.dump([{k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in r.items()} for r in records],
                  open(args[args.index('--dump') + 1], 'w'))
    rules = fit(records)
    for (stage, typ), r in sorted(rules.items()):
        if stage == 'clear':
            print('CLEAR', typ, round(r, 3))
            continue
        print('RULE %-8s %-9s %-6s off %s spread %.3f  way %s (spread %.0f deg)  n %d %s' % (
            stage, typ, r['anchor'], np.round(r['offset'], 3), r['spread'], np.round(r['x'], 2), r['way_spread'], r['n'],
            '(pooled)' if r.get('pooled') else ''))
    write(rules)

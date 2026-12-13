"""Passes over every baked clip before anim.txt is written (export_frames.py), on whole clips, as no one pose can see what
they need: the frames either side. Each prints CLIP lines saying what it changed. (2026-12-04; dev_notes/clips.md, "Clip
pass".)

  1. roll(): each forearm's roll set to FOREARM_SHARE of the hand's whole roll, that roll kept continuous through the clip.
     The skin has no weight on the forearm bone (on the v2 body; the Parka and Skeleton have some), so its roll is free to
     tell the rig which way round the hand has turned: anim_scripts/forearm_twist/roll_total.py has the rig read the hand's
     roll on the turn nearest twice the forearm's, which a rig that sees one frame can't tell (+190 from -170 degrees).
     walk.arm_to gave the forearm half the hand's twist wrapped into a window round FOREARM_TWIST_MID, and a hand turning
     through the window's edge made it jump half a turn in a frame (64 clip-sides on 2026-12-04). The roll is measured as
     the rig's fore_line does (against the upper arm swung onto the forearm's line, so the elbow's bend isn't in it), put
     on the turn nearest the idle's for the clip as a whole, and wrapped only where a hand turns more than ROLL_MOST from
     the idle's (fast blows, throws and draws behind the back: 31 clip-sides). The hand and fingers keep their world turns.
  0. settle(), first: in the gym's one-shot clips (SETTLE), where one way of posing hands over to another (a foot leaving the
     floor for the bench, the arms taking the plank's hold), a bone that turned more than SETTLE_JUMP against its parent in
     one frame (a spike: SETTLE_SPIKE times the frames either side) carries on from where it was and is eased onto the new way over SETTLE_SECONDS (2026-12-13: an arm rolled
     69 degrees in a frame getting down into the plank).
  2. check(): any clip bone still turning more than POP_DEGREES against its parent in one frame, printed (POP); a check,
     changing nothing.

Frames are export_frames' clip_frames: one list per frame of each deforming bone's move from rest (world space, 4x4)."""
import math
import numpy as np
from mathutils import Matrix, Quaternion, Vector

ENABLED = True
ROLL_MOST = 300.0       # degrees from the idle's a hand's roll is kept continuous to (the rig takes up to 330)
FOREARM_SHARE = 0.5     # the forearm's share of the hand's roll: walk.FOREARM_TWIST, and roll_total.py's 2
ROLL_REPORT = 30.0      # degrees a forearm is turned by before a clip is named in the CLIP line
POP_DEGREES = 90.0
SETTLE = ('gym_bench_in', 'gym_plank_in', 'gym_plank_out', 'gym_squat_in')
SETTLE_JUMP = 500.0     # degrees a second
SETTLE_SECONDS = 0.3
SETTLE_SPIKE = 3.0       # times faster than the frames either side for a frame to count as a jump
PITCHED = ('aim_', 'fire_', 'nock_', 'hip_aim', 'hip_fire')


def quat(K):
    return K.to_3x3().normalized().to_quaternion()


def about(p, q):
    """A turn q about the point p, as a 4x4."""
    return Matrix.Translation(p) @ q.to_matrix().to_4x4() @ Matrix.Translation(-p)


def run(clips, deform, keyed, heads):
    """clips: [(name, frames, seconds)]; deform: bone names in frame order (the first `keyed` written); heads: {bone: rest
    head, world}."""
    if not ENABLED:
        print('CLIP pass off')
        return
    bi = {n: i for i, n in enumerate(deform)}
    settle(clips, deform, keyed, bi, heads)
    roll(clips, bi, heads)
    check(clips, deform, keyed, bi)


def twist(q, axis):
    """q's turn about axis (unit), degrees, signed, in (-180, 180]."""
    p = Vector((q.x, q.y, q.z)).dot(axis)
    a = math.degrees(2 * math.atan2(p, q.w))
    return (a + 180.0) % 360.0 - 180.0


def roll(clips, bi, heads):
    """Sets each forearm's roll to half the hand's whole roll, that roll kept continuous through the clip (see the top)."""
    rest_line = {s: (heads['hand.' + s] - heads['forearm.' + s]).normalized() for s in ('L', 'R')}
    def measure(ks, s):
        """The hand's and the forearm's rolls about the forearm's line, against the upper arm swung onto that line by the
        least turn (as the rig's fore_line, less its hinge roll, and as a bone's swing-twist split): so the elbow's bend
        isn't in them, only the wrist's. Also the forearm's head and line, world."""
        ua, fa, hd = bi['upper_arm.' + s], bi['forearm.' + s], bi['hand.' + s]
        p, h = ks[fa] @ heads['forearm.' + s], ks[hd] @ heads['hand.' + s]
        line = (h - p).normalized()
        qu = quat(ks[ua])
        Q = ((qu @ rest_line[s]).rotation_difference(line) @ qu).inverted()
        return twist(Q @ quat(ks[hd]), rest_line[s]), twist(Q @ quat(ks[fa]), rest_line[s]), p, line
    idle = next((f for n, f, _ in clips if n == 'idle'), None)
    neutral = {s: (float(np.median([measure(ks, s)[0] for ks in idle])) if idle else 0.0) for s in ('L', 'R')}
    turned, wrapped = [], []
    for name, frames, _ in clips:
        for s in ('L', 'R'):
            m = [measure(ks, s) for ks in frames]
            w = np.unwrap(np.radians([x[0] for x in m]))
            w = np.degrees(w)
            w += 360.0 * round((neutral[s] - w.mean()) / 360.0)   # the turn nearest the idle's, on the whole
            how = ''
            if np.abs(w - neutral[s]).max() > ROLL_MOST:
                # The hand turns further than the rig shares out: each frame's roll within half a turn of the idle's,
                # wrapping where it must (in fast blows, mostly).
                w = (w - neutral[s] + 180.0) % 360.0 - 180.0 + neutral[s]
                how = ' wrapped'
                wrapped.append(name + ' ' + s)
            worst = 0.0
            for f, ks in enumerate(frames):
                d = w[f] * FOREARM_SHARE - m[f][1]
                d = (d + 180.0) % 360.0 - 180.0
                worst = max(worst, abs(d))
                if abs(d) > 0.01:
                    ks[bi['forearm.' + s]] = about(m[f][2], Quaternion(m[f][3], math.radians(d))) @ ks[bi['forearm.' + s]]
            if worst > ROLL_REPORT:
                turned.append('%s %s %.0f%s' % (name, s, worst, how))
    print('CLIP roll: forearm set to %.2f of the hand\'s roll, kept continuous; turned more than %.0f degrees in %d '
          'clip-sides (most turned): %s' % (FOREARM_SHARE, ROLL_REPORT, len(turned), ', '.join(turned)))
    if wrapped:
        print('CLIP roll: the hand turns more than %.0f degrees from the idle\'s, so its roll still wraps, in %d clip-sides: %s'
              % (ROLL_MOST, len(wrapped), ', '.join(wrapped)))


def parents(deform, keyed, bi):
    import bpy
    par = {}   # (the nearest bone the clips pose: the rig's helpers between, which the upper arm hangs on, aren't)
    posed = set(deform[:keyed])
    for n in deform[:keyed]:
        b = bpy.data.objects['metarig'].data.bones[n].parent
        while b is not None and b.name not in posed:
            b = b.parent
        par[n] = bi[b.name] if b is not None else None
    return par


def settle(clips, deform, keyed, bi, heads):
    par = parents(deform, keyed, bi)
    for name, frames, seconds in clips:
        if name not in SETTLE:
            continue
        n, rate = len(frames), len(frames) / seconds
        span = max(2, int(round(SETTLE_SECONDS * rate)))
        local = {}
        eased = {}
        for b in deform[:keyed]:
            i, p = bi[b], par[b]
            q = [quat(ks[i]) if p is None else quat(ks[p]).inverted() @ quat(ks[i]) for ks in frames]
            # (the jumps looked for in the clip as it came: looked for in what is eased, a big one set itself off again
            # each frame and was only put off)
            raw, off, since, length = [x.copy() for x in q], None, 0, span
            step = [0.0] + [min(x, 360.0 - x) for x in (math.degrees(raw[f - 1].rotation_difference(raw[f]).angle) for f in range(1, n))]
            for f in range(1, n):
                d = step[f]
                around = max(step[f - 1], step[f + 1] if f + 1 < n else 0.0)
                # (a spike: a frame far faster than both its neighbours; a fast move that keeps on, as the plank's hands
                # reaching forward, is real, and held back it threw the hands 0.3 cells past where they land, 2026-12-13)
                if d * rate > SETTLE_JUMP and d > SETTLE_SPIKE * around and f < n - 2:
                    off = q[f - 1] @ raw[f].inverted()
                    if off.w < 0.0:
                        off = -off
                    since, length = f, min(span, n - 1 - f)   # (done by the last frame, which the loop after it starts from)
                    eased[b] = max(eased.get(b, 0.0), d)
                if off is not None:
                    t = min((f - since) / length, 1.0)
                    q[f] = Quaternion().slerp(off, 1.0 - t * t * (3.0 - 2.0 * t)) @ raw[f]
            local[b] = q
        if not eased:
            continue
        # (a bone's place is where its parent carries its joint; the root's kept)
        offs = {b: None if par[b] is None else [frames[f][par[b]].inverted() @ (frames[f][bi[b]] @ heads[b]) for f in range(n)] for b in deform[:keyed]}
        for f, ks in enumerate(frames):
            for b in sorted(deform[:keyed], key=lambda b: depth(b, par, deform)):
                i, p = bi[b], par[b]
                at = ks[i] @ heads[b] if p is None else ks[p] @ offs[b][f]
                q = local[b][f] if p is None else quat(ks[p]) @ local[b][f]
                ks[i] = Matrix.Translation(at) @ q.to_matrix().to_4x4() @ Matrix.Translation(-heads[b])
        print('CLIP settle: %s, eased over %.2f s: %s' % (name, SETTLE_SECONDS, ', '.join('%s %.0f' % (b, d) for b, d in sorted(eased.items(), key=lambda x: -x[1]))))


def depth(b, par, deform):
    k = 0
    while par[b] is not None:
        b = deform[par[b]]
        k += 1
    return k


def check(clips, deform, keyed, bi):
    par = {}
    import bpy
    for n in deform[:keyed]:
        b = bpy.data.objects['metarig'].data.bones[n].parent
        while b is not None and b.name not in bi:
            b = b.parent
        par[n] = bi[b.name] if b is not None else None
    pops = []
    for name, frames, _ in clips:
        if name.startswith(PITCHED):
            continue   # a frame per aim pitch, not a time line
        worst = (0.0, None, 0)
        for f in range(1, len(frames)):
            for n in deform[:keyed]:
                i, p = bi[n], par[n]
                a = quat(frames[f - 1][i]) if p is None else quat(frames[f - 1][p]).inverted() @ quat(frames[f - 1][i])
                b = quat(frames[f][i]) if p is None else quat(frames[f][p]).inverted() @ quat(frames[f][i])
                d = math.degrees(a.rotation_difference(b).angle)
                d = min(d, 360.0 - d)
                if d > worst[0]:
                    worst = (d, n, f)
        if worst[0] > POP_DEGREES:
            pops.append((worst[0], '%s %s %.0f at frame %d' % (name, worst[1], worst[0], worst[2])))
    pops.sort(reverse=True)
    print('CLIP POP: %d clips with a bone turning more than %.0f degrees in one frame (most first; strikes and draws are fast, '
          'so many are real): %s' % (len(pops), POP_DEGREES, ', '.join(p[1] for p in pops)))

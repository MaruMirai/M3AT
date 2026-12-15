"""Arm IK for a body style (a prototype, in Blender, for the game's runtime to follow): a style's arms are longer than
the chibi's, so the clips' bone turns carry its hands past where they meet the body (the pill to beside the ear, a hand
into the belly). Here each hand is put where the chibi's hand is, against the chest (spine.003; not the head), scaled
by the style's trunk, and the arm solved to reach it:

  - the target: the chibi's hand (its hand bone's head) in the chibi's chest bone's frame, each axis scaled by the
    style's trunk against the chibi's (TRUNK: across by the shoulder joints, up and depth by the hips-to-neck length),
    put in the style's chest frame. WEIGHT eases between the clip's own hand place (0) and that (1).
  - the elbow: bent toward the same side as the chibi's (its elbow off the shoulder-hand line, in the chest's frame).
  - the solve: two bones (upper arm, forearm) by the cosine rule, in the style's own lengths; out of reach the arm
    straightens toward the target. The upper arm is aimed by its arm_aim bone (upper_arm copies its turn), repeated
    as the shoulder helpers (driven by the arm) move the shoulder joint; then the forearm; then the hand given back the
    turn it had before (its world turn, as the clip gives it), so what it holds points the same way.

HEAD (STYLE_IK_HEAD=1): in the clips meant to bring a hand to the head (HEAD_CLIPS), a hand at the chibi's head
(within SURF_NEAR of its surface, fading out by SURF_FAR, in head heights) is placed against the head instead (the head
bone's frame, scaled by the style's head size against the chibi's), as the chibi's head is far bigger and its mouth
higher above the chest.

CONTACT (STYLE_IK_CONTACT=1): the weight by how near the chibi's hand is to its own body (trunk, legs and head; not
the arms): whole within CONTACT_NEAR cells of the surface, none past CONTACT_FAR. Only a hand that meets the body
needs placing; a free reach (a throw, a dive, a wave) is left the style's longer arm, as solving it to the chibi's
shorter reach bends its elbow and shoulder hard.

Called after the clip's turns are posed on both rigs and the view layer updated: solve_arms(chibi_rig, style_rig)."""
import os, math
from mathutils import Vector, Matrix

WEIGHT = float(os.environ.get('STYLE_IK_WEIGHT', '1'))
CHEST = 'spine.003'
HEADB = 'spine.006'
HEAD = os.environ.get('STYLE_IK_HEAD') == '1'
# The clips whose hands are meant to go to the head (the mouth, holding or covering it, dressing over it). Only these
# take the head's place: the chibi's big head hangs so near its hands that stirring a pot, playing the piano or a drum,
# chalking and reloading all bring a hand as close to it, and placed by the smaller head those hands went to the face.
# A clip's variants (eat_sit~2, a weapon's copy) count by the name's start.
HEAD_CLIPS = ('eat_sit', 'eat_stand', 'smoke', 'pill', 'hurt_head_', 'duck_', 'dress_head', 'dress_over', 'rub')   # rub: blowing into cold hands (2026-12-09 night)
SURF_NEAR, SURF_FAR = float(os.environ.get('STYLE_IK_SURF_NEAR', '0.18')), float(os.environ.get('STYLE_IK_SURF_FAR', '0.4'))   # head heights off the chibi's head

# The clips whose hands work on a thing at a fixed place (an instrument, a bench, a desk): the style's hands aimed at the
# chibi's hands' own place (armature space, the floor under the figure the origin; the chibi's hips as its clip puts them),
# not against the body, scaled by the chibi's drawn size over the style's (KeptHeight; here the rigs' object scales). StyleArms.cs's ObjectClips (2026-12-09 night). STYLE_IK_OBJECTS=0 to leave them out.
# The Rimbody gym clips too (2026-12-12): their props are placed in the clip's model space, the same for every body. Not
# the spinning dummy (FREE_CLIPS: its guard is the style's own arms; StyleArms.cs's FreeArmClips).
OBJECT_CLIPS = ('work_piano', 'work_harp', 'work_drum', 'work_bench', 'work_hammer_bench', 'work_research', 'gym_')
FREE_CLIPS = ('gym_dummy',)
OBJECTS = os.environ.get('STYLE_IK_OBJECTS', '1') == '1'

# A head clip's own outer window where wider than SURF_FAR (StyleArms.cs's HeadClipFar): rubbing cold hands holds the
# knuckles 0.27-0.33 head heights off the chibi's face, which SURF_FAR placed only part way.
CLIP_FAR = {'rub': 0.55}
# A clip's hand lifted for the style alone (StyleArms.cs's HandLifts; 2026-12-14, Maru: the Humanoid's caress at lovin,
# "upwards, globally, not on the body, to stop clipping with the head"): {clip start: {side: the style's head heights}},
# the hand's target moved that far along the figure's front (armature -y), which is the room's up as the game lays a
# pawn at lovin (walk.lovin_placed), and that hand always fitted (its weight 1).
HAND_LIFT = {'lovin_R~2': {'.L': float(os.environ.get('STYLE_LOVIN_LIFT', '0.13'))}}   # (0.13: the least that keeps it out of the partner's head, render_lovin_pair.py LOVIN_MEASURE: 0.095 leg lengths in at 0)

def touches_head(clip):
    return clip is not None and clip.startswith(HEAD_CLIPS)

def head_tree(rig, head):
    """A BVH of the chibi's head as posed now (armature space)."""
    import bpy
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get(); me = head.evaluated_get(dg).data; me.calc_loop_triangles()
    M = rig.matrix_world.inverted() @ head.matrix_world
    return BVHTree.FromPolygons([M @ v.co for v in me.vertices], [tuple(t.vertices) for t in me.loop_triangles], all_triangles=True)

CONTACT = os.environ.get('STYLE_IK_CONTACT') == '1'
CONTACT_NEAR, CONTACT_FAR = float(os.environ.get('STYLE_IK_CNEAR', '0.06')), float(os.environ.get('STYLE_IK_CFAR', '0.2'))   # cells
CELL_UNITS = 29.63 / 1.25
_heads = {}
_notarm = {}

def body_tree(rig, body, head):
    """A BVH of the chibi's body as posed now, without the arms' triangles (the head counts by the face test instead) (cells: CELL_UNITS units)."""
    import bpy
    from mathutils.bvhtree import BVHTree
    if body.name not in _notarm:
        gn = {g.index: g.name for g in body.vertex_groups}
        arm = ('upper_arm', 'forearm', 'hand', 'f_', 'thumb', 'palm', 'elbow', 'wrist', 'fore_', 'arm_', 'shoulder', 'blade')
        bad = set()
        for v in body.data.vertices:
            w = sum(g.weight for g in v.groups if any(a in gn[g.group] for a in arm))
            if w > 0.3: bad.add(v.index)
        _notarm[body.name] = bad
    bad = _notarm[body.name]
    dg = bpy.context.evaluated_depsgraph_get(); verts, tris = [], []
    for ob in (body,):
        me = ob.evaluated_get(dg).data; me.calc_loop_triangles(); M = rig.matrix_world.inverted() @ ob.matrix_world
        base = len(verts); verts += [M @ v.co for v in me.vertices]
        tris += [tuple(base + i for i in t.vertices) for t in me.loop_triangles if not (ob is body and any(i in bad for i in t.vertices))]
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def head_frame(rig, mesh):
    """The head's middle and height in its bone's own frame (once per rig, from the mesh as posed now)."""
    if rig.name in _heads: return _heads[rig.name]
    import bpy, numpy as np
    dg = bpy.context.evaluated_depsgraph_get(); me = mesh.evaluated_get(dg).data
    M = rig.matrix_world.inverted() @ mesh.matrix_world; Mh = rig.pose.bones[HEADB].matrix.inverted()
    pts = np.array([tuple(Mh @ (M @ v.co)) for v in me.vertices])
    lo, hi = pts.min(0), pts.max(0)
    _heads[rig.name] = (Vector(((lo + hi) / 2).tolist()), float(hi[1] - lo[1]), float(lo[1]))   # bone y runs up the head; lo: the chin
    return _heads[rig.name]

def trunk_scale(rc, rs):
    """Per axis of the chest bone's own frame (x across, y up the bone, z through the chest): the style's trunk over
    the chibi's, measured at rest."""
    bc, bs = rc.data.bones, rs.data.bones
    across = bs['upper_arm.L'].head_local.x / bc['upper_arm.L'].head_local.x
    up = (bs['spine.004'].head_local.z - bs['spine'].head_local.z) / (bc['spine.004'].head_local.z - bc['spine'].head_local.z)
    return Vector((across, up, up))

def _update():
    import bpy
    bpy.context.view_layer.update()

def _turn(pb, q):
    """Turns a pose bone by q (armature space) about its own head."""
    m = pb.matrix.copy()
    pb.matrix = Matrix.LocRotScale(m.translation, q.to_matrix() @ m.to_3x3(), None)

def solve_arms(rc, rs, weight=None, scale=None, clip=None, targets=None):
    # targets: {side: the wrist's place, the style's armature space}: those hands put there, whatever the rules give
    # (render_gym_style.py's Humanoid gym fits, 2026-12-12).
    w = WEIGHT if weight is None else weight
    if w <= 0: return {}
    scale = scale or trunk_scale(rc, rs)
    pc, ps = rc.pose.bones, rs.pose.bones
    Mc, Ms = pc[CHEST].matrix.copy(), ps[CHEST].matrix.copy()
    Mci, Rs = Mc.inverted(), Ms.to_3x3()
    out = {}
    plans = []
    tree = None
    htree = None
    if CONTACT:
        import bpy
        tree = body_tree(rc, bpy.data.objects['Body'], bpy.data.objects['Head'])
    for side in ('.L', '.R'):
        hl = Mci @ pc['hand' + side].head; el = Mci @ pc['forearm' + side].head; sl = Mci @ pc['upper_arm' + side].head
        shift = next((v.get(side, 0.0) for c, v in HAND_LIFT.items() if clip is not None and clip.startswith(c)), 0.0)
        target = Ms @ Vector((hl.x * scale.x, hl.y * scale.y, hl.z * scale.z))
        if shift:
            import bpy
            target = target + Vector((0.0, -shift * head_frame(rs, bpy.data.objects['Head_' + rs.name.split('_', 1)[1]])[1], 0.0))
        face = 0.0
        if HEAD and touches_head(clip):
            import bpy
            ob = bpy.data.objects
            cc, hc, chin = head_frame(rc, ob['Head']); cs, hs, _ = head_frame(rs, ob['Head_' + rs.name.split('_', 1)[1]])
            Hc_ = pc[HEADB].matrix.inverted() @ pc['hand' + side].head
            if htree is None: htree = head_tree(rc, ob['Head'])
            kn = 'hand' + side + '.001'
            kp = pc[kn].head if kn in pc else pc['hand' + side].head   # the knuckles: what meets the head and is placed (StyleArms.cs)
            surf = htree.find_nearest(kp)[3] / hc   # head heights off the chibi's head
            far = max(SURF_FAR, CLIP_FAR.get(next((c for c in CLIP_FAR if clip.startswith(c)), ''), 0.0))
            k = min(max((far - surf) / (far - SURF_NEAR), 0.0), 1.0); k = k * k * (3 - 2 * k)
            if k > 0:
                # The knuckles (hand.X.001's head) placed against the head, scaled by its size, and the wrist set back from
                # them by the style's own hand (kept turned as the clip has it): the style's head is 0.41 of the chibi's but
                # its hand isn't smaller, so a wrist placed so laid the hand over the face (StyleArms.cs, 2026-12-09 night).
                Hk = pc[HEADB].matrix.inverted() @ pc[kn].head if kn in pc else Hc_
                at_head = ps[HEADB].matrix @ (cs + (Hk - cc) * (hs / hc))
                if kn in ps: at_head = at_head - (ps[kn].head - ps['hand' + side].head)
                target = target.lerp(at_head, k)
            face = k
            if os.environ.get('STYLE_IK_DEBUG'): print('HEADK', side, 'surf %.3f k %.3f' % (surf, k))
        ws = w
        if tree is not None:
            hit = tree.find_nearest(pc['hand' + side].head)
            gap = (hit[3] if hit[0] is not None else 1e9) / CELL_UNITS
            c = min(max((CONTACT_FAR - gap) / (CONTACT_FAR - CONTACT_NEAR), 0.0), 1.0); ws = w * max(c * c * (3 - 2 * c), face)
        if OBJECTS and clip is not None and clip.startswith(OBJECT_CLIPS) and not clip.startswith(FREE_CLIPS):
            # The chibi's hand where it is drawn, put in the style's armature: the posable copy is grown to the chibi's
            # height by its object scale (build_blend.py's kept-height driver, x1.106), so its armature space is that
            # much larger; as the game's StyleDrawnScale (the chibi's kept height over the style's). (Before 2026-12-10
            # the chibi's place was used as it is, which aimed the hands 10% further from the feet than the game.)
            grow = rc.matrix_world.to_scale().x / rs.matrix_world.to_scale().x
            target = pc['hand' + side].head * grow; ws = w
        if targets and side in targets:
            target, ws = targets[side], 1.0
        if shift:
            ws = 1.0
        target = ps['hand' + side].head.lerp(target, ws)
        d = (hl - sl).normalized(); off = el - sl; pole = Rs @ (off - d * off.dot(d))
        plans.append((side, target, pole, ps['hand' + side].matrix.to_3x3().copy(), ps['hand' + side].head.copy()))
    bs = rs.data.bones
    for side, target, pole, hand_rot, was in plans:
        L1 = (bs['forearm' + side].head_local - bs['upper_arm' + side].head_local).length
        L2 = (bs['hand' + side].head_local - bs['forearm' + side].head_local).length
        aim, up, fore, hand = ps['arm_aim' + side], ps['upper_arm' + side], ps['forearm' + side], ps['hand' + side]
        for _ in range(3):   # the shoulder joint moves with the arm's aim (driven helpers): aim again from where it went
            S = up.head.copy(); D = target - S; dist = min(max(D.length, abs(L1 - L2) + 1e-4), (L1 + L2) * 0.9995)
            u = D.normalized()
            a = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist); h = math.sqrt(max(L1 * L1 - a * a, 0.0))
            p = pole - u * pole.dot(u)
            if p.length < 1e-6:   # the chibi's arm straight: keep the bend the style's arm has
                e = fore.head - S; p = e - u * e.dot(u)
            p = p.normalized() if p.length > 1e-9 else Vector((0, 0, -1))
            E = S + u * a + p * h
            cur = (fore.head - S).normalized()
            _turn(aim, cur.rotation_difference((E - S).normalized())); _update()
        cur = (hand.head - fore.head).normalized()
        _turn(fore, cur.rotation_difference((target - fore.head).normalized())); _update()
        m = hand.matrix.copy(); hand.matrix = Matrix.LocRotScale(m.translation, hand_rot, None); _update()
        out[side] = ((hand.head - target).length, (was - target).length)   # miss after, and before
    return out

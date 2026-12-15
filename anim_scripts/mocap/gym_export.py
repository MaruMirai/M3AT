# The Rimbody gym clips for the game (2026-12-09, approved by Maru in Blender renders): read by export_frames.py, which
# bakes each as a loop (or a one-shot lead-in) and writes their props' placings into anim.txt.
#
# Two sources:
# - gym_procedural.CLIPS: a pose function of t round the loop, its props named in its second result ({slot: (OBJ, M)},
#   M a placing in cells, Blender axes, of the OBJ's points taken as (-x, z, y)) and its fixed props (the machine) listed
#   with it.
# - Pose dumps (Models/unused/gym_dumps/<name>.json) from render_video.py --dump-poses, for the fits planned across a
#   whole take there (the deadlift, back squat, chunk lifts and kettlebell): every frame's bones and the prop's placing
#   in Blender units. Remade with the commands in DUMPS (dump_all).
#
# anim.txt lines (export_frames.write_anim), all in the clips' model space (cells at the 1.25-cell figure, game axes,
# which the game scales with the pawn as it does the figure):
#   gym_prop <clip> <slot> <model> <frames>   then that many  p <12 numbers>  (each frame's 3x4, rows)
#   gym_fixed <clip> <model> <12 numbers>     the machine's placing in the clip (one each)
#   gym_once <clip>                           a one-shot clip (a lead-in or a way out), not a loop
# A placing takes the model's own points as IsoRim loads its OBJ (x, y, -z) to the figure's model space.
import os, sys, json, math
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DUMP_FOLDER = os.path.join(ROOT, 'Models', 'unused', 'gym_dumps')
GYM_FPS = 24                # frames a second the procedural gym clips are baked at (the idle's 12 is too coarse for a punch)

# game clip name: (gym_procedural.CLIPS key, one-shot)
PROCEDURAL = [
    ('gym_treadmill', 'treadmill', False),
    ('gym_bike', 'bike', False),
    ('gym_bench_in', 'bench_in_take', True),
    ('gym_bench', 'bench_take', False),
    ('gym_pullup_in', 'pullup_in', True),
    ('gym_pullup', 'pullup', False),
    ('gym_pullup_out', 'pullup_out', True),
    ('gym_dummy', 'dummy', False),
    ('gym_ball', 'ball2', False),   # (the slower crunch held at the top, without its shake: Maru, 2026-12-13)
    ('gym_plank_in', 'plank_in', True),
    ('gym_plank', 'plank', False),
    ('gym_plank_out', 'plank_out', True),
    ('gym_pushup', 'pushup', False),
    ('gym_curl', 'curl_fit', False),
    ('gym_press', 'press_take', False),
    # Getting on the bike from either side, and on the bench from its other side (Maru, 2026-12-13, from the 2026-12-10
    # night's drafts); the game plays the one it got on by backwards, sped up, to get off (RimbodyMotion.cs, outByLead).
    ('gym_bike_in', 'bike_in', True),
    ('gym_bike_in_m', 'bike_in_m', True),
    ('gym_bench_in_m', 'bench_in_m', True),
]

# Tonight's drafts (2026-12-10 night, Maru's notes on the gymvideos autotest; not yet judged): only with M3AT_GYM_NIGHT=1,
# so a normal export keeps the approved clips. Left of them (2026-12-13; the bike, mirrored bench and ball went in): the
# plank's longer way out and the push-up's getting down (its hands now planted as the plank's are).
if os.environ.get('M3AT_GYM_NIGHT') == '1':
    PROCEDURAL = [(n, {'plank_out': 'plank_out_long'}.get(k, k), o) for n, k, o in PROCEDURAL] + [
        ('gym_pushup_in', 'pushup_in', True),
    ]

# game clip name: (dump file, the prop's slot and model)
DUMPS = [
    ('gym_deadlift', 'deadlift', 'bar', 'pack:Rimbody_Barbell'),
    ('gym_squat', 'squat', 'bar', 'pack:Rimbody_Barbell'),
    ('gym_squat_in', 'squat_in', 'bar', 'pack:Rimbody_Barbell'),   # (its way in, approved 2026-12-13: dump_squat_in.py)
    ('gym_chunk_squat', 'chunk_squat', 'chunk', 'carried'),
    ('gym_chunk_lift', 'chunk_lift', 'chunk', 'carried'),
    ('gym_chunk_press', 'chunk_press', 'chunk', 'carried'),
    ('gym_kettle', 'kettle', 'kettle', 'carried'),
]

# Each prop slot's model as the game should find it: pack:<OBJ name in the Rimbody meshes pack's Models>, or carried
# (the thing the pawn carries, drawn by its own model).
SLOT_MODELS = {'bar': 'pack:Rimbody_Barbell', 'dbL': 'pack:dumbbell_one', 'dbR': 'pack:dumbbell_one',
               'ball': 'pack:Rimbody_ExerciseBall', 'dummy': 'pack:Rimbody_SpinningDummy'}

GAME = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))


def to_game(L, scale):
    """A placing in Blender units of a model's points taken as (-x, z, y) (Blender axes, cells) as a placing in the
    clips' model space (cells, game axes) of the model's points as IsoRim loads them (x, y, -z)."""
    return Matrix.Diagonal((scale, scale, scale, 1)) @ GAME @ L @ GAME.inverted()


def model_name(path):
    base = os.path.splitext(os.path.basename(path))[0]
    if base.startswith('dumbbell_one'):
        return 'pack:dumbbell_one'
    return 'pack:' + base


class Recorder:
    """Wraps a pose function for walk.bake_loop: returns (X, 0) and keeps each call's props, in call order."""
    def __init__(self, at, once, n):
        self.at, self.once, self.n, self.calls = at, once, n, []

    def __call__(self, t):
        if self.once:
            t = min(1.0, t * self.n / max(1, self.n - 1))     # a one-shot's last frame is its end, not its start again
        X, moving = self.at(t)
        self.calls.append(moving)
        return X, 0.0


def procedural(walk, cell):
    """(name, at, frames, seconds, once, recorder, fixed) for each gym_procedural clip; cell: Blender units a gym cell."""
    import gym_procedural as G
    out = []
    for name, key, once in PROCEDURAL:
        at, seconds, setup, fixed = G.CLIPS[key]
        out.append((name, key, at, seconds, setup, fixed, once))
    return out


def load_dump(stem):
    path = os.path.join(DUMP_FOLDER, stem + '.json')
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def rows(M):
    return ' '.join('%.5f' % (M[r][c] + 0.0) for r in range(3) for c in range(4))

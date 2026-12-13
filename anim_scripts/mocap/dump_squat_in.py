# The back squat's way in (gym_procedural.squat_in2_at, its planned frames) written as a pose dump, Models/unused/gym_dumps/
# squat_in.json, which the export plays as it does the deadlift's and the squat's: the plan reads the Body and Head meshes
# apart, and the export has joined them by then. Run again after changing SQ2_* or the dumps it is made from.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/dump_squat_in.py
import bpy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import gym_procedural as G
G.squat_in2_at(0.0)
flat = lambda M: [round(M[r][c], 7) for r in range(4) for c in range(4)]
frames = [{'bones': {b: flat(m) for b, m in X.items()}, 'prop': flat(M)} for X, M in G._sq2['frames']]
out = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'Models', 'unused', 'gym_dumps', 'squat_in.json')
json.dump({'fps': G.SQ2_FPS, 'loop': False, 'frames': frames}, open(out, 'w'))
print('SQUATIN dumped', len(frames), 'frames', G.SQ2_VARIANT, out)

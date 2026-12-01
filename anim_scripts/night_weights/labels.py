import numpy as np, sys
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import ImageDraw
def labelled(V, T, view, centre, half, ids, width=700, yaw=0, pitch=0, colors=None):
    R = zr.rot(view, yaw, pitch); c = R @ centre
    box = (c[0] - half, c[0] + half, c[1] - half, c[1] + half)
    im = zr.render(V, T, view, box=box, width=width, yaw=yaw, pitch=pitch, colors=colors)
    dr = ImageDraw.Draw(im); P = V @ R.T; s = width / (2 * half)
    # front-most only: label vertices whose depth is near the max depth of faces around
    for i in ids:
        x = (P[i, 0] - box[0]) * s; y = (box[3] - P[i, 1]) * s
        dr.text((x + 2, y - 5), str(i), fill=(255, 255, 0))
    return im
if __name__ == '__main__':
    d = np.load(sys.argv[1]); V = d['V']; T = d['T']
    ctr = np.array(list(map(float, sys.argv[3].split(',')))); half = float(sys.argv[4])
    ids = [i for i in range(len(V)) if np.linalg.norm(V[i] - ctr) < half * 1.2]
    ims = [labelled(V, T, v, ctr, half, ids) for v in sys.argv[5].split(',')]
    zr.row(ims).save(sys.argv[2])

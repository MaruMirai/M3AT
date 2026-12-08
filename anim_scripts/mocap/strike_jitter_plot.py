# Plots strike_jitter.py's measures: the weapon tip's speed per game tick, and its path seen from the side with a dot a
# tick, as the game plays a clip baked at each frame count given, against the motion itself (a frame a tick).
#   python3 anim_scripts/mocap/strike_jitter_plot.py <out.png> <clip> <label>=<jitter.json> [...]
import json, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out, clip = sys.argv[1], sys.argv[2]
runs = [a.split('=', 1) for a in sys.argv[3:]]
COLS = ['#257de0', '#f47230', '#00b894', '#6a4ce2']
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
fine = None
for (label, path), col in zip(runs, COLS):
    d = json.load(open(path))[clip]
    fine = d['fine']
    R = d['game']['rows']
    tip = np.array([r['tip'] for r in R])
    v = np.linalg.norm(np.diff(tip, axis=0), axis=1)
    ax1.plot(np.arange(1, len(v) + 1), v, color=col, lw=2, marker='o', ms=4, label='%s (%d frames)' % (label, d['frames']))
    ax2.plot(tip[:, 1], tip[:, 2], color=col, lw=2, marker='o', ms=4, label=label)
tip = np.array([r['tip'] for r in fine['rows']])
v = np.linalg.norm(np.diff(tip, axis=0), axis=1)
ax1.plot(np.arange(1, len(v) + 1), v, color='#666666', lw=1.5, ls='--', label='the motion itself (a frame a tick)')
ax2.plot(tip[:, 1], tip[:, 2], color='#666666', lw=1.5, ls='--', label='the motion itself')
ax1.set_ylim(0, 0.2)
ax1.axvline(12, color='#bbbbbb', lw=1)
ax1.text(12.3, 0.19, 'hit (the swing itself is off the top: ~1.2)', fontsize=9, color='#666666', va='top')
ax1.set_xlabel('game tick (wound up over 12, through and back over 36)')
ax1.set_ylabel('blade tip moved this tick (leg lengths)')
ax1.set_title('Tip speed per tick: %s' % clip, fontsize=11)
ax1.legend(frameon=False, fontsize=9)
ax2.set_xlabel('forward / back (leg lengths)')
ax2.set_ylabel('height (leg lengths)')
ax2.set_title('Tip path from the side, a dot a tick', fontsize=11)
ax2.set_aspect('equal')
ax2.legend(frameon=False, fontsize=9)
for a in (ax1, ax2):
    a.grid(color='#eeeeee')
    for s in ('top', 'right'):
        a.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(out, dpi=110)
print('wrote', out)

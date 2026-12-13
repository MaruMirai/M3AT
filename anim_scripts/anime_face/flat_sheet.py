"""Flat sheet of the procedural face's expressions and styles (face_art.py)."""
import face_art as fa, study, sys
VARS = [({}, 'default'), ({'blink': 1.0}, 'blink'), ({'blink': 0.5}, 'half blink'), ({'happy_eyes': 1.0, 'smile': 0.8, 'mouth_open': 0.5}, 'happy'),
        ({'angry': 1.0, 'smile': -0.3}, 'angry'), ({'surprise': 1.0}, 'surprised'), ({'sad': 1.0, 'smile': -0.4}, 'sad'),
        ({'tilt': -8, 'iris_rgb': (0.55, 0.3, 0.15), 'wing': 0.0, 'lash_w': 0.035, 'spikes': 1}, 'tareme brown'),
        ({'tilt': 12, 'open_h': 0.34, 'iris_rgb': (0.75, 0.15, 0.2), 'brow_tilt': 6}, 'tsurime red'), ({'gaze_u': 0.6, 'gaze_v': 0.3}, 'glance')]
out = sys.argv[1] if len(sys.argv) > 1 else '../../previews/anime_faces_2026-12-12/renders/proc_flat.png'
study.sheet([fa.flat_preview(p) for p, _ in VARS], 5, [l for _, l in VARS]).save(out)

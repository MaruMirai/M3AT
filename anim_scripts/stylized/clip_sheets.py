"""Contact sheets of a clips autotest run's videos, for grading clips by eye: for each clips_<clip>.mp4 in a run folder,
N stills evenly through the first play, cropped to the figure (the clips scenario's camera, 1600x900) (the clip is played twice), each stamped with its time, tiled in a row.

  python3 clip_sheets.py <run folder> <out folder> [N=8] [--both]   (--both: through both plays)

Writes <out>/<clip>.jpg (a sheet) and prints each clip's length."""
import os, sys, glob, subprocess, json
run, out = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 8
os.makedirs(out, exist_ok=True)
for v in sorted(glob.glob(os.path.join(run, 'clips_*.mp4'))):
    clip = os.path.basename(v)[6:-4]
    d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', v],
                             capture_output=True, text=True).stdout.strip() or 0)
    if d <= 0: continue
    span = d if '--both' in sys.argv else d * 0.5
    fps = n / span
    sheet = os.path.join(out, clip + '.jpg')
    vf = ("fps=%f,crop=560:680:520:40,scale=-2:340,drawtext=text='%%{pts\\:hms}':x=4:y=4:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.5,tile=%dx1" % (fps, n))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-t', str(span), '-i', v, '-vf', vf, '-frames:v', '1', '-q:v', '4', sheet])
    print('%-32s %.2f s' % (clip, d))
